"""Transitional v1.2.2 SQLite cache helpers for unmigrated modules.

Isolated under ``kadi._legacy`` for clean removal before v2.0.0 (ADR-0004).
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from kadi._legacy.config import CACHE_DB
from kadi.exceptions import CacheError

logger = logging.getLogger("kadi")


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a legacy SQLite connection with ``sqlite3.Row`` factory."""
    target = CACHE_DB if db_path is None else db_path
    try:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target)
        conn.row_factory = sqlite3.Row
        return conn
    except (OSError, sqlite3.Error) as exc:
        logger.error("Legacy SQLite connection error: %s", exc)
        raise CacheError(f"Impossible de se connecter au cache : {exc}") from exc


def init_db(db_path: Path | None = None) -> None:
    """Initialize legacy v1.2.2 SQLite tables."""
    try:
        with get_connection(db_path=db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS weather_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    location_id TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    date TEXT NOT NULL,
                    hour INTEGER,
                    temperature_min REAL,
                    temperature_max REAL,
                    temperature_avg REAL,
                    humidity REAL,
                    precipitation REAL,
                    wind_speed REAL,
                    wind_direction INTEGER,
                    solar_radiation REAL,
                    data_type TEXT,
                    data_source TEXT,
                    confidence REAL,
                    fetched_at TIMESTAMP,
                    UNIQUE(location_id, date, hour)
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_location_date "
                "ON weather_data (location_id, date);"
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS market_prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    crop_code TEXT NOT NULL,
                    crop_name_local TEXT,
                    market_code TEXT NOT NULL,
                    market_name TEXT,
                    latitude REAL,
                    longitude REAL,
                    date TEXT NOT NULL,
                    week_start DATE,
                    price_xof REAL NOT NULL,
                    price_original REAL,
                    price_unit_original TEXT,
                    price_usd REAL,
                    data_source TEXT,
                    confidence REAL,
                    freshness_days INTEGER,
                    fetched_at TIMESTAMP,
                    UNIQUE(crop_code, market_code, date, data_source)
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_crop_market_date "
                "ON market_prices (crop_code, market_code, date);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_freshness "
                "ON market_prices (data_source, fetched_at);"
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS data_imports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    import_id TEXT NOT NULL UNIQUE,
                    filename TEXT NOT NULL,
                    filepath TEXT,
                    file_size INTEGER,
                    file_hash TEXT,
                    detected_encoding TEXT,
                    detected_delimiter TEXT,
                    columns_raw TEXT,
                    columns_normalized TEXT,
                    data_quality_score REAL,
                    row_count INTEGER,
                    first_row_sample TEXT,
                    warnings TEXT,
                    import_timestamp TIMESTAMP
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_import_timestamp "
                "ON data_imports (import_timestamp);"
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS cache_metadata (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_name TEXT NOT NULL,
                    table_name TEXT NOT NULL,
                    data_source TEXT,
                    last_fetch TIMESTAMP,
                    last_success TIMESTAMP,
                    last_update TIMESTAMP,
                    record_count INTEGER,
                    cache_size_mb REAL,
                    sync_needed BOOLEAN DEFAULT 0,
                    sync_last_attempt TIMESTAMP,
                    config_json TEXT,
                    UNIQUE(module_name, data_source)
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_last_fetch "
                "ON cache_metadata (last_fetch);"
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS price_predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    crop_code TEXT NOT NULL,
                    market_code TEXT NOT NULL,
                    prediction_date DATE NOT NULL,
                    target_date DATE NOT NULL,
                    days_ahead INTEGER,
                    predicted_price_xof REAL,
                    predicted_price_low REAL,
                    predicted_price_high REAL,
                    confidence REAL,
                    model_version TEXT,
                    model_type TEXT,
                    training_points INTEGER,
                    UNIQUE(crop_code, market_code, prediction_date, target_date)
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_crop_market_target "
                "ON price_predictions (crop_code, market_code, target_date);"
            )
            conn.commit()
    except sqlite3.Error as exc:
        logger.error("Legacy SQLite init_db error: %s", exc)
        raise CacheError(f"Failed to initialize legacy cache tables: {exc}") from exc
