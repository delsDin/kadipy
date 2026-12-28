"""Unit tests for ``kadi.weather.season`` (``onset`` and ``cessation``).

Covers ``FR-WE-30`` through ``FR-WE-36``, ``FR-WE-74``, ``CR-0002``,
``CR-0003`` / ``DC-WE-05``, ``CC-01``, ``CC-02``, ``CC-05``, ``CC-06``, and
``CC-12``.
"""

from __future__ import annotations

import math
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather.location import Location
from kadi.weather.season import CessationResult, OnsetResult, cessation, onset


@pytest.fixture
def parakou() -> Location:
    """Return validated North Benin unimodal locality."""
    return Location(lat=9.3372, lon=2.6303, name="Parakou")


@pytest.fixture
def cotonou() -> Location:
    """Return validated South Benin bimodal locality."""
    return Location(lat=6.3654, lon=2.4183, name="Cotonou")


@pytest.fixture
def dassa() -> Location:
    """Return validated Centre Benin transitional locality."""
    return Location(lat=7.75, lon=2.1833, name="Dassa-Zoume")


def _prov(source: str = "open-meteo", *, simulated: bool = False) -> ProvenanceEntry:
    return ProvenanceEntry(
        source=source,
        simulated=simulated,
        fetched_at_utc=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-32")
@pytest.mark.requirement("FR-WE-33")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.use_case("UC-2")
def test_sivakumar_onset_thresholds_may1_start_dry_spell_and_window_bounds(
    parakou: Location,
) -> None:
    """Sivakumar ignores April false starts, checks exact 20 mm / 3 d and 7 vs 8 d dry spells."""
    idx = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    rain = pd.Series(0.0, index=idx)
    # Heavy April rain must be ignored (search starts May 1).
    rain.loc["2025-04-10":"2025-04-25"] = 20.0
    # May 1..3: 19.99 mm (< 20.0 mm) must NOT trigger.
    rain.loc["2025-05-01":"2025-05-03"] = [7.0, 7.0, 5.99]
    # May 5..7: 20.0 mm exactly, followed by an 8-day dry spell (May 8..15 = 0.0) -> REJECTED.
    rain.loc["2025-05-05":"2025-05-07"] = [10.0, 5.0, 5.0]
    rain.loc["2025-05-16":"2025-06-30"] = 2.0
    # May 20..22: 20.0 mm exactly, followed by an exact 7-day dry spell (May 23..29) -> ACCEPTED.
    rain.loc["2025-05-20":"2025-05-22"] = [8.0, 7.0, 5.0]
    rain.loc["2025-05-23":"2025-05-29"] = 0.0
    rain.loc["2025-05-30":"2025-07-05"] = 1.0  # 1.0 mm is NOT dry (< 1.0 mm is dry).

    orig_copy = rain.copy(deep=True)
    prov = (_prov("open-meteo"),)
    res = onset(rain, parakou, year=2025, provenance=prov)

    assert isinstance(res, OnsetResult)
    # May 16..18 has only 6.0 mm; May 19..21 has 2+8+7=17 mm; May 20..22 has 20.0 mm
    # and May 23..29 is a 7-day dry spell (<= 7 allowed).
    assert res.onset_1 == date(2025, 5, 20)
    assert res.onset_2 is None
    assert res.year == 2025
    assert res.algorithm == "sivakumar"
    assert res.zone == "north"
    assert res.regime == "unimodal"
    assert res.years_count == 1
    assert res.reliable is False
    assert res.simulated is False
    assert res.input_provenance == prov
    pd.testing.assert_series_equal(rain, orig_copy)

    # Immutable result (FR-WE-74).
    with pytest.raises(FrozenInstanceError):
        res.onset_1 = date(2025, 5, 1)  # type: ignore[misc]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-32")
@pytest.mark.requirement("CC-01")
def test_sivakumar_rejects_incomplete_post_window_nan_and_sparse_calendar_gaps(
    parakou: Location,
) -> None:
    """Exact 33-day window triggers; 32-day, NaN inside window, or missing calendar day returns None."""
    # Exact 33 days (3 trigger + 30 check): triggers on May 1.
    idx_33 = pd.date_range("2025-05-01", periods=33, freq="D")
    rain_33 = pd.Series([7.0, 7.0, 6.0] + [1.0] * 30, index=idx_33)
    assert onset(rain_33, parakou, year=2025).onset_1 == date(2025, 5, 1)

    # 32 days: incomplete post-trigger window -> None.
    assert onset(rain_33.iloc[:32], parakou, year=2025).onset_1 is None

    # NaN in trigger window -> never triggers (CR-0003).
    rain_nan_trig = rain_33.copy()
    rain_nan_trig.iloc[1] = np.nan
    assert onset(rain_nan_trig, parakou, year=2025).onset_1 is None

    # NaN in 30-day post window -> never triggers (CR-0003).
    rain_nan_post = rain_33.copy()
    rain_nan_post.iloc[15] = np.nan
    assert onset(rain_nan_post, parakou, year=2025).onset_1 is None

    # Sparse calendar gap (May 2 omitted from index) -> reindexed as NaN -> None.
    rain_sparse = rain_33.drop(pd.Timestamp("2025-05-02"))
    assert onset(rain_sparse, parakou, year=2025).onset_1 is None

    # Completely dry year -> None (FR-WE-32).
    dry = pd.Series(0.0, index=pd.date_range("2025-01-01", "2025-12-31", freq="D"))
    assert onset(dry, parakou, year=2025).onset_1 is None


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-31")
@pytest.mark.requirement("FR-WE-32")
@pytest.mark.requirement("FR-WE-33")
@pytest.mark.use_case("UC-2")
def test_walter_anyadike_progressive_cumulative_bimodal_transitional_and_dry_s2(
    cotonou: Location,
    dassa: Location,
) -> None:
    """Progressive cumulative Walter-Anyadike fixes legacy single-month bug and handles S2=None."""
    # Analytical leap-year series (2024, Feb has 29 days):
    # S1 (Jan..Jul): Jan=20 mm, Feb=20 mm, Mar=20 mm, Apr=100 mm, May=200 mm, Jun=140 mm, Jul=0 mm -> total=500 mm.
    # Notice NO month before April reaches 50.8 mm alone!
    # Progressive cumulative:
    #   Walter target = 50.8 mm -> Jan(20) + Feb(20) = 40 < 50.8; Mar(20) reaches 60 >= 50.8:
    #     day_w = int(31 * (50.8 - 40.0) / 20.0) = int(16.74) = 16 -> 2024-03-16 (DOY 76 in leap year).
    #   Anyadike target = 0.083 * 500 = 41.5 mm -> Mar reaches 60 >= 41.5:
    #     day_a = int(31 * (41.5 - 40.0) / 20.0) = int(2.325) = 2 -> 2024-03-02 (DOY 62 in leap year).
    #   Hybrid midpoint = (76 + 62) // 2 = 69 -> 2024-03-09!
    # S2 (Aug..Dec): Aug=0, Sep=100, Oct=100, Nov=0, Dec=0 -> total=200 mm.
    #   Walter target = 50.8 mm -> Sep(100): day_w = int(30 * 50.8 / 100) = 15 -> 2024-09-15 (DOY 259).
    #   Anyadike target = 0.083 * 200 = 16.6 mm -> Sep(100): day_a = int(30 * 16.6 / 100) = 4 -> 2024-09-04 (DOY 248).
    #   Hybrid midpoint = (259 + 248) // 2 = 253 -> 2024-09-09!
    idx = pd.date_range("2024-01-01", "2024-12-31", freq="D")
    rain = pd.Series(0.0, index=idx)
    rain.loc["2024-01-15"] = 20.0
    rain.loc["2024-02-15"] = 20.0
    rain.loc["2024-03-15"] = 20.0
    rain.loc["2024-04-15"] = 100.0
    rain.loc["2024-05-15"] = 200.0
    rain.loc["2024-06-15"] = 140.0
    rain.loc["2024-09-10"] = 100.0
    rain.loc["2024-10-10"] = 100.0

    res_south = onset(rain, cotonou, year=2024)
    assert res_south.algorithm == "walter_anyadike"
    assert res_south.zone == "south"
    assert res_south.regime == "bimodal"
    assert res_south.onset_1 == date(2024, 3, 9)
    assert res_south.onset_2 == date(2024, 9, 9)

    res_centre = onset(rain, dassa, year=2024)
    assert res_centre.algorithm == "walter_anyadike"
    assert res_centre.zone == "centre"
    assert res_centre.regime == "transitional"
    assert res_centre.onset_1 == date(2024, 3, 9)
    assert res_centre.onset_2 == date(2024, 9, 9)

    # Dry S2 with only 5.0 mm (< 50.8 mm) must return onset_2=None (no false Anyadike trigger!).
    rain_dry_s2 = rain.copy()
    rain_dry_s2.loc["2024-08-01":"2024-12-31"] = 0.0
    rain_dry_s2.loc["2024-10-10"] = 5.0
    res_no_s2 = onset(rain_dry_s2, dassa, year=2024)
    assert res_no_s2.onset_1 == date(2024, 3, 9)
    assert res_no_s2.onset_2 is None

    # NaN inside S1 prevents S1 trigger while leaving valid S2 intact (CR-0003).
    rain_nan_s1 = rain.copy()
    rain_nan_s1.loc["2024-02-10"] = np.nan
    res_nan_s1 = onset(rain_nan_s1, cotonou, year=2024)
    assert res_nan_s1.onset_1 is None
    assert res_nan_s1.onset_2 == date(2024, 9, 9)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("FR-WE-35")
@pytest.mark.requirement("CC-05")
def test_cessation_backward_threshold_invariant_and_bimodal_durations(
    parakou: Location,
    cotonou: Location,
) -> None:
    """Cessation computes exact backward 20 mm date, enforces cessation >= onset, and tracks durations."""
    idx = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    rain = pd.Series(0.0, index=idx)
    # Unimodal: onset on May 1; late rains Oct 10 (5 mm), Oct 15 (15 mm), Oct 20 (5 mm)
    # Backward sum: Oct 20 -> 5, Oct 15 -> 20.0 (>= 20.0!) => cessation = 2025-10-15.
    rain.loc["2025-05-01":"2025-06-05"] = 10.0
    rain.loc["2025-10-10"] = 5.0
    rain.loc["2025-10-15"] = 15.0
    rain.loc["2025-10-20"] = 5.0

    cess_north = cessation(rain, parakou, year=2025)
    assert isinstance(cess_north, CessationResult)
    assert cess_north.cessation_1 == date(2025, 10, 15)
    assert cess_north.cessation_2 is None
    assert cess_north.duration_days_1 == (date(2025, 10, 15) - date(2025, 5, 1)).days
    assert cess_north.duration_days_2 is None
    assert cess_north.total_rainfall_mm == pytest.approx(float(rain.sum()))

    # Exact below-threshold check: Oct 15 = 14.99 -> backward sum Oct 20+15 = 19.99 < 20.0 -> falls back to Oct 10 (24.99).
    rain_edge = rain.copy()
    rain_edge.loc["2025-10-15"] = 14.99
    assert cessation(rain_edge, parakou, year=2025).cessation_1 == date(2025, 10, 10)

    # Invariant FR-WE-35: when explicit onset_result is AFTER the backward 20 mm date, cessation must be None.
    late_onset = OnsetResult(
        onset_1=date(2025, 11, 1),
        onset_2=None,
        year=2025,
        algorithm="sivakumar",
        zone="north",
        regime="unimodal",
        years_count=1,
        reliable=False,
        simulated=True,
        input_provenance=(_prov("kadi-synthetic-weather", simulated=True),),
    )
    cess_after = cessation(rain, parakou, year=2025, onset_result=late_onset)
    assert cess_after.cessation_1 is None
    assert cess_after.duration_days_1 is None
    # Viral simulated propagation from onset_result (CC-05).
    assert cess_after.simulated is True
    assert cess_after.input_provenance == late_onset.input_provenance

    # Bimodal S1 and S2 independent cessations and durations.
    rain_bi = pd.Series(0.0, index=idx)
    rain_bi.loc["2025-03-10"] = 80.0
    rain_bi.loc["2025-06-20"] = 25.0  # S1 backward 20 mm -> 2025-06-20.
    rain_bi.loc["2025-09-05"] = 80.0
    rain_bi.loc["2025-11-12"] = 22.0  # S2 backward 20 mm -> 2025-11-12.

    on_bi = onset(rain_bi, cotonou, year=2025)
    cess_bi = cessation(rain_bi, cotonou, year=2025, onset_result=on_bi)
    assert cess_bi.cessation_1 == date(2025, 6, 20)
    assert cess_bi.cessation_2 == date(2025, 11, 12)
    assert on_bi.onset_1 is not None and on_bi.onset_2 is not None
    assert cess_bi.duration_days_1 == (date(2025, 6, 20) - on_bi.onset_1).days
    assert cess_bi.duration_days_2 == (date(2025, 11, 12) - on_bi.onset_2).days

    # NaN encountered in backward suffix before reaching 20 mm -> None (CR-0003).
    rain_nan_tail = rain.copy()
    rain_nan_tail.loc["2025-12-01"] = np.nan
    assert cessation(rain_nan_tail, parakou, year=2025).cessation_1 is None

    # All-NaN year -> total_rainfall_mm is NaN, cessation is None.
    rain_all_nan = pd.Series(np.nan, index=idx)
    cess_nan = cessation(rain_all_nan, parakou, year=2025)
    assert cess_nan.cessation_1 is None
    assert math.isnan(cess_nan.total_rainfall_mm)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-36")
def test_climatological_reliability_counts_only_complete_non_nan_calendar_years(
    parakou: Location,
) -> None:
    """Reliable is True iff >= 30 complete calendar years without NaN are present."""
    # 5 complete years -> reliable=False.
    s5 = pd.Series(1.0, index=pd.date_range("2020-01-01", "2024-12-31", freq="D"))
    r5 = onset(s5, parakou)
    assert r5.years_count == 5
    assert r5.reliable is False

    # 29 complete years -> reliable=False.
    s29 = pd.Series(1.0, index=pd.date_range("1996-01-01", "2024-12-31", freq="D"))
    r29 = onset(s29, parakou)
    assert r29.years_count == 29
    assert r29.reliable is False

    # 30 complete years -> reliable=True (both onset and cessation).
    s30 = pd.Series(1.0, index=pd.date_range("1995-01-01", "2024-12-31", freq="D"))
    r30 = onset(s30, parakou)
    c30 = cessation(s30, parakou)
    assert r30.years_count == 30
    assert r30.reliable is True
    assert c30.years_count == 30
    assert c30.reliable is True

    # 30 calendar years with a single NaN in one year -> only 29 complete -> reliable=False.
    s30_one_nan = s30.copy()
    s30_one_nan.loc["2000-02-29"] = np.nan
    r_incomplete = onset(s30_one_nan, parakou)
    assert r_incomplete.years_count == 29
    assert r_incomplete.reliable is False


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("CC-12")
def test_season_validates_inputs_unsorted_tz_indexes_and_errors(
    parakou: Location,
    cotonou: Location,
) -> None:
    """Unsorted / ISO / TZ-aware indices normalize cleanly; invalid inputs raise typed errors."""
    # TZ-aware unsorted series normalizes to Africa/Porto-Novo civil dates.
    utc_idx = pd.date_range("2025-05-01 12:00:00+00:00", periods=35, freq="D")
    rain_tz = pd.Series([10.0, 8.0, 5.0] + [2.0] * 32, index=utc_idx).iloc[::-1]
    assert onset(rain_tz, parakou, year=2025).onset_1 == date(2025, 5, 1)

    # ISO string index works.
    iso_idx = [d.strftime("%Y-%m-%d") for d in pd.date_range("2025-05-01", periods=35)]
    rain_iso = pd.Series([10.0, 8.0, 5.0] + [2.0] * 32, index=iso_idx)
    assert onset(rain_iso, parakou, year=2025).onset_1 == date(2025, 5, 1)

    # Empty series -> DataError; missing target year -> DataError.
    with pytest.raises(DataError):
        onset(pd.Series(dtype=float), parakou)
    with pytest.raises(DataError):
        onset(rain_iso, parakou, year=2020)

    # Invalid arguments -> ValidationError naming the offending argument.
    with pytest.raises(ValidationError) as exc_loc:
        onset(rain_iso, "not-a-location")  # type: ignore[arg-type]
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_ser:
        onset([1.0, 2.0], parakou)  # type: ignore[arg-type]
    assert exc_ser.value.argument == "precip_mm"

    with pytest.raises(ValidationError) as exc_num_idx:
        onset(pd.Series([1.0, 2.0], index=[0, 1]), parakou)
    assert exc_num_idx.value.argument == "precip_mm"

    dup = pd.Series([5.0, 5.0], index=["2025-05-01", "2025-05-01"])
    with pytest.raises(ValidationError) as exc_dup:
        onset(dup, parakou)
    assert exc_dup.value.argument == "precip_mm"

    neg = pd.Series([-1.0, 5.0], index=pd.date_range("2025-05-01", periods=2))
    with pytest.raises(ValidationError) as exc_neg:
        onset(neg, parakou)
    assert exc_neg.value.argument == "precip_mm"

    with pytest.raises(ValidationError) as exc_sim:
        onset(rain_iso, parakou, simulated="yes")  # type: ignore[arg-type]
    assert exc_sim.value.argument == "simulated"

    with pytest.raises(ValidationError) as exc_prov:
        onset(rain_iso, parakou, provenance=("bad",))  # type: ignore[arg-type]
    assert exc_prov.value.argument == "provenance"

    with pytest.raises(ValidationError) as exc_prov_str:
        onset(rain_iso, parakou, provenance="open-meteo")  # type: ignore[arg-type]
    assert exc_prov_str.value.argument == "provenance"

    with pytest.raises(ValidationError) as exc_yr:
        onset(rain_iso, parakou, year=True)  # type: ignore[arg-type]
    assert exc_yr.value.argument == "year"

    with pytest.raises(ValidationError) as exc_md:
        onset(rain_iso, parakou, year=2025, sivakumar_start=(2, 30))
    assert exc_md.value.argument == "sivakumar_start"

    with pytest.raises(ValidationError) as exc_md_len:
        onset(rain_iso, parakou, year=2025, sivakumar_start=(5,))  # type: ignore[arg-type]
    assert exc_md_len.value.argument == "sivakumar_start"

    with pytest.raises(ValidationError) as exc_md_bool:
        onset(rain_iso, parakou, year=2025, sivakumar_start=(True, 1))
    assert exc_md_bool.value.argument == "sivakumar_start"

    with pytest.raises(ValidationError) as exc_af:
        onset(rain_iso, parakou, anyadike_fraction=1.5)
    assert exc_af.value.argument == "anyadike_fraction"

    with pytest.raises(ValidationError) as exc_tr:
        onset(rain_iso, parakou, sivakumar_trigger_mm=0.0)
    assert exc_tr.value.argument == "sivakumar_trigger_mm"

    with pytest.raises(ValidationError) as exc_tr_bool:
        onset(rain_iso, parakou, sivakumar_trigger_mm=True)
    assert exc_tr_bool.value.argument == "sivakumar_trigger_mm"

    with pytest.raises(ValidationError) as exc_td:
        onset(rain_iso, parakou, sivakumar_trigger_days=0)
    assert exc_td.value.argument == "sivakumar_trigger_days"

    # onset_result mismatches in cessation -> ValidationError.
    with pytest.raises(ValidationError) as exc_or_type:
        cessation(rain_iso, parakou, onset_result="bad")  # type: ignore[arg-type]
    assert exc_or_type.value.argument == "onset_result"

    valid_on = onset(rain_iso, parakou, year=2025)
    with pytest.raises(ValidationError) as exc_or_zone:
        cessation(rain_iso, cotonou, year=2025, onset_result=valid_on)
    assert exc_or_zone.value.argument == "onset_result"

    rain_2024 = pd.Series(
        1.0, index=pd.date_range("2024-01-01", "2024-12-31", freq="D")
    )
    with pytest.raises(ValidationError) as exc_or_yr:
        cessation(rain_2024, parakou, year=2024, onset_result=valid_on)
    assert exc_or_yr.value.argument == "onset_result"

    # Cessation provenance merging when both caller and onset_result supply entries.
    p1 = _prov("open-meteo")
    p2 = _prov("chirps")
    on_p2 = onset(rain_iso, parakou, year=2025, provenance=(p2,))
    cess_merged = cessation(
        rain_iso, parakou, year=2025, onset_result=on_p2, provenance=(p1,)
    )
    assert cess_merged.input_provenance == (p1, p2)
