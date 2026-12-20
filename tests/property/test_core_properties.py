"""Property-based tests (Hypothesis) for KadiPy 2.0.0 core foundation invariants.

Verifies deterministic invariants across ``kadi.errors``, ``kadi._types``,
``kadi.config``, ``kadi._http``, and ``kadi.cache`` using fixed deterministic
Hypothesis settings (``derandomize=True``, zero network calls, zero real sleeps).
"""

from __future__ import annotations

import itertools
import math
import string
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import cast

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from kadi._http import (
    HttpClient,
    HttpResponse,
    RateLimiter,
    _safe_host,
    _sanitize_url_for_log,
)
from kadi._types import ProvenanceEntry, RainProbabilityResult
from kadi.cache import CacheStore, JsonValue, build_cache_key
from kadi.config import load
from kadi.errors import DataError, ValidationError

_PROP_SETTINGS = settings(max_examples=50, deadline=None, derandomize=True)

_HEX_CHARS = frozenset("0123456789abcdef")

_NON_BLANK_TEXT = st.text(min_size=1, max_size=32).filter(lambda s: bool(s.strip()))

_SECRET_TOKEN = st.text(
    alphabet=string.ascii_letters + string.digits,
    min_size=8,
    max_size=24,
)

_CACHE_KEY_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-1_000_000, max_value=1_000_000),
    st.floats(
        min_value=-1e6,
        max_value=1e6,
        allow_nan=False,
        allow_infinity=False,
    ),
    st.text(max_size=24),
)

_JSON_SCALARS = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-1_000_000, max_value=1_000_000),
    st.floats(
        min_value=-1e6,
        max_value=1e6,
        allow_nan=False,
        allow_infinity=False,
    ),
    st.text(max_size=24),
)

_JSON_VALUES = st.recursive(
    _JSON_SCALARS,
    lambda children: st.one_of(
        st.lists(children, max_size=5),
        st.dictionaries(st.text(max_size=12), children, max_size=5),
    ),
    max_leaves=15,
)


@pytest.mark.property
@pytest.mark.requirement("CC-02")
@_PROP_SETTINGS
@given(
    required=st.integers(min_value=0, max_value=10_000),
    available=st.integers(min_value=0, max_value=10_000),
)
def test_data_error_missing_count_invariant(required: int, available: int) -> None:
    """DataError.missing_count is always non-negative and present in str(error)."""
    err = DataError(
        "Insufficient history", required_count=required, available_count=available
    )
    expected_missing = max(0, required - available)
    assert err.missing_count == expected_missing
    assert err.missing_count >= 0
    assert str(expected_missing) in str(err)


@pytest.mark.property
@pytest.mark.requirement("CC-03")
@_PROP_SETTINGS
@given(arg=_NON_BLANK_TEXT, msg=st.text(max_size=40))
def test_validation_error_always_contains_trimmed_argument(arg: str, msg: str) -> None:
    """ValidationError always stores and exposes the stripped argument name."""
    err = ValidationError(msg, argument=arg)
    assert err.argument == arg.strip()
    assert err.argument in str(err)


@pytest.mark.property
@pytest.mark.requirement("CC-12")
@_PROP_SETTINGS
@given(
    dt=st.datetimes(
        min_value=datetime(1970, 1, 2),
        max_value=datetime(2100, 12, 30),
    ),
    offset_minutes=st.integers(min_value=-720, max_value=840),
    source=_NON_BLANK_TEXT,
    simulated=st.booleans(),
)
def test_provenance_entry_normalizes_any_timezone_to_utc(
    dt: datetime,
    offset_minutes: int,
    source: str,
    simulated: bool,
) -> None:
    """Any timezone-aware datetime is normalized to UTC representing the same instant."""
    tz = timezone(timedelta(minutes=offset_minutes))
    aware_dt = dt.replace(tzinfo=tz)
    entry = ProvenanceEntry(source=source, simulated=simulated, fetched_at_utc=aware_dt)
    assert entry.fetched_at_utc.tzinfo == UTC
    assert entry.fetched_at_utc == aware_dt


@pytest.mark.property
@pytest.mark.requirement("FR-MA-62")
@_PROP_SETTINGS
@given(
    p=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    days=st.integers(min_value=1, max_value=365),
)
def test_rain_probability_result_bounds_property(p: float, days: int) -> None:
    """RainProbabilityResult accepts [0.0, 1.0] and rejects all values outside."""
    prov = (
        ProvenanceEntry(
            source="open-meteo",
            simulated=False,
            fetched_at_utc=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
        ),
    )
    if 0.0 <= p <= 1.0:
        res = RainProbabilityResult(
            tomorrow=p, days=days, simulated=False, input_provenance=prov
        )
        assert res.tomorrow == p
        assert res.days == days
    else:
        with pytest.raises(ValueError, match=r"\[0\.0, 1\.0\]"):
            RainProbabilityResult(
                tomorrow=p, days=days, simulated=False, input_provenance=prov
            )


@pytest.mark.property
@pytest.mark.requirement("CC-15")
@_PROP_SETTINGS
@given(secret=_SECRET_TOKEN)
def test_settings_repr_never_exposes_hapi_secret_property(secret: str) -> None:
    """Settings.__repr__ never leaks arbitrary HAPI_APP_IDENTIFIER values."""
    baseline_repr = repr(load(env={}))
    assume(secret not in baseline_repr)
    cfg = load(env={"HAPI_APP_IDENTIFIER": secret})
    rendered = repr(cfg)
    assert secret not in rendered
    assert "'***'" in rendered


@pytest.mark.property
@_PROP_SETTINGS
@given(
    namespace=_NON_BLANK_TEXT,
    parts=st.dictionaries(
        keys=st.text(min_size=1, max_size=16),
        values=_CACHE_KEY_SCALAR,
        max_size=8,
    ),
)
def test_build_cache_key_order_independent_and_sha256(
    namespace: str,
    parts: dict[str, str | int | float | bool | None],
) -> None:
    """build_cache_key is deterministic, order-independent, and 64-char hex SHA-256."""
    reversed_parts = dict(reversed(list(parts.items())))
    k1 = build_cache_key(namespace, parts)
    k2 = build_cache_key(namespace, reversed_parts)
    assert k1 == k2
    assert len(k1) == 64
    assert set(k1) <= _HEX_CHARS


@pytest.mark.property
@_PROP_SETTINGS
@given(
    ns_a=_NON_BLANK_TEXT,
    ns_b=_NON_BLANK_TEXT,
    parts=st.dictionaries(
        keys=st.text(min_size=1, max_size=12),
        values=_CACHE_KEY_SCALAR,
        max_size=4,
    ),
)
def test_build_cache_key_separates_distinct_namespaces(
    ns_a: str,
    ns_b: str,
    parts: dict[str, str | int | float | bool | None],
) -> None:
    """Two distinct trimmed namespaces never collide for identical parameter dicts."""
    assume(ns_a.strip() != ns_b.strip())
    assert build_cache_key(ns_a, parts) != build_cache_key(ns_b, parts)


@pytest.mark.property
def test_cache_store_json_roundtrip_property(tmp_path: Path) -> None:
    """Arbitrary valid JSON payloads round-trip cleanly through CacheStore without pickle."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="property-test", simulated=False, fetched_at_utc=ts)
    counter = [0]

    with CacheStore(tmp_path / "prop_cache.db", clock=lambda: ts) as store:

        @_PROP_SETTINGS
        @given(payload=_JSON_VALUES)
        def _check(payload: object) -> None:
            counter[0] += 1
            key = f"k_{counter[0]}"
            store.set(
                "prop",
                key,
                cast(JsonValue, payload),
                schema_version="v1",
                provenance=prov,
                ttl_s=60.0,
            )
            hit = store.get("prop", key, expected_schema_version="v1")
            assert hit is not None
            assert hit.payload == payload

        _check()


@pytest.mark.property
@pytest.mark.requirement("CC-15")
@_PROP_SETTINGS
@given(
    user=_SECRET_TOKEN,
    password=_SECRET_TOKEN,
    token=_SECRET_TOKEN,
)
def test_http_url_sanitization_never_leaks_credentials_or_tokens(
    user: str,
    password: str,
    token: str,
) -> None:
    """_safe_host() and _sanitize_url_for_log() never leak userinfo or secret query params."""
    base_url_text = "https://api.example.com:8443/v1/data?crop=maize&token="
    assume(user.lower() not in base_url_text)
    assume(password.lower() not in base_url_text)
    assume(token.lower() not in base_url_text)

    url = f"https://{user}:{password}@api.example.com:8443/v1/data?crop=maize&token={token}"
    safe_host = _safe_host(url)
    safe_url = _sanitize_url_for_log(url)

    assert safe_host == "api.example.com:8443"
    assert user not in safe_url
    assert password not in safe_url
    assert token not in safe_url


@pytest.mark.property
@pytest.mark.requirement("CC-10")
@_PROP_SETTINGS
@given(
    base_s=st.floats(
        min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False
    ),
    attempt=st.integers(min_value=1, max_value=10),
    retry_after=st.floats(
        min_value=0.0, max_value=500.0, allow_nan=False, allow_infinity=False
    ),
    status_code=st.sampled_from([429, 503]),
)
def test_http_backoff_and_retry_after_bounds_property(
    base_s: float,
    attempt: int,
    retry_after: float,
    status_code: int,
) -> None:
    """Computed backoff is finite and non-negative; Retry-After is always capped at 60s."""
    client = HttpClient(load(env={}, overrides={"http_backoff_base_s": base_s}))
    exp_delay = client._compute_backoff(attempt)
    assert math.isfinite(exp_delay)
    assert exp_delay >= 0.0
    assert exp_delay == pytest.approx(base_s * (2 ** (attempt - 1)))

    resp = HttpResponse(
        status_code=status_code,
        url="https://api.example.com/data",
        headers={"Retry-After": f"{retry_after:.3f}"},
        content=b"",
        content_type="text/plain",
    )
    ra_delay = client._compute_backoff(attempt, resp)
    assert math.isfinite(ra_delay)
    assert 0.0 <= ra_delay <= 60.0


@pytest.mark.property
@_PROP_SETTINGS
@given(
    rate=st.floats(
        min_value=0.5, max_value=500.0, allow_nan=False, allow_infinity=False
    ),
    steps=st.lists(
        st.floats(min_value=0.0, max_value=3.0, allow_nan=False, allow_infinity=False),
        min_size=2,
        max_size=8,
    ),
)
def test_rate_limiter_enforces_minimum_interval_property(
    rate: float,
    steps: list[float],
) -> None:
    """RateLimiter guarantees consecutive acquisitions respect the 1/rate minimum interval."""
    now = [0.0]

    def _sleep(dt: float) -> None:
        assert dt >= 0.0
        now[0] += dt

    limiter = RateLimiter(rate, monotonic=lambda: now[0], sleep=_sleep)
    min_interval = 1.0 / rate
    timestamps: list[float] = []

    for dt in steps:
        now[0] += dt
        limiter.acquire()
        timestamps.append(now[0])

    for prev, curr in itertools.pairwise(timestamps):
        assert (curr - prev) >= min_interval - 1e-9
