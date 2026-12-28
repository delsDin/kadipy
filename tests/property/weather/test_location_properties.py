"""Property-based tests for ``kadi.weather.location`` invariants.

Uses Hypothesis with fixed deterministic profiles to verify coordinate bounds,
static agroclimatic zoning, boundary vertex inclusion, and determinism
(``FR-WE-01``, ``FR-WE-02``, ``FR-WE-03``, ``FR-WE-04``).
"""

from __future__ import annotations

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.errors import ValidationError
from kadi.weather import Location
from kadi.weather._benin_boundary import BENIN_ADM0_BBOX, BENIN_ADM0_RINGS

_MIN_LON, _MIN_LAT, _MAX_LON, _MAX_LAT = BENIN_ADM0_BBOX
_RING = BENIN_ADM0_RINGS[0]


@pytest.mark.property
@pytest.mark.requirement("FR-WE-01")
@settings(max_examples=100, derandomize=True)
@given(
    lat=st.one_of(
        st.floats(max_value=-90.0001, allow_nan=False, allow_infinity=False),
        st.floats(min_value=90.0001, allow_nan=False, allow_infinity=False),
        st.just(float("nan")),
        st.just(float("inf")),
        st.just(float("-inf")),
    ),
    lon=st.floats(
        min_value=-180.0, max_value=180.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_invalid_latitude_always_raises_validation_error(
    lat: float, lon: float
) -> None:
    """Any non-finite or out-of-WGS84 latitude always raises ValidationError(argument='lat')."""
    with pytest.raises(ValidationError) as exc_info:
        Location(lat=lat, lon=lon)
    assert exc_info.value.argument == "lat"


@pytest.mark.property
@pytest.mark.requirement("FR-WE-02")
@settings(max_examples=100, derandomize=True)
@given(
    lat=st.floats(
        min_value=-90.0, max_value=90.0, allow_nan=False, allow_infinity=False
    ),
    lon=st.floats(
        min_value=-180.0, max_value=180.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_outside_benin_envelope_always_rejected(
    lat: float, lon: float
) -> None:
    """Every WGS84 point strictly outside the Benin envelope is always rejected."""
    if _MIN_LAT <= lat <= _MAX_LAT and _MIN_LON <= lon <= _MAX_LON:
        return
    with pytest.raises(ValidationError):
        Location(lat=lat, lon=lon)


@pytest.mark.property
@pytest.mark.requirement("FR-WE-02")
@pytest.mark.requirement("FR-WE-03")
@settings(max_examples=150, derandomize=True)
@given(
    lat=st.floats(
        min_value=_MIN_LAT, max_value=_MAX_LAT, allow_nan=False, allow_infinity=False
    ),
    lon=st.floats(
        min_value=_MIN_LON, max_value=_MAX_LON, allow_nan=False, allow_infinity=False
    ),
)
def test_property_valid_benin_points_are_deterministic_and_follow_zoning(
    lat: float, lon: float
) -> None:
    """Any accepted Benin point is deterministic and obeys the exact 7.5/9.0 zoning rule."""
    try:
        loc_a = Location(lat=lat, lon=lon)
    except ValidationError:
        return

    loc_b = Location(lat=lat, lon=lon)
    assert loc_a == loc_b
    assert math.isfinite(loc_a.lat) and math.isfinite(loc_a.lon)

    if lat < 7.5:
        assert (loc_a.zone, loc_a.regime) == ("south", "bimodal")
    elif lat < 9.0:
        assert (loc_a.zone, loc_a.regime) == ("centre", "transitional")
    else:
        assert (loc_a.zone, loc_a.regime) == ("north", "unimodal")


@pytest.mark.property
@pytest.mark.requirement("FR-WE-02")
@settings(max_examples=150, derandomize=True)
@given(vertex_idx=st.integers(min_value=0, max_value=len(_RING) - 1))
def test_property_every_adm0_boundary_vertex_is_covered(vertex_idx: int) -> None:
    """Every vertex of the Benin ADM0 boundary ring is accepted under covers semantics."""
    lon, lat = _RING[vertex_idx]
    loc = Location(lat=lat, lon=lon)
    assert loc.lat == lat
    assert loc.lon == lon
