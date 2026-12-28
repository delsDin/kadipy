"""Unit tests for ``kadi.weather.location`` and ``Weather`` T2 initialization.

Covers ``FR-WE-01``, ``FR-WE-02``, ``FR-WE-03``, ``FR-WE-04``, ``FR-WE-70``,
``ADR-0004``, ``ADR-0010``, ``CR-0001`` (``DC-WE-01``), ``CR-0002`` (``DC-WE-02``),
and independent scientific/geometric oracles ``OR-WE-01`` and ``OR-WE-02``.
"""

from __future__ import annotations

import dataclasses
import importlib
import json
import math
import random
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

import kadi
import kadi.weather
import kadi.weather.session
from kadi.config import Settings
from kadi.errors import ValidationError
from kadi.weather import (
    AgroclimaticZone,
    ForecastProvider,
    Location,
    RainfallRegime,
    SoilClass,
    SoilProvider,
    Weather,
    WeatherProvider,
    WeatherSourceName,
)
from kadi.weather._benin_boundary import (
    BENIN_ADM0_BBOX,
    BENIN_ADM0_HOLES,
    BENIN_ADM0_RINGS,
    BENIN_ADM0_Y_STRIPS,
    CRS,
    DATASET_URL,
    LICENSE,
    LICENSE_URL,
    SOURCE,
    SOURCE_FILE,
    SOURCE_SHA256,
    UPDATED,
    VALID_FROM,
    VERSION,
    VERTEX_COUNT,
)
from kadi.weather.location import (
    _classify_point_in_ring,
    _is_within_benin_adm0,
    _point_on_segment,
    _polygon_covers_point,
)

# 37 reference coordinates from OR-WE-01 (21 Benin interior/border + 16 foreign/exterior).
BENIN_INTERIOR_AND_BORDER_POINTS: tuple[tuple[str, float, float], ...] = (
    ("Cotonou", 6.3654, 2.4183),
    ("Porto-Novo", 6.4969, 2.6289),
    ("Grand-Popo", 6.2804, 1.8225),
    ("Hillacondji", 6.245, 1.640),
    ("Krake", 6.377, 2.700),
    ("Abomey", 7.1829, 1.9912),
    ("Bohicon", 7.1783, 2.0667),
    ("Dassa-Zoume", 7.7500, 2.1833),
    ("Savalou", 7.9281, 1.9756),
    ("Save", 8.0342, 2.4866),
    ("Parakou", 9.3372, 2.6303),
    ("Djougou", 9.7085, 1.6660),
    ("Natitingou", 10.3042, 1.3796),
    ("Nikki", 9.9401, 3.2108),
    ("Kandi", 11.1342, 2.9386),
    ("Banikoara", 11.2985, 2.4386),
    ("Tanguieta", 10.6212, 1.2665),
    ("Porga", 11.045, 0.967),
    ("Malanville", 11.8682, 3.3833),
    ("Karimama", 12.0667, 3.1833),
    ("Segbana", 10.9287, 3.6944),
)

EXTERIOR_FOREIGN_POINTS: tuple[tuple[str, float, float], ...] = (
    ("Paris", 48.8566, 2.3522),
    ("Lome", 6.1319, 1.2228),
    ("Aneho", 6.2300, 1.5920),
    ("Atakpame", 7.5333, 1.1333),
    ("Sokode", 8.9833, 1.1333),
    ("Kara", 9.5511, 1.1861),
    ("Badagry", 6.4150, 2.8813),
    ("Lagos", 6.5244, 3.3792),
    ("Abeokuta", 7.1475, 3.3619),
    ("Gaya", 11.8844, 3.4492),
    ("Diapaga", 12.0731, 1.7884),
    ("GulfOfGuinea", 6.0000, 2.0000),
    ("SwappedCotonou", 2.4183, 6.3654),
    ("NorthOfBenin", 12.5000, 2.0000),
    ("WestOfBenin", 8.0000, 0.5000),
    ("EastOfBenin", 8.0000, 4.0000),
)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-01")
@pytest.mark.use_case("UC-2")
@pytest.mark.parametrize(
    ("bad_lat", "bad_lon", "expected_arg"),
    [
        (True, 2.0, "lat"),
        (False, 2.0, "lat"),
        (9.0, True, "lon"),
        (9.0, False, "lon"),
        ("9.0", 2.0, "lat"),
        (9.0, "2.0", "lon"),
        (None, 2.0, "lat"),
        (9.0, None, "lon"),
        (complex(9.0, 0.0), 2.0, "lat"),
        (float("nan"), 2.0, "lat"),
        (9.0, float("nan"), "lon"),
        (float("inf"), 2.0, "lat"),
        (float("-inf"), 2.0, "lat"),
        (9.0, float("inf"), "lon"),
        (9.0, float("-inf"), "lon"),
        (-90.0001, 2.0, "lat"),
        (90.0001, 2.0, "lat"),
        (9.0, -180.0001, "lon"),
        (9.0, 180.0001, "lon"),
    ],
)
def test_location_rejects_invalid_types_non_finite_and_wgs84_bounds(
    bad_lat: object, bad_lon: object, expected_arg: str
) -> None:
    """Invalid types, bools, NaN/inf, and out-of-range WGS84 values raise ValidationError."""
    with pytest.raises(ValidationError) as exc_info:
        Location(lat=bad_lat, lon=bad_lon)  # type: ignore[arg-type]
    assert exc_info.value.argument == expected_arg


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-01")
def test_location_normalizes_int_coordinates_and_validates_name() -> None:
    """Integer WGS84 coordinates convert to float and non-string names raise ValidationError."""
    loc = Location(lat=9, lon=2)
    assert isinstance(loc.lat, float)
    assert isinstance(loc.lon, float)
    assert loc.lat == 9.0
    assert loc.lon == 2.0
    assert loc.name is None

    with pytest.raises(ValidationError) as exc_info:
        Location(lat=9.0, lon=2.0, name=123)  # type: ignore[arg-type]
    assert exc_info.value.argument == "name"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
@pytest.mark.use_case("UC-2")
@pytest.mark.parametrize(("name", "lat", "lon"), BENIN_INTERIOR_AND_BORDER_POINTS)
def test_location_accepts_benin_interior_and_border_localities(
    name: str, lat: float, lon: float
) -> None:
    """All 21 Benin interior and border reference localities are accepted (OR-WE-01)."""
    loc = Location(lat=lat, lon=lon, name=name)
    assert loc.name == name
    assert loc.lat == lat
    assert loc.lon == lon


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
@pytest.mark.use_case("UC-2")
@pytest.mark.parametrize(("name", "lat", "lon"), EXTERIOR_FOREIGN_POINTS)
def test_location_rejects_foreign_and_exterior_coordinates(
    name: str, lat: float, lon: float
) -> None:
    """All 16 foreign, coastal, and swapped exterior points raise ValidationError (OR-WE-01)."""
    with pytest.raises(ValidationError) as exc_info:
        Location(lat=lat, lon=lon, name=name)
    err = exc_info.value
    assert err.argument in ("lat", "lon")
    assert "Benin national boundary" in str(err)
    assert "WGS84" in str(err)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_location_covers_exact_vertices_and_edge_midpoints() -> None:
    """Exact ADM0 vertices and edge midpoints satisfy covers=True semantics (OR-WE-01)."""
    ring = BENIN_ADM0_RINGS[0]
    step = max(1, len(ring) // 250)
    for idx in range(0, len(ring) - 1, step):
        lon_a, lat_a = ring[idx]
        lon_b, lat_b = ring[idx + 1]
        loc_vertex = Location(lat=lat_a, lon=lon_a)
        assert loc_vertex.lat == lat_a
        mid_lon = (lon_a + lon_b) / 2.0
        mid_lat = (lat_a + lat_b) / 2.0
        loc_mid = Location(lat=mid_lat, lon=mid_lon)
        assert math.isclose(loc_mid.lat, mid_lat)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_polygon_covers_handles_holes_and_degenerate_segments() -> None:
    """Pure-Python covers predicate handles holes and degenerate zero-length edges."""
    square = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0))
    hole = ((3.0, 3.0), (7.0, 3.0), (7.0, 7.0), (3.0, 7.0), (3.0, 3.0))

    assert _polygon_covers_point(1.0, 1.0, square, (hole,)) is True
    assert _polygon_covers_point(0.0, 5.0, square, (hole,)) is True
    assert _polygon_covers_point(3.0, 5.0, square, (hole,)) is True
    assert _polygon_covers_point(5.0, 5.0, square, (hole,)) is False
    assert _polygon_covers_point(12.0, 5.0, square, (hole,)) is False

    assert _point_on_segment(1.0, 1.0, 1.0, 1.0, 1.0, 1.0) is True
    assert _point_on_segment(1.0, 2.0, 1.0, 1.0, 1.0, 1.0) is False


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_location_boundary_metadata_and_provenance() -> None:
    """Compiled _benin_boundary module carries full UN SALB / HDX provenance and CC BY 3.0 IGO."""
    assert "UN SALB" in SOURCE
    assert "cod-ab-ben" in DATASET_URL
    assert SOURCE_FILE == "ben_admin0.geojson"
    assert VERSION == 1
    assert VALID_FROM == "2023-06-01"
    assert UPDATED == "2026-12-18"
    assert LICENSE == "CC BY 3.0 IGO"
    assert "creativecommons.org/licenses/by/3.0/igo" in LICENSE_URL
    assert CRS == "urn:ogc:def:crs:OGC:1.3:CRS84"
    assert len(SOURCE_SHA256) == 64
    assert (
        SOURCE_SHA256
        == "8c7e47764931a170e10803566e68ccf371a25926a01801f361201533bec3c566"
    )
    assert VERTEX_COUNT == 8864
    assert len(BENIN_ADM0_RINGS) == 1
    assert len(BENIN_ADM0_HOLES) == 1
    assert BENIN_ADM0_HOLES[0] == ()
    min_lon, min_lat, max_lon, max_lat = BENIN_ADM0_BBOX
    assert 0.7 < min_lon < max_lon < 3.9
    assert 6.2 < min_lat < max_lat < 12.5


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_benin_boundary_parity_with_shapely_when_available() -> None:
    """Pure-Python covers predicate has zero divergence against shapely.covers() (OR-WE-01)."""
    shapely_geom = pytest.importorskip("shapely.geometry")
    polygon = shapely_geom.Polygon(BENIN_ADM0_RINGS[0])

    for name, lat, lon in BENIN_INTERIOR_AND_BORDER_POINTS:
        assert _is_within_benin_adm0(lon, lat) is True, name
        assert polygon.covers(shapely_geom.Point(lon, lat)) is True, name

    for name, lat, lon in EXTERIOR_FOREIGN_POINTS:
        assert _is_within_benin_adm0(lon, lat) is False, name
        assert polygon.covers(shapely_geom.Point(lon, lat)) is False, name

    rng = random.Random(20261227)
    min_lon, min_lat, max_lon, max_lat = BENIN_ADM0_BBOX
    assert len(BENIN_ADM0_Y_STRIPS) == len(BENIN_ADM0_RINGS)
    assert len(BENIN_ADM0_Y_STRIPS[0]) == 256
    for _ in range(200):
        lon = rng.uniform(min_lon - 0.1, max_lon + 0.1)
        lat = rng.uniform(min_lat - 0.1, max_lat + 0.1)
        indexed = _is_within_benin_adm0(lon, lat)
        assert indexed == bool(polygon.covers(shapely_geom.Point(lon, lat)))
        if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
            full_scan = _classify_point_in_ring(lon, lat, BENIN_ADM0_RINGS[0]) > 0
            assert indexed == full_scan


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-03")
@pytest.mark.use_case("UC-2")
@pytest.mark.parametrize(
    ("lat", "lon", "expected_zone", "expected_regime"),
    [
        (6.3654, 2.4183, "south", "bimodal"),
        (7.4999, 2.1, "south", "bimodal"),
        (7.5, 2.1, "centre", "transitional"),
        (7.5001, 2.1, "centre", "transitional"),
        (7.75, 2.1833, "centre", "transitional"),
        (8.9999, 2.1, "centre", "transitional"),
        (9.0, 2.1, "north", "unimodal"),
        (9.0001, 2.1, "north", "unimodal"),
        (9.3372, 2.6303, "north", "unimodal"),
        (11.8682, 3.3833, "north", "unimodal"),
    ],
)
def test_location_static_zoning_and_regime_thresholds(
    lat: float,
    lon: float,
    expected_zone: AgroclimaticZone,
    expected_regime: RainfallRegime,
) -> None:
    """Static latitude thresholds 7.5 and 9.0 classify zone and regime accurately (OR-WE-02)."""
    loc = Location(lat=lat, lon=lon)
    assert loc.zone == expected_zone
    assert loc.regime == expected_regime


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-03")
def test_location_zoning_is_independent_of_longitude() -> None:
    """Different longitudes at the same latitude inside Benin yield identical zone and regime."""
    west_centre = Location(lat=8.2, lon=1.7)
    east_centre = Location(lat=8.2, lon=2.6)
    assert (west_centre.zone, west_centre.regime) == ("centre", "transitional")
    assert (east_centre.zone, east_centre.regime) == ("centre", "transitional")


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-04")
def test_location_is_frozen_and_slotted() -> None:
    """Location raises FrozenInstanceError on field mutation and forbids arbitrary attributes."""
    loc = Location(lat=7.1829, lon=1.9912, name="Abomey")
    for attr, value in (
        ("lat", 9.0),
        ("lon", 2.5),
        ("name", "Other"),
        ("zone", "north"),
        ("regime", "unimodal"),
    ):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(loc, attr, value)

    with pytest.raises((AttributeError, TypeError)):
        loc.extra_attr = "disallowed"  # type: ignore[attr-defined]

    with pytest.raises(TypeError):
        Location(lat=7.1829, lon=1.9912, zone="south")  # type: ignore[call-arg]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-01")
@pytest.mark.requirement("FR-WE-70")
def test_legacy_v1_location_and_weather_session_aliases_are_removed() -> None:
    """Legacy Location aliases/methods and WeatherSession are removed per ADR-0004."""
    with pytest.raises(TypeError):
        Location(latitude=6.5, longitude=2.0)  # type: ignore[call-arg]

    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    for removed in (
        "latitude",
        "longitude",
        "climate_regime",
        "detect_zone",
        "get_climate_params",
        "climate",
        "to_dict",
    ):
        assert not hasattr(loc, removed)

    removed_alias = "WeatherSession"
    for module in (kadi, kadi.weather, kadi.weather.session):
        assert not hasattr(module, removed_alias)
        with pytest.raises(AttributeError):
            getattr(module, removed_alias)

    with pytest.raises(TypeError):
        Weather(latitude=9.3372, longitude=2.6303)  # type: ignore[call-arg]

    with pytest.raises(TypeError):
        Weather(lat=9.3372, lon=2.6303, cache_dir="/tmp/x")  # type: ignore[call-arg]

    with pytest.raises(TypeError):
        Weather(lat=9.3372, lon=2.6303, simulated=True)  # type: ignore[call-arg]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.use_case("UC-2")
def test_weather_constructor_stores_injected_dependencies_without_calling_them(
    tmp_path: Path,
) -> None:
    """Weather stores explicit dependencies lazily and defaults to open-meteo (ADR-0010)."""
    calls: list[str] = []

    class _SpyHistoryProvider:
        source_name: WeatherSourceName = "open-meteo"

        def fetch_history(
            self,
            location: Location,
            *,
            start: date,
            end: date,
            ttl_s: float = 31_536_000.0,
        ) -> object:
            calls.append("history")
            return {}

    class _SpyForecastProvider:
        source_name: WeatherSourceName = "open-meteo"

        def fetch_forecast(
            self,
            location: Location,
            *,
            days: int = 7,
            ttl_s: float = 86_400.0,
        ) -> object:
            calls.append("forecast")
            return {}

    class _SpySoilProvider:
        source_name = "soilgrids"

        def fetch_soil_class(
            self,
            location: Location,
            *,
            ttl_s: float = 31_536_000.0,
        ) -> tuple[SoilClass, object]:
            calls.append("soil")
            return ("ferruginous", object())

    def _spy_clock() -> datetime:
        calls.append("clock")
        return datetime(2026, 12, 27, tzinfo=UTC)

    history_prov = _SpyHistoryProvider()
    forecast_prov = _SpyForecastProvider()
    soil_prov = _SpySoilProvider()
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "cache.db",
        http_timeout_s=15.0,
    )

    assert isinstance(history_prov, WeatherProvider)
    assert isinstance(forecast_prov, ForecastProvider)
    assert isinstance(soil_prov, SoilProvider)

    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        settings=settings,
        cache=None,
        http_client=None,
        history_provider=history_prov,
        forecast_provider=forecast_prov,
        soil_provider=soil_prov,
        clock=_spy_clock,
    )

    assert calls == []
    assert weather.location == Location(lat=9.3372, lon=2.6303, name="Parakou")
    assert weather.default_source == "open-meteo"
    assert weather.cache is None
    assert weather._resolve_settings() is settings
    assert calls == []

    with pytest.raises(AttributeError):
        weather.location = Location(lat=6.3654, lon=2.4183)  # type: ignore[misc]

    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.http_timeout_s = 99.0  # type: ignore[misc]

    lazy_weather = Weather(lat=6.3654, lon=2.4183, name="Cotonou")
    assert lazy_weather._settings is None
    resolved_first = lazy_weather._resolve_settings()
    resolved_second = lazy_weather._resolve_settings()
    assert isinstance(resolved_first, Settings)
    assert resolved_second is resolved_first
    # Resolving defaults on a second instance must never mutate the first instance.
    assert weather._resolve_settings() is settings
    assert weather.location == Location(lat=9.3372, lon=2.6303, name="Parakou")
    assert weather.default_source == "open-meteo"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_boundary_generator_is_deterministic_and_validates_inputs() -> None:
    """Offline generator emits identical code for identical GeoJSON and rejects invalid inputs."""
    import sys

    scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    gen = importlib.import_module("generate_benin_boundary")

    sample_fc = {
        "type": "FeatureCollection",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
        },
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "adm0_pcode": "BEN",
                    "version": 1,
                    "valid_from": "2023-06-01",
                    "updated": "2026-12-18",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[1.0, 7.0], [2.0, 7.0], [2.0, 8.0], [1.0, 8.0], [1.0, 7.0]]
                    ],
                },
            }
        ],
    }
    raw = json.dumps(sample_fc).encode("utf-8")
    out1 = gen.render_boundary_module(raw)
    out2 = gen.render_boundary_module(raw)
    assert out1 == out2
    assert "BENIN_ADM0_RINGS" in out1
    assert "CC BY 3.0 IGO" in out1

    bad_crs = json.loads(raw)
    bad_crs["crs"]["properties"]["name"] = "EPSG:3857"
    with pytest.raises(ValueError, match="CRS"):
        gen.render_boundary_module(json.dumps(bad_crs).encode("utf-8"))

    bad_pcode = json.loads(raw)
    bad_pcode["features"][0]["properties"]["adm0_pcode"] = "TGO"
    with pytest.raises(ValueError, match="adm0_pcode"):
        gen.render_boundary_module(json.dumps(bad_pcode).encode("utf-8"))

    # Valid polygon with interior hole succeeds under both Shapely and pure-Python checks.
    valid_with_hole = json.loads(raw)
    valid_with_hole["features"][0]["geometry"]["coordinates"].append(
        [[1.2, 7.2], [1.8, 7.2], [1.8, 7.8], [1.2, 7.8], [1.2, 7.2]]
    )
    valid_hole_bytes = json.dumps(valid_with_hole).encode("utf-8")
    assert gen.render_boundary_module(
        valid_hole_bytes, use_shapely=True
    ) == gen.render_boundary_module(valid_hole_bytes, use_shapely=False)
    assert "BENIN_ADM0_Y_STRIPS" in out1

    # Asymmetric self-intersecting bowtie (non-zero signed area) must fail topology check.
    bowtie = json.loads(raw)
    bowtie["features"][0]["geometry"]["coordinates"] = [
        [[1.0, 7.0], [2.5, 8.0], [2.5, 7.0], [1.0, 7.5], [1.0, 7.0]]
    ]
    bowtie_bytes = json.dumps(bowtie).encode("utf-8")
    for use_shapely in (True, False):
        with pytest.raises(ValueError, match="(?i)self-intersection|topology"):
            gen.render_boundary_module(bowtie_bytes, use_shapely=use_shapely)

    # Degenerate zero-area collinear ring must be rejected.
    collinear = json.loads(raw)
    collinear["features"][0]["geometry"]["coordinates"] = [
        [[1.0, 7.0], [1.5, 7.0], [2.0, 7.0], [1.0, 7.0]]
    ]
    with pytest.raises(ValueError, match="degenerate"):
        gen.render_boundary_module(json.dumps(collinear).encode("utf-8"))

    # Hole placed outside exterior ring must be rejected by both validators.
    hole_outside = json.loads(raw)
    hole_outside["features"][0]["geometry"]["coordinates"].append(
        [[3.0, 9.0], [3.5, 9.0], [3.5, 9.5], [3.0, 9.5], [3.0, 9.0]]
    )
    hole_outside_bytes = json.dumps(hole_outside).encode("utf-8")
    for use_shapely in (True, False):
        with pytest.raises(ValueError, match="(?i)hole|topology"):
            gen.render_boundary_module(hole_outside_bytes, use_shapely=use_shapely)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_boundary_generator_pure_python_and_shapely_topology_parity() -> None:
    """Shapely and pure-Python topology validators agree on concave, hole, and multipart cases."""
    import sys

    scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    gen = importlib.import_module("generate_benin_boundary")

    def _make_fc(geometry: dict[str, object]) -> bytes:
        return json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {
                    "type": "name",
                    "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
                },
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "adm0_pcode": "BEN",
                            "version": 1,
                            "valid_from": "2023-06-01",
                            "updated": "2026-12-18",
                        },
                        "geometry": geometry,
                    }
                ],
            }
        ).encode("utf-8")

    # U-shaped concave exterior polygon (open notch at x in (1, 3), y in (7.5, 9)).
    u_exterior = [
        [0.0, 7.0],
        [4.0, 7.0],
        [4.0, 9.0],
        [3.0, 9.0],
        [3.0, 7.5],
        [1.0, 7.5],
        [1.0, 9.0],
        [0.0, 9.0],
        [0.0, 7.0],
    ]

    invalid_geometries: list[tuple[str, dict[str, object]]] = [
        (
            "hole_vertices_inside_but_edges_cross_concave_notch",
            {
                "type": "Polygon",
                "coordinates": [
                    u_exterior,
                    [
                        [0.5, 8.0],
                        [3.5, 8.0],
                        [3.5, 8.5],
                        [0.5, 8.5],
                        [0.5, 8.0],
                    ],
                ],
            },
        ),
        (
            "hole_bridging_concave_notch_on_wall_vertices",
            {
                "type": "Polygon",
                "coordinates": [
                    u_exterior,
                    [
                        [1.0, 8.0],
                        [3.0, 8.0],
                        [3.0, 8.5],
                        [1.0, 8.5],
                        [1.0, 8.0],
                    ],
                ],
            },
        ),
        (
            "overlapping_holes",
            {
                "type": "Polygon",
                "coordinates": [
                    [[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]],
                    [[0.5, 7.5], [2.5, 7.5], [2.5, 9.0], [0.5, 9.0], [0.5, 7.5]],
                    [[1.5, 8.0], [3.5, 8.0], [3.5, 9.5], [1.5, 9.5], [1.5, 8.0]],
                ],
            },
        ),
        (
            "nested_holes",
            {
                "type": "Polygon",
                "coordinates": [
                    [[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]],
                    [[0.5, 7.5], [3.5, 7.5], [3.5, 9.5], [0.5, 9.5], [0.5, 7.5]],
                    [[1.0, 8.0], [3.0, 8.0], [3.0, 9.0], [1.0, 9.0], [1.0, 8.0]],
                ],
            },
        ),
        (
            "holes_sharing_edge",
            {
                "type": "Polygon",
                "coordinates": [
                    [[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]],
                    [[0.5, 7.5], [2.0, 7.5], [2.0, 9.0], [0.5, 9.0], [0.5, 7.5]],
                    [[2.0, 7.5], [3.5, 7.5], [3.5, 9.0], [2.0, 9.0], [2.0, 7.5]],
                ],
            },
        ),
        (
            "multipolygon_overlapping_parts",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [2.5, 7.0], [2.5, 9.0], [0.0, 9.0], [0.0, 7.0]]],
                    [[[1.5, 7.5], [3.5, 7.5], [3.5, 9.5], [1.5, 9.5], [1.5, 7.5]]],
                ],
            },
        ),
        (
            "multipolygon_nested_parts",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]]],
                    [[[1.0, 8.0], [3.0, 8.0], [3.0, 9.0], [1.0, 9.0], [1.0, 8.0]]],
                ],
            },
        ),
        (
            "multipolygon_parts_sharing_edge",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [2.0, 7.0], [2.0, 9.0], [0.0, 9.0], [0.0, 7.0]]],
                    [[[2.0, 7.0], [4.0, 7.0], [4.0, 9.0], [2.0, 9.0], [2.0, 7.0]]],
                ],
            },
        ),
    ]

    for label, geometry in invalid_geometries:
        payload = _make_fc(geometry)
        for use_shapely in (True, False):
            with pytest.raises(ValueError, match="(?i)topology"):
                gen.render_boundary_module(payload, use_shapely=use_shapely)
        assert label  # keeps failure context clear in tracebacks

    valid_geometries: list[tuple[str, dict[str, object]]] = [
        (
            "concave_u_with_valid_arm_hole",
            {
                "type": "Polygon",
                "coordinates": [
                    u_exterior,
                    [[0.2, 7.8], [0.8, 7.8], [0.8, 8.6], [0.2, 8.6], [0.2, 7.8]],
                ],
            },
        ),
        (
            "multipolygon_disjoint_parts",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [1.5, 7.0], [1.5, 8.5], [0.0, 8.5], [0.0, 7.0]]],
                    [[[2.5, 7.0], [4.0, 7.0], [4.0, 8.5], [2.5, 8.5], [2.5, 7.0]]],
                ],
            },
        ),
        (
            "multipolygon_island_inside_hole",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]],
                        [[0.5, 7.5], [3.5, 7.5], [3.5, 9.5], [0.5, 9.5], [0.5, 7.5]],
                    ],
                    [[[1.2, 8.0], [2.8, 8.0], [2.8, 9.0], [1.2, 9.0], [1.2, 8.0]]],
                ],
            },
        ),
    ]

    for label, geometry in valid_geometries:
        payload = _make_fc(geometry)
        out_shapely = gen.render_boundary_module(payload, use_shapely=True)
        out_pure = gen.render_boundary_module(payload, use_shapely=False)
        assert out_shapely == out_pure, f"Validator output mismatch on {label}"


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_segment_relation_classifier_is_orientation_invariant() -> None:
    """Segment relation classification is symmetric across all 8 endpoint/pair flips."""
    import sys

    scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    gen = importlib.import_module("generate_benin_boundary")

    cases: list[
        tuple[
            str,
            tuple[float, float],
            tuple[float, float],
            tuple[float, float],
            tuple[float, float],
        ]
    ] = [
        ("proper_crossing", (0.0, 7.0), (4.0, 9.0), (0.0, 9.0), (4.0, 7.0)),
        ("endpoint_touch", (0.0, 7.0), (2.0, 7.0), (2.0, 7.0), (2.0, 9.0)),
        ("endpoint_touch", (0.0, 7.0), (2.0, 7.0), (2.0, 7.0), (4.0, 7.0)),
        ("t_touch", (0.0, 7.0), (4.0, 7.0), (2.0, 7.0), (2.0, 8.0)),
        ("collinear_overlap", (0.0, 7.0), (3.0, 7.0), (1.0, 7.0), (4.0, 7.0)),
        ("collinear_overlap", (0.0, 7.0), (4.0, 7.0), (1.0, 7.0), (3.0, 7.0)),
        ("none", (0.0, 7.0), (1.0, 7.0), (2.0, 7.0), (3.0, 7.0)),
        ("none", (0.0, 7.0), (2.0, 7.0), (0.0, 8.0), (2.0, 8.0)),
    ]

    for expected, a, b, c, d in cases:
        permutations = [
            (a, b, c, d),
            (b, a, c, d),
            (a, b, d, c),
            (b, a, d, c),
            (c, d, a, b),
            (d, c, a, b),
            (c, d, b, a),
            (d, c, b, a),
        ]
        for seg1_a, seg1_b, seg2_a, seg2_b in permutations:
            assert (
                gen._classify_segment_relation(seg1_a, seg1_b, seg2_a, seg2_b)
                == expected
            )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-02")
def test_point_touch_rules_and_orientation_invariance_match_shapely() -> None:
    """Hole point touches fail regardless of CW/CCW orientation; MultiPolygon point touch passes."""
    import sys

    scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    gen = importlib.import_module("generate_benin_boundary")

    def _make_fc(geometry: dict[str, object]) -> bytes:
        return json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {
                    "type": "name",
                    "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
                },
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "adm0_pcode": "BEN",
                            "version": 1,
                            "valid_from": "2023-06-01",
                            "updated": "2026-12-18",
                        },
                        "geometry": geometry,
                    }
                ],
            }
        ).encode("utf-8")

    def _reverse_geometry(geometry: dict[str, object]) -> dict[str, object]:
        geom_type = geometry["type"]
        coords = geometry["coordinates"]
        if geom_type == "Polygon":
            return {
                "type": "Polygon",
                "coordinates": [list(reversed(ring)) for ring in coords],  # type: ignore[union-attr]
            }
        return {
            "type": "MultiPolygon",
            "coordinates": [
                [list(reversed(ring)) for ring in poly]  # type: ignore[union-attr]
                for poly in coords  # type: ignore[union-attr]
            ],
        }

    ext = [[0.0, 7.0], [4.0, 7.0], [4.0, 10.0], [0.0, 10.0], [0.0, 7.0]]

    invalid_point_touch_geometries: list[tuple[str, dict[str, object]]] = [
        (
            "hole_touches_exterior_at_single_edge_point",
            {
                "type": "Polygon",
                "coordinates": [
                    ext,
                    [[2.0, 7.0], [3.0, 8.0], [1.0, 8.0], [2.0, 7.0]],
                ],
            },
        ),
        (
            "hole_touches_exterior_at_single_corner",
            {
                "type": "Polygon",
                "coordinates": [
                    ext,
                    [[0.0, 7.0], [2.0, 7.5], [1.0, 8.5], [0.0, 7.0]],
                ],
            },
        ),
        (
            "hole_touches_exterior_at_two_points_disconnecting_interior",
            {
                "type": "Polygon",
                "coordinates": [
                    ext,
                    [[0.0, 8.0], [2.0, 9.0], [4.0, 8.0], [2.0, 7.5], [0.0, 8.0]],
                ],
            },
        ),
        (
            "two_holes_touch_at_single_vertex",
            {
                "type": "Polygon",
                "coordinates": [
                    ext,
                    [[0.5, 7.5], [2.0, 8.0], [1.0, 9.0], [0.5, 7.5]],
                    [[2.0, 8.0], [3.5, 7.5], [3.0, 9.0], [2.0, 8.0]],
                ],
            },
        ),
        (
            "two_holes_touch_at_single_t_junction",
            {
                "type": "Polygon",
                "coordinates": [
                    ext,
                    [[0.5, 7.5], [2.0, 7.5], [2.0, 9.5], [0.5, 9.5], [0.5, 7.5]],
                    [[2.0, 8.5], [3.5, 8.0], [3.5, 9.0], [2.0, 8.5]],
                ],
            },
        ),
    ]

    for label, geom in invalid_point_touch_geometries:
        for orientation, variant in (("ccw", geom), ("cw", _reverse_geometry(geom))):
            payload = _make_fc(variant)
            for use_shapely in (True, False):
                with pytest.raises(ValueError, match="(?i)topology"):
                    gen.render_boundary_module(payload, use_shapely=use_shapely)
            assert label and orientation

    valid_multipolygon_point_touches: list[tuple[str, dict[str, object]]] = [
        (
            "multipolygon_parts_touch_at_single_corner",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [2.0, 7.0], [2.0, 9.0], [0.0, 9.0], [0.0, 7.0]]],
                    [[[2.0, 9.0], [4.0, 9.0], [4.0, 11.0], [2.0, 11.0], [2.0, 9.0]]],
                ],
            },
        ),
        (
            "multipolygon_parts_touch_at_single_t_point",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[0.0, 7.0], [2.0, 7.0], [2.0, 9.0], [0.0, 9.0], [0.0, 7.0]]],
                    [[[2.0, 8.0], [3.5, 7.5], [3.5, 8.5], [2.0, 8.0]]],
                ],
            },
        ),
    ]

    for label, geom in valid_multipolygon_point_touches:
        for orientation, variant in (("ccw", geom), ("cw", _reverse_geometry(geom))):
            payload = _make_fc(variant)
            out_shapely = gen.render_boundary_module(payload, use_shapely=True)
            out_pure = gen.render_boundary_module(payload, use_shapely=False)
            assert out_shapely == out_pure, (
                f"Validator mismatch on {label} ({orientation})"
            )


@pytest.mark.unit
@pytest.mark.requirement("CC-07")
def test_weather_package_exports_and_unknown_attribute_behavior() -> None:
    """kadi.weather exports the T2 v2 symbols cleanly and rejects unknown attributes."""
    expected_t2_exports = {
        "AgroclimaticZone",
        "ForecastProvider",
        "Location",
        "RainfallRegime",
        "SoilClass",
        "SoilProvider",
        "Weather",
        "WeatherProvider",
        "WeatherSourceName",
    }
    assert expected_t2_exports.issubset(set(kadi.weather.__all__))

    unknown_name = "NonExistentWeatherSymbol"
    with pytest.raises(AttributeError):
        getattr(kadi.weather, unknown_name)
