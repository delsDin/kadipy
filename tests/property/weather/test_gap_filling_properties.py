"""Property-based tests for bounded temperature gap interpolation (FR-WE-21, DC-WE-05).

Verifies that interior runs of length ``1..max_gap_days`` are interpolated
strictly within flanking bounds, runs ``> max_gap_days`` and edge gaps stay
100 % ``NaN``, precipitation is never imputed, and ``filled_temp_gap_days``
matches the exact count of distinct interpolated calendar days.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi._types import ProvenanceEntry
from kadi.weather.location import Location
from kadi.weather.series import build_daily_series

_COTONOU = Location(lat=6.3654, lon=2.4183, name="Cotonou")
_PROV = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 20, tzinfo=UTC)),)


def _find_nan_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Return ``(start, end_exclusive)`` intervals of contiguous ``True`` entries."""
    runs: list[tuple[int, int]] = []
    idx = 0
    n = mask.size
    while idx < n:
        if not mask[idx]:
            idx += 1
            continue
        end = idx
        while end < n and mask[end]:
            end += 1
        runs.append((idx, end))
        idx = end
    return runs


@pytest.mark.property
@pytest.mark.requirement("FR-WE-21")
@settings(max_examples=75, deadline=None)
@given(
    n=st.integers(min_value=1, max_value=30),
    max_gap_days=st.integers(min_value=0, max_value=5),
    data=st.data(),
)
def test_property_bounded_interior_temperature_gap_interpolation_invariants(
    n: int,
    max_gap_days: int,
    data: st.DataObject,
) -> None:
    """Only interior runs <= max_gap_days are filled; longer and edge runs stay entirely NaN."""
    tmin_raw = np.array(
        data.draw(
            st.lists(
                st.one_of(
                    st.just(np.nan),
                    st.floats(
                        min_value=-5.0,
                        max_value=35.0,
                        allow_nan=False,
                        allow_infinity=False,
                    ),
                ),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    tmax_offsets = np.array(
        data.draw(
            st.lists(
                st.one_of(
                    st.just(np.nan),
                    st.floats(
                        min_value=0.0,
                        max_value=20.0,
                        allow_nan=False,
                        allow_infinity=False,
                    ),
                ),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    # Ensure valid observed thermal order where both tmin and tmax are finite.
    tmax_raw = np.where(
        np.isnan(tmax_offsets),
        np.nan,
        np.where(
            np.isnan(tmin_raw), 25.0 + tmax_offsets * 0.5, tmin_raw + tmax_offsets
        ),
    )
    precip_raw = np.array(
        data.draw(
            st.lists(
                st.one_of(
                    st.just(np.nan),
                    st.just(0.0),
                    st.floats(
                        min_value=0.0,
                        max_value=200.0,
                        allow_nan=False,
                        allow_infinity=False,
                    ),
                ),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )

    dates = pd.date_range("2026-06-01", periods=n, freq="D")
    raw_df = pd.DataFrame(
        {
            "temp_min_c": tmin_raw,
            "temp_max_c": tmax_raw,
            "precip_mm": precip_raw,
        },
        index=dates,
    )

    series = build_daily_series(
        raw_df,
        _COTONOU,
        start=dates[0],
        end=dates[-1],
        source="open-meteo",
        provenance=_PROV,
        max_gap_days=max_gap_days,
    )
    df = series.to_dataframe()

    # Precipitation is never altered or imputed.
    np.testing.assert_array_equal(
        np.isnan(df["precip_mm"].to_numpy()),
        np.isnan(precip_raw),
    )
    assert series.missing_precip_days == int(np.isnan(precip_raw).sum())

    expected_filled_days = np.zeros(n, dtype=bool)
    for col, orig in (("temp_min_c", tmin_raw), ("temp_max_c", tmax_raw)):
        out = df[col].to_numpy()
        # Observed values remain bit-identical.
        obs_mask = ~np.isnan(orig)
        np.testing.assert_array_equal(out[obs_mask], orig[obs_mask])

        for run_start, run_end in _find_nan_runs(np.isnan(orig)):
            run_len = run_end - run_start
            is_interior = run_start > 0 and run_end < n
            if is_interior and 1 <= run_len <= max_gap_days:
                expected_filled_days[run_start:run_end] = True
                assert not np.isnan(out[run_start:run_end]).any()
                low = min(orig[run_start - 1], orig[run_end])
                high = max(orig[run_start - 1], orig[run_end])
                assert (out[run_start:run_end] >= low - 1e-12).all()
                assert (out[run_start:run_end] <= high + 1e-12).all()
            else:
                assert np.isnan(out[run_start:run_end]).all()

    assert series.filled_temp_gap_days == int(np.count_nonzero(expected_filled_days))
