"""Validated Benin geographic location and static agroclimatic zoning.

Provides the immutable :class:`Location` model validated against the official
UN SALB / HDX COD-AB Benin national ADM0 boundary (``CRS84``, ``CC BY 3.0 IGO``)
using a pure-Python ``covers`` predicate with zero buffer, zero ``shapely``
dependency, and zero filesystem or network I/O at import or construction time
(``CC-07``, ``FR-WE-01`` to ``FR-WE-04``, ``FR-WE-70``).
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass, field
from typing import Literal

from kadi.errors import ValidationError
from kadi.weather._benin_boundary import (
    BENIN_ADM0_BBOX,
    BENIN_ADM0_HOLES,
    BENIN_ADM0_RINGS,
    BENIN_ADM0_Y_STRIPS,
)

__all__ = [
    "AgroclimaticZone",
    "Location",
    "RainfallRegime",
]

type AgroclimaticZone = Literal["south", "centre", "north"]
type RainfallRegime = Literal["bimodal", "transitional", "unimodal"]
type _Point2D = tuple[float, float]
type _Ring2D = tuple[_Point2D, ...]

_SOUTH_CENTRE_LAT_THRESHOLD = 7.5
_CENTRE_NORTH_LAT_THRESHOLD = 9.0
_SEGMENT_EPS = 1e-12


def _validate_coordinate(
    value: object,
    *,
    argument: Literal["lat", "lon"],
    min_value: float,
    max_value: float,
) -> float:
    """Validate a WGS84 decimal-degree coordinate before spatial checks."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValidationError(
            f"Location '{argument}' must be a finite real number, got {type(value).__name__}.",
            argument=argument,
        )
    coord = float(value)
    if not math.isfinite(coord):
        raise ValidationError(
            f"Location '{argument}' must be finite, got {coord!r}.",
            argument=argument,
        )
    if not (min_value <= coord <= max_value):
        raise ValidationError(
            f"Location '{argument}' must be within [{min_value}, {max_value}] WGS84 degrees, "
            f"got {coord}.",
            argument=argument,
        )
    return coord


def _point_on_segment(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> bool:
    """Return ``True`` when ``(px, py)`` lies on the closed segment ``AB``."""
    if px < min(ax, bx) - _SEGMENT_EPS or px > max(ax, bx) + _SEGMENT_EPS:
        return False
    if py < min(ay, by) - _SEGMENT_EPS or py > max(ay, by) + _SEGMENT_EPS:
        return False
    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return math.hypot(px - ax, py - ay) <= _SEGMENT_EPS
    cross = dx * (py - ay) - dy * (px - ax)
    return (cross * cross) <= (_SEGMENT_EPS * _SEGMENT_EPS * seg_len_sq)


def _classify_point_against_edges(
    px: float,
    py: float,
    ring: _Ring2D,
    edge_indices: range | tuple[int, ...],
) -> int:
    """Classify a point against selected edges of a closed linear ring.

    Returns:
        ``0`` if strictly outside, ``1`` if on the boundary, ``2`` if strictly inside.
    """
    inside = False
    py_lo = py - _SEGMENT_EPS
    py_hi = py + _SEGMENT_EPS
    for idx in edge_indices:
        ax, ay = ring[idx]
        bx, by = ring[idx + 1]
        if (ay < py_lo and by < py_lo) or (ay > py_hi and by > py_hi):
            continue
        if _point_on_segment(px, py, ax, ay, bx, by):
            return 1
        if (ay > py) != (by > py):
            x_intersect = ax + (py - ay) * (bx - ax) / (by - ay)
            if px < x_intersect:
                inside = not inside
    return 2 if inside else 0


def _classify_point_in_ring(px: float, py: float, ring: _Ring2D) -> int:
    """Classify a point relative to a closed linear ring.

    Returns:
        ``0`` if strictly outside, ``1`` if on the boundary, ``2`` if strictly inside.
    """
    return _classify_point_against_edges(px, py, ring, range(len(ring) - 1))


def _polygon_covers_point(
    lon: float,
    lat: float,
    exterior: _Ring2D,
    holes: tuple[_Ring2D, ...],
    *,
    edge_indices: tuple[int, ...] | None = None,
) -> bool:
    """Return ``True`` when a single polygon part covers ``(lon, lat)``."""
    ext_state = (
        _classify_point_against_edges(lon, lat, exterior, edge_indices)
        if edge_indices is not None
        else _classify_point_in_ring(lon, lat, exterior)
    )
    if ext_state == 0:
        return False
    if ext_state == 1:
        return True
    return all(_classify_point_in_ring(lon, lat, hole) != 2 for hole in holes)


def _is_within_benin_adm0(lon: float, lat: float) -> bool:
    """Return ``True`` if ``(lon, lat)`` is covered by the Benin national ADM0 polygon."""
    min_lon, min_lat, max_lon, max_lat = BENIN_ADM0_BBOX
    if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
        return False
    lat_span = max_lat - min_lat
    for exterior, holes, y_strips in zip(
        BENIN_ADM0_RINGS, BENIN_ADM0_HOLES, BENIN_ADM0_Y_STRIPS, strict=True
    ):
        strip_idx = min(
            int((lat - min_lat) / lat_span * len(y_strips)),
            len(y_strips) - 1,
        )
        if _polygon_covers_point(
            lon, lat, exterior, holes, edge_indices=y_strips[strip_idx]
        ):
            return True
    return False


def _classify_zone_and_regime(lat: float) -> tuple[AgroclimaticZone, RainfallRegime]:
    """Compute the static agroclimatic zone and rainfall regime from latitude."""
    if lat < _SOUTH_CENTRE_LAT_THRESHOLD:
        return ("south", "bimodal")
    if lat < _CENTRE_NORTH_LAT_THRESHOLD:
        return ("centre", "transitional")
    return ("north", "unimodal")


@dataclass(frozen=True, slots=True)
class Location:
    """Immutable geographic locality within the Benin national ADM0 boundary.

    Validates WGS84 coordinates against the compiled UN SALB / HDX ``cod-ab-ben``
    Benin ADM0 polygon using pure-Python ``covers`` semantics (zero buffer, zero
    runtime file I/O) and derives static agroclimatic ``zone`` and ``regime``
    from latitude.

    Attributes:
        lat: Latitude in WGS84 decimal degrees.
        lon: Longitude in WGS84 decimal degrees.
        name: Optional human-readable locality label.
        zone: Static agroclimatic zone (``"south"``, ``"centre"``, or ``"north"``).
        regime: Static rainfall regime (``"bimodal"``, ``"transitional"``, or ``"unimodal"``).

    Example:
        >>> loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
        >>> (loc.zone, loc.regime)
        ('south', 'bimodal')
        >>> parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")
        >>> (parakou.zone, parakou.regime)
        ('north', 'unimodal')
    """

    lat: float
    lon: float
    name: str | None = None
    zone: AgroclimaticZone = field(init=False)
    regime: RainfallRegime = field(init=False)

    def __post_init__(self) -> None:
        """Validate coordinates against WGS84 and Benin ADM0, then derive zoning."""
        lat_val = _validate_coordinate(
            self.lat, argument="lat", min_value=-90.0, max_value=90.0
        )
        lon_val = _validate_coordinate(
            self.lon, argument="lon", min_value=-180.0, max_value=180.0
        )
        if self.name is not None and not isinstance(self.name, str):
            raise ValidationError(
                f"Location 'name' must be a string or None, got {type(self.name).__name__}.",
                argument="name",
            )
        if not _is_within_benin_adm0(lon_val, lat_val):
            _, min_lat, _, max_lat = BENIN_ADM0_BBOX
            failing_arg: Literal["lat", "lon"] = (
                "lat" if (lat_val < min_lat or lat_val > max_lat) else "lon"
            )
            raise ValidationError(
                f"Coordinates (lat={lat_val}, lon={lon_val}) lie outside the "
                "Benin national boundary (WGS84 ADM0 study area).",
                argument=failing_arg,
            )

        zone, regime = _classify_zone_and_regime(lat_val)
        object.__setattr__(self, "lat", lat_val)
        object.__setattr__(self, "lon", lon_val)
        object.__setattr__(self, "zone", zone)
        object.__setattr__(self, "regime", regime)
