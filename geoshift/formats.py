"""Universal vector format detection, reading, writing, and conversion.

Supported formats
-----------------
Input  (read):  GeoJSON, Shapefile, GeoPackage, KML, KMZ, GPX,
                GeoParquet, FlatGeobuf, CSV, PMTiles*
Output (write): GeoJSON, Shapefile, GeoPackage, KML, GPX,
                GeoParquet, FlatGeobuf, CSV, TopoJSON

* PMTiles input is handled in ``reverse.py`` — formats.py reads/writes
  pure vector formats only.

Any → Any Conversion Matrix (``convert_format``)
-------------------------------------------------
All combinations of supported input and output formats work via the
read → transform → write pipeline.  Tippecanoe is only required for the
PMTiles *output* path (handled by ``forward.py``).
"""

from __future__ import annotations

import csv as _csv
import json as _json
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .exceptions import InvalidInputFileError, UnsupportedFormatError

# ---------------------------------------------------------------------------
# Format registry
# ---------------------------------------------------------------------------

#: extension → canonical format name
EXTENSION_TO_FORMAT: Dict[str, str] = {
    # GeoJSON family
    ".geojson":     "GeoJSON",
    ".json":        "GeoJSON",
    # Shapefile
    ".shp":         "Shapefile",
    # GeoPackage
    ".gpkg":        "GeoPackage",
    # KML / KMZ / GPX
    ".kml":         "KML",
    ".kmz":         "KML",   # KMZ is a zipped KML — treat as same format
    ".gpx":         "GPX",
    # Modern columnar / binary
    ".parquet":     "GeoParquet",
    ".geoparquet":  "GeoParquet",
    ".fgb":         "FlatGeobuf",
    ".flatgeobuf":  "FlatGeobuf",
    # CSV (lat/lon)
    ".csv":         "CSV",
    # TopoJSON (write only)
    ".topojson":    "TopoJSON",
    # PMTiles (detected for informational purposes)
    ".pmtiles":     "PMTiles",
}

#: formats that can be read as GeoDataFrame
READABLE_FORMATS: List[str] = [
    "GeoJSON", "Shapefile", "GeoPackage", "KML", "GPX",
    "GeoParquet", "FlatGeobuf", "CSV",
]

#: formats that can be written from a GeoDataFrame
WRITABLE_FORMATS: List[str] = [
    "GeoJSON", "Shapefile", "GeoPackage", "KML", "GPX",
    "GeoParquet", "FlatGeobuf", "CSV", "TopoJSON",
]

#: human-readable extensions for the --format help text
VECTOR_EXTENSIONS: List[str] = [
    ".geojson", ".json", ".shp", ".gpkg", ".kml", ".gpx",
    ".parquet", ".geoparquet", ".fgb", ".csv",
]

#: OGR/GDAL driver names used by GeoPandas / Fiona
FORMAT_TO_DRIVER: Dict[str, str] = {
    "GeoJSON":   "GeoJSON",
    "Shapefile": "ESRI Shapefile",
    "GeoPackage":"GPKG",
    "KML":       "KML",
    "GPX":       "GPX",
    "FlatGeobuf":"FlatGeobuf",
}


# ---------------------------------------------------------------------------
# Format detection
# ---------------------------------------------------------------------------

def format_from_ext(ext_or_path: str) -> Optional[str]:
    """Return the format name for a file extension (no existence check).

    Args:
        ext_or_path: A file extension (e.g. ``".geojson"``, ``"shp"``) or
                     a full filename / Path-like string whose suffix is used.

    Returns:
        Format string (e.g. ``"GeoJSON"``) or ``None`` if not recognised.
    """
    s = str(ext_or_path).lower()
    # Normalise: extract suffix if a full path is given
    if "." in s.split("/")[-1]:
        from pathlib import PurePath
        s = PurePath(s).suffix
    if s and not s.startswith("."):
        s = "." + s
    return EXTENSION_TO_FORMAT.get(s)


def detect_format(path: Path) -> str:
    """Detect vector format from file extension, asserting the file exists.

    For pure extension-based lookup (no existence check) use
    :func:`format_from_ext`.

    Raises:
        InvalidInputFileError: File does not exist.
        UnsupportedFormatError: Extension not recognised.
    """
    if not path.exists():
        raise InvalidInputFileError(str(path), "file does not exist")
    ext = path.suffix.lower()
    fmt = EXTENSION_TO_FORMAT.get(ext)
    if fmt is None:
        raise UnsupportedFormatError(ext, list(EXTENSION_TO_FORMAT.keys()))
    return fmt


def is_readable(path: Path) -> bool:
    """Return True if the file can be read as a vector dataset."""
    ext = path.suffix.lower()
    fmt = EXTENSION_TO_FORMAT.get(ext, "")
    return fmt in READABLE_FORMATS


def is_writable_format(fmt_or_ext: str) -> bool:
    """Return True if the format/extension can be written."""
    fmt = EXTENSION_TO_FORMAT.get(fmt_or_ext.lower(), fmt_or_ext)
    return fmt in WRITABLE_FORMATS


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_geodataframe(
    path: Path,
    layer: Optional[str] = None,
    chunk_size: Optional[int] = None,
    bbox: Optional[Tuple[float, float, float, float]] = None,
) -> Any:
    """Read any supported vector file into a :class:`~geopandas.GeoDataFrame`.

    Engine priority: pyogrio (fastest) → fiona → default.

    Args:
        path: Input file.
        layer: Layer name/index for multi-layer sources.
        chunk_size: Read only the first *chunk_size* rows.
        bbox: ``(xmin, ymin, xmax, ymax)`` spatial filter.

    Returns:
        :class:`~geopandas.GeoDataFrame`
    """
    import geopandas as gpd

    fmt = detect_format(path)

    if fmt == "GeoParquet":
        return _read_parquet(path, bbox=bbox)

    if fmt == "CSV":
        return _read_csv(path)

    if fmt == "FlatGeobuf":
        return _read_flatgeobuf(path, bbox=bbox)

    kwargs: Dict[str, Any] = {}
    if layer is not None:
        kwargs["layer"] = layer
    if bbox is not None:
        kwargs["bbox"] = bbox

    engine = _best_engine()

    try:
        if chunk_size:
            return gpd.read_file(str(path), rows=chunk_size, engine=engine, **kwargs)
        return gpd.read_file(str(path), engine=engine, **kwargs)
    except Exception as exc:
        raise InvalidInputFileError(str(path), str(exc)) from exc


def _best_engine() -> str:
    try:
        import pyogrio  # noqa: F401
        return "pyogrio"
    except ImportError:
        return "fiona"


def _read_parquet(
    path: Path, bbox: Optional[Tuple[float, float, float, float]] = None
) -> Any:
    import geopandas as gpd

    try:
        gdf = gpd.read_parquet(str(path))
    except Exception as exc:
        raise InvalidInputFileError(str(path), str(exc)) from exc

    if bbox is not None:
        xmin, ymin, xmax, ymax = bbox
        gdf = gdf.cx[xmin:xmax, ymin:ymax]
    return gdf


def _read_flatgeobuf(
    path: Path, bbox: Optional[Tuple[float, float, float, float]] = None
) -> Any:
    import geopandas as gpd

    kwargs: Dict[str, Any] = {}
    if bbox is not None:
        kwargs["bbox"] = bbox
    try:
        return gpd.read_file(str(path), driver="FlatGeobuf", **kwargs)
    except Exception as exc:
        raise InvalidInputFileError(str(path), str(exc)) from exc


def _read_csv(path: Path) -> Any:
    """Read a CSV with lat/lon columns into a GeoDataFrame."""
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import Point

    df = pd.read_csv(str(path))
    lat_col = next(
        (c for c in df.columns if c.lower() in ("lat", "latitude", "y")), None
    )
    lon_col = next(
        (c for c in df.columns if c.lower() in ("lon", "lng", "longitude", "x")), None
    )
    if lat_col is None or lon_col is None:
        raise InvalidInputFileError(
            str(path), "CSV must contain lat/lon (or latitude/longitude) columns"
        )
    geometry = [Point(lon, lat) for lon, lat in zip(df[lon_col], df[lat_col])]
    return gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def write_geodataframe(
    gdf: Any,
    path: Path,
    fmt: Optional[str] = None,
    layer: Optional[str] = None,
) -> None:
    """Write a GeoDataFrame to any supported output format.

    The output format is auto-detected from *path*'s extension when *fmt*
    is not specified.

    Supported targets:
        GeoJSON, Shapefile, GeoPackage, KML, GPX, GeoParquet, FlatGeobuf,
        CSV, TopoJSON

    Args:
        gdf: Source GeoDataFrame.
        path: Destination file path.
        fmt: Format name override.
        layer: Layer name (GeoPackage, KML multi-layer targets).
    """
    if fmt is None:
        ext = path.suffix.lower()
        fmt = EXTENSION_TO_FORMAT.get(ext)
        if fmt is None:
            raise UnsupportedFormatError(ext, WRITABLE_FORMATS)

    if fmt not in WRITABLE_FORMATS:
        raise UnsupportedFormatError(fmt, WRITABLE_FORMATS)

    path.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "GeoParquet":
        _write_parquet(gdf, path)
        return

    if fmt == "FlatGeobuf":
        _write_flatgeobuf(gdf, path, layer=layer)
        return

    if fmt == "CSV":
        _write_csv(gdf, path)
        return

    if fmt == "TopoJSON":
        _write_topojson(gdf, path)
        return

    driver = FORMAT_TO_DRIVER.get(fmt)
    if driver is None:
        raise UnsupportedFormatError(fmt, WRITABLE_FORMATS)

    kwargs: Dict[str, Any] = {"driver": driver}
    if layer is not None:
        kwargs["layer"] = layer

    try:
        gdf.to_file(str(path), **kwargs)
    except Exception as exc:
        raise ValueError(f"Failed to write {fmt} to {path}: {exc}") from exc


def _write_parquet(gdf: Any, path: Path) -> None:
    try:
        gdf.to_parquet(str(path))
    except Exception as exc:
        raise ValueError(f"Failed to write GeoParquet: {exc}") from exc


def _write_flatgeobuf(gdf: Any, path: Path, layer: Optional[str] = None) -> None:
    kwargs: Dict[str, Any] = {"driver": "FlatGeobuf"}
    if layer:
        kwargs["layer"] = layer
    try:
        gdf.to_file(str(path), **kwargs)
    except Exception as exc:
        raise ValueError(f"Failed to write FlatGeobuf: {exc}") from exc


def _write_csv(gdf: Any, path: Path) -> None:
    """Write a GeoDataFrame to CSV with lon/lat columns."""
    try:
        df = gdf.copy()
        df["longitude"] = gdf.geometry.x
        df["latitude"]  = gdf.geometry.y
        df = df.drop(columns=["geometry"])
        df.to_csv(str(path), index=False)
    except Exception as exc:
        raise ValueError(f"Failed to write CSV: {exc}") from exc


def _write_topojson(gdf: Any, path: Path) -> None:
    """Write a GeoDataFrame to TopoJSON via geojson → topojson conversion."""
    import json as _json_mod

    # Build a GeoJSON FeatureCollection
    geojson_str = gdf.to_json()
    geojson = _json_mod.loads(geojson_str)

    # Attempt topojson library
    try:
        import topojson as tpj  # type: ignore[import]
        topo = tpj.Topology(geojson, prequantize=False)
        path.write_text(topo.to_json())
        return
    except ImportError:
        pass

    # Fallback: write minimal TopoJSON wrapper (arcs = GeoJSON coords)
    warnings.warn(
        "topojson library not installed; writing a minimal TopoJSON. "
        "Install with: pip install topojson",
        UserWarning,
        stacklevel=3,
    )
    topo: Dict[str, Any] = {  # type: ignore[no-redef]
        "type": "Topology",
        "objects": {
            "features": {
                "type": "GeometryCollection",
                "geometries": [f["geometry"] for f in geojson.get("features", [])],
            }
        },
        "arcs": [],
    }
    path.write_text(_json_mod.dumps(topo))


# ---------------------------------------------------------------------------
# Universal any→any conversion
# ---------------------------------------------------------------------------

def convert_format(
    input_path: Path,
    output_path: Path,
    input_layer: Optional[str] = None,
    output_layer: Optional[str] = None,
    reproject_to_wgs84: bool = True,
    fix_invalid: bool = True,
    attribute_filter: Optional[str] = None,
    include_attributes: Optional[List[str]] = None,
    bbox: Optional[Tuple[float, float, float, float]] = None,
) -> "ConversionSummary":
    """Convert any vector format to any other vector format.

    Supported input  → output pairs
    --------------------------------
    GeoJSON  → Shapefile, GeoPackage, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
    Shapefile→ GeoJSON, GeoPackage, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
    GeoPackage→GeoJSON, Shapefile, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
    KML/KMZ  → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf, CSV
    GPX      → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf, CSV
    GeoParquet→GeoJSON, Shapefile, GeoPackage, KML, FlatGeobuf, CSV, TopoJSON
    FlatGeobuf→GeoJSON, Shapefile, GeoPackage, KML, GeoParquet, CSV, TopoJSON
    CSV      → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf

    Args:
        input_path: Source file.
        output_path: Destination file (extension determines output format).
        input_layer: Layer to read (multi-layer sources).
        output_layer: Layer name to write (multi-layer targets).
        reproject_to_wgs84: Reproject to EPSG:4326 before writing (default True).
        fix_invalid: Auto-repair invalid geometries (default True).
        attribute_filter: pandas ``query()`` string filter.
        include_attributes: Columns to keep (``None`` = all).
        bbox: Spatial filter ``(xmin, ymin, xmax, ymax)`` in WGS84.

    Returns:
        :class:`ConversionSummary` with input/output info.

    Raises:
        InvalidInputFileError: Input file missing or unreadable.
        UnsupportedFormatError: Input or output format not supported.
    """
    import time
    from .utils import ensure_epsg4326, fix_geometries, apply_attribute_filter

    t0 = time.monotonic()

    gdf = read_geodataframe(input_path, layer=input_layer, bbox=bbox)
    input_count = len(gdf)
    input_fmt   = detect_format(input_path)

    if fix_invalid:
        gdf = fix_geometries(gdf)

    if reproject_to_wgs84:
        gdf = ensure_epsg4326(gdf)

    if attribute_filter:
        try:
            gdf = apply_attribute_filter(gdf, attribute_filter)
        except Exception as exc:
            warnings.warn(f"Attribute filter ignored: {exc}", UserWarning, stacklevel=2)

    if include_attributes:
        keep = list(include_attributes) + ["geometry"]
        gdf = gdf[[c for c in keep if c in gdf.columns]]

    output_fmt = EXTENSION_TO_FORMAT.get(output_path.suffix.lower())
    if output_fmt is None:
        raise UnsupportedFormatError(output_path.suffix, WRITABLE_FORMATS)

    write_geodataframe(gdf, output_path, fmt=output_fmt, layer=output_layer)

    duration = time.monotonic() - t0
    size = output_path.stat().st_size if output_path.exists() else 0

    return ConversionSummary(
        input_path=input_path.resolve(),
        output_path=output_path.resolve(),
        input_format=input_fmt,
        output_format=output_fmt,
        input_features=input_count,
        output_features=len(gdf),
        size_bytes=size,
        duration_seconds=round(duration, 3),
    )


# ---------------------------------------------------------------------------
# ConversionSummary
# ---------------------------------------------------------------------------

from dataclasses import dataclass  # noqa: E402


@dataclass
class ConversionSummary:
    """Result of a :func:`convert_format` operation."""

    input_path: Path
    output_path: Path
    input_format: str
    output_format: str
    input_features: int
    output_features: int
    size_bytes: int = 0
    duration_seconds: float = 0.0
    # size_mb is derived; callers may pass it explicitly or let post_init compute it
    size_mb: float = 0.0

    def __post_init__(self) -> None:
        if self.size_mb == 0.0 and self.size_bytes > 0:
            self.size_mb = round(self.size_bytes / 1024 / 1024, 3)

    def __str__(self) -> str:
        return (
            f"{self.input_format} → {self.output_format}: "
            f"{self.output_features:,} features, "
            f"{self.size_mb} MB → {self.output_path.name}"
        )


# ---------------------------------------------------------------------------
# Layer listing
# ---------------------------------------------------------------------------

def list_layers(path: Path) -> List[str]:
    """Return layer names for multi-layer formats (GPKG, KML, etc.)."""
    # PMTiles layers
    if path.suffix.lower() == ".pmtiles":
        from .pmtiles_reader import list_pmtiles_layers
        return list_pmtiles_layers(path)

    try:
        import fiona  # type: ignore[import]
        return fiona.listlayers(str(path))
    except Exception:
        pass

    try:
        import pyogrio  # type: ignore[import]
        info = pyogrio.list_layers(str(path))
        return [row[0] for row in info]
    except Exception:
        pass

    return []
