"""Unit tests for ``kadi.weather.water``.

Covers ``FR-WE-50`` through ``FR-WE-58``, ``FR-X-02``, ``FR-WE-43``,
``FR-WE-74``, ``CC-02``, ``CC-05``, ``CC-06``, ``CC-11``, ``CC-13``,
``ADR-0004``, ``ADR-0006``, and ``CR-0003``.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather import water as water_mod
from kadi.weather.location import Location
from kadi.weather.water import (
    CROP_DEPLETION_FRACTION,
    CROP_KC,
    SOIL_PARAMS,
    SoilParameters,
    WaterBalanceReport,
    WaterBalanceResult,
    crop_coefficient,
    crop_depletion_fraction,
    et0_hargreaves,
    et0_penman_monteith,
    runoff,
    soil_parameters,
    water_balance,
    water_balance_report,
)


def _sample_df(
    *,
    days: int = 10,
    start: str = "2020-05-01",
    precip: float | list[float] = 5.0,
    tmin: float | list[float] = 22.0,
    tmax: float | list[float] = 32.0,
    include_penman: bool = False,
) -> pd.DataFrame:
    """Build a canonical daily weather DataFrame for unit tests."""
    dates = pd.date_range(start=start, periods=days, freq="D", name="date")
    data: dict[str, Any] = {
        "precip_mm": [precip] * days if isinstance(precip, (int, float)) else precip,
        "temp_min_c": [tmin] * days if isinstance(tmin, (int, float)) else tmin,
        "temp_max_c": [tmax] * days if isinstance(tmax, (int, float)) else tmax,
    }
    if include_penman:
        data["relative_humidity_pct"] = [70.0] * days
        data["wind_speed_m_s"] = [2.0] * days
        data["solar_radiation_mj_m2"] = [20.0] * days
    return pd.DataFrame(data, index=dates)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("CC-11")
@pytest.mark.parametrize(
    ("soil_name", "expected_class", "taw_mm", "cn_amc2", "ksat_mm_h"),
    [
        ("ferruginous", "ferruginous", 100.0, 82.0, 15.0),
        ("  FERRALLITIC ", "ferrallitic", 130.0, 75.0, 35.0),
        ("sandy", "sandy", 60.0, 65.0, 100.0),
        ("Loamy", "loamy", 150.0, 78.0, 10.0),
    ],
)
def test_soil_parameters_table_immutability_and_lookup(
    soil_name: str,
    expected_class: str,
    taw_mm: float,
    cn_amc2: float,
    ksat_mm_h: float,
) -> None:
    """soil_parameters returns immutable documented SoilParameters for all 4 English classes."""
    params = soil_parameters(soil_name)
    assert params == SOIL_PARAMS[expected_class]  # type: ignore[index]
    assert (params.soil_class, params.taw_mm, params.cn_amc2, params.ksat_mm_h) == (
        expected_class,
        taw_mm,
        cn_amc2,
        ksat_mm_h,
    )
    assert "provisional" in params.source.lower()
    assert "not field-measured" in params.source.lower()

    with pytest.raises(FrozenInstanceError):
        params.taw_mm = 999.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        SOIL_PARAMS["custom"] = params  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.use_case("UC-3")
@pytest.mark.parametrize(
    "bad_soil",
    [
        "ferrugineux",
        "ferrallitique",
        "sableux",
        "limoneux",
        "clay",
        "",
        "   ",
        None,
        12,
    ],
)
def test_soil_parameters_rejects_french_and_unknown_classes(bad_soil: Any) -> None:
    """soil_parameters rejects legacy French and unknown soil classes listing accepted names."""
    with pytest.raises(ValidationError) as exc_info:
        soil_parameters(bad_soil)
    assert exc_info.value.argument == "soil"
    msg = str(exc_info.value)
    for accepted in ("ferrallitic", "ferruginous", "loamy", "sandy"):
        assert accepted in msg


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
def test_soil_parameters_dataclass_validates_physical_bounds() -> None:
    """Direct SoilParameters construction validates soil_class, positive bounds, CN, and source."""
    custom = SoilParameters(
        soil_class="loamy",
        taw_mm=120.0,
        cn_amc2=78.0,
        ksat_mm_h=12.0,
        source="Measured plot survey 2026",
    )
    assert custom.taw_mm == 120.0

    with pytest.raises(ValidationError) as exc_cls:
        SoilParameters("limoneux", 120.0, 78.0, 10.0, "src")  # type: ignore[arg-type]
    assert exc_cls.value.argument == "soil_class"

    for kwargs, arg in [
        ({"taw_mm": 0.0}, "taw_mm"),
        ({"taw_mm": -10.0}, "taw_mm"),
        ({"taw_mm": float("nan")}, "taw_mm"),
        ({"taw_mm": True}, "taw_mm"),
        ({"cn_amc2": 0.0}, "cn_amc2"),
        ({"cn_amc2": 100.1}, "cn_amc2"),
        ({"ksat_mm_h": 0.0}, "ksat_mm_h"),
        ({"source": "   "}, "source"),
    ]:
        params: dict[str, Any] = {
            "soil_class": "loamy",
            "taw_mm": 120.0,
            "cn_amc2": 78.0,
            "ksat_mm_h": 10.0,
            "source": "src",
            **kwargs,
        }
        with pytest.raises(ValidationError) as exc_info:
            SoilParameters(**params)
        assert exc_info.value.argument == arg


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-57")
@pytest.mark.requirement("CC-11")
@pytest.mark.parametrize(
    ("crop", "expected_initial", "expected_mid", "expected_end"),
    [
        ("maize", 0.30, 1.20, 0.35),
        ("rice", 1.05, 1.20, 0.90),
        ("cassava", 0.30, 0.80, 0.30),
        ("sorghum", 0.30, 1.00, 0.55),
        ("tomato", 0.60, 1.15, 0.70),
    ],
)
def test_crop_coefficient_fao56_table12_and_immutability(
    crop: str,
    expected_initial: float,
    expected_mid: float,
    expected_end: float,
) -> None:
    """crop_coefficient matches FAO-56 Table 12 across all 5 crops and 3 canonical stages."""
    assert crop_coefficient(f" {crop.upper()} ", " INITIAL ") == expected_initial
    assert crop_coefficient(crop, "mid") == expected_mid
    assert crop_coefficient(crop, "end") == expected_end
    assert set(CROP_KC.keys()) == {"maize", "rice", "cassava", "sorghum", "tomato"}
    assert "manioc" not in CROP_KC

    with pytest.raises(TypeError):
        CROP_KC["yam"] = {"initial": 0.4, "mid": 1.1, "end": 0.9}  # type: ignore[index]
    with pytest.raises(TypeError):
        CROP_KC[crop]["mid"] = 9.9  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-57")
@pytest.mark.requirement("FR-WE-43")
@pytest.mark.use_case("UC-3")
def test_crop_coefficient_rejects_unknown_crop_and_unknown_stage() -> None:
    """crop_coefficient raises ValidationError for 'manioc', unknown crops, and legacy 'ini'/'late'."""
    for bad_crop in ("manioc", "yam", "", "  ", None, 42):
        with pytest.raises(ValidationError) as exc_crop:
            crop_coefficient(bad_crop, "mid")  # type: ignore[arg-type]
        assert exc_crop.value.argument == "crop"
        assert "cassava" in str(exc_crop.value)

    for bad_stage in ("ini", "late", "flowering", "", "  ", None, 1):
        with pytest.raises(ValidationError) as exc_stage:
            crop_coefficient("maize", bad_stage)  # type: ignore[arg-type]
        assert exc_stage.value.argument == "stage"
        for expected in ("initial", "mid", "end"):
            assert expected in str(exc_stage.value)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("CC-11")
@pytest.mark.parametrize(
    ("crop", "expected_p"),
    [
        ("maize", 0.55),
        ("rice", 0.20),
        ("cassava", 0.35),
        ("sorghum", 0.55),
        ("tomato", 0.40),
    ],
)
def test_crop_depletion_fraction_fao56_table22_and_climatic_adjustment(
    crop: str,
    expected_p: float,
) -> None:
    """crop_depletion_fraction matches FAO-56 Table 22 and Footnote 2 adjustment."""
    assert crop_depletion_fraction(f" {crop.upper()} ") == expected_p
    assert CROP_DEPLETION_FRACTION[crop] == expected_p
    assert set(CROP_DEPLETION_FRACTION.keys()) == {
        "maize",
        "rice",
        "cassava",
        "sorghum",
        "tomato",
    }
    assert crop_depletion_fraction(crop, etc_mm=5.0) == pytest.approx(
        expected_p, abs=1e-12
    )
    # Footnote 2: p = clip(p_base + 0.04 * (5.0 - ETc), 0.10, 0.80)
    expected_at_7_5 = max(0.10, min(0.80, expected_p + 0.04 * (5.0 - 7.5)))
    assert crop_depletion_fraction(crop, etc_mm=7.5) == pytest.approx(
        expected_at_7_5, abs=1e-12
    )
    # Extreme high ETc clamps at 0.10
    assert crop_depletion_fraction(crop, etc_mm=30.0) == pytest.approx(0.10, abs=1e-12)

    with pytest.raises(TypeError):
        CROP_DEPLETION_FRACTION["yam"] = 0.5  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-43")
def test_crop_depletion_fraction_validation_errors() -> None:
    """crop_depletion_fraction rejects unknown crops and invalid etc_mm values."""
    for bad_crop in ("manioc", "yam", "", "   ", None, 10):
        with pytest.raises(ValidationError) as exc_crop:
            crop_depletion_fraction(bad_crop)  # type: ignore[arg-type]
        assert exc_crop.value.argument == "crop"
        assert "cassava" in str(exc_crop.value)

    for bad_etc in (-0.1, float("nan"), float("inf"), True, "5.0"):
        with pytest.raises(ValidationError) as exc_etc:
            crop_depletion_fraction("maize", etc_mm=bad_etc)  # type: ignore[arg-type]
        assert exc_etc.value.argument == "etc_mm"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-50")
def test_et0_hargreaves_boundaries_and_validation() -> None:
    """et0_hargreaves computes FAO-56 Eq. 52 accurately, handles poles/cold/leap, and validates inputs."""
    assert et0_hargreaves(22.0, 32.0, 180, 9.3041) == pytest.approx(4.8770, abs=1e-4)
    # Zero thermal range yields zero ET0
    assert et0_hargreaves(25.0, 25.0, 180, 9.3041) == 0.0
    # Extreme cold clamps cleanly to 0.0
    assert et0_hargreaves(-30.0, -20.0, 15, 60.0) == 0.0
    # Exact poles including equinox never produce NaN
    for pole in (-90.0, 90.0):
        for doy in (1, 80, 172, 265, 366):
            val = et0_hargreaves(0.0, 10.0, doy, pole)
            assert np.isfinite(val) and val >= 0.0

    for args, arg_name in [
        ((32.0, 22.0, 180, 9.3), "temp_min_c"),
        ((float("nan"), 32.0, 180, 9.3), "temp_min_c"),
        ((22.0, float("inf"), 180, 9.3), "temp_max_c"),
        ((True, 32.0, 180, 9.3), "temp_min_c"),
        ((22.0, 32.0, 0, 9.3), "day_of_year"),
        ((22.0, 32.0, 367, 9.3), "day_of_year"),
        ((22.0, 32.0, 180.5, 9.3), "day_of_year"),
        ((22.0, 32.0, True, 9.3), "day_of_year"),
        ((22.0, 32.0, 180, 91.0), "lat_deg"),
        ((22.0, 32.0, 180, -91.0), "lat_deg"),
    ]:
        with pytest.raises(ValidationError) as exc_info:
            et0_hargreaves(*args)  # type: ignore[arg-type]
        assert exc_info.value.argument == arg_name


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-51")
@pytest.mark.requirement("FR-WE-52")
@pytest.mark.use_case("UC-3")
def test_et0_penman_monteith_fao56_example_18_and_sensitivities() -> None:
    """et0_penman_monteith reproduces FAO-56 Example 18 (Uccle) with Eq. 17 and Eq. 19."""
    # OR-WE-08: FAO-56 Example 18 (Uccle, 6 July -> J=187, lat=50.80 N, z=100 m)
    et0_eq17 = et0_penman_monteith(
        12.3,
        21.5,
        2.078,
        22.07,
        lat_deg=50.80,
        day_of_year=187,
        elevation_m=100.0,
        rh_min_pct=63.0,
        rh_max_pct=84.0,
    )
    assert et0_eq17 == pytest.approx(3.8801, abs=1e-4)
    assert et0_eq17 == pytest.approx(3.9, abs=0.05)

    et0_eq19 = et0_penman_monteith(
        12.3,
        21.5,
        2.078,
        22.07,
        lat_deg=50.80,
        day_of_year=187,
        elevation_m=100.0,
        relative_humidity_pct=73.5,
    )
    assert et0_eq19 == pytest.approx(3.7873, abs=1e-4)

    # Elevation is physically active (unlike legacy hardcoded z=200 m)
    et0_sea = et0_penman_monteith(
        24.0,
        34.0,
        2.0,
        22.0,
        lat_deg=9.3,
        day_of_year=180,
        elevation_m=0.0,
        relative_humidity_pct=65.0,
    )
    et0_high = et0_penman_monteith(
        24.0,
        34.0,
        2.0,
        22.0,
        lat_deg=9.3,
        day_of_year=180,
        elevation_m=2000.0,
        relative_humidity_pct=65.0,
    )
    assert et0_sea != pytest.approx(et0_high, abs=1e-3)

    # Polar night (Ra == 0 -> Rso == 0) remains finite and non-negative
    polar_et0 = et0_penman_monteith(
        -5.0,
        0.0,
        1.0,
        0.0,
        lat_deg=85.0,
        day_of_year=1,
        elevation_m=10.0,
        relative_humidity_pct=80.0,
    )
    assert np.isfinite(polar_et0) and polar_et0 >= 0.0


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-52")
@pytest.mark.use_case("UC-3")
@pytest.mark.parametrize(
    ("overrides", "expected_arg"),
    [
        ({"relative_humidity_pct": -0.1}, "relative_humidity_pct"),
        ({"relative_humidity_pct": 100.1}, "relative_humidity_pct"),
        ({"relative_humidity_pct": float("nan")}, "relative_humidity_pct"),
        ({"wind_speed_m_s": -0.5}, "wind_speed_m_s"),
        ({"solar_radiation_mj_m2": -1.0}, "solar_radiation_mj_m2"),
        ({"temp_min_c": 35.0, "temp_max_c": 30.0}, "temp_min_c"),
        ({"elevation_m": -600.0}, "elevation_m"),
        ({"elevation_m": 9500.0}, "elevation_m"),
        ({"lat_deg": 95.0}, "lat_deg"),
        ({"day_of_year": 0}, "day_of_year"),
        ({"relative_humidity_pct": None}, "relative_humidity_pct"),
        (
            {"relative_humidity_pct": 70.0, "rh_min_pct": 50.0, "rh_max_pct": 80.0},
            "relative_humidity_pct",
        ),
        ({"relative_humidity_pct": None, "rh_min_pct": 50.0}, "rh_max_pct"),
        ({"relative_humidity_pct": None, "rh_max_pct": 80.0}, "rh_min_pct"),
        (
            {"relative_humidity_pct": None, "rh_min_pct": 85.0, "rh_max_pct": 60.0},
            "rh_min_pct",
        ),
        (
            {"relative_humidity_pct": None, "rh_min_pct": -1.0, "rh_max_pct": 80.0},
            "rh_min_pct",
        ),
        (
            {"relative_humidity_pct": None, "rh_min_pct": 50.0, "rh_max_pct": 105.0},
            "rh_max_pct",
        ),
    ],
)
def test_et0_penman_monteith_validation_errors(
    overrides: dict[str, Any],
    expected_arg: str,
) -> None:
    """et0_penman_monteith enforces FR-WE-52 bounds and humidity input consistency."""
    base: dict[str, Any] = {
        "temp_min_c": 22.0,
        "temp_max_c": 32.0,
        "wind_speed_m_s": 2.0,
        "solar_radiation_mj_m2": 20.0,
        "lat_deg": 9.3,
        "day_of_year": 180,
        "elevation_m": 200.0,
        "relative_humidity_pct": 70.0,
    }
    base.update(overrides)
    with pytest.raises(ValidationError) as exc_info:
        et0_penman_monteith(**base)
    assert exc_info.value.argument == expected_arg


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-56")
def test_runoff_scs_cn_three_amc_classes_and_boundaries() -> None:
    """Runoff reproduces analytical SCS-CN values across AMC I/II/III and returns 0 when P <= Ia."""
    cn2 = 80.0
    # AMC I (prior_5d < 12.5): CN1 = 80 / (2.281 - 0.0128 * 80) = 63.64359586316627
    cn1 = cn2 / (2.281 - 0.0128 * cn2)
    s1 = (25400.0 / cn1) - 254.0
    ia1 = 0.2 * s1
    expected_amc1 = ((50.0 - ia1) ** 2) / (50.0 + 0.8 * s1)

    # AMC II (12.5 <= prior_5d <= 35.5): CN2 = 80, S = 63.5, Ia = 12.7
    s2 = 63.5
    ia2 = 12.7
    expected_amc2 = ((50.0 - ia2) ** 2) / (50.0 + 0.8 * s2)

    # AMC III (prior_5d > 35.5): CN3 = 80 / (0.427 + 0.00573 * 80)
    cn3 = cn2 / (0.427 + 0.00573 * cn2)
    s3 = (25400.0 / cn3) - 254.0
    ia3 = 0.2 * s3
    expected_amc3 = ((50.0 - ia3) ** 2) / (50.0 + 0.8 * s3)

    q1 = runoff(50.0, cn2, prior_5d_precip_mm=5.0)
    q2_low = runoff(50.0, cn2, prior_5d_precip_mm=12.5)
    q2_high = runoff(50.0, cn2, prior_5d_precip_mm=35.5)
    q3 = runoff(50.0, cn2, prior_5d_precip_mm=50.0)

    assert q1 == pytest.approx(expected_amc1, abs=1e-9)
    assert q2_low == pytest.approx(expected_amc2, abs=1e-9)
    assert q2_high == pytest.approx(expected_amc2, abs=1e-9)
    assert q3 == pytest.approx(expected_amc3, abs=1e-9)
    assert q1 < q2_low < q3

    # P == 0 and P <= Ia yield exactly 0.0
    assert runoff(0.0, cn2, prior_5d_precip_mm=20.0) == 0.0
    assert runoff(ia2, cn2, prior_5d_precip_mm=20.0) == 0.0
    assert runoff(ia2 - 0.1, cn2, prior_5d_precip_mm=20.0) == 0.0
    # Impervious CN = 100 yields full rainfall as runoff
    assert runoff(25.0, 100.0, prior_5d_precip_mm=0.0) == 25.0

    for args, kwargs, arg_name in [
        ((-1.0, 80.0), {}, "precip_mm"),
        ((10.0, 0.0), {}, "cn_amc2"),
        ((10.0, 101.0), {}, "cn_amc2"),
        ((10.0, 80.0), {"prior_5d_precip_mm": -0.1}, "prior_5d_precip_mm"),
        ((True, 80.0), {}, "precip_mm"),
    ]:
        with pytest.raises(ValidationError) as exc_info:
            runoff(*args, **kwargs)  # type: ignore[arg-type]
        assert exc_info.value.argument == arg_name


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-55")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
def test_water_balance_methods_immutability_strict_stress_and_provenance() -> None:
    """water_balance obeys 3A-1 ET0 selection, 3B-1 strict stress_days, immutability, and provenance."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    df_with_pm = _sample_df(
        days=5, precip=[0.0, 0.0, 0.0, 0.0, 0.0], include_penman=True
    )
    df_original = df_with_pm.copy(deep=True)
    prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 1, tzinfo=UTC)),)

    # 3A-1: elevation_m=None uses Hargreaves even when Penman columns exist
    res_h = water_balance(
        df_with_pm,
        loc,
        crop="maize",
        soil="loamy",
        provenance=prov,
    )
    pd.testing.assert_frame_equal(df_with_pm, df_original)
    assert res_h.et0_method == "hargreaves"
    assert res_h.simulated is False
    assert res_h.input_provenance == prov
    assert not hasattr(res_h, "daily")

    daily_h = res_h.to_dataframe()
    assert list(daily_h.columns) == [
        "precip_mm",
        "runoff_mm",
        "effective_precip_mm",
        "et0_mm",
        "etc_mm",
        "raw_mm",
        "ks",
        "eta_mm",
        "unmet_etc_mm",
        "deep_percolation_mm",
        "deficit_mm",
        "reserve_mm",
        "stress_index",
    ]
    assert daily_h.index.name == "date"
    # Defensive deep copy on .to_dataframe()
    daily_h.loc[:, "deficit_mm"] = -999.0
    assert (res_h.to_dataframe()["deficit_mm"] >= 0.0).all()

    # Exact totals without premature rounding
    fresh = res_h.to_dataframe()
    assert res_h.total_precip_mm == pytest.approx(float(fresh["precip_mm"].sum()))
    assert res_h.total_effective_precip_mm == pytest.approx(
        float(fresh["effective_precip_mm"].sum())
    )
    assert res_h.total_et0_mm == pytest.approx(float(fresh["et0_mm"].sum()))
    assert res_h.total_etc_mm == pytest.approx(float(fresh["etc_mm"].sum()))
    assert res_h.total_eta_mm == pytest.approx(float(fresh["eta_mm"].sum()))
    assert res_h.total_unmet_etc_mm == pytest.approx(float(fresh["unmet_etc_mm"].sum()))
    assert res_h.total_deep_percolation_mm == pytest.approx(
        float(fresh["deep_percolation_mm"].sum())
    )
    assert res_h.total_etc_mm == pytest.approx(
        res_h.total_eta_mm + res_h.total_unmet_etc_mm, abs=1e-12
    )
    assert res_h.mean_stress_index == pytest.approx(float(fresh["stress_index"].mean()))

    # 3A-1: elevation_m provided with Penman columns uses exact FAO-56 Penman-Monteith
    res_pm = water_balance(
        df_with_pm,
        loc,
        crop="maize",
        soil="loamy",
        elevation_m=220.0,
        provenance=prov,
    )
    assert res_pm.et0_method == "penman_monteith"
    pm_daily = res_pm.to_dataframe()
    for ts, row in pm_daily.iterrows():
        expected_et0 = et0_penman_monteith(
            22.0,
            32.0,
            2.0,
            20.0,
            lat_deg=loc.lat,
            day_of_year=int(pd.Timestamp(ts).day_of_year),
            elevation_m=220.0,
            relative_humidity_pct=70.0,
        )
        assert row["et0_mm"] == pytest.approx(expected_et0, abs=1e-12)

    # 3B-1: stress_days uses strict '>' (day equal to threshold is NOT counted)
    # Start beyond RAW (initial_deficit_mm=100.0 on loamy taw=150) so stress_index grows daily.
    res_stressed = water_balance(
        df_with_pm,
        loc,
        crop="maize",
        soil="loamy",
        initial_deficit_mm=100.0,
    )
    stressed_df = res_stressed.to_dataframe()
    exact_threshold = float(stressed_df["stress_index"].iloc[2])
    assert 0.0 < exact_threshold < 1.0
    res_strict = water_balance(
        df_with_pm,
        loc,
        crop="maize",
        soil="loamy",
        initial_deficit_mm=100.0,
        stress_threshold=exact_threshold,
    )
    assert res_strict.stress_days == 2  # only indices 3 and 4 strictly exceed index 2

    # Value equality & FrozenInstanceError
    res_h_copy = water_balance(
        df_with_pm,
        loc,
        crop="maize",
        soil="loamy",
        provenance=prov,
    )
    assert res_h == res_h_copy
    assert res_h != res_pm
    assert (res_h == "not-a-result") is False
    with pytest.raises(FrozenInstanceError):
        res_h.crop = "rice"  # type: ignore[misc]

    # Viral simulated propagation from provenance
    sim_prov = (
        ProvenanceEntry(
            "kadi-synthetic-weather", True, datetime(2026, 6, 1, tzinfo=UTC)
        ),
    )
    res_sim = water_balance(
        df_with_pm, loc, crop="maize", soil="loamy", provenance=sim_prov
    )
    assert res_sim.simulated is True

    # Impervious soil CN = 100 works cleanly in vectorized path
    impervious = SoilParameters("sandy", 50.0, 100.0, 1.0, "Synthetic impervious test")
    res_imp = water_balance(
        _sample_df(days=2, precip=[20.0, 10.0]),
        loc,
        crop="maize",
        soil=impervious,
    )
    imp_df = res_imp.to_dataframe()
    assert imp_df["runoff_mm"].tolist() == [20.0, 10.0]
    assert imp_df["effective_precip_mm"].tolist() == [0.0, 0.0]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-55")
def test_water_balance_fao56_ch8_analytical_regimes_mass_closure_and_override() -> None:
    """Verify FAO-56 Ch. 8 regimes (RAW, Ks, ETa, unmet_etc, DP), post-infiltration relief, and override."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    sandy = soil_parameters("sandy")  # taw_mm = 60.0

    # 1. Unstressed regime (D_ref <= RAW) with default field capacity (initial_deficit_mm=0.0)
    dry_df = _sample_df(days=15, precip=0.0, tmin=24.0, tmax=36.0)
    res_fc = water_balance(dry_df, loc, crop="maize", soil=sandy)
    daily_fc = res_fc.to_dataframe()
    day0_etc = float(daily_fc["etc_mm"].iloc[0])
    expected_p0 = crop_depletion_fraction("maize", etc_mm=day0_etc)
    assert float(daily_fc["raw_mm"].iloc[0]) == pytest.approx(
        expected_p0 * sandy.taw_mm, abs=1e-12
    )
    assert float(daily_fc["ks"].iloc[0]) == 1.0
    assert float(daily_fc["stress_index"].iloc[0]) == 0.0
    assert float(daily_fc["eta_mm"].iloc[0]) == pytest.approx(day0_etc, abs=1e-12)
    assert float(daily_fc["unmet_etc_mm"].iloc[0]) == 0.0
    assert float(daily_fc["deep_percolation_mm"].iloc[0]) == 0.0
    assert float(daily_fc["deficit_mm"].iloc[0]) == pytest.approx(day0_etc, abs=1e-12)
    assert float(daily_fc["reserve_mm"].iloc[0]) == pytest.approx(
        sandy.taw_mm - day0_etc, abs=1e-12
    )

    # 2. Stressed regime (RAW < D_ref < TAW): exact FAO-56 Eqs. 81, 83, 84, 85
    df_1d = _sample_df(days=1, precip=0.0, tmin=24.0, tmax=36.0)
    res_mid = water_balance(
        df_1d, loc, crop="maize", soil=sandy, initial_deficit_mm=45.0
    )
    row = res_mid.to_dataframe().iloc[0]
    etc_1 = float(row["etc_mm"])
    p_1 = crop_depletion_fraction("maize", etc_mm=etc_1)
    raw_1 = p_1 * sandy.taw_mm
    assert 45.0 > raw_1
    expected_ks = (sandy.taw_mm - 45.0) / (sandy.taw_mm - raw_1)
    expected_eta = expected_ks * etc_1
    assert float(row["raw_mm"]) == pytest.approx(raw_1, abs=1e-12)
    assert float(row["ks"]) == pytest.approx(expected_ks, abs=1e-12)
    assert float(row["stress_index"]) == pytest.approx(1.0 - expected_ks, abs=1e-12)
    assert float(row["eta_mm"]) == pytest.approx(expected_eta, abs=1e-12)
    assert float(row["unmet_etc_mm"]) == pytest.approx(etc_1 - expected_eta, abs=1e-12)
    assert float(row["deep_percolation_mm"]) == 0.0
    assert float(row["deficit_mm"]) == pytest.approx(45.0 + expected_eta, abs=1e-12)
    assert float(row["reserve_mm"]) == pytest.approx(15.0 - expected_eta, abs=1e-12)

    # 3. Exhaustion (reserve == 0 -> Ks == 0, ETa == 0, unmet_etc == ETc) followed by
    #    storm day proving post-infiltration relief (1A: D_ref = max(0, D_prev - P_eff))
    storm_df = _sample_df(days=2, precip=[0.0, 40.0], tmin=24.0, tmax=36.0)
    res_exh = water_balance(
        storm_df,
        loc,
        crop="maize",
        soil=sandy,
        initial_deficit_mm=sandy.taw_mm,
    )
    exh_df = res_exh.to_dataframe()
    assert float(exh_df["ks"].iloc[0]) == 0.0
    assert float(exh_df["stress_index"].iloc[0]) == 1.0
    assert float(exh_df["eta_mm"].iloc[0]) == 0.0
    assert float(exh_df["unmet_etc_mm"].iloc[0]) == pytest.approx(
        float(exh_df["etc_mm"].iloc[0]), abs=1e-12
    )
    assert float(exh_df["reserve_mm"].iloc[0]) == 0.0
    # Day 1 storm relieves stress on the same day (1A)
    p_eff_day1 = float(exh_df["effective_precip_mm"].iloc[1])
    assert p_eff_day1 > 0.0
    assert float(exh_df["ks"].iloc[1]) > 0.0
    assert float(exh_df["eta_mm"].iloc[1]) > 0.0
    assert float(exh_df["reserve_mm"].iloc[1]) == pytest.approx(
        p_eff_day1
        - float(exh_df["eta_mm"].iloc[1])
        - float(exh_df["deep_percolation_mm"].iloc[1]),
        abs=1e-12,
    )

    # 4. Deep percolation (FAO-56 Eq. 88) above field capacity
    wet_df = _sample_df(days=1, precip=60.0, tmin=22.0, tmax=30.0)
    res_wet = water_balance(wet_df, loc, crop="maize", soil=sandy)
    wet_row = res_wet.to_dataframe().iloc[0]
    expected_dp = float(wet_row["effective_precip_mm"]) - float(wet_row["eta_mm"])
    assert expected_dp > 0.0
    assert float(wet_row["deep_percolation_mm"]) == pytest.approx(
        expected_dp, abs=1e-12
    )
    assert float(wet_row["deficit_mm"]) == 0.0
    assert float(wet_row["reserve_mm"]) == sandy.taw_mm
    assert res_wet.total_deep_percolation_mm == pytest.approx(expected_dp, abs=1e-12)

    # 5. Physical available-water cap on shallow custom TAW (2A: realized effective Ks)
    shallow = SoilParameters("sandy", 10.0, 65.0, 100.0, "Shallow synthetic test")
    res_cap = water_balance(
        df_1d,
        loc,
        crop="maize",
        soil=shallow,
        initial_deficit_mm=8.0,  # reserve_prev = 2.0 mm
        depletion_fraction=0.90,  # clamped to 0.80 -> RAW = 8.0 -> D_ref <= RAW
    )
    cap_row = res_cap.to_dataframe().iloc[0]
    cap_etc = float(cap_row["etc_mm"])
    expected_ks_eff = 2.0 / cap_etc
    assert cap_etc > 2.0
    assert float(cap_row["eta_mm"]) == pytest.approx(2.0, abs=1e-12)
    assert float(cap_row["ks"]) == pytest.approx(expected_ks_eff, abs=1e-12)
    assert float(cap_row["stress_index"]) == pytest.approx(
        1.0 - expected_ks_eff, abs=1e-12
    )
    assert float(cap_row["eta_mm"]) == pytest.approx(
        float(cap_row["ks"]) * cap_etc, abs=1e-12
    )
    assert float(cap_row["unmet_etc_mm"]) == pytest.approx(cap_etc - 2.0, abs=1e-12)
    assert float(cap_row["unmet_etc_mm"]) == pytest.approx(
        float(cap_row["stress_index"]) * cap_etc, abs=1e-12
    )
    assert float(cap_row["deficit_mm"]) == pytest.approx(10.0, abs=1e-12)
    assert float(cap_row["reserve_mm"]) == pytest.approx(0.0, abs=1e-12)

    # Zero thermal range -> ETc == 0.0 keeps Ks from Eq. 84 without 0/0 division
    # At ETc == 0.0, p_i = clip(0.55 + 0.04 * 5.0, 0.10, 0.80) = 0.75 -> RAW = 45.0 mm.
    zero_etc_df = _sample_df(days=1, precip=0.0, tmin=25.0, tmax=25.0)
    res_zero_etc = water_balance(
        zero_etc_df, loc, crop="maize", soil=sandy, initial_deficit_mm=50.0
    )
    z_row = res_zero_etc.to_dataframe().iloc[0]
    expected_zero_etc_ks = (sandy.taw_mm - 50.0) / (sandy.taw_mm - 0.75 * sandy.taw_mm)
    assert float(z_row["etc_mm"]) == 0.0
    assert float(z_row["eta_mm"]) == 0.0
    assert float(z_row["ks"]) == pytest.approx(expected_zero_etc_ks, abs=1e-12)
    assert float(z_row["stress_index"]) == pytest.approx(
        1.0 - expected_zero_etc_ks, abs=1e-12
    )

    # 3A: ksat_mm_h is a normative SoilParameters descriptor not consumed by daily balance
    soil_low_ksat = SoilParameters(
        soil_class="sandy", taw_mm=60.0, cn_amc2=65.0, ksat_mm_h=5.0, source="custom"
    )
    soil_high_ksat = SoilParameters(
        soil_class="sandy", taw_mm=60.0, cn_amc2=65.0, ksat_mm_h=250.0, source="custom"
    )
    wet_df = _sample_df(days=10, precip=25.0, tmin=23.0, tmax=33.0)
    res_low_ksat = water_balance(wet_df, loc, crop="maize", soil=soil_low_ksat)
    res_high_ksat = water_balance(wet_df, loc, crop="maize", soil=soil_high_ksat)
    pd.testing.assert_frame_equal(
        res_low_ksat.to_dataframe(), res_high_ksat.to_dataframe()
    )

    # 6. Explicit depletion_fraction override (3P-1) alters RAW and Ks
    res_low_p = water_balance(
        df_1d,
        loc,
        crop="maize",
        soil=sandy,
        initial_deficit_mm=30.0,
        depletion_fraction=0.20,
    )
    res_high_p = water_balance(
        df_1d,
        loc,
        crop="maize",
        soil=sandy,
        initial_deficit_mm=30.0,
        depletion_fraction=0.75,
    )
    assert float(res_low_p.to_dataframe()["raw_mm"].iloc[0]) < float(
        res_high_p.to_dataframe()["raw_mm"].iloc[0]
    )
    assert float(res_low_p.to_dataframe()["ks"].iloc[0]) < float(
        res_high_p.to_dataframe()["ks"].iloc[0]
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-56")
@pytest.mark.use_case("UC-3")
def test_water_balance_scs_cn_prior_precip_amc_seeding_and_neutral_amc2_default() -> (
    None
):
    """Verify prior_precip_mm AMC seeding, pre-start extraction, and neutral AMC II default."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    loamy = soil_parameters("loamy")  # cn_amc2 = 78.0
    storm_df = _sample_df(
        days=6,
        start="2020-05-06",
        precip=[50.0, 0.0, 50.0, 0.0, 0.0, 50.0],
    )

    q_amc1 = runoff(50.0, loamy.cn_amc2, prior_5d_precip_mm=0.0)
    q_amc2 = runoff(50.0, loamy.cn_amc2, prior_5d_precip_mm=20.0)
    q_amc3 = runoff(50.0, loamy.cn_amc2, prior_5d_precip_mm=50.0)
    assert q_amc1 < q_amc2 < q_amc3

    # 1. Without prior_precip_mm (< 5 known prior days), days 0..4 use neutral AMC II
    res_default = water_balance(storm_df, loc, crop="maize", soil=loamy)
    def_df = res_default.to_dataframe()
    assert float(def_df["runoff_mm"].iloc[0]) == pytest.approx(q_amc2, abs=1e-12)
    assert float(def_df["runoff_mm"].iloc[2]) == pytest.approx(q_amc2, abs=1e-12)
    # Day 5 has 5 full preceding days (50+0+50+0+0 = 100 mm > 35.5 -> AMC III)
    assert float(def_df["runoff_mm"].iloc[5]) == pytest.approx(q_amc3, abs=1e-12)

    # 2. Explicit 5 dry prior days -> day 0 uses AMC I
    res_dry_prior = water_balance(
        storm_df,
        loc,
        crop="maize",
        soil=loamy,
        prior_precip_mm=(0.0, 0.0, 0.0, 0.0, 0.0),
    )
    assert float(res_dry_prior.to_dataframe()["runoff_mm"].iloc[0]) == pytest.approx(
        q_amc1, abs=1e-12
    )

    # 3. Explicit 5 wet prior days -> day 0 uses AMC III, sliding smoothly on days 1..4
    res_wet_prior = water_balance(
        storm_df,
        loc,
        crop="maize",
        soil=loamy,
        prior_precip_mm=(10.0, 10.0, 10.0, 10.0, 10.0),
    )
    wet_df = res_wet_prior.to_dataframe()
    assert float(wet_df["runoff_mm"].iloc[0]) == pytest.approx(q_amc3, abs=1e-12)
    # Day 2 has 5-day window [10, 10, 10, 50, 0] = 80 mm -> AMC III
    assert float(wet_df["runoff_mm"].iloc[2]) == pytest.approx(q_amc3, abs=1e-12)

    # 4. Partial prior_precip_mm (2 days) uses AMC II on days 0..2 and full 5-day sum on day 3+
    partial_df = _sample_df(
        days=5,
        start="2020-05-06",
        precip=[0.0, 0.0, 0.0, 50.0, 0.0],
    )
    res_partial = water_balance(
        partial_df,
        loc,
        crop="maize",
        soil=loamy,
        prior_precip_mm=(25.0, 25.0),
    )
    # Day 3 has 5-day window [25, 25, 0, 0, 0] = 50 mm -> AMC III
    assert float(res_partial.to_dataframe()["runoff_mm"].iloc[3]) == pytest.approx(
        q_amc3, abs=1e-12
    )

    # 5. water_balance_report automatically extracts up to 5 contiguous finite pre-start days
    full_10d = _sample_df(
        days=10,
        start="2020-05-01",
        precip=[10.0, 10.0, 10.0, 10.0, 10.0, 50.0, 0.0, 0.0, 0.0, 0.0],
    )
    rep_auto = water_balance_report(
        full_10d,
        loc,
        crops=("maize",),
        soil=loamy,
        start="2020-05-06",
        end="2020-05-10",
    )
    assert float(
        rep_auto.results_by_crop["maize"].to_dataframe()["runoff_mm"].iloc[0]
    ) == pytest.approx(q_amc3, abs=1e-12)

    # Explicit prior_precip_mm overrides pre-start rows in water_balance_report
    rep_override = water_balance_report(
        full_10d,
        loc,
        crops=("maize",),
        soil=loamy,
        start="2020-05-06",
        end="2020-05-10",
        prior_precip_mm=(0.0, 0.0, 0.0, 0.0, 0.0),
    )
    assert float(
        rep_override.results_by_crop["maize"].to_dataframe()["runoff_mm"].iloc[0]
    ) == pytest.approx(q_amc1, abs=1e-12)

    # Pre-start NaN on 2020-05-05 is NEVER imputed as 0.0 (falls back to neutral AMC II)
    nan_pre_df = full_10d.copy(deep=True)
    nan_pre_df.loc[pd.Timestamp("2020-05-05"), "precip_mm"] = float("nan")
    rep_nan_pre = water_balance_report(
        nan_pre_df,
        loc,
        crops=("maize",),
        soil=loamy,
        start="2020-05-06",
        end="2020-05-10",
    )
    assert float(
        rep_nan_pre.results_by_crop["maize"].to_dataframe()["runoff_mm"].iloc[0]
    ) == pytest.approx(q_amc2, abs=1e-12)

    # 6. Validation errors on prior_precip_mm
    for bad_prior in (
        "12345",
        b"123",
        123,
        [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        [-1.0],
        [float("nan")],
        [float("inf")],
        [True],
    ):
        with pytest.raises(ValidationError) as exc_prior:
            water_balance(
                storm_df,
                loc,
                crop="maize",
                soil=loamy,
                prior_precip_mm=bad_prior,  # type: ignore[arg-type]
            )
        assert exc_prior.value.argument == "prior_precip_mm"

        with pytest.raises(ValidationError) as exc_rep_prior:
            water_balance_report(
                full_10d,
                loc,
                crops=("maize",),
                soil=loamy,
                start="2020-05-06",
                end="2020-05-10",
                prior_precip_mm=bad_prior,  # type: ignore[arg-type]
            )
        assert exc_rep_prior.value.argument == "prior_precip_mm"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-58")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-02")
@pytest.mark.use_case("UC-3")
def test_water_balance_rejects_missing_precip_with_iso_dates_and_blocks_state_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing precip_mm (NaN) raises DataError with ISO dates, distinct from dry 0.0 mm, before bucket update."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")

    # Dry 0.0 mm days are valid observations and succeed cleanly
    dry_valid = _sample_df(days=4, start="2020-05-01", precip=[0.0, 0.0, 0.0, 0.0])
    dry_res = water_balance(dry_valid, loc, crop="maize", soil="loamy")
    assert dry_res.total_precip_mm == 0.0

    # Block bucket recurrence to prove incomplete inputs NEVER update reservoir state
    def _forbidden_bucket(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(
            "Reservoir state update must not execute on incomplete data."
        )

    monkeypatch.setattr(water_mod, "_simulate_bucket_arrays", _forbidden_bucket)

    # Single NaN precipitation day -> DataError identifying date and precip_mm
    df_single_nan = _sample_df(
        days=4, start="2020-05-01", precip=[0.0, float("nan"), 10.0, 0.0]
    )
    with pytest.raises(DataError) as exc_single:
        water_balance(df_single_nan, loc, crop="maize", soil="loamy")
    assert (
        exc_single.value.required_count,
        exc_single.value.available_count,
        exc_single.value.missing_count,
    ) == (4, 3, 1)
    msg_single = str(exc_single.value)
    assert "2020-05-02" in msg_single
    assert "precip_mm" in msg_single
    assert "0.0 mm" in msg_single

    # Multiple NaN precipitation days -> DataError listing all chronological ISO dates
    df_multi_nan = _sample_df(
        days=5,
        start="2020-05-01",
        precip=[0.0, float("nan"), 5.0, float("nan"), 0.0],
    )
    with pytest.raises(DataError) as exc_multi:
        water_balance_report(
            df_multi_nan,
            loc,
            crops=("maize", "rice"),
            soil="loamy",
            start="2020-05-01",
            end="2020-05-05",
        )
    assert (
        exc_multi.value.required_count,
        exc_multi.value.available_count,
        exc_multi.value.missing_count,
    ) == (5, 3, 2)
    msg_multi = str(exc_multi.value)
    assert "2020-05-02" in msg_multi
    assert "2020-05-04" in msg_multi

    # More than 10 missing dates -> preview caps at 10 ISO dates + '(+2 more)'
    df_many_nan = _sample_df(days=15, start="2020-05-01", precip=0.0)
    df_many_nan.iloc[1:13, df_many_nan.columns.get_loc("precip_mm")] = float("nan")
    with pytest.raises(DataError) as exc_many:
        water_balance(df_many_nan, loc, crop="maize", soil="loamy")
    assert exc_many.value.missing_count == 12
    msg_many = str(exc_many.value)
    assert "2020-05-02" in msg_many
    assert "2020-05-11" in msg_many
    assert "+2 more" in msg_many
    assert "2020-05-12" not in msg_many


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-58")
@pytest.mark.requirement("CC-02")
@pytest.mark.use_case("UC-3")
def test_water_balance_errors_on_missing_data_penman_columns_and_invalid_args() -> None:
    """water_balance raises typed DataError with counts on missing/NaN data and never falls back."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")

    # Empty DataFrame -> DataError
    with pytest.raises(DataError) as exc_empty:
        water_balance(pd.DataFrame(), loc, crop="maize", soil="loamy")
    assert exc_empty.value.missing_count == 1

    # Missing base column -> DataError
    no_precip = _sample_df(days=3).drop(columns=["precip_mm"])
    with pytest.raises(DataError) as exc_col:
        water_balance(no_precip, loc, crop="maize", soil="loamy")
    assert exc_col.value.missing_count == 1

    # 3A-1: elevation_m set without Penman columns -> DataError (no silent Hargreaves fallback)
    with pytest.raises(DataError) as exc_pm:
        water_balance(
            _sample_df(days=3), loc, crop="maize", soil="loamy", elevation_m=200.0
        )
    assert exc_pm.value.missing_count == 3

    # Single NaN precipitation day -> DataError (CR-0003: never filled with 0.0)
    df_nan = _sample_df(days=4, precip=[0.0, float("nan"), 10.0, 0.0])
    with pytest.raises(DataError) as exc_nan:
        water_balance(df_nan, loc, crop="maize", soil="loamy")
    assert (
        exc_nan.value.required_count,
        exc_nan.value.available_count,
        exc_nan.value.missing_count,
    ) == (4, 3, 1)

    # Calendar gap (missing intermediate day) -> DataError with missing ISO date
    df_gap = _sample_df(days=4).drop(index=pd.Timestamp("2020-05-02"))
    with pytest.raises(DataError) as exc_gap:
        water_balance(df_gap, loc, crop="maize", soil="loamy")
    assert exc_gap.value.missing_count == 1
    assert "2020-05-02" in str(exc_gap.value)

    # Argument validation errors
    base_df = _sample_df(days=3)
    with pytest.raises(ValidationError) as exc_df:
        water_balance("not-a-df", loc, crop="maize", soil="loamy")  # type: ignore[arg-type]
    assert exc_df.value.argument == "series"

    with pytest.raises(ValidationError) as exc_loc:
        water_balance(base_df, "Abomey", crop="maize", soil="loamy")  # type: ignore[arg-type]
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_def:
        water_balance(
            base_df, loc, crop="maize", soil="loamy", initial_deficit_mm=151.0
        )
    assert exc_def.value.argument == "initial_deficit_mm"

    with pytest.raises(ValidationError) as exc_thr:
        water_balance(base_df, loc, crop="maize", soil="loamy", stress_threshold=1.5)
    assert exc_thr.value.argument == "stress_threshold"

    for bad_p in (0.0, -0.1, 1.0, 1.2, float("nan"), True):
        with pytest.raises(ValidationError) as exc_p:
            water_balance(
                base_df,
                loc,
                crop="maize",
                soil="loamy",
                depletion_fraction=bad_p,  # type: ignore[arg-type]
            )
        assert exc_p.value.argument == "depletion_fraction"

    with pytest.raises(ValidationError) as exc_sim:
        water_balance(base_df, loc, crop="maize", soil="loamy", simulated="yes")  # type: ignore[arg-type]
    assert exc_sim.value.argument == "simulated"

    with pytest.raises(ValidationError) as exc_prov:
        water_balance(base_df, loc, crop="maize", soil="loamy", provenance=["bad"])  # type: ignore[arg-type]
    assert exc_prov.value.argument == "provenance"

    with pytest.raises(ValidationError) as exc_daily:
        WaterBalanceResult(
            daily="not-df",  # type: ignore[arg-type]
            crop="maize",
            soil=soil_parameters("loamy"),
            et0_method="hargreaves",
            total_precip_mm=0.0,
            total_effective_precip_mm=0.0,
            total_et0_mm=0.0,
            total_etc_mm=0.0,
            total_eta_mm=0.0,
            total_unmet_etc_mm=0.0,
            total_deep_percolation_mm=0.0,
            mean_stress_index=0.0,
            stress_days=0,
            stress_threshold=0.5,
            simulated=False,
            input_provenance=(),
        )
    assert exc_daily.value.argument == "daily"


@pytest.mark.unit
@pytest.mark.requirement("FR-X-02")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.use_case("UC-3")
def test_water_balance_report_multi_crop_and_validation() -> None:
    """water_balance_report aggregates immutable per-crop stress days over closed [start, end]."""
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    df = _sample_df(days=20, start="2020-05-01", precip=0.0)
    prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 1, tzinfo=UTC)),)

    report = water_balance_report(
        df,
        loc,
        crops=("maize", "cassava", "rice"),
        soil="sandy",
        start="2020-05-02",
        end=datetime(2020, 5, 15, 12, 0, tzinfo=UTC),
        stress_threshold=0.5,
        provenance=prov,
    )
    assert isinstance(report, WaterBalanceReport)
    assert report.location == loc
    assert report.start_date == date(2020, 5, 2)
    assert report.end_date == date(2020, 5, 15)
    assert list(report.stress_days_by_crop.keys()) == ["maize", "cassava", "rice"]
    # Lower p (rice 0.20) enters water stress earlier than maize (0.55) at equal Kc=1.20
    assert report.stress_days_by_crop["rice"] >= report.stress_days_by_crop["maize"]
    assert report.stress_days_by_crop["rice"] >= report.stress_days_by_crop["cassava"]
    for crop_name, res in report.results_by_crop.items():
        assert len(res.to_dataframe()) == 14
        assert res.stress_days == report.stress_days_by_crop[crop_name]

    # Explicit depletion_fraction override aligns maize and rice (same Kc=1.20 and same p)
    report_override = water_balance_report(
        df,
        loc,
        crops=("maize", "rice"),
        soil="sandy",
        start="2020-05-02",
        end="2020-05-15",
        depletion_fraction=0.40,
    )
    assert (
        report_override.stress_days_by_crop["maize"]
        == report_override.stress_days_by_crop["rice"]
    )
    with pytest.raises(ValidationError) as exc_rep_p:
        water_balance_report(
            df,
            loc,
            crops=("maize",),
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",
            depletion_fraction=1.0,
        )
    assert exc_rep_p.value.argument == "depletion_fraction"

    with pytest.raises(TypeError):
        report.stress_days_by_crop["maize"] = 0  # type: ignore[index]
    with pytest.raises(TypeError):
        report.results_by_crop["maize"] = report.results_by_crop["rice"]  # type: ignore[index]

    # Validation and missing coverage error paths
    with pytest.raises(ValidationError) as exc_empty_crops:
        water_balance_report(
            df, loc, crops=(), soil="sandy", start="2020-05-01", end="2020-05-05"
        )
    assert exc_empty_crops.value.argument == "crops"

    with pytest.raises(ValidationError) as exc_str_crops:
        water_balance_report(
            df, loc, crops="maize", soil="sandy", start="2020-05-01", end="2020-05-05"
        )
    assert exc_str_crops.value.argument == "crops"

    with pytest.raises(ValidationError) as exc_dup_crops:
        water_balance_report(
            df,
            loc,
            crops=["maize", " Maize "],
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",
        )
    assert exc_dup_crops.value.argument == "crops"

    with pytest.raises(ValidationError) as exc_dates:
        water_balance_report(
            df, loc, crops=["maize"], soil="sandy", start="2020-05-10", end="2020-05-05"
        )
    assert exc_dates.value.argument == "start"

    with pytest.raises(ValidationError) as exc_bad_date:
        water_balance_report(
            df, loc, crops=["maize"], soil="sandy", start="not-a-date", end="2020-05-05"
        )
    assert exc_bad_date.value.argument == "start"

    with pytest.raises(ValidationError) as exc_blank_date:
        water_balance_report(
            df, loc, crops=["maize"], soil="sandy", start="   ", end="2020-05-05"
        )
    assert exc_blank_date.value.argument == "start"

    with pytest.raises(ValidationError) as exc_type_date:
        water_balance_report(
            df,
            loc,
            crops=["maize"],
            soil="sandy",
            start=12345,
            end="2020-05-05",  # type: ignore[arg-type]
        )
    assert exc_type_date.value.argument == "start"

    with pytest.raises(ValidationError) as exc_loc:
        water_balance_report(
            df,
            "bad",
            crops=["maize"],
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",  # type: ignore[arg-type]
        )
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_series:
        water_balance_report(
            "bad",
            loc,
            crops=["maize"],
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",  # type: ignore[arg-type]
        )
    assert exc_series.value.argument == "series"

    # Series too short to cover [start, end] -> DataError listing missing ISO dates
    with pytest.raises(DataError) as exc_cov:
        water_balance_report(
            df, loc, crops=["maize"], soil="sandy", start="2020-05-01", end="2020-05-30"
        )
    assert (
        exc_cov.value.required_count,
        exc_cov.value.available_count,
        exc_cov.value.missing_count,
    ) == (30, 20, 10)
    assert "2020-05-21" in str(exc_cov.value)
    assert "2020-05-30" in str(exc_cov.value)

    with pytest.raises(DataError):
        water_balance_report(
            pd.DataFrame(),
            loc,
            crops=["maize"],
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",
        )

    with pytest.raises(DataError):
        water_balance_report(
            df.drop(columns=["precip_mm"]),
            loc,
            crops=["maize"],
            soil="sandy",
            start="2020-05-01",
            end="2020-05-05",
        )
