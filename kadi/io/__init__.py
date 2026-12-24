"""Input and output readers and writers for KadiPy 2.0.0.

This package exposes purely functional I/O utilities decoupled from domain
modules and legacy ``kadi.kidas`` sources (ADR-0002, ADR-0004).

Exports are exposed progressively as Phase 3 lots are delivered; no placeholder
functions are advertised in ``__all__``.
"""

from __future__ import annotations

from kadi.io.csv import read_csv, write_csv
from kadi.io.excel import list_sheets, read_excel, write_excel
from kadi.io.json import JsonOrient, read_json, write_json
from kadi.io.netcdf import read_netcdf, write_netcdf

__all__ = [
    "JsonOrient",
    "list_sheets",
    "read_csv",
    "read_excel",
    "read_json",
    "read_netcdf",
    "write_csv",
    "write_excel",
    "write_json",
    "write_netcdf",
]
