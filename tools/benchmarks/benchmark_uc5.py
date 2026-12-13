"""Benchmark P0.4 pour UC-5 (Coût logistique) sur KadiPy v1.2.2."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


class LocalWeatherStub:
    """Stub météo local basé sur la prévision Open-Meteo figée pour UC-5."""

    def __init__(self, forecast_json: dict) -> None:
        probs = forecast_json.get("daily", {}).get("precipitation_probability_max", [0])
        tomorrow_prob = float(probs[1] if len(probs) > 1 else probs[0]) / 100.0
        self._tomorrow_prob = max(0.0, min(1.0, tomorrow_prob))

    def rain_prob(self, days: int = 1) -> dict:
        """Retourne la probabilité de pluie demain depuis le snapshot local."""
        return {"tomorrow": self._tomorrow_prob, "days": days}


class _FakeHTTPResponse:
    """Réponse HTTP minimale pour rejouer localement Nominatim et OSRM."""

    def __init__(self, payload) -> None:
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


@contextmanager
def replay_local_routing(nominatim_data: dict, osrm_corridors: dict):
    """Intercepte requests.get et le délai Nominatim pour un rejeu 100 % local."""
    coord_to_city = {}
    for city, items in nominatim_data.items():
        if items:
            lon = float(items[0]["lon"])
            lat = float(items[0]["lat"])
            coord_to_city[(round(lon, 4), round(lat, 4))] = city

    def _fake_get(url: str, params=None, headers=None, timeout=None):
        if "nominatim.openstreetmap.org" in url:
            query = (params or {}).get("q", "").split(",")[0].strip().lower()
            return _FakeHTTPResponse(nominatim_data.get(query, []))
        if "router.project-osrm.org" in url:
            # Extrait lon1,lat1;lon2,lat2 de l'URL OSRM
            segment = url.split("/driving/")[1].split("?")[0]
            p1, p2 = segment.split(";")
            lon1, lat1 = (round(float(x), 4) for x in p1.split(","))
            lon2, lat2 = (round(float(x), 4) for x in p2.split(","))
            c1 = coord_to_city.get((lon1, lat1))
            c2 = coord_to_city.get((lon2, lat2))
            key = f"{c1}->{c2}"
            if key in osrm_corridors:
                return _FakeHTTPResponse(osrm_corridors[key])
            rev = f"{c2}->{c1}"
            if rev in osrm_corridors:
                return _FakeHTTPResponse(osrm_corridors[rev])
            raise ValueError(f"Itinéraire non trouvé dans les fixtures locales : {key}")
        raise RuntimeError(f"Appel réseau inattendu bloqué par le benchmark : {url}")

    with (
        patch("kadi.market.logistics.requests.get", side_effect=_fake_get),
        patch("kadi.market.logistics._respect_nominatim_rate_limit", return_value=None),
    ):
        yield


def run_benchmarks(memory_only: bool = False) -> int:
    """Lance les mesures de performance pour UC-5 (cache froid vs cache chaud)."""
    common.verify_baseline_import()
    p_nom, sha_nom = common.get_dataset_file("uc5/nominatim_benin_cities_raw.json")
    p_osrm, sha_osrm = common.get_dataset_file("uc5/osrm_corridors_benin_raw.json")
    p_fc, sha_fc = common.get_dataset_file("uc5/open_meteo_forecast_parakou_raw.json")
    p_warm, sha_warm = common.get_dataset_file("uc5/logistics_cache_warm.json")
    p_params, sha_params = common.get_dataset_file("uc5/logistics_params.json")

    nom_data = json.loads(p_nom.read_text(encoding="utf-8"))
    osrm_data = json.loads(p_osrm.read_text(encoding="utf-8"))
    fc_data = json.loads(p_fc.read_text(encoding="utf-8"))
    params = json.loads(p_params.read_text(encoding="utf-8"))

    weather_stub = LocalWeatherStub(fc_data)
    fuel = params["fuel_price_xof_per_liter"]
    origin = params["origin"]
    dest = params["destination"]
    crop = params["crop"]

    ds_all = [
        {"path": "uc5/nominatim_benin_cities_raw.json", "sha256": sha_nom},
        {"path": "uc5/osrm_corridors_benin_raw.json", "sha256": sha_osrm},
        {"path": "uc5/open_meteo_forecast_parakou_raw.json", "sha256": sha_fc},
        {"path": "uc5/logistics_cache_warm.json", "sha256": sha_warm},
        {"path": "uc5/logistics_params.json", "sha256": sha_params},
    ]

    from kadi.market import Logistics

    if memory_only:
        with replay_local_routing(nom_data, osrm_data):
            with tempfile.TemporaryDirectory() as tmpdir:
                log = Logistics(
                    cache_file=str(Path(tmpdir) / "cold_cache.json"),
                    weather=weather_stub,
                )
                res = log.transfer_cost(origin, dest, prix_carburant=fuel, crop=crop)
                assert isinstance(res, dict) and res["total_cost_cfa"] > 0
        return 0

    records = []

    # 1. Unitaire : distance() cache froid (rejeu local Nominatim + OSRM)
    with replay_local_routing(nom_data, osrm_data):
        with tempfile.TemporaryDirectory() as tmpdir:
            cold_file = Path(tmpdir) / "cold_dist.json"

            def _reset_cold() -> None:
                if cold_file.exists():
                    cold_file.unlink()

            def _cold_dist() -> float:
                log = Logistics(cache_file=str(cold_file), weather=weather_stub)
                return log.distance(origin, dest)

            m_dist_cold = common.measure_operation(
                _cold_dist,
                warmups=5,
                repetitions=30,
                setup=_reset_cold,
                validate=lambda d: _assert_true(d > 400.0),
                volume=1,
                volume_unit="routes/s",
            )
    records.append(
        common.build_record(
            case="UC-5",
            operation="distance_lookup",
            scope="unit",
            workload="parakou_cotonou",
            dataset_files=ds_all,
            cache_mode="cold",
            warmups=5,
            repetitions=30,
            measurement=m_dist_cold,
            notes="Cache vidé avant chaque répétition ; Nominatim et OSRM rejoués localement.",
        )
    )

    # 2. Unitaire : distance() cache chaud (instance déjà chargée)
    log_warm = Logistics(cache_file=str(p_warm), weather=weather_stub)
    m_dist_warm = common.measure_operation(
        lambda: log_warm.distance(origin, dest),
        warmups=5,
        repetitions=30,
        validate=lambda d: _assert_true(d > 400.0),
        volume=1,
        volume_unit="routes/s",
    )
    records.append(
        common.build_record(
            case="UC-5",
            operation="distance_lookup",
            scope="unit",
            workload="parakou_cotonou",
            dataset_files=ds_all,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_dist_warm,
            notes="Cache pré-chargé depuis logistics_cache_warm.json.",
        )
    )

    # 3. Bout en bout : transfer_cost() cache froid
    with replay_local_routing(nom_data, osrm_data):
        with tempfile.TemporaryDirectory() as tmpdir:
            cold_tc = Path(tmpdir) / "cold_tc.json"

            def _reset_tc() -> None:
                if cold_tc.exists():
                    cold_tc.unlink()

            def _cold_e2e() -> dict:
                log = Logistics(cache_file=str(cold_tc), weather=weather_stub)
                return log.transfer_cost(origin, dest, prix_carburant=fuel, crop=crop)

            m_e2e_cold = common.measure_operation(
                _cold_e2e,
                warmups=5,
                repetitions=30,
                setup=_reset_tc,
                validate=lambda r: _assert_true(r["total_cost_cfa"] > 0),
                volume=1,
                volume_unit="estimations/s",
            )
    records.append(
        common.build_record(
            case="UC-5",
            operation="logistics_cost_complete",
            scope="end_to_end",
            workload="parakou_cotonou_tomato",
            dataset_files=ds_all,
            cache_mode="cold",
            warmups=5,
            repetitions=30,
            measurement=m_e2e_cold,
            notes="Cache vidé avant chaque répétition ; rejeu local sans appel réseau.",
        )
    )

    # 4. Bout en bout : transfer_cost() cache chaud
    m_e2e_warm = common.measure_operation(
        lambda: log_warm.transfer_cost(origin, dest, prix_carburant=fuel, crop=crop),
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(r["total_cost_cfa"] > 0),
        volume=1,
        volume_unit="estimations/s",
    )
    records.append(
        common.build_record(
            case="UC-5",
            operation="logistics_cost_complete",
            scope="end_to_end",
            workload="parakou_cotonou_tomato",
            dataset_files=ds_all,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_e2e_warm,
            notes="Cache pré-chargé depuis logistics_cache_warm.json.",
        )
    )

    # 5. Montée en charge : 5 corridors distincts (cache froid vs cache chaud)
    corridors = params["corridors"]
    with replay_local_routing(nom_data, osrm_data):
        with tempfile.TemporaryDirectory() as tmpdir:
            cold_5 = Path(tmpdir) / "cold_5.json"

            def _reset_5() -> None:
                if cold_5.exists():
                    cold_5.unlink()

            def _cold_5() -> list[dict]:
                log = Logistics(cache_file=str(cold_5), weather=weather_stub)
                return [
                    log.transfer_cost(o, d, prix_carburant=fuel, crop=crop)
                    for o, d in corridors
                ]

            m_5_cold = common.measure_operation(
                _cold_5,
                warmups=5,
                repetitions=30,
                setup=_reset_5,
                validate=lambda r: _assert_true(len(r) == 5),
                volume=5,
                volume_unit="estimations/s",
            )
    records.append(
        common.build_record(
            case="UC-5",
            operation="logistics_5_corridors",
            scope="end_to_end",
            workload="5_benin_corridors_tomato",
            dataset_files=ds_all,
            cache_mode="cold",
            warmups=5,
            repetitions=30,
            measurement=m_5_cold,
        )
    )

    m_5_warm = common.measure_operation(
        lambda: [
            log_warm.transfer_cost(o, d, prix_carburant=fuel, crop=crop)
            for o, d in corridors
        ],
        warmups=5,
        repetitions=30,
        validate=lambda r: _assert_true(len(r) == 5),
        volume=5,
        volume_unit="estimations/s",
    )
    records.append(
        common.build_record(
            case="UC-5",
            operation="logistics_5_corridors",
            scope="end_to_end",
            workload="5_benin_corridors_tomato",
            dataset_files=ds_all,
            cache_mode="warm",
            warmups=5,
            repetitions=30,
            measurement=m_5_warm,
        )
    )

    out_file = common.save_timing_results("uc5", records)
    print(f"UC-5 terminé : {len(records)} mesures enregistrées dans {out_file}")
    return 0


def _assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Validation du résultat échouée.")


def main() -> int:
    """Point d'entrée CLI du benchmark UC-5."""
    parser = argparse.ArgumentParser(description="Benchmark UC-5 KadiPy v1.2.2")
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Exécute une seule fois le scénario nominal pour mesure RSS.",
    )
    args = parser.parse_args()
    return run_benchmarks(memory_only=args.memory_only)


if __name__ == "__main__":
    raise SystemExit(main())

