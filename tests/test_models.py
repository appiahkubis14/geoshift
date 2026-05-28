"""Unit tests for geoshift.models."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from geoshift.models import (
    BatchResult,
    ConversionResult,
    ExtractionConfig,
    ExtractionResult,
    LayerInfo,
    PMTilesMetadata,
    Vector2PMConfig,
)


class TestVector2PMConfig:
    """Tests for Vector2PMConfig validation."""

    def test_defaults(self) -> None:
        cfg = Vector2PMConfig()
        assert cfg.min_zoom == 0
        assert cfg.max_zoom == 14
        assert cfg.simplification == 10.0
        assert cfg.tile_size == 512
        assert cfg.drop_densest_as_needed is True
        assert cfg.detect_shared_borders is True

    def test_valid_custom_values(self) -> None:
        cfg = Vector2PMConfig(min_zoom=5, max_zoom=18, simplification=5.0, tile_size=256)
        assert cfg.min_zoom == 5
        assert cfg.max_zoom == 18
        assert cfg.simplification == 5.0
        assert cfg.tile_size == 256

    def test_zoom_range_invalid(self) -> None:
        with pytest.raises(ValidationError, match="min_zoom"):
            Vector2PMConfig(min_zoom=15, max_zoom=10)

    def test_tile_size_invalid(self) -> None:
        with pytest.raises(ValidationError):
            Vector2PMConfig(tile_size=1024)

    def test_negative_min_zoom_invalid(self) -> None:
        with pytest.raises(ValidationError):
            Vector2PMConfig(min_zoom=-1)

    def test_max_zoom_over_22_invalid(self) -> None:
        with pytest.raises(ValidationError):
            Vector2PMConfig(max_zoom=23)

    def test_simplification_negative_invalid(self) -> None:
        with pytest.raises(ValidationError):
            Vector2PMConfig(simplification=-1.0)

    def test_extra_args(self) -> None:
        cfg = Vector2PMConfig(extra_args=["--no-feature-limit"])
        assert "--no-feature-limit" in cfg.extra_args

    def test_model_copy_update(self) -> None:
        cfg = Vector2PMConfig()
        updated = cfg.model_copy(update={"max_zoom": 18})
        assert updated.max_zoom == 18
        assert cfg.max_zoom == 14  # original unchanged

    def test_include_and_exclude_attributes(self) -> None:
        cfg = Vector2PMConfig(
            include_attributes=["name", "height"],
            exclude_attributes=["internal_id"],
        )
        assert "name" in cfg.include_attributes
        assert "internal_id" in cfg.exclude_attributes


class TestExtractionConfig:
    """Tests for ExtractionConfig validation."""

    def test_defaults(self) -> None:
        cfg = ExtractionConfig()
        assert cfg.bbox is None
        assert cfg.zoom is None
        assert cfg.layers == []

    def test_valid_bbox(self) -> None:
        cfg = ExtractionConfig(bbox=(-74.1, 40.6, -73.7, 40.9))
        assert cfg.bbox == (-74.1, 40.6, -73.7, 40.9)

    def test_invalid_bbox_xmin_gte_xmax(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionConfig(bbox=(0.0, 0.0, -1.0, 1.0))

    def test_invalid_bbox_ymin_gte_ymax(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionConfig(bbox=(0.0, 2.0, 1.0, 1.0))

    def test_invalid_bbox_lon_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionConfig(bbox=(-200.0, 0.0, 200.0, 1.0))

    def test_invalid_bbox_lat_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionConfig(bbox=(0.0, -100.0, 1.0, 100.0))

    def test_zoom_bounds(self) -> None:
        assert ExtractionConfig(zoom=0).zoom == 0
        assert ExtractionConfig(zoom=22).zoom == 22
        with pytest.raises(ValidationError):
            ExtractionConfig(zoom=23)

    def test_limit_features_positive(self) -> None:
        cfg = ExtractionConfig(limit_features=100)
        assert cfg.limit_features == 100
        with pytest.raises(ValidationError):
            ExtractionConfig(limit_features=0)


class TestConversionResult:
    """Tests for ConversionResult."""

    def test_size_mb_auto_computed(self) -> None:
        result = ConversionResult(
            success=True,
            output_path=Path("/tmp/out.pmtiles"),
            size_bytes=10 * 1024 * 1024,
        )
        assert result.size_mb == pytest.approx(10.0)

    def test_size_mb_not_overwritten_when_provided(self) -> None:
        result = ConversionResult(
            success=True,
            output_path=Path("/tmp/out.pmtiles"),
            size_bytes=0,
            size_mb=5.0,
        )
        assert result.size_mb == 5.0

    def test_warnings_list(self) -> None:
        result = ConversionResult(
            success=False,
            output_path=Path("/tmp/out.pmtiles"),
            warnings=["tippecanoe failed"],
        )
        assert "tippecanoe failed" in result.warnings


class TestBatchResult:
    """Tests for BatchResult aggregation."""

    def test_empty_batch(self) -> None:
        b = BatchResult()
        assert b.total == 0
        assert b.succeeded == 0
        assert b.failed == 0

    def test_with_results(self) -> None:
        results = [
            ConversionResult(success=True, output_path=Path("/tmp/a.pmtiles")),
            ConversionResult(success=False, output_path=Path("/tmp/b.pmtiles")),
        ]
        b = BatchResult(total=2, succeeded=1, failed=1, results=results)
        assert b.succeeded == 1
        assert b.failed == 1


class TestPMTilesMetadata:
    """Tests for PMTilesMetadata."""

    def test_defaults(self) -> None:
        meta = PMTilesMetadata()
        assert meta.version == 3
        assert meta.format == "pbf"
        assert meta.layers == []

    def test_with_layers(self) -> None:
        layers = [
            LayerInfo(name="buildings", min_zoom=8, max_zoom=14),
            LayerInfo(name="roads", min_zoom=8, max_zoom=14),
        ]
        meta = PMTilesMetadata(
            min_zoom=8,
            max_zoom=14,
            bounds=(-74.1, 40.6, -73.7, 40.9),
            layers=layers,
        )
        assert len(meta.layers) == 2
        assert meta.layers[0].name == "buildings"
        assert meta.bounds is not None
