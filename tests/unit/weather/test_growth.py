"""Unit tests for ``kadi.weather.growth`` (``growing_degree_days`` and ``CROP_PARAMS``).

Covers ``FR-WE-40`` through ``FR-WE-44``, ``FR-WE-74``, ``CC-01``, ``CC-02``,
``CC-05``, ``CC-06``, and ``CC-12``.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather.growth import (
    CROP_PARAMS,
    CropGrowthParams,
    GDDResult,
    growing_degree_days,
)


def _prov(source: str = "open-meteo", *, simulated: bool = False) -> ProvenanceEntry:
    return ProvenanceEntry(
        source=source,
        simulated=simulated,
        fetched_at_utc=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-40")
@pytest.mark.requirement("FR-WE-41")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.use_case("UC-2")
def test_growing_degree_days_arithmetic_t_upper_and_immutability() -> None:
    """Constant synthetic temperatures produce exact uncapped and t_upper-capped GDD."""
    idx = pd.date_range("2025-05-01", periods=10, freq="D")
    tmin = pd.Series([22.0] * 10, index=idx)
    tmax = pd.Series([34.0] * 10, index=idx)
    tmin_orig = tmin.copy(deep=True)
    tmax_orig = tmax.copy(deep=True)
    prov = (_prov("open-meteo"),)

    # Uncapped: mean = 28.0, Tbase = 10.0 -> 18.0/day * 10 = 180.0.
    res = growing_degree_days(
        tmin,
        tmax,
        "MAIZE",
        start="2025-05-01",
        end="2025-05-10",
        provenance=prov,
    )
    assert isinstance(res, GDDResult)
    assert res.crop == "maize"
    assert res.start_date == date(2025, 5, 1)
    assert res.end_date == date(2025, 5, 10)
    assert res.gdd_accumulated == pytest.approx(180.0)
    assert res.gdd_required == pytest.approx(1300.0)
    assert res.t_base_c == pytest.approx(10.0)
    assert res.t_upper_c is None
    assert res.pct_cycle == pytest.approx(180.0 / 1300.0 * 100.0)
    assert res.stage == "vegetative"
    assert res.simulated is False
    assert res.input_provenance == prov
    pd.testing.assert_series_equal(tmin, tmin_orig)
    pd.testing.assert_series_equal(tmax, tmax_orig)

    # Capped at t_upper=30.0: min(22, 30)=22, min(34, 30)=30 -> mean=26 -> 16.0/day * 10 = 160.0.
    res_cap = growing_degree_days(
        tmin,
        tmax,
        "maize",
        start=date(2025, 5, 1),
        end=date(2025, 5, 10),
        t_upper=30.0,
        provenance=(_prov("kadi-synthetic-weather", simulated=True),),
    )
    assert res_cap.gdd_accumulated == pytest.approx(160.0)
    assert res_cap.t_upper_c == pytest.approx(30.0)
    assert res_cap.simulated is True

    with pytest.raises(FrozenInstanceError):
        res.gdd_accumulated = 0.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        CROP_PARAMS["custom"] = CROP_PARAMS["maize"]  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-41")
@pytest.mark.parametrize(
    ("crop_name", "expected_tbase", "expected_req"),
    [
        ("maize", 10.0, 1300.0),
        ("rice", 10.0, 1500.0),
        ("cassava", 14.0, 3000.0),
        ("sorghum", 11.0, 1400.0),
        ("tomato", 10.0, 1000.0),
    ],
)
def test_crop_params_table_parametrized_provenance_and_computation(
    crop_name: str,
    expected_tbase: float,
    expected_req: float,
) -> None:
    """Every published crop has documented provenance and computes exact thermal accumulation."""
    params = CROP_PARAMS[crop_name]
    assert isinstance(params, CropGrowthParams)
    assert params.crop == crop_name
    assert params.t_base_c == pytest.approx(expected_tbase)
    assert params.gdd_required == pytest.approx(expected_req)
    assert params.t_upper_c is None
    assert "provisional" in params.source.lower()

    idx = pd.date_range("2025-05-01", periods=10, freq="D")
    tmin = pd.Series([22.0] * 10, index=idx)
    tmax = pd.Series([32.0] * 10, index=idx)
    res = growing_degree_days(
        tmin, tmax, crop_name, start="2025-05-01", end="2025-05-10"
    )
    assert res.gdd_accumulated == pytest.approx((27.0 - expected_tbase) * 10.0)
    assert res.gdd_required == pytest.approx(expected_req)
    assert res.t_base_c == pytest.approx(expected_tbase)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-40")
@pytest.mark.requirement("FR-WE-41")
def test_sorghum_uses_hammer_1993_base_temperature_11_c() -> None:
    """Sorghum GDD strictly applies Tbase=11.0 degC (Hammer, Carberry & Muchow, 1993)."""
    params = CROP_PARAMS["sorghum"]
    assert params.t_base_c == pytest.approx(11.0)
    assert params.gdd_required == pytest.approx(1400.0)
    assert "Hammer, Carberry & Muchow (1993)" in params.source
    assert "11 degC" in params.source
    assert "provisional" in params.source.lower()

    idx = pd.date_range("2025-05-01", periods=10, freq="D")
    # Mean temperature 10.5 degC lies strictly between 10 and 11 degC -> 0.0 degC.d for sorghum.
    res_below = growing_degree_days(
        pd.Series([10.0] * 10, index=idx),
        pd.Series([11.0] * 10, index=idx),
        "sorghum",
        start="2025-05-01",
        end="2025-05-10",
    )
    assert res_below.gdd_accumulated == 0.0
    assert res_below.t_base_c == pytest.approx(11.0)

    # Mean temperature 27.0 degC -> (27.0 - 11.0) * 10 = 160.0 degC.d.
    res_warm = growing_degree_days(
        pd.Series([22.0] * 10, index=idx),
        pd.Series([32.0] * 10, index=idx),
        "sorghum",
        start="2025-05-01",
        end="2025-05-10",
    )
    assert res_warm.gdd_accumulated == pytest.approx(160.0)
    assert res_warm.pct_cycle == pytest.approx(160.0 / 1400.0 * 100.0)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-42")
@pytest.mark.parametrize(
    ("daily_above_base", "days", "expected_pct", "expected_stage"),
    [
        (0.0, 10, 0.0, "vegetative"),
        (59.9, 10, 59.9, "vegetative"),
        (60.0, 10, 60.0, "vegetative"),
        (60.1, 10, 60.1, "flowering"),
        (90.0, 10, 90.0, "flowering"),
        (90.1, 10, 90.1, "maturity"),
        (150.0, 10, 100.0, "maturity"),
    ],
)
def test_growing_degree_days_stage_thresholds_and_100_percent_cap(
    daily_above_base: float,
    days: int,
    expected_pct: float,
    expected_stage: str,
) -> None:
    """Exact 60% and 90% stage boundaries and 100% cap while preserving raw GDD sum."""
    # tomato: t_base_c=10.0, gdd_required=1000.0 -> 10 days at (10 + daily_above_base/10)
    # Wait: keep temperatures physically valid in [-5, 55] degC by scaling over 100 days!
    n_days = 100
    t_val = 10.0 + (daily_above_base * days) / n_days
    idx = pd.date_range("2025-01-01", periods=n_days, freq="D")
    tmin = pd.Series([t_val] * n_days, index=idx)
    tmax = pd.Series([t_val] * n_days, index=idx)

    res = growing_degree_days(
        tmin, tmax, "tomato", start=idx[0].date(), end=idx[-1].date()
    )
    assert res.gdd_accumulated == pytest.approx(daily_above_base * days)
    assert res.pct_cycle == pytest.approx(expected_pct)
    assert res.stage == expected_stage


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-44")
@pytest.mark.requirement("CC-02")
def test_growing_degree_days_distinguishes_cold_below_tbase_from_missing_temperatures() -> (
    None
):
    """Valid temperatures <= Tbase produce 0.0 GDD, while any missing temperature raises DataError."""
    idx = pd.date_range("2025-05-01", periods=5, freq="D")

    # Temperatures strictly below Tbase (10 degC for maize) -> 0.0 GDD.
    res_cold = growing_degree_days(
        pd.Series([5.0] * 5, index=idx),
        pd.Series([8.0] * 5, index=idx),
        "maize",
        start="2025-05-01",
        end="2025-05-05",
    )
    assert res_cold.gdd_accumulated == 0.0
    assert res_cold.pct_cycle == 0.0
    assert res_cold.stage == "vegetative"

    # Temperatures equal to Tbase (10.0 degC) -> 0.0 GDD.
    res_equal = growing_degree_days(
        pd.Series([10.0] * 5, index=idx),
        pd.Series([10.0] * 5, index=idx),
        "maize",
        start="2025-05-01",
        end="2025-05-05",
    )
    assert res_equal.gdd_accumulated == 0.0

    # Empty series -> DataError with exact missing count.
    with pytest.raises(DataError) as exc_empty:
        growing_degree_days(
            pd.Series(dtype=float),
            pd.Series(dtype=float),
            "maize",
            start="2025-05-01",
            end="2025-05-05",
        )
    assert exc_empty.value.required_count == 5
    assert exc_empty.value.available_count == 0
    assert exc_empty.value.missing_count == 5

    # All-NaN period -> DataError.
    with pytest.raises(DataError) as exc_all_nan:
        growing_degree_days(
            pd.Series([np.nan] * 5, index=idx),
            pd.Series([30.0] * 5, index=idx),
            "maize",
            start="2025-05-01",
            end="2025-05-05",
        )
    assert exc_all_nan.value.missing_count == 5

    # Single NaN day in [start, end] -> DataError (never treated as 0.0 cold day!).
    tmin_partial = pd.Series([22.0, 22.0, np.nan, 22.0, 22.0], index=idx)
    tmax_ok = pd.Series([32.0] * 5, index=idx)
    with pytest.raises(DataError) as exc_partial:
        growing_degree_days(
            tmin_partial, tmax_ok, "maize", start="2025-05-01", end="2025-05-05"
        )
    assert exc_partial.value.required_count == 5
    assert exc_partial.value.available_count == 4
    assert exc_partial.value.missing_count == 1

    # Missing calendar day in range (period only partially covered) -> DataError.
    with pytest.raises(DataError) as exc_gap:
        growing_degree_days(
            pd.Series([22.0] * 5, index=idx),
            tmax_ok,
            "maize",
            start="2025-05-01",
            end="2025-05-07",
        )
    assert exc_gap.value.required_count == 7
    assert exc_gap.value.available_count == 5
    assert exc_gap.value.missing_count == 2


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-43")
@pytest.mark.requirement("FR-WE-22")
def test_growing_degree_days_rejects_unknown_crops_and_invalid_inputs() -> None:
    """Unknown crops (including legacy French 'manioc') and invalid arguments raise ValidationError."""
    idx = pd.date_range("2025-05-01", periods=3, freq="D")
    tmin = pd.Series([22.0] * 3, index=idx)
    tmax = pd.Series([32.0] * 3, index=idx)

    for bad_crop in ("manioc", "yam", "   ", 123):
        with pytest.raises(ValidationError) as exc_crop:
            growing_degree_days(
                tmin,
                tmax,
                bad_crop,  # type: ignore[arg-type]
                start="2025-05-01",
                end="2025-05-03",
            )
        assert exc_crop.value.argument == "crop"
        for accepted in sorted(CROP_PARAMS):
            assert accepted in str(exc_crop.value)

    with pytest.raises(ValidationError) as exc_order:
        growing_degree_days(tmin, tmax, "maize", start="2025-05-05", end="2025-05-01")
    assert exc_order.value.argument == "start"

    for bad_upper in (10.0, 5.0, float("nan"), float("inf"), True, "30"):
        with pytest.raises(ValidationError) as exc_up:
            growing_degree_days(
                tmin,
                tmax,
                "maize",
                start="2025-05-01",
                end="2025-05-03",
                t_upper=bad_upper,  # type: ignore[arg-type]
            )
        assert exc_up.value.argument == "t_upper"

    # Inverted Tmin > Tmax -> ValidationError.
    with pytest.raises(ValidationError) as exc_inv:
        growing_degree_days(
            pd.Series([35.0, 22.0, 22.0], index=idx),
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-03",
        )
    assert exc_inv.value.argument == "temp_min_c"

    # Physical out-of-range temperature (> 55 degC) -> ValidationError.
    with pytest.raises(ValidationError) as exc_oob:
        growing_degree_days(
            tmin,
            pd.Series([32.0, 60.0, 32.0], index=idx),
            "maize",
            start="2025-05-01",
            end="2025-05-03",
        )
    assert exc_oob.value.argument == "temp_max_c"

    # Duplicate dates, numeric index, non-Series, bad provenance/simulated.
    with pytest.raises(ValidationError):
        growing_degree_days(
            [22.0, 22.0],  # type: ignore[arg-type]
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-02",
        )
    with pytest.raises(ValidationError):
        growing_degree_days(
            pd.Series([22.0, 22.0], index=[0, 1]),
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-02",
        )
    with pytest.raises(ValidationError):
        growing_degree_days(
            pd.Series([22.0, 22.0], index=["2025-05-01", "2025-05-01"]),
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-02",
        )
    with pytest.raises(ValidationError):
        growing_degree_days(
            tmin,
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-03",
            simulated="no",  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        growing_degree_days(
            tmin,
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-03",
            provenance="open-meteo",  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        growing_degree_days(
            tmin,
            tmax,
            "maize",
            start="2025-05-01",
            end="2025-05-03",
            provenance=("bad",),  # type: ignore[arg-type]
        )

    # ISO string index works on temperature series.
    iso_idx = ["2025-05-03", "2025-05-01", "2025-05-02"]
    res_iso = growing_degree_days(
        pd.Series([20.0, 20.0, 20.0], index=iso_idx),
        pd.Series([30.0, 30.0, 30.0], index=iso_idx),
        "maize",
        start="2025-05-01",
        end="2025-05-03",
    )
    assert res_iso.gdd_accumulated == pytest.approx(45.0)

    # Defensive CropGrowthParams invariants.
    with pytest.raises(ValueError, match="crop"):
        CropGrowthParams("", 10.0, 1000.0, None, "src")
    with pytest.raises(ValueError, match="t_base_c"):
        CropGrowthParams("maize", float("nan"), 1000.0, None, "src")
    with pytest.raises(ValueError, match="gdd_required"):
        CropGrowthParams("maize", 10.0, 0.0, None, "src")
    with pytest.raises(ValueError, match="t_upper_c"):
        CropGrowthParams("maize", 10.0, 1000.0, 10.0, "src")
    with pytest.raises(ValueError, match="source"):
        CropGrowthParams("maize", 10.0, 1000.0, None, "   ")
