"""Aggregated agroclimatic locality report and CSV/JSON export (``UC-6``).

Implements ``FR-X-01``, ``FR-X-05``, ``FR-X-06``, ``QU-1-A``, ``CC-05``,
``CC-06``, and ``CC-14``:

- :class:`LocalityReport`: immutable summary combining location metadata,
  seasonal onset/cessation, crop growing degree days (GDD), SPI drought index,
  short-term rain-risk score, explicit ``unavailable_indicators`` reasons for
  partial degradation (``UC-E6-a``, ``UC-E6-b``), viral ``simulated`` flag, and
  UTC ``input_provenance``.
- :func:`locality_report`: pure builder orchestrating ``season``, ``growth``,
  and ``drought`` without silent fallbacks (``CC-01``).
- :func:`export_locality_report`: exports a :class:`LocalityReport` strictly in
  CSV or JSON via :func:`kadi.io.write` (``QU-1-A``; HTML and PDF are deferred
  beyond v2.0.0).
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Literal
from urllib.parse import urlsplit

import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.weather.drought import (
    RainProbResult,
    SPIResult,
    rain_probability,
    spi,
)
from kadi.weather.growth import CROP_PARAMS, GDDResult, growing_degree_days
from kadi.weather.location import Location
from kadi.weather.season import CessationResult, OnsetResult, cessation, onset
from kadi.weather.series import _BENIN_TZ, WeatherSeries, _parse_calendar_date

__all__ = [
    "LocalityReport",
    "export_locality_report",
    "locality_report",
]

type ReportFormat = Literal["csv", "json"]

_SUPPORTED_REPORT_FORMATS: frozenset[str] = frozenset({"csv", "json"})
_SUFFIX_TO_REPORT_FORMAT: dict[str, ReportFormat] = {
    ".csv": "csv",
    ".json": "json",
}


def _safe_json_float(value: float) -> float | None:
    """Convert a float to a strict RFC 8259 JSON scalar (``NaN`` -> ``None``)."""
    return float(value) if math.isfinite(value) else None


def _iso_date(value: date | None) -> str | None:
    """Format an optional calendar date as an ISO-8601 string."""
    return value.isoformat() if value is not None else None


def _serialize_provenance(
    entries: tuple[ProvenanceEntry, ...],
) -> list[dict[str, object]]:
    """Serialize provenance tuples into JSON-native dictionaries."""
    return [
        {
            "source": entry.source,
            "simulated": entry.simulated,
            "fetched_at_utc": entry.fetched_at_utc.isoformat(),
        }
        for entry in entries
    ]


def _serialize_onset(res: OnsetResult | None) -> dict[str, object] | None:
    """Serialize an optional :class:`OnsetResult` to a JSON-native dict."""
    if res is None:
        return None
    return {
        "onset_1": _iso_date(res.onset_1),
        "onset_2": _iso_date(res.onset_2),
        "year": res.year,
        "algorithm": res.algorithm,
        "zone": res.zone,
        "regime": res.regime,
        "years_count": res.years_count,
        "reliable": res.reliable,
        "simulated": res.simulated,
    }


def _serialize_cessation(res: CessationResult | None) -> dict[str, object] | None:
    """Serialize an optional :class:`CessationResult` to a JSON-native dict."""
    if res is None:
        return None
    return {
        "cessation_1": _iso_date(res.cessation_1),
        "cessation_2": _iso_date(res.cessation_2),
        "duration_days_1": res.duration_days_1,
        "duration_days_2": res.duration_days_2,
        "year": res.year,
        "total_rainfall_mm": _safe_json_float(res.total_rainfall_mm),
        "zone": res.zone,
        "regime": res.regime,
        "years_count": res.years_count,
        "reliable": res.reliable,
        "simulated": res.simulated,
    }


def _serialize_gdd(
    gdd_map: Mapping[str, GDDResult],
) -> dict[str, dict[str, object]]:
    """Serialize per-crop :class:`GDDResult` entries into JSON-native dicts."""
    return {
        crop_key: {
            "crop": item.crop,
            "start_date": item.start_date.isoformat(),
            "end_date": item.end_date.isoformat(),
            "gdd_accumulated": _safe_json_float(item.gdd_accumulated),
            "gdd_required": _safe_json_float(item.gdd_required),
            "t_base_c": _safe_json_float(item.t_base_c),
            "t_upper_c": (
                None if item.t_upper_c is None else _safe_json_float(item.t_upper_c)
            ),
            "pct_cycle": _safe_json_float(item.pct_cycle),
            "stage": item.stage,
            "simulated": item.simulated,
        }
        for crop_key, item in gdd_map.items()
    }


def _serialize_spi(res: SPIResult | None) -> dict[str, object] | None:
    """Serialize an optional :class:`SPIResult` to a JSON-native dict."""
    if res is None:
        return None
    return {
        "spi": _safe_json_float(res.spi),
        "severity": res.severity,
        "window_months": res.window_months,
        "reference_month": res.reference_month,
        "sample_years": res.sample_years,
        "zero_probability": _safe_json_float(res.zero_probability),
        "precip_total_mm": _safe_json_float(res.precip_total_mm),
        "simulated": res.simulated,
    }


def _serialize_rain_horizons(res: RainProbResult | None) -> list[dict[str, object]]:
    """Serialize optional :class:`RainProbResult` horizons to JSON-native dicts."""
    if res is None:
        return []
    return [
        {
            "horizon_days": h.horizon_days,
            "valid_date": h.valid_date.isoformat(),
            "prob": _safe_json_float(h.prob),
            "forecast_prob": (
                None if h.forecast_prob is None else _safe_json_float(h.forecast_prob)
            ),
            "markov_prob": _safe_json_float(h.markov_prob),
            "forecast_weight": _safe_json_float(h.forecast_weight),
        }
        for h in res.horizons
    ]


def _serialize_rain_prob(res: RainProbResult | None) -> dict[str, object] | None:
    """Serialize an optional :class:`RainProbResult` to a JSON-native dict."""
    if res is None:
        return None
    return {
        "tomorrow": _safe_json_float(res.tomorrow),
        "days": res.days,
        "min_mm": _safe_json_float(res.min_mm),
        "issued_at_utc": (
            res.issued_at_utc.isoformat() if res.issued_at_utc is not None else None
        ),
        "method": res.method,
        "forecast_event": res.forecast_event,
        "markov_event": res.markov_event,
        "event_aligned": res.event_aligned,
        "calibrated": res.calibrated,
        "experimental": res.experimental,
        "simulated": res.simulated,
        "horizons": _serialize_rain_horizons(res),
    }


def _compact_json(value: object) -> str:
    """Serialize a structured report sub-object into deterministic compact JSON."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class LocalityReport:
    """Immutable agroclimatic synthesis report for a Benin locality (``UC-6``).

    Attributes:
        location: Validated immutable :class:`Location`.
        generated_at_utc: Timezone-aware UTC timestamp when the report was built.
        reference_date: Reference calendar date evaluated for GDD and season year.
        period_start: First historical calendar date covered, or ``None``.
        period_end: Last historical calendar date covered, or ``None``.
        onset: Seasonal onset result, or ``None`` if unavailable.
        cessation: Seasonal cessation result, or ``None`` if unavailable.
        gdd: Immutable mapping of canonical crop name to :class:`GDDResult`.
        spi: Standardized Precipitation Index result, or ``None`` if unavailable.
        rain_probability: Short-term rain-risk result, or ``None`` if unavailable.
        unavailable_indicators: Immutable mapping of missing indicator key to
            diagnostic error message (``UC-E6-a``, ``UC-E6-b``).
        simulated: ``True`` if any contributing input or sub-result is simulated
            (``CC-05``).
        input_provenance: Tuple of UTC :class:`ProvenanceEntry` records (``CC-06``).
    """

    location: Location
    generated_at_utc: datetime
    reference_date: date
    period_start: date | None
    period_end: date | None
    onset: OnsetResult | None
    cessation: CessationResult | None
    gdd: Mapping[str, GDDResult]
    spi: SPIResult | None
    rain_probability: RainProbResult | None
    unavailable_indicators: Mapping[str, str]
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

    def __post_init__(self) -> None:
        """Freeze mappings, normalize UTC timestamp, and enforce viral ``simulated``."""
        if (
            not isinstance(self.generated_at_utc, datetime)
            or self.generated_at_utc.tzinfo is None
        ):
            raise ValueError(
                "LocalityReport.generated_at_utc must be a timezone-aware datetime."
            )
        object.__setattr__(
            self, "generated_at_utc", self.generated_at_utc.astimezone(UTC)
        )
        frozen_gdd: Mapping[str, GDDResult] = MappingProxyType(dict(self.gdd))
        frozen_unavail: Mapping[str, str] = MappingProxyType(
            dict(sorted(self.unavailable_indicators.items()))
        )
        prov_tuple = tuple(self.input_provenance)
        object.__setattr__(self, "gdd", frozen_gdd)
        object.__setattr__(self, "unavailable_indicators", frozen_unavail)
        object.__setattr__(self, "input_provenance", prov_tuple)

        any_simulated = (
            bool(self.simulated)
            or any(entry.simulated for entry in prov_tuple)
            or (self.onset is not None and self.onset.simulated)
            or (self.cessation is not None and self.cessation.simulated)
            or any(item.simulated for item in frozen_gdd.values())
            or (self.spi is not None and self.spi.simulated)
            or (self.rain_probability is not None and self.rain_probability.simulated)
        )
        object.__setattr__(self, "simulated", any_simulated)

    def to_dict(self) -> dict[str, object]:
        """Return a fresh lossless JSON-native dictionary representation (``UC-6`` A1)."""
        return {
            "location": {
                "name": self.location.name,
                "lat": self.location.lat,
                "lon": self.location.lon,
                "zone": self.location.zone,
                "regime": self.location.regime,
            },
            "generated_at_utc": self.generated_at_utc.isoformat(),
            "reference_date": self.reference_date.isoformat(),
            "period_start": _iso_date(self.period_start),
            "period_end": _iso_date(self.period_end),
            "onset": _serialize_onset(self.onset),
            "cessation": _serialize_cessation(self.cessation),
            "gdd": _serialize_gdd(self.gdd),
            "spi": _serialize_spi(self.spi),
            "rain_probability": _serialize_rain_prob(self.rain_probability),
            "unavailable_indicators": dict(self.unavailable_indicators),
            "simulated": self.simulated,
            "input_provenance": _serialize_provenance(self.input_provenance),
        }

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh flat single-row summary :class:`pandas.DataFrame` (CSV export)."""
        onset_res = self.onset
        cess_res = self.cessation
        spi_res = self.spi
        rp_res = self.rain_probability
        row: dict[str, object] = {
            "location_name": self.location.name,
            "lat": self.location.lat,
            "lon": self.location.lon,
            "zone": self.location.zone,
            "regime": self.location.regime,
            "generated_at_utc": self.generated_at_utc.isoformat(),
            "reference_date": self.reference_date.isoformat(),
            "period_start": _iso_date(self.period_start),
            "period_end": _iso_date(self.period_end),
            "onset_1": None if onset_res is None else _iso_date(onset_res.onset_1),
            "onset_2": None if onset_res is None else _iso_date(onset_res.onset_2),
            "onset_algorithm": None if onset_res is None else onset_res.algorithm,
            "onset_years_count": None if onset_res is None else onset_res.years_count,
            "onset_reliable": None if onset_res is None else onset_res.reliable,
            "cessation_1": (
                None if cess_res is None else _iso_date(cess_res.cessation_1)
            ),
            "cessation_2": (
                None if cess_res is None else _iso_date(cess_res.cessation_2)
            ),
            "duration_days_1": None if cess_res is None else cess_res.duration_days_1,
            "duration_days_2": None if cess_res is None else cess_res.duration_days_2,
            "annual_rainfall_mm": (
                None
                if cess_res is None
                else _safe_json_float(cess_res.total_rainfall_mm)
            ),
            "spi_value": None if spi_res is None else _safe_json_float(spi_res.spi),
            "spi_severity": None if spi_res is None else spi_res.severity,
            "spi_window_months": None if spi_res is None else spi_res.window_months,
            "spi_reference_month": (
                None if spi_res is None else spi_res.reference_month
            ),
            "spi_sample_years": None if spi_res is None else spi_res.sample_years,
            "rain_prob_tomorrow": (
                None if rp_res is None else _safe_json_float(rp_res.tomorrow)
            ),
            "rain_prob_days": None if rp_res is None else rp_res.days,
            "rain_prob_event_aligned": (
                None if rp_res is None else rp_res.event_aligned
            ),
            "rain_prob_calibrated": None if rp_res is None else rp_res.calibrated,
            "rain_prob_experimental": None if rp_res is None else rp_res.experimental,
            "rain_prob_horizons_json": _compact_json(_serialize_rain_horizons(rp_res)),
            "gdd_json": _compact_json(_serialize_gdd(self.gdd)),
            "unavailable_indicators_json": _compact_json(
                dict(self.unavailable_indicators)
            ),
            "simulated": self.simulated,
            "input_provenance": _compact_json(
                _serialize_provenance(self.input_provenance)
            ),
        }
        return pd.DataFrame([row])


def _validate_crops(crops: Sequence[str]) -> tuple[str, ...]:
    """Validate non-empty sequence of unique canonical English crop names."""
    if isinstance(crops, (str, bytes)) or not isinstance(crops, Sequence):
        raise ValidationError(
            "crops must be a non-empty sequence of crop names",
            argument="crops",
        )
    if len(crops) == 0:
        raise ValidationError("crops must not be empty", argument="crops")

    accepted = ", ".join(sorted(CROP_PARAMS))
    resolved: list[str] = []
    seen: set[str] = set()
    for raw in crops:
        if not isinstance(raw, str) or not raw.strip():
            raise ValidationError(
                f"crop name must be a non-empty string (accepted: {accepted})",
                argument="crops",
            )
        canonical = raw.strip().lower()
        if canonical not in CROP_PARAMS:
            raise ValidationError(
                f"unsupported crop {raw!r}; accepted crops: {accepted}",
                argument="crops",
            )
        if canonical in seen:
            raise ValidationError(
                f"duplicate crop {canonical!r} in crops",
                argument="crops",
            )
        seen.add(canonical)
        resolved.append(canonical)
    return tuple(resolved)


def _validate_int_bounds(
    value: int,
    *,
    minimum: int,
    maximum: int,
    argument: str,
) -> int:
    """Validate strict integer within ``[minimum, maximum]`` (rejecting booleans)."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not (minimum <= value <= maximum)
    ):
        raise ValidationError(
            f"{argument} must be an integer between {minimum} and {maximum}, "
            f"got {value!r}",
            argument=argument,
        )
    return value


def _validate_series_for_location(
    series: WeatherSeries | None,
    *,
    location: Location,
    argument: str,
) -> WeatherSeries | None:
    """Validate an optional :class:`WeatherSeries` matches ``location``."""
    if series is None:
        return None
    if not isinstance(series, WeatherSeries):
        raise ValidationError(
            f"{argument} must be a WeatherSeries or None",
            argument=argument,
        )
    if series.location != location:
        raise ValidationError(
            f"{argument}.location does not match report location",
            argument=argument,
        )
    return series


def _deduplicate_provenance(
    *groups: tuple[ProvenanceEntry, ...],
) -> tuple[ProvenanceEntry, ...]:
    """Merge provenance tuples preserving order without exact duplicates."""
    seen: set[ProvenanceEntry] = set()
    ordered: list[ProvenanceEntry] = []
    for group in groups:
        for entry in group:
            if entry not in seen:
                seen.add(entry)
                ordered.append(entry)
    return tuple(ordered)


def _resolve_generated_at(clock: Callable[[], datetime] | None) -> datetime:
    """Resolve timezone-aware UTC generation timestamp from optional ``clock``."""
    if clock is None:
        return datetime.now(UTC)
    if not callable(clock):
        raise ValidationError("clock must be callable or None", argument="clock")
    now = clock()
    if not isinstance(now, datetime):
        raise ValidationError("clock must return a datetime", argument="clock")
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)


def _compute_gdd_section(
    *,
    hist_df: pd.DataFrame,
    crops: tuple[str, ...],
    sowing: date | None,
    ref_date: date,
    onset_res: OnsetResult | None,
    provenance: tuple[ProvenanceEntry, ...],
    simulated: bool,
    unavailable: dict[str, str],
) -> dict[str, GDDResult]:
    """Compute per-crop GDD with explicit partial degradation on missing data."""
    effective_sowing = (
        sowing
        if sowing is not None
        else (onset_res.onset_1 if onset_res is not None else None)
    )
    if effective_sowing is None:
        unavailable["gdd"] = (
            "DataError: No sowing_date provided and seasonal onset_1 is unavailable."
        )
        return {}
    if effective_sowing > ref_date:
        unavailable["gdd"] = (
            f"DataError: sowing_date ({effective_sowing.isoformat()}) is after "
            f"reference_date ({ref_date.isoformat()})."
        )
        return {}

    results: dict[str, GDDResult] = {}
    for crop in crops:
        try:
            results[crop] = growing_degree_days(
                hist_df["temp_min_c"],
                hist_df["temp_max_c"],
                crop,
                start=effective_sowing,
                end=ref_date,
                provenance=provenance,
                simulated=simulated,
            )
        except (DataError, ValidationError) as exc:
            unavailable[f"gdd:{crop}"] = f"{type(exc).__name__}: {exc}"
    return results


def _compute_rain_prob_section(
    *,
    hist_precip: pd.Series,
    history: WeatherSeries,
    forecast: WeatherSeries | None,
    forecast_days: int,
    unavailable: dict[str, str],
) -> RainProbResult | None:
    """Compute short-term rain probability or record explicit unavailability."""
    if forecast is None:
        unavailable.setdefault(
            "rain_probability",
            "SourceUnavailableError: Forecast series is unavailable.",
        )
        return None
    combined_prov = _deduplicate_provenance(
        history.input_provenance, forecast.input_provenance
    )
    combined_sim = history.simulated or forecast.simulated
    issued_at = (
        forecast.input_provenance[0].fetched_at_utc
        if forecast.input_provenance
        else None
    )
    try:
        return rain_probability(
            forecast.to_dataframe(),
            hist_precip,
            days=forecast_days,
            min_mm=1.0,
            event_aligned=False,
            issue_date=forecast.start_date,
            issued_at_utc=issued_at,
            provenance=combined_prov,
            simulated=combined_sim,
        )
    except (DataError, ValidationError) as exc:
        unavailable["rain_probability"] = f"{type(exc).__name__}: {exc}"
        return None


def _compute_season_and_spi(
    *,
    hist_precip: pd.Series,
    location: Location,
    ref_year: int,
    spi_window_months: int,
    provenance: tuple[ProvenanceEntry, ...],
    simulated: bool,
    unavailable: dict[str, str],
) -> tuple[OnsetResult | None, CessationResult | None, SPIResult | None]:
    """Compute onset, cessation, and SPI with explicit partial degradation."""
    onset_res: OnsetResult | None = None
    try:
        onset_res = onset(
            hist_precip,
            location,
            year=ref_year,
            provenance=provenance,
            simulated=simulated,
        )
    except (DataError, ValidationError) as exc:
        unavailable["onset"] = f"{type(exc).__name__}: {exc}"

    cess_res: CessationResult | None = None
    try:
        cess_res = cessation(
            hist_precip,
            location,
            year=ref_year,
            onset_result=onset_res,
            provenance=provenance,
            simulated=simulated,
        )
    except (DataError, ValidationError) as exc:
        unavailable["cessation"] = f"{type(exc).__name__}: {exc}"

    spi_res: SPIResult | None = None
    try:
        spi_res = spi(
            hist_precip,
            window_months=spi_window_months,
            provenance=provenance,
            simulated=simulated,
        )
    except (DataError, ValidationError) as exc:
        unavailable["spi"] = f"{type(exc).__name__}: {exc}"

    return onset_res, cess_res, spi_res


def locality_report(
    location: Location,
    *,
    history: WeatherSeries | None = None,
    forecast: WeatherSeries | None = None,
    crops: Sequence[str] = ("maize",),
    sowing_date: DateInput | None = None,
    reference_date: DateInput | None = None,
    spi_window_months: int = 3,
    forecast_days: int = 7,
    unavailable_indicators: Mapping[str, str] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> LocalityReport:
    """Build an immutable agroclimatic :class:`LocalityReport` (``UC-6``, ``FR-X-01``).

    Orchestrates seasonal onset, cessation, crop growing degree days (GDD),
    WMO SPI drought index, and short-term experimental rain-risk probability.
    Any optional component that cannot be computed (for example unavailable
    forecast or insufficient history for 30-year SPI) is set to ``None`` and
    explicitly explained in ``unavailable_indicators`` without silent fallback
    numbers (``UC-E6-a``, ``UC-E6-b``, ``CC-01``, ``CC-02``).

    Args:
        location: Validated immutable :class:`Location`.
        history: Optional historical :class:`WeatherSeries` for ``location``.
        forecast: Optional forecast :class:`WeatherSeries` for ``location``.
        crops: Non-empty sequence of unique canonical English crop names.
        sowing_date: Optional sowing date for GDD accumulation; defaults to
            detected ``onset_1`` when omitted.
        reference_date: Optional evaluation date for GDD and target season year;
            defaults to ``history.end_date`` when ``history`` is provided, else
            the current Benin local date from ``clock``.
        spi_window_months: SPI timescale in months (``1..24``, default ``3``).
        forecast_days: Rain-probability horizon in days (``1..7``, default ``7``).
        unavailable_indicators: Optional pre-recorded indicator failure reasons
            propagated from upstream provider orchestration.
        clock: Optional callable returning UTC :class:`datetime` timestamps for
            deterministic ``generated_at_utc`` (``FR-X-06``).

    Returns:
        Immutable :class:`LocalityReport` with viral ``simulated`` flag and
        deduplicated UTC ``input_provenance``.

    Raises:
        ValidationError: If ``location``, ``crops``, dates, horizons, or
            provided series are invalid.

    Example:
        >>> from datetime import UTC, datetime
        >>> from kadi.weather.simulation import simulated_weather
        >>> from kadi.weather.report import locality_report
        >>> clock = lambda: datetime(2026, 10, 15, tzinfo=UTC)
        >>> w = simulated_weather(9.3372, 2.6303, "Parakou", seed=7, clock=clock)
        >>> hist = w.history(start="2025-01-01", end="2025-12-31")
        >>> rep = locality_report(
        ...     w.location,
        ...     history=hist,
        ...     crops=("maize",),
        ...     sowing_date="2025-05-15",
        ...     reference_date="2025-08-15",
        ...     clock=clock,
        ... )
        >>> (rep.location.name, rep.simulated, "spi" in rep.unavailable_indicators)
        ('Parakou', True, True)
    """
    if not isinstance(location, Location):
        raise ValidationError(
            "must be a valid kadi.weather.Location instance",
            argument="location",
        )
    validated_crops = _validate_crops(crops)
    spi_win = _validate_int_bounds(
        spi_window_months, minimum=1, maximum=24, argument="spi_window_months"
    )
    fc_days = _validate_int_bounds(
        forecast_days, minimum=1, maximum=7, argument="forecast_days"
    )
    hist_series = _validate_series_for_location(
        history, location=location, argument="history"
    )
    fc_series = _validate_series_for_location(
        forecast, location=location, argument="forecast"
    )
    parsed_sowing = (
        None
        if sowing_date is None
        else _parse_calendar_date(sowing_date, argument="sowing_date")
    )
    generated_at = _resolve_generated_at(clock)
    ref_date = (
        _parse_calendar_date(reference_date, argument="reference_date")
        if reference_date is not None
        else (
            hist_series.end_date
            if hist_series is not None
            else generated_at.astimezone(_BENIN_TZ).date()
        )
    )

    unavailable: dict[str, str] = (
        dict(unavailable_indicators) if unavailable_indicators is not None else {}
    )
    combined_prov = _deduplicate_provenance(
        () if hist_series is None else hist_series.input_provenance,
        () if fc_series is None else fc_series.input_provenance,
    )
    combined_sim = (hist_series is not None and hist_series.simulated) or (
        fc_series is not None and fc_series.simulated
    )

    if hist_series is None:
        for key in ("onset", "cessation", "gdd", "spi", "rain_probability"):
            unavailable.setdefault(
                key, "DataError: Historical weather series is unavailable."
            )
        return LocalityReport(
            location=location,
            generated_at_utc=generated_at,
            reference_date=ref_date,
            period_start=None,
            period_end=None,
            onset=None,
            cessation=None,
            gdd={},
            spi=None,
            rain_probability=None,
            unavailable_indicators=unavailable,
            simulated=combined_sim,
            input_provenance=combined_prov,
        )

    hist_df = hist_series.to_dataframe()
    hist_precip = hist_df["precip_mm"]
    onset_res, cess_res, spi_res = _compute_season_and_spi(
        hist_precip=hist_precip,
        location=location,
        ref_year=ref_date.year,
        spi_window_months=spi_win,
        provenance=hist_series.input_provenance,
        simulated=hist_series.simulated,
        unavailable=unavailable,
    )
    gdd_results = _compute_gdd_section(
        hist_df=hist_df,
        crops=validated_crops,
        sowing=parsed_sowing,
        ref_date=ref_date,
        onset_res=onset_res,
        provenance=hist_series.input_provenance,
        simulated=hist_series.simulated,
        unavailable=unavailable,
    )
    rain_prob_res = _compute_rain_prob_section(
        hist_precip=hist_precip,
        history=hist_series,
        forecast=fc_series,
        forecast_days=fc_days,
        unavailable=unavailable,
    )

    return LocalityReport(
        location=location,
        generated_at_utc=generated_at,
        reference_date=ref_date,
        period_start=hist_series.start_date,
        period_end=hist_series.end_date,
        onset=onset_res,
        cessation=cess_res,
        gdd=gdd_results,
        spi=spi_res,
        rain_probability=rain_prob_res,
        unavailable_indicators=unavailable,
        simulated=combined_sim,
        input_provenance=combined_prov,
    )


def _resolve_export_target(
    path: str | os.PathLike[str],
    explicit_format: ReportFormat | None,
) -> tuple[Path, ReportFormat]:
    """Validate local path and resolve strictly CSV or JSON format (``QU-1-A``)."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValidationError(
            "path must be a string or os.PathLike[str]",
            argument="path",
        )
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError("path must be a non-empty file path", argument="path")
    if urlsplit(raw.strip()).scheme in {"http", "https", "ftp", "file"}:
        raise ValidationError(
            "export_locality_report supports local CSV or JSON file paths only",
            argument="path",
        )

    if explicit_format is not None and (
        not isinstance(explicit_format, str)
        or explicit_format not in _SUPPORTED_REPORT_FORMATS
    ):
        raise ValidationError(
            "Unsupported locality report format "
            f"{explicit_format!r}. Accepted formats in v2.0.0: 'csv', 'json' (QU-1-A).",
            argument="format",
        )

    file_path = Path(raw)
    inferred = _SUFFIX_TO_REPORT_FORMAT.get(file_path.suffix.lower())
    if explicit_format is None:
        if inferred is None:
            raise ValidationError(
                f"Unsupported report extension {file_path.suffix!r} for '{file_path}'. "
                "Accepted formats in v2.0.0: '.csv', '.json' (QU-1-A).",
                argument="path",
            )
        return file_path, inferred

    if inferred is not None and inferred != explicit_format:
        raise ValidationError(
            f"Explicit format {explicit_format!r} contradicts extension "
            f"{file_path.suffix!r} for '{file_path}'.",
            argument="format",
        )
    return file_path, explicit_format


def export_locality_report(
    report: LocalityReport,
    path: str | os.PathLike[str],
    *,
    format: ReportFormat | None = None,
    create_parents: bool = False,
) -> Path:
    """Export a :class:`LocalityReport` to CSV or JSON via :func:`kadi.io.write`.

    Enforces ``QU-1-A`` (strictly CSV and JSON in KadiPy v2.0.0; HTML and PDF
    are rejected with :class:`ValidationError`), delegates file serialization
    to :func:`kadi.io.write` (``FR-X-05``, ``UC-6``), preserves ``simulated``
    and ``input_provenance`` in both formats (``CC-05``, ``CC-06``), and raises
    :class:`SourceUnavailableError` when the export directory does not exist
    and ``create_parents=False`` (``UC-E6-c``).

    Args:
        report: Immutable :class:`LocalityReport` to export.
        path: Local destination path ending in ``.csv`` or ``.json``.
        format: Optional explicit format (``"csv"`` or ``"json"``). Must not
            contradict ``path`` extension.
        create_parents: If ``True``, create missing parent directories. If
            ``False`` (default), a missing parent raises
            :class:`SourceUnavailableError` identifying the path (``UC-E6-c``).

    Returns:
        Resolved :class:`pathlib.Path` of the written report file.

    Raises:
        ValidationError: If ``report``, ``path``, ``format``, or
            ``create_parents`` is invalid or requests an unsupported format.
        SourceUnavailableError: If the parent directory does not exist (when
            ``create_parents=False``), ``path`` is a directory, or writing fails.

    Example:
        >>> import tempfile
        >>> from datetime import UTC, datetime
        >>> from pathlib import Path
        >>> from kadi.weather.simulation import simulated_weather
        >>> from kadi.weather.report import export_locality_report, locality_report
        >>> clock = lambda: datetime(2026, 10, 15, tzinfo=UTC)
        >>> w = simulated_weather(9.3372, 2.6303, "Parakou", seed=7, clock=clock)
        >>> rep = locality_report(w.location, clock=clock)
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = export_locality_report(rep, Path(tmp) / "parakou.json")
        ...     out.suffix
        '.json'
    """
    if not isinstance(report, LocalityReport):
        raise ValidationError(
            "report must be a LocalityReport instance",
            argument="report",
        )
    if not isinstance(create_parents, bool):
        raise ValidationError(
            "create_parents must be a boolean",
            argument="create_parents",
        )

    file_path, resolved_format = _resolve_export_target(path, format)
    if file_path.exists() and file_path.is_dir():
        raise SourceUnavailableError(
            f"Export path is a directory: '{file_path}'",
            source=str(file_path),
        )
    if not create_parents and not file_path.parent.exists():
        raise SourceUnavailableError(
            f"Export directory does not exist: '{file_path.parent}'",
            source=str(file_path),
        )

    # Lazy import keeps `import kadi.weather` free of eager kadi.io startup I/O (CC-07).
    from kadi.io import write as kadi_write

    if resolved_format == "json":
        frame = pd.DataFrame([report.to_dict()])
        written = kadi_write(frame, file_path, format="json")
    else:
        frame = report.to_dataframe()
        written = kadi_write(frame, file_path, format="csv", index=False)

    if not isinstance(written, Path):
        raise SourceUnavailableError(
            f"Unexpected export target response for '{file_path}'",
            source=str(file_path),
        )
    return written
