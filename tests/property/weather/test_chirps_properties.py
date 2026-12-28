"""Hypothesis property-based tests for CHIRPS v3.0 lag/pixel rules and WRB soil mapping.

Covers ``FR-WE-12``, ``FR-WE-21`` (``CR-0003`` / ``DC-WE-05``), and ``FR-WE-53``.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.weather.providers import (
    WRB_TO_SOIL_CLASS,
    _is_chirps_date_published,
    _map_wrb_to_soil_class,
    _normalize_chirps_pixel,
    _partition_chirps_dates,
)

_DATES = st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31))


@pytest.mark.property
@pytest.mark.requirement("FR-WE-12")
@settings(max_examples=80, deadline=None)
@given(
    start_d=_DATES,
    span_days=st.integers(min_value=0, max_value=90),
    ref_d=_DATES,
    lag_days=st.integers(min_value=0, max_value=60),
)
def test_property_chirps_publication_partition_is_contiguous_and_monotonic(
    start_d: date,
    span_days: int,
    ref_d: date,
    lag_days: int,
) -> None:
    """Published and unpublished CHIRPS dates form a disjoint contiguous partition of [start, end]."""
    end_d = start_d + timedelta(days=span_days)
    published, unpublished = _partition_chirps_dates(
        start_d, end_d, reference_day=ref_d, lag_days=lag_days
    )
    assert len(published) + len(unpublished) == span_days + 1
    assert set(published).isdisjoint(set(unpublished))
    assert published + list(unpublished) == [
        start_d + timedelta(days=k) for k in range(span_days + 1)
    ]
    # Monotonicity: advancing reference_day never turns a published day unpublished.
    later = ref_d + timedelta(days=1)
    for d in published:
        assert _is_chirps_date_published(d, reference_day=later, lag_days=lag_days)


@pytest.mark.property
@pytest.mark.requirement("FR-WE-21")
@settings(max_examples=100, deadline=None)
@given(
    raw=st.one_of(
        st.just(math.nan),
        st.floats(
            min_value=-10_000.0,
            max_value=1_000.0,
            allow_nan=False,
            allow_infinity=False,
        ),
    ),
    nodata=st.one_of(st.none(), st.just(-9999.0), st.just(-999.0)),
)
def test_property_chirps_pixel_normalization_never_turns_nodata_or_negative_into_zero(
    raw: float,
    nodata: float | None,
) -> None:
    """Negative and NoData CHIRPS values always become NaN; non-negative values are preserved."""
    out = _normalize_chirps_pixel(raw, nodata)
    if (
        math.isnan(raw)
        or raw < 0.0
        or (nodata is not None and math.isclose(raw, nodata, abs_tol=1e-6))
    ):
        assert math.isnan(out)
    else:
        assert math.isfinite(out)
        assert out >= 0.0
        assert out == (0.0 if raw == 0.0 else raw)


@pytest.mark.property
@pytest.mark.requirement("FR-WE-53")
@settings(max_examples=60, deadline=None)
@given(
    wrb_key=st.sampled_from(sorted(WRB_TO_SOIL_CLASS)),
    plural=st.booleans(),
    prefix=st.sampled_from(["", "Haplic ", "Plinthic ", "Ferric "]),
    upper=st.booleans(),
)
def test_property_wrb_mapping_is_case_plural_and_qualifier_invariant(
    wrb_key: str,
    plural: bool,
    prefix: str,
    upper: bool,
) -> None:
    """Every canonical WRB group maps identically across singular/plural, case, and qualifiers."""
    label = f"{prefix}{wrb_key}{'s' if plural else ''}"
    if upper:
        label = label.upper()
    assert _map_wrb_to_soil_class(label) == WRB_TO_SOIL_CLASS[wrb_key]
