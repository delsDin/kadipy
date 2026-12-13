"""Benchmark P0.4 pour UC-2 (Caractérisation de saison) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def load_climate_series(csv_path: Path) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """Charge un CSV climatique journalier au format attendu par KadiPy v1.2.2."""
    df = pd.read_csv(csv_path, parse_dates=["date"])
    df = df.set_index("date").sort_index()
    rain = df["precipitation"]
    temp = df[["temperature_min", "temperature_max"]].copy()
    forecast = df.tail(7)[["precipitation", "temperature_min", "temperature_max"]].copy()
    return rain, temp, forecast


def run_seasonal_pipeline(csv_path: Path) -> dict:
    """Exécute l'analyse saisonnière complète (UC-2) sur une série climatique."""
    from kadi.weather import Location, Phenology, Risk

    rain, temp, forecast = load_climate_series(csv_path)
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    pheno = Phenology(loc, rain, temp)
    onset = pheno.onset()
    cessation = pheno.cessation()
    gdd = pheno.gdd("maize", start="2020-05-01", end="2020-08-28")
    risk = Risk(loc, rain, forecast)
    spi = risk.drought(method="spi", window=3)
    return {"onset": onset, "cessation": cessation, "gdd": gdd, "spi": spi}


def run_benchmarks(memory_only: bool = False) -> int:
    """Lance les mesures de performance pour UC-2."""
    common.verify_baseline_import()
    p30, sha30 = common.get_dataset_file("uc2/climate_daily_abomey_1991_2020.csv")
    p10, sha10 = common.get_dataset_file("uc2/climate_daily_abomey_2011_2020.csv")
    ds30 = [{"path": "uc2/climate_daily_abomey_1991_2020.csv", "sha256": sha30}]
    ds10 = [{"path": "uc2/climate_daily_abomey_2011_2020.csv", "sha256": sha10}]

    if memory_only:
        res = run_seasonal_pipeline(p30)
        assert "spi" in res and "gdd" in res
        return 0

    from kadi.weather import Location, Phenology, Risk

    records = []
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    rain30, temp30, fc30 = load_climate_series(p30)
    n_days_30 = len(rain30)

    # 1. Prétraitement des séries (30 ans)
    m_prep = common.measure_operation(
        lambda: load_climate_series(p30),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(len(r[0]) == n_days_30),
        volume=n_days_30,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="preprocess_series",
            scope="unit",
            workload=f"30y_{n_days_30}_days",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_prep,
        )
    )

    pheno30 = Phenology(loc, rain30, temp30)
    risk30 = Risk(loc, rain30, fc30)

    # 2. Onset
    m_onset = common.measure_operation(
        lambda: pheno30.onset(),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=n_days_30,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="phenology_onset",
            scope="unit",
            workload=f"30y_{n_days_30}_days",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_onset,
        )
    )

    # 3. Cessation
    m_cess = common.measure_operation(
        lambda: pheno30.cessation(),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=n_days_30,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="phenology_cessation",
            scope="unit",
            workload=f"30y_{n_days_30}_days",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_cess,
        )
    )

    # 4. Degrés-jours (GDD maïs)
    m_gdd = common.measure_operation(
        lambda: pheno30.gdd("maize", start="2020-05-01", end="2020-08-28"),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=120,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="growing_degree_days",
            scope="unit",
            workload="maize_120_days_2020",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_gdd,
        )
    )

    # 5. SPI 3 mois
    m_spi = common.measure_operation(
        lambda: risk30.drought(method="spi", window=3),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=n_days_30,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="drought_spi_3m",
            scope="unit",
            workload=f"30y_{n_days_30}_days",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_spi,
        )
    )

    # 6. Bout en bout 30 ans (nominal)
    m_e2e_30 = common.measure_operation(
        lambda: run_seasonal_pipeline(p30),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true("spi" in r and "onset" in r),
        volume=n_days_30,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="seasonal_analysis_complete",
            scope="end_to_end",
            workload=f"30y_{n_days_30}_days",
            dataset_files=ds30,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_e2e_30,
        )
    )

    # 7. Bout en bout 10 ans (comparaison d'échelle)
    n_days_10 = len(pd.read_csv(p10))
    m_e2e_10 = common.measure_operation(
        lambda: run_seasonal_pipeline(p10),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true("spi" in r and "onset" in r),
        volume=n_days_10,
        volume_unit="days/s",
    )
    records.append(
        common.build_record(
            case="UC-2",
            operation="seasonal_analysis_10y",
            scope="end_to_end",
            workload=f"10y_{n_days_10}_days",
            dataset_files=ds10,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_e2e_10,
        )
    )

    out_file = common.save_timing_results("uc2", records)
    print(f"UC-2 terminé : {len(records)} mesures enregistrées dans {out_file}")
    return 0


def _assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Validation du résultat échouée.")


def main() -> int:
    """Point d'entrée CLI du benchmark UC-2."""
    parser = argparse.ArgumentParser(description="Benchmark UC-2 KadiPy v1.2.2")
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Exécute une seule fois le scénario nominal pour mesure RSS.",
    )
    args = parser.parse_args()
    return run_benchmarks(memory_only=args.memory_only)


if __name__ == "__main__":
    raise SystemExit(main())

