"""Common exception hierarchy for KadiPy 2.0.0.

All domain and infrastructure errors inherit from :class:`KadiError` and carry
explicit, structured diagnostic attributes without exposing sensitive values.
"""

from __future__ import annotations

__all__ = [
    "ConfigurationError",
    "DataError",
    "KadiError",
    "SourceUnavailableError",
    "ValidationError",
]


class KadiError(Exception):
    """Base exception for all KadiPy-specific errors.

    Args:
        message: Human-readable error message in English.

    Example:
        >>> err = KadiError("Operation failed")
        >>> str(err)
        'Operation failed'
    """

    def __init__(self, message: str) -> None:
        """Initialize the base KadiPy exception."""
        super().__init__(message)


class SourceUnavailableError(KadiError):
    """Raised when an external API, network endpoint, or file source is unreachable.

    Args:
        message: Human-readable description of the failure.
        source: Optional host, provider name, or file identifier.
        status_code: Optional HTTP status code associated with the failure.

    Example:
        >>> err = SourceUnavailableError("Timeout", source="api.open-meteo.com")
        >>> err.source
        'api.open-meteo.com'
    """

    source: str | None
    status_code: int | None

    def __init__(
        self,
        message: str,
        *,
        source: str | None = None,
        status_code: int | None = None,
    ) -> None:
        """Initialize a source unavailability error."""
        self.source = source
        self.status_code = status_code
        super().__init__(message)


class DataError(KadiError):
    """Raised when available data is missing or insufficient for a computation.

    Guarantees that ``missing_count`` is reflected in ``str(error)`` whenever
    provided or derivable from ``required_count`` and ``available_count`` (CC-02).

    Args:
        message: Human-readable description of the data insufficiency.
        missing_count: Explicit number of missing observations, if known.
        required_count: Minimum number of observations required.
        available_count: Number of observations actually available.

    Example:
        >>> err = DataError("Not enough observations", required_count=30, available_count=12)
        >>> err.missing_count
        18
    """

    missing_count: int | None
    required_count: int | None
    available_count: int | None

    def __init__(
        self,
        message: str,
        *,
        missing_count: int | None = None,
        required_count: int | None = None,
        available_count: int | None = None,
    ) -> None:
        """Initialize a data insufficiency error."""
        if (
            missing_count is None
            and required_count is not None
            and available_count is not None
        ):
            missing_count = max(0, required_count - available_count)

        self.missing_count = missing_count
        self.required_count = required_count
        self.available_count = available_count

        formatted = message
        if missing_count is not None and str(missing_count) not in message:
            formatted = f"{message} (missing {missing_count} observations)"
        super().__init__(formatted)


class ValidationError(KadiError):
    """Raised when a caller-supplied argument or input dataset fails validation.

    Guarantees that the offending ``argument`` name appears in ``str(error)``
    without exposing raw potentially sensitive values (CC-03, CC-15).

    Args:
        message: Human-readable explanation of why validation failed.
        argument: Non-empty name of the invalid argument or field.

    Raises:
        ValueError: If ``argument`` is empty or whitespace-only.

    Example:
        >>> err = ValidationError("must be positive", argument="ttl_s")
        >>> "ttl_s" in str(err)
        True
    """

    argument: str

    def __init__(self, message: str, *, argument: str) -> None:
        """Initialize a validation error with a guaranteed argument name."""
        cleaned = argument.strip()
        if not cleaned:
            raise ValueError("ValidationError requires a non-empty 'argument' name.")
        self.argument = cleaned
        formatted = (
            message
            if cleaned in message
            else f"Invalid argument '{cleaned}': {message}"
        )
        super().__init__(formatted)


class ConfigurationError(KadiError):
    """Raised when required configuration or an optional extra is missing or invalid.

    Args:
        message: Human-readable explanation of the configuration error.
        key: Optional setting name or environment variable name (never its value).
        extra: Optional package extra required for the requested feature.

    Example:
        >>> err = ConfigurationError("Missing token", key="HAPI_APP_IDENTIFIER")
        >>> err.key
        'HAPI_APP_IDENTIFIER'
    """

    key: str | None
    extra: str | None

    def __init__(
        self,
        message: str,
        *,
        key: str | None = None,
        extra: str | None = None,
    ) -> None:
        """Initialize a configuration error."""
        self.key = key
        self.extra = extra
        super().__init__(message)
