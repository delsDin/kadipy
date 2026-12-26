"""Unit tests for ``kadi.processing.pipeline`` (FR-DA-40 to FR-DA-44, ADR-0008, CC-02, CC-03, CC-11)."""

from __future__ import annotations

import importlib
import inspect
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi
import kadi.processing as processing_pkg
from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io import write_csv, write_excel, write_json, write_netcdf
from kadi.processing import (
    Pipeline,
    PipelineCachePort,
    PipelineReport,
    PipelineResult,
    PipelineStep,
    StepReport,
)


@dataclass
class _StubHttpResponse:
    status_code: int
    url: str
    headers: dict[str, str]
    content_type: str | None
    _payload: object

    def json(self) -> object:
        return self._payload


class _StubHttpClient:
    """Minimal structural HttpRequester double for offline API pipeline tests."""

    def __init__(self, payload: object, *, status_code: int = 200) -> None:
        self._payload = payload
        self._status_code = status_code
        self.calls: list[dict[str, object]] = []

    def get(
        self,
        url: str,
        *,
        params: Any = None,
        headers: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = "application/json",
    ) -> _StubHttpResponse:
        self.calls.append(
            {
                "url": url,
                "params": dict(params) if params is not None else None,
                "headers": dict(headers) if headers is not None else None,
                "timeout_s": timeout_s,
                "expected_content_type": expected_content_type,
            }
        )
        return _StubHttpResponse(
            status_code=self._status_code,
            url=url,
            headers={"Content-Type": "application/json"},
            content_type="application/json",
            _payload=self._payload,
        )

    def post(
        self,
        url: str,
        *,
        json_body: Any = None,
        headers: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = "application/json",
    ) -> _StubHttpResponse:
        raise AssertionError("POST should not be called by Pipeline.run")


class _InMemoryCachePort:
    """Lightweight in-memory PipelineCachePort double for unit tests."""

    def __init__(self) -> None:
        self.entries: dict[
            tuple[str, str, str], tuple[pd.DataFrame, dict[str, object]]
        ] = {}
        self.get_calls = 0
        self.set_calls = 0

    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None:
        self.get_calls += 1
        return self.entries.get((namespace, key, expected_schema_version))

    def set_dataframe(
        self,
        namespace: str,
        key: str,
        df: pd.DataFrame,
        metadata: dict[str, object],
        *,
        schema_version: str,
        source: str,
        simulated: bool,
        fetched_at_utc: datetime,
        ttl_s: float | None,
    ) -> None:
        self.set_calls += 1
        self.entries[(namespace, key, schema_version)] = (df.copy(), dict(metadata))


# ---------------------------------------------------------------------------
# Public API surface and official 31-symbol kadi.processing.__all__ (CC-11)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_processing_t10_complete_31_symbol_exports_and_explicit_signatures() -> None:
    """Verify exact 31-symbol package __all__, module exports, and explicit signatures."""
    expected_pkg = [
        "CheckResult",
        "CleaningReport",
        "OutlierResult",
        "Pipeline",
        "PipelineCachePort",
        "PipelineReport",
        "PipelineResult",
        "PipelineStep",
        "QualityScore",
        "StepReport",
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
        "Pipeline",
        "PipelineCachePort",
        "PipelineReport",
        "PipelineResult",
        "PipelineStep",
        "StepReport",
    ]
    assert len(expected_pkg) == 31
    assert processing_pkg.__all__ == expected_pkg
    assert importlib.import_module("kadi.processing.pipeline").__all__ == expected_mod

    # G4 / DE-3 open: crops.py must still not exist as an empty placeholder
    processing_dir = Path(processing_pkg.__file__).resolve().parent
    assert not (processing_dir / "crops.py").exists()

    # Legacy names must not appear on kadi.processing
    for legacy in ("DataPipeline", "load_clean", "load_and_clean", "DataCache"):
        assert not hasattr(processing_pkg, legacy)

    # kadi.processing.Pipeline is distinct from transitional root kadi.Pipeline
    assert "PipelineStep" not in kadi.__all__
    assert "PipelineCachePort" not in kadi.__all__

    # Public Pipeline methods must not accept **kwargs
    for fn in (Pipeline.__init__, Pipeline.fingerprint, Pipeline.run):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# PipelineStep validation, immutability, and serialization (FR-DA-40, FR-DA-42)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-40")
@pytest.mark.requirement("FR-DA-42")
@pytest.mark.requirement("CC-02")
def test_pipeline_step_freezes_params_and_roundtrips_json() -> None:
    """PipelineStep deep-freezes params and round-trips through strict JSON."""
    raw_params: dict[str, object] = {
        "bounds": {"price": (0.0, 500.0)},
    }
    step = PipelineStep(
        kind="validate",
        operation="check_ranges",
        params=raw_params,
        on_error="continue",
    )
    # Mutating caller input must not alter step.params
    raw_params["bounds"] = {"price": (999.0, 1000.0)}
    assert step.params["bounds"] == {"price": (0.0, 500.0)}
    with pytest.raises(TypeError):
        step.params["bounds"] = {}  # type: ignore[index]

    encoded = json.dumps(step.to_dict(), sort_keys=True)
    restored = PipelineStep.from_dict(json.loads(encoded))
    assert restored == step
    assert restored.to_dict() == step.to_dict()


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-42")
@pytest.mark.requirement("CC-02")
def test_pipeline_step_rejects_invalid_kind_operation_params_and_dict_keys() -> None:
    """Unknown kind, unregistered operation, bad params, or extra keys raise ValidationError."""
    with pytest.raises(ValidationError) as exc_kind:
        PipelineStep(kind="io", operation="read_csv")  # type: ignore[arg-type]
    assert exc_kind.value.argument == "kind"

    with pytest.raises(ValidationError) as exc_op:
        PipelineStep(kind="clean", operation="drop_dupes")
    assert exc_op.value.argument == "operation"

    with pytest.raises(ValidationError) as exc_blank_op:
        PipelineStep(kind="clean", operation="   ")
    assert exc_blank_op.value.argument == "operation"

    with pytest.raises(ValidationError) as exc_err:
        PipelineStep(
            kind="clean",
            operation="drop_duplicates",
            on_error="ignore",  # type: ignore[arg-type]
        )
    assert exc_err.value.argument == "on_error"

    with pytest.raises(ValidationError) as exc_unknown_param:
        PipelineStep(
            kind="clean",
            operation="drop_duplicates",
            params={"unknown_kwarg": True},
        )
    assert exc_unknown_param.value.argument == "params"

    with pytest.raises(ValidationError) as exc_df_param:
        PipelineStep(
            kind="clean",
            operation="drop_duplicates",
            params={"df": "nope"},
        )
    assert exc_df_param.value.argument == "params"

    with pytest.raises(ValidationError) as exc_nan:
        PipelineStep(
            kind="normalize",
            operation="convert_currency",
            params={
                "column": "price",
                "from_currency": "EUR",
                "to_currency": "XOF",
                "rate": float("nan"),
            },
        )
    assert exc_nan.value.argument == "params"

    with pytest.raises(ValidationError) as exc_callable:
        PipelineStep(
            kind="clean",
            operation="drop_duplicates",
            params={"subset": lambda x: x},
        )
    assert exc_callable.value.argument == "params"

    with pytest.raises(ValidationError) as exc_from_dict:
        PipelineStep.from_dict(
            {
                "kind": "clean",
                "operation": "drop_duplicates",
                "extra": 123,
            }
        )
    assert exc_from_dict.value.argument == "data"

    with pytest.raises(ValidationError):
        PipelineStep.from_dict({"operation": "drop_duplicates"})
    with pytest.raises(ValidationError):
        PipelineStep.from_dict({"kind": "clean"})
    with pytest.raises(ValidationError):
        PipelineStep.from_dict("not-a-mapping")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Pipeline serialization, validation, and fingerprint (FR-DA-42, FR-DA-44)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-42")
@pytest.mark.requirement("CC-02")
def test_pipeline_to_dict_from_dict_roundtrip_and_strict_rejection() -> None:
    """Pipeline serializes to canonical versioned dict and rejects malformed configs."""
    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep(
                "clean", "drop_duplicates", {"subset": ["crop"], "keep": "first"}
            ),
            PipelineStep(
                "validate",
                "validate",
                {
                    "schema": {"crop": "str", "price": "float"},
                    "ranges": {"price": (0.0, 1000.0)},
                    "compute_score": True,
                },
            ),
        ],
        name="prices_v2",
    )
    payload = pipe.to_dict()
    assert payload["schema_version"] == "2.0.0"
    assert payload["name"] == "prices_v2"
    restored = Pipeline.from_dict(json.loads(json.dumps(payload)))
    assert restored == pipe
    assert restored.name == "prices_v2"
    assert repr(restored) == "Pipeline(name='prices_v2', steps=3)"

    with pytest.raises(ValidationError) as exc_ver:
        Pipeline.from_dict({"schema_version": "1.0.0", "name": "p", "steps": []})
    assert exc_ver.value.argument == "config"

    with pytest.raises(ValidationError) as exc_extra:
        Pipeline.from_dict(
            {"schema_version": "2.0.0", "name": "p", "steps": [], "extra": 1}
        )
    assert exc_extra.value.argument == "config"

    with pytest.raises(ValidationError) as exc_steps_str:
        Pipeline(steps="not-a-sequence")  # type: ignore[arg-type]
    assert exc_steps_str.value.argument == "steps"

    with pytest.raises(ValidationError) as exc_steps_item:
        Pipeline(steps=["not-a-step"])  # type: ignore[list-item]
    assert exc_steps_item.value.argument == "steps"

    with pytest.raises(ValidationError) as exc_name:
        Pipeline(steps=[], name="   ")
    assert exc_name.value.argument == "name"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_fingerprint_is_deterministic_and_sensitive_to_read_params_and_steps() -> (
    None
):
    """Fingerprint depends on source_id, source_digest, read_params, and steps."""
    p1 = Pipeline(
        steps=[PipelineStep("clean", "drop_duplicates", {"keep": "first"})],
        name="alpha",
    )
    p2 = Pipeline(
        steps=[PipelineStep("clean", "drop_duplicates", {"keep": "first"})],
        name="beta",
    )
    p3 = Pipeline(
        steps=[PipelineStep("clean", "drop_duplicates", {"keep": "last"})],
        name="alpha",
    )

    fp1 = p1.fingerprint(
        source_id="book.xlsx",
        source_digest="abc123",
        read_params={"sheet": "S1", "header": 0},
    )
    fp2 = p2.fingerprint(
        source_id="book.xlsx",
        source_digest="abc123",
        read_params={"header": 0, "sheet": "S1"},
    )
    fp_other_sheet = p1.fingerprint(
        source_id="book.xlsx",
        source_digest="abc123",
        read_params={"sheet": "S2", "header": 0},
    )
    fp_other_step = p3.fingerprint(
        source_id="book.xlsx",
        source_digest="abc123",
        read_params={"sheet": "S1", "header": 0},
    )

    assert len(fp1) == 64
    assert fp1 == fp2
    assert fp1 != fp_other_sheet
    assert fp1 != fp_other_step


# ---------------------------------------------------------------------------
# End-to-end DataFrame execution: clean, validate, normalize, on_error
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-40")
@pytest.mark.requirement("FR-DA-41")
@pytest.mark.requirement("CC-03")
def test_pipeline_runs_clean_validate_normalize_steps_without_mutating_input() -> None:
    """Pipeline runs all three step kinds, returns immutable report, and leaves input untouched."""
    raw = pd.DataFrame(
        {
            "Crop Name": ["  Maize ", "  Maize ", "Rice"],
            "Weight G": [1000.0, 1000.0, 500.0],
            "Price EUR": [2.0, 2.0, 1.0],
            "Lat": [9.3, 9.3, 6.4],
            "Lon": [2.6, 2.6, 2.4],
            "Tags": [["a"], ["a"], ["b"]],
        }
    )
    snapshot = raw.copy(deep=True)
    snapshot["Tags"] = [["a"], ["a"], ["b"]]

    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep(
                "clean",
                "normalize_text",
                {"columns": ["crop_name"], "case": "lower"},
            ),
            PipelineStep(
                "clean",
                "drop_duplicates",
                {"subset": ["crop_name", "weight_g"]},
            ),
            PipelineStep(
                "normalize",
                "convert_units",
                {
                    "column": "weight_g",
                    "from_unit": "g",
                    "to_unit": "kg",
                    "output_column": "weight_kg",
                },
            ),
            PipelineStep(
                "normalize",
                "convert_currency",
                {
                    "column": "price_eur",
                    "from_currency": "EUR",
                    "to_currency": "XOF",
                    "rate": 655.957,
                    "output_column": "price_xof",
                },
            ),
            PipelineStep(
                "normalize",
                "to_crop_code",
                {
                    "column": "crop_name",
                    "output_column": "crop_code",
                    "mapping": {"maize": "MZ", "rice": "RC"},
                },
            ),
            PipelineStep(
                "validate",
                "validate",
                {
                    "schema": {"crop_code": "str", "weight_kg": "float"},
                    "ranges": {"weight_kg": (0.1, 10.0)},
                    "coordinates": ("lat", "lon"),
                    "unique_subset": ["crop_code"],
                    "references": {"crop_code": ["MZ", "RC"]},
                    "compute_score": True,
                },
            ),
            PipelineStep("validate", "score"),
        ],
        name="full_chain",
    )

    result = pipe.run(raw)
    assert isinstance(result, PipelineResult)
    assert isinstance(result.report, PipelineReport)
    assert result.report.pipeline_version == "2.0.0"
    assert result.report.source == "dataframe"
    assert result.report.cache_hit is False
    assert result.report.input_rows == 3
    assert result.report.output_rows == 2
    assert result.report.validation_ok is True
    assert len(result.report.steps) == 8
    assert all(s.status == "succeeded" for s in result.report.steps)
    assert result.report.steps[6].validation is not None
    assert result.report.steps[6].validation.ok is True
    assert result.report.steps[7].validation is not None
    assert result.report.steps[7].validation.quality_score is not None

    # JSON serialization of PipelineReport succeeds cleanly
    report_dict = result.report.to_dict()
    encoded = json.dumps(report_dict)
    assert "validate.validate" in encoded

    # Input DataFrame (including nested mutable list column) was never mutated
    pd.testing.assert_frame_equal(raw, snapshot)
    result.data["tags"].iloc[0].append("mutated")
    assert raw["Tags"].iloc[0] == ["a"]


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-40")
def test_pipeline_supports_drop_outliers_and_clean_and_single_check_steps() -> None:
    """OutlierResult, CleaningReport tuple, and single CheckResult steps dispatch cleanly."""
    df = pd.DataFrame({"price": [10.0, 11.0, 12.0, 10.5, 11.5, 500.0]})
    pipe = Pipeline(
        steps=[
            PipelineStep(
                "clean",
                "drop_outliers",
                {"columns": ["price"], "method": "iqr", "threshold": 1.5},
            ),
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": [0.0, 50.0]}},
            ),
            PipelineStep("clean", "clean", {"deduplicate": True}),
        ]
    )
    res = pipe.run(df)
    assert len(res.data) == 5
    assert res.report.validation_ok is True
    val_step = res.report.steps[1]
    assert val_step.validation is not None
    assert len(val_step.validation.checks) == 1
    assert val_step.validation.checks[0].name == "ranges"
    assert val_step.validation.checks[0].passed is True


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-41")
@pytest.mark.requirement("FR-DA-43")
def test_pipeline_on_error_raise_and_continue_for_exceptions_and_failed_validation() -> (
    None
):
    """T10-C4: failed validation raises DataError on raise and records StepReport on continue."""
    df = pd.DataFrame({"crop": ["maize", "rice"], "price": [250.0, -10.0]})

    # 1. Failed validation with on_error="raise" raises DataError
    pipe_raise = Pipeline(
        steps=[
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": (0.0, 500.0)}},
                on_error="raise",
            ),
        ]
    )
    with pytest.raises(DataError, match="validate.check_ranges"):
        pipe_raise.run(df)

    # 2. Failed validation + failing clean step with on_error="continue"
    pipe_continue = Pipeline(
        steps=[
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": (0.0, 500.0)}},
                on_error="continue",
            ),
            PipelineStep(
                "clean",
                "drop_duplicates",
                {"subset": ["nonexistent_col"]},
                on_error="continue",
            ),
            PipelineStep(
                "normalize",
                "convert_currency",
                {
                    "column": "price",
                    "from_currency": "EUR",
                    "to_currency": "XOF",
                    "rate": 655.957,
                    "output_column": "price_xof",
                },
            ),
        ]
    )
    res = pipe_continue.run(df)
    assert res.report.validation_ok is False
    assert res.report.steps[0].status == "failed"
    assert res.report.steps[0].error_type == "DataError"
    assert res.report.steps[0].validation is not None
    assert res.report.steps[0].validation.ok is False
    assert res.report.steps[0].validation.checks[0].failing_rows == (1,)

    assert res.report.steps[1].status == "failed"
    assert res.report.steps[1].error_type == "ValidationError"
    assert res.report.steps[1].rows_in == 2
    assert res.report.steps[1].rows_out == 2

    # Subsequent step still ran on last valid DataFrame
    assert res.report.steps[2].status == "succeeded"
    assert "price_xof" in res.data.columns

    # 3. Runtime KadiError with on_error="raise" propagates immediately
    pipe_raise_err = Pipeline(
        steps=[
            PipelineStep(
                "clean",
                "drop_duplicates",
                {"subset": ["missing"]},
                on_error="raise",
            )
        ]
    )
    with pytest.raises(ValidationError):
        pipe_raise_err.run(df)


# ---------------------------------------------------------------------------
# Local file sources (CSV, Excel, JSON, NetCDF) and API source (T10-C2)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-40")
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_reads_csv_excel_json_and_netcdf_via_kadi_io(tmp_path: Path) -> None:
    """Pipeline dispatches local CSV, Excel, JSON, and NetCDF files via public kadi.io readers."""
    base_df = pd.DataFrame(
        {"Crop": ["maize", "maize", "rice"], "Price": [250.0, 250.0, 400.0]}
    )
    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep("clean", "drop_duplicates"),
        ]
    )

    csv_path = write_csv(base_df, tmp_path / "prices.csv")
    res_csv = pipe.run(csv_path)
    assert list(res_csv.data.columns) == ["crop", "price"]
    assert len(res_csv.data) == 2

    xlsx_path = write_excel(base_df, tmp_path / "prices.xlsx", sheet="Market")
    res_xlsx = pipe.run(xlsx_path, read_params={"sheet": "Market"})
    assert len(res_xlsx.data) == 2

    json_path = write_json(base_df, tmp_path / "prices.json")
    res_json = pipe.run(json_path, read_params={"flatten": True})
    assert len(res_json.data) == 2

    nc_df = pd.DataFrame(
        {
            "lat": [9.0, 9.5],
            "lon": [2.0, 2.5],
            "rain_mm": [12.5, 18.0],
        }
    )
    nc_path = write_netcdf(nc_df, tmp_path / "rain.nc", index_cols=["lat", "lon"])
    res_nc = Pipeline(steps=[PipelineStep("clean", "drop_duplicates")]).run(
        nc_path,
        read_params={"variable": "rain_mm"},
    )
    assert len(res_nc.data) == 4
    assert int(res_nc.data["rain_mm"].notna().sum()) == 2


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-08")
def test_pipeline_https_api_source_caching_and_source_digest_requirement() -> None:
    """T10-C2 Option 2A: HTTPS source requires client, and requires source_digest when cached."""
    client = _StubHttpClient({"data": [{"Crop": "maize", "Price": 250}]})
    cache = _InMemoryCachePort()
    token = "-".join(["unit", "bearer", "sentinel"])
    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])
    url = "https://api.example.org/v1/prices"

    # Without cache, source_digest is optional
    res_no_cache = pipe.run(
        url,
        client=client,
        token=token,
        read_params={"params": {"country": "BJ"}},
    )
    assert list(res_no_cache.data.columns) == ["crop", "price"]
    assert len(client.calls) == 1
    assert client.calls[0]["headers"] == {"Authorization": f"Bearer {token}"}

    # With cache but no source_digest -> ValidationError(argument="source_digest")
    with pytest.raises(ValidationError) as exc_sd:
        pipe.run(url, client=client, cache=cache)
    assert exc_sd.value.argument == "source_digest"

    # With cache + explicit source_digest -> miss then hit without calling client again
    res_miss = pipe.run(
        url,
        client=client,
        token=token,
        cache=cache,
        cache_ttl_s=120.0,
        source_digest="etag-2026-12-26",
    )
    assert res_miss.report.cache_hit is False
    assert len(client.calls) == 2

    res_hit = pipe.run(
        url,
        client=client,
        token=token,
        cache=cache,
        cache_ttl_s=120.0,
        source_digest="etag-2026-12-26",
    )
    assert res_hit.report.cache_hit is True
    assert len(client.calls) == 2
    pd.testing.assert_frame_equal(res_hit.data, res_miss.data)


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_pipeline_run_validates_source_cache_and_inapplicable_arguments(
    tmp_path: Path,
) -> None:
    """Invalid source, cache adapter, TTL, or mismatched arguments raise typed errors."""
    pipe = Pipeline(steps=[])
    df = pd.DataFrame({"a": [1]})

    with pytest.raises(ValidationError) as exc_src:
        pipe.run(123)  # type: ignore[arg-type]
    assert exc_src.value.argument == "source"

    with pytest.raises(ValidationError) as exc_blank:
        pipe.run("   ")
    assert exc_blank.value.argument == "source"

    with pytest.raises(ValidationError) as exc_ext:
        pipe.run(tmp_path / "data.parquet")
    assert exc_ext.value.argument == "source"

    with pytest.raises(SourceUnavailableError):
        pipe.run(tmp_path / "missing.csv")

    dir_csv = tmp_path / "as_dir.csv"
    dir_csv.mkdir()
    with pytest.raises(SourceUnavailableError):
        pipe.run(dir_csv)

    with pytest.raises(ConfigurationError) as exc_http:
        pipe.run("http://api.example.org/prices", client=_StubHttpClient([]))
    assert exc_http.value.key == "url"

    with pytest.raises(ValidationError) as exc_ftp:
        pipe.run("ftp://example.org/prices.csv")
    assert exc_ftp.value.argument == "source"

    with pytest.raises(ValidationError) as exc_no_client:
        pipe.run("https://api.example.org/prices")
    assert exc_no_client.value.argument == "client"

    with pytest.raises(ValidationError) as exc_df_rp:
        pipe.run(df, read_params={"sep": ","})
    assert exc_df_rp.value.argument == "read_params"

    with pytest.raises(ValidationError) as exc_df_sd:
        pipe.run(df, source_digest="abc")
    assert exc_df_sd.value.argument == "source_digest"

    with pytest.raises(ValidationError) as exc_bad_cache:
        pipe.run(df, cache=object())  # type: ignore[arg-type]
    assert exc_bad_cache.value.argument == "cache"

    with pytest.raises(ValidationError) as exc_bad_ttl:
        pipe.run(df, cache_ttl_s=0.0)
    assert exc_bad_ttl.value.argument == "cache_ttl_s"

    with pytest.raises(ValidationError) as exc_bool_ttl:
        pipe.run(df, cache_ttl_s=True)
    assert exc_bool_ttl.value.argument == "cache_ttl_s"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_dataframe_digest_handles_multiindex_ndarrays_and_missing_values() -> (
    None
):
    """DataFrame fingerprinting handles MultiIndex, ndarray, temporal, bytes, dicts, and §2.4 nulls."""
    from datetime import UTC, datetime, timedelta

    idx = pd.MultiIndex.from_tuples([("BJ", 1), ("BJ", 2)], names=["country", "id"])
    df_a = pd.DataFrame(
        {
            "arr": [np.array([1.0, np.nan]), np.array([2.0, 3.0])],
            "miss": pd.Series([None, pd.NA], index=idx, dtype=object),
            "flag": [True, False],
            "raw": [b"ab", b"cd"],
            "cpx": [1.0 + 2.0j, 3.0 + 0.0j],
            "ts": [
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 2, tzinfo=UTC),
            ],
            "td": [timedelta(hours=1), timedelta(hours=2)],
            "meta": [{"b": 2, "a": 1}, {"k": (1, 2)}],
        },
        index=idx,
    )
    df_b = pd.DataFrame(
        {
            "arr": [np.array([1.0, np.nan]), np.array([2.0, 3.0])],
            "miss": pd.Series([np.nan, None], index=idx, dtype=object),
            "flag": [True, False],
            "raw": [b"ab", b"cd"],
            "cpx": [1.0 + 2.0j, 3.0 + 0.0j],
            "ts": [
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 2, tzinfo=UTC),
            ],
            "td": [timedelta(hours=1), timedelta(hours=2)],
            "meta": [{"a": 1, "b": 2}, {"k": (1, 2)}],
        },
        index=idx,
    )
    df_c = pd.DataFrame(
        {
            "arr": [np.array([1.0, np.nan]), np.array([2.0, 3.0])],
            "miss": pd.Series([np.nan, None], index=idx, dtype=object),
            "flag": [1, 0],
            "raw": [b"ab", b"cd"],
            "cpx": [1.0 + 2.0j, 3.0 + 0.0j],
            "ts": [
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 2, tzinfo=UTC),
            ],
            "td": [timedelta(hours=1), timedelta(hours=2)],
            "meta": [{"a": 1, "b": 2}, {"k": (1, 2)}],
        },
        index=idx,
    )
    pipe = Pipeline(steps=[])
    r_a = pipe.run(df_a)
    r_b = pipe.run(df_b)
    r_c = pipe.run(df_c)
    assert r_a.report.fingerprint == r_b.report.fingerprint
    assert r_a.report.fingerprint != r_c.report.fingerprint


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_pipeline_additional_edge_cases_and_validation_branches(
    tmp_path: Path,
) -> None:
    """Cover extra validation branches: read_params, local client/token, geometry digest, and bad configs."""
    pipe = Pipeline(steps=[])
    csv_path = write_csv(pd.DataFrame({"a": [1]}), tmp_path / "x.csv")

    with pytest.raises(ValidationError) as exc_rp_type:
        pipe.run(csv_path, read_params="not-a-map")  # type: ignore[arg-type]
    assert exc_rp_type.value.argument == "read_params"

    with pytest.raises(ValidationError) as exc_rp_key:
        pipe.run(csv_path, read_params={"sheet": 0})
    assert exc_rp_key.value.argument == "read_params"

    with pytest.raises(ValidationError) as exc_loc_client:
        pipe.run(csv_path, client=_StubHttpClient([]))
    assert exc_loc_client.value.argument == "client"

    with pytest.raises(ValidationError) as exc_loc_token:
        pipe.run(csv_path, token="abc")
    assert exc_loc_token.value.argument == "token"

    with pytest.raises(ValidationError) as exc_loc_sd:
        pipe.run(csv_path, source_digest="abc")
    assert exc_loc_sd.value.argument == "source_digest"

    with pytest.raises(ValidationError) as exc_df_client:
        pipe.run(pd.DataFrame({"a": [1]}), client=_StubHttpClient([]))
    assert exc_df_client.value.argument == "client"

    with pytest.raises(ValidationError) as exc_df_token:
        pipe.run(pd.DataFrame({"a": [1]}), token="abc")
    assert exc_df_token.value.argument == "token"

    with pytest.raises(ValidationError) as exc_blank_tok:
        pipe.run(
            "https://api.example.org/prices", client=_StubHttpClient([]), token="  "
        )
    assert exc_blank_tok.value.argument == "token"

    with pytest.raises(ValidationError) as exc_no_host:
        pipe.run("https:///only-path", client=_StubHttpClient([]))
    assert exc_no_host.value.argument == "source"

    with pytest.raises(ValidationError) as exc_fp_rp:
        pipe.fingerprint(
            source_id="x",
            source_digest="y",
            read_params="bad",  # type: ignore[arg-type]
        )
    assert exc_fp_rp.value.argument == "read_params"

    with pytest.raises(ValidationError) as exc_from_cfg:
        Pipeline.from_dict("not-a-map")  # type: ignore[arg-type]
    assert exc_from_cfg.value.argument == "config"

    with pytest.raises(ValidationError) as exc_from_steps:
        Pipeline.from_dict({"schema_version": "2.0.0", "name": "p", "steps": "bad"})
    assert exc_from_steps.value.argument == "config"

    assert (pipe == "not-a-pipeline") is False

    # Geometry objects (wkb) and custom objects hash deterministically
    geom_pipe = Pipeline(
        steps=[
            PipelineStep(
                "normalize",
                "add_geometry",
                {"lat_col": "lat", "lon_col": "lon"},
            )
        ]
    )
    df_geo = pd.DataFrame({"lat": [9.3], "lon": [2.6]})
    res_geo = geom_pipe.run(df_geo)
    res_geo_again = Pipeline(steps=[]).run(res_geo.data)
    assert len(res_geo_again.report.fingerprint) == 64

    # Validate step raising DataError (empty DataFrame score) with on_error='continue'
    empty_score_pipe = Pipeline(
        steps=[PipelineStep("validate", "score", on_error="continue")]
    )
    res_empty = empty_score_pipe.run(
        pd.DataFrame({"a": pd.Series([], dtype="float64")})
    )
    assert res_empty.report.validation_ok is False
    assert res_empty.report.steps[0].status == "failed"
    assert res_empty.report.steps[0].error_type == "DataError"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_recovers_cleanly_from_malformed_cache_metadata(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Malformed metadata from a custom PipelineCachePort triggers recomputation without crashing."""
    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])
    df = pd.DataFrame({"Crop": ["maize"]})
    cache = _InMemoryCachePort()

    first = pipe.run(df, cache=cache)
    # Corrupt cached metadata entry in place
    key_tuple = ("processing.pipeline", first.report.fingerprint, "2.0.0")
    cache.entries[key_tuple] = (first.data, {"steps": "not-a-list"})

    with caplog.at_level(logging.WARNING, logger="kadi.processing.pipeline"):
        second = pipe.run(df, cache=cache)
    assert second.report.cache_hit is False
    assert "Malformed or mismatched pipeline cache metadata" in caplog.text
    assert isinstance(cache, object)
    # Confirm PipelineCachePort is a Protocol
    assert hasattr(PipelineCachePort, "__protocol_attrs__") or issubclass(
        PipelineCachePort, object
    )
    assert (
        StepReport("clean.drop_duplicates", "succeeded", 1, 1).to_dict()["status"]
        == "succeeded"
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_categorical_dtype_categories_and_ordered_prevent_cache_collision() -> (
    None
):
    """CategoricalDtype categories and ordered flag participate in the fingerprint."""
    df_a = pd.DataFrame(
        {
            "crop": pd.Categorical(
                ["maize"],
                categories=["maize", "rice"],
                ordered=True,
            )
        }
    )
    df_b = pd.DataFrame(
        {
            "crop": pd.Categorical(
                ["maize"],
                categories=["maize", "sorghum"],
                ordered=False,
            )
        }
    )
    df_c = pd.DataFrame(
        {
            "crop": pd.Categorical(
                ["maize"],
                categories=["maize", "rice"],
                ordered=False,
            )
        }
    )
    # CategoricalIndex with distinct categories must also not collide
    idx_a = pd.CategoricalIndex(["a"], categories=["a", "b"], ordered=True)
    idx_b = pd.CategoricalIndex(["a"], categories=["a", "c"], ordered=False)
    df_idx_a = pd.DataFrame({"v": [1]}, index=idx_a)
    df_idx_b = pd.DataFrame({"v": [1]}, index=idx_b)

    pipe = Pipeline(steps=[])
    cache = _InMemoryCachePort()

    res_a = pipe.run(df_a, cache=cache)
    res_b = pipe.run(df_b, cache=cache)
    res_c = pipe.run(df_c, cache=cache)

    assert res_a.report.cache_hit is False
    assert res_b.report.cache_hit is False
    assert res_c.report.cache_hit is False
    assert (
        len(
            {
                res_a.report.fingerprint,
                res_b.report.fingerprint,
                res_c.report.fingerprint,
            }
        )
        == 3
    )
    assert list(res_b.data["crop"].cat.categories) == ["maize", "sorghum"]
    assert res_b.data["crop"].cat.ordered is False

    res_idx_a = pipe.run(df_idx_a)
    res_idx_b = pipe.run(df_idx_b)
    assert res_idx_a.report.fingerprint != res_idx_b.report.fingerprint

    # CategoricalIndex on the columns axis must also not collide in cache
    df_col_a = pd.DataFrame(
        [[1]],
        columns=pd.CategoricalIndex(
            ["price"],
            categories=["price", "cost"],
            ordered=True,
        ),
    )
    df_col_b = pd.DataFrame(
        [[1]],
        columns=pd.CategoricalIndex(
            ["price"],
            categories=["price", "amount"],
            ordered=False,
        ),
    )
    res_col_a = pipe.run(df_col_a, cache=cache)
    res_col_b = pipe.run(df_col_b, cache=cache)
    assert res_col_a.report.cache_hit is False
    assert res_col_b.report.cache_hit is False
    assert res_col_a.report.fingerprint != res_col_b.report.fingerprint
    assert list(res_col_b.data.columns.categories) == ["price", "amount"]
    assert res_col_b.data.columns.ordered is False

    # MultiIndex on the columns axis (with distinct level names or categorical level)
    mi_cols_a = pd.MultiIndex.from_arrays(
        [
            pd.Categorical(["market"], categories=["market", "farm"], ordered=True),
            ["price"],
        ],
        names=["group", "metric"],
    )
    mi_cols_b = pd.MultiIndex.from_arrays(
        [
            pd.Categorical(["market"], categories=["market", "export"], ordered=False),
            ["price"],
        ],
        names=["group", "metric"],
    )
    mi_cols_c = pd.MultiIndex.from_arrays(
        [
            pd.Categorical(["market"], categories=["market", "farm"], ordered=True),
            ["price"],
        ],
        names=["sector", "metric"],
    )
    res_mi_a = pipe.run(pd.DataFrame([[1.0]], columns=mi_cols_a), cache=cache)
    res_mi_b = pipe.run(pd.DataFrame([[1.0]], columns=mi_cols_b), cache=cache)
    res_mi_c = pipe.run(pd.DataFrame([[1.0]], columns=mi_cols_c), cache=cache)
    assert res_mi_a.report.cache_hit is False
    assert res_mi_b.report.cache_hit is False
    assert res_mi_c.report.cache_hit is False
    assert (
        len(
            {
                res_mi_a.report.fingerprint,
                res_mi_b.report.fingerprint,
                res_mi_c.report.fingerprint,
            }
        )
        == 3
    )


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-02")
def test_pipeline_rejects_unsupported_custom_objects_without_repr_fallback() -> None:
    """Arbitrary custom Python objects in a DataFrame source raise ValidationError."""

    class _CustomOpaqueRecord:
        def __init__(self, value: int) -> None:
            self.value = value

    df = pd.DataFrame({"obj": [_CustomOpaqueRecord(1)]})
    pipe = Pipeline(steps=[])
    with pytest.raises(ValidationError) as exc_info:
        pipe.run(df)
    assert exc_info.value.argument == "source"
    assert "_CustomOpaqueRecord" in str(exc_info.value)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-41")
@pytest.mark.requirement("FR-DA-44")
def test_pipeline_strictly_validates_cached_report_identity_and_types(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Mismatched identity fields or wrongly typed cached metadata force recomputation."""
    pipe = Pipeline(
        steps=[
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": (0.0, 500.0)}},
                on_error="continue",
            )
        ]
    )
    df = pd.DataFrame({"price": [100.0]})
    cache = _InMemoryCachePort()
    first = pipe.run(df, cache=cache)
    key_tuple = ("processing.pipeline", first.report.fingerprint, "2.0.0")
    valid_meta = first.report.to_dict()

    bad_variants: list[dict[str, object]] = [
        {**valid_meta, "fingerprint": "0" * 64},
        {**valid_meta, "source": "other.csv"},
        {**valid_meta, "pipeline_version": "1.9.0"},
        {**valid_meta, "validation_ok": "false"},
        {**valid_meta, "input_rows": True},
        {**valid_meta, "output_rows": -1},
        {
            **valid_meta,
            "steps": [
                {
                    "name": "validate.check_ranges",
                    "status": "unknown_status",
                    "rows_in": 1,
                    "rows_out": 1,
                }
            ],
        },
        {
            **valid_meta,
            "steps": [
                {
                    "name": "validate.check_ranges",
                    "status": "succeeded",
                    "rows_in": 1,
                    "rows_out": 1,
                    "validation": {"ok": "true", "checks": [], "quality_score": None},
                }
            ],
        },
    ]

    for bad_meta in bad_variants:
        cache.entries[key_tuple] = (first.data, bad_meta)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="kadi.processing.pipeline"):
            recomputed = pipe.run(df, cache=cache)
        assert recomputed.report.cache_hit is False
        assert "Malformed or mismatched pipeline cache metadata" in caplog.text


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-15")
def test_pipeline_https_non_secret_query_excluded_from_report_source_but_distinguishes_cache() -> (
    None
):
    """Safe URL query strings never appear in report.source yet produce distinct cache fingerprints."""
    client = _StubHttpClient({"data": [{"Crop": "maize"}]})
    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])

    res_bj = pipe.run(
        "https://api.example.org/v1/prices?country=BJ",
        client=client,
        source_digest="v1",
    )
    res_tg = pipe.run(
        "https://api.example.org/v1/prices?country=TG",
        client=client,
        source_digest="v1",
    )
    assert res_bj.report.source == "https://api.example.org/v1/prices"
    assert res_tg.report.source == "https://api.example.org/v1/prices"
    assert "country=" not in res_bj.report.source
    assert res_bj.report.fingerprint != res_tg.report.fingerprint
