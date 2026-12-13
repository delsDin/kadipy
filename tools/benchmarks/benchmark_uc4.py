"""Benchmark P0.4 pour UC-4 (Décision commerciale) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


class LocalPricingAdapter:
    """Adaptateur local de Pricing rejouant un DataFrame figé sans appel réseau."""

    def __init__(self, df: pd.DataFrame) -> None:
        from kadi.market import Pricing

        self._pricing = Pricing(sim=True)
        self._df = df.copy()
        self._df["market_norm"] = self._df["market"].str.strip().str.lower()
        self._df["crop_norm"] = self._df["crop"].str.strip().str.lower()

    def fetch(
        self,
        crop: str,
        market: str,
        days: int = 90,
        sim: bool | None = None,
    ) -> pd.DataFrame:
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
                "source": "synthetic_benchmark_v1.0.0",
            }
        ).reset_index(drop=True)

    def anomalies(self, series: pd.DataFrame, z: float = 3.0) -> pd.DataFrame:
        """Délègue la détection d'anomalies au Pricing réel de v1.2.2."""
        return self._pricing.anomalies(series, z=z)

    def source(self, series: pd.DataFrame | None) -> str:
        """Délègue l'identification de source au Pricing réel de v1.2.2."""
        return self._pricing.source(series)


def build_offline_components(
    prices_df: pd.DataFrame,
    warm_cache_path: Path,
    fuel_price: float,
):
    """Instancie Pricing (local), Forecasting, Logistics (cache chaud) et Advisor."""
    from kadi.market import Advisor, Forecasting, Logistics

    pricing = LocalPricingAdapter(prices_df)
    forecast = Forecasting()
    logistics = Logistics(cache_file=str(warm_cache_path), weather=None)

    # Fixe le prix du carburant pour éviter tout scraping réseau
    orig_transfer = logistics.transfer_cost

    def _fixed_fuel_transfer(origine, destination, prix_carburant=None, crop=None):
        return orig_transfer(
            origine,
            destination,
            prix_carburant=fuel_price if prix_carburant is None else prix_carburant,
            crop=crop,
        )

    logistics.transfer_cost = _fixed_fuel_transfer
    advisor = Advisor(forecast=forecast, logistics=logistics, pricing=pricing)
    return pricing, forecast, logistics, advisor


def run_commercial_e2e(
    prices_csv: Path,
    params: dict,
    warm_cache_path: Path,
) -> dict:
    """Exécute le scénario commercial complet UC-4 (prix, arbitrage, stockage, portefeuille)."""
    df = pd.read_csv(prices_csv)
    pricing, forecast, _, advisor = build_offline_components(
        df, warm_cache_path, params["fuel_price_xof_per_liter"]
    )
    hist_origin = pricing.fetch(params["crop"], params["origin"], days=params["history_days"])
    hist_dest = pricing.fetch(params["crop"], params["destination"], days=params["history_days"])
    anomalies = pricing.anomalies(hist_origin)
    arb = advisor.arbitrage(
        crop=params["crop"],
        m_from=params["origin"],
        to=params["destination"],
        qty=params["arbitrage_tonnes"],
    )
    median_price_tonne = float(hist_origin["price_xof"].median()) * 1000.0
    storage = advisor.store_sell(
        crop=params["crop"],
        market=params["origin"],
        price=median_price_tonne,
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
    return {
        "anomalies": len(anomalies),
        "arbitrage": arb,
        "storage": storage,
        "portfolio": portfolio,
    }


def run_benchmarks(memory_only: bool = False) -> int:
    """Lance les mesures de performance pour UC-4."""
    common.verify_baseline_import()
    p_90d, sha_90d = common.get_dataset_file("uc4/maize_daily_90d_synthetic.csv")
    p_multi, sha_multi = common.get_dataset_file("uc4/market_multi_90d_synthetic.csv")
    p_params, sha_params = common.get_dataset_file("uc4/commercial_params.json")
    p_warm, sha_warm = common.get_dataset_file("uc5/logistics_cache_warm.json")

    params = json.loads(p_params.read_text(encoding="utf-8"))
    ds_nom = [
        {"path": "uc4/maize_daily_90d_synthetic.csv", "sha256": sha_90d},
        {"path": "uc4/commercial_params.json", "sha256": sha_params},
        {"path": "uc5/logistics_cache_warm.json", "sha256": sha_warm},
    ]

    if memory_only:
        res = run_commercial_e2e(p_90d, params, p_warm)
        assert "arbitrage" in res and "storage" in res and "portfolio" in res
        return 0

    records = []
    df_90 = pd.read_csv(p_90d)
    pricing, forecast, _, advisor = build_offline_components(
        df_90, p_warm, params["fuel_price_xof_per_liter"]
    )
    hist_parakou = pricing.fetch("maize", "Parakou", days=90)
    median_tonne = float(hist_parakou["price_xof"].median()) * 1000.0

    # 1. Unitaire : agrégation / détection d'anomalies sur 90 jours
    m_anom = common.measure_operation(
        lambda: pricing.anomalies(hist_parakou),
        warmups=5,
        repetitions=30,
        validate=lambda df: _assert_true(isinstance(df, pd.DataFrame)),
        volume=len(hist_parakou),
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="price_anomalies_90d",
            scope="unit",
            workload="nominal_90d_maize",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_anom,
        )
    )

    # 2. Unitaire : prévision de prix (Forecasting.predict)
    m_fc = common.measure_operation(
        lambda: forecast.predict("maize", "Parakou", ahead=30, hist=hist_parakou),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=len(hist_parakou),
        volume_unit="rows/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="price_forecast_30d",
            scope="unit",
            workload="nominal_90d_maize",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_fc,
        )
    )

    # 3. Unitaire : arbitrage spatial (Parakou -> Cotonou, 10 t)
    m_arb = common.measure_operation(
        lambda: advisor.arbitrage("maize", m_from="Parakou", to="Cotonou", qty=10.0),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=1,
        volume_unit="decisions/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="advisor_arbitrage",
            scope="unit",
            workload="parakou_cotonou_10t",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_arb,
        )
    )

    # 4. Unitaire : analyse de stockage (5 t, 3 mois)
    m_store = common.measure_operation(
        lambda: advisor.store_sell(
            "maize", market="Parakou", price=median_tonne, qty=5.0, months=3
        ),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=1,
        volume_unit="decisions/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="advisor_storage",
            scope="unit",
            workload="parakou_5t_3m",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_store,
        )
    )

    # 5. Unitaire : optimisation de portefeuille (10 ha, 4 cultures)
    m_port = common.measure_operation(
        lambda: advisor.optimize(
            land_ha=10.0,
            market={"maize": 285.0, "sorghum": 260.0, "rice": 480.0, "cowpea": 520.0},
        ),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(isinstance(r, dict)),
        volume=4,
        volume_unit="crops/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="advisor_portfolio",
            scope="unit",
            workload="10ha_4_crops",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_port,
        )
    )

    # 6. Bout en bout nominal
    m_e2e = common.measure_operation(
        lambda: run_commercial_e2e(p_90d, params, p_warm),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true("arbitrage" in r and "storage" in r),
        volume=1,
        volume_unit="scenarios/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="commercial_decision_complete",
            scope="end_to_end",
            workload="nominal_90d_2_markets",
            dataset_files=ds_nom,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_e2e,
        )
    )

    # 7. Montée en charge : 5 marchés x 4 cultures (20 arbitrages + 4 stockages)
    df_multi = pd.read_csv(p_multi)
    _, _, _, advisor_multi = build_offline_components(
        df_multi, p_warm, params["fuel_price_xof_per_liter"]
    )
    pairs = [
        ("Parakou", "Cotonou"),
        ("Abomey", "Cotonou"),
        ("Bohicon", "Parakou"),
        ("Natitingou", "Parakou"),
        ("Natitingou", "Cotonou"),
    ]
    crops = ["maize", "sorghum", "rice", "cowpea"]

    def _run_multi_scale() -> int:
        count = 0
        for orig, dest in pairs:
            for crop in crops:
                advisor_multi.arbitrage(crop, m_from=orig, to=dest, qty=10.0)
                count += 1
        return count

    m_multi = common.measure_operation(
        _run_multi_scale,
        warmups=3,
        repetitions=15,
        validate=lambda n: _assert_true(n == 20),
        volume=20,
        volume_unit="decisions/s",
    )
    records.append(
        common.build_record(
            case="UC-4",
            operation="multi_market_arbitrage_20x",
            scope="end_to_end",
            workload="5_corridors_x_4_crops_90d",
            dataset_files=[
                {"path": "uc4/market_multi_90d_synthetic.csv", "sha256": sha_multi},
                {"path": "uc4/commercial_params.json", "sha256": sha_params},
                {"path": "uc5/logistics_cache_warm.json", "sha256": sha_warm},
            ],
            cache_mode="warm",
            warmups=3,
            repetitions=15,
            measurement=m_multi,
        )
    )

    out_file = common.save_timing_results("uc4", records)
    print(f"UC-4 terminé : {len(records)} mesures enregistrées dans {out_file}")
    return 0


def _assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Validation du résultat échouée.")


def main() -> int:
    """Point d'entrée CLI du benchmark UC-4."""
    parser = argparse.ArgumentParser(description="Benchmark UC-4 KadiPy v1.2.2")
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Exécute une seule fois le scénario nominal pour mesure RSS.",
    )
    args = parser.parse_args()
    return run_benchmarks(memory_only=args.memory_only)


if __name__ == "__main__":
    raise SystemExit(main())

