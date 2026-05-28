"""geoshift — universal geo-format converter.

Convert any vector format to any other, with bidirectional PMTiles support.

Quickstart::

    from geoshift import Vector2PM, Extractor, Converter

    # Any vector → PMTiles (requires tippecanoe)
    v = Vector2PM()
    result = v.convert("buildings.geojson", "buildings.pmtiles", max_zoom=16)

    # PMTiles → any vector format (pure Python, no CLI needed)
    ext = Extractor()
    ext.extract("buildings.pmtiles", "buildings.gpkg")
    ext.extract("buildings.pmtiles", "buildings.parquet")
    ext.extract("buildings.pmtiles", "buildings.shp", layer="buildings")
    ext.extract_all_layers("world.pmtiles", "./layers/", output_format="geojson")

    # Any vector format → any other
    from geoshift import convert_format
    convert_format("data.shp", "data.geojson")
    convert_format("data.gpkg", "data.parquet")
    convert_format("data.kml", "data.fgb")
    convert_format("data.csv", "data.gpkg")
    convert_format("data.geojson", "data.topojson")
"""

from .core import Converter
from .exceptions import (
    ConfigurationError,
    ConversionError,
    CRSReprojectionWarning,
    ExtractionError,
    FileSizeLimitWarning,
    GeometryRepairWarning,
    InvalidBBoxError,
    InvalidGeometryError,
    InvalidInputFileError,
    MergeError,
    PMTilesNotFoundError,
    TippecanoeNotFoundError,
    TippecanoeVersionError,
    UnsupportedFormatError,
)
from .formats import convert_format, detect_format, format_from_ext, list_layers, ConversionSummary
from .forward import Vector2PM
from .merge import merge_pmtiles, validate_pmtiles
from .models import (
    BatchResult,
    ConversionResult,
    ExtractionConfig,
    ExtractionResult,
    LayerInfo,
    PMTilesMetadata,
    Vector2PMConfig,
)
from .preview import generate_preview
from .reverse import Extractor
from .version import __version__, __version_tuple__

__all__ = [
    # ── Main classes ────────────────────────────────────────
    "Vector2PM",   # any vector → PMTiles
    "Extractor",   # PMTiles → any vector
    "Converter",   # any vector → any vector (convenience wrapper)
    # ── Top-level functions ─────────────────────────────────
    "convert_format",   # any vector → any vector
    "detect_format",
    "format_from_ext",
    "list_layers",
    # ── Models ──────────────────────────────────────────────
    "Vector2PMConfig",
    "ExtractionConfig",
    "ConversionResult",
    "ExtractionResult",
    "ConversionSummary",
    "BatchResult",
    "PMTilesMetadata",
    "LayerInfo",
    # ── Utility functions ───────────────────────────────────
    "merge_pmtiles",
    "validate_pmtiles",
    "generate_preview",
    # ── Exceptions ──────────────────────────────────────────
    "TippecanoeNotFoundError",
    "TippecanoeVersionError",
    "PMTilesNotFoundError",
    "InvalidInputFileError",
    "UnsupportedFormatError",
    "InvalidGeometryError",
    "ConversionError",
    "ExtractionError",
    "InvalidBBoxError",
    "MergeError",
    "ConfigurationError",
    # ── Warnings ────────────────────────────────────────────
    "FileSizeLimitWarning",
    "CRSReprojectionWarning",
    "GeometryRepairWarning",
    # ── Version ─────────────────────────────────────────────
    "__version__",
    "__version_tuple__",
]
