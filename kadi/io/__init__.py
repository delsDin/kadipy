"""Input and output readers and writers for KadiPy 2.0.0.

This package exposes purely functional I/O utilities decoupled from domain
modules and legacy ``kadi.kidas`` sources (ADR-0002, ADR-0004).

Exports are exposed progressively as Phase 3 lots are delivered; no placeholder
functions are advertised in ``__all__``.
"""

from __future__ import annotations

from kadi.io.csv import read_csv, write_csv
from kadi.io.excel import list_sheets, read_excel, write_excel

__all__ = [
    "list_sheets",
    "read_csv",
    "read_excel",
    "write_csv",
    "write_excel",
]
