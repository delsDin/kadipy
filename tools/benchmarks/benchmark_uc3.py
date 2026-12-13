"""Benchmark P0.4 pour UC-3 (Bilan hydrique) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def load_hydrology_inputs(csv_path: Path) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """Charge un fichier journalier pour l'initialisation de Hydrology."""
    df = pd.read_csv(csv_path, parse_dates=["date"])
    df = df.set_index("date").sort_index()
    rain = df["precipitation"]
    temp = df[["temperature_min", "temperature_max"]].copy()
    return rain, temp, df


def run_water_balance_e2e(csv_path: Path, params: dict) -> pd.DataFrame:
    """Exécute un bilan hydrique complet UC-3 depuis un fichier journalier."""
    from kadi.weather import Hydrology, Location

    rain, temp, _ = load_hydrology_inputs(csv_path)
    loc = Location(
        lat=params["location"]["lat"],
        lon=params["location"]["lon"],
        name=params["location"]["name"],
    )
    hydro = Hydrology(
        location=loc,
        rainfall_data=rain,
        temperature_data=temp,
        soil_type=params["soil"]["soil_type_v1"],
        crop=params["crop"]["name"],
    )
    return hydro.water_balance()


def run_benchmarks(memory_only: bool = False) -> int:
    """Lance les mesures de performance pour UC-3."""
    common.verify_baseline_import()
    p_cycle, sha_cycle = common.get_dataset_file("uc3/water_balance_maize_cycle_2020.csv")
    p_365, sha_365 = common.get_dataset_file("uc3/water_balance_daily_365d_2019.csv")
    p_3650, sha_3650 = common.get_dataset_file("uc3/water_balance_daily_3650d_2011_2020.csv")
    p_params, sha_params = common.get_dataset_file("uc3/soil_crop_params.json")

    params = json.loads(p_params.read_text(encoding="utf-8"))
    params_ref = {"path": "uc3/soil_crop_params.json", "sha256": sha_params}

    if memory_only:
        bal = run_water_balance_e2e(p_cycle, params)
        assert isinstance(bal, pd.DataFrame) and len(bal) == 120
        return 0

    from kadi.weather import Hydrology, Location

    records = []
    loc = Location(
        lat=params["location"]["lat"],
        lon=params["location"]["lon"],
        name=params["location"]["name"],
    )
    rain_c, temp_c, df_c = load_hydrology_inputs(p_cycle)
    hydro_c = Hydrology(
        location=loc,
        rainfall_data=rain_c,
        temperature_data=temp_c,
        soil_type=params["soil"]["soil_type_v1"],
        crop=params["crop"]["name"],
    )
    ds_cycle = [
        {"path": "uc3/water_balance_maize_cycle_2020.csv", "sha256": sha_cycle},
        params_ref,
    ]

    # 1. Unitaire : ET0 Hargreaves sur 120 jours
    doy_list = df_c.index.dayofyear.tolist()
    tmin_list = df_c["temperature_min"].tolist()
    tmax_list = df_c["temperature_max"].tolist()

    def _run_et0_hargreaves() -> list[float]:
        return [
            hydro_c.et0_hargreaves(tmin, tmax, doy)
            for tmin, tmax, doy in zip(tmin_list, tmax_list, doy_list)
        ]

    m_harg = common.measure_operation(
        _run_et0_hargreaves,
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(len(r) == 120),
        volume=120,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-3",
            operation="et0_hargreaves_120d",
            scope="unit",
            workload="maize_cycle_120_days",
            dataset_files=ds_cycle,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_harg,
        )
    )

    # 2. Unitaire : ET0 FAO-56 Penman-Monteith sur 120 jours
    hum_list = df_c["relative_humidity_mean"].tolist()
    # Conversion km/h -> m/s pour wind_speed
    wind_ms_list = [w / 3.6 for w in df_c["wind_speed_10m_mean"].tolist()]
    rad_list = df_c["shortwave_radiation_sum"].tolist()

    def _run_et0_penman() -> list[float]:
        return [
            hydro_c.et0_fao56_penman(tmin, tmax, hum, wind, rad)
            for tmin, tmax, hum, wind, rad in zip(
                tmin_list, tmax_list, hum_list, wind_ms_list, rad_list
            )
        ]

    m_penman = common.measure_operation(
        _run_et0_penman,
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(len(r) == 120),
        volume=120,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-3",
            operation="et0_penman_monteith_120d",
            scope="unit",
            workload="maize_cycle_120_days",
            dataset_files=ds_cycle,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_penman,
        )
    )

    # 3. Unitaire : Ruissellement SCS-CN sur 120 jours
    rain_list = rain_c.tolist()

    def _run_runoff() -> list[float]:
        out = []
        for i, p in enumerate(rain_list):
            prior_5d = sum(rain_list[max(0, i - 5) : i])
            out.append(hydro_c.runoff_cn(p, prior_5d_rain=prior_5d))
        return out

    m_runoff = common.measure_operation(
        _run_runoff,
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(len(r) == 120),
        volume=120,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-3",
            operation="runoff_scs_cn_120d",
            scope="unit",
            workload="maize_cycle_120_days",
            dataset_files=ds_cycle,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_runoff,
        )
    )

    # 4. Unitaire : water_balance() seul (données déjà en mémoire)
    m_wb_unit = common.measure_operation(
        lambda: hydro_c.water_balance(),
        warmups=5,
        repetitions=30,
        validate=lambda df: _assert_true(isinstance(df, pd.DataFrame) and len(df) == 120),
        volume=120,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-3",
            operation="water_balance_compute_120d",
            scope="unit",
            workload="maize_cycle_120_days",
            dataset_files=ds_cycle,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_wb_unit,
        )
    )

    # 5. Bout en bout nominal (120 jours) + montées en charge (365 et 3 650 jours)
    workloads = [
        ("water_balance_complete_120d", p_cycle, "uc3/water_balance_maize_cycle_2020.csv", sha_cycle, 120, 30),
        ("water_balance_complete_365d", p_365, "uc3/water_balance_daily_365d_2019.csv", sha_365, 365, 30),
        ("water_balance_complete_3650d", p_3650, "uc3/water_balance_daily_3650d_2011_2020.csv", sha_3650, 3650, 15),
    ]
    for op_name, path_w, rel_w, sha_w, n_days, reps in workloads:
        m_e2e = common.measure_operation(
            lambda p=path_w: run_water_balance_e2e(p, params),
            warmups=5,
            repetitions=reps,
            validate=lambda df, expected=n_days: _assert_true(len(df) == expected),
            volume=n_days,
            volume_unit="days/s",
        )
        records.append(
            common.build_record(
                case="UC-3",
                operation=op_name,
                scope="end_to_end",
                workload=f"{n_days}_days",
                dataset_files=[{"path": rel_w, "sha256": sha_w}, params_ref],
                cache_mode="none",
                warmups=5,
                repetitions=reps,
                measurement=m_e2e,
            )
        )

    out_file = common.save_timing_results("uc3", records)
    print(f"UC-3 terminé : {len(records)} mesures enregistrées dans {out_file}")
    return 0


def _assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Validation du résultat échouée.")


def main() -> int:
    """Point d'entrée CLI du benchmark UC-3."""
    parser = argparse.ArgumentParser(description="Benchmark UC-3 KadiPy v1.2.2")
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Exécute une seule fois le scénario nominal pour mesure RSS.",
    )
    args = parser.parse_args()
    return run_benchmarks(memory_only=args.memory_only)


if __name__ == "__main__":
    raise SystemExit(main())

