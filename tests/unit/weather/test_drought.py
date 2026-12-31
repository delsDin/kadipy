"""Unit tests for ``kadi.weather.drought``.

Covers ``FR-WE-60`` to ``FR-WE-67``, ``FR-MA-39``, ``CR-0005`` / ``DC-WE-03``,
``DE-6-A``, ``CC-01``, ``CC-02``, ``CC-05``, ``CC-06``, and ``FR-WE-74``.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from kadi._types import ProvenanceEntry, RainProbabilityResult
from kadi.errors import DataError, ValidationError
from kadi.weather.drought import (
    PROVISIONAL_FORECAST_WEIGHTS,
    DailyRainProb,
    DroughtResult,
    HurstResult,
    MarkovResult,
    RainProbResult,
    SPIResult,
    drought_severity,
    hurst_exponent,
    markov_transitions,
    rain_probability,
    spi,
)


def _make_daily_gamma_series(
    start: str = "1991-01-01",
    end: str = "2020-12-31",
    *,
    seed: int = 2026,
) -> pd.Series:
    """Build a deterministic 30-year non-negative daily precipitation Series."""
    idx = pd.date_range(start, end, freq="D", name="date")
    rng = np.random.default_rng(seed)
    values = rng.gamma(shape=1.4, scale=2.5, size=len(idx))
    return pd.Series(values, index=idx, name="precip_mm", dtype="float64")


def _make_markov_history(pattern: list[float], repeats: int = 15) -> pd.Series:
    """Build a dated daily precipitation Series from a repeating numeric pattern."""
    vals = pattern * repeats
    idx = pd.date_range("2026-01-01", periods=len(vals), freq="D", name="date")
    return pd.Series(vals, index=idx, name="precip_mm", dtype="float64")


def _make_forecast_df(
    start: str,
    probs: list[float | None],
    *,
    column: str = "precip_prob_pct",
) -> pd.DataFrame:
    """Build a daily forecast DataFrame starting at ``start`` (J+0)."""
    idx = pd.date_range(start, periods=len(probs), freq="D", name="date")
    return pd.DataFrame({column: probs}, index=idx)


# ---------------------------------------------------------------------------
# drought_severity (FR-WE-62, CR-0005 / DC-WE-03)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-62")
@pytest.mark.parametrize(
    ("spi_value", "expected"),
    [
        (2.5, "extremely_wet"),
        (2.0, "extremely_wet"),
        (1.999999, "very_wet"),
        (1.5, "very_wet"),
        (1.499999, "moderately_wet"),
        (1.0, "moderately_wet"),
        (0.999999, "near_normal"),
        (0.0, "near_normal"),
        (-0.999999, "near_normal"),
        (-1.0, "moderately_dry"),
        (-1.499999, "moderately_dry"),
        (-1.5, "severely_dry"),
        (-1.999999, "severely_dry"),
        (-2.0, "extremely_dry"),
        (-3.5, "extremely_dry"),
    ],
)
def test_drought_severity_exact_seven_mckee_classes(
    spi_value: float,
    expected: str,
) -> None:
    """drought_severity enforces all 7 exact McKee (1993) / WMO-No. 1090 boundaries."""
    assert drought_severity(spi_value) == expected


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-62")
@pytest.mark.parametrize(
    "invalid",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        np.bool_(True),
        "0.0",
        None,
    ],
)
def test_drought_severity_rejects_non_finite_or_non_numeric(invalid: Any) -> None:
    """Non-finite, boolean, and non-numeric values raise ValidationError(argument='spi_value')."""
    with pytest.raises(ValidationError) as exc_info:
        drought_severity(invalid)
    assert exc_info.value.argument == "spi_value"


# ---------------------------------------------------------------------------
# spi (FR-WE-60, FR-WE-61, CR-0005 / DC-WE-03)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.parametrize("window_months", [1, 3, 6, 12])
def test_spi_supports_standard_wmo_scales_on_30_years(window_months: int) -> None:
    """SPI computes finite WMO-stratified values across standard scales 1, 3, 6, 12."""
    series = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=101)
    before = series.copy(deep=True)
    prov = (
        ProvenanceEntry(
            source="open-meteo",
            simulated=False,
            fetched_at_utc=datetime(2026, 6, 1, tzinfo=UTC),
        ),
    )

    res = spi(series, window_months=window_months, provenance=prov)

    assert isinstance(res, SPIResult)
    assert res.window_months == window_months
    assert res.reference_month == 12
    assert res.sample_years == 30
    assert res.zero_probability == 0.0
    assert res.precip_total_mm > 0.0
    assert np.isfinite(res.spi)
    assert res.severity == drought_severity(res.spi)
    assert res.simulated is False
    assert res.input_provenance == prov
    pd.testing.assert_series_equal(series, before)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
def test_spi_supports_window_24_when_31_years_available() -> None:
    """Maximum supported scale window_months=24 succeeds with 30 complete 24-month occurrences."""
    series = _make_daily_gamma_series("1990-01-01", "2020-12-31", seed=202)
    res = spi(series, window_months=24)
    assert res.window_months == 24
    assert res.reference_month == 12
    assert res.sample_years == 30


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.parametrize("bad_window", [0, -3, 25, True, False, 3.0, "3"])
def test_spi_rejects_invalid_window_months(bad_window: Any) -> None:
    """window_months outside 1..24 or non-int raises ValidationError(argument='window_months')."""
    series = _make_daily_gamma_series("1991-01-01", "2020-12-31")
    with pytest.raises(ValidationError) as exc_info:
        spi(series, window_months=bad_window)
    assert exc_info.value.argument == "window_months"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-61")
def test_spi_zero_mass_exact_wmo_h0_equals_q() -> None:
    """When x = 0 and q > 0, WMO-No. 1090 gives H(0) = q and SPI = norm.ppf(q)."""
    series = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=303)
    # Zero out OND for 10 years including the target year 2020 (q = 10/30).
    zero_years = set(range(2011, 2021))
    mask = series.index.year.isin(zero_years) & series.index.month.isin([10, 11, 12])
    series.loc[mask] = 0.0

    res = spi(series, window_months=3)
    expected_q = 10.0 / 30.0
    expected_spi = float(stats.norm.ppf(expected_q))

    assert res.precip_total_mm == 0.0
    assert res.zero_probability == pytest.approx(expected_q, abs=1e-12)
    assert res.spi == pytest.approx(expected_spi, abs=1e-9)
    assert res.severity == drought_severity(expected_spi)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-61")
def test_spi_excludes_incomplete_calendar_months_without_zero_imputation() -> None:
    """A single NaN or missing leap day excludes its calendar month from SPI."""
    series = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=404)

    # 1. Single NaN in historical December 2005 drops complete OND occurrences from 30 to 29.
    with_hist_nan = series.copy(deep=True)
    with_hist_nan.loc[pd.Timestamp("2005-12-15")] = np.nan
    with pytest.raises(DataError) as exc_hist:
        spi(with_hist_nan, window_months=3)
    assert exc_hist.value.required_count == 30
    assert exc_hist.value.available_count == 29
    assert exc_hist.value.missing_count == 1

    # 2. Single NaN in Oct 2020 makes latest OND window incomplete (2 of 3 months complete).
    with_recent_nan = series.copy(deep=True)
    with_recent_nan.loc[pd.Timestamp("2020-10-10")] = np.nan
    with pytest.raises(DataError) as exc_recent:
        spi(with_recent_nan, window_months=3)
    assert exc_recent.value.required_count == 3
    assert exc_recent.value.available_count == 2
    assert exc_recent.value.missing_count == 1

    # 3. Missing leap day (2020-02-29) excludes Feb 2020 instead of treating 28 days as complete.
    feb_series = _make_daily_gamma_series("1990-12-01", "2020-02-29", seed=405)
    feb_missing_leap = feb_series.drop(index=pd.Timestamp("2020-02-29"))
    res_jan = spi(feb_missing_leap, window_months=1)
    assert res_jan.reference_month == 1
    assert res_jan.sample_years == 30


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
def test_spi_mid_month_partial_tail_targets_latest_complete_month() -> None:
    """When the final calendar month is partial, SPI targets the previous complete month."""
    series = _make_daily_gamma_series("1991-01-01", "2020-12-15", seed=505)
    res = spi(series, window_months=3)
    assert res.reference_month == 11
    assert res.sample_years == 30


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-61")
@pytest.mark.requirement("CC-02")
def test_spi_raises_data_error_on_empty_few_years_few_positives_constant_and_fit_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SPI raises DataError with CC-02 counts on all FR-WE-61 insufficiency/degeneracy paths."""
    # Empty series
    empty = pd.Series([], index=pd.DatetimeIndex([], name="date"), dtype="float64")
    with pytest.raises(DataError) as exc_empty:
        spi(empty, window_months=3)
    assert exc_empty.value.required_count == 30
    assert exc_empty.value.available_count == 0

    # No complete month at all
    short_partial = _make_daily_gamma_series("2020-06-01", "2020-06-15")
    with pytest.raises(DataError) as exc_none:
        spi(short_partial, window_months=1)
    assert exc_none.value.available_count == 0

    # Fewer than 30 target-month occurrences (29 years)
    s29 = _make_daily_gamma_series("1992-01-01", "2020-12-31", seed=601)
    with pytest.raises(DataError) as exc_29:
        spi(s29, window_months=3)
    assert exc_29.value.required_count == 30
    assert exc_29.value.available_count == 29
    assert exc_29.value.missing_count == 1

    # Fewer than 10 positive totals (21 zeros + 9 positives)
    s_few_pos = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=602)
    mask_21 = s_few_pos.index.year.isin(range(1991, 2012)) & s_few_pos.index.month.isin(
        [10, 11, 12]
    )
    s_few_pos.loc[mask_21] = 0.0
    with pytest.raises(DataError) as exc_pos:
        spi(s_few_pos, window_months=3)
    assert exc_pos.value.required_count == 10
    assert exc_pos.value.available_count == 9
    assert exc_pos.value.missing_count == 1

    # Constant positive totals -> degenerate Gamma distribution -> DataError (no silent 0.0)
    idx_30 = pd.date_range("1991-01-01", "2020-12-31", freq="D")
    s_const = pd.Series(1.0, index=idx_30, dtype="float64")
    with pytest.raises(DataError, match="identical"):
        spi(s_const, window_months=3)

    # Gamma fit exception -> DataError
    s30 = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=603)
    monkeypatch.setattr(
        stats.gamma,
        "fit",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("convergence")),
    )
    with pytest.raises(DataError, match="Gamma MLE fit failed"):
        spi(s30, window_months=3)

    # Gamma fit returning invalid parameters -> DataError
    monkeypatch.setattr(stats.gamma, "fit", lambda *_a, **_k: (0.0, 0.0, 1.0))
    with pytest.raises(DataError, match="invalid parameters"):
        spi(s30, window_months=3)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("FR-WE-74")
def test_spi_validation_errors_immutability_and_viral_simulated() -> None:
    """SPI validates inputs, sorts without mutating, stays frozen, and propagates simulated."""
    with pytest.raises(ValidationError) as exc_type:
        spi([1.0, 2.0])  # type: ignore[arg-type]
    assert exc_type.value.argument == "precip_mm"

    with pytest.raises(ValidationError) as exc_idx:
        spi(pd.Series([1.0, 2.0, 3.0]))
    assert exc_idx.value.argument == "precip_mm"

    s30 = _make_daily_gamma_series("1991-01-01", "2020-12-31", seed=707)
    bad_neg = s30.copy(deep=True)
    bad_neg.iloc[0] = -0.1
    with pytest.raises(ValidationError) as exc_neg:
        spi(bad_neg)
    assert exc_neg.value.argument == "precip_mm"

    # Unsorted input + viral simulated via ProvenanceEntry
    reversed_series = s30.iloc[::-1].copy(deep=True)
    sim_prov = (
        ProvenanceEntry(
            source="kadi-synthetic-weather",
            simulated=True,
            fetched_at_utc=datetime(2026, 6, 1, tzinfo=UTC),
        ),
    )
    res = spi(reversed_series, window_months=3, provenance=sim_prov, simulated=False)
    expected = spi(s30, window_months=3)
    assert res.spi == pytest.approx(expected.spi, abs=1e-12)
    assert res.simulated is True
    assert reversed_series.index[0] == pd.Timestamp("2020-12-31")

    with pytest.raises(FrozenInstanceError):
        res.spi = 0.0  # type: ignore[misc]


# ---------------------------------------------------------------------------
# markov_transitions (FR-WE-63, FR-WE-64)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("FR-WE-64")
def test_markov_transitions_analytical_sequence_and_nan_calendar_gaps() -> None:
    """Markov matches hand-computed probabilities and skips NaN and calendar gaps."""
    # Repeating cycle [D, W, W, D] * 10 = 40 days, 39 transitions:
    # Each block [D, W, W, D] has: D->W (1), W->W (1), W->D (1), plus 9 boundary D->D.
    # Total from D: 9 D->D + 10 D->W = 19 -> p_dd=9/19, p_dw=10/19.
    # Total from W: 10 W->W + 10 W->D = 20 -> p_ww=0.5, p_wd=0.5.
    seq = _make_markov_history([0.0, 5.0, 2.0, 0.5], repeats=10)
    before = seq.copy(deep=True)
    res = markov_transitions(seq, min_mm=1.0, min_transitions=30)

    assert isinstance(res, MarkovResult)
    assert res.transitions_count == 39
    assert res.p_dry_dry == pytest.approx(9.0 / 19.0, abs=1e-12)
    assert res.p_dry_wet == pytest.approx(10.0 / 19.0, abs=1e-12)
    assert res.p_wet_dry == pytest.approx(0.5, abs=1e-12)
    assert res.p_wet_wet == pytest.approx(0.5, abs=1e-12)
    assert res.p_dry_dry + res.p_dry_wet == pytest.approx(1.0, abs=1e-12)
    assert res.p_wet_dry + res.p_wet_wet == pytest.approx(1.0, abs=1e-12)
    pd.testing.assert_series_equal(seq, before)

    # Inserting a single NaN in the interior removes exactly 2 adjacent pairs (39 -> 37).
    with_nan = seq.copy(deep=True)
    with_nan.iloc[10] = np.nan
    res_nan = markov_transitions(with_nan, min_mm=1.0, min_transitions=30)
    assert res_nan.transitions_count == 37

    # Dropping one calendar date creates a calendar gap -> reindexed as NaN -> 37 transitions.
    with_gap = seq.drop(index=seq.index[10])
    res_gap = markov_transitions(with_gap, min_mm=1.0, min_transitions=30)
    assert res_gap.transitions_count == 37
    assert res_gap == res_nan


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-02")
def test_markov_transitions_all_dry_all_wet_and_error_paths() -> None:
    """Unobserved states report 0.0 (no 0.5 fallback) and insufficient data raises DataError."""
    all_dry = pd.Series([0.0] * 35)
    res_dry = markov_transitions(all_dry, min_mm=1.0)
    assert (res_dry.p_dry_dry, res_dry.p_dry_wet) == (1.0, 0.0)
    assert (res_dry.p_wet_dry, res_dry.p_wet_wet) == (0.0, 0.0)

    all_wet = pd.Series([5.0] * 35)
    res_wet = markov_transitions(all_wet, min_mm=1.0)
    assert (res_wet.p_dry_dry, res_wet.p_dry_wet) == (0.0, 0.0)
    assert (res_wet.p_wet_dry, res_wet.p_wet_wet) == (0.0, 1.0)

    # Fewer than min_transitions
    short = pd.Series([0.0, 5.0] * 10)  # 19 transitions
    with pytest.raises(DataError) as exc_short:
        markov_transitions(short, min_transitions=30)
    assert exc_short.value.required_count == 30
    assert exc_short.value.available_count == 19
    assert exc_short.value.missing_count == 11

    with pytest.raises(DataError) as exc_single:
        markov_transitions(pd.Series([1.0]), min_transitions=1)
    assert exc_single.value.available_count == 0

    with pytest.raises(ValidationError) as exc_mm:
        markov_transitions(all_dry, min_mm=0.0)
    assert exc_mm.value.argument == "min_mm"

    with pytest.raises(ValidationError) as exc_mt:
        markov_transitions(all_dry, min_transitions=0)
    assert exc_mt.value.argument == "min_transitions"

    with pytest.raises(ValidationError) as exc_neg:
        markov_transitions(pd.Series([-1.0] * 40))
    assert exc_neg.value.argument == "precip_mm"


# ---------------------------------------------------------------------------
# hurst_exponent (FR-WE-65, CR-0005 / 3C-1)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-65")
def test_hurst_exponent_white_noise_and_persistent_random_walk() -> None:
    """White noise lies in [0.40, 0.65] and integrated random walk exceeds 0.65 (OR-WE-11)."""
    rng = np.random.default_rng(2026)
    noise = pd.Series(rng.normal(size=5000))
    walk = pd.Series(np.cumsum(noise.to_numpy()))

    res_noise = hurst_exponent(noise)
    res_walk = hurst_exponent(walk)

    assert isinstance(res_noise, HurstResult)
    assert res_noise.sample_days == 5000
    assert 0.40 <= res_noise.hurst_exponent <= 0.65
    assert res_walk.hurst_exponent > 0.65
    assert 0.01 <= res_walk.hurst_exponent <= 0.99


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-65")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-02")
def test_hurst_exponent_missing_data_calendar_gaps_zero_std_and_insufficient_scales() -> (
    None
):
    """Hurst reindexes calendar gaps, skips NaN/constant blocks, and never falls back to 0.5."""
    rng = np.random.default_rng(99)
    idx = pd.date_range("2020-01-01", periods=300, freq="D")
    dated = pd.Series(rng.gamma(1.5, 2.0, size=300), index=idx)
    before = dated.copy(deep=True)

    # Calendar gap produces identical result to explicit NaN on that date (no date collapsing).
    with_gap = dated.drop(index=idx[120])
    with_nan = dated.copy(deep=True)
    with_nan.iloc[120] = np.nan
    res_gap = hurst_exponent(with_gap)
    res_nan = hurst_exponent(with_nan)
    assert res_gap.sample_days == 299
    assert res_gap.hurst_exponent == pytest.approx(res_nan.hurst_exponent, abs=1e-12)
    pd.testing.assert_series_equal(dated, before)

    # NaN every 9 days across 500 days: > 100 finite points, but 0 complete blocks of size >= 10.
    gapped = pd.Series(rng.normal(size=500))
    gapped.iloc[::9] = np.nan
    with pytest.raises(DataError) as exc_scales:
        hurst_exponent(gapped)
    assert exc_scales.value.required_count == 3
    assert exc_scales.value.available_count == 0

    # Constant series (zero std in every block) -> DataError (no silent 0.5 fallback).
    with pytest.raises(DataError) as exc_const:
        hurst_exponent(pd.Series([0.0] * 300))
    assert exc_const.value.required_count == 3
    assert exc_const.value.available_count == 0

    # Fewer than 100 finite observations (120 rows with 25 NaNs = 95 finite).
    too_few = pd.Series(rng.normal(size=120))
    too_few.iloc[:25] = np.nan
    with pytest.raises(DataError) as exc_obs:
        hurst_exponent(too_few)
    assert exc_obs.value.required_count == 100
    assert exc_obs.value.available_count == 95
    assert exc_obs.value.missing_count == 5

    # max_window_days=15 yields only 2 scales (10, 15) -> DataError(required=3, available=2).
    with pytest.raises(DataError) as exc_maxw:
        hurst_exponent(dated, max_window_days=15)
    assert exc_maxw.value.required_count == 3
    assert exc_maxw.value.available_count == 2

    # Invalid arguments -> ValidationError.
    with pytest.raises(ValidationError) as exc_arg:
        hurst_exponent(dated, max_window_days=9)
    assert exc_arg.value.argument == "max_window_days"

    inf_series = dated.copy(deep=True)
    inf_series.iloc[0] = float("inf")
    with pytest.raises(ValidationError) as exc_inf:
        hurst_exponent(inf_series)
    assert exc_inf.value.argument == "precip_mm"


# ---------------------------------------------------------------------------
# RainProbResult & rain_probability (DE-6-A, FR-WE-66, FR-WE-67, FR-MA-39)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-MA-39")
@pytest.mark.requirement("FR-WE-74")
def test_rain_prob_result_slots_base_invariants_and_markov_event_sync() -> None:
    """RainProbResult enforces slots=True base & subclass invariants and derives markov_event."""
    for threshold, expected_label in (
        (1.0, "daily_sum_ge_1.0mm"),
        (2.5, "daily_sum_ge_2.5mm"),
        (5.0, "daily_sum_ge_5.0mm"),
    ):
        res = RainProbResult(
            tomorrow=0.35,
            days=3,
            simulated=False,
            input_provenance=(),
            min_mm=threshold,
            issued_at_utc=datetime(
                2026, 6, 1, 13, 0, tzinfo=timezone(timedelta(hours=1))
            ),
        )
        assert isinstance(res, RainProbabilityResult)
        assert not hasattr(res, "__dict__")
        assert res.markov_event == expected_label
        assert res.issued_at_utc == datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
        assert res.experimental is True
        assert res.calibrated is False
        assert res.event_aligned is False

    # Base RainProbabilityResult.__post_init__ checks must run under slots=True.
    for bad_tomorrow in (-0.01, 1.01, float("nan")):
        with pytest.raises(ValueError, match="tomorrow"):
            RainProbResult(
                tomorrow=bad_tomorrow,
                days=1,
                simulated=False,
                input_provenance=(),
            )
    with pytest.raises(ValueError, match="days"):
        RainProbResult(tomorrow=0.5, days=0, simulated=False, input_provenance=())

    # Subclass min_mm, issued_at_utc, and event_aligned invariants.
    for bad_mm in (0.0, -1.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="min_mm"):
            RainProbResult(
                tomorrow=0.5,
                days=1,
                simulated=False,
                input_provenance=(),
                min_mm=bad_mm,  # type: ignore[arg-type]
            )
    with pytest.raises(ValueError, match="timezone-aware"):
        RainProbResult(
            tomorrow=0.5,
            days=1,
            simulated=False,
            input_provenance=(),
            issued_at_utc=datetime(2026, 6, 1, 12, 0),
        )
    with pytest.raises(ValueError, match="event_aligned"):
        RainProbResult(
            tomorrow=0.5,
            days=1,
            simulated=False,
            input_provenance=(),
            min_mm=2.5,
            forecast_event="daily_sum_ge_1.0mm",
            event_aligned=True,
        )

    aligned_ok = RainProbResult(
        tomorrow=0.5,
        days=1,
        simulated=False,
        input_provenance=(),
        min_mm=2.5,
        forecast_event="daily_sum_ge_2.5mm",
        event_aligned=True,
    )
    assert aligned_ok.event_aligned is True
    assert aligned_ok.forecast_event == aligned_ok.markov_event

    # Immutability on dataclasses and PROVISIONAL_FORECAST_WEIGHTS.
    with pytest.raises(FrozenInstanceError):
        aligned_ok.tomorrow = 0.2  # type: ignore[misc]
    with pytest.raises(TypeError):
        PROVISIONAL_FORECAST_WEIGHTS[1] = 0.5  # type: ignore[index]

    drought_res = DroughtResult(
        method="spi",
        spi=None,
        markov=None,
        hurst=None,
        simulated=False,
        input_provenance=(),
    )
    with pytest.raises(FrozenInstanceError):
        drought_res.method = "markov"  # type: ignore[misc]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-WE-67")
@pytest.mark.requirement("FR-MA-39")
def test_rain_probability_exact_multistep_markov_and_nan_inf_exclusion() -> None:
    """rain_probability computes exact J+1..J+7 blends with pure Markov and excludes NaN/inf."""
    # History ends on a wet day (5.0): repeating [0.0, 5.0, 2.0, 0.0] * 10 (ends on 0.0 -> dry!)
    # Let's make history end explicitly on wet day: [0.0, 5.0, 2.0, 0.0] * 10 + [5.0].
    pattern = [0.0, 5.0, 2.0, 0.0] * 10 + [5.0]
    hist = pd.Series(
        pattern,
        index=pd.date_range("2026-01-01", periods=len(pattern), freq="D", name="date"),
    )
    markov = markov_transitions(hist, min_mm=1.0)
    P = np.array(
        [
            [markov.p_dry_dry, markov.p_dry_wet],
            [markov.p_wet_dry, markov.p_wet_wet],
        ],
        dtype=np.float64,
    )

    # 8-row forecast: J+0 (2026-03-01) through J+7 (2026-03-08).
    # Put NaN at J+2, +inf at J+4, -inf at J+6 to test FR-WE-67.
    fc_probs: list[float | None] = [
        99.0,  # J+0 (must NEVER appear in horizons!)
        80.0,  # J+1
        float("nan"),  # J+2 -> excluded
        60.0,  # J+3
        float("inf"),  # J+4 -> excluded
        25.0,  # J+5
        float("-inf"),  # J+6 -> excluded
        10.0,  # J+7
    ]
    fc = _make_forecast_df("2026-03-01", fc_probs)
    fc_before = fc.copy(deep=True)
    hist_before = hist.copy(deep=True)
    prov = (
        ProvenanceEntry(
            source="open-meteo",
            simulated=False,
            fetched_at_utc=datetime(2026, 3, 1, 6, 0, tzinfo=UTC),
        ),
    )

    res = rain_probability(
        fc,
        hist,
        days=7,
        min_mm=1.0,
        issued_at_utc=datetime(2026, 3, 1, 6, 0, tzinfo=UTC),
        provenance=prov,
    )

    assert isinstance(res, RainProbResult)
    assert isinstance(res, RainProbabilityResult)
    assert res.days == 7
    assert len(res.horizons) == 7
    assert res.experimental is True
    assert res.calibrated is False
    assert res.event_aligned is False
    assert res.forecast_event == "max_hourly_gt_0.1mm"
    assert res.markov_event == "daily_sum_ge_1.0mm"
    assert res.tomorrow == res.horizons[0].prob

    # Verify pure multi-step Markov propagation without recursive contamination.
    state = np.array([0.0, 1.0], dtype=np.float64)  # last day in hist is wet
    for k in range(1, 8):
        state = state @ P
        expected_markov = float(state[1])
        day_item = res.horizons[k - 1]
        assert isinstance(day_item, DailyRainProb)
        assert day_item.horizon_days == k
        assert day_item.valid_date == date(2026, 3, 1) + timedelta(days=k)
        assert day_item.markov_prob == pytest.approx(expected_markov, abs=1e-12)

        raw = fc_probs[k]
        assert raw is not None
        if np.isfinite(raw):
            w_fc = PROVISIONAL_FORECAST_WEIGHTS[k]
            expected_blend = w_fc * (raw / 100.0) + (1.0 - w_fc) * expected_markov
            assert day_item.forecast_prob == pytest.approx(raw / 100.0, abs=1e-12)
            assert day_item.forecast_weight == pytest.approx(w_fc, abs=1e-12)
            assert day_item.prob == pytest.approx(expected_blend, abs=1e-12)
        else:
            # FR-WE-67: NaN/+inf/-inf excluded without inflating risk to 1.0.
            assert day_item.forecast_prob is None
            assert day_item.forecast_weight == 0.0
            assert day_item.prob == pytest.approx(expected_markov, abs=1e-12)
            assert day_item.prob < 1.0

    pd.testing.assert_frame_equal(fc, fc_before)
    pd.testing.assert_series_equal(hist, hist_before)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-66")
def test_rain_probability_event_aligned_opt_in_and_strict_rejections() -> None:
    """event_aligned=True succeeds only with daily_precip_prob_pct, matching threshold, and daily provenance."""
    hist = _make_markov_history([0.0, 5.0], repeats=25)
    fc_aligned = _make_forecast_df(
        "2026-06-01",
        [20.0, 70.0, 30.0],
        column="daily_precip_prob_pct",
    )
    daily_prov = (
        ProvenanceEntry(
            source="open-meteo-ensemble-daily",
            simulated=False,
            fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
        ),
    )

    res = rain_probability(
        fc_aligned,
        hist,
        days=2,
        min_mm=2.5,
        daily_prob_threshold_mm=2.5,
        event_aligned=True,
        forecast_weights={1: 0.9, 2: 0.8},
        provenance=daily_prov,
    )
    assert res.event_aligned is True
    assert res.forecast_event == "daily_sum_ge_2.5mm"
    assert res.markov_event == "daily_sum_ge_2.5mm"
    assert res.calibrated is False
    assert res.experimental is True
    assert res.horizons[0].forecast_weight == pytest.approx(0.9)

    # Rejection 1: missing daily_prob_threshold_mm
    with pytest.raises(ValidationError) as exc1:
        rain_probability(
            fc_aligned,
            hist,
            days=1,
            min_mm=2.5,
            event_aligned=True,
            provenance=daily_prov,
        )
    assert exc1.value.argument == "daily_prob_threshold_mm"

    # Rejection 2: threshold mismatch
    with pytest.raises(ValidationError) as exc2:
        rain_probability(
            fc_aligned,
            hist,
            days=1,
            min_mm=2.5,
            daily_prob_threshold_mm=1.0,
            event_aligned=True,
            provenance=daily_prov,
        )
    assert exc2.value.argument == "daily_prob_threshold_mm"

    # Rejection 3: missing daily_precip_prob_pct column (only max-hourly column present)
    fc_hourly = _make_forecast_df("2026-06-01", [20.0, 70.0], column="precip_prob_pct")
    with pytest.raises(ValidationError) as exc3:
        rain_probability(
            fc_hourly,
            hist,
            days=1,
            min_mm=2.5,
            daily_prob_threshold_mm=2.5,
            event_aligned=True,
            provenance=daily_prov,
        )
    assert exc3.value.argument == "forecast"

    # Rejection 4: empty provenance
    with pytest.raises(ValidationError) as exc4:
        rain_probability(
            fc_aligned,
            hist,
            days=1,
            min_mm=2.5,
            daily_prob_threshold_mm=2.5,
            event_aligned=True,
            provenance=(),
        )
    assert exc4.value.argument == "provenance"

    # All recognized daily-sum forecast sources (including case/whitespace normalization
    # and combination with historical CHIRPS provenance) are accepted.
    for recognized in (
        "  Open-Meteo-Ensemble-Daily  ",
        "ecmwf-ens-daily",
        "noaa-gefs-daily",
        "meteo-benin-daily-calibrated",
    ):
        combo_prov = (
            ProvenanceEntry(
                source="chirps",
                simulated=False,
                fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
            ProvenanceEntry(
                source=recognized,
                simulated=False,
                fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
        )
        res_ok = rain_probability(
            fc_aligned,
            hist,
            days=1,
            min_mm=2.5,
            daily_prob_threshold_mm=2.5,
            event_aligned=True,
            provenance=combo_prov,
        )
        assert res_ok.event_aligned is True
        assert res_ok.forecast_event == "daily_sum_ge_2.5mm"

    # Rejection 5: Open-Meteo max-hourly sources forbidden (even if mixed with recognized daily)
    for bad_source in ("open-meteo", "open-meteo-forecast", "open-meteo-v1-forecast"):
        bad_prov = (
            ProvenanceEntry(
                source=bad_source,
                simulated=False,
                fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
        )
        with pytest.raises(ValidationError) as exc5:
            rain_probability(
                fc_aligned,
                hist,
                days=1,
                min_mm=2.5,
                daily_prob_threshold_mm=2.5,
                event_aligned=True,
                provenance=bad_prov,
            )
        assert exc5.value.argument == "provenance"

        mixed_bad = (
            bad_prov[0],
            ProvenanceEntry(
                source="open-meteo-ensemble-daily",
                simulated=False,
                fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
        )
        with pytest.raises(ValidationError) as exc5_mixed:
            rain_probability(
                fc_aligned,
                hist,
                days=1,
                min_mm=2.5,
                daily_prob_threshold_mm=2.5,
                event_aligned=True,
                provenance=mixed_bad,
            )
        assert exc5_mixed.value.argument == "provenance"

    # Rejection 6: Fail-closed allow-list rejects undocumented, arbitrary, or historical-only sources
    for unrecognized in (
        "foo",
        "custom-model",
        "open-meteo-v1",
        "chirps",
        "soilgrids",
        "kadi-synthetic-weather",
    ):
        unrecognized_prov = (
            ProvenanceEntry(
                source=unrecognized,
                simulated=False,
                fetched_at_utc=datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
            ),
        )
        with pytest.raises(ValidationError) as exc6:
            rain_probability(
                fc_aligned,
                hist,
                days=1,
                min_mm=2.5,
                daily_prob_threshold_mm=2.5,
                event_aligned=True,
                provenance=unrecognized_prov,
            )
        assert exc6.value.argument == "provenance"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-WE-67")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-02")
def test_rain_probability_validation_and_data_errors() -> None:
    """rain_probability rejects invalid arguments, out-of-range finite probs, and missing horizons/history."""
    hist = _make_markov_history([0.0, 5.0], repeats=25)
    fc = _make_forecast_df("2026-06-01", [10.0, 50.0, 40.0])

    # Invalid days
    for bad_days in (0, 8, -1, True):
        with pytest.raises(ValidationError) as exc_d:
            rain_probability(fc, hist, days=bad_days)  # type: ignore[arg-type]
        assert exc_d.value.argument == "days"

    # Finite out-of-range forecast probabilities (< 0 or > 100) -> ValidationError
    for bad_prob in (-0.1, 100.1):
        bad_fc = _make_forecast_df("2026-06-01", [10.0, bad_prob])
        with pytest.raises(ValidationError) as exc_p:
            rain_probability(bad_fc, hist, days=1)
        assert exc_p.value.argument == "forecast"

    # Invalid forecast_weights
    for bad_w in ({1: 1.5}, {1: -0.1}, {1: True}, {True: 0.5}, {2: 0.5}):
        with pytest.raises(ValidationError) as exc_w:
            rain_probability(fc, hist, days=1, forecast_weights=bad_w)  # type: ignore[arg-type]
        assert exc_w.value.argument == "forecast_weights"

    # Missing J+3 horizon date -> DataError with CC-02 counts
    with pytest.raises(DataError) as exc_miss:
        rain_probability(fc, hist, days=3, issue_date="2026-06-01")
    assert exc_miss.value.required_count == 3
    assert exc_miss.value.available_count == 2
    assert exc_miss.value.missing_count == 1

    # Insufficient historical Markov transitions -> DataError (no 0.5/0.5 fallback)
    short_hist = _make_markov_history([0.0, 5.0], repeats=5)
    with pytest.raises(DataError) as exc_hist:
        rain_probability(fc, short_hist, days=1)
    assert exc_hist.value.required_count == 30

    # Last day is wet but zero wet->* transitions observed -> DataError
    single_tail_wet = pd.Series([0.0] * 35 + [5.0])
    with pytest.raises(DataError, match="outgoing transitions from a wet day"):
        rain_probability(fc, single_tail_wet, days=1)

    # Benin local date derived from issued_at_utc across UTC midnight boundary:
    # 2026-06-01T23:30Z == 2026-06-02T00:30 Africa/Porto-Novo -> issue_date=2026-06-02 -> J+1=2026-06-03.
    fc_tz = _make_forecast_df("2026-06-02", [10.0, 65.0])
    res_tz = rain_probability(
        fc_tz,
        hist,
        days=1,
        issued_at_utc=datetime(2026, 6, 1, 23, 30, tzinfo=UTC),
    )
    assert res_tz.horizons[0].valid_date == date(2026, 6, 3)
    assert res_tz.horizons[0].forecast_prob == pytest.approx(0.65)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("CC-02")
def test_drought_additional_defensive_validation_branches() -> None:
    """Defensive input validation branches raise explicit ValidationError or DataError."""
    hist = _make_markov_history([0.0, 5.0], repeats=25)
    fc = _make_forecast_df("2026-06-01", [10.0, 50.0])

    # Provenance and simulated validation
    with pytest.raises(ValidationError) as exc_sim:
        markov_transitions(hist, simulated="yes")  # type: ignore[arg-type]
    assert exc_sim.value.argument == "simulated"

    with pytest.raises(ValidationError) as exc_prov_type:
        markov_transitions(hist, provenance="open-meteo")  # type: ignore[arg-type]
    assert exc_prov_type.value.argument == "provenance"

    with pytest.raises(ValidationError) as exc_prov_item:
        markov_transitions(hist, provenance=("not-an-entry",))  # type: ignore[arg-type]
    assert exc_prov_item.value.argument == "provenance"

    with pytest.raises(ValidationError) as exc_mm_str:
        markov_transitions(hist, min_mm="1.0")  # type: ignore[arg-type]
    assert exc_mm_str.value.argument == "min_mm"

    # ISO string date index (accepted) and duplicate date index (rejected)
    iso_dates = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(40)]
    res_iso = markov_transitions(pd.Series([0.0, 5.0] * 20, index=iso_dates))
    assert res_iso.transitions_count == 39

    dup_idx = pd.DatetimeIndex(["2026-01-01", "2026-01-01", "2026-01-02"])
    with pytest.raises(ValidationError) as exc_dup:
        markov_transitions(pd.Series([0.0, 1.0, 2.0], index=dup_idx))
    assert exc_dup.value.argument == "precip_mm"

    # SPI with fewer total months than window_months
    two_months = _make_daily_gamma_series("2020-01-01", "2020-02-29")
    with pytest.raises(DataError) as exc_short_win:
        spi(two_months, window_months=3)
    assert exc_short_win.value.required_count == 3
    assert exc_short_win.value.available_count == 2

    # rain_probability defensive input checks
    with pytest.raises(ValidationError) as exc_ev_bool:
        rain_probability(fc, hist, event_aligned="no")  # type: ignore[arg-type]
    assert exc_ev_bool.value.argument == "event_aligned"

    with pytest.raises(ValidationError) as exc_naive_dt:
        rain_probability(fc, hist, issued_at_utc=datetime(2026, 6, 1, 12, 0))
    assert exc_naive_dt.value.argument == "issued_at_utc"

    with pytest.raises(ValidationError) as exc_not_df:
        rain_probability("not-a-df", hist)  # type: ignore[arg-type]
    assert exc_not_df.value.argument == "forecast"

    with pytest.raises(ValidationError) as exc_w_type:
        rain_probability(fc, hist, forecast_weights=[0.8])  # type: ignore[arg-type]
    assert exc_w_type.value.argument == "forecast_weights"

    with pytest.raises(ValidationError) as exc_bad_daily_thr:
        rain_probability(fc, hist, daily_prob_threshold_mm=-1.0)
    assert exc_bad_daily_thr.value.argument == "daily_prob_threshold_mm"

    fc_no_col = pd.DataFrame(
        {"precip_mm": [0.0, 2.0]},
        index=pd.date_range("2026-06-01", periods=2, freq="D", name="date"),
    )
    with pytest.raises(ValidationError) as exc_no_col:
        rain_probability(fc_no_col, hist, days=1)
    assert exc_no_col.value.argument == "forecast"

    fc_empty = pd.DataFrame(
        {"precip_prob_pct": pd.Series([], dtype="float64")},
        index=pd.DatetimeIndex([], name="date"),
    )
    with pytest.raises(DataError) as exc_empty_fc:
        rain_probability(fc_empty, hist, days=1)
    assert exc_empty_fc.value.available_count == 0

    fc_bool = pd.DataFrame(
        {"precip_prob_pct": [True, False]},
        index=pd.date_range("2026-06-01", periods=2, freq="D", name="date"),
    )
    with pytest.raises(ValidationError) as exc_bool_fc:
        rain_probability(fc_bool, hist, days=1)
    assert exc_bool_fc.value.argument == "forecast"

    fc_str = pd.DataFrame(
        {"precip_prob_pct": ["10", "bad"]},
        index=pd.date_range("2026-06-01", periods=2, freq="D", name="date"),
    )
    with pytest.raises(ValidationError) as exc_str_fc:
        rain_probability(fc_str, hist, days=1)
    assert exc_str_fc.value.argument == "forecast"

    # Last day is dry but zero dry->* transitions observed -> DataError
    single_tail_dry = pd.Series([5.0] * 35 + [0.0])
    with pytest.raises(DataError, match="outgoing transitions from a dry day"):
        rain_probability(fc, single_tail_dry, days=1)
