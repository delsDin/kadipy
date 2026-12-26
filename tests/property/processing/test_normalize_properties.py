"""Property-based tests for ``kadi.processing.normalize`` (FR-DA-30 to FR-DA-36)."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.processing import (
    add_geometry,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
)

_UNITS = ("kg", "g", "t", "quintal", "lb", "sac_50kg", "sac_80kg", "sac_100kg")
_CURRENCIES = ("XOF", "EUR", "USD")
_SNAKE_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")

_FINITE_OR_NAN = st.one_of(
    st.just(float("nan")),
    st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("CC-11")
@settings(max_examples=25, deadline=None)
@given(
    cols=st.lists(
        st.text(
            alphabet=st.characters(
                whitelist_categories=("Lu", "Ll", "Nd"), max_codepoint=0x00FF
            ),
            min_size=1,
            max_size=10,
        ),
        min_size=1,
        max_size=5,
        unique=True,
    )
)
def test_snake_case_columns_output_format_and_non_mutation(cols: list[str]) -> None:
    """Valid distinct ASCII-bearing headers always produce strict ASCII snake_case."""
    unique_cols = [f"{col}_{idx}" for idx, col in enumerate(cols)]
    df = pd.DataFrame({col: [idx] for idx, col in enumerate(unique_cols)}, index=["r0"])
    snapshot = df.copy(deep=True)

    out = snake_case_columns(df)

    assert len(out.columns) == len(unique_cols)
    assert len(set(out.columns)) == len(unique_cols)
    for col in out.columns:
        assert _SNAKE_RE.match(col), f"Invalid snake_case column: {col!r}"
    assert list(out.index) == ["r0"]
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-31")
@settings(max_examples=30, deadline=None)
@given(
    values=st.lists(_FINITE_OR_NAN, min_size=0, max_size=20),
    u1=st.sampled_from(_UNITS),
    u2=st.sampled_from(_UNITS),
)
def test_convert_units_roundtrip_missingness_and_non_mutation(
    values: list[float],
    u1: str,
    u2: str,
) -> None:
    """Converting u1 -> u2 -> u1 recovers input values and preserves missingness and index."""
    df = pd.DataFrame(
        {"m": pd.Series(values, dtype="float64")},
        index=[f"i{i}" for i in range(len(values))],
    )
    snapshot = df.copy(deep=True)

    mid = convert_units(df, column="m", from_unit=u1, to_unit=u2)
    back = convert_units(mid, column="m", from_unit=u2, to_unit=u1)

    assert list(back.index) == list(df.index)
    np.testing.assert_array_equal(
        back["m"].isna().to_numpy(), df["m"].isna().to_numpy()
    )
    valid = df["m"].notna().to_numpy()
    np.testing.assert_allclose(
        back["m"].to_numpy()[valid],
        df["m"].to_numpy()[valid],
        rtol=1e-9,
        atol=1e-9,
    )
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-33")
@settings(max_examples=30, deadline=None)
@given(
    values=st.lists(_FINITE_OR_NAN, min_size=0, max_size=20),
    pair=st.sampled_from([("EUR", "XOF"), ("USD", "XOF"), ("EUR", "USD")]),
    rate=st.floats(
        min_value=1e-3, max_value=1e4, allow_nan=False, allow_infinity=False
    ),
)
def test_convert_currency_explicit_inverse_roundtrip(
    values: list[float],
    pair: tuple[str, str],
    rate: float,
) -> None:
    """Converting with explicit rate and explicit 1/rate recovers original amounts."""
    c1, c2 = pair
    df = pd.DataFrame({"amount": pd.Series(values, dtype="float64")})
    snapshot = df.copy(deep=True)

    converted = convert_currency(
        df,
        column="amount",
        from_currency=c1,  # type: ignore[arg-type]
        to_currency=c2,  # type: ignore[arg-type]
        rate=rate,
    )
    restored = convert_currency(
        converted,
        column="amount",
        from_currency=c2,  # type: ignore[arg-type]
        to_currency=c1,  # type: ignore[arg-type]
        rate=1.0 / rate,
    )

    np.testing.assert_array_equal(
        restored["amount"].isna().to_numpy(), df["amount"].isna().to_numpy()
    )
    valid = df["amount"].notna().to_numpy()
    np.testing.assert_allclose(
        restored["amount"].to_numpy()[valid],
        df["amount"].to_numpy()[valid],
        rtol=1e-9,
        atol=1e-9,
    )
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-34")
@settings(max_examples=25, deadline=None)
@given(
    choices=st.lists(
        st.sampled_from(["Maïs", "maïs", "  RIZ ", "Igname", None]),
        min_size=0,
        max_size=20,
    )
)
def test_to_crop_code_exact_mapping_and_missing_preservation(
    choices: list[str | None],
) -> None:
    """Every mapped alias resolves to its exact code and None stays missing."""
    mapping = {"mais": "0112", "riz": "0113", "igname": "0154"}
    expected_map = {"Maïs": "0112", "maïs": "0112", "  RIZ ": "0113", "Igname": "0154"}
    df = pd.DataFrame({"crop": pd.Series(choices, dtype="object")})
    snapshot = df.copy(deep=True)

    out = to_crop_code(df, column="crop", output_column="code", mapping=mapping)

    for idx, raw in enumerate(choices):
        if raw is None:
            assert pd.isna(out.loc[idx, "code"])
        else:
            assert out.loc[idx, "code"] == expected_map[raw]
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-36")
@settings(max_examples=25, deadline=None)
@given(
    coords=st.lists(
        st.tuples(
            st.one_of(
                st.just(float("nan")),
                st.floats(
                    min_value=-90.0,
                    max_value=90.0,
                    allow_nan=False,
                    allow_infinity=False,
                ),
            ),
            st.one_of(
                st.just(float("nan")),
                st.floats(
                    min_value=-180.0,
                    max_value=180.0,
                    allow_nan=False,
                    allow_infinity=False,
                ),
            ),
        ),
        min_size=0,
        max_size=15,
    )
)
def test_add_geometry_lon_lat_order_and_missing_property(
    coords: list[tuple[float, float]],
) -> None:
    """Every valid pair creates Point(x=lon, y=lat); any NaN coordinate produces None."""
    df = pd.DataFrame(
        {
            "lat": pd.Series([c[0] for c in coords], dtype="float64"),
            "lon": pd.Series([c[1] for c in coords], dtype="float64"),
        }
    )
    snapshot = df.copy(deep=True)

    out = add_geometry(df, lat_col="lat", lon_col="lon")

    for idx, (lat, lon) in enumerate(coords):
        geom = out.loc[idx, "geometry"]
        if np.isnan(lat) or np.isnan(lon):
            assert geom is None
        else:
            assert geom.x == lon
            assert geom.y == lat
    pd.testing.assert_frame_equal(df, snapshot)
