"""Benchmark P0.4 pour UC-1 (Enquête de prix) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


CORE_COLS = [
    "mkt_name",
    "adm1_name",
    "lat",
    "lon",
    "price_date",
    "year",
    "month",
    "currency",
    "maize",
    "c_maize",
]


def run_cleaning(df: pd.DataFrame) -> pd.DataFrame:
    """Exécute les étapes de nettoyage KadiPy v1.2.2 sur un DataFrame."""
    from kadi.kidas import Cleaner

    cleaner = Cleaner(df.copy())
    cleaner.drop_dupes()
    cleaner.fill_missing(strategy="median", cols=["c_maize"])
    cleaned, _ = cleaner.drop_outliers(method="iqr", thresh=1.5, cols=["c_maize"])
    return cleaned


def run_normalization(df: pd.DataFrame) -> pd.DataFrame:
    """Exécute les étapes de normalisation KadiPy v1.2.2 sur un DataFrame."""
    from kadi.kidas import Normalizer

    norm = Normalizer(df.copy())
    norm.norm_cols(style="snake_case")
    return norm.std_markets(col="mkt_name", region="benin")


def run_validation(df: pd.DataFrame) -> dict:
    """Exécute les contrôles de validation KadiPy v1.2.2 sur un DataFrame."""
    from kadi.kidas import Validator

    val = Validator(df)
    ok_schema, errors = val.check_schema(
        {"mkt_name": "object", "price_date": "object", "c_maize": "float"}
    )
    ok_ranges, _ = val.check_ranges({"lat": (6.0, 12.6), "lon": (0.7, 4.0)})
    ok_unique, _ = val.check_unique(["mkt_name", "price_date"])
    return {
        "ok_schema": ok_schema,
        "schema_errors": errors,
        "ok_ranges": ok_ranges,
        "ok_unique": ok_unique,
    }


def run_end_to_end_nominal(csv_path: Path, out_path: Path) -> dict:
    """Exécute le pipeline complet UC-1 de bout en bout."""
    from kadi.kidas import CSVSource

    df_raw = CSVSource(str(csv_path)).read()
    df_clean = run_cleaning(df_raw)
    df_norm = run_normalization(df_clean)
    val_res = run_validation(df_norm)
    df_norm.to_csv(out_path, index=False)
    return {"rows_out": len(df_norm), "validation": val_res}


def run_benchmarks(memory_only: bool = False) -> int:
    """Lance les mesures de performance pour UC-1."""
    common.verify_baseline_import()
    csv_path, csv_sha = common.get_dataset_file("uc1/price_survey_dirty.csv")
    ds_ref = [{"path": "uc1/price_survey_dirty.csv", "sha256": csv_sha}]

    if memory_only:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = run_end_to_end_nominal(csv_path, Path(tmpdir) / "uc1_out.csv")
            assert res["rows_out"] > 0
        return 0

    from kadi.kidas import CSVSource, Pipeline

    records = []

    # 1. Lecture CSV
    m_read = common.measure_operation(
        lambda: CSVSource(str(csv_path)).read(),
        warmups=3,
        repetitions=10,
        validate=lambda df: _assert_non_empty(df),
        volume=12435,
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-1",
            operation="read_csv",
            scope="unit",
            workload="nominal_12435x172",
            dataset_files=ds_ref,
            cache_mode="none",
            warmups=3,
            repetitions=10,
            measurement=m_read,
            notes="10 répétitions (lecture CSV large 172 colonnes).",
        )
    )

    df_raw = CSVSource(str(csv_path)).read()
    n_rows = len(df_raw)

    # 2. Nettoyage
    m_clean = common.measure_operation(
        lambda: run_cleaning(df_raw),
        warmups=5,
        repetitions=15,
        validate=lambda df: _assert_non_empty(df),
        volume=n_rows,
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-1",
            operation="clean",
            scope="unit",
            workload=f"nominal_{n_rows}x172",
            dataset_files=ds_ref,
            cache_mode="none",
            warmups=5,
            repetitions=15,
            measurement=m_clean,
        )
    )

    df_clean = run_cleaning(df_raw)

    # 3. Normalisation
    m_norm = common.measure_operation(
        lambda: run_normalization(df_clean),
        warmups=5,
        repetitions=15,
        validate=lambda df: _assert_non_empty(df),
        volume=len(df_clean),
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-1",
            operation="normalize",
            scope="unit",
            workload=f"nominal_{len(df_clean)}x172",
            dataset_files=ds_ref,
            cache_mode="none",
            warmups=5,
            repetitions=15,
            measurement=m_norm,
        )
    )

    df_norm = run_normalization(df_clean)

    # 4. Validation
    m_val = common.measure_operation(
        lambda: run_validation(df_norm),
        warmups=5,
        repetitions=30,
        validate=lambda res: _assert_true(isinstance(res, dict) and "ok_schema" in res),
        volume=len(df_norm),
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-1",
            operation="validate",
            scope="unit",
            workload=f"nominal_{len(df_norm)}x172",
            dataset_files=ds_ref,
            cache_mode="none",
            warmups=5,
            repetitions=30,
            measurement=m_val,
        )
    )

    # 5. Export CSV
    with tempfile.TemporaryDirectory() as tmpdir:
        export_file = Path(tmpdir) / "uc1_export.csv"
        m_exp = common.measure_operation(
            lambda: df_norm.to_csv(export_file, index=False),
            warmups=3,
            repetitions=10,
            validate=lambda _: _assert_true(export_file.stat().st_size > 0),
            volume=len(df_norm),
            volume_unit="rows/s",
        )
    records.append(
        common.build_record(
            case="UC-1",
            operation="export_csv",
            scope="unit",
            workload=f"nominal_{len(df_norm)}x172",
            dataset_files=ds_ref,
            cache_mode="none",
            warmups=3,
            repetitions=10,
            measurement=m_exp,
            notes="10 répétitions (écriture disque 172 colonnes).",
        )
    )

    # 6. Bout en bout nominal (cache froid)
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "uc1_e2e.csv"
        m_e2e = common.measure_operation(
            lambda: run_end_to_end_nominal(csv_path, out_path),
            warmups=3,
            repetitions=10,
            validate=lambda r: _assert_true(r["rows_out"] > 0),
            volume=n_rows,
            volume_unit="rows/s",
        )
    records.append(
        common.build_record(
            case="UC-1",
            operation="pipeline_complete",
            scope="end_to_end",
            workload=f"nominal_{n_rows}x172",
            dataset_files=ds_ref,
            cache_mode="cold",
            warmups=3,
            repetitions=10,
            measurement=m_e2e,
        )
    )

    # 7. Pipeline kidas : comparaison cache froid vs cache chaud
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_dir = Path(tmpdir) / "kidas_cache"

        def _build_pipeline() -> Pipeline:
            pipe = Pipeline()
            pipe._cache_dir = str(cache_dir)
            pipe.load(str(csv_path))
            pipe.clean("drop_dupes")
            pipe.clean("fill_missing", strategy="median", cols=["c_maize"])
            return pipe

        m_pipe_cold = common.measure_operation(
            lambda: _build_pipeline().run(cache=False),
            warmups=2,
            repetitions=10,
            validate=lambda r: _assert_non_empty(r[0]),
            volume=n_rows,
            volume_unit="rows/s",
        )
        records.append(
            common.build_record(
                case="UC-1",
                operation="kidas_pipeline_run",
                scope="end_to_end",
                workload=f"nominal_{n_rows}x172",
                dataset_files=ds_ref,
                cache_mode="cold",
                warmups=2,
                repetitions=10,
                measurement=m_pipe_cold,
                notes="Pipeline.run(cache=False).",
            )
        )

        # Préchauffage explicite du cache kidas
        warm_pipe = _build_pipeline()
        warm_pipe.run(cache=True)
        m_pipe_warm = common.measure_operation(
            lambda: _build_pipeline().run(cache=True),
            warmups=3,
            repetitions=15,
            validate=lambda r: _assert_non_empty(r[0]),
            volume=n_rows,
            volume_unit="rows/s",
        )
        records.append(
            common.build_record(
                case="UC-1",
                operation="kidas_pipeline_run",
                scope="end_to_end",
                workload=f"nominal_{n_rows}x172",
                dataset_files=ds_ref,
                cache_mode="warm",
                warmups=3,
                repetitions=15,
                measurement=m_pipe_warm,
                notes="Pipeline.run(cache=True) après préchauffage du cache.",
            )
        )

    # 8. Montée en charge (1x, 10x, 50x lignes sur les 10 colonnes clés)
    df_core = df_raw[CORE_COLS].copy()
    for factor, reps in [(1, 15), (10, 10), (50, 5)]:
        df_scaled = pd.concat([df_core] * factor, ignore_index=True)
        n_scaled = len(df_scaled)

        def _scale_fn(frame: pd.DataFrame = df_scaled) -> int:
            c = run_cleaning(frame)
            n = run_normalization(c)
            run_validation(n)
            return len(n)

        m_scale = common.measure_operation(
            _scale_fn,
            warmups=2,
            repetitions=reps,
            validate=lambda count: _assert_true(count > 0),
            volume=n_scaled,
            volume_unit="rows/s",
        )
        records.append(
            common.build_record(
                case="UC-1",
                operation=f"scale_clean_norm_val_{factor}x",
                scope="end_to_end",
                workload=f"scaled_{factor}x_{n_scaled}x10",
                dataset_files=ds_ref,
                cache_mode="none",
                warmups=2,
                repetitions=reps,
                measurement=m_scale,
                notes=(
                    f"Réplication déterministe {factor}x des 10 colonnes clés "
                    f"({n_scaled} lignes)."
                ),
            )
        )

    out_file = common.save_timing_results("uc1", records)
    print(f"UC-1 terminé : {len(records)} mesures enregistrées dans {out_file}")
    return 0


def _assert_non_empty(df: pd.DataFrame) -> None:
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise AssertionError("DataFrame résultat vide ou invalide.")


def _assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Validation du résultat échouée.")


def main() -> int:
    """Point d'entrée CLI du benchmark UC-1."""
    parser = argparse.ArgumentParser(description="Benchmark UC-1 KadiPy v1.2.2")
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Exécute une seule fois le scénario nominal pour mesure RSS.",
    )
    args = parser.parse_args()
    return run_benchmarks(memory_only=args.memory_only)


if __name__ == "__main__":
    raise SystemExit(main())
