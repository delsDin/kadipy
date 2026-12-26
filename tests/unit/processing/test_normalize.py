"""Unit tests for ``kadi.processing.normalize`` (FR-DA-30 to FR-DA-36, CC-02, CC-03, CC-04, CC-11, CC-13)."""

from __future__ import annotations

import builtins
import copy
import importlib
import inspect
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi
import kadi.processing as processing_pkg
from kadi.errors import ConfigurationError, ValidationError
from kadi.processing import (
    add_geometry,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
    to_market,
)

# ---------------------------------------------------------------------------
# Public API surface, signatures, and G4 deferral (CC-11)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_processing_t9_exports_signatures_no_crops_placeholder_and_no_root_reexports() -> (
    None
):
    """Verify exact 25-symbol package __all__, explicit signatures, and no crops.py placeholder."""
    expected_pkg = [
        "CheckResult",
        "CleaningReport",
        "OutlierResult",
        "QualityScore",
        "ValidationReport",
        "add_geometry",
        "check_coordinates",
        "check_ranges",
        "check_reference",
        "check_schema",
        "check_unique",
        "clean",
        "convert_currency",
        "convert_units",
        "drop_duplicates",
        "drop_outliers",
        "impute",
        "normalize_text",
        "parse_dates",
        "score",
        "snake_case_columns",
        "strip_chars",
        "to_crop_code",
        "to_market",
        "validate",
    ]
    expected_mod = [
        "add_geometry",
        "convert_currency",
        "convert_units",
        "snake_case_columns",
        "to_crop_code",
        "to_market",
    ]
    assert set(expected_pkg).issubset(set(processing_pkg.__all__))
    assert importlib.import_module("kadi.processing.normalize").__all__ == expected_mod

    # G4 / DE-3 open: crops.py must not exist as an empty placeholder
    processing_dir = Path(processing_pkg.__file__).resolve().parent
    assert not (processing_dir / "crops.py").exists()

    for sym in expected_mod:
        assert sym not in kadi.__all__

    for legacy in (
        "Normalizer",
        "DataNormalizer",
        "norm_cols",
        "std_crops",
        "std_markets",
    ):
        assert not hasattr(processing_pkg, legacy)

    for fn in (
        snake_case_columns,
        convert_units,
        convert_currency,
        to_crop_code,
        to_market,
        add_geometry,
    ):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# FR-DA-30: snake_case_columns
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("CC-11")
def test_snake_case_columns_normalizes_unicode_punctuation_and_preserves_data() -> None:
    """NFKD/ASCII normalization preserves index, row order, and isolates input DataFrame."""
    df = pd.DataFrame(
        {
            "  Prix (XOF/kg)  ": [250.0, 300.0],
            "Marché--Principal": ["Cotonou", "Parakou"],
            "already_snake_1": [1, 2],
            "___Quantité__Brute___": [50, 80],
        },
        index=["row_a", "row_b"],
    )
    snapshot = df.copy(deep=True)

    out = snake_case_columns(df)

    assert list(out.columns) == [
        "prix_xof_kg",
        "marche_principal",
        "already_snake_1",
        "quantite_brute",
    ]
    assert list(out.index) == ["row_a", "row_b"]
    assert out.iloc[0, 0] == 250.0
    pd.testing.assert_frame_equal(df, snapshot)

    # Empty DataFrame keeps normalized columns
    empty = pd.DataFrame({"Température (°C)": pd.Series([], dtype="float64")})
    assert list(snake_case_columns(empty).columns) == ["temperature_c"]


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("CC-03")
def test_snake_case_columns_rejects_collisions_empty_duplicates_and_non_string_labels() -> (
    None
):
    """Collisions, empty slugs, duplicate inputs, and non-string labels raise ValidationError."""
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns("not-a-df")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns(pd.DataFrame({"Prix": [1], "prix": [2]}))
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns(pd.DataFrame({"Prix (€)": [1], "prix": [2]}))
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns(pd.DataFrame({"€€€": [1]}))
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns(pd.DataFrame([[1, 2]], columns=["a", "a"]))
    with pytest.raises(ValidationError, match="df"):
        snake_case_columns(pd.DataFrame({0: [1], "a": [2]}))


# ---------------------------------------------------------------------------
# FR-DA-31 & FR-DA-32: convert_units
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("CC-13")
@pytest.mark.parametrize(
    ("unit_alias", "expected_kg"),
    [
        ("kg", 1.0),
        ("  Kilogram ", 1.0),
        ("kilograms", 1.0),
        ("kilogramme", 1.0),
        ("KILOGRAMMES", 1.0),
        ("g", 0.001),
        ("gram", 0.001),
        ("grams", 0.001),
        ("gramme", 0.001),
        ("grammes", 0.001),
        ("t", 1000.0),
        ("tonne", 1000.0),
        ("tonnes", 1000.0),
        ("metric_ton", 1000.0),
        ("metric_tons", 1000.0),
        ("mt", 1000.0),
        ("quintal", 100.0),
        ("q", 100.0),
        ("quintaux", 100.0),
        ("lb", 0.45359237),
        ("pound", 0.45359237),
        ("pounds", 0.45359237),
        ("livre", 0.45359237),
        ("livres", 0.45359237),
        ("sac_50kg", 50.0),
        ("bag_50kg", 50.0),
        ("sac50", 50.0),
        ("sac_50", 50.0),
        ("sac_80kg", 80.0),
        ("bag_80kg", 80.0),
        ("sac80", 80.0),
        ("sac_80", 80.0),
        ("sac_100kg", 100.0),
        ("bag_100kg", 100.0),
        ("sac100", 100.0),
        ("sac_100", 100.0),
    ],
)
def test_convert_units_all_canonical_units_and_aliases_exact_factors(
    unit_alias: str,
    expected_kg: float,
) -> None:
    """Every contractual unit and alias converts to kg with its exact factor."""
    df = pd.DataFrame({"qty": [1.0, np.nan]}, index=["a", "b"])
    snapshot = df.copy(deep=True)

    out = convert_units(
        df,
        column="qty",
        from_unit=unit_alias,
        to_unit="kg",
        output_column="mass_kg",
    )

    assert out.loc["a", "mass_kg"] == pytest.approx(expected_kg, rel=1e-12)
    assert pd.isna(out.loc["b", "mass_kg"])
    assert list(out.index) == ["a", "b"]
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("CC-02")
def test_convert_units_non_kg_targets_nullable_int_identity_and_empty() -> None:
    """Support non-kg target units, nullable Int64, identity, in-copy replacement, and empty df."""
    df = pd.DataFrame({"bags": pd.Series([2, pd.NA, 5], dtype="Int64")})

    # sac_100kg -> sac_50kg doubles count; output_column=None replaces source in returned copy
    out = convert_units(df, column="bags", from_unit="sac_100kg", to_unit="sac_50kg")
    assert out.loc[0, "bags"] == pytest.approx(4.0)
    assert pd.isna(out.loc[1, "bags"])
    assert out.loc[2, "bags"] == pytest.approx(10.0)
    assert df.loc[0, "bags"] == 2

    # Same-unit conversion is identity
    ident = convert_units(df, column="bags", from_unit="t", to_unit="tonne")
    assert ident.loc[0, "bags"] == 2.0

    # Empty DataFrame
    empty = pd.DataFrame({"m": pd.Series([], dtype="float64")})
    out_empty = convert_units(empty, column="m", from_unit="g", output_column="m_kg")
    assert len(out_empty) == 0
    assert list(out_empty.columns) == ["m", "m_kg"]


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-32")
@pytest.mark.requirement("CC-03")
def test_convert_units_rejects_unknown_units_unsourced_measures_and_invalid_inputs() -> (
    None
):
    """Unknown units (including legacy local measures) raise ValidationError listing accepted units."""
    df = pd.DataFrame(
        {
            "m": [1.0, 2.0],
            "other": [3.0, 4.0],
            "txt": ["1", "2"],
            "flag": [True, False],
            "cplx": pd.Series([1 + 2j, 3 + 0j], dtype="complex128"),
        }
    )

    for bad_unit in ("tiya", "boisseau", "tine", "caisse", "sac", "unknown"):
        with pytest.raises(ValidationError) as exc_src:
            convert_units(df, column="m", from_unit=bad_unit)
        msg = str(exc_src.value)
        assert "from_unit" in msg
        for canonical in (
            "g",
            "kg",
            "lb",
            "quintal",
            "sac_100kg",
            "sac_50kg",
            "sac_80kg",
            "t",
        ):
            assert canonical in msg

    with pytest.raises(ValidationError, match="to_unit"):
        convert_units(df, column="m", from_unit="kg", to_unit="boisseau")
    with pytest.raises(ValidationError, match="from_unit"):
        convert_units(df, column="m", from_unit=123)  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="column"):
        convert_units(df, column="missing", from_unit="kg")
    with pytest.raises(ValidationError, match="column"):
        convert_units(df, column="txt", from_unit="kg")
    with pytest.raises(ValidationError, match="column"):
        convert_units(df, column="flag", from_unit="kg")
    with pytest.raises(ValidationError, match="column"):
        convert_units(df, column="cplx", from_unit="kg")
    with pytest.raises(ValidationError, match="output_column"):
        convert_units(df, column="m", from_unit="kg", output_column="other")
    with pytest.raises(ValidationError, match="output_column"):
        convert_units(df, column="m", from_unit="kg", output_column="   ")


# ---------------------------------------------------------------------------
# FR-DA-33: convert_currency
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-33")
@pytest.mark.requirement("CC-13")
@pytest.mark.parametrize(
    ("src", "dst", "rate", "amount", "expected"),
    [
        ("EUR", "XOF", 655.957, 10.0, 6559.57),
        ("XOF", "EUR", 1.0 / 655.957, 655.957, 1.0),
        ("USD", "XOF", 605.5, 2.0, 1211.0),
        ("XOF", "USD", 0.00165, 1000.0, 1.65),
        ("EUR", "USD", 1.08, 5.0, 5.4),
        ("USD", "EUR", 0.92, 10.0, 9.2),
        ("XOF", "XOF", 1.0, 250.0, 250.0),
    ],
)
def test_convert_currency_explicit_rate_all_pairs_and_missing(
    src: Any,
    dst: Any,
    rate: float,
    amount: float,
    expected: float,
) -> None:
    """Convert all supported currency pairs using exact explicit caller rate."""
    df = pd.DataFrame({"price": [amount, np.nan]}, index=[10, 20])
    snapshot = df.copy(deep=True)

    out = convert_currency(
        df,
        column="price",
        from_currency=src,
        to_currency=dst,
        rate=rate,
        output_column="converted_price",
    )

    assert out.loc[10, "converted_price"] == pytest.approx(expected)
    assert pd.isna(out.loc[20, "converted_price"])
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-33")
@pytest.mark.requirement("CC-03")
def test_convert_currency_rejects_invalid_rates_currencies_and_columns() -> None:
    """Invalid currencies, case mismatches, and invalid/inconsistent rates raise ValidationError."""
    df = pd.DataFrame(
        {"price": [100.0], "other": [1.0], "flag": [True], "txt": ["100"]}
    )

    with pytest.raises(ValidationError, match="from_currency"):
        convert_currency(
            df,
            column="price",
            from_currency="GBP",  # type: ignore[arg-type]
            to_currency="XOF",
            rate=750.0,
        )
    with pytest.raises(ValidationError, match="from_currency"):
        convert_currency(
            df,
            column="price",
            from_currency="eur",  # type: ignore[arg-type]
            to_currency="XOF",
            rate=655.957,
        )
    with pytest.raises(ValidationError, match="to_currency"):
        convert_currency(
            df,
            column="price",
            from_currency="EUR",
            to_currency="usd",  # type: ignore[arg-type]
            rate=1.08,
        )
    for bad_rate in (
        None,
        0.0,
        -1.5,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        1 + 0j,
    ):
        with pytest.raises(ValidationError, match="rate"):
            convert_currency(
                df,
                column="price",
                from_currency="EUR",
                to_currency="XOF",
                rate=bad_rate,  # type: ignore[arg-type]
            )
    with pytest.raises(ValidationError, match="rate"):
        convert_currency(
            df,
            column="price",
            from_currency="XOF",
            to_currency="XOF",
            rate=2.0,
        )
    with pytest.raises(ValidationError, match="column"):
        convert_currency(
            df, column="flag", from_currency="EUR", to_currency="XOF", rate=655.957
        )
    with pytest.raises(ValidationError, match="column"):
        convert_currency(
            df, column="txt", from_currency="EUR", to_currency="XOF", rate=655.957
        )
    with pytest.raises(ValidationError, match="output_column"):
        convert_currency(
            df,
            column="price",
            from_currency="EUR",
            to_currency="XOF",
            rate=655.957,
            output_column="other",
        )


# ---------------------------------------------------------------------------
# FR-DA-34: to_crop_code
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-34")
@pytest.mark.requirement("CC-04")
def test_to_crop_code_explicit_mapping_missing_and_g4_configuration_error() -> None:
    """Map crops deterministically with explicit mapping and raise ConfigurationError when gated."""
    mapping = {"Maïs   blanc": "0112", "riz": "0113"}
    mapping_snapshot = copy.deepcopy(mapping)
    df = pd.DataFrame(
        {
            "crop": pd.Series(
                ["  MAÏS blanc ", "Riz", None],
                index=["r1", "r2", "r3"],
                dtype="object",
            )
        }
    )
    df_snapshot = df.copy(deep=True)

    out = to_crop_code(df, column="crop", output_column="crop_code", mapping=mapping)
    assert out.loc["r1", "crop_code"] == "0112"
    assert out.loc["r2", "crop_code"] == "0113"
    assert pd.isna(out.loc["r3", "crop_code"])
    assert mapping == mapping_snapshot
    pd.testing.assert_frame_equal(df, df_snapshot)

    # StringDtype preserved
    df_str = pd.DataFrame({"crop": pd.Series(["riz", pd.NA], dtype="string")})
    out_str = to_crop_code(df_str, column="crop", mapping=mapping)
    assert isinstance(out_str["crop"].dtype, pd.StringDtype)
    assert out_str.loc[0, "crop"] == "0113"
    assert pd.isna(out_str.loc[1, "crop"])

    # G4 / DE-3 open -> mapping=None raises ConfigurationError
    with pytest.raises(ConfigurationError) as exc_g4:
        to_crop_code(df, column="crop")
    assert exc_g4.value.key == "crops_reference"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-34")
@pytest.mark.requirement("CC-03")
def test_to_crop_code_rejects_unknown_crops_collisions_and_invalid_mappings() -> None:
    """Unknown crops (no fuzzy fallback), blank entries, and colliding keys raise ValidationError."""
    df = pd.DataFrame({"crop": ["maize", "unknown_crop"], "num": [1, 2]})

    with pytest.raises(ValidationError, match="column"):
        to_crop_code(df, column="crop", mapping={"maize": "0112"})
    with pytest.raises(ValidationError, match="column"):
        to_crop_code(df, column="crop", mapping={})
    with pytest.raises(ValidationError, match="column"):
        to_crop_code(df, column="num", mapping={"maize": "0112"})
    with pytest.raises(ValidationError, match="mapping"):
        to_crop_code(df, column="crop", mapping=[("maize", "0112")])  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="mapping"):
        to_crop_code(df, column="crop", mapping={"Maïs": "0112", "mais": "0112"})
    with pytest.raises(ValidationError, match="mapping"):
        to_crop_code(df, column="crop", mapping={"maize": "   "})
    with pytest.raises(ValidationError, match="mapping"):
        to_crop_code(df, column="crop", mapping={"   ": "0112"})

    # All-null column with empty mapping succeeds
    all_null = pd.DataFrame({"crop": pd.Series([None, None], dtype="object")})
    out_null = to_crop_code(all_null, column="crop", mapping={})
    assert out_null["crop"].isna().all()


# ---------------------------------------------------------------------------
# FR-DA-35: to_market
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-35")
@pytest.mark.requirement("CC-04")
@pytest.mark.requirement("CC-15")
def test_to_market_explicit_reference_unknown_warning_and_g4_configuration_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Normalize known markets, attach market_lat/market_lon, warn on unknown, stay silent on NA."""
    ref = {
        "Cotonou": {
            "name": "Cotonou",
            "lat": 6.37,
            "lon": 2.43,
            "department": "Littoral",
        },
        "Parakou": {"name": "Parakou", "lat": 9.34, "lon": 2.63},
    }
    ref_snapshot = copy.deepcopy(ref)
    df = pd.DataFrame(
        {
            "market": pd.Series(
                ["  cotonou ", "UnknownMarket", None],
                index=["m0", "m1", "m2"],
                dtype="object",
            )
        }
    )
    df_snapshot = df.copy(deep=True)

    with caplog.at_level(logging.WARNING, logger="kadi"):
        out = to_market(
            df,
            column="market",
            output_column="market_norm",
            reference=ref,
        )

    assert out.loc["m0", "market_norm"] == "Cotonou"
    assert out.loc["m0", "market_lat"] == pytest.approx(6.37)
    assert out.loc["m0", "market_lon"] == pytest.approx(2.43)
    assert pd.isna(out.loc["m1", "market_norm"])
    assert pd.isna(out.loc["m1", "market_lat"])
    assert pd.isna(out.loc["m1", "market_lon"])
    assert pd.isna(out.loc["m2", "market_norm"])
    assert pd.isna(out.loc["m2", "market_lat"])
    assert pd.isna(out.loc["m2", "market_lon"])
    assert ref == ref_snapshot
    pd.testing.assert_frame_equal(df, df_snapshot)

    assert len(caplog.records) == 1
    assert "1 unknown market" in caplog.records[0].getMessage()
    assert "UnknownMarket" not in caplog.records[0].getMessage()

    # Missing-only input emits zero warnings
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="kadi"):
        out_na = to_market(
            pd.DataFrame({"market": pd.Series([None, None], dtype="object")}),
            column="market",
            reference=ref,
        )
    assert len(caplog.records) == 0
    assert out_na["market_lat"].isna().all()

    # G4 / DE-3 open -> reference=None raises ConfigurationError
    with pytest.raises(ConfigurationError) as exc_g4:
        to_market(df, column="market")
    assert exc_g4.value.key == "markets_reference"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-35")
@pytest.mark.requirement("CC-03")
def test_to_market_validates_reference_schema_and_column_collisions() -> None:
    """Malformed references and existing market_lat/market_lon columns raise ValidationError."""
    valid_ref = {"cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43}}
    df = pd.DataFrame({"market": ["cotonou"]})

    with pytest.raises(ValidationError, match="df"):
        to_market(
            pd.DataFrame({"market": ["cotonou"], "market_lat": [0.0]}),
            column="market",
            reference=valid_ref,
        )
    with pytest.raises(ValidationError, match="output_column"):
        to_market(df, column="market", output_column="market_lon", reference=valid_ref)
    with pytest.raises(ValidationError, match="reference"):
        to_market(df, column="market", reference="bad")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="reference"):
        to_market(
            df,
            column="market",
            reference={
                "Cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43},
                "cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43},
            },
        )
    with pytest.raises(ValidationError, match="reference"):
        to_market(
            df,
            column="market",
            reference={"cotonou": {"name": "", "lat": 6.37, "lon": 2.43}},
        )
    with pytest.raises(ValidationError, match="reference"):
        to_market(
            df,
            column="market",
            reference={"cotonou": {"name": "Cotonou", "lat": 95.0, "lon": 2.43}},
        )
    with pytest.raises(ValidationError, match="reference"):
        to_market(
            df,
            column="market",
            reference={"cotonou": {"name": "Cotonou", "lat": True, "lon": 2.43}},
        )
    with pytest.raises(ValidationError, match="reference"):
        to_market(
            df,
            column="market",
            reference={"cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 181.0}},
        )


# ---------------------------------------------------------------------------
# FR-DA-36 & ADR-0009: add_geometry
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-36")
def test_add_geometry_creates_wgs84_lon_lat_points_and_preserves_missing() -> None:
    """Create Point(lon, lat) in EPSG:4326 order and set None on incomplete rows."""
    df = pd.DataFrame(
        {
            "lat": [6.37, np.nan, 9.34, np.nan],
            "lon": [2.43, 2.0, np.nan, np.nan],
        },
        index=["p0", "p1", "p2", "p3"],
    )
    snapshot = df.copy(deep=True)

    out = add_geometry(df, lat_col="lat", lon_col="lon", geometry_col="geom")

    pt = out.loc["p0", "geom"]
    assert pt.x == pytest.approx(2.43)
    assert pt.y == pytest.approx(6.37)
    assert out.loc["p1", "geom"] is None
    assert out.loc["p2", "geom"] is None
    assert out.loc["p3", "geom"] is None
    assert list(out.index) == ["p0", "p1", "p2", "p3"]
    pd.testing.assert_frame_equal(df, snapshot)

    # Empty DataFrame
    empty = pd.DataFrame(
        {"lat": pd.Series([], dtype="float64"), "lon": pd.Series([], dtype="float64")}
    )
    out_empty = add_geometry(empty, lat_col="lat", lon_col="lon")
    assert len(out_empty) == 0
    assert "geometry" in out_empty.columns


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-36")
@pytest.mark.requirement("CC-03")
def test_add_geometry_rejects_invalid_columns_collisions_and_out_of_wgs84() -> None:
    """Invalid columns, collisions, non-finite values, and out-of-WGS84 coords raise ValidationError."""
    df = pd.DataFrame(
        {
            "lat": [6.37],
            "lon": [2.43],
            "geometry": ["existing"],
            "flag": [True],
            "cplx": pd.Series([6.37 + 1j], dtype="complex128"),
            "txt": ["6.37"],
        }
    )

    with pytest.raises(ValidationError, match="lon_col"):
        add_geometry(df, lat_col="lat", lon_col="lat", geometry_col="g")
    with pytest.raises(ValidationError, match="geometry_col"):
        add_geometry(df, lat_col="lat", lon_col="lon", geometry_col="geometry")
    with pytest.raises(ValidationError, match="geometry_col"):
        add_geometry(df, lat_col="lat", lon_col="lon", geometry_col="   ")
    with pytest.raises(ValidationError, match="lat_col"):
        add_geometry(df, lat_col="flag", lon_col="lon", geometry_col="g")
    with pytest.raises(ValidationError, match="lat_col"):
        add_geometry(df, lat_col="cplx", lon_col="lon", geometry_col="g")
    with pytest.raises(ValidationError, match="lat_col"):
        add_geometry(df, lat_col="txt", lon_col="lon", geometry_col="g")

    with pytest.raises(ValidationError, match="lat_col"):
        add_geometry(
            pd.DataFrame({"lat": [91.0], "lon": [2.0]}),
            lat_col="lat",
            lon_col="lon",
        )
    with pytest.raises(ValidationError, match="lon_col"):
        add_geometry(
            pd.DataFrame({"lat": [6.0], "lon": [-181.0]}),
            lat_col="lat",
            lon_col="lon",
        )
    with pytest.raises(ValidationError, match="lat_col"):
        add_geometry(
            pd.DataFrame({"lat": [float("inf")], "lon": [2.0]}),
            lat_col="lat",
            lon_col="lon",
        )


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-36")
@pytest.mark.requirement("CC-04")
def test_add_geometry_missing_shapely_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulated absence of Shapely raises ConfigurationError with key and extra (ADR-0009)."""
    real_import = builtins.__import__

    def _blocked_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "shapely" or name.startswith("shapely."):
            raise ImportError("Simulated missing shapely")
        return real_import(name, *args, **kwargs)

    for mod_name in list(sys.modules):
        if mod_name == "shapely" or mod_name.startswith("shapely."):
            monkeypatch.delitem(sys.modules, mod_name, raising=False)
    monkeypatch.setattr(builtins, "__import__", _blocked_import)

    df = pd.DataFrame({"lat": [6.37], "lon": [2.43]})
    with pytest.raises(ConfigurationError) as exc_info:
        add_geometry(df, lat_col="lat", lon_col="lon")

    assert exc_info.value.key == "shapely"
    assert exc_info.value.extra == "geospatial"
    assert isinstance(exc_info.value.__cause__, ImportError)
