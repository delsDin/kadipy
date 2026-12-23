"""CSV reader and writer for KadiPy 2.0.0.

Provides purely functional, deterministic CSV ingestion and UTF-8 export
conforming to ``FR-IO-01`` through ``FR-IO-08`` and the contracts defined in
``docs/specifications/contracts/io-contracts.md``.
"""

from __future__ import annotations

import codecs
import csv
import io
import itertools
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Literal, TextIO

import pandas as pd

from kadi.errors import DataError, SourceUnavailableError, ValidationError

__all__ = [
    "read_csv",
    "write_csv",
]

type PathInput = str | os.PathLike[str]

logger = logging.getLogger("kadi.io.csv")

_SAMPLE_BYTES = 65_536
_SAMPLE_HARD_MAX_BYTES = _SAMPLE_BYTES * 2
_SAMPLE_MAX_RECORDS = 50
_CANDIDATE_SEPARATORS: tuple[str, ...] = (",", ";", "\t", "|")
_CP1252_UNASSIGNED_BYTES: frozenset[int] = frozenset({0x81, 0x8D, 0x8F, 0x90, 0x9D})
_DOT_DECIMAL_RE = re.compile(r"^[+-]?\d+\.\d+$")
_COMMA_DECIMAL_RE = re.compile(r"^[+-]?\d+,\d+$")


def _validate_path_input(path: PathInput) -> Path:
    """Validate and convert a caller-supplied path into a ``Path``."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValidationError(
            "path must be a string or os.PathLike[str]",
            argument="path",
        )
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            "path must be a non-empty string path",
            argument="path",
        )
    return Path(raw)


def _validate_non_negative_int(value: object, *, argument: str) -> int:
    """Validate that an argument is a non-boolean non-negative integer."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(
            f"{argument} must be a non-negative integer",
            argument=argument,
        )
    return value


def _validate_encoding_arg(encoding: object) -> str:
    """Validate the ``encoding`` argument before opening the source."""
    if not isinstance(encoding, str) or not encoding.strip():
        raise ValidationError(
            "encoding must be 'auto' or a non-empty codec name",
            argument="encoding",
        )
    if encoding != "auto":
        try:
            codecs.lookup(encoding)
        except LookupError as exc:
            raise ValidationError(
                f"Unknown encoding '{encoding}'",
                argument="encoding",
            ) from exc
    return encoding


def _validate_sep_arg(sep: object) -> str:
    """Validate the ``sep`` argument before opening the source."""
    if not isinstance(sep, str):
        raise ValidationError(
            "sep must be 'auto' or a single-character delimiter",
            argument="sep",
        )
    if sep != "auto" and (len(sep) != 1 or sep in ("\r", "\n")):
        raise ValidationError(
            "sep must be 'auto' or a single character other than CR/LF",
            argument="sep",
        )
    return sep


def _validate_decimal_arg(decimal: object, *, sep: str) -> Literal["auto", ".", ","]:
    """Validate the ``decimal`` argument and check conflict with explicit ``sep``."""
    if decimal not in ("auto", ".", ","):
        raise ValidationError(
            "decimal must be one of 'auto', '.', or ','",
            argument="decimal",
        )
    if sep == "," and decimal == ",":
        raise ValidationError(
            "decimal separator cannot be ',' when column separator is ','",
            argument="decimal",
        )
    return decimal


def _ensure_readable_file(file_path: Path) -> None:
    """Ensure ``file_path`` exists and is not a directory."""
    if not file_path.exists():
        raise SourceUnavailableError(
            f"CSV file not found: '{file_path}'",
            source=str(file_path),
        )
    if file_path.is_dir():
        raise SourceUnavailableError(
            f"CSV path is a directory: '{file_path}'",
            source=str(file_path),
        )


def _read_raw_sample(file_path: Path) -> tuple[bytes, bool]:
    """Read a bounded byte sample from ``file_path``."""
    try:
        with file_path.open("rb") as handle:
            chunk = handle.read(_SAMPLE_BYTES + 1)
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read CSV file '{file_path}'",
            source=str(file_path),
        ) from exc
    truncated = len(chunk) > _SAMPLE_BYTES
    return (chunk[:_SAMPLE_BYTES], truncated)


def _detect_encoding(sample: bytes, *, truncated: bool) -> str:
    """Deterministically detect encoding among UTF-8-SIG, UTF-8, CP1252, and Latin-1."""
    if not sample:
        return "utf-8"
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"

    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(sample, final=not truncated)
        return "utf-8"
    except UnicodeDecodeError:
        pass

    has_unassigned_cp1252 = any(b in _CP1252_UNASSIGNED_BYTES for b in sample)
    has_cp1252_printable = any(0x80 <= b <= 0x9F for b in sample)
    if has_cp1252_printable and not has_unassigned_cp1252:
        return "cp1252"
    return "latin-1"


def _find_first_non_empty_line(
    handle: TextIO,
    file_path: Path,
    *,
    max_chars: int | None = None,
) -> tuple[str, int]:
    r"""Return the first physically non-empty line and count of skipped empty lines.

    Distinguishes physically empty lines (``""`` after stripping ``\r\n``) from
    lines containing spaces or tabs, so an unquoted single-column whitespace
    header followed by real data is preserved verbatim.
    """
    skipped_empty = 0
    while True:
        line = handle.readline() if max_chars is None else handle.readline(max_chars)
        if line == "":
            raise DataError(f"CSV file '{file_path}' contains no readable data")
        if line.rstrip("\r\n") != "":
            return (line, skipped_empty)
        skipped_empty += 1


def _read_text_sample(
    file_path: Path,
    *,
    encoding: str,
    skip_rows: int,
) -> tuple[str, bool]:
    """Read a bounded decoded text slice starting at the first non-empty line."""
    try:
        with file_path.open("r", encoding=encoding, newline="") as handle:
            for _ in range(skip_rows):
                if handle.readline() == "":
                    raise DataError(
                        f"CSV file '{file_path}' contains no readable data "
                        f"after skipping {skip_rows} rows"
                    )
            first_line, _ = _find_first_non_empty_line(
                handle,
                file_path,
                max_chars=_SAMPLE_HARD_MAX_BYTES + 1,
            )
            remaining = _SAMPLE_HARD_MAX_BYTES + 1 - len(first_line)
            rest = handle.read(remaining) if remaining > 0 else ""
    except UnicodeDecodeError as exc:
        raise DataError(
            f"Failed to decode CSV file '{file_path}' using encoding '{encoding}'"
        ) from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read CSV file '{file_path}'",
            source=str(file_path),
        ) from exc

    combined = first_line + rest
    if not combined.strip():
        raise DataError(f"CSV file '{file_path}' contains no readable data")
    truncated = len(combined) > _SAMPLE_HARD_MAX_BYTES
    return (combined[:_SAMPLE_HARD_MAX_BYTES], truncated)


def _parse_sample_records(
    sample_text: str,
    *,
    delimiter: str,
    truncated: bool,
) -> tuple[list[list[str]], bool]:
    """Parse up to ``_SAMPLE_MAX_RECORDS`` complete logical records with ``csv.reader``.

    Returns ``(records, sample_exhausted)`` where ``sample_exhausted`` is ``True``
    when the bounded sample truncated before completing a single logical record.
    """
    reader = csv.reader(
        io.StringIO(sample_text),
        delimiter=delimiter,
        quotechar='"',
        strict=True,
    )
    rows: list[list[str]] = []
    hit_csv_error = False
    try:
        for row in reader:
            if row:
                rows.append(row)
                if len(rows) > _SAMPLE_MAX_RECORDS:
                    return (rows[:_SAMPLE_MAX_RECORDS], False)
    except csv.Error:
        hit_csv_error = True

    if not truncated:
        return ([], False) if hit_csv_error else (rows, False)

    complete = rows if hit_csv_error else rows[:-1]
    if not complete:
        return ([], True)
    return (complete, False)


def _score_separator_candidate(
    sample_text: str,
    delimiter: str,
    *,
    truncated: bool,
) -> tuple[tuple[bool, int] | None, bool]:
    """Evaluate a candidate separator using ``csv.reader`` logical records."""
    rows, sample_exhausted = _parse_sample_records(
        sample_text,
        delimiter=delimiter,
        truncated=truncated,
    )
    if sample_exhausted or not rows:
        return (None, sample_exhausted)

    header_width = len(rows[0])
    if header_width < 2:
        return (None, False)
    is_consistent = all(len(row) == header_width for row in rows)
    return ((is_consistent, header_width), False)


def _detect_separator(
    sample_text: str,
    *,
    truncated: bool,
    file_path: Path,
) -> str:
    r"""Detect column separator among ``,``, ``;``, ``\t``, and ``|``."""
    consistent: list[tuple[int, str]] = []
    inconsistent: list[tuple[int, str]] = []
    all_exhausted = True

    for candidate in _CANDIDATE_SEPARATORS:
        scored, exhausted = _score_separator_candidate(
            sample_text,
            candidate,
            truncated=truncated,
        )
        if not exhausted:
            all_exhausted = False
        if scored is None:
            continue
        is_consistent, width = scored
        if is_consistent:
            consistent.append((width, candidate))
        else:
            inconsistent.append((width, candidate))

    if all_exhausted:
        raise DataError(
            "CSV sample limit exceeded before completing a logical record "
            f"in '{file_path}'; specify 'sep' and 'decimal' explicitly"
        )

    pool = consistent if consistent else inconsistent
    if not pool:
        return ","

    best_width = max(width for width, _ in pool)
    winners = [delim for width, delim in pool if width == best_width]
    if len(winners) > 1:
        raise DataError(
            "Ambiguous CSV separator: multiple delimiters produce the same "
            "column count; specify 'sep' explicitly"
        )
    return winners[0]


def _detect_decimal(
    sample_text: str,
    *,
    sep: str,
    truncated: bool,
    file_path: Path,
) -> Literal[".", ","]:
    """Detect decimal separator from parsed logical data cells when unambiguous."""
    rows, sample_exhausted = _parse_sample_records(
        sample_text,
        delimiter=sep,
        truncated=truncated,
    )
    if sample_exhausted:
        raise DataError(
            "CSV sample limit exceeded before completing a logical record "
            f"in '{file_path}'; specify 'sep' and 'decimal' explicitly"
        )

    has_dot = False
    has_comma = False
    for row in rows[1:]:
        for cell in row:
            token = cell.strip()
            if _DOT_DECIMAL_RE.match(token):
                has_dot = True
            elif _COMMA_DECIMAL_RE.match(token):
                has_comma = True

    if has_dot and has_comma:
        raise DataError(
            "Ambiguous decimal separator: file contains both '.' and ',' "
            "decimal numbers; specify 'decimal' explicitly"
        )
    if has_comma and sep != ",":
        return ","
    return "."


def _skip_physical_lines(handle: TextIO, skip_rows: int, file_path: Path) -> None:
    """Advance ``handle`` by ``skip_rows`` physical lines, raising if EOF is reached."""
    for _ in range(skip_rows):
        if handle.readline() == "":
            raise DataError(
                f"CSV file '{file_path}' contains no readable data "
                f"after skipping {skip_rows} rows"
            )


def _read_header_row(reader: Iterator[list[str]], file_path: Path) -> list[str]:
    """Return the first non-empty CSV record as raw header names verbatim."""
    for row in reader:
        if row:
            return row
    raise DataError(f"CSV file '{file_path}' contains no readable header")


def _stream_has_non_whitespace(handle: TextIO) -> bool:
    """Return ``True`` if any remaining text chunk in ``handle`` has non-whitespace."""
    while chunk := handle.read(_SAMPLE_BYTES):
        if chunk.strip():
            return True
    return False


def _validate_data_rows(
    reader: Iterator[list[str]],
    *,
    expected_cols: int,
    nrows: int | None,
    file_path: Path,
) -> tuple[bool, bool]:
    """Ensure every non-empty data row up to ``nrows`` matches ``expected_cols``.

    Returns ``(has_non_whitespace, has_whitespace_only_row)`` for the validated
    data rows.
    """
    data_rows_seen = 0
    has_non_whitespace = False
    has_whitespace_only_row = False
    for row in reader:
        if not row:
            continue
        if len(row) != expected_cols:
            raise DataError(
                f"Malformed CSV in '{file_path}': inconsistent column "
                f"count (expected {expected_cols}, got {len(row)})"
            )
        if any(cell.strip() for cell in row):
            has_non_whitespace = True
        elif len(row) == 1:
            has_whitespace_only_row = True
        data_rows_seen += 1
        if nrows is not None and data_rows_seen >= nrows:
            return (has_non_whitespace, has_whitespace_only_row)
    return (has_non_whitespace, has_whitespace_only_row)


def _validate_csv_structure(
    file_path: Path,
    *,
    encoding: str,
    sep: str,
    skip_rows: int,
    nrows: int | None,
) -> tuple[list[str], int | None, bool]:
    """Validate strict CSV syntax and column widths, returning raw headers.

    Returns ``(header, whitespace_header_offset, preserve_whitespace_rows)``
    where ``whitespace_header_offset`` is the number of physical lines after
    ``skip_rows`` to skip for an unquoted whitespace-only header, and
    ``preserve_whitespace_rows`` indicates whether ``skip_blank_lines=False`` is
    needed so pandas preserves unquoted whitespace data rows.
    """
    try:
        with file_path.open("r", encoding=encoding, newline="") as handle:
            _skip_physical_lines(handle, skip_rows, file_path)
            first_line, skipped_empty = _find_first_non_empty_line(handle, file_path)
            is_unquoted_ws_header = not first_line.strip()
            reader = csv.reader(
                itertools.chain((first_line,), handle),
                delimiter=sep,
                quotechar='"',
                strict=True,
            )
            header = _read_header_row(reader, file_path)
            has_non_ws = False
            has_ws_only_row = False
            if nrows != 0:
                has_non_ws, has_ws_only_row = _validate_data_rows(
                    reader,
                    expected_cols=len(header),
                    nrows=nrows,
                    file_path=file_path,
                )
            if (
                is_unquoted_ws_header
                and not has_non_ws
                and not _stream_has_non_whitespace(handle)
            ):
                raise DataError(f"CSV file '{file_path}' contains no readable data")
            ws_offset = skipped_empty + 1 if is_unquoted_ws_header else None
            return (header, ws_offset, has_ws_only_row)
    except UnicodeDecodeError as exc:
        raise DataError(
            f"Failed to decode CSV file '{file_path}' using encoding '{encoding}'"
        ) from exc
    except csv.Error as exc:
        raise DataError(f"Malformed CSV syntax in '{file_path}'") from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read CSV file '{file_path}'",
            source=str(file_path),
        ) from exc


def _resolve_dialect(
    file_path: Path,
    *,
    encoding: str,
    sep: str,
    decimal: Literal["auto", ".", ","],
    skip_rows: int,
) -> tuple[str, str, Literal[".", ","]]:
    """Resolve encoding, column separator, and decimal separator for ``file_path``."""
    if encoding == "auto":
        raw_sample, raw_truncated = _read_raw_sample(file_path)
        if not raw_sample:
            raise DataError(f"CSV file '{file_path}' is empty")
        resolved_encoding = _detect_encoding(raw_sample, truncated=raw_truncated)
    else:
        resolved_encoding = encoding

    sample_text: str | None = None
    sample_truncated = False
    if sep == "auto" or decimal == "auto":
        sample_text, sample_truncated = _read_text_sample(
            file_path,
            encoding=resolved_encoding,
            skip_rows=skip_rows,
        )

    if sep == "auto":
        assert sample_text is not None
        resolved_sep = _detect_separator(
            sample_text,
            truncated=sample_truncated,
            file_path=file_path,
        )
    else:
        resolved_sep = sep
    if resolved_sep == "," and decimal == ",":
        raise ValidationError(
            "decimal separator cannot be ',' when column separator is ','",
            argument="decimal",
        )

    resolved_decimal: Literal[".", ","]
    if decimal == "auto":
        assert sample_text is not None
        resolved_decimal = _detect_decimal(
            sample_text,
            sep=resolved_sep,
            truncated=sample_truncated,
            file_path=file_path,
        )
    else:
        resolved_decimal = decimal
    return (resolved_encoding, resolved_sep, resolved_decimal)


def read_csv(
    path: PathInput,
    *,
    encoding: str = "auto",
    sep: str = "auto",
    decimal: Literal["auto", ".", ","] = "auto",
    nrows: int | None = None,
    skip_rows: int = 0,
) -> pd.DataFrame:
    r"""Read a local CSV file into a pandas DataFrame.

    Preserves raw source column names, returns a fresh ``RangeIndex``, and does
    not silently convert empty strings, whitespace strings, or sentinel tokens
    (such as ``-999``, ``N/A``, or ``unknown``) to missing values.

    Args:
        path: Local path to the CSV file (``str`` or ``os.PathLike[str]``).
        encoding: File encoding name or ``"auto"`` for deterministic detection
            among UTF-8 (including UTF-8-SIG), Latin-1, and CP1252.
        sep: Single-character column delimiter or ``"auto"`` for detection
            among ``","``, ``";"``, ``"\t"``, and ``"|"``.
        decimal: Decimal separator (``"."``, ``","``, or ``"auto"``).
        nrows: Optional maximum number of data rows to read after the header.
        skip_rows: Number of physical lines to skip from the start of the file
            before reading the header.

    Returns:
        Parsed ``pd.DataFrame`` with a fresh ``RangeIndex``.

    Raises:
        ValidationError: If any argument is invalid.
        SourceUnavailableError: If the file does not exist, is a directory, or
            cannot be opened for reading.
        DataError: If the file is empty, cannot be decoded, is malformed, or
            has an ambiguous separator or decimal notation.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "sample.csv"
        ...     _ = target.write_text("crop;price\nmaize;3,14\n", encoding="utf-8")
        ...     df = read_csv(target)
        ...     (list(df.columns), float(df.loc[0, "price"]))
        (['crop', 'price'], 3.14)
    """
    file_path = _validate_path_input(path)
    validated_encoding = _validate_encoding_arg(encoding)
    validated_sep = _validate_sep_arg(sep)
    validated_decimal = _validate_decimal_arg(decimal, sep=validated_sep)
    validated_nrows = (
        None if nrows is None else _validate_non_negative_int(nrows, argument="nrows")
    )
    validated_skip_rows = _validate_non_negative_int(skip_rows, argument="skip_rows")

    _ensure_readable_file(file_path)

    resolved_encoding, resolved_sep, resolved_decimal = _resolve_dialect(
        file_path,
        encoding=validated_encoding,
        sep=validated_sep,
        decimal=validated_decimal,
        skip_rows=validated_skip_rows,
    )

    header, whitespace_header_offset, preserve_ws_rows = _validate_csv_structure(
        file_path,
        encoding=resolved_encoding,
        sep=resolved_sep,
        skip_rows=validated_skip_rows,
        nrows=validated_nrows,
    )

    effective_skiprows = (
        validated_skip_rows
        if whitespace_header_offset is None
        else validated_skip_rows + whitespace_header_offset
    )
    pandas_header: Literal[0] | None = (
        None if whitespace_header_offset is not None else 0
    )

    try:
        df = pd.read_csv(
            file_path,
            sep=resolved_sep,
            encoding=resolved_encoding,
            decimal=resolved_decimal,
            nrows=validated_nrows,
            skiprows=effective_skiprows,
            header=pandas_header,
            index_col=False,
            keep_default_na=False,
            skip_blank_lines=not preserve_ws_rows,
            on_bad_lines="error",
        )
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise DataError(f"Failed to parse CSV file '{file_path}'") from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read CSV file '{file_path}'",
            source=str(file_path),
        ) from exc

    if len(df.columns) != len(header):
        raise DataError(
            f"Header mismatch in '{file_path}': expected {len(header)} columns, "
            f"got {len(df.columns)}"
        )
    df.columns = pd.Index(header)

    logger.debug(
        "Read CSV '%s' (%d rows, %d columns, encoding=%s)",
        file_path.name,
        len(df),
        len(df.columns),
        resolved_encoding,
    )
    return df


def write_csv(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index: bool = False,
    create_parents: bool = True,
) -> Path:
    r"""Write a pandas DataFrame to a UTF-8 CSV file.

    Writes comma-separated UTF-8 without BOM using ``\n`` line endings and
    empty fields for missing values. Does not mutate ``data``.

    Args:
        data: Tabular ``pd.DataFrame`` to serialize.
        path: Destination file path (``str`` or ``os.PathLike[str]``).
        index: Whether to include the DataFrame index as the first CSV column.
        create_parents: Whether to create missing parent directories.

    Returns:
        Resolved ``Path`` to the written CSV file.

    Raises:
        ValidationError: If ``data`` is not a ``DataFrame``, ``path`` is blank
            or invalid, or boolean flags have invalid types.
        SourceUnavailableError: If the destination directory does not exist
            (when ``create_parents=False``), ``path`` is a directory, or an OS
            error prevents writing.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = write_csv(pd.DataFrame({"crop": ["maize"]}), Path(tmp) / "out.csv")
        ...     out.read_text(encoding="utf-8")
        'crop\nmaize\n'
    """
    if not isinstance(data, pd.DataFrame):
        raise ValidationError(
            "data must be a pandas.DataFrame",
            argument="data",
        )
    file_path = _validate_path_input(path)
    if not isinstance(index, bool):
        raise ValidationError(
            "index must be a boolean",
            argument="index",
        )
    if not isinstance(create_parents, bool):
        raise ValidationError(
            "create_parents must be a boolean",
            argument="create_parents",
        )

    if file_path.exists() and file_path.is_dir():
        raise SourceUnavailableError(
            f"Destination path is a directory: '{file_path}'",
            source=str(file_path),
        )

    parent_dir = file_path.parent
    try:
        if create_parents:
            parent_dir.mkdir(parents=True, exist_ok=True)
        elif not parent_dir.exists():
            raise SourceUnavailableError(
                f"Parent directory does not exist: '{parent_dir}'",
                source=str(file_path),
            )
        with file_path.open("w", encoding="utf-8", newline="") as handle:
            data.to_csv(
                handle,
                sep=",",
                index=index,
                lineterminator="\n",
                na_rep="",
            )
    except SourceUnavailableError:
        raise
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to write CSV file '{file_path}'",
            source=str(file_path),
        ) from exc

    resolved = file_path.resolve()
    logger.debug(
        "Wrote CSV '%s' (%d rows, %d columns)",
        resolved.name,
        len(data),
        len(data.columns),
    )
    return resolved
