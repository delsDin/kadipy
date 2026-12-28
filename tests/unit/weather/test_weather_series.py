"""Unit tests for ``kadi.weather.series.WeatherSeries`` immutability and coherence.

Covers ``FR-WE-74``, ``CC-05``, ``CC-06``, and the defensive tabular isolation
contract in ``docs/specifications/contracts/weather-contracts.md`` (§11).
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import ValidationError
from kadi.weather.location import Location
from kadi.weather.series import WeatherSeries


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "precip_mm": [0.0, np.nan, 4.5],
            "temp_min_c": [24.0, 24.5, 25.0],
            "temp_max_c": [32.0, 32.5, 33.0],
            "temp_mean_c": [28.0, 28.5, 29.0],
            "source": ["open-meteo", "open-meteo", "open-meteo"],
        },
        index=pd.date_range("2026-06-01", periods=3, freq="D", name="date"),
    )


def _sample_series(
    *,
    df: pd.DataFrame | None = None,
    simulated: bool = False,
    prov: tuple[ProvenanceEntry, ...] | None = None,
) -> WeatherSeries:
    frame = _sample_df() if df is None else df
    provenance = (
        (ProvenanceEntry("open-meteo", simulated, datetime(2026, 6, 4, tzinfo=UTC)),)
        if prov is None
        else prov
    )
    return WeatherSeries(
        data=frame,
        location=Location(lat=6.3654, lon=2.4183, name="Cotonou"),
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 3),
        source="open-meteo",
        unpublished_dates=(),
        filled_temp_gap_days=1,
        missing_precip_days=int(frame["precip_mm"].isna().sum())
        if "precip_mm" in frame.columns
        else 0,
        simulated=simulated,
        input_provenance=provenance,
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-74")
def test_weather_series_is_frozen_slotted_and_exposes_no_public_data_attr() -> None:
    """WeatherSeries is frozen/slotted and exposes tabular data only via to_dataframe()."""
    series = _sample_series()
    assert not hasattr(series, "data")

    for attr, value in (
        ("source", "other"),
        ("simulated", True),
        ("filled_temp_gap_days", 0),
        ("missing_precip_days", 0),
    ):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(series, attr, value)

    with pytest.raises((AttributeError, TypeError)):
        series.extra_field = 123  # type: ignore[attr-defined]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-74")
def test_weather_series_defensive_copies_isolate_constructor_and_reads() -> None:
    """Mutating constructor input or to_dataframe() copies never alters WeatherSeries."""
    original = _sample_df()
    series = _sample_series(df=original)

    # Mutating original caller frame after construction must not affect stored payload
    original.loc["2026-06-01", "precip_mm"] = 999.0
    original.loc["2026-06-01", "temp_min_c"] = -4.0

    copy1 = series.to_dataframe()
    assert copy1.loc["2026-06-01", "precip_mm"] == 0.0
    assert copy1.loc["2026-06-01", "temp_min_c"] == 24.0

    # Mutating copy1 must not affect copy2 or series
    copy1.loc["2026-06-03", "precip_mm"] = 1234.5
    copy2 = series.to_dataframe()
    assert copy1 is not copy2
    assert copy2.loc["2026-06-03", "precip_mm"] == 4.5


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-74")
def test_weather_series_value_equality_compares_metadata_and_tabular_content() -> None:
    """WeatherSeries equality compares all public fields and DataFrame contents including NaNs."""
    s1 = _sample_series()
    s2 = _sample_series()
    assert s1 == s2
    assert s1 is not s2

    df_diff = _sample_df()
    df_diff.loc["2026-06-03", "precip_mm"] = 5.0
    s_diff_data = _sample_series(df=df_diff)
    assert s1 != s_diff_data

    s_diff_sim = _sample_series(simulated=True)
    assert s1 != s_diff_sim
    assert (s1 == "not-a-series") is False


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
def test_weather_series_validates_metadata_and_coherence_invariants() -> None:
    """Invalid metadata or metadata/data mismatches raise ValidationError on construction."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    df = _sample_df()
    prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 4, tzinfo=UTC)),)
    sim_prov = (
        ProvenanceEntry(
            "kadi-synthetic-weather", True, datetime(2026, 6, 4, tzinfo=UTC)
        ),
    )

    base_kwargs = {
        "data": df,
        "location": loc,
        "start_date": date(2026, 6, 1),
        "end_date": date(2026, 6, 3),
        "source": "open-meteo",
        "unpublished_dates": (),
        "filled_temp_gap_days": 1,
        "missing_precip_days": 1,
        "simulated": False,
        "input_provenance": prov,
    }

    bad_cases: list[tuple[dict[str, object], str]] = [
        ({"data": "not-a-df"}, "data"),
        ({"location": "not-a-location"}, "location"),
        ({"start_date": datetime(2026, 6, 1)}, "start_date"),
        ({"end_date": "2026-06-03"}, "end_date"),
        ({"start_date": date(2026, 6, 5)}, "start_date"),
        ({"source": "   "}, "source"),
        ({"unpublished_dates": [date(2026, 6, 1)]}, "unpublished_dates"),
        ({"filled_temp_gap_days": -1}, "filled_temp_gap_days"),
        ({"filled_temp_gap_days": True}, "filled_temp_gap_days"),
        ({"filled_temp_gap_days": 10}, "filled_temp_gap_days"),
        ({"missing_precip_days": 0}, "missing_precip_days"),
        ({"simulated": "no"}, "simulated"),
        ({"input_provenance": list(prov)}, "input_provenance"),
        ({"simulated": False, "input_provenance": sim_prov}, "simulated"),
        ({"data": df.reset_index(drop=True)}, "data"),
        (
            {
                "data": df.set_axis(
                    pd.DatetimeIndex([pd.NaT, "2026-06-02", "2026-06-03"])
                )
            },
            "data",
        ),
        ({"start_date": date(2026, 6, 2)}, "data"),
        (
            {
                "data": pd.DataFrame(),
                "filled_temp_gap_days": 1,
                "missing_precip_days": 0,
            },
            "filled_temp_gap_days",
        ),
        (
            {
                "data": pd.DataFrame(),
                "filled_temp_gap_days": 0,
                "missing_precip_days": 1,
            },
            "missing_precip_days",
        ),
    ]

    for overrides, expected_arg in bad_cases:
        kwargs = {**base_kwargs, **overrides}
        with pytest.raises(ValidationError) as exc_info:
            WeatherSeries(**kwargs)  # type: ignore[arg-type]
        assert exc_info.value.argument == expected_arg

    # Empty DataFrame with zero counters is valid, and temp-only DataFrame without precip_mm is valid.
    empty_series = WeatherSeries(
        **{
            **base_kwargs,
            "data": pd.DataFrame(),
            "filled_temp_gap_days": 0,
            "missing_precip_days": 0,
        }  # type: ignore[arg-type]
    )
    assert empty_series.to_dataframe().empty

    temp_only_df = df.drop(columns=["precip_mm"])
    temp_only = WeatherSeries(
        **{
            **base_kwargs,
            "data": temp_only_df,
            "missing_precip_days": 0,
        }  # type: ignore[arg-type]
    )
    assert "precip_mm" not in temp_only.to_dataframe().columns


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.requirement("FR-WE-20")
def test_weather_series_rejects_invalid_index_structures_and_preserves_caller_df() -> (
    None
):
    """WeatherSeries rejects duplicate, unsorted, discontinuous, NaT, and out-of-bounds indices without mutating input."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 10, tzinfo=UTC)),)

    def _frame(dates: list[object]) -> pd.DataFrame:
        n = len(dates)
        return pd.DataFrame(
            {
                "precip_mm": [0.0] * n,
                "temp_min_c": [24.0] * n,
                "temp_max_c": [32.0] * n,
                "temp_mean_c": [28.0] * n,
                "source": ["open-meteo"] * n,
            },
            index=pd.DatetimeIndex(dates, name="date"),
        )

    invalid_cases: list[tuple[str, pd.DataFrame, date, date]] = [
        (
            "duplicate_exact_dates",
            _frame(["2026-06-01", "2026-06-02", "2026-06-02"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "duplicate_same_calendar_day_subdaily",
            _frame(["2026-06-01 00:00", "2026-06-01 12:00"]),
            date(2026, 6, 1),
            date(2026, 6, 2),
        ),
        (
            "duplicate_same_benin_day_from_utc_tz",
            _frame(["2026-06-01T23:30:00Z", "2026-06-02T00:30:00Z"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "zero_column_frame_unsorted_index",
            pd.DataFrame(
                index=pd.DatetimeIndex(["2026-06-03", "2026-06-01"], name="date")
            ),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "unsorted_descending_dates",
            _frame(["2026-06-03", "2026-06-02", "2026-06-01"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "unsorted_swapped_dates",
            _frame(["2026-06-01", "2026-06-03", "2026-06-02"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "missing_day_discontinuous",
            _frame(["2026-06-01", "2026-06-03", "2026-06-04"]),
            date(2026, 6, 1),
            date(2026, 6, 4),
        ),
        (
            "contains_nat",
            _frame(["2026-06-01", pd.NaT, "2026-06-03"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "exceeds_start_date_bound",
            _frame(["2026-05-31", "2026-06-01", "2026-06-02"]),
            date(2026, 6, 1),
            date(2026, 6, 3),
        ),
        (
            "exceeds_end_date_bound",
            _frame(["2026-06-01", "2026-06-02", "2026-06-03"]),
            date(2026, 6, 1),
            date(2026, 6, 2),
        ),
    ]

    for label, bad_df, s_date, e_date in invalid_cases:
        snapshot = bad_df.copy(deep=True)
        with pytest.raises(ValidationError) as exc_info:
            WeatherSeries(
                data=bad_df,
                location=loc,
                start_date=s_date,
                end_date=e_date,
                source="open-meteo",
                unpublished_dates=(),
                filled_temp_gap_days=0,
                missing_precip_days=0,
                simulated=False,
                input_provenance=prov,
            )
        assert exc_info.value.argument == "data", label
        pd.testing.assert_frame_equal(bad_df, snapshot)

    # Valid sorted, continuous daily index (including leap day) succeeds without mutating caller df.
    valid_leap = _frame(["2024-02-28", "2024-02-29", "2024-03-01"])
    valid_snapshot = valid_leap.copy(deep=True)
    series = WeatherSeries(
        data=valid_leap,
        location=loc,
        start_date=date(2024, 2, 28),
        end_date=date(2024, 3, 1),
        source="open-meteo",
        unpublished_dates=(),
        filled_temp_gap_days=0,
        missing_precip_days=0,
        simulated=False,
        input_provenance=prov,
    )
    pd.testing.assert_frame_equal(valid_leap, valid_snapshot)
    assert len(series.to_dataframe()) == 3

    # Continuous subset within [start_date, end_date] (for example trailing unpublished dates) is valid.
    subset_df = _frame(["2026-06-01", "2026-06-02"])
    subset_series = WeatherSeries(
        data=subset_df,
        location=loc,
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 3),
        source="chirps",
        unpublished_dates=(date(2026, 6, 3),),
        filled_temp_gap_days=0,
        missing_precip_days=0,
        simulated=False,
        input_provenance=prov,
    )
    assert len(subset_series.to_dataframe()) == 2
