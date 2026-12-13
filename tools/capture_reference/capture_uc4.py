"""Capture de référence P0.3 pour UC-4 (Décision commerciale) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


class LocalPricingAdapter:
    """Adaptateur local de Pricing rejouant le jeu synthétique figé sans réseau."""

    def __init__(self, df: pd.DataFrame) -> None:
        from kadi.market import Pricing

        self._pricing = Pricing(sim=True)
        self._df = df.copy()
        self._df["market_norm"] = self._df["market"].str.strip().str.lower()
        self._df["crop_norm"] = self._df["crop"].str.strip().str.lower()

    def fetch(self, crop: str, market: str, days: int = 90, sim: bool | None = None) -> pd.DataFrame:
        """Retourne l'historique figé au format attendu par Advisor et Forecasting."""
        sub = self._df[
            (self._df["crop_norm"] == crop.strip().lower())
            & (self._df["market_norm"] == market.strip().lower())
        ].sort_values("date")
        if days and len(sub) > days:
            sub = sub.tail(days)
        return pd.DataFrame(
            {
                "date": pd.to_datetime(sub["date"]),
                "price_xof": sub["price_xof_kg"].astype(float),
                "price": sub["price_xof_kg"].astype(float),
                "is_simulated": True,
                "source": "synthetic_reference_v1.0.0",
            }
        ).reset_index(drop=True)

    def anomalies(self, series: pd.DataFrame, z: float = 3.0) -> pd.DataFrame:
        """Délègue la détection d'anomalies à Pricing v1.2.2."""
        return self._pricing.anomalies(series, z=z)

    def source(self, series: pd.DataFrame | None) -> str:
        """Délègue l'identification de source à Pricing v1.2.2."""
        return self._pricing.source(series)


def capture(output_dir: Path | None = None) -> int:
    """Exécute le scénario nominal UC-4 sur v1.2.2 et capture ses sorties."""
    env_info = common.verify_baseline_import()
    p_90d, e_90d = common.get_dataset_file("uc4/maize_daily_90d_synthetic.csv")
    p_params, e_params = common.get_dataset_file("uc4/commercial_params.json")
    p_warm, e_warm = common.get_dataset_file("uc5/logistics_cache_warm.json")
    params = json.loads(p_params.read_text(encoding="utf-8"))

    out_dir = output_dir if output_dir is not None else (common.OUTPUTS_ROOT / "uc4")
    out_dir.mkdir(parents=True, exist_ok=True)

    from kadi.market import Advisor, Forecasting, Logistics

    with common.capture_diagnostics() as (warns, log_stream):
        df = pd.read_csv(p_90d)
        pricing = LocalPricingAdapter(df)
        forecast = Forecasting()
        logistics = Logistics(cache_file=str(p_warm), weather=None)

        fuel = params["fuel_price_xof_per_liter"]
        orig_transfer = logistics.transfer_cost

        def _fixed_fuel_transfer(origine, destination, prix_carburant=None, crop=None):
            return orig_transfer(
                origine,
                destination,
                prix_carburant=fuel if prix_carburant is None else prix_carburant,
                crop=crop,
            )

        logistics.transfer_cost = _fixed_fuel_transfer
        advisor = Advisor(forecast=forecast, logistics=logistics, pricing=pricing)

        hist_origin = pricing.fetch(params["crop"], params["origin"], days=params["history_days"])
        hist_dest = pricing.fetch(params["crop"], params["destination"], days=params["history_days"])
        anomalies = pricing.anomalies(hist_origin)
        fc_30d = forecast.predict(params["crop"], params["origin"], ahead=30, hist=hist_origin)
        arbitrage = advisor.arbitrage(
            crop=params["crop"],
            m_from=params["origin"],
            to=params["destination"],
            qty=params["arbitrage_tonnes"],
        )
        median_tonne = float(hist_origin["price_xof"].median()) * 1000.0
        storage = advisor.store_sell(
            crop=params["crop"],
            market=params["origin"],
            price=median_tonne,
            qty=params["storage_tonnes"],
            months=params["storage_months"],
        )
        portfolio = advisor.optimize(
            land_ha=params["portfolio"]["land_ha"],
            market={
                "maize": float(hist_dest["price_xof"].median()),
                "sorghum": 260.0,
                "rice": 480.0,
                "cowpea": 520.0,
            },
        )

    result = {
        "case_id": "UC-4",
        "status": "captured",
        "price_summary": {
            "origin": {
                "market": params["origin"],
                "days": int(len(hist_origin)),
                "min_xof_kg": float(hist_origin["price_xof"].min()),
                "median_xof_kg": float(hist_origin["price_xof"].median()),
                "max_xof_kg": float(hist_origin["price_xof"].max()),
                "anomalies_count": int(len(anomalies)),
            },
            "destination": {
                "market": params["destination"],
                "days": int(len(hist_dest)),
                "min_xof_kg": float(hist_dest["price_xof"].min()),
                "median_xof_kg": float(hist_dest["price_xof"].median()),
                "max_xof_kg": float(hist_dest["price_xof"].max()),
            },
        },
        "forecast_30d": fc_30d,
        "arbitrage": arbitrage,
        "storage": storage,
        "portfolio": portfolio,
        "not_available_in_v1.2.2": [
            "Market.arbitrage / Market.storage / Market.portfolio sur la façade Market",
            "champ input_provenance structuré (FR-MA-64)",
        ],
    }

    common.write_capture_outputs(
        uc_slug="uc4",
        case_id="UC-4",
        env_info=env_info,
        parameters=params,
        input_files=[
            {"path": e_90d["path"], "sha256": e_90d["sha256"]},
            {"path": e_params["path"], "sha256": e_params["sha256"]},
            {"path": e_warm["path"], "sha256": e_warm["sha256"]},
        ],
        result_payload=result,
        extra_outputs=[],
        log_text=log_stream.getvalue(),
        captured_warnings=warns,
        random_seed=params.get("synthetic_seed"),
        output_dir=out_dir,
    )
    print(f"UC-4 capturé dans {out_dir}")
    return 0


def main() -> int:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(description="Capture de référence UC-4 (v1.2.2)")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    return capture(output_dir=args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())

