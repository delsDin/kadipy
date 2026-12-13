"""Capture de référence P0.3 pour UC-1 (Enquête de prix) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def capture(output_dir: Path | None = None) -> int:
    """Exécute le scénario nominal UC-1 sur v1.2.2 et capture ses sorties."""
    env_info = common.verify_baseline_import()
    csv_path, entry = common.get_dataset_file("uc1/price_survey_dirty.csv")
    out_dir = output_dir if output_dir is not None else (common.OUTPUTS_ROOT / "uc1")
    out_dir.mkdir(parents=True, exist_ok=True)

    params = {
        "source": "uc1/price_survey_dirty.csv",
        "fill_missing": {"strategy": "median", "cols": ["c_maize"]},
        "drop_outliers": {"method": "iqr", "thresh": 1.5, "cols": ["c_maize"]},
        "norm_cols": {"style": "snake_case"},
        "std_markets": {"col": "mkt_name", "region": "benin"},
        "schema": {"mkt_name": "object", "price_date": "object", "c_maize": "float"},
        "ranges": {"lat": [6.0, 12.6], "lon": [0.7, 4.0]},
        "unique_key": ["mkt_name", "price_date"],
    }

    from kadi.kidas import CSVSource, Cleaner, Normalizer, Validator

    with common.capture_diagnostics() as (warns, log_stream):
        df_raw = CSVSource(str(csv_path)).read()

        cleaner = Cleaner(df_raw.copy())
        cleaner.drop_dupes()
        cleaner.fill_missing(strategy="median", cols=["c_maize"])
        df_clean, df_outliers = cleaner.drop_outliers(
            method="iqr", thresh=1.5, cols=["c_maize"]
        )
        cleaner_report = cleaner.report()

        normalizer = Normalizer(df_clean.copy())
        normalizer.norm_cols(style="snake_case")
        df_norm = normalizer.std_markets(col="mkt_name", region="benin")
        norm_mappings = normalizer.mappings()

        validator = Validator(df_norm)
        ok_schema, schema_errors = validator.check_schema(params["schema"])
        ok_ranges, bad_ranges = validator.check_ranges(
            {"lat": (6.0, 12.6), "lon": (0.7, 4.0)}
        )
        ok_unique, bad_unique = validator.check_unique(params["unique_key"])
        quality = validator.quality_score()

    cleaned_csv = out_dir / "cleaned_data.csv"
    normalized_csv = out_dir / "normalized_data.csv"
    df_clean.to_csv(cleaned_csv, index=False)
    df_norm.to_csv(normalized_csv, index=False)

    result = {
        "case_id": "UC-1",
        "status": "captured",
        "raw_shape": list(df_raw.shape),
        "cleaned_shape": list(df_clean.shape),
        "outliers_count": int(len(df_outliers)),
        "normalized_shape": list(df_norm.shape),
        "cleaner_report": cleaner_report,
        "normalizer_mappings_keys": sorted(list(norm_mappings.keys())),
        "validation": {
            "ok_schema": bool(ok_schema),
            "schema_errors": schema_errors,
            "ok_ranges": bool(ok_ranges),
            "bad_ranges_count": int(len(bad_ranges)),
            "ok_unique": bool(ok_unique),
            "bad_unique_count": int(len(bad_unique)),
            "quality_score": quality,
        },
        "c_maize_summary_normalized": {
            "count": int(df_norm["c_maize"].count()),
            "nulls": int(df_norm["c_maize"].isna().sum()),
            "min": float(df_norm["c_maize"].min()),
            "median": float(df_norm["c_maize"].median()),
            "max": float(df_norm["c_maize"].max()),
        },
        "not_available_in_v1.2.2": [
            "kadi.io.write",
            "kadi.data.clean",
            "kadi.data.normalize",
            "kadi.data.validate",
        ],
    }

    common.write_capture_outputs(
        uc_slug="uc1",
        case_id="UC-1",
        env_info=env_info,
        parameters=params,
        input_files=[{"path": entry["path"], "sha256": entry["sha256"]}],
        result_payload=result,
        extra_outputs=[cleaned_csv, normalized_csv],
        log_text=log_stream.getvalue(),
        captured_warnings=warns,
        random_seed=None,
        output_dir=out_dir,
    )
    print(f"UC-1 capturé dans {out_dir}")
    return 0


def main() -> int:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(description="Capture de référence UC-1 (v1.2.2)")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    return capture(output_dir=args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())

