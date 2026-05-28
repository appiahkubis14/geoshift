"""Custom exception hierarchy for geoshift."""

from __future__ import annotations


class Vector2PMError(Exception):
    """Base exception for all geoshift errors."""


class TippecanoeNotFoundError(Vector2PMError):
    """Raised when tippecanoe binary is not found on the system.

    Attributes:
        message: Human-readable install instructions.
    """

    def __init__(self) -> None:
        super().__init__(
            "tippecanoe is not installed or not in PATH.\n\n"
            "Installation instructions:\n"
            "  Ubuntu/Debian : sudo apt-get install tippecanoe\n"
            "  macOS         : brew install tippecanoe\n"
            "  From source   : https://github.com/felt/tippecanoe#installation\n"
            "  Docker        : docker run ghcr.io/yourusername/geoshift:latest"
        )


class TippecanoeVersionError(Vector2PMError):
    """Raised when the installed tippecanoe version is too old.

    Args:
        found: Version string that was detected.
        required: Minimum required version string.
    """

    def __init__(self, found: str, required: str) -> None:
        super().__init__(
            f"tippecanoe {found} found, but >={required} is required. "
            "Please upgrade: https://github.com/felt/tippecanoe#installation"
        )


class PMTilesNotFoundError(Vector2PMError):
    """Raised when pmtiles CLI binary is not found."""

    def __init__(self) -> None:
        super().__init__(
            "pmtiles CLI is not installed.\n\n"
            "Install from: https://github.com/protomaps/go-pmtiles/releases\n"
            "  macOS: brew install pmtiles\n"
            "  Linux: download binary from GitHub releases"
        )


class InvalidInputFileError(Vector2PMError):
    """Raised when the input file is missing or unreadable.

    Args:
        path: Path to the problematic file.
        reason: Optional additional context.
    """

    def __init__(self, path: str, reason: str = "") -> None:
        msg = f"Cannot read input file: {path}"
        if reason:
            msg += f" ({reason})"
        super().__init__(msg)


class UnsupportedFormatError(Vector2PMError):
    """Raised when an unsupported file format is encountered.

    Args:
        fmt: The format that is not supported.
        supported: List of supported formats.
    """

    def __init__(self, fmt: str, supported: list[str] | None = None) -> None:
        msg = f"Unsupported format: {fmt}"
        if supported:
            msg += f". Supported formats: {', '.join(supported)}"
        super().__init__(msg)


class InvalidGeometryError(Vector2PMError):
    """Raised when geometry data is invalid and cannot be repaired."""


class ConversionError(Vector2PMError):
    """Raised when the tippecanoe conversion process fails.

    Args:
        returncode: Process return code.
        stderr: Standard error output from tippecanoe.
    """

    def __init__(self, returncode: int, stderr: str) -> None:
        super().__init__(
            f"tippecanoe exited with code {returncode}.\n"
            f"stderr: {stderr.strip()}"
        )
        self.returncode = returncode
        self.stderr = stderr


class ExtractionError(Vector2PMError):
    """Raised when PMTiles extraction fails."""


class InvalidBBoxError(Vector2PMError):
    """Raised when a bounding box specification is malformed.

    Args:
        bbox: The raw bbox string that was rejected.
    """

    def __init__(self, bbox: str) -> None:
        super().__init__(
            f"Invalid bounding box: '{bbox}'. "
            "Expected format: 'xmin,ymin,xmax,ymax' (WGS84 lon/lat)"
        )


class MergeError(Vector2PMError):
    """Raised when merging PMTiles files fails."""


class ConfigurationError(Vector2PMError):
    """Raised for invalid configuration values."""


class FileSizeLimitWarning(UserWarning):
    """Warning issued when a file exceeds the recommended size limit."""


class CRSReprojectionWarning(UserWarning):
    """Warning issued when geometry is reprojected to EPSG:4326."""


class GeometryRepairWarning(UserWarning):
    """Warning issued when invalid geometries are auto-repaired."""
