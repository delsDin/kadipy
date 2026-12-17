"""Transitional v1.2.2 configuration constants for unmigrated modules.

Isolated under ``kadi._legacy`` for clean removal before v2.0.0 (ADR-0004).
Unlike v1.2.2, importing this module performs NO filesystem creation (CC-07)
and does NOT ship the historical hardcoded HAPI fallback identifier (SEC-001).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

CACHE_DIR: Path = Path.home() / ".kadi"
CACHE_DB: Path = CACHE_DIR / "cache.db"
CACHE_DB_BACKUP: Path = CACHE_DIR / "cache_backup.db"
LOG_DIR: Path = CACHE_DIR / "logs"
LOG_FILE: Path = LOG_DIR / "kadi.log"
MODELS_DIR: Path = Path(__file__).resolve().parent.parent / "_ml" / "models"

CONFIG: dict[str, dict[str, Any]] = {
    "weather": {
        "default_location": None,
        "forecast_days_default": 7,
        "max_forecast_days": 15,
        "cache_ttl_forecast_hours": 24,
        "cache_ttl_historical_days": 365,
        "retry_attempts": 3,
        "retry_backoff_sec": 5,
        "gps_validation_bbox": {
            "min_lat": 2.5,
            "max_lat": 12.5,
            "min_lon": -1.5,
            "max_lon": 4.0,
        },
        "chirps": {
            "source_default": "both",
            "raster_cache_dir": str(Path.home() / ".kadi" / "chirps"),
            "http_timeout_sec": 30,
            "availability_lag_days_after_month_end": 15,
        },
    },
    "market": {
        "sources_priority": ["wfp-vam", "scrape-local"],
        "min_history_weeks": 52,
        "cache_ttl_prices_days": 7,
        "cache_ttl_predictions_days": 1,
        "retry_attempts": 3,
        "retry_backoff_sec": 2,
        "nominatim_delay_sec": 1.1,
        "horizon_stockage_mois_default": 3,
    },
    "logistics": {
        "c_info_xof": 5000.0,
        "gamma_route": 1.2,
        "mu_checkpoints_xof_per_km": 15.0,
        "c_qualite_loss_xof": 2500.0,
        "consommation_l_per_100km": 12.0,
        "seuil_rentabilite_pct": 10.0,
        "prix_carburant_fallback_xof": 680.0,
        "alpha_pluie": 0.25,
        "beta_pluie_qualite": 0.5,
        "days_ahead_weather": 1,
        "qualite_facteur_par_culture": {
            "maize": 5.0,
            "sorghum": 5.0,
            "millet": 5.0,
            "rice": 6.0,
            "cowpea": 7.0,
            "soybean": 7.0,
            "yam": 12.0,
            "cassava": 10.0,
            "tomato": 25.0,
            "onion": 20.0,
            "_default": 8.0,
        },
    },
    "kidas": {
        "max_file_size_mb": 100,
        "encoding_detection_sample_size": 100_000,
        "gps_validation_bbox": {
            "min_lat": -18.0,
            "max_lat": 16.0,
            "min_lon": -18.0,
            "max_lon": 4.0,
        },
    },
}

OPENMETEO_API_URL: str = os.environ.get(
    "OPENMETEO_API_URL", "https://api.open-meteo.com/v1"
)
CHIRPS_BASE_URL: str = os.environ.get(
    "CHIRPS_BASE_URL",
    "https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05",
)
WFP_VAM_API_URL: str = os.environ.get("WFP_VAM_API_URL", "https://hungermap.wfp.org")
FRANKFURTER_API_URL: str = os.environ.get(
    "FRANKFURTER_API_URL", "https://api.frankfurter.dev/v2"
)
HAPI_API_URL: str = os.environ.get("HAPI_API_URL", "https://hapi.humdata.org/api/v2")
# SEC-001 removed: no hardcoded fallback identifier.
HAPI_APP_IDENTIFIER: str = os.environ.get("HAPI_APP_IDENTIFIER", "")

EXCHANGE_RATES: dict[str, float] = {
    "USD_TO_XOF": 620.0,
    "EUR_TO_XOF": 655.957,
}
