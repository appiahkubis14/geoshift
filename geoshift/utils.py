"""Utility helpers: subprocess, geometry repair, CRS, file-size, bbox parsing."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import warnings
from pathlib import Path
from typing import Any, Generator, Optional

from rich.console import Console

from .exceptions import (
    CRSReprojectionWarning,
    FileSizeLimitWarning,
    GeometryRepairWarning,
    InvalidBBoxError,
    TippecanoeNotFoundError,
    TippecanoeVersionError,
)

console = Console(stderr=True)

# Minimum tippecanoe version required
_MIN_TIPPECANOE = (1, 35, 0)

# File size thresholds
LARGE_FILE_BYTES = 500 * 1024 * 1024  # 500 MB
CHUNK_THRESHOLD_FEATURES = 100_000


def find_executable(name: str) -> Optional[str]:
    """Return the full path to an executable, or None if not found.

    Args:
        name: Executable name (e.g., ``"tippecanoe"``).

    Returns:
        Absolute path string, or ``None``.
    """
    return shutil.which(name)


def check_tippecanoe() -> str:
    """Verify tippecanoe is installed and meets the minimum version requirement.

    Returns:
        Version string of the installed tippecanoe (e.g., ``"2.17.0"``).

    Raises:
        TippecanoeNotFoundError: If tippecanoe binary is not on PATH.
        TippecanoeVersionError: If version is below the minimum requirement.
    """
    path = find_executable("tippecanoe")
    if path is None:
        raise TippecanoeNotFoundError()

    try:
        result = subprocess.run(
            ["tippecanoe", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = result.stdout + result.stderr
    except (subprocess.SubprocessError, OSError):
        raise TippecanoeNotFoundError()

    version_str = _parse_tippecanoe_version(output)
    if version_str:
        major, minor, patch = _split_version(version_str)
        if (major, minor, patch) < _MIN_TIPPECANOE:
            required = ".".join(str(x) for x in _MIN_TIPPECANOE)
            raise TippecanoeVersionError(version_str, required)
        return version_str
    return "unknown"


def _parse_tippecanoe_version(text: str) -> Optional[str]:
    """Extract version string from tippecanoe --version output."""
    match = re.search(r"(\d+\.\d+(?:\.\d+)?)", text)
    return match.group(1) if match else None


def _split_version(v: str) -> tuple[int, int, int]:
    """Split a dotted version string to a 3-tuple of ints."""
    parts = v.split(".")
    while len(parts) < 3:
        parts.append("0")
    return int(parts[0]), int(parts[1]), int(parts[2])


def run_command(
    cmd: list[str],
    *,
    timeout: Optional[int] = None,
    cwd: Optional[Path] = None,
) -> subprocess.CompletedProcess[str]:
    """Run a shell command and return the completed process.

    Args:
        cmd: Command and argument list.
        timeout: Optional timeout in seconds.
        cwd: Working directory for the subprocess.

    Returns:
        :class:`subprocess.CompletedProcess` instance.

    Raises:
        subprocess.TimeoutExpired: If timeout is exceeded.
    """
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=cwd,
    )


def parse_bbox(raw: str) -> tuple[float, float, float, float]:
    """Parse a comma-separated bounding-box string into a 4-float tuple.

    Args:
        raw: String in format ``"xmin,ymin,xmax,ymax"`` (WGS84).

    Returns:
        Tuple ``(xmin, ymin, xmax, ymax)``.

    Raises:
        InvalidBBoxError: If the string cannot be parsed.
    """
    try:
        parts = [float(p.strip()) for p in raw.split(",")]
        if len(parts) != 4:
            raise InvalidBBoxError(raw)
        xmin, ymin, xmax, ymax = parts
        if xmin >= xmax or ymin >= ymax:
            raise InvalidBBoxError(raw)
        return xmin, ymin, xmax, ymax
    except (ValueError, TypeError):
        raise InvalidBBoxError(raw)


def file_size_bytes(path: Path) -> int:
    """Return the size of *path* in bytes (0 if file does not exist)."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def warn_if_large_file(path: Path, threshold: int = LARGE_FILE_BYTES) -> None:
    """Emit a UserWarning if *path* exceeds *threshold* bytes.

    Args:
        path: File to check.
        threshold: Size threshold in bytes.
    """
    size = file_size_bytes(path)
    if size > threshold:
        size_mb = size / (1024 * 1024)
        warnings.warn(
            f"{path.name} is {size_mb:.0f} MB. "
            "Large files will be processed in streaming chunks.",
            FileSizeLimitWarning,
            stacklevel=3,
        )


def ensure_epsg4326(gdf: Any) -> Any:
    """Reproject *gdf* to EPSG:4326 if it is not already in that CRS.

    Args:
        gdf: A :class:`geopandas.GeoDataFrame`.

    Returns:
        The same GeoDataFrame, reprojected if necessary.
    """
    import geopandas as gpd  # noqa: F401 – validated at runtime

    if gdf.crs is None:
        warnings.warn(
            "GeoDataFrame has no CRS. Assuming EPSG:4326.",
            CRSReprojectionWarning,
            stacklevel=2,
        )
        gdf = gdf.set_crs("EPSG:4326")
    elif gdf.crs.to_epsg() != 4326:
        warnings.warn(
            f"Reprojecting from {gdf.crs.to_epsg()} to EPSG:4326.",
            CRSReprojectionWarning,
            stacklevel=2,
        )
        gdf = gdf.to_crs("EPSG:4326")
    return gdf


def fix_geometries(gdf: Any) -> Any:
    """Auto-repair invalid geometries using ``buffer(0)`` trick.

    Args:
        gdf: A :class:`geopandas.GeoDataFrame`.

    Returns:
        GeoDataFrame with repaired geometries.
    """
    invalid_mask = ~gdf.geometry.is_valid
    invalid_count = int(invalid_mask.sum())
    if invalid_count:
        warnings.warn(
            f"Auto-repairing {invalid_count} invalid geometr{'y' if invalid_count == 1 else 'ies'} "
            "using buffer(0).",
            GeometryRepairWarning,
            stacklevel=2,
        )
        gdf = gdf.copy()
        gdf.loc[invalid_mask, "geometry"] = (
            gdf.loc[invalid_mask, "geometry"].buffer(0)
        )
    return gdf


def stream_geojson_features(
    path: Path, chunk_size: int = CHUNK_THRESHOLD_FEATURES
) -> Generator[list[dict[str, Any]], None, None]:
    """Stream features from a GeoJSON file in chunks to reduce memory usage.

    Args:
        path: Path to the GeoJSON file.
        chunk_size: Number of features per yielded chunk.

    Yields:
        Lists of GeoJSON feature dicts, each list up to *chunk_size* items.
    """
    import ijson  # type: ignore[import]

    with open(path, "rb") as fh:
        chunk: list[dict[str, Any]] = []
        for feature in ijson.items(fh, "features.item"):
            chunk.append(feature)
            if len(chunk) >= chunk_size:
                yield chunk
                chunk = []
        if chunk:
            yield chunk


def write_geojson_tempfile(features: list[dict[str, Any]]) -> Path:
    """Write a list of GeoJSON features to a temporary file.

    Args:
        features: List of GeoJSON feature dicts.

    Returns:
        :class:`Path` to the temporary file (caller is responsible for deletion).
    """
    fd, tmp_path = tempfile.mkstemp(suffix=".geojson")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": features}, fh)
    except Exception:
        os.unlink(tmp_path)
        raise
    return Path(tmp_path)


def apply_attribute_filter(gdf: Any, where_clause: str) -> Any:
    """Filter a GeoDataFrame by a SQL-like WHERE expression.

    Uses :meth:`geopandas.GeoDataFrame.query` under the hood.

    Args:
        gdf: Source GeoDataFrame.
        where_clause: A pandas query string (e.g., ``"area > 100"``).

    Returns:
        Filtered GeoDataFrame.
    """
    try:
        return gdf.query(where_clause)
    except Exception as exc:
        raise ValueError(
            f"Could not apply attribute filter '{where_clause}': {exc}"
        ) from exc


def human_size(num_bytes: int) -> str:
    """Format a byte count as a human-readable string.

    Args:
        num_bytes: Raw byte count.

    Returns:
        String such as ``"12.3 MB"`` or ``"4.0 GB"``.
    """
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num_bytes) < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes = int(num_bytes / 1024.0)
    return f"{num_bytes:.1f} PB"


def safe_unlink(path: Path) -> None:
    """Delete *path* silently, ignoring errors if it does not exist."""
    try:
        path.unlink()
    except OSError:
        pass


def load_config_file() -> dict[str, Any]:
    """Load the user-level configuration file (~/.geoshift/config.yaml).

    Returns:
        Parsed YAML dict, or an empty dict if the file does not exist.
    """
    config_path = Path.home() / ".geoshift" / "config.yaml"
    if not config_path.exists():
        return {}
    try:
        import yaml  # type: ignore[import]

        with open(config_path) as fh:
            data = yaml.safe_load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config_file(data: dict[str, Any]) -> None:
    """Persist configuration to ~/.geoshift/config.yaml.

    Args:
        data: Configuration dict to save.
    """
    config_dir = Path.home() / ".geoshift"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "config.yaml"
    try:
        import yaml  # type: ignore[import]

        with open(config_path, "w") as fh:
            yaml.safe_dump(data, fh)
    except ImportError:
        import json as _json

        with open(config_path, "w") as fh:
            _json.dump(data, fh, indent=2)
