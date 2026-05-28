"""High-level convenience API for geoshift.

Ties together Vector2PM (forward), Extractor (reverse), and
convert_format (any→any) into a unified ``Converter`` facade.

Example::

    from geoshift import Converter

    c = Converter()

    # Any vector → any vector
    c.convert("data.shp",    "data.geojson")
    c.convert("data.gpkg",   "data.parquet")
    c.convert("data.kml",    "data.fgb")
    c.convert("data.csv",    "data.gpkg")
    c.convert("data.geojson","data.topojson")

    # PMTiles → any vector
    c.extract_pmtiles("world.pmtiles", "world.gpkg")
    c.extract_pmtiles("world.pmtiles", "world.parquet", layer="roads")

    # Any vector → PMTiles  (requires tippecanoe)
    c.to_pmtiles("data.gpkg", "data.pmtiles", max_zoom=16)

    # Typed helpers
    c.to_geojson("data.shp",    "data.geojson")
    c.to_gpkg("data.geojson",   "data.gpkg", output_layer="features")
    c.to_parquet("data.geojson","data.parquet")
    c.to_flatgeobuf("data.gpkg","data.fgb")
    c.to_kml("data.geojson",    "data.kml")
    c.to_csv("data.geojson",    "data.csv")
    c.to_topojson("data.geojson","data.topojson")
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

from .forward import Vector2PM
from .formats import convert_format as _convert_format, ConversionSummary
from .models import (
    BatchResult,
    ConversionResult,
    ExtractionResult,
    PMTilesMetadata,
    Vector2PMConfig,
)
from .reverse import Extractor


class Converter:
    """Universal geo-format converter.

    Combines forward (vector→PMTiles), reverse (PMTiles→vector), and
    any-to-any vector format conversion in one class.
    """

    # ------------------------------------------------------------------
    # Universal entry point
    # ------------------------------------------------------------------

    def convert(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        *,
        input_layer: Optional[str] = None,
        output_layer: Optional[str] = None,
        bbox: Optional[tuple] = None,
        attribute_filter: Optional[str] = None,
        include_attributes: Optional[list] = None,
    ) -> ConversionSummary:
        """Convert any vector format to any other vector format.

        The output format is determined automatically from *output_path*'s
        extension.  Supported output formats: GeoJSON, Shapefile, GeoPackage,
        KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON.

        Args:
            input_path: Source file.
            output_path: Destination file (extension sets format).
            input_layer: Layer to read (multi-layer sources).
            output_layer: Layer name to write (multi-layer targets).
            bbox: ``(xmin, ymin, xmax, ymax)`` WGS84 spatial filter.
            attribute_filter: pandas ``query()`` string.
            include_attributes: Column names to keep.

        Returns:
            :class:`~geoshift.formats.ConversionSummary`
        """
        return _convert_format(
            Path(input_path),
            Path(output_path),
            input_layer=input_layer,
            output_layer=output_layer,
            bbox=bbox,
            attribute_filter=attribute_filter,
            include_attributes=include_attributes,
        )

    # ------------------------------------------------------------------
    # PMTiles paths
    # ------------------------------------------------------------------

    def to_pmtiles(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        *,
        min_zoom: int = 0,
        max_zoom: int = 14,
        layer: Optional[str] = None,
        **kwargs: Any,
    ) -> ConversionResult:
        """Convert any vector format to PMTiles (requires tippecanoe).

        Args:
            input_path: Source vector file.
            output_path: Destination ``.pmtiles`` file.
            min_zoom: Minimum zoom level.
            max_zoom: Maximum zoom level.
            layer: Output layer name override.

        Returns:
            :class:`~geoshift.models.ConversionResult`
        """
        v = Vector2PM()
        return v.convert(
            input_path,
            output_path,
            min_zoom=min_zoom,
            max_zoom=max_zoom,
            layer_name=layer,
            **kwargs,
        )

    def extract_pmtiles(
        self,
        pmtiles_path: Union[str, Path],
        output_path: Union[str, Path],
        *,
        layer: Optional[str] = None,
        bbox: Optional[tuple] = None,
        zoom: Optional[int] = None,
        **kwargs: Any,
    ) -> ExtractionResult:
        """Extract PMTiles to any vector format.

        The output format is inferred from *output_path*'s extension.

        Args:
            pmtiles_path: Source ``.pmtiles`` file.
            output_path: Destination file.
            layer: Layer name to extract.
            bbox: ``(xmin, ymin, xmax, ymax)`` WGS84 filter.
            zoom: Zoom level to extract.

        Returns:
            :class:`~geoshift.models.ExtractionResult`
        """
        ext = Extractor()
        result = ext.extract(
            pmtiles_path,
            output_path,
            layer=layer,
            bbox=bbox,
            zoom=zoom,
            **kwargs,
        )
        assert isinstance(result, ExtractionResult)
        return result

    # ------------------------------------------------------------------
    # Typed helpers (input → specific output format)
    # ------------------------------------------------------------------

    def to_geojson(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to GeoJSON."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_shapefile(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to ESRI Shapefile."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_gpkg(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
        output_layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to GeoPackage."""
        _convert_format(
            Path(input_path), Path(output_path),
            input_layer=layer, output_layer=output_layer,
        )
        return Path(output_path)

    def to_kml(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to KML."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_parquet(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to GeoParquet."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_flatgeobuf(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to FlatGeobuf."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_csv(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any point vector format to CSV with lon/lat columns."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)

    def to_topojson(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        layer: Optional[str] = None,
    ) -> Path:
        """Convert any vector format to TopoJSON."""
        _convert_format(Path(input_path), Path(output_path), input_layer=layer)
        return Path(output_path)
