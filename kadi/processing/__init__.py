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
    "QualityScore",
    "ValidationReport",
    "check_coordinates",
    "check_ranges",
    "check_reference",
    "check_schema",
    "check_unique",
    "clean",
    "drop_duplicates",
    "drop_outliers",
    "impute",
    "normalize_text",
    "parse_dates",
    "score",
    "strip_chars",
    "validate",
]
