"""Pydantic models for geoshift configuration and results."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Vector2PMConfig(BaseModel):
    """Configuration for forward conversion (vector → PMTiles).

    Attributes:
        min_zoom: Minimum zoom level to generate tiles for.
        max_zoom: Maximum zoom level to generate tiles for.
        simplification: Douglas-Peucker simplification factor (higher = more simplified).
        tile_size: Tile size in pixels (256 or 512).
        drop_densest_as_needed: Drop densest tiles when file is too large.
        detect_shared_borders: Preserve topology along shared borders.
        no_tile_compression: Disable tile compression.
        layer_name: Layer name in the output PMTiles (default: derived from file stem).
        attribute_filter: SQL WHERE clause to filter features.
        include_attributes: List of attribute names to retain (empty = all).
        exclude_attributes: List of attribute names to exclude.
        limit_features: Maximum number of features to include.
        full_detail: Tile detail at max zoom (default: 12).
        low_detail: Tile detail at lower zooms (default: 12).
        minimum_detail: Minimum tile detail allowed (default: 7).
        buffer: Tile buffer size in pixels.
        extra_args: Extra raw arguments forwarded to tippecanoe.
        chunk_size: Number of features per chunk when streaming large files.
    """

    model_config = ConfigDict(extra="forbid")

    min_zoom: int = Field(default=0, ge=0, le=22, description="Minimum zoom level")
    max_zoom: int = Field(default=14, ge=0, le=22, description="Maximum zoom level")
    simplification: float = Field(
        default=10.0, ge=0.0, le=100.0, description="Simplification factor"
    )
    tile_size: int = Field(default=512, description="Tile size in pixels")
    drop_densest_as_needed: bool = Field(
        default=True, description="Drop densest tiles when oversized"
    )
    detect_shared_borders: bool = Field(
        default=True, description="Preserve shared polygon borders"
    )
    no_tile_compression: bool = Field(default=False, description="Disable compression")
    layer_name: Optional[str] = Field(default=None, description="Output layer name")
    attribute_filter: Optional[str] = Field(
        default=None, description="SQL WHERE clause for feature filtering"
    )
    include_attributes: list[str] = Field(
        default_factory=list, description="Attributes to include (empty = all)"
    )
    exclude_attributes: list[str] = Field(
        default_factory=list, description="Attributes to exclude"
    )
    limit_features: Optional[int] = Field(
        default=None, ge=1, description="Maximum number of features"
    )
    full_detail: int = Field(default=12, ge=1, le=32, description="Detail at max zoom")
    low_detail: int = Field(default=12, ge=1, le=32, description="Detail at low zooms")
    minimum_detail: int = Field(default=7, ge=1, le=32, description="Minimum detail")
    buffer: int = Field(default=5, ge=0, le=64, description="Tile buffer pixels")
    extra_args: list[str] = Field(
        default_factory=list, description="Extra tippecanoe arguments"
    )
    chunk_size: int = Field(
        default=100_000, ge=1000, description="Streaming chunk size (features)"
    )

    @field_validator("tile_size")
    @classmethod
    def _validate_tile_size(cls, v: int) -> int:
        if v not in (256, 512):
            raise ValueError("tile_size must be 256 or 512")
        return v

    @model_validator(mode="after")
    def _validate_zoom_range(self) -> "Vector2PMConfig":
        if self.min_zoom > self.max_zoom:
            raise ValueError(
                f"min_zoom ({self.min_zoom}) must be <= max_zoom ({self.max_zoom})"
            )
        return self


class ExtractionConfig(BaseModel):
    """Configuration for reverse extraction (PMTiles → vector).

    Attributes:
        bbox: Bounding box as (xmin, ymin, xmax, ymax) in WGS84.
        zoom: Specific zoom level to extract tiles from.
        layers: Layer names to extract (empty = all).
        attribute_filter: SQL WHERE clause for feature filtering.
        include_attributes: Attributes to include (empty = all).
        simplification: Simplification tolerance to apply post-extraction.
        limit_features: Maximum number of features to return.
    """

    model_config = ConfigDict(extra="forbid")

    bbox: Optional[tuple[float, float, float, float]] = Field(
        default=None, description="(xmin, ymin, xmax, ymax) in WGS84"
    )
    zoom: Optional[int] = Field(
        default=None, ge=0, le=22, description="Zoom level to extract"
    )
    layers: list[str] = Field(
        default_factory=list, description="Layer names to extract"
    )
    attribute_filter: Optional[str] = Field(
        default=None, description="SQL-like WHERE clause"
    )
    include_attributes: list[str] = Field(
        default_factory=list, description="Attributes to keep"
    )
    simplification: float = Field(
        default=0.0, ge=0.0, description="Simplification tolerance (0 = disabled)"
    )
    limit_features: Optional[int] = Field(
        default=None, ge=1, description="Maximum features to return"
    )

    @field_validator("bbox")
    @classmethod
    def _validate_bbox(
        cls, v: tuple[float, float, float, float] | None
    ) -> tuple[float, float, float, float] | None:
        if v is None:
            return v
        xmin, ymin, xmax, ymax = v
        if xmin >= xmax:
            raise ValueError("bbox xmin must be less than xmax")
        if ymin >= ymax:
            raise ValueError("bbox ymin must be less than ymax")
        if not (-180 <= xmin <= 180 and -180 <= xmax <= 180):
            raise ValueError("bbox longitudes must be in [-180, 180]")
        if not (-90 <= ymin <= 90 and -90 <= ymax <= 90):
            raise ValueError("bbox latitudes must be in [-90, 90]")
        return v


class LayerInfo(BaseModel):
    """Metadata about a single layer within a PMTiles file.

    Attributes:
        name: Layer name.
        feature_count: Approximate number of features.
        geometry_types: Set of geometry type strings.
        fields: Mapping of field name to field type.
        min_zoom: Minimum zoom level the layer appears at.
        max_zoom: Maximum zoom level.
    """

    name: str
    feature_count: int = 0
    geometry_types: list[str] = Field(default_factory=list)
    fields: dict[str, str] = Field(default_factory=dict)
    min_zoom: int = 0
    max_zoom: int = 22


class PMTilesMetadata(BaseModel):
    """Comprehensive metadata for a PMTiles file.

    Attributes:
        version: PMTiles spec version.
        bounds: (xmin, ymin, xmax, ymax) in WGS84.
        min_zoom: Minimum zoom level.
        max_zoom: Maximum zoom level.
        center: (lon, lat, zoom) default center.
        layers: Layer information.
        tile_count: Approximate total tile count.
        format: Tile format (e.g., 'pbf').
        attribution: Attribution string.
        description: Human-readable description.
        raw: Raw metadata dict from the file.
    """

    version: int = 3
    bounds: Optional[tuple[float, float, float, float]] = None
    min_zoom: int = 0
    max_zoom: int = 14
    center: Optional[tuple[float, float, int]] = None
    layers: list[LayerInfo] = Field(default_factory=list)
    tile_count: int = 0
    format: str = "pbf"
    attribution: str = ""
    description: str = ""
    raw: dict[str, Any] = Field(default_factory=dict)


class ConversionResult(BaseModel):
    """Result of a forward conversion operation.

    Attributes:
        success: Whether conversion succeeded.
        output_path: Absolute path to the output PMTiles file.
        feature_count: Number of features processed.
        size_bytes: Output file size in bytes.
        size_mb: Output file size in megabytes.
        duration_seconds: Wall-clock conversion time.
        warnings: List of non-fatal warning messages.
        tippecanoe_version: Version of tippecanoe used.
        config: Configuration used for conversion.
    """

    success: bool
    output_path: Path
    feature_count: int = 0
    size_bytes: int = 0
    size_mb: float = 0.0
    duration_seconds: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    tippecanoe_version: str = ""
    config: Optional[Vector2PMConfig] = None

    @model_validator(mode="after")
    def _compute_size_mb(self) -> "ConversionResult":
        if self.size_bytes > 0 and self.size_mb == 0.0:
            self.size_mb = round(self.size_bytes / (1024 * 1024), 3)
        return self


class ExtractionResult(BaseModel):
    """Result of a reverse extraction operation.

    Attributes:
        success: Whether extraction succeeded.
        output_path: Absolute path to the output file.
        feature_count: Number of features extracted.
        size_bytes: Output file size.
        duration_seconds: Wall-clock time.
        warnings: Non-fatal warnings.
        layers_extracted: Names of layers that were extracted.
    """

    success: bool
    output_path: Path
    feature_count: int = 0
    size_bytes: int = 0
    duration_seconds: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    layers_extracted: list[str] = Field(default_factory=list)


class BatchResult(BaseModel):
    """Aggregated result of a batch conversion.

    Attributes:
        total: Total files attempted.
        succeeded: Files that converted successfully.
        failed: Files that failed.
        results: Per-file results.
        duration_seconds: Total wall-clock time.
    """

    total: int = 0
    succeeded: int = 0
    failed: int = 0
    results: list[ConversionResult] = Field(default_factory=list)
    duration_seconds: float = 0.0
