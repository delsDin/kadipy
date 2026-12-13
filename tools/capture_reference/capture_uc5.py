"""Capture de référence P0.3 pour UC-5 (Coût logistique) sur KadiPy v1.2.2."""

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
    """Adaptateur météo local basé sur le snapshot Open-Meteo figé."""

    def __init__(self, forecast_json: dict) -> None:
        probs = forecast_json.get("daily", {}).get("precipitation_probability_max", [0])
        tomorrow_prob = float(probs[1] if len(probs) > 1 else probs[0]) / 100.0
        self._tomorrow_prob = max(0.0, min(1.0, tomorrow_prob))

    def rain_prob(self, days: int = 1) -> dict:
        """Retourne la probabilité de pluie demain depuis la fixture locale."""
        return {"tomorrow": self._tomorrow_prob, "days": days}


class _FakeHTTPResponse:
    """Réponse HTTP locale pour rejouer Nominatim et OSRM sans réseau."""

    def __init__(self, payload) -> None:
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


@contextmanager
def replay_local_routing(nominatim_data: dict, osrm_parakou_cotonou: dict):
    """Intercepte requests.get et le rate-limit Nominatim pour rejeu local."""

    def _fake_get(url: str, params=None, headers=None, timeout=None):
        if "nominatim.openstreetmap.org" in url:
            city = (params or {}).get("q", "").split(",")[0].strip().lower()
            return _FakeHTTPResponse(nominatim_data.get(city, []))
        if "router.project-osrm.org" in url:
            return _FakeHTTPResponse(osrm_parakou_cotonou)
        raise RuntimeError(f"Appel réseau inattendu bloqué : {url}")

    with (
        patch("kadi.market.logistics.requests.get", side_effect=_fake_get),
        patch("kadi.market.logistics._respect_nominatim_rate_limit", return_value=None),
    ):
        yield


def capture(output_dir: Path | None = None) -> int:
    """Exécute le scénario nominal UC-5 sur v1.2.2 et capture ses sorties."""
    env_info = common.verify_baseline_import()
    p_nom, e_nom = common.get_dataset_file("uc5/nominatim_benin_cities_raw.json")
    p_osrm, e_osrm = common.get_dataset_file("uc5/osrm_parakou_cotonou_raw.json")
    p_fc, e_fc = common.get_dataset_file("uc5/open_meteo_forecast_parakou_raw.json")
    p_params, e_params = common.get_dataset_file("uc5/logistics_params.json")

    nom_data = json.loads(p_nom.read_text(encoding="utf-8"))
    osrm_data = json.loads(p_osrm.read_text(encoding="utf-8"))
    fc_data = json.loads(p_fc.read_text(encoding="utf-8"))
    params = json.loads(p_params.read_text(encoding="utf-8"))

    out_dir = output_dir if output_dir is not None else (common.OUTPUTS_ROOT / "uc5")
    out_dir.mkdir(parents=True, exist_ok=True)

    from kadi.market import Logistics

    with common.capture_diagnostics() as (warns, log_stream):
        with replay_local_routing(nom_data, osrm_data):
            with tempfile.TemporaryDirectory() as tmpdir:
                weather_stub = LocalWeatherStub(fc_data)
                log = Logistics(
                    cache_file=str(Path(tmpdir) / "uc5_cold_cache.json"),
                    weather=weather_stub,
                )
                distance_km = log.distance(params["origin"], params["destination"])
                cost_with_weather = log.transfer_cost(
                    params["origin"],
                    params["destination"],
                    prix_carburant=params["fuel_price_xof_per_liter"],
                    crop=params["crop"],
                )
                log_no_weather = Logistics(
                    cache_file=str(Path(tmpdir) / "uc5_cold_cache.json"),
                    weather=None,
                )
                cost_without_weather = log_no_weather.transfer_cost(
                    params["origin"],
                    params["destination"],
                    prix_carburant=params["fuel_price_xof_per_liter"],
                    crop=params["crop"],
                )

    result = {
        "case_id": "UC-5",
        "status": "captured",
        "origin": params["origin"],
        "destination": params["destination"],
        "crop": params["crop"],
        "distance_km": distance_km,
        "transfer_cost_with_weather": cost_with_weather,
        "transfer_cost_without_weather": cost_without_weather,
        "not_available_in_v1.2.2": [
            "Protocol RainForecast strict (FR-MA-62)",
            "provenance structurée par composante de coût",
        ],
    }

    common.write_capture_outputs(
        uc_slug="uc5",
        case_id="UC-5",
        env_info=env_info,
        parameters=params,
        input_files=[
            {"path": e_nom["path"], "sha256": e_nom["sha256"]},
            {"path": e_osrm["path"], "sha256": e_osrm["sha256"]},
            {"path": e_fc["path"], "sha256": e_fc["sha256"]},
            {"path": e_params["path"], "sha256": e_params["sha256"]},
        ],
        result_payload=result,
        extra_outputs=[],
        log_text=log_stream.getvalue(),
        captured_warnings=warns,
        random_seed=None,
        output_dir=out_dir,
    )
    print(f"UC-5 capturé dans {out_dir}")
    return 0


def main() -> int:
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(description="Capture de référence UC-5 (v1.2.2)")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    return capture(output_dir=args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())

