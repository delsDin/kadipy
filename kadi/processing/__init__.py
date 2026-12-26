"""Pure in-memory tabular data processing utilities for KadiPy 2.0.0.

This package replaces legacy ``kadi.kidas`` transformations with pure,
non-mutating functions (ADR-0003, ADR-0004). Exports are exposed progressively
as Phase 3 lots are delivered; no placeholder functions are advertised in
``__all__``.
"""

from __future__ import annotations

from kadi.processing.clean import (
    CleaningReport,
    OutlierResult,
    clean,
    drop_duplicates,
    drop_outliers,
    impute,
    normalize_text,
    parse_dates,
    strip_chars,
)
from kadi.processing.normalize import (
    add_geometry,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
    to_market,
)
from kadi.processing.pipeline import (
    Pipeline,
    PipelineCachePort,
    PipelineReport,
    PipelineResult,
    PipelineStep,
    StepReport,
)
from kadi.processing.validate import (
    CheckResult,
    QualityScore,
    ValidationReport,
    check_coordinates,
    check_ranges,
    check_reference,
    check_schema,
    check_unique,
    score,
    validate,
)

__all__ = [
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
