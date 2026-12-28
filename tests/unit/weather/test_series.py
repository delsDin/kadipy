"""Unit tests for ``validate_weather_series``, ``build_daily_series``, and ``merge_precipitation_series``.

Covers ``FR-WE-20``, ``FR-WE-21`` (``CR-0003`` / ``DC-WE-05``), ``FR-WE-22``,
``FR-WE-23`` (pure series contract), ``FR-WE-24``, ``CC-05``, ``CC-06``,
``CC-12``, and ``CC-13``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import ValidationError
from kadi.weather.location import Location
from kadi.weather.series import (
    build_daily_series,
    merge_precipitation_series,
    validate_weather_series,
)


@pytest.fixture
def parakou() -> Location:
    """Validated North Benin locality."""
    return Location(lat=9.3372, lon=2.6303, name="Parakou")


@pytest.fixture
def sample_provenance() -> tuple[ProvenanceEntry, ...]:
    """Single non-simulated Open-Meteo provenance record."""
    return (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 10, tzinfo=UTC)),)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-22")
@pytest.mark.requirement("CC-12")
def test_validate_weather_series_normalizes_dates_sorts_and_never_mutates_input() -> (
    None
):
    """validate_weather_series sorts ascending, normalizes tz to Benin, and preserves input."""
    raw = pd.DataFrame(
        {
            "date": ["2026-06-03", "2026-06-01", "2026-06-02"],
            "temp_min_c": [-5.0, 23.0, np.nan],
            "temp_max_c": [55.0, 33.0, np.nan],
            "precip_mm": [0.0, 12.5, np.nan],
            "precip_prob_pct": [0.0, 100.0, np.nan],
            "source": ["open-meteo", "open-meteo", "open-meteo"],
        }
    )
    snapshot = raw.copy(deep=True)
    validated = validate_weather_series(raw)

    pd.testing.assert_frame_equal(raw, snapshot)
    assert isinstance(validated.index, pd.DatetimeIndex)
    assert validated.index.name == "date"
    assert validated.index.tz is None
    assert list(validated.index.strftime("%Y-%m-%d")) == [
        "2026-06-01",
        "2026-06-02",
        "2026-06-03",
    ]
    assert validated["precip_mm"].dtype == np.float64
    assert validated["temp_min_c"].dtype == np.float64
    assert np.isnan(validated.loc["2026-06-02", "precip_mm"])

    # Timezone-aware UTC index converts to Africa/Porto-Novo (UTC+1) civil calendar dates.
    tz_df = pd.DataFrame(
        {
            "temp_min_c": [24.0, 25.0],
            "temp_max_c": [32.0, 33.0],
            "precip_mm": [0.0, 1.0],
        },
        index=pd.DatetimeIndex(["2026-06-01T22:00:00Z", "2026-06-01T23:30:00Z"]),
    )
    tz_valid = validate_weather_series(tz_df)
    assert list(tz_valid.index.strftime("%Y-%m-%d")) == ["2026-06-01", "2026-06-02"]

    # Date-object index and empty DataFrame with RangeIndex are accepted cleanly.
    date_idx_df = pd.DataFrame(
        {"temp_min_c": [22.0], "temp_max_c": [32.0], "precip_mm": [0.0]},
        index=[date(2026, 6, 1)],
    )
    assert list(validate_weather_series(date_idx_df).index.strftime("%Y-%m-%d")) == [
        "2026-06-01"
    ]
    empty_df = pd.DataFrame(columns=["temp_min_c", "temp_max_c", "precip_mm"])
    empty_valid = validate_weather_series(empty_df)
    assert empty_valid.empty
    assert isinstance(empty_valid.index, pd.DatetimeIndex)

    # datetime64 'date' column (not strings) is normalized cleanly without mutating input.
    dt_col_df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-02", "2026-06-01"]),
            "temp_min_c": [23.0, 22.0],
            "temp_max_c": [33.0, 32.0],
            "precip_mm": [1.0, 0.0],
        }
    )
    dt_valid = validate_weather_series(dt_col_df)
    assert list(dt_valid.index.strftime("%Y-%m-%d")) == ["2026-06-01", "2026-06-02"]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-22")
@pytest.mark.parametrize(
    ("df", "expected_arg"),
    [
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [-5.1],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [55.1],
                    "precip_mm": [0.0],
                }
            ),
            "temp_max_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "temp_mean_c": [60.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_mean_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [33.0],
                    "temp_max_c": [32.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [-0.01],
                }
            ),
            "precip_mm",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [float("inf")],
                }
            ),
            "precip_mm",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [float("-inf")],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                    "precip_prob_pct": [100.1],
                }
            ),
            "precip_prob_pct",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                    "relative_humidity_pct": [-1.0],
                }
            ),
            "relative_humidity_pct",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                    "wind_speed_m_s": [-0.5],
                }
            ),
            "wind_speed_m_s",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                    "solar_radiation_mj_m2": [-1.0],
                }
            ),
            "solar_radiation_mj_m2",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [True],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01", "2026-06-02"],
                    "temp_min_c": pd.Series([20.0, False], dtype=object),
                    "temp_max_c": [30.0, 31.0],
                    "precip_mm": [0.0, 0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": ["hot"],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                }
            ),
            "temp_min_c",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01", "2026-06-01"],
                    "temp_min_c": [20.0, 21.0],
                    "temp_max_c": [30.0, 31.0],
                    "precip_mm": [0.0, 1.0],
                }
            ),
            "date",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["not-a-date"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                }
            ),
            "date",
        ),
        (
            pd.DataFrame(
                {"temp_min_c": [20.0], "temp_max_c": [30.0], "precip_mm": [0.0]}
            ),
            "date",
        ),
        (
            pd.DataFrame(
                {
                    "date": ["2026-06-01"],
                    "temp_min_c": [20.0],
                    "temp_max_c": [30.0],
                    "precip_mm": [0.0],
                    "source": ["  "],
                }
            ),
            "source",
        ),
    ],
)
def test_validate_weather_series_rejects_physical_type_and_date_violations(
    df: pd.DataFrame,
    expected_arg: str,
) -> None:
    """Out-of-domain physical values, booleans, infinities, bad dates, and duplicates raise ValidationError."""
    with pytest.raises(ValidationError) as exc_info:
        validate_weather_series(df)
    assert exc_info.value.argument == expected_arg


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-22")
def test_validate_weather_series_checks_required_columns_and_flags() -> None:
    """Missing required columns and non-DataFrame/non-bool inputs raise ValidationError."""
    with pytest.raises(ValidationError) as exc_df:
        validate_weather_series("not-a-df")  # type: ignore[arg-type]
    assert exc_df.value.argument == "df"

    df_precip_only = pd.DataFrame({"date": ["2026-06-01"], "precip_mm": [1.0]})
    with pytest.raises(ValidationError) as exc_tmin:
        validate_weather_series(df_precip_only)
    assert exc_tmin.value.argument == "temp_min_c"

    assert len(validate_weather_series(df_precip_only, require_temperature=False)) == 1

    df_temp_only = pd.DataFrame(
        {"date": ["2026-06-01"], "temp_min_c": [22.0], "temp_max_c": [32.0]}
    )
    with pytest.raises(ValidationError) as exc_p:
        validate_weather_series(df_temp_only)
    assert exc_p.value.argument == "precip_mm"
    assert len(validate_weather_series(df_temp_only, require_precipitation=False)) == 1

    with pytest.raises(ValidationError) as exc_rt:
        validate_weather_series(df_precip_only, require_temperature="yes")  # type: ignore[arg-type]
    assert exc_rt.value.argument == "require_temperature"

    with pytest.raises(ValidationError) as exc_rp:
        validate_weather_series(df_precip_only, require_precipitation=1)  # type: ignore[arg-type]
    assert exc_rp.value.argument == "require_precipitation"

    # Duplicate dates after Benin UTC+1 collapse must be rejected.
    dup_tz = pd.DataFrame(
        {
            "temp_min_c": [22.0, 23.0],
            "temp_max_c": [32.0, 33.0],
            "precip_mm": [0.0, 0.0],
        },
        index=pd.DatetimeIndex(["2026-06-01T23:15:00Z", "2026-06-02T01:00:00Z"]),
    )
    with pytest.raises(ValidationError) as exc_dup:
        validate_weather_series(dup_tz)
    assert exc_dup.value.argument == "date"

    # NaT in DatetimeIndex must be rejected.
    nat_df = pd.DataFrame(
        {"temp_min_c": [22.0], "temp_max_c": [32.0], "precip_mm": [0.0]},
        index=pd.DatetimeIndex([pd.NaT]),
    )
    with pytest.raises(ValidationError) as exc_nat:
        validate_weather_series(nat_df)
    assert exc_nat.value.argument == "date"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-20")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-24")
@pytest.mark.use_case("UC-2")
def test_build_daily_series_continuity_leap_year_and_gap_policy(
    parakou: Location,
    sample_provenance: tuple[ProvenanceEntry, ...],
) -> None:
    """build_daily_series preserves leap days, fills 1..3d temp gaps only, and keeps precip NaN."""
    # Leap year February 2024: 28, 29 (missing), Mar 1 -> 1-day gap interpolated, precip stays NaN.
    leap_raw = pd.DataFrame(
        {
            "date": ["2024-02-28", "2024-03-01"],
            "temp_min_c": [20.0, 24.0],
            "temp_max_c": [30.0, 34.0],
            "precip_mm": [0.0, 8.0],
        }
    )
    leap_series = build_daily_series(
        leap_raw,
        parakou,
        start="2024-02-28",
        end="2024-03-01",
        source="open-meteo",
        provenance=sample_provenance,
    )
    df_leap = leap_series.to_dataframe()
    assert list(df_leap.index.strftime("%Y-%m-%d")) == [
        "2024-02-28",
        "2024-02-29",
        "2024-03-01",
    ]
    assert df_leap.loc["2024-02-29", "temp_min_c"] == pytest.approx(22.0)
    assert df_leap.loc["2024-02-29", "temp_max_c"] == pytest.approx(32.0)
    assert df_leap.loc["2024-02-29", "temp_mean_c"] == pytest.approx(27.0)
    assert np.isnan(df_leap.loc["2024-02-29", "precip_mm"])
    assert df_leap.loc["2024-02-28", "precip_mm"] == 0.0
    assert leap_series.filled_temp_gap_days == 1
    assert leap_series.missing_precip_days == 1


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-24")
@pytest.mark.parametrize("gap_len", [1, 2, 3, 4])
def test_build_daily_series_temperature_gap_lengths_1_to_4_and_precip_nan(
    parakou: Location,
    sample_provenance: tuple[ProvenanceEntry, ...],
    gap_len: int,
) -> None:
    """Interior temperature gaps of 1..3 days interpolate linearly; 4-day gaps stay entirely NaN."""
    dates = pd.date_range("2026-06-01", periods=gap_len + 2, freq="D")
    tmin = [20.0] + [np.nan] * gap_len + [20.0 + 4.0 * (gap_len + 1)]
    tmax = [30.0] + [np.nan] * gap_len + [30.0 + 4.0 * (gap_len + 1)]
    precip = [0.0] + [np.nan] * gap_len + [10.0]
    raw = pd.DataFrame(
        {"temp_min_c": tmin, "temp_max_c": tmax, "precip_mm": precip},
        index=dates,
    )

    series = build_daily_series(
        raw,
        parakou,
        start=dates[0],
        end=dates[-1],
        source="open-meteo",
        provenance=sample_provenance,
    )
    df = series.to_dataframe()
    assert series.missing_precip_days == gap_len
    assert df["precip_mm"].iloc[1:-1].isna().all()
    assert df["precip_mm"].iloc[0] == 0.0

    if gap_len <= 3:
        assert series.filled_temp_gap_days == gap_len
        for k in range(1, gap_len + 1):
            assert df["temp_min_c"].iloc[k] == pytest.approx(20.0 + 4.0 * k)
            assert df["temp_max_c"].iloc[k] == pytest.approx(30.0 + 4.0 * k)
            assert df["temp_mean_c"].iloc[k] == pytest.approx(25.0 + 4.0 * k)
    else:
        # 4-day gap: ALL 4 days remain NaN (no partial filling of first 3 days).
        assert series.filled_temp_gap_days == 0
        assert df["temp_min_c"].iloc[1:-1].isna().all()
        assert df["temp_max_c"].iloc[1:-1].isna().all()
        assert df["temp_mean_c"].iloc[1:-1].isna().all()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-24")
def test_build_daily_series_edge_gaps_independent_columns_and_distinct_day_counter(
    parakou: Location,
    sample_provenance: tuple[ProvenanceEntry, ...],
) -> None:
    """Edge gaps stay NaN; independent tmin/tmax interpolation counts distinct calendar days."""
    dates = pd.date_range("2026-06-01", periods=7, freq="D")
    raw = pd.DataFrame(
        {
            "temp_min_c": [np.nan, 20.0, np.nan, 24.0, 26.0, 28.0, np.nan],
            "temp_max_c": [np.nan, 30.0, 32.0, np.nan, 36.0, 38.0, np.nan],
            "precip_mm": [np.nan, 0.0, 2.0, np.nan, 0.0, 5.0, np.nan],
            "precip_prob_pct": [np.nan, 10.0, np.nan, 30.0, 40.0, 50.0, np.nan],
        },
        index=dates,
    )

    series = build_daily_series(
        raw,
        parakou,
        start="2026-06-01",
        end="2026-06-07",
        source="open-meteo",
        provenance=sample_provenance,
    )
    df = series.to_dataframe()
    # Edge days (index 0 and 6) remain NaN.
    assert np.isnan(df["temp_min_c"].iloc[0])
    assert np.isnan(df["temp_max_c"].iloc[0])
    assert np.isnan(df["temp_mean_c"].iloc[0])
    assert np.isnan(df["temp_min_c"].iloc[6])
    assert np.isnan(df["temp_max_c"].iloc[6])
    # Day index 2 (tmin interpolated) and day index 3 (tmax interpolated) -> 2 distinct days.
    assert df["temp_min_c"].iloc[2] == pytest.approx(22.0)
    assert df["temp_max_c"].iloc[3] == pytest.approx(34.0)
    assert df["temp_mean_c"].iloc[2] == pytest.approx(27.0)
    assert df["temp_mean_c"].iloc[3] == pytest.approx(29.0)
    # precip_prob_pct missing values are never interpolated.
    assert np.isnan(df["precip_prob_pct"].iloc[2])
    assert series.filled_temp_gap_days == 2
    assert series.missing_precip_days == 3


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-20")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-12")
def test_build_daily_series_date_inputs_viral_simulated_and_validation_errors(
    parakou: Location,
    sample_provenance: tuple[ProvenanceEntry, ...],
) -> None:
    """build_daily_series handles DateInput forms, viral simulated flag, and argument checks."""
    raw = pd.DataFrame(
        {
            "date": ["2026-06-02"],
            "temp_min_c": [23.0],
            "temp_max_c": [33.0],
            "precip_mm": [1.0],
        }
    )
    sim_prov = (
        ProvenanceEntry(
            "kadi-synthetic-weather", True, datetime(2026, 6, 3, tzinfo=UTC)
        ),
    )
    # 2026-06-01T23:30:00Z is 2026-06-02 00:30 Africa/Porto-Novo; naive ISO datetime string too.
    series = build_daily_series(
        raw.assign(source="open-meteo"),
        parakou,
        start="2026-06-01T23:30:00Z",
        end="2026-06-02T12:00:00",
        source="open-meteo",
        provenance=sim_prov,
        max_gap_days=0,
        simulated=False,
    )
    assert series.start_date == date(2026, 6, 2)
    assert series.end_date == date(2026, 6, 2)
    assert series.simulated is True

    with pytest.raises(ValidationError) as exc_loc:
        build_daily_series(
            raw,
            "bad-loc",  # type: ignore[arg-type]
            start="2026-06-01",
            end="2026-06-02",
            source="open-meteo",
            provenance=sample_provenance,
        )
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_order:
        build_daily_series(
            raw,
            parakou,
            start="2026-06-05",
            end="2026-06-01",
            source="open-meteo",
            provenance=sample_provenance,
        )
    assert exc_order.value.argument == "start"

    for bad_date in (None, True, 20260601, "", "2026-13-99", pd.NaT):
        with pytest.raises(ValidationError) as exc_d:
            build_daily_series(
                raw,
                parakou,
                start=bad_date,  # type: ignore[arg-type]
                end="2026-06-02",
                source="open-meteo",
                provenance=sample_provenance,
            )
        assert exc_d.value.argument == "start"

    with pytest.raises(ValidationError) as exc_sim:
        build_daily_series(
            raw,
            parakou,
            start="2026-06-01",
            end="2026-06-02",
            source="open-meteo",
            provenance=sample_provenance,
            simulated="false",  # type: ignore[arg-type]
        )
    assert exc_sim.value.argument == "simulated"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-23")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
def test_merge_precipitation_series_combines_sources_provenance_and_unpublished_dates(
    parakou: Location,
) -> None:
    """merge_precipitation_series applies primary-first precip, tags source per day, and keeps NaN."""
    t1 = datetime(2026, 6, 10, 8, 0, tzinfo=UTC)
    t2 = datetime(2026, 6, 10, 9, 0, tzinfo=UTC)
    primary = build_daily_series(
        pd.DataFrame(
            {
                "date": ["2026-06-01", "2026-06-02", "2026-06-03"],
                "temp_min_c": [np.nan, np.nan, np.nan],
                "temp_max_c": [np.nan, np.nan, np.nan],
                "precip_mm": [18.0, np.nan, np.nan],
            }
        ),
        parakou,
        start="2026-06-01",
        end="2026-06-03",
        source="chirps",
        provenance=(ProvenanceEntry("chirps", False, t1),),
        unpublished_dates=(date(2026, 6, 3),),
    )
    secondary = build_daily_series(
        pd.DataFrame(
            {
                "date": ["2026-06-01", "2026-06-02", "2026-06-03"],
                "temp_min_c": [23.0, 24.0, 25.0],
                "temp_max_c": [33.0, 34.0, 35.0],
                "precip_mm": [12.0, 6.5, np.nan],
            }
        ),
        parakou,
        start="2026-06-01",
        end="2026-06-03",
        source="open-meteo",
        provenance=(ProvenanceEntry("open-meteo", True, t2),),
    )

    merged = merge_precipitation_series(primary, secondary)
    df = merged.to_dataframe()
    assert merged.source == "merged"
    assert df["precip_mm"].iloc[0] == 18.0
    assert df["precip_mm"].iloc[1] == 6.5
    assert np.isnan(df["precip_mm"].iloc[2])
    assert df["source"].tolist() == ["chirps", "open-meteo", "open-meteo"]
    assert df["temp_mean_c"].tolist() == [28.0, 29.0, 30.0]
    assert merged.missing_precip_days == 1
    assert merged.unpublished_dates == (date(2026, 6, 3),)
    assert merged.simulated is True
    assert merged.input_provenance == (
        ProvenanceEntry("chirps", False, t1),
        ProvenanceEntry("open-meteo", True, t2),
    )

    # Validation errors on mismatched location or bad arguments.
    cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    other_loc = build_daily_series(
        pd.DataFrame(
            {
                "date": ["2026-06-01"],
                "temp_min_c": [24.0],
                "temp_max_c": [32.0],
                "precip_mm": [0.0],
            }
        ),
        cotonou,
        start="2026-06-01",
        end="2026-06-01",
        source="open-meteo",
        provenance=(ProvenanceEntry("open-meteo", False, t2),),
    )
    with pytest.raises(ValidationError) as exc_loc:
        merge_precipitation_series(primary, other_loc)
    assert exc_loc.value.argument == "secondary"

    with pytest.raises(ValidationError) as exc_p:
        merge_precipitation_series("bad", secondary)  # type: ignore[arg-type]
    assert exc_p.value.argument == "primary"

    with pytest.raises(ValidationError) as exc_s:
        merge_precipitation_series(primary, "bad")  # type: ignore[arg-type]
    assert exc_s.value.argument == "secondary"

    # Columns exclusive to primary or secondary are preserved without dropping data.
    p_extra = build_daily_series(
        pd.DataFrame(
            {
                "date": ["2026-06-01"],
                "temp_min_c": [23.0],
                "temp_max_c": [33.0],
                "precip_mm": [5.0],
                "custom_primary_flag": [1.0],
            }
        ),
        parakou,
        start="2026-06-01",
        end="2026-06-01",
        source="chirps",
        provenance=(ProvenanceEntry("chirps", False, t1),),
    )
    s_extra = build_daily_series(
        pd.DataFrame(
            {
                "date": ["2026-06-01"],
                "temp_min_c": [23.0],
                "temp_max_c": [33.0],
                "precip_mm": [4.0],
                "precip_prob_pct": [45.0],
            }
        ),
        parakou,
        start="2026-06-01",
        end="2026-06-01",
        source="open-meteo",
        provenance=(ProvenanceEntry("open-meteo", False, t2),),
    )
    merged_extra = merge_precipitation_series(p_extra, s_extra)
    df_extra = merged_extra.to_dataframe()
    assert df_extra["custom_primary_flag"].iloc[0] == 1.0
    assert df_extra["precip_prob_pct"].iloc[0] == 45.0


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-23")
def test_merge_precipitation_series_counts_distinct_filled_temp_gap_days(
    parakou: Location,
) -> None:
    """Merged filled_temp_gap_days counts exact distinct interpolated calendar days across all cases."""
    ts1 = datetime(2026, 6, 15, 8, 0, tzinfo=UTC)
    ts2 = datetime(2026, 6, 15, 9, 0, tzinfo=UTC)

    def _series_with_gaps(
        start: str,
        end: str,
        gap_dates: set[str],
        *,
        source: str,
        ts: datetime,
    ) -> object:
        grid = pd.date_range(start, end, freq="D")
        tmin = [np.nan if d.strftime("%Y-%m-%d") in gap_dates else 23.0 for d in grid]
        tmax = [np.nan if d.strftime("%Y-%m-%d") in gap_dates else 33.0 for d in grid]
        precip = [5.0 for _ in grid]
        return build_daily_series(
            pd.DataFrame(
                {"temp_min_c": tmin, "temp_max_c": tmax, "precip_mm": precip},
                index=grid,
            ),
            parakou,
            start=start,
            end=end,
            source=source,
            provenance=(ProvenanceEntry(source, False, ts),),
        )

    # 1. Two series with distinct interpolated days: {06-02} and {06-04} -> 2.
    s_distinct_1 = _series_with_gaps(
        "2026-06-01", "2026-06-05", {"2026-06-02"}, source="chirps", ts=ts1
    )
    s_distinct_2 = _series_with_gaps(
        "2026-06-01", "2026-06-05", {"2026-06-04"}, source="open-meteo", ts=ts2
    )
    merged_distinct = merge_precipitation_series(s_distinct_1, s_distinct_2)  # type: ignore[arg-type]
    assert merged_distinct.filled_temp_gap_days == 2

    # 2. Two series sharing a common interpolated day: {06-02, 06-03} and {06-03, 06-04} -> 3 (not 4).
    s_overlap_1 = _series_with_gaps(
        "2026-06-01",
        "2026-06-06",
        {"2026-06-02", "2026-06-03"},
        source="chirps",
        ts=ts1,
    )
    s_overlap_2 = _series_with_gaps(
        "2026-06-01",
        "2026-06-06",
        {"2026-06-03", "2026-06-04"},
        source="open-meteo",
        ts=ts2,
    )
    merged_overlap = merge_precipitation_series(s_overlap_1, s_overlap_2)  # type: ignore[arg-type]
    assert merged_overlap.filled_temp_gap_days == 3

    # 3. Two series with identical interpolated days: {06-02, 06-03} and {06-02, 06-03} -> 2 (not 4).
    s_same_1 = _series_with_gaps(
        "2026-06-01",
        "2026-06-05",
        {"2026-06-02", "2026-06-03"},
        source="chirps",
        ts=ts1,
    )
    s_same_2 = _series_with_gaps(
        "2026-06-01",
        "2026-06-05",
        {"2026-06-02", "2026-06-03"},
        source="open-meteo",
        ts=ts2,
    )
    merged_same = merge_precipitation_series(s_same_1, s_same_2)  # type: ignore[arg-type]
    assert merged_same.filled_temp_gap_days == 2

    # 4. One series without interpolation (and both without interpolation).
    s_clean = _series_with_gaps(
        "2026-06-01", "2026-06-05", set(), source="chirps", ts=ts1
    )
    assert merge_precipitation_series(s_clean, s_distinct_2).filled_temp_gap_days == 1  # type: ignore[arg-type]
    assert merge_precipitation_series(s_distinct_1, s_clean).filled_temp_gap_days == 1  # type: ignore[arg-type]
    assert merge_precipitation_series(s_clean, s_clean).filled_temp_gap_days == 0  # type: ignore[arg-type]

    # 5. Interpolated days of one source absent from the other source's calendar window, plus chained merge.
    s_early = _series_with_gaps(
        "2026-06-01", "2026-06-04", {"2026-06-02"}, source="chirps", ts=ts1
    )
    s_late = _series_with_gaps(
        "2026-06-05",
        "2026-06-08",
        {"2026-06-06", "2026-06-07"},
        source="open-meteo",
        ts=ts2,
    )
    merged_disjoint = merge_precipitation_series(s_early, s_late)  # type: ignore[arg-type]
    assert merged_disjoint.filled_temp_gap_days == 3

    # Chained merge preserves exact date set without double counting.
    s_third = _series_with_gaps(
        "2026-06-01",
        "2026-06-08",
        {"2026-06-02", "2026-06-05"},
        source="open-meteo",
        ts=ts2,
    )
    merged_chained = merge_precipitation_series(merged_disjoint, s_third)  # type: ignore[arg-type]
    assert merged_chained.filled_temp_gap_days == 4

    # Direct WeatherSeries construction with unknown interpolated dates refuses to guess when both > 0.
    from kadi.weather.series import WeatherSeries

    raw_df = pd.DataFrame(
        {
            "precip_mm": [1.0, 2.0, 3.0],
            "temp_min_c": [23.0, 23.5, 24.0],
            "temp_max_c": [33.0, 33.5, 34.0],
            "temp_mean_c": [28.0, 28.5, 29.0],
            "source": ["open-meteo"] * 3,
        },
        index=pd.date_range("2026-06-01", periods=3, freq="D", name="date"),
    )
    manual_1 = WeatherSeries(
        data=raw_df,
        location=parakou,
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 3),
        source="chirps",
        unpublished_dates=(),
        filled_temp_gap_days=1,
        missing_precip_days=0,
        simulated=False,
        input_provenance=(ProvenanceEntry("chirps", False, ts1),),
    )
    manual_2 = WeatherSeries(
        data=raw_df,
        location=parakou,
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 3),
        source="open-meteo",
        unpublished_dates=(),
        filled_temp_gap_days=1,
        missing_precip_days=0,
        simulated=False,
        input_provenance=(ProvenanceEntry("open-meteo", False, ts2),),
    )
    with pytest.raises(ValidationError) as exc_unknown:
        merge_precipitation_series(manual_1, manual_2)
    assert exc_unknown.value.argument == "primary"

    # When one side has 0 interpolated days, the exact count is preserved without guessing.
    assert merge_precipitation_series(s_clean, manual_2).filled_temp_gap_days == 1  # type: ignore[arg-type]
    assert merge_precipitation_series(manual_1, s_clean).filled_temp_gap_days == 1  # type: ignore[arg-type]
