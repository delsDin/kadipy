"""Offline deterministic generator for ``kadi/weather/_benin_boundary.py``.

Downloads or reads the official UN SALB / HDX COD-AB Benin ADM0 GeoJSON
(``ben_admin0.geojson``, CRS84, CC BY 3.0 IGO), validates its structure,
metadata, and OGC polygon topology (via Shapely/GEOS when installed, or via a
pure-Python fallback enforcing non-zero area, ring simplicity, hole-exterior
non-crossing and full containment including concave boundaries, pairwise hole
disjointness/non-nesting, and pairwise MultiPolygon non-overlap/non-nesting),
and emits compiled pure-Python tuple constants plus a static latitude-strip
edge index so runtime coordinate checks perform zero filesystem I/O and
require no ``shapely`` dependency.

This script is strictly an offline build/maintenance tool and must never be
imported from the runtime ``kadi`` package.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path
from typing import Any, Literal

HDX_DATASET_URL = "https://data.humdata.org/dataset/cod-ab-ben"
HDX_PACKAGE_API_URL = "https://data.humdata.org/api/3/action/package_show"
EXPECTED_CRS = "urn:ogc:def:crs:OGC:1.3:CRS84"
LICENSE_NAME = "CC BY 3.0 IGO"
LICENSE_URL = "http://creativecommons.org/licenses/by/3.0/igo/legalcode"
SOURCE_ATTRIBUTION = (
    "UN SALB / FAO GAUL edge-matched via HDX OCHA COD-AB Benin (cod-ab-ben)"
)

Y_STRIP_COUNT = 256
_STRIP_PAD = 1e-9
_AREA_EPS = 1e-18
_SEGMENT_EPS = 1e-12

type Point2D = tuple[float, float]
type Ring2D = tuple[Point2D, ...]
type PolygonParts = tuple[tuple[Ring2D, tuple[Ring2D, ...]], ...]
type YStripTable = tuple[tuple[int, ...], ...]
type SegmentRelation = Literal[
    "none",
    "proper_crossing",
    "collinear_overlap",
    "endpoint_touch",
    "t_touch",
]

_ANY_INTERSECTION: frozenset[SegmentRelation] = frozenset(
    {"proper_crossing", "collinear_overlap", "endpoint_touch", "t_touch"}
)
_CROSSING_OR_OVERLAP: frozenset[SegmentRelation] = frozenset(
    {"proper_crossing", "collinear_overlap"}
)


def _ring_signed_area(ring: Ring2D) -> float:
    """Return the signed planar area of a closed ring via the shoelace formula."""
    area2 = 0.0
    for idx in range(len(ring) - 1):
        ax, ay = ring[idx]
        bx, by = ring[idx + 1]
        area2 += ax * by - bx * ay
    return 0.5 * area2


def _cross2d(o: Point2D, a: Point2D, b: Point2D) -> float:
    """Return the 2D cross product ``(a - o) x (b - o)``."""
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _points_coincide(p: Point2D, q: Point2D) -> bool:
    """Return ``True`` when two points coincide within ``_SEGMENT_EPS``."""
    return math.hypot(p[0] - q[0], p[1] - q[1]) <= _SEGMENT_EPS


def _point_on_segment_eps(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> bool:
    """Return ``True`` when ``(px, py)`` lies on segment ``ab`` within ``_SEGMENT_EPS``."""
    if not (
        min(ax, bx) - _SEGMENT_EPS <= px <= max(ax, bx) + _SEGMENT_EPS
        and min(ay, by) - _SEGMENT_EPS <= py <= max(ay, by) + _SEGMENT_EPS
    ):
        return False
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq == 0.0:
        return math.hypot(px - ax, py - ay) <= _SEGMENT_EPS
    cross = dx * (py - ay) - dy * (px - ax)
    return (cross * cross) <= (_SEGMENT_EPS * _SEGMENT_EPS * len_sq)


def _classify_boundary_hits(
    a: Point2D, b: Point2D, c: Point2D, d: Point2D
) -> SegmentRelation:
    """Classify endpoint-on-segment contacts symmetrically and without sign bias."""
    hits: list[Point2D] = []
    if _point_on_segment_eps(a[0], a[1], c[0], c[1], d[0], d[1]):
        hits.append(a)
    if _point_on_segment_eps(b[0], b[1], c[0], c[1], d[0], d[1]):
        hits.append(b)
    if _point_on_segment_eps(c[0], c[1], a[0], a[1], b[0], b[1]):
        hits.append(c)
    if _point_on_segment_eps(d[0], d[1], a[0], a[1], b[0], b[1]):
        hits.append(d)
    if not hits:
        return "none"
    first = hits[0]
    if any(not _points_coincide(first, pt) for pt in hits[1:]):
        return "collinear_overlap"
    if (
        _points_coincide(a, c)
        or _points_coincide(a, d)
        or _points_coincide(b, c)
        or _points_coincide(b, d)
    ):
        return "endpoint_touch"
    return "t_touch"


def _classify_segment_relation(
    a: Point2D, b: Point2D, c: Point2D, d: Point2D
) -> SegmentRelation:
    """Classify the geometric relation between closed segments ``ab`` and ``cd``.

    Returns one of ``"none"``, ``"proper_crossing"``, ``"collinear_overlap"``,
    ``"endpoint_touch"``, or ``"t_touch"``. The result is strictly invariant
    under reversing either segment or swapping ``ab`` with ``cd``.
    """
    if (
        max(a[0], b[0]) + _SEGMENT_EPS < min(c[0], d[0])
        or max(c[0], d[0]) + _SEGMENT_EPS < min(a[0], b[0])
        or max(a[1], b[1]) + _SEGMENT_EPS < min(c[1], d[1])
        or max(c[1], d[1]) + _SEGMENT_EPS < min(a[1], b[1])
    ):
        return "none"
    contact = _classify_boundary_hits(a, b, c, d)
    if contact != "none":
        return contact
    d1 = _cross2d(c, d, a)
    d2 = _cross2d(c, d, b)
    d3 = _cross2d(a, b, c)
    d4 = _cross2d(a, b, d)
    if (d1 * d2 < 0.0) and (d3 * d4 < 0.0):
        return "proper_crossing"
    return "none"


def _edges_are_adjacent(idx_a: int, idx_b: int, n_edges: int) -> bool:
    """Return ``True`` when two edge indices share a ring endpoint."""
    diff = abs(idx_a - idx_b)
    return diff <= 1 or diff == n_edges - 1


def _find_ring_self_intersection(ring: Ring2D) -> tuple[int, int] | None:
    """Detect non-adjacent edge intersections in a closed ring via an x-sweep."""
    n_edges = len(ring) - 1
    edges = sorted(
        (
            min(ring[i][0], ring[i + 1][0]),
            max(ring[i][0], ring[i + 1][0]),
            i,
        )
        for i in range(n_edges)
    )
    for pos_i, (_, max_x_i, idx_i) in enumerate(edges):
        a, b = ring[idx_i], ring[idx_i + 1]
        for pos_j in range(pos_i + 1, n_edges):
            min_x_j, _, idx_j = edges[pos_j]
            if min_x_j > max_x_i + _SEGMENT_EPS:
                break
            if _edges_are_adjacent(idx_i, idx_j, n_edges):
                continue
            if _classify_segment_relation(a, b, ring[idx_j], ring[idx_j + 1]) != "none":
                return (idx_i, idx_j)
    return None


def _ring_bbox(ring: Ring2D) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, max_x, max_y)`` for a single ring."""
    xs = [pt[0] for pt in ring]
    ys = [pt[1] for pt in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def _bboxes_disjoint(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> bool:
    """Return ``True`` when two axis-aligned bounding boxes do not touch."""
    return (
        box_a[2] + _SEGMENT_EPS < box_b[0]
        or box_b[2] + _SEGMENT_EPS < box_a[0]
        or box_a[3] + _SEGMENT_EPS < box_b[1]
        or box_b[3] + _SEGMENT_EPS < box_a[1]
    )


def _find_ring_pair_relation(
    ring_a: Ring2D,
    ring_b: Ring2D,
    *,
    forbidden: frozenset[SegmentRelation],
) -> SegmentRelation | None:
    """Return the first forbidden segment relation between ``ring_a`` and ``ring_b``."""
    if _bboxes_disjoint(_ring_bbox(ring_a), _ring_bbox(ring_b)):
        return None
    edges_a = sorted(
        (min(ring_a[i][0], ring_a[i + 1][0]), max(ring_a[i][0], ring_a[i + 1][0]), i)
        for i in range(len(ring_a) - 1)
    )
    edges_b = sorted(
        (min(ring_b[j][0], ring_b[j + 1][0]), max(ring_b[j][0], ring_b[j + 1][0]), j)
        for j in range(len(ring_b) - 1)
    )
    start_b = 0
    for min_xa, max_xa, idx_a in edges_a:
        while start_b < len(edges_b) and edges_b[start_b][1] + _SEGMENT_EPS < min_xa:
            start_b += 1
        a1, a2 = ring_a[idx_a], ring_a[idx_a + 1]
        for pos_b in range(start_b, len(edges_b)):
            min_xb, _, idx_b = edges_b[pos_b]
            if min_xb > max_xa + _SEGMENT_EPS:
                break
            rel = _classify_segment_relation(a1, a2, ring_b[idx_b], ring_b[idx_b + 1])
            if rel in forbidden:
                return rel
    return None


def _classify_point_in_ring(px: float, py: float, ring: Ring2D) -> int:
    """Classify ``(px, py)`` relative to ``ring``: ``0`` outside, ``1`` edge, ``2`` inside."""
    inside = False
    for idx in range(len(ring) - 1):
        ax, ay = ring[idx]
        bx, by = ring[idx + 1]
        if _point_on_segment_eps(px, py, ax, ay, bx, by):
            return 1
        if (ay > py) != (by > py):
            if px < ax + (py - ay) * (bx - ax) / (by - ay):
                inside = not inside
    return 2 if inside else 0


def _ring_sample_points(ring: Ring2D) -> tuple[Point2D, ...]:
    """Return vertices and edge midpoints of ``ring`` for containment checks."""
    samples: list[Point2D] = []
    for idx in range(len(ring) - 1):
        ax, ay = ring[idx]
        bx, by = ring[idx + 1]
        samples.append((ax, ay))
        samples.append(((ax + bx) * 0.5, (ay + by) * 0.5))
    return tuple(samples)


def _point_strictly_inside_part(
    px: float, py: float, exterior: Ring2D, holes: tuple[Ring2D, ...]
) -> bool:
    """Return ``True`` when ``(px, py)`` lies strictly in the solid interior of a part."""
    if _classify_point_in_ring(px, py, exterior) != 2:
        return False
    return all(_classify_point_in_ring(px, py, hole) == 0 for hole in holes)


def _validate_ring(raw_ring: list[list[float]]) -> Ring2D:
    """Validate and normalize a closed WGS84 GeoJSON linear ring in ``(lon, lat)`` order."""
    if len(raw_ring) < 4:
        raise ValueError(
            f"Linear ring must have at least 4 vertices, got {len(raw_ring)}."
        )
    points: list[Point2D] = []
    for pair in raw_ring:
        if len(pair) < 2:
            raise ValueError(f"Invalid coordinate pair: {pair!r}.")
        lon = float(pair[0])
        lat = float(pair[1])
        if not (math.isfinite(lon) and math.isfinite(lat)):
            raise ValueError(f"Non-finite coordinate pair: ({lon}, {lat}).")
        if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
            raise ValueError(f"Coordinate out of WGS84 range: ({lon}, {lat}).")
        points.append((lon, lat))
    if points[0] != points[-1]:
        points.append(points[0])
    ring = tuple(points)
    if abs(_ring_signed_area(ring)) <= _AREA_EPS:
        raise ValueError("Linear ring is degenerate (zero enclosed area).")
    return ring


def _validate_shapely_part(
    exterior: Ring2D,
    holes: tuple[Ring2D, ...],
    *,
    part_idx: int,
    polygon_cls: Any,
    explain_fn: Any,
) -> Any:
    """Validate one polygon part with Shapely/GEOS plus strict disjoint hole rules."""
    ext_poly = polygon_cls(exterior)
    if not ext_poly.is_valid:
        raise ValueError(
            f"Invalid exterior ring topology in part {part_idx}: {explain_fn(ext_poly)}"
        )
    hole_polys: list[Any] = []
    for hole_idx, hole in enumerate(holes):
        hole_poly = polygon_cls(hole)
        if not hole_poly.is_valid:
            raise ValueError(
                f"Invalid hole {hole_idx} topology in part {part_idx}: "
                f"{explain_fn(hole_poly)}"
            )
        if not ext_poly.contains(hole_poly) or ext_poly.boundary.intersects(
            hole_poly.boundary
        ):
            raise ValueError(
                f"Invalid polygon topology in part {part_idx}: "
                f"hole {hole_idx} touches or is not strictly inside exterior ring."
            )
        hole_polys.append(hole_poly)

    for idx_a in range(len(hole_polys)):
        for idx_b in range(idx_a + 1, len(hole_polys)):
            if hole_polys[idx_a].intersects(hole_polys[idx_b]):
                raise ValueError(
                    f"Invalid polygon topology in part {part_idx}: "
                    f"holes {idx_a} and {idx_b} touch, overlap, or nest."
                )

    poly = polygon_cls(exterior, holes)
    if not poly.is_valid:
        raise ValueError(
            f"Invalid polygon topology in part {part_idx}: {explain_fn(poly)}"
        )
    return poly


def _validate_topology_shapely(parts: PolygonParts) -> bool:
    """Validate polygon parts using Shapely/GEOS when installed.

    Enforces OGC validity plus strict interior disjointness for holes (no
    hole-exterior or hole-hole boundary contact), while preserving OGC
    point-touch validity between distinct MultiPolygon parts.

    Returns:
        ``True`` if Shapely performed validation, ``False`` if Shapely is absent.
    """
    try:
        from shapely.geometry import MultiPolygon, Polygon
        from shapely.validation import explain_validity
    except ImportError:
        return False

    polygons = [
        _validate_shapely_part(
            exterior,
            holes,
            part_idx=part_idx,
            polygon_cls=Polygon,
            explain_fn=explain_validity,
        )
        for part_idx, (exterior, holes) in enumerate(parts)
    ]

    geom = MultiPolygon(polygons)
    if geom.is_empty or not geom.is_valid:
        reason = explain_validity(geom)
        raise ValueError(f"Invalid MultiPolygon topology: {reason}")
    return True


def _validate_hole_against_exterior(
    hole: Ring2D, exterior: Ring2D, *, part_idx: int, hole_idx: int
) -> None:
    """Ensure a hole lies strictly inside its exterior with zero boundary contact."""
    rel = _find_ring_pair_relation(hole, exterior, forbidden=_ANY_INTERSECTION)
    if rel is not None:
        raise ValueError(
            f"Invalid polygon topology in part {part_idx}: "
            f"hole {hole_idx} intersects exterior ring ({rel})."
        )
    if any(
        _classify_point_in_ring(px, py, exterior) != 2
        for px, py in _ring_sample_points(hole)
    ):
        raise ValueError(
            f"Invalid polygon topology in part {part_idx}: "
            f"hole {hole_idx} is not strictly contained within exterior ring."
        )


def _validate_hole_pair(
    hole_a: Ring2D, hole_b: Ring2D, *, part_idx: int, idx_a: int, idx_b: int
) -> None:
    """Ensure two holes in the same part are strictly disjoint (no touch or nesting)."""
    rel = _find_ring_pair_relation(hole_a, hole_b, forbidden=_ANY_INTERSECTION)
    if rel is not None:
        raise ValueError(
            f"Invalid polygon topology in part {part_idx}: "
            f"holes {idx_a} and {idx_b} intersect ({rel})."
        )
    a_in_b = any(
        _classify_point_in_ring(px, py, hole_b) == 2
        for px, py in _ring_sample_points(hole_a)
    )
    b_in_a = any(
        _classify_point_in_ring(px, py, hole_a) == 2
        for px, py in _ring_sample_points(hole_b)
    )
    if a_in_b or b_in_a:
        raise ValueError(
            f"Invalid polygon topology in part {part_idx}: "
            f"holes {idx_a} and {idx_b} are nested or overlapping."
        )


def _validate_multipart_pair(
    part_a: tuple[Ring2D, tuple[Ring2D, ...]],
    part_b: tuple[Ring2D, tuple[Ring2D, ...]],
    *,
    idx_a: int,
    idx_b: int,
) -> None:
    """Ensure two MultiPolygon parts follow OGC rules (point touches allowed)."""
    ext_a, holes_a = part_a
    ext_b, holes_b = part_b
    rel = _find_ring_pair_relation(ext_a, ext_b, forbidden=_CROSSING_OR_OVERLAP)
    if rel is not None:
        raise ValueError(
            f"Invalid MultiPolygon topology: parts {idx_a} and {idx_b} "
            f"cross or share an edge ({rel})."
        )
    if any(
        _find_ring_pair_relation(ext_b, h, forbidden=_CROSSING_OR_OVERLAP) is not None
        for h in holes_a
    ) or any(
        _find_ring_pair_relation(ext_a, h, forbidden=_CROSSING_OR_OVERLAP) is not None
        for h in holes_b
    ):
        raise ValueError(
            f"Invalid MultiPolygon topology: parts {idx_a} and {idx_b} "
            "intersect along a hole boundary."
        )
    b_in_a = any(
        _point_strictly_inside_part(px, py, ext_a, holes_a)
        for px, py in _ring_sample_points(ext_b)
    )
    a_in_b = any(
        _point_strictly_inside_part(px, py, ext_b, holes_b)
        for px, py in _ring_sample_points(ext_a)
    )
    if b_in_a or a_in_b:
        raise ValueError(
            f"Invalid MultiPolygon topology: parts {idx_a} and {idx_b} "
            "overlap or are nested."
        )


def _validate_topology_pure_python(parts: PolygonParts) -> None:
    """Validate polygon and MultiPolygon topology without external libraries.

    Checks ring simplicity (no self-intersections), hole-exterior non-crossing
    and full containment (including concave notches via vertex and edge-midpoint
    checks), pairwise hole disjointness/non-nesting, and pairwise MultiPolygon
    non-overlap/non-nesting (allowing valid islands strictly inside holes).
    Shapely/GEOS remains the authoritative OGC Simple Features validator when
    installed in the build environment (e.g., for multi-point tangent
    interior-disconnection corner cases).
    """
    for part_idx, (exterior, holes) in enumerate(parts):
        ext_hit = _find_ring_self_intersection(exterior)
        if ext_hit is not None:
            raise ValueError(
                f"Invalid exterior ring topology in part {part_idx}: "
                f"self-intersection between edges {ext_hit[0]} and {ext_hit[1]}."
            )
        for hole_idx, hole in enumerate(holes):
            hole_hit = _find_ring_self_intersection(hole)
            if hole_hit is not None:
                raise ValueError(
                    f"Invalid hole {hole_idx} topology in part {part_idx}: "
                    f"self-intersection between edges {hole_hit[0]} and {hole_hit[1]}."
                )
            _validate_hole_against_exterior(
                hole, exterior, part_idx=part_idx, hole_idx=hole_idx
            )
        for idx_a in range(len(holes)):
            for idx_b in range(idx_a + 1, len(holes)):
                _validate_hole_pair(
                    holes[idx_a],
                    holes[idx_b],
                    part_idx=part_idx,
                    idx_a=idx_a,
                    idx_b=idx_b,
                )
    for idx_a in range(len(parts)):
        for idx_b in range(idx_a + 1, len(parts)):
            _validate_multipart_pair(
                parts[idx_a], parts[idx_b], idx_a=idx_a, idx_b=idx_b
            )


def _validate_topology(parts: PolygonParts, *, use_shapely: bool = True) -> None:
    """Validate OGC polygon topology using Shapely/GEOS or the pure-Python fallback."""
    if use_shapely and _validate_topology_shapely(parts):
        return
    _validate_topology_pure_python(parts)


def _extract_polygon_parts(geometry: dict[str, Any]) -> PolygonParts:
    """Extract normalized ``(exterior, holes)`` polygon parts from a GeoJSON geometry."""
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates")
    if geom_type == "Polygon" and isinstance(coords, list) and coords:
        exterior = _validate_ring(coords[0])
        holes = tuple(_validate_ring(hole) for hole in coords[1:])
        return ((exterior, holes),)
    if geom_type == "MultiPolygon" and isinstance(coords, list) and coords:
        parts: list[tuple[Ring2D, tuple[Ring2D, ...]]] = []
        for poly in coords:
            if not isinstance(poly, list) or not poly:
                raise ValueError("Empty polygon part inside MultiPolygon.")
            exterior = _validate_ring(poly[0])
            holes = tuple(_validate_ring(hole) for hole in poly[1:])
            parts.append((exterior, holes))
        return tuple(parts)
    raise ValueError(f"Unsupported GeoJSON geometry type: {geom_type!r}.")


def _compute_bbox(parts: PolygonParts) -> tuple[float, float, float, float]:
    """Compute ``(min_lon, min_lat, max_lon, max_lat)`` across all exterior rings."""
    lons = [lon for exterior, _ in parts for lon, _ in exterior]
    lats = [lat for exterior, _ in parts for _, lat in exterior]
    return (min(lons), min(lats), max(lons), max(lats))


def _build_y_strips(
    ring: Ring2D,
    *,
    min_lat: float,
    max_lat: float,
    n_strips: int = Y_STRIP_COUNT,
) -> YStripTable:
    """Build a static horizontal latitude-strip edge index for ``ring``."""
    lat_span = max_lat - min_lat
    if lat_span <= 0.0:
        raise ValueError(
            "Polygon bounding box must have strictly positive latitude span."
        )
    strips: list[list[int]] = [[] for _ in range(n_strips)]
    for idx in range(len(ring) - 1):
        ay = ring[idx][1]
        by = ring[idx + 1][1]
        lo = min(ay, by) - _STRIP_PAD
        hi = max(ay, by) + _STRIP_PAD
        s0 = max(0, min(n_strips - 1, int((lo - min_lat) / lat_span * n_strips)))
        s1 = max(0, min(n_strips - 1, int((hi - min_lat) / lat_span * n_strips)))
        for strip_idx in range(s0, s1 + 1):
            strips[strip_idx].append(idx)
    return tuple(tuple(bucket) for bucket in strips)


def _format_ring_lines(ring: Ring2D, *, indent: str) -> list[str]:
    """Format a tuple of ``(lon, lat)`` points deterministically for Ruff compliance."""
    lines = [f"{indent}("]
    inner = indent + "    "
    for lon, lat in ring:
        lines.append(f"{inner}({lon!r}, {lat!r}),")
    lines.append(f"{indent}),")
    return lines


def _format_strip_table_lines(table: YStripTable, *, indent: str) -> list[str]:
    """Format a static Y-strip edge-index tuple deterministically."""
    lines = [f"{indent}("]
    inner = indent + "    "
    chunk_indent = inner + "    "
    for bucket in table:
        if not bucket:
            lines.append(f"{inner}(),")
            continue
        lines.append(f"{inner}(")
        for offset in range(0, len(bucket), 12):
            chunk = ", ".join(str(idx) for idx in bucket[offset : offset + 12])
            lines.append(f"{chunk_indent}{chunk},")
        lines.append(f"{inner}),")
    lines.append(f"{indent}),")
    return lines


def render_boundary_module(
    geojson_bytes: bytes,
    *,
    use_shapely: bool = True,
) -> str:
    """Render deterministic Python source for ``kadi/weather/_benin_boundary.py``."""
    source_sha256 = hashlib.sha256(geojson_bytes).hexdigest()
    payload = json.loads(geojson_bytes.decode("utf-8"))
    if payload.get("type") != "FeatureCollection":
        raise ValueError(f"Expected FeatureCollection, got {payload.get('type')!r}.")

    crs_name = (
        payload.get("crs", {}).get("properties", {}).get("name")
        if isinstance(payload.get("crs"), dict)
        else EXPECTED_CRS
    )
    if crs_name != EXPECTED_CRS:
        raise ValueError(f"Expected CRS {EXPECTED_CRS!r}, got {crs_name!r}.")

    features = payload.get("features")
    if not isinstance(features, list) or len(features) != 1:
        raise ValueError("Expected exactly 1 ADM0 feature in ben_admin0.geojson.")

    feature = features[0]
    props = feature.get("properties", {})
    if props.get("adm0_pcode") != "BEN":
        raise ValueError(f"Expected adm0_pcode='BEN', got {props.get('adm0_pcode')!r}.")

    parts = _extract_polygon_parts(feature["geometry"])
    _validate_topology(parts, use_shapely=use_shapely)
    bbox = _compute_bbox(parts)
    y_strip_tables = tuple(
        _build_y_strips(exterior, min_lat=bbox[1], max_lat=bbox[3])
        for exterior, _ in parts
    )
    vertex_count = sum(
        len(exterior) + sum(len(hole) for hole in holes) for exterior, holes in parts
    )

    version = int(props.get("version", 1))
    valid_from = str(props.get("valid_from", ""))
    updated = str(props.get("updated", ""))

    lines: list[str] = [
        '"""Compiled pure-Python Benin national ADM0 boundary constants.',
        "",
        "Generated offline by ``scripts/generate_benin_boundary.py`` from the official",
        "UN SALB / FAO GAUL edge-matched HDX OCHA COD-AB Benin dataset",
        "(``cod-ab-ben``, ``ben_admin0.geojson``, CRS84, CC BY 3.0 IGO).",
        "",
        "Coordinates are stored in ``(longitude, latitude)`` order (CRS84 / WGS84).",
        "Importing this module performs zero filesystem or network I/O.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Final",
        "",
        f'SOURCE: Final[str] = (\n    "{SOURCE_ATTRIBUTION}"\n)',
        f'DATASET_URL: Final[str] = "{HDX_DATASET_URL}"',
        'SOURCE_FILE: Final[str] = "ben_admin0.geojson"',
        f"VERSION: Final[int] = {version}",
        f'VALID_FROM: Final[str] = "{valid_from}"',
        f'UPDATED: Final[str] = "{updated}"',
        f'LICENSE: Final[str] = "{LICENSE_NAME}"',
        f'LICENSE_URL: Final[str] = "{LICENSE_URL}"',
        f'CRS: Final[str] = "{EXPECTED_CRS}"',
        f'SOURCE_SHA256: Final[str] = (\n    "{source_sha256}"\n)',
        f"VERTEX_COUNT: Final[int] = {vertex_count}",
        "",
        "BENIN_ADM0_BBOX: Final[tuple[float, float, float, float]] = (",
        f"    {bbox[0]!r},",
        f"    {bbox[1]!r},",
        f"    {bbox[2]!r},",
        f"    {bbox[3]!r},",
        ")",
        "",
        "BENIN_ADM0_RINGS: Final[tuple[tuple[tuple[float, float], ...], ...]] = (",
    ]
    for exterior, _ in parts:
        lines.extend(_format_ring_lines(exterior, indent="    "))
    lines.append(")")
    lines.append("")
    lines.append(
        "BENIN_ADM0_HOLES: Final["
        "tuple[tuple[tuple[tuple[float, float], ...], ...], ...]] = ("
    )
    for _, holes in parts:
        if not holes:
            lines.append("    (),")
        else:
            lines.append("    (")
            for hole in holes:
                lines.extend(_format_ring_lines(hole, indent="        "))
            lines.append("    ),")
    lines.append(")")
    lines.append("")
    lines.append(
        "BENIN_ADM0_Y_STRIPS: Final[tuple[tuple[tuple[int, ...], ...], ...]] = ("
    )
    for table in y_strip_tables:
        lines.extend(_format_strip_table_lines(table, indent="    "))
    lines.append(")")
    lines.append("")
    return "\n".join(lines)


def download_benin_adm0_geojson(*, timeout_s: float = 60.0) -> bytes:
    """Download ``ben_admin0.geojson`` from the official HDX ``cod-ab-ben`` dataset."""
    import requests

    meta_resp = requests.get(
        HDX_PACKAGE_API_URL,
        params={"id": "cod-ab-ben"},
        timeout=timeout_s,
    )
    meta_resp.raise_for_status()
    resources = meta_resp.json()["result"].get("resources", [])
    target_url: str | None = None
    target_name = ""
    for res in resources:
        name = str(res.get("name", ""))
        fmt = str(res.get("format", ""))
        if "geojson" in name.lower() or "geojson" in fmt.lower():
            target_url = str(res["url"])
            target_name = name
            if "admin0" in name.lower() or "adm0" in name.lower():
                break
    if not target_url:
        raise RuntimeError("No GeoJSON resource found in HDX cod-ab-ben dataset.")

    data_resp = requests.get(target_url, timeout=timeout_s)
    data_resp.raise_for_status()
    raw = data_resp.content
    if target_name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            matches = [
                member
                for member in zf.namelist()
                if member.lower().endswith("ben_admin0.geojson")
            ]
            if not matches:
                raise RuntimeError("ben_admin0.geojson not found in HDX ZIP archive.")
            return zf.read(matches[0])
    return raw


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the Benin boundary generator."""
    parser = argparse.ArgumentParser(
        description="Generate compiled pure-Python Benin ADM0 boundary constants."
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--input",
        type=Path,
        help="Path to local ben_admin0.geojson file.",
    )
    source_group.add_argument(
        "--download",
        action="store_true",
        help="Download ben_admin0.geojson from official HDX cod-ab-ben.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("kadi/weather/_benin_boundary.py"),
        help="Target Python module path (default: kadi/weather/_benin_boundary.py).",
    )
    return parser.parse_args()


def main() -> int:
    """Run the deterministic Benin ADM0 boundary generator."""
    args = _parse_args()
    geojson_bytes = (
        download_benin_adm0_geojson() if args.download else args.input.read_bytes()
    )
    rendered = render_boundary_module(geojson_bytes)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote {args.output} ({len(rendered.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
