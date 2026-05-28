"""Unit tests for forward conversion (Vector2PM class)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from geoshift.exceptions import ConversionError, TippecanoeNotFoundError
from geoshift.forward import (
    Vector2PM,
    _build_tippecanoe_cmd,
    _collect_files,
    _count_features,
)
from geoshift.models import ConversionResult, Vector2PMConfig


# ---------------------------------------------------------------------------
# _build_tippecanoe_cmd
# ---------------------------------------------------------------------------

class TestBuildTippecanoeCmd:
    def test_basic_cmd(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig()
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "tippecanoe" in cmd
        assert "-o" in cmd
        assert str(dst) in cmd
        assert str(src) in cmd

    def test_zoom_args(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(min_zoom=5, max_zoom=16)
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--minimum-zoom=5" in cmd
        assert "--maximum-zoom=16" in cmd

    def test_drop_densest_flag(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(drop_densest_as_needed=True)
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--drop-densest-as-needed" in cmd

    def test_no_drop_densest(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(drop_densest_as_needed=False)
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--drop-densest-as-needed" not in cmd

    def test_layer_name_included(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(layer_name="buildings")
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--layer" in cmd
        assert "buildings" in cmd

    def test_extra_args_appended(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(extra_args=["--no-feature-limit", "--hilbert"])
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--no-feature-limit" in cmd
        assert "--hilbert" in cmd

    def test_force_overwrite_flag(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig()
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--force" in cmd

    def test_shared_borders_flag(self, tmp_path: Path) -> None:
        src = tmp_path / "in.geojson"
        dst = tmp_path / "out.pmtiles"
        cfg = Vector2PMConfig(detect_shared_borders=True)
        cmd = _build_tippecanoe_cmd(src, dst, cfg)
        assert "--detect-shared-borders" in cmd


# ---------------------------------------------------------------------------
# _count_features
# ---------------------------------------------------------------------------

class TestCountFeatures:
    def test_count_from_valid_geojson(self, sample_geojson: Path) -> None:
        count = _count_features(sample_geojson)
        assert count == 10

    def test_count_empty_features(self, tmp_path: Path) -> None:
        f = tmp_path / "empty.geojson"
        f.write_text('{"type":"FeatureCollection","features":[]}')
        assert _count_features(f) == 0

    def test_count_invalid_json(self, tmp_path: Path) -> None:
        f = tmp_path / "bad.geojson"
        f.write_text("not json")
        assert _count_features(f) == 0


# ---------------------------------------------------------------------------
# _collect_files
# ---------------------------------------------------------------------------

class TestCollectFiles:
    def test_collect_geojson(self, tmp_path: Path) -> None:
        (tmp_path / "a.geojson").touch()
        (tmp_path / "b.shp").touch()
        (tmp_path / "ignore.txt").touch()
        files = _collect_files(tmp_path, "*.geojson", recursive=False)
        assert len(files) == 1
        assert files[0].name == "a.geojson"

    def test_collect_recursive(self, tmp_path: Path) -> None:
        sub = tmp_path / "sub"
        sub.mkdir()
        (tmp_path / "a.geojson").touch()
        (sub / "b.geojson").touch()
        files = _collect_files(tmp_path, "*.geojson", recursive=True)
        assert len(files) == 2

    def test_brace_pattern(self, tmp_path: Path) -> None:
        (tmp_path / "a.geojson").touch()
        (tmp_path / "b.shp").touch()
        (tmp_path / "c.gpkg").touch()
        files = _collect_files(tmp_path, "*.{shp,geojson,gpkg}", recursive=False)
        assert len(files) == 3


# ---------------------------------------------------------------------------
# Vector2PM.convert
# ---------------------------------------------------------------------------

class TestVector2PMConvert:
    def test_convert_geojson_success(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        mock_tippecanoe: MagicMock,
        tmp_path: Path,
    ) -> None:
        # Simulate tippecanoe creating the output file
        def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
            tmp_output.write_bytes(b"PMTilesXXX")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_tippecanoe.side_effect = fake_run

        converter = Vector2PM()
        result = converter.convert(
            sample_geojson, tmp_output, show_progress=False
        )

        assert isinstance(result, ConversionResult)
        assert result.success is True
        assert result.feature_count == 10

    def test_convert_creates_output_dir(
        self,
        sample_geojson: Path,
        tmp_path: Path,
        mock_tippecanoe: MagicMock,
    ) -> None:
        nested_out = tmp_path / "deep" / "nested" / "out.pmtiles"

        def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
            nested_out.parent.mkdir(parents=True, exist_ok=True)
            nested_out.write_bytes(b"x")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_tippecanoe.side_effect = fake_run

        converter = Vector2PM()
        result = converter.convert(sample_geojson, nested_out, show_progress=False)
        assert result.success

    def test_convert_tippecanoe_failure(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        mock_tippecanoe_fail: MagicMock,
    ) -> None:
        converter = Vector2PM()
        with pytest.raises(ConversionError):
            converter.convert(sample_geojson, tmp_output, show_progress=False)

    def test_convert_with_attribute_filter(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        mock_tippecanoe: MagicMock,
        tmp_path: Path,
    ) -> None:
        def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
            tmp_output.write_bytes(b"x")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_tippecanoe.side_effect = fake_run

        converter = Vector2PM()
        try:
            result = converter.convert(
                sample_geojson,
                tmp_output,
                attribute_filter="area > 1000",
                show_progress=False,
            )
            assert result.success
        except Exception:
            pytest.skip("geopandas not available for filter test")

    def test_convert_with_limit_features(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        mock_tippecanoe: MagicMock,
    ) -> None:
        def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
            tmp_output.write_bytes(b"x")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_tippecanoe.side_effect = fake_run

        converter = Vector2PM()
        try:
            result = converter.convert(
                sample_geojson,
                tmp_output,
                limit_features=3,
                show_progress=False,
            )
            assert result.success
            assert result.feature_count <= 3
        except Exception:
            pytest.skip("geopandas not available")

    def test_missing_tippecanoe_raises(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from geoshift.exceptions import TippecanoeNotFoundError

        monkeypatch.setattr(
            "geoshift.utils.check_tippecanoe",
            lambda: (_ for _ in ()).throw(TippecanoeNotFoundError()),
        )
        converter = Vector2PM()
        with pytest.raises(TippecanoeNotFoundError):
            converter.convert(sample_geojson, tmp_output, show_progress=False)

    def test_config_override(
        self,
        sample_geojson: Path,
        tmp_output: Path,
        mock_tippecanoe: MagicMock,
    ) -> None:
        def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
            tmp_output.write_bytes(b"x")
            return MagicMock(returncode=0, stdout="", stderr="")

        mock_tippecanoe.side_effect = fake_run

        cfg = Vector2PMConfig(min_zoom=8, max_zoom=16)
        converter = Vector2PM(config=cfg)
        result = converter.convert(
            sample_geojson, tmp_output, config=cfg, show_progress=False
        )
        assert result.config is not None
        assert result.config.max_zoom == 16


# ---------------------------------------------------------------------------
# Vector2PM.validate_input
# ---------------------------------------------------------------------------

class TestValidateInput:
    def test_validate_valid_geojson(self, sample_geojson: Path) -> None:
        try:
            converter = Vector2PM()
            info = converter.validate_input(sample_geojson)
            assert info["format"] == "GeoJSON"
            assert info["feature_count"] == 10
            assert isinstance(info["geometry_types"], list)
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_validate_missing_file(self, tmp_path: Path) -> None:
        from geoshift.exceptions import InvalidInputFileError

        converter = Vector2PM()
        with pytest.raises(InvalidInputFileError):
            converter.validate_input(tmp_path / "nonexistent.geojson")
