"""Unit tests for ``kadi.weather.providers.SoilGridsProvider``.

Covers ``FR-WE-14``, ``FR-WE-15``, ``FR-WE-16``, ``FR-WE-53``, ``CC-01``,
``CC-06``, ``CC-08``, ``CC-12``, and ``ADR-0010`` (strictly zero ``geo``
dependency).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore, build_cache_key
from kadi.config import Settings
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import (
    SOILGRIDS_CLASSIFICATION_URL,
    WRB_TO_SOIL_CLASS,
    SoilGridsProvider,
)


class _RecordingSoilTransport:
    """Deterministic HTTP transport recording SoilGrids requests."""

    def __init__(self, handler: object) -> None:
        self._handler = handler
        self.calls: list[tuple[str, dict[str, str]]] = []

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
        self.calls.append((url, dict(params or {})))
        if isinstance(self._handler, Exception):
            raise self._handler
        if callable(self._handler):
            return self._handler(url, params)  # type: ignore[no-any-return]
        code, content_type, body = self._handler  # type: ignore[misc]
        return HttpResponse(
            status_code=code,
            url=url,
            headers={"Content-Type": content_type},
            content=body,
            content_type=content_type,
        )


def _json_resp(payload: object, *, status: int = 200) -> tuple[int, str, bytes]:
    return (status, "application/json", json.dumps(payload).encode("utf-8"))


@pytest.fixture
def parakou() -> Location:
    """Return validated Parakou locality."""
    return Location(lat=9.3372, lon=2.6303, name="Parakou")


@pytest.fixture
def cotonou() -> Location:
    """Return validated Cotonou locality."""
    return Location(lat=6.3654, lon=2.4183, name="Cotonou")


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("CC-08")
def test_soilgrids_validates_arguments_and_https_url(parakou: Location) -> None:
    """Invalid URLs, number_classes, location, and TTLs raise ValidationError / ConfigurationError."""
    with pytest.raises(ValidationError) as exc_url:
        SoilGridsProvider(classification_url="  ")
    assert exc_url.value.argument == "classification_url"

    for bad_n in (0, -2, True, "3"):
        with pytest.raises(ValidationError) as exc_n:
            SoilGridsProvider(number_classes=bad_n)  # type: ignore[arg-type]
        assert exc_n.value.argument == "number_classes"

    insecure = SoilGridsProvider(
        classification_url="http://rest.isric.org/soilgrids/v2.0/classification/query"
    )
    with pytest.raises(ConfigurationError) as exc_https:
        insecure.fetch_soil_class(parakou)
    assert exc_https.value.key == "url"

    provider = SoilGridsProvider()
    with pytest.raises(ValidationError) as exc_loc:
        provider.fetch_soil_class("bad-loc")  # type: ignore[arg-type]
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_ttl:
        provider.fetch_soil_class(parakou, ttl_s=-10.0)
    assert exc_ttl.value.argument == "ttl_s"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("CC-06")
@pytest.mark.parametrize(
    ("payload", "expected_soil"),
    [
        ({"wrb_class_name": "Lixisols"}, "ferruginous"),
        ({"wrb_class_name": "Haplic Lixisol"}, "ferruginous"),
        ({"wrb_class_name": "Acrisols"}, "ferruginous"),
        ({"wrb_class_name": "Ferralsols"}, "ferrallitic"),
        ({"wrb_class_name": "Plinthic Ferralsol"}, "ferrallitic"),
        ({"wrb_class_name": "Arenosols"}, "sandy"),
        ({"wrb_class_name": "Luvisols"}, "loamy"),
        ({"wrb_class_name": "Fluvisol"}, "loamy"),
        ({"wrb_class_name": "Retisols"}, "loamy"),
        (
            {
                "wrb_class_name": None,
                "wrb_class_probability": [["Arenosols", 18], ["Ferralsols", 51]],
            },
            "ferrallitic",
        ),
        (
            {"properties": {"most_probable_wrb_class": "Gleysols"}},
            "loamy",
        ),
    ],
)
def test_soilgrids_maps_wrb_variants_and_records_utc_provenance(
    tmp_path: Path,
    parakou: Location,
    payload: dict[str, object],
    expected_soil: str,
) -> None:
    """SoilGridsProvider normalizes singular, plural, qualified, and probability WRB payloads."""
    transport = _RecordingSoilTransport(_json_resp(payload))
    ts = datetime(2026, 6, 10, 14, 30, tzinfo=UTC)
    clock = lambda: ts  # noqa: E731
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "sg.db")

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(tmp_path / "sg.db", clock=clock) as cache,
    ):
        provider = SoilGridsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        soil_class, provenance = provider.fetch_soil_class(parakou)

    assert soil_class == expected_soil
    assert provenance.source == "soilgrids"
    assert provenance.simulated is False
    assert provenance.fetched_at_utc == ts
    assert len(transport.calls) == 1
    called_url, called_params = transport.calls[0]
    assert called_url == SOILGRIDS_CLASSIFICATION_URL
    assert called_params == {
        "lon": str(parakou.lon),
        "lat": str(parakou.lat),
        "number_classes": "3",
    }


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-53")
def test_wrb_table_covers_all_four_canonical_benin_soil_classes() -> None:
    """WRB_TO_SOIL_CLASS covers all four canonical English SoilClass values."""
    assert set(WRB_TO_SOIL_CLASS.values()) == {
        "ferruginous",
        "ferrallitic",
        "sandy",
        "loamy",
    }
    assert len(WRB_TO_SOIL_CLASS) == 32


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-16")
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("CC-01")
@pytest.mark.parametrize(
    "bad_handler",
    [
        _json_resp({"wrb_class_name": "UnrecognizedAlienSoil"}),
        _json_resp({"wrb_class_name": "   "}),
        _json_resp({"wrb_class_name": None, "wrb_class_probability": []}),
        _json_resp({"wrb_class_probability": [["bad_score", True], ["only_one"]]}),
        _json_resp(["not", "a", "dict"]),
        (200, "application/json", b"not-valid-json"),
        (200, "text/html", b"<html>error</html>"),
        (404, "application/json", b'{"detail":"not found"}'),
        (500, "application/json", b'{"detail":"server error"}'),
        TimeoutError("soilgrids timeout"),
    ],
)
def test_soilgrids_never_falls_back_silently_and_never_caches_errors(
    tmp_path: Path,
    parakou: Location,
    bad_handler: object,
) -> None:
    """Unmapped WRB classes, malformed responses, HTTP failures, and timeouts raise SourceUnavailableError."""
    db_path = tmp_path / "sg_err.db"
    settings = Settings(cache_dir=tmp_path, cache_db_path=db_path, http_max_retries=0)
    clock = lambda: datetime(2026, 6, 10, tzinfo=UTC)  # noqa: E731

    with (
        HttpClient(settings, transport=_RecordingSoilTransport(bad_handler)) as client,
        CacheStore(db_path, clock=clock) as cache,
    ):
        provider = SoilGridsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        with pytest.raises(SourceUnavailableError) as exc_info:
            provider.fetch_soil_class(parakou)
        assert exc_info.value.source == "soilgrids"
        assert cache.stats().total_entries == 0


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-14")
@pytest.mark.requirement("FR-WE-15")
def test_soilgrids_cache_isolation_ttl_expiration_and_corrupt_recovery(
    tmp_path: Path,
    parakou: Location,
    cotonou: Location,
) -> None:
    """SoilGridsProvider caches per exact coordinate, respects TTL, and recovers from corrupt records."""

    def _handler(url: str, params: Mapping[str, str] | None) -> HttpResponse:
        lat_val = float((params or {})["lat"])
        wrb = "Lixisols" if lat_val > 8.0 else "Ferralsols"
        return HttpResponse(
            status_code=200,
            url=url,
            headers={"Content-Type": "application/json"},
            content=json.dumps({"wrb_class_name": wrb}).encode("utf-8"),
            content_type="application/json",
        )

    transport = _RecordingSoilTransport(_handler)
    now = [datetime(2026, 6, 10, 8, 0, tzinfo=UTC)]
    clock = lambda: now[0]  # noqa: E731
    db_path = tmp_path / "sg_cache.db"
    settings = Settings(cache_dir=tmp_path, cache_db_path=db_path)

    with (
        HttpClient(settings, transport=transport) as client,
        CacheStore(db_path, clock=clock) as cache,
    ):
        provider = SoilGridsProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        soil_p, prov_p = provider.fetch_soil_class(parakou, ttl_s=60.0)
        assert soil_p == "ferruginous"
        assert len(transport.calls) == 1

        # Warm hit on Parakou -> 0 new HTTP calls.
        soil_p2, prov_p2 = provider.fetch_soil_class(parakou, ttl_s=60.0)
        assert (soil_p2, prov_p2) == (soil_p, prov_p)
        assert len(transport.calls) == 1

        # Distinct locality Cotonou is strictly isolated in cache -> 1 new HTTP call.
        soil_c, _ = provider.fetch_soil_class(cotonou, ttl_s=60.0)
        assert soil_c == "ferrallitic"
        assert len(transport.calls) == 2

        # Corrupt cache record for Parakou recovers cleanly via HTTP.
        corrupt_key = build_cache_key(
            "weather.soilgrids",
            {
                "endpoint": SOILGRIDS_CLASSIFICATION_URL,
                "lat": parakou.lat,
                "lon": parakou.lon,
                "number_classes": 3,
            },
        )
        cache.set(
            "weather.soilgrids",
            corrupt_key,
            {"soil_class": "ferrugineux_legacy_invalid"},
            schema_version="weather.soilgrids.v1",
            provenance=prov_p,
            ttl_s=60.0,
        )
        soil_rec, _ = provider.fetch_soil_class(parakou, ttl_s=60.0)
        assert soil_rec == "ferruginous"
        assert len(transport.calls) == 3

        # After TTL expiration, fetches fresh from HTTP.
        now[0] += timedelta(seconds=120)
        provider.fetch_soil_class(parakou, ttl_s=60.0)
        assert len(transport.calls) == 4
