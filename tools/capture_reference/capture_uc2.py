"""Capture de référence P0.3 pour UC-2 (Caractérisation de saison) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def capture(output_dir: Path | None = None) -> int:
    """Exécute le scénario nominal UC-2 sur v1.2.2 et capture ses sorties."""
    env_info = common.verify_baseline_import()
    csv_path, entry = common.get_dataset_file("uc2/climate_daily_abomey_1991_2020.csv")
    out_dir = output_dir if output_dir is not None else (common.OUTPUTS_ROOT / "uc2")
    out_dir.mkdir(parents=True, exist_ok=True)

    params = {
        "location": {"name": "Abomey", "lat": 9.3041, "lon": 2.0890},
        "dataset": "uc2/climate_daily_abomey_1991_2020.csv",
        "gdd": {"crop": "maize", "start": "2020-05-01", "end": "2020-08-28"},
        "drought": {"method": "spi", "window": 3},
    }

    from kadi.weather import Location, Phenology, Risk

    with common.capture_diagnostics() as (warns, log_stream):
        df = pd.read_csv(csv_path, parse_dates=["date"]).set_index("date").sort_index()
        rain = df["precipitation"]
        temp = df[["temperature_min", "temperature_max"]].copy()
        forecast = df.tail(7)[["precipitation", "temperature_min", "temperature_max"]].copy()

        loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
        pheno = Phenology(loc, rain, temp)
        onset = pheno.onset()
        cessation = pheno.cessation()
        gdd = pheno.gdd("maize", start="2020-05-01", end="2020-08-28")

        risk = Risk(loc, rain, forecast)
        spi_3m = risk.drought(method="spi", window=3)

    result = {
        "case_id": "UC-2",
        "status": "captured",
        "location": {
            "name": loc.name,
            "lat": loc.lat,
            "lon": loc.lon,
            "zone": getattr(loc, "zone", None),
            "regime": getattr(loc, "regime", None),
        },
        "series_days": int(len(rain)),
        "onset": onset,
        "cessation": cessation,
        "gdd_maize_2020": gdd,
        "drought_spi_3m": spi_3m,
        "not_available_in_v1.2.2": [
            "Weather(simulated=True)",
            "typed named result objects (FR-WE-74)",
        ],
    }

    common.write_capture_outputs(
        uc_slug="uc2",
        case_id="UC-2",
        env_info=env_info,
        parameters=params,
        input_files=[{"path": entry["path"], "sha256": entry["sha256"]}],
        result_payload=result,
        extra_outputs=[],
        log_text=log_stream.getvalue(),
        captured_warnings=warns,
        random_seed=None,
        output_dir=out_dir,
    )
    print(f"UC-2 capturé dans {out_dir}")
    return 0


def main() -> int:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(description="Capture de référence UC-2 (v1.2.2)")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    return capture(output_dir=args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())

