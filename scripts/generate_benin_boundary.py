"""Offline deterministic generator for ``kadi/weather/_benin_boundary.py``.

Downloads or reads the official UN SALB / HDX COD-AB Benin ADM0 GeoJSON
(``ben_admin0.geojson``, CRS84, CC BY 3.0 IGO), validates its topology and
metadata, and emits compiled pure-Python tuple constants so runtime
coordinate checks perform zero filesystem I/O and require no ``shapely``
dependency.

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
from typing import Any

HDX_DATASET_URL = "https://data.humdata.org/dataset/cod-ab-ben"
HDX_PACKAGE_API_URL = "https://data.humdata.org/api/3/action/package_show"
EXPECTED_CRS = "urn:ogc:def:crs:OGC:1.3:CRS84"
LICENSE_NAME = "CC BY 3.0 IGO"
LICENSE_URL = "http://creativecommons.org/licenses/by/3.0/igo/legalcode"
SOURCE_ATTRIBUTION = (
    "UN SALB / FAO GAUL edge-matched via HDX OCHA COD-AB Benin (cod-ab-ben)"
)

type Point2D = tuple[float, float]
type Ring2D = tuple[Point2D, ...]
type PolygonParts = tuple[tuple[Ring2D, tuple[Ring2D, ...]], ...]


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
    return tuple(points)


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


def _format_ring_lines(ring: Ring2D, *, indent: str) -> list[str]:
    """Format a tuple of ``(lon, lat)`` points deterministically for Ruff compliance."""
    lines = [f"{indent}("]
    inner = indent + "    "
    for lon, lat in ring:
        lines.append(f"{inner}({lon!r}, {lat!r}),")
    lines.append(f"{indent}),")
    return lines


def render_boundary_module(geojson_bytes: bytes) -> str:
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
    bbox = _compute_bbox(parts)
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
