"""Property-based tests for daily weather series continuity and invariants.

Covers ``FR-WE-20``, ``FR-WE-21`` (``CR-0003`` / ``DC-WE-05``), ``FR-WE-22``,
``FR-WE-23``, ``FR-WE-24``, ``FR-WE-74``, and ``CC-05``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi._types import ProvenanceEntry
from kadi.weather.location import Location
from kadi.weather.series import (
    build_daily_series,
    merge_precipitation_series,
    validate_weather_series,
)

_PARAKOU = Location(lat=9.3372, lon=2.6303, name="Parakou")
_PROV = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 15, tzinfo=UTC)),)


@st.composite
def _valid_weather_observations(draw: st.DrawFn) -> tuple[date, date, pd.DataFrame]:
    """Generate a valid subset of daily observations over a random date window."""
    start = draw(st.dates(min_value=date(2000, 1, 1), max_value=date(2028, 1, 1)))
    span = draw(st.integers(min_value=1, max_value=25))
    end = start + timedelta(days=span - 1)

    keep_mask = draw(st.lists(st.booleans(), min_size=span, max_size=span))
    rows: list[dict[str, object]] = []
    for idx, keep in enumerate(keep_mask):
        if not keep:
            continue
        day = start + timedelta(days=idx)
        tmin = draw(
            st.one_of(
                st.none(),
                st.floats(
                    min_value=-5.0,
                    max_value=45.0,
                    allow_nan=False,
                    allow_infinity=False,
                ),
            )
        )
        if tmin is None:
            tmax = draw(
                st.one_of(
                    st.none(),
                    st.floats(
                        min_value=-5.0,
                        max_value=55.0,
                        allow_nan=False,
                        allow_infinity=False,
                    ),
                )
            )
        else:
            tmax = draw(
                st.one_of(
                    st.none(),
                    st.floats(
                        min_value=tmin,
                        max_value=55.0,
                        allow_nan=False,
                        allow_infinity=False,
                    ),
                )
            )
        precip = draw(
            st.one_of(
                st.none(),
                st.just(0.0),
                st.floats(
                    min_value=0.0,
                    max_value=300.0,
                    allow_nan=False,
                    allow_infinity=False,
                ),
            )
        )
        rows.append(
            {
                "date": day.isoformat(),
                "temp_min_c": tmin,
                "temp_max_c": tmax,
                "precip_mm": precip,
            }
        )

    if rows:
        df = pd.DataFrame(rows)
    else:
        df = pd.DataFrame(columns=["date", "temp_min_c", "temp_max_c", "precip_mm"])
    return start, end, df


@pytest.mark.property
@pytest.mark.requirement("FR-WE-20")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-24")
@pytest.mark.requirement("FR-WE-74")
@settings(max_examples=60, deadline=None)
@given(sample=_valid_weather_observations())
def test_property_daily_series_continuity_non_imputation_and_non_mutation(
    sample: tuple[date, date, pd.DataFrame],
) -> None:
    """build_daily_series guarantees exact daily continuity, NaN precip retention, and purity."""
    start, end, raw = sample
    snapshot = raw.copy(deep=True)

    series = build_daily_series(
        raw,
        _PARAKOU,
        start=start,
        end=end,
        source="open-meteo",
        provenance=_PROV,
    )
    # Input DataFrame is never mutated.
    pd.testing.assert_frame_equal(raw, snapshot)

    df = series.to_dataframe()
    expected_days = (end - start).days + 1
    assert len(df) == expected_days
    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.name == "date"
    assert df.index.is_monotonic_increasing
    assert not df.index.has_duplicates
    assert df.index[0].date() == start
    assert df.index[-1].date() == end
    if expected_days > 1:
        diffs = df.index.to_series().diff().dropna()
        assert (diffs == pd.Timedelta(days=1)).all()

    # Exact missing_precip_days and zero precipitation imputation (CR-0003 / DC-WE-05).
    raw_valid = validate_weather_series(raw)
    reindexed_precip = raw_valid["precip_mm"].reindex(df.index)
    assert (df["precip_mm"].isna() == reindexed_precip.isna()).all()
    assert series.missing_precip_days == int(df["precip_mm"].isna().sum())
    assert 0 <= series.filled_temp_gap_days <= expected_days

    # Measured 0.0 mm is preserved intact.
    zero_mask = reindexed_precip == 0.0
    if zero_mask.any():
        assert (df.loc[zero_mask, "precip_mm"] == 0.0).all()

    # temp_mean_c equals (temp_min_c + temp_max_c) / 2.0 everywhere.
    both_finite = df["temp_min_c"].notna() & df["temp_max_c"].notna()
    if both_finite.any():
        expected_mean = (
            df.loc[both_finite, "temp_min_c"] + df.loc[both_finite, "temp_max_c"]
        ) / 2.0
        np.testing.assert_allclose(
            df.loc[both_finite, "temp_mean_c"].to_numpy(),
            expected_mean.to_numpy(),
        )
    assert df.loc[~both_finite, "temp_mean_c"].isna().all()


@pytest.mark.property
@pytest.mark.requirement("FR-WE-23")
@pytest.mark.requirement("CC-05")
@settings(max_examples=40, deadline=None)
@given(
    p_vals=st.lists(
        st.one_of(
            st.none(),
            st.floats(
                min_value=0.0, max_value=150.0, allow_nan=False, allow_infinity=False
            ),
        ),
        min_size=1,
        max_size=15,
    ),
    s_vals=st.lists(
        st.one_of(
            st.none(),
            st.floats(
                min_value=0.0, max_value=150.0, allow_nan=False, allow_infinity=False
            ),
        ),
        min_size=1,
        max_size=15,
    ),
    sim_p=st.booleans(),
    sim_s=st.booleans(),
)
def test_property_merge_precipitation_series_preserves_priority_nan_and_viral_simulated(
    p_vals: list[float | None],
    s_vals: list[float | None],
    sim_p: bool,
    sim_s: bool,
) -> None:
    """merge_precipitation_series prefers primary, preserves mutual NaNs, and propagates simulated."""
    n = min(len(p_vals), len(s_vals))
    p_slice = p_vals[:n]
    s_slice = s_vals[:n]
    dates = pd.date_range("2026-06-01", periods=n, freq="D")
    ts = datetime(2026, 7, 1, tzinfo=UTC)

    primary = build_daily_series(
        pd.DataFrame(
            {
                "temp_min_c": [np.nan] * n,
                "temp_max_c": [np.nan] * n,
                "precip_mm": p_slice,
            },
            index=dates,
        ),
        _PARAKOU,
        start=dates[0],
        end=dates[-1],
        source="chirps",
        provenance=(ProvenanceEntry("chirps", sim_p, ts),),
        simulated=sim_p,
    )
    secondary = build_daily_series(
        pd.DataFrame(
            {
                "temp_min_c": [23.0] * n,
                "temp_max_c": [33.0] * n,
                "precip_mm": s_slice,
            },
            index=dates,
        ),
        _PARAKOU,
        start=dates[0],
        end=dates[-1],
        source="open-meteo",
        provenance=(ProvenanceEntry("open-meteo", sim_s, ts),),
        simulated=sim_s,
    )

    merged = merge_precipitation_series(primary, secondary)
    df = merged.to_dataframe()
    assert merged.simulated is (sim_p or sim_s)
    assert len(merged.input_provenance) == 2

    for idx in range(n):
        p_val = p_slice[idx]
        s_val = s_slice[idx]
        if p_val is not None:
            assert df["precip_mm"].iloc[idx] == pytest.approx(p_val)
            assert df["source"].iloc[idx] == "chirps"
        elif s_val is not None:
            assert df["precip_mm"].iloc[idx] == pytest.approx(s_val)
            assert df["source"].iloc[idx] == "open-meteo"
        else:
            assert np.isnan(df["precip_mm"].iloc[idx])
            assert df["source"].iloc[idx] == "open-meteo"


@pytest.mark.property
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-23")
@settings(max_examples=40, deadline=None)
@given(
    n=st.integers(min_value=3, max_value=15),
    data=st.data(),
)
def test_property_merge_filled_temp_gap_days_equals_distinct_union(
    n: int,
    data: st.DataObject,
) -> None:
    """Merged filled_temp_gap_days always equals the exact cardinality of distinct interpolated days."""
    p_missing = data.draw(st.lists(st.booleans(), min_size=n, max_size=n))
    s_missing = data.draw(st.lists(st.booleans(), min_size=n, max_size=n))
    dates = pd.date_range("2026-06-01", periods=n, freq="D")
    ts = datetime(2026, 7, 1, tzinfo=UTC)

    def _build(missing_mask: list[bool], src: str) -> object:
        tmin = [np.nan if m else 23.0 for m in missing_mask]
        tmax = [np.nan if m else 33.0 for m in missing_mask]
        return build_daily_series(
            pd.DataFrame(
                {"temp_min_c": tmin, "temp_max_c": tmax, "precip_mm": [2.0] * n},
                index=dates,
            ),
            _PARAKOU,
            start=dates[0],
            end=dates[-1],
            source=src,
            provenance=(ProvenanceEntry(src, False, ts),),
        )

    s1 = _build(p_missing, "chirps")
    s2 = _build(s_missing, "open-meteo")
    merged = merge_precipitation_series(s1, s2)  # type: ignore[arg-type]

    assert s1._filled_temp_gap_dates is not None  # type: ignore[attr-defined]
    assert s2._filled_temp_gap_dates is not None  # type: ignore[attr-defined]
    expected_union = s1._filled_temp_gap_dates | s2._filled_temp_gap_dates  # type: ignore[attr-defined]
    assert merged.filled_temp_gap_days == len(expected_union)
    assert 0 <= merged.filled_temp_gap_days <= n
