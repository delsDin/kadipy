"""Capture de référence P0.3 pour UC-3 (Bilan hydrique) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def capture(output_dir: Path | None = None) -> int:
    """Exécute le scénario nominal UC-3 sur v1.2.2 et capture ses sorties."""
    env_info = common.verify_baseline_import()
    csv_path, csv_entry = common.get_dataset_file("uc3/water_balance_maize_cycle_2020.csv")
    params_path, params_entry = common.get_dataset_file("uc3/soil_crop_params.json")
    params = json.loads(params_path.read_text(encoding="utf-8"))

    out_dir = output_dir if output_dir is not None else (common.OUTPUTS_ROOT / "uc3")
    out_dir.mkdir(parents=True, exist_ok=True)

    from kadi.weather import Hydrology, Location

    with common.capture_diagnostics() as (warns, log_stream):
        df = pd.read_csv(csv_path, parse_dates=["date"]).set_index("date").sort_index()
        rain = df["precipitation"]
        temp = df[["temperature_min", "temperature_max"]].copy()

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
        balance_df = hydro.water_balance()

        # Calculs unitaires ET0 Hargreaves et Penman-Monteith sur les 120 jours
        et0_harg = [
            float(hydro.et0_hargreaves(float(row.temperature_min), float(row.temperature_max), int(idx.day_of_year)))
            for idx, row in df.iterrows()
        ]
        et0_penman = [
            float(
                hydro.et0_fao56_penman(
                    float(row.temperature_min),
                    float(row.temperature_max),
                    float(row.relative_humidity_mean),
                    float(row.wind_speed_10m_mean) / 3.6,
                    float(row.shortwave_radiation_sum),
                )
            )
            for _, row in df.iterrows()
        ]

    wb_csv = out_dir / "water_balance_daily.csv"
    balance_df.to_csv(wb_csv, index=True)

    summary_cols = {}
    for col in balance_df.select_dtypes(include="number").columns:
        summary_cols[col] = {
            "min": float(balance_df[col].min()),
            "mean": float(balance_df[col].mean()),
            "max": float(balance_df[col].max()),
            "sum": float(balance_df[col].sum()),
        }

    result = {
        "case_id": "UC-3",
        "status": "captured",
        "days": int(len(balance_df)),
        "soil_type_v1": hydro.soil_type,
        "soil_params_v1": hydro.soil,
        "balance_columns": list(balance_df.columns),
        "balance_summary": summary_cols,
        "et0_hargreaves_120d_summary": {
            "min": min(et0_harg),
            "mean": sum(et0_harg) / len(et0_harg),
            "max": max(et0_harg),
            "sum": sum(et0_harg),
        },
        "et0_penman_monteith_120d_summary": {
            "min": min(et0_penman),
            "mean": sum(et0_penman) / len(et0_penman),
            "max": max(et0_penman),
            "sum": sum(et0_penman),
        },
        "not_available_in_v1.2.2": [
            "soil_type anglais ('loamy') dans Hydrology",
            "bascule automatique Penman-Monteith dans water_balance()",
        ],
    }

    common.write_capture_outputs(
        uc_slug="uc3",
        case_id="UC-3",
        env_info=env_info,
        parameters=params,
        input_files=[
            {"path": csv_entry["path"], "sha256": csv_entry["sha256"]},
            {"path": params_entry["path"], "sha256": params_entry["sha256"]},
        ],
        result_payload=result,
        extra_outputs=[wb_csv],
        log_text=log_stream.getvalue(),
        captured_warnings=warns,
        random_seed=None,
        output_dir=out_dir,
    )
    print(f"UC-3 capturé dans {out_dir}")
    return 0


def main() -> int:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(description="Capture de référence UC-3 (v1.2.2)")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    return capture(output_dir=args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())

