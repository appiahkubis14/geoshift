"""CLI tests using Click's CliRunner."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from geoshift.cli import main
from geoshift.models import ConversionResult, ExtractionResult, PMTilesMetadata


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


# ---------------------------------------------------------------------------
# geoshift --version
# ---------------------------------------------------------------------------

class TestVersionCommand:
    def test_version_flag(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["--version"])
        assert result.exit_code == 0
        assert "geoshift" in result.output.lower() or "1.0.0" in result.output


# ---------------------------------------------------------------------------
# geoshift convert
# ---------------------------------------------------------------------------

class TestConvertCommand:
    def test_convert_success(
        self, runner: CliRunner, sample_geojson: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.pmtiles"

        def fake_convert(self, input_path, output_path, **kwargs):  # type: ignore[no-untyped-def]
            out.write_bytes(b"PMTiles")
            return ConversionResult(
                success=True,
                output_path=out,
                feature_count=10,
                size_bytes=7,
                duration_seconds=0.5,
                tippecanoe_version="2.17.0",
            )

        with patch("geoshift.forward.Vector2PM.convert", fake_convert):
            result = runner.invoke(
                main,
                ["convert", str(sample_geojson), "-o", str(out)],
            )
        assert result.exit_code == 0

    def test_convert_missing_input(self, runner: CliRunner, tmp_path: Path) -> None:
        result = runner.invoke(
            main,
            ["convert", str(tmp_path / "nonexistent.geojson"), "-o", "out.pmtiles"],
        )
        assert result.exit_code != 0

    def test_convert_missing_output_flag(
        self, runner: CliRunner, sample_geojson: Path
    ) -> None:
        result = runner.invoke(main, ["convert", str(sample_geojson)])
        assert result.exit_code != 0

    def test_convert_zoom_flags(
        self, runner: CliRunner, sample_geojson: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.pmtiles"

        calls: list[dict] = []

        def fake_convert(self, input_path, output_path, **kwargs):  # type: ignore[no-untyped-def]
            calls.append(kwargs)
            out.write_bytes(b"x")
            return ConversionResult(success=True, output_path=out)

        with patch("geoshift.forward.Vector2PM.convert", fake_convert):
            result = runner.invoke(
                main,
                [
                    "convert", str(sample_geojson), "-o", str(out),
                    "--min-zoom", "5", "--max-zoom", "16",
                ],
            )
        assert result.exit_code == 0

    def test_convert_quiet_mode(
        self, runner: CliRunner, sample_geojson: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.pmtiles"

        def fake_convert(self, input_path, output_path, **kwargs):  # type: ignore[no-untyped-def]
            out.write_bytes(b"x")
            return ConversionResult(success=True, output_path=out)

        with patch("geoshift.forward.Vector2PM.convert", fake_convert):
            result = runner.invoke(
                main,
                ["convert", str(sample_geojson), "-o", str(out), "-q"],
            )
        assert result.exit_code == 0
        assert str(out) in result.output


# ---------------------------------------------------------------------------
# geoshift extract
# ---------------------------------------------------------------------------

class TestExtractCommand:
    def test_extract_success(
        self, runner: CliRunner, fake_pmtiles: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.geojson"
        out.write_text("{}")

        def fake_extract(self, input_path, output_path, **kwargs):  # type: ignore[no-untyped-def]
            if output_path:
                Path(output_path).write_text("{}")
            return ExtractionResult(
                success=True,
                output_path=Path(output_path),
                feature_count=5,
            )

        with patch("geoshift.reverse.Extractor.extract", fake_extract):
            result = runner.invoke(
                main,
                ["extract", str(fake_pmtiles), "-o", str(out)],
            )
        assert result.exit_code == 0

    def test_extract_with_bbox(
        self, runner: CliRunner, fake_pmtiles: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.geojson"

        def fake_extract(self, input_path, output_path, **kwargs):  # type: ignore[no-untyped-def]
            if output_path:
                Path(output_path).write_text("{}")
            return ExtractionResult(success=True, output_path=Path(output_path))

        with patch("geoshift.reverse.Extractor.extract", fake_extract):
            result = runner.invoke(
                main,
                [
                    "extract", str(fake_pmtiles), "-o", str(out),
                    "--bbox", "-74.1,40.6,-73.7,40.9",
                ],
            )
        assert result.exit_code == 0

    def test_extract_invalid_bbox(
        self, runner: CliRunner, fake_pmtiles: Path, tmp_path: Path
    ) -> None:
        out = tmp_path / "out.geojson"
        result = runner.invoke(
            main,
            ["extract", str(fake_pmtiles), "-o", str(out), "--bbox", "bad,bbox"],
        )
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# geoshift info
# ---------------------------------------------------------------------------

class TestInfoCommand:
    def test_info_table_output(
        self, runner: CliRunner, fake_pmtiles: Path
    ) -> None:
        with patch(
            "geoshift.reverse.Extractor.metadata",
            return_value=PMTilesMetadata(
                version=3, min_zoom=8, max_zoom=14,
                bounds=(-74.1, 40.6, -73.7, 40.9),
            ),
        ):
            result = runner.invoke(main, ["info", str(fake_pmtiles)])
        assert result.exit_code == 0

    def test_info_json_output(
        self, runner: CliRunner, fake_pmtiles: Path
    ) -> None:
        with patch(
            "geoshift.reverse.Extractor.metadata",
            return_value=PMTilesMetadata(version=3),
        ):
            result = runner.invoke(main, ["info", str(fake_pmtiles), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "version" in data


# ---------------------------------------------------------------------------
# geoshift layers
# ---------------------------------------------------------------------------

class TestLayersCommand:
    def test_layers_lists_names(
        self, runner: CliRunner, fake_pmtiles: Path
    ) -> None:
        from geoshift.models import LayerInfo

        with patch(
            "geoshift.reverse.Extractor.metadata",
            return_value=PMTilesMetadata(
                layers=[
                    LayerInfo(name="buildings"),
                    LayerInfo(name="roads"),
                ]
            ),
        ):
            result = runner.invoke(main, ["layers", str(fake_pmtiles)])
        assert result.exit_code == 0
        assert "buildings" in result.output
        assert "roads" in result.output


# ---------------------------------------------------------------------------
# geoshift stats
# ---------------------------------------------------------------------------

class TestStatsCommand:
    def test_stats_output(self, runner: CliRunner, fake_pmtiles: Path) -> None:
        with patch(
            "geoshift.reverse.Extractor.statistics",
            return_value={
                "bounds": (-74.1, 40.6, -73.7, 40.9),
                "zoom_range": (8, 14),
                "tile_count": 1000,
                "format": "pbf",
                "layers": {
                    "buildings": {
                        "feature_count": 500,
                        "geometry_types": ["Polygon"],
                        "fields": {"name": "String"},
                        "zoom_range": (8, 14),
                    }
                },
            },
        ):
            result = runner.invoke(main, ["stats", str(fake_pmtiles)])
        assert result.exit_code == 0

    def test_stats_json_output(self, runner: CliRunner, fake_pmtiles: Path) -> None:
        with patch(
            "geoshift.reverse.Extractor.statistics",
            return_value={"bounds": None, "zoom_range": (0, 14), "tile_count": 0, "format": "pbf", "layers": {}},
        ):
            result = runner.invoke(main, ["stats", str(fake_pmtiles), "--json"])
        assert result.exit_code == 0
        json.loads(result.output)  # must be valid JSON


# ---------------------------------------------------------------------------
# geoshift validate
# ---------------------------------------------------------------------------

class TestValidateCommand:
    def test_validate_valid_file(
        self, runner: CliRunner, fake_pmtiles: Path
    ) -> None:
        with patch(
            "geoshift.merge.validate_pmtiles",
            return_value={"valid": True, "errors": [], "warnings": [], "size_bytes": 1024},
        ):
            result = runner.invoke(main, ["validate", str(fake_pmtiles)])
        assert result.exit_code == 0

    def test_validate_invalid_file(
        self, runner: CliRunner, fake_pmtiles: Path
    ) -> None:
        with patch(
            "geoshift.merge.validate_pmtiles",
            return_value={
                "valid": False,
                "errors": ["corrupted header"],
                "warnings": [],
                "size_bytes": 10,
            },
        ):
            result = runner.invoke(main, ["validate", str(fake_pmtiles)])
        assert result.exit_code == 1
        assert "ERROR" in result.output


# ---------------------------------------------------------------------------
# geoshift config
# ---------------------------------------------------------------------------

class TestConfigCommand:
    def test_config_show_no_file(self, runner: CliRunner) -> None:
        with patch("geoshift.utils.load_config_file", return_value={}):
            result = runner.invoke(main, ["config", "show"])
        assert result.exit_code == 0

    def test_config_set(self, runner: CliRunner) -> None:
        saved: dict = {}

        def fake_save(data: dict) -> None:
            saved.update(data)

        with patch("geoshift.utils.load_config_file", return_value={}), \
             patch("geoshift.utils.save_config_file", side_effect=fake_save):
            result = runner.invoke(main, ["config", "set", "max_zoom", "18"])
        assert result.exit_code == 0
        assert saved.get("max_zoom") == 18

    def test_config_show_json(self, runner: CliRunner) -> None:
        with patch("geoshift.utils.load_config_file", return_value={"max_zoom": 18}):
            result = runner.invoke(main, ["config", "show", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["max_zoom"] == 18


# ---------------------------------------------------------------------------
# geoshift convert-format
# ---------------------------------------------------------------------------

class TestConvertFormatCommand:
    def test_convert_format_shp_to_geojson(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.geojson"
        with patch("geoshift.formats.convert_format") as mock_conv:
            result = runner.invoke(
                main,
                ["convert-format", str(sample_geojson), "-o", str(out)],
            )
        mock_conv.assert_called_once()
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# geoshift transform  (new)
# ---------------------------------------------------------------------------

class TestTransformCommand:
    def _make_summary(self, out: Path):
        from geoshift.formats import ConversionSummary
        return ConversionSummary(
            input_path=out,
            output_path=out,
            input_format="GeoJSON",
            output_format="Shapefile",
            input_features=10,
            output_features=10,
            size_mb=0.01,
            duration_seconds=0.1,
        )

    def test_transform_success(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.shp"
        with patch("geoshift.formats.convert_format", return_value=self._make_summary(out)):
            result = runner.invoke(
                main, ["transform", str(sample_geojson), "-o", str(out)]
            )
        assert result.exit_code == 0

    def test_transform_quiet(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.gpkg"
        with patch("geoshift.formats.convert_format", return_value=self._make_summary(out)):
            result = runner.invoke(
                main, ["transform", str(sample_geojson), "-o", str(out), "-q"]
            )
        assert result.exit_code == 0
        assert str(out) in result.output.strip()

    def test_transform_missing_input(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        result = runner.invoke(
            main,
            ["transform", str(tmp_path / "missing.shp"), "-o", str(tmp_path / "out.geojson")],
        )
        assert result.exit_code != 0

    def test_transform_with_filter(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.parquet"
        with patch("geoshift.formats.convert_format", return_value=self._make_summary(out)):
            result = runner.invoke(
                main,
                ["transform", str(sample_geojson), "-o", str(out), "--filter", "pop > 100"],
            )
        assert result.exit_code == 0

    def test_transform_with_fields(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.fgb"
        with patch("geoshift.formats.convert_format", return_value=self._make_summary(out)):
            result = runner.invoke(
                main,
                ["transform", str(sample_geojson), "-o", str(out), "--fields", "name,pop"],
            )
        assert result.exit_code == 0

    def test_transform_with_bbox(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.geojson"
        with patch("geoshift.formats.convert_format", return_value=self._make_summary(out)):
            result = runner.invoke(
                main,
                ["transform", str(sample_geojson), "-o", str(out), "--bbox", "-74,40,-73,41"],
            )
        assert result.exit_code == 0

    def test_transform_error_propagated(
        self, runner: CliRunner, tmp_path: Path, sample_geojson: Path
    ) -> None:
        out = tmp_path / "out.shp"
        with patch("geoshift.formats.convert_format", side_effect=RuntimeError("fail")):
            result = runner.invoke(
                main, ["transform", str(sample_geojson), "-o", str(out)]
            )
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# geoshift batch-transform  (new)
# ---------------------------------------------------------------------------

class TestBatchTransformCommand:
    def test_batch_transform_no_files(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        out_dir = tmp_path / "out"
        in_dir = tmp_path / "in"
        in_dir.mkdir()
        result = runner.invoke(
            main,
            [
                "batch-transform", str(in_dir),
                "-o", str(out_dir),
                "--from-format", "shp",
                "--to-format", "geojson",
            ],
        )
        assert result.exit_code != 0  # no files found

    def test_batch_transform_converts_files(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        in_dir = tmp_path / "in"
        in_dir.mkdir()
        out_dir = tmp_path / "out"
        # Place a fake .geojson file
        f = in_dir / "test.geojson"
        f.write_text('{"type":"FeatureCollection","features":[]}')

        from geoshift.formats import ConversionSummary
        dummy = ConversionSummary(
            input_path=f,
            output_path=out_dir / "test.gpkg",
            input_format="GeoJSON",
            output_format="GeoPackage",
            input_features=0,
            output_features=0,
            size_mb=0.0,
            duration_seconds=0.0,
        )
        with patch("geoshift.formats.convert_format", return_value=dummy):
            result = runner.invoke(
                main,
                [
                    "batch-transform", str(in_dir),
                    "-o", str(out_dir),
                    "--from-format", "geojson",
                    "--to-format", "gpkg",
                ],
            )
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# geoshift formats  (new)
# ---------------------------------------------------------------------------

class TestFormatsCommand:
    def test_formats_lists_geojson(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["formats"])
        assert result.exit_code == 0
        assert "GeoJSON" in result.output or "geojson" in result.output.lower()

    def test_formats_lists_parquet(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["formats"])
        assert result.exit_code == 0
        # At least one of the parquet-related names should appear
        assert any(kw in result.output for kw in ["Parquet", "parquet", "GeoParquet"])


# ---------------------------------------------------------------------------
# geoshift schema  (new)
# ---------------------------------------------------------------------------

class TestSchemaCommand:
    def test_schema_table(
        self, runner: CliRunner, sample_geojson: Path, tmp_path: Path
    ) -> None:
        import pandas as pd
        try:
            import geopandas as gpd
            from shapely.geometry import Point
            gdf = gpd.GeoDataFrame(
                {"name": ["a"], "value": [1], "geometry": [Point(0, 0)]},
                crs="EPSG:4326",
            )
            with patch("geoshift.formats.read_geodataframe", return_value=gdf):
                result = runner.invoke(main, ["schema", str(sample_geojson)])
            assert result.exit_code == 0
            assert "name" in result.output
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_schema_json(
        self, runner: CliRunner, sample_geojson: Path
    ) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point
            gdf = gpd.GeoDataFrame(
                {"name": ["a"], "geometry": [Point(0, 0)]},
                crs="EPSG:4326",
            )
            with patch("geoshift.formats.read_geodataframe", return_value=gdf):
                result = runner.invoke(main, ["schema", str(sample_geojson), "--json"])
            assert result.exit_code == 0
            data = json.loads(result.output)
            assert "name" in data
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# geoshift extract-all  (new)
# ---------------------------------------------------------------------------

class TestExtractAllCommand:
    def test_extract_all_success(
        self, runner: CliRunner, fake_pmtiles: Path, tmp_path: Path
    ) -> None:
        from geoshift.models import ExtractionResult

        mock_results = {
            "roads":     ExtractionResult(success=True, output_path=tmp_path / "roads.geojson",     feature_count=3, size_bytes=100),
            "buildings": ExtractionResult(success=True, output_path=tmp_path / "buildings.geojson", feature_count=7, size_bytes=200),
        }
        with patch("geoshift.reverse.Extractor.extract_all_layers", return_value=mock_results):
            result = runner.invoke(
                main,
                ["extract-all", str(fake_pmtiles), "-o", str(tmp_path), "--format", "geojson"],
            )
        assert result.exit_code == 0
        assert "roads" in result.output
        assert "buildings" in result.output


# ---------------------------------------------------------------------------
# geoshift batch
# ---------------------------------------------------------------------------

class TestBatchCommand:
    def test_batch_empty_directory(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        out_dir = tmp_path / "out"

        def fake_batch(self, input_dir, output_dir, **kwargs):  # type: ignore[no-untyped-def]
            from geoshift.models import BatchResult
            return BatchResult(total=0, succeeded=0, failed=0)

        with patch("geoshift.forward.Vector2PM.batch_convert", fake_batch):
            result = runner.invoke(
                main,
                ["batch", str(tmp_path), "--output", str(out_dir)],
            )
        assert result.exit_code == 0
