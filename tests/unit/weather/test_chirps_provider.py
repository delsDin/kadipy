"""Unit tests for ``kadi.weather.providers.ChirpsProvider``.

Covers ``FR-WE-12``, ``FR-WE-13``, ``FR-WE-14``, ``FR-WE-15``, ``FR-WE-16``,
``CR-0003`` / ``DC-WE-05``, ``CC-01``, ``CC-06``, ``CC-08``, and ``ADR-0010``.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore, build_cache_key
from kadi.config import Settings
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import (
    CHIRPS_V3_DAILY_RNL_URL,
    ChirpsProvider,
)


def _make_geotiff_bytes(
    grid: np.ndarray,
    *,
    west: float = 0.5,
    north: float = 12.6,
    pixel_size: float = 0.05,
    nodata: float | None = -9999.0,
    crs: str | None = "EPSG:4326",
) -> bytes:
    """Create a tiny valid in-memory GeoTIFF for deterministic offline CHIRPS tests."""
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin

    arr = np.asarray(grid, dtype=np.float32)
    height, width = arr.shape
    transform = from_origin(west, north, pixel_size, pixel_size)
    with rasterio.io.MemoryFile() as memfile:
        with memfile.open(
            driver="GTiff",
            height=height,
            width=width,
            count=1,
            dtype="float32",
            crs=crs,
            transform=transform,
            nodata=nodata,
        ) as dst:
            dst.write(arr, 1)
        return bytes(memfile.read())


class _RecordingChirpsTransport:
    """Deterministic HTTP transport serving bytes or errors keyed by URL."""

    def __init__(
        self, responses: Mapping[str, bytes | tuple[int, bytes] | Exception]
    ) -> None:
        self._responses = dict(responses)
        self.calls: list[str] = []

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
        self.calls.append(url)
        item = self._responses.get(url)
        if item is None:
            return HttpResponse(
                status_code=404,
                url=url,
                headers={"Content-Type": "text/plain"},
                content=b"Not Found",
                content_type="text/plain",
            )
        if isinstance(item, Exception):
            raise item
        if isinstance(item, tuple):
            code, payload = item
            return HttpResponse(
                status_code=code,
                url=url,
                headers={"Content-Type": "image/tiff"},
                content=payload,
                content_type="image/tiff",
            )
        return HttpResponse(
            status_code=200,
            url=url,
            headers={"Content-Type": "image/tiff"},
            content=item,
            content_type="image/tiff",
        )


@pytest.fixture
def parakou() -> Location:
    """Return validated Parakou locality."""
    return Location(lat=9.3372, lon=2.6303, name="Parakou")


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-13")
@pytest.mark.requirement("CC-04")
@pytest.mark.use_case("UC-9")
def test_chirps_missing_geo_extra_raises_configuration_error_before_http(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    parakou: Location,
) -> None:
    """Missing rasterio raises ConfigurationError(key='rasterio', extra='geo') before HTTP."""
    transport = _RecordingChirpsTransport({})
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "c.db")
    monkeypatch.setitem(sys.modules, "rasterio", None)

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "c.db") as cache,
    ):
        provider = ChirpsProvider(http_client=client, cache=cache, settings=settings)
        with pytest.raises(ConfigurationError) as exc_info:
            provider.fetch_history(parakou, start="2025-06-01", end="2025-06-02")

    assert exc_info.value.key == "rasterio"
    assert exc_info.value.extra == "geo"
    assert "kadipy[geo]" in str(exc_info.value)
    assert transport.calls == []


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-12")
@pytest.mark.requirement("CC-08")
def test_chirps_validates_constructor_and_fetch_arguments(
    tmp_path: Path,
    parakou: Location,
) -> None:
    """Invalid constructor parameters, dates, TTLs, and non-HTTPS URLs fail cleanly."""
    with pytest.raises(ValidationError) as exc_url:
        ChirpsProvider(base_url="   ")
    assert exc_url.value.argument == "base_url"

    for bad_lag in (-1, True, 1.5, "21"):
        with pytest.raises(ValidationError) as exc_lag:
            ChirpsProvider(availability_lag_days=bad_lag)  # type: ignore[arg-type]
        assert exc_lag.value.argument == "availability_lag_days"

    for bad_days in (0, -5, True):
        with pytest.raises(ValidationError) as exc_max:
            ChirpsProvider(max_days_per_request=bad_days)  # type: ignore[arg-type]
        assert exc_max.value.argument == "max_days_per_request"

    for bad_bytes in (0, -1, False):
        with pytest.raises(ValidationError) as exc_b:
            ChirpsProvider(max_response_bytes=bad_bytes)  # type: ignore[arg-type]
        assert exc_b.value.argument == "max_response_bytes"

    with pytest.raises(ValidationError) as exc_clk:
        ChirpsProvider(clock="not-callable")  # type: ignore[arg-type]
    assert exc_clk.value.argument == "clock"

    provider = ChirpsProvider(base_url="http://insecure.example.com/chirps")
    with pytest.raises(ConfigurationError) as exc_https:
        provider.fetch_history(parakou, start="2025-06-01", end="2025-06-02")
    assert exc_https.value.key == "url"

    ok_provider = ChirpsProvider(max_days_per_request=2)
    with pytest.raises(ValidationError) as exc_loc:
        ok_provider.fetch_history("bad-loc", start="2025-06-01", end="2025-06-02")  # type: ignore[arg-type]
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_order:
        ok_provider.fetch_history(parakou, start="2025-06-05", end="2025-06-01")
    assert exc_order.value.argument == "start"

    with pytest.raises(ValidationError) as exc_ttl:
        ok_provider.fetch_history(
            parakou, start="2025-06-01", end="2025-06-02", ttl_s=0
        )
    assert exc_ttl.value.argument == "ttl_s"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-12")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("CC-06")
@pytest.mark.use_case("UC-2")
def test_chirps_extracts_precip_preserves_zero_vs_nan_and_excludes_unpublished(
    tmp_path: Path,
    parakou: Location,
) -> None:
    """CHIRPS v3.0 preserves dry 0.0 mm, maps NoData/negative to NaN, and excludes unpublished dates."""
    # Grid covering Benin [0.5..4.5 lon, 5.6..12.6 lat] at 0.5 deg spacing (14x8).
    tif_rain = _make_geotiff_bytes(
        np.full((14, 8), 14.25, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
    )
    tif_dry = _make_geotiff_bytes(
        np.full((14, 8), -0.0, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
    )
    tif_nodata = _make_geotiff_bytes(
        np.full((14, 8), -9999.0, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
    )
    tif_nan = _make_geotiff_bytes(
        np.full((14, 8), np.nan, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
    )

    urls = {
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.28.tif": tif_rain,
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.29.tif": tif_dry,
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.30.tif": tif_nodata,
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.12.31.tif": tif_nan,
    }
    transport = _RecordingChirpsTransport(urls)
    # Reference clock: 2026-01-22 UTC -> Dec 2025 cleared 21-day lag (Jan 1 + 21d = Jan 22),
    # while Jan 2026 is unpublished (available Feb 22).
    clock = lambda: datetime(2026, 1, 22, 10, 0, tzinfo=UTC)  # noqa: E731
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "chirps.db")

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "chirps.db", clock=clock) as cache,
    ):
        provider = ChirpsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        series = provider.fetch_history(parakou, start="2025-12-28", end="2026-01-02")

    df = series.to_dataframe()
    assert series.source == "chirps"
    assert series.start_date == date(2025, 12, 28)
    assert series.end_date == date(2026, 1, 2)
    assert series.unpublished_dates == (date(2026, 1, 1), date(2026, 1, 2))
    assert list(df.index.strftime("%Y-%m-%d")) == [
        "2025-12-28",
        "2025-12-29",
        "2025-12-30",
        "2025-12-31",
    ]
    assert df.loc["2025-12-28", "precip_mm"] == pytest.approx(14.25)
    assert df.loc["2025-12-29", "precip_mm"] == 0.0
    assert np.isnan(df.loc["2025-12-30", "precip_mm"])
    assert np.isnan(df.loc["2025-12-31", "precip_mm"])
    assert df["temp_min_c"].isna().all()
    assert df["temp_max_c"].isna().all()
    assert df["temp_mean_c"].isna().all()
    assert df["source"].tolist() == ["chirps"] * 4
    assert series.filled_temp_gap_days == 0
    assert series.missing_precip_days == 2
    assert series.simulated is False
    assert len(series.input_provenance) == 1
    assert series.input_provenance[0].source == "chirps"
    assert series.input_provenance[0].fetched_at_utc == datetime(
        2026, 1, 22, 10, 0, tzinfo=UTC
    )
    assert len(transport.calls) == 4


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-12")
def test_chirps_publication_lag_boundary_and_all_unpublished_range(
    tmp_path: Path,
    parakou: Location,
) -> None:
    """Exact lag day boundary excludes day 21, includes day 22; 100% unpublished makes 0 HTTP calls."""
    pytest.importorskip("rasterio")
    transport = _RecordingChirpsTransport({})
    # Dec 2025 becomes published on 2026-01-22 (Jan 1 + 21 days); on 2026-01-21 it is still unpublished.
    clock_before = lambda: datetime(2026, 1, 21, 22, 0, tzinfo=UTC)  # noqa: E731
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "lag.db")

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "lag.db", clock=clock_before) as cache,
    ):
        provider = ChirpsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock_before
        )
        series = provider.fetch_history(parakou, start="2025-12-30", end="2025-12-31")

    assert series.to_dataframe().empty
    assert series.unpublished_dates == (date(2025, 12, 30), date(2025, 12, 31))
    assert series.missing_precip_days == 0
    assert series.filled_temp_gap_days == 0
    assert len(series.input_provenance) == 1
    assert transport.calls == []

    # Guard max_days_per_request triggers before HTTP.
    small_provider = ChirpsProvider(
        settings=settings,
        clock=lambda: datetime(2026, 6, 1, tzinfo=UTC),
        max_days_per_request=3,
    )
    with pytest.raises(ValidationError) as exc_span:
        small_provider.fetch_history(parakou, start="2025-01-01", end="2025-01-10")
    assert exc_span.value.argument == "end"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-14")
@pytest.mark.requirement("FR-WE-15")
def test_chirps_cache_hit_partial_overlap_ttl_expiration_and_corrupt_recovery(
    tmp_path: Path,
    parakou: Location,
) -> None:
    """CHIRPS per-day cache serves hits without HTTP, reuses overlapping days, expires by TTL, and recovers."""
    tif_1 = _make_geotiff_bytes(
        np.full((14, 8), 3.5, dtype=np.float32), west=0.5, north=12.6, pixel_size=0.5
    )
    tif_2 = _make_geotiff_bytes(
        np.full((14, 8), 0.0, dtype=np.float32), west=0.5, north=12.6, pixel_size=0.5
    )
    tif_3 = _make_geotiff_bytes(
        np.full((14, 8), 9.0, dtype=np.float32), west=0.5, north=12.6, pixel_size=0.5
    )
    urls = {
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.06.01.tif": tif_1,
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.06.02.tif": tif_2,
        f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.06.03.tif": tif_3,
    }
    transport = _RecordingChirpsTransport(urls)
    now = [datetime(2026, 6, 1, 12, 0, tzinfo=UTC)]
    clock = lambda: now[0]  # noqa: E731
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "chirps_cache.db")

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "chirps_cache.db", clock=clock) as cache,
    ):
        provider = ChirpsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        # Cold fetch for 06-01..06-02 -> 2 HTTP calls.
        s1 = provider.fetch_history(
            parakou, start="2025-06-01", end="2025-06-02", ttl_s=120.0
        )
        assert len(transport.calls) == 2
        assert s1.to_dataframe()["precip_mm"].tolist() == [3.5, 0.0]

        # Warm hit for 06-01..06-02 -> 0 additional HTTP calls.
        s2 = provider.fetch_history(
            parakou, start="2025-06-01", end="2025-06-02", ttl_s=120.0
        )
        assert len(transport.calls) == 2
        assert s2 == s1

        # Partial overlap 06-02..06-03 -> only 06-03 fetched via HTTP (1 call).
        now[0] += timedelta(seconds=30)
        s3 = provider.fetch_history(
            parakou, start="2025-06-02", end="2025-06-03", ttl_s=120.0
        )
        assert len(transport.calls) == 3
        assert s3.to_dataframe()["precip_mm"].tolist() == [0.0, 9.0]
        assert len(s3.input_provenance) == 2

        # Corrupt entry for 06-01 recovers cleanly via HTTP.
        corrupt_key = build_cache_key(
            "weather.chirps.history",
            {
                "endpoint": CHIRPS_V3_DAILY_RNL_URL,
                "lat": parakou.lat,
                "lon": parakou.lon,
                "date": "2025-06-01",
            },
        )
        cache.set(
            "weather.chirps.history",
            corrupt_key,
            {"date": "2025-06-01", "precip_mm": -10.0},
            schema_version="weather.chirps.v1",
            provenance=s1.input_provenance[0],
            ttl_s=120.0,
        )
        s_recovered = provider.fetch_history(
            parakou, start="2025-06-01", end="2025-06-01", ttl_s=120.0
        )
        assert len(transport.calls) == 4
        assert s_recovered.to_dataframe()["precip_mm"].iloc[0] == pytest.approx(3.5)

        # After TTL expiration, re-fetches from HTTP.
        now[0] += timedelta(seconds=300)
        provider.fetch_history(
            parakou, start="2025-06-01", end="2025-06-01", ttl_s=120.0
        )
        assert len(transport.calls) == 5


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-16")
@pytest.mark.requirement("CC-01")
def test_chirps_rejects_http_errors_corrupt_rasters_oob_and_oversized_without_caching(
    tmp_path: Path,
    parakou: Location,
) -> None:
    """HTTP failures, corrupt GeoTIFFs, out-of-bounds rasters, non-WGS84 CRS, and oversized responses fail cleanly."""
    url = f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.06.01.tif"
    clock = lambda: datetime(2026, 6, 1, tzinfo=UTC)  # noqa: E731

    oob_tif = _make_geotiff_bytes(
        np.full((4, 4), 5.0, dtype=np.float32), west=10.0, north=20.0, pixel_size=0.5
    )
    inf_tif = _make_geotiff_bytes(
        np.full((14, 8), np.inf, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
    )
    missing_crs_tif = _make_geotiff_bytes(
        np.full((14, 8), 5.0, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
        crs=None,
    )
    # Degree-sized bounds in EPSG:3857 contain raw WGS84 (2.6303, 9.3372)
    # but exclude transformed Web Mercator meters (~292804, ~1044044),
    # proving raw WGS84 coordinates are never passed directly to dataset.index().
    projected_oob_tif = _make_geotiff_bytes(
        np.full((14, 8), 5.0, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
        crs="EPSG:3857",
    )
    untransformable_crs_tif = _make_geotiff_bytes(
        np.full((14, 8), 5.0, dtype=np.float32),
        west=0.5,
        north=12.6,
        pixel_size=0.5,
        crs=(
            'LOCAL_CS["engineering",'
            'UNIT["metre",1,AUTHORITY["EPSG","9001"]],'
            'AXIS["Easting",EAST],AXIS["Northing",NORTH]]'
        ),
    )

    bad_payloads: list[tuple[str, bytes | tuple[int, bytes] | Exception]] = [
        ("http_404", (404, b"missing")),
        ("http_503", (503, b"unavailable")),
        ("timeout", TimeoutError("timed out")),
        ("empty_body", b""),
        ("corrupt_bytes", b"not-a-geotiff-header"),
        ("out_of_bounds", oob_tif),
        ("non_finite_inf", inf_tif),
        ("missing_crs", missing_crs_tif),
        ("projected_crs_oob_degree_bounds", projected_oob_tif),
        ("untransformable_crs", untransformable_crs_tif),
    ]

    for label, payload in bad_payloads:
        db_path = tmp_path / f"err_{label}.db"
        settings = Settings(
            cache_dir=tmp_path,
            cache_db_path=db_path,
            http_max_retries=0,
        )
        transport = _RecordingChirpsTransport({url: payload})
        with (
            HttpClient(settings, transport=transport) as client,
            CacheStore(db_path, clock=clock) as cache,
        ):
            provider = ChirpsProvider(
                http_client=client, cache=cache, settings=settings, clock=clock
            )
            with pytest.raises(SourceUnavailableError) as exc_info:
                provider.fetch_history(parakou, start="2025-06-01", end="2025-06-01")
            assert exc_info.value.source == "chirps", label
            assert cache.stats().total_entries == 0, label

    # Oversized payload guard rejects response without decoding or caching.
    valid_tif = _make_geotiff_bytes(
        np.full((14, 8), 5.0, dtype=np.float32), west=0.5, north=12.6, pixel_size=0.5
    )
    db_size = tmp_path / "size_limit.db"
    settings_size = Settings(cache_dir=tmp_path, cache_db_path=db_size)
    with (
        HttpClient(
            settings_size, transport=_RecordingChirpsTransport({url: valid_tif})
        ) as client,
        CacheStore(db_size, clock=clock) as cache,
    ):
        tiny_provider = ChirpsProvider(
            http_client=client,
            cache=cache,
            settings=settings_size,
            clock=clock,
            max_response_bytes=32,
        )
        with pytest.raises(SourceUnavailableError) as exc_size:
            tiny_provider.fetch_history(parakou, start="2025-06-01", end="2025-06-01")
        assert exc_size.value.source == "chirps"
        assert cache.stats().total_entries == 0


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-12")
@pytest.mark.requirement("FR-WE-16")
@pytest.mark.requirement("CC-01")
def test_chirps_crs_validation_and_exact_pixel_transformation(
    tmp_path: Path,
    parakou: Location,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate WGS84, projected, other geographic, missing, and invalid CRS pixel reads."""
    pytest.importorskip("rasterio")
    import rasterio.warp
    from rasterio.crs import CRS

    from kadi.weather.providers import _project_location_to_dataset_crs

    url = f"{CHIRPS_V3_DAILY_RNL_URL}/2025/chirps-v3.0.2025.06.01.tif"
    clock = lambda: datetime(2026, 6, 1, tzinfo=UTC)  # noqa: E731

    def _fetch_single(tif_bytes: bytes, db_name: str) -> float:
        db_path = tmp_path / db_name
        settings = Settings(cache_dir=tmp_path, cache_db_path=db_path)
        transport = _RecordingChirpsTransport({url: tif_bytes})
        with (
            HttpClient(settings, transport=transport) as client,
            CacheStore(db_path, clock=clock) as cache,
        ):
            provider = ChirpsProvider(
                http_client=client, cache=cache, settings=settings, clock=clock
            )
            series = provider.fetch_history(
                parakou, start="2025-06-01", end="2025-06-01"
            )
        return float(series.to_dataframe()["precip_mm"].iloc[0])

    # 1. EPSG:4326 heterogeneous grid: Parakou (lon=2.6303, lat=9.3372) -> row=1, col=1.
    wgs84_grid = np.arange(16, dtype=np.float32).reshape(4, 4)
    wgs84_grid[1, 1] = 27.5
    wgs84_tif = _make_geotiff_bytes(
        wgs84_grid, west=2.5, north=9.5, pixel_size=0.1, crs="EPSG:4326"
    )
    assert _fetch_single(wgs84_tif, "crs_4326.db") == pytest.approx(27.5)

    # 2. Projected CRS (EPSG:32631 UTM 31N): Parakou transforms to (~459402.86, ~1032153.66)
    # -> row=1, col=1 in grid west=458000, north=1034000, pixel_size=1000.
    utm_grid = np.arange(16, dtype=np.float32).reshape(4, 4)
    utm_grid[1, 1] = 41.25
    utm_tif = _make_geotiff_bytes(
        utm_grid, west=458000.0, north=1034000.0, pixel_size=1000.0, crs="EPSG:32631"
    )
    assert _fetch_single(utm_tif, "crs_32631.db") == pytest.approx(41.25)

    # 3. Other geographic CRS (EPSG:4269 NAD83): must explicitly invoke rasterio.warp.transform
    # and read the transformed pixel from a heterogeneous grid.
    real_transform = rasterio.warp.transform
    transform_calls: list[tuple[CRS, CRS]] = []

    def _spying_transform(
        src_crs: CRS, dst_crs: CRS, xs: list[float], ys: list[float]
    ) -> tuple[list[float], list[float]]:
        transform_calls.append((src_crs, dst_crs))
        return real_transform(src_crs, dst_crs, xs, ys)

    nad83_grid = np.arange(16, dtype=np.float32).reshape(4, 4)
    nad83_grid[1, 1] = 19.75
    nad83_tif = _make_geotiff_bytes(
        nad83_grid, west=2.5, north=9.5, pixel_size=0.1, crs="EPSG:4269"
    )
    monkeypatch.setattr(rasterio.warp, "transform", _spying_transform)
    assert _fetch_single(nad83_tif, "crs_4269.db") == pytest.approx(19.75)
    assert len(transform_calls) == 1
    assert transform_calls[0][1].to_epsg() == 4269
    monkeypatch.setattr(rasterio.warp, "transform", real_transform)

    # 4. Geographic CRS with distinct prime meridian / units (EPSG:4807 NTF Paris):
    # Parakou WGS84 (2.6303, 9.3372) transforms to (~0.326162, ~10.372337) -> row=3, col=0,
    # whereas raw WGS84 would erroneously hit row=5, col=5 (trap value 99.0).
    ntf_grid = np.full((6, 6), 5.0, dtype=np.float32)
    ntf_grid[3, 0] = 18.5
    ntf_grid[5, 5] = 99.0
    ntf_tif = _make_geotiff_bytes(
        ntf_grid, west=0.0, north=12.0, pixel_size=0.5, crs="EPSG:4807"
    )
    assert _fetch_single(ntf_tif, "crs_4807.db") == pytest.approx(18.5)

    # 5. Non-finite transformation output, unexpected shape, and empty/invalid CRS fail cleanly.
    with pytest.raises(SourceUnavailableError) as exc_empty:
        _project_location_to_dataset_crs(CRS(), loc=parakou)
    assert exc_empty.value.source == "chirps"

    with pytest.raises(SourceUnavailableError) as exc_none:
        _project_location_to_dataset_crs(None, loc=parakou)
    assert exc_none.value.source == "chirps"

    monkeypatch.setattr(
        rasterio.warp,
        "transform",
        lambda _src, _dst, _xs, _ys: ([float("inf")], [10.0]),
    )
    with pytest.raises(SourceUnavailableError) as exc_inf:
        _fetch_single(utm_tif, "crs_nonfinite.db")
    assert exc_inf.value.source == "chirps"

    monkeypatch.setattr(
        rasterio.warp,
        "transform",
        lambda _src, _dst, _xs, _ys: ([], []),
    )
    with pytest.raises(SourceUnavailableError) as exc_shape:
        _project_location_to_dataset_crs(CRS.from_epsg(32631), loc=parakou)
    assert exc_shape.value.source == "chirps"
