"""Offline mocked-transport integration tests for CHIRPS v3.0, SoilGrids, and merged history.

Intentionally omits ``@pytest.mark.integration`` so these deterministic offline
transport tests run in the default blocking CI suite (``FR-WE-12``, ``FR-WE-13``,
``FR-WE-14``, ``FR-WE-23``, ``FR-WE-53``, ``CC-01``, ``CC-10``).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import SourceUnavailableError, ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import (
    CHIRPS_V3_DAILY_RNL_URL,
    OPEN_METEO_ARCHIVE_URL,
    SOILGRIDS_CLASSIFICATION_URL,
    ChirpsProvider,
    OpenMeteoProvider,
    SoilGridsProvider,
    fetch_merged_history,
)


def _geotiff_bytes(value: float) -> bytes:
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin

    arr = np.full((14, 8), value, dtype=np.float32)
    with rasterio.io.MemoryFile() as memfile:
        with memfile.open(
            driver="GTiff",
            height=14,
            width=8,
            count=1,
            dtype="float32",
            crs="EPSG:4326",
            transform=from_origin(0.5, 12.6, 0.5, 0.5),
            nodata=-9999.0,
        ) as dst:
            dst.write(arr, 1)
        return bytes(memfile.read())


class _MultiSourceTransport:
    """Mock transport serving CHIRPS v3.0, Open-Meteo Archive, and SoilGrids endpoints."""

    def __init__(
        self,
        *,
        chirps_by_url: Mapping[str, bytes],
        open_meteo_payload: dict[str, object],
        soilgrids_responses: list[HttpResponse] | None = None,
        fail_chirps: bool = False,
    ) -> None:
        self._chirps = dict(chirps_by_url)
        self._open_meteo = open_meteo_payload
        self._soil_queue = list(soilgrids_responses or [])
        self._fail_chirps = fail_chirps
        self.requested_urls: list[str] = []

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float = 30.0,
        allow_redirects: bool = False,
    ) -> HttpResponse:
        self.requested_urls.append(url)
        if url.startswith(CHIRPS_V3_DAILY_RNL_URL):
            if self._fail_chirps:
                return HttpResponse(
                    status_code=503,
                    url=url,
                    headers={"Content-Type": "text/plain"},
                    content=b"CHIRPS unavailable",
                    content_type="text/plain",
                )
            body = self._chirps[url]
            return HttpResponse(
                status_code=200,
                url=url,
                headers={"Content-Type": "image/tiff"},
                content=body,
                content_type="image/tiff",
            )
        if url.startswith(OPEN_METEO_ARCHIVE_URL):
            return HttpResponse(
                status_code=200,
                url=url,
                headers={"Content-Type": "application/json"},
                content=json.dumps(self._open_meteo).encode("utf-8"),
                content_type="application/json",
            )
        if url.startswith(SOILGRIDS_CLASSIFICATION_URL):
            return self._soil_queue.pop(0)
        raise AssertionError(f"Unexpected URL: {url}")


@pytest.mark.requirement("FR-WE-12")
@pytest.mark.requirement("FR-WE-23")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("CC-06")
@pytest.mark.use_case("UC-2")
def test_fetch_merged_history_chirps_and_open_meteo_pipeline(tmp_path: Path) -> None:
    """Explicit CHIRPS + Open-Meteo merge prioritizes CHIRPS, tags source/day, preserves NaN and unpublished dates."""
    parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")
    # Dec 29 = 18.0 (CHIRPS), Dec 30 = -9999 NoData -> NaN (falls back to Open-Meteo NaN),
    # Dec 31 = 0.0 (CHIRPS dry day), Jan 01..02 unpublished in CHIRPS -> Open-Meteo fills precip.
    chirps_map = {
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.29.tif": _geotiff_bytes(
            18.0
        ),
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.30.tif": _geotiff_bytes(
            -9999.0
        ),
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.31.tif": _geotiff_bytes(
            0.0
        ),
    }
    open_meteo_payload: dict[str, object] = {
        "daily": {
            "time": [
                "2025-12-29",
                "2025-12-30",
                "2025-12-31",
                "2026-01-01",
                "2026-01-02",
            ],
            "temperature_2m_min": [21.0, None, 23.0, 22.0, 22.5],
            "temperature_2m_max": [33.0, None, 35.0, 34.0, 34.5],
            "precipitation_sum": [11.0, None, 4.0, 6.5, 0.0],
        }
    }
    transport = _MultiSourceTransport(
        chirps_by_url=chirps_map, open_meteo_payload=open_meteo_payload
    )
    clock = lambda: datetime(2026, 1, 22, 9, 0, tzinfo=UTC)  # noqa: E731
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "merged.db")

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "merged.db", clock=clock) as cache,
    ):
        chirps = ChirpsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        open_meteo = OpenMeteoProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        merged = fetch_merged_history(
            parakou,
            start="2025-12-29",
            end="2026-01-02",
            primary_provider=chirps,
            secondary_provider=open_meteo,
        )

    df = merged.to_dataframe()
    assert merged.source == "merged"
    assert merged.unpublished_dates == (date(2026, 1, 1), date(2026, 1, 2))
    assert df.loc["2025-12-29", "precip_mm"] == pytest.approx(18.0)
    assert np.isnan(df.loc["2025-12-30", "precip_mm"])
    assert df.loc["2025-12-31", "precip_mm"] == 0.0
    assert df.loc["2026-01-01", "precip_mm"] == pytest.approx(6.5)
    assert df.loc["2026-01-02", "precip_mm"] == 0.0
    assert df["source"].tolist() == [
        "chirps",
        "open-meteo",
        "chirps",
        "open-meteo",
        "open-meteo",
    ]
    assert df.loc["2025-12-30", "temp_min_c"] == pytest.approx(22.0)
    assert df.loc["2025-12-30", "temp_max_c"] == pytest.approx(34.0)
    assert merged.filled_temp_gap_days == 1
    assert merged.missing_precip_days == 1
    assert merged.simulated is False
    assert [p.source for p in merged.input_provenance] == ["chirps", "open-meteo"]


@pytest.mark.requirement("FR-WE-23")
@pytest.mark.requirement("CC-01")
def test_fetch_merged_history_propagates_errors_and_validates_inputs(
    tmp_path: Path,
) -> None:
    """fetch_merged_history never falls back silently on CHIRPS failure and validates arguments."""
    pytest.importorskip("rasterio")
    parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")
    transport = _MultiSourceTransport(
        chirps_by_url={},
        open_meteo_payload={"daily": {"time": []}},
        fail_chirps=True,
    )
    clock = lambda: datetime(2026, 6, 1, tzinfo=UTC)  # noqa: E731
    settings = Settings(
        cache_dir=tmp_path, cache_db_path=tmp_path / "fail.db", http_max_retries=0
    )

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "fail.db", clock=clock) as cache,
    ):
        chirps = ChirpsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        open_meteo = OpenMeteoProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        with pytest.raises(SourceUnavailableError) as exc_fail:
            fetch_merged_history(
                parakou,
                start="2025-06-01",
                end="2025-06-01",
                primary_provider=chirps,
                secondary_provider=open_meteo,
            )
        assert exc_fail.value.source == "chirps"

        with pytest.raises(ValidationError) as exc_order:
            fetch_merged_history(
                parakou,
                start="2025-06-05",
                end="2025-06-01",
                primary_provider=chirps,
                secondary_provider=open_meteo,
            )
        assert exc_order.value.argument == "start"

        with pytest.raises(ValidationError) as exc_p1:
            fetch_merged_history(
                parakou,
                start="2025-06-01",
                end="2025-06-02",
                primary_provider="bad",  # type: ignore[arg-type]
                secondary_provider=open_meteo,
            )
        assert exc_p1.value.argument == "primary_provider"

        with pytest.raises(ValidationError) as exc_p2:
            fetch_merged_history(
                parakou,
                start="2025-06-01",
                end="2025-06-02",
                primary_provider=chirps,
                secondary_provider="bad",  # type: ignore[arg-type]
            )
        assert exc_p2.value.argument == "secondary_provider"


@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("CC-10")
def test_soilgrids_transport_retry_recovery_and_cache_reuse(tmp_path: Path) -> None:
    """SoilGridsProvider recovers from transient HTTP 503 via HttpClient backoff and caches result."""
    cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    responses = [
        HttpResponse(
            status_code=503,
            url=SOILGRIDS_CLASSIFICATION_URL,
            headers={"Content-Type": "text/plain"},
            content=b"busy",
            content_type="text/plain",
        ),
        HttpResponse(
            status_code=200,
            url=SOILGRIDS_CLASSIFICATION_URL,
            headers={"Content-Type": "application/json"},
            content=json.dumps({"wrb_class_name": "Ferralsols"}).encode("utf-8"),
            content_type="application/json",
        ),
    ]
    transport = _MultiSourceTransport(
        chirps_by_url={},
        open_meteo_payload={},
        soilgrids_responses=responses,
    )
    sleeps: list[float] = []
    clock = lambda: datetime(2026, 6, 10, 12, 0, tzinfo=UTC)  # noqa: E731
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "sg_retry.db",
        http_max_retries=2,
        http_backoff_base_s=0.5,
    )

    with (
        HttpClient(settings, transport=transport, sleep=sleeps.append) as client,
        CacheStore(tmp_path / "sg_retry.db", clock=clock) as cache,
    ):
        provider = SoilGridsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        soil1, prov1 = provider.fetch_soil_class(cotonou)
        soil2, prov2 = provider.fetch_soil_class(cotonou)

    assert soil1 == "ferrallitic"
    assert (soil2, prov2) == (soil1, prov1)
    assert len(transport.requested_urls) == 2
    assert sleeps == [0.5]
