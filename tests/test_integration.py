"""Integration tests — require tippecanoe installed on the host.

Run with: pytest -m integration
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def tippecanoe_available() -> None:
    if not shutil.which("tippecanoe"):
        pytest.skip("tippecanoe not installed — skipping integration tests")


# ---------------------------------------------------------------------------
# Forward integration
# ---------------------------------------------------------------------------

class TestForwardIntegration:
    def test_convert_geojson_to_pmtiles(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Vector2PM

        out = tmp_path / "test.pmtiles"
        converter = Vector2PM()
        result = converter.convert(sample_geojson, out, max_zoom=8, show_progress=False)

        assert result.success
        assert result.output_path.exists()
        assert result.output_path.stat().st_size > 0
        assert result.feature_count == 10
        assert result.tippecanoe_version != ""

    def test_convert_with_zoom_range(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Vector2PM, Vector2PMConfig

        out = tmp_path / "zoomed.pmtiles"
        cfg = Vector2PMConfig(min_zoom=5, max_zoom=12)
        result = Vector2PM().convert(
            sample_geojson, out, config=cfg, show_progress=False
        )
        assert result.success

    def test_convert_with_simplification(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Vector2PM

        out = tmp_path / "simplified.pmtiles"
        result = Vector2PM().convert(
            sample_geojson, out, simplification=20.0, show_progress=False
        )
        assert result.success

    def test_batch_convert(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        import shutil

        from geoshift import Vector2PM

        in_dir = tmp_path / "input"
        in_dir.mkdir()
        shutil.copy(sample_geojson, in_dir / "a.geojson")
        shutil.copy(sample_geojson, in_dir / "b.geojson")

        out_dir = tmp_path / "output"
        batch = Vector2PM().batch_convert(
            in_dir, out_dir, pattern="*.geojson", show_progress=False
        )

        assert batch.total == 2
        assert batch.succeeded == 2
        assert batch.failed == 0


# ---------------------------------------------------------------------------
# Reverse integration (requires pmtiles CLI)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def pmtiles_cli_available() -> None:
    if not shutil.which("pmtiles"):
        pytest.skip("pmtiles CLI not installed — skipping reverse integration tests")


class TestReverseIntegration:
    def test_extract_from_real_pmtiles(
        self,
        tippecanoe_available: None,
        pmtiles_cli_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Extractor, Vector2PM

        # First create a real PMTiles
        pmtiles_out = tmp_path / "test.pmtiles"
        Vector2PM().convert(sample_geojson, pmtiles_out, max_zoom=8, show_progress=False)
        assert pmtiles_out.exists()

        # Then extract back
        extract_out = tmp_path / "extracted.geojson"
        result = Extractor().extract(pmtiles_out, extract_out, show_progress=False)
        from geoshift.models import ExtractionResult

        assert isinstance(result, ExtractionResult)
        assert result.success
        assert extract_out.exists()

    def test_metadata_from_real_pmtiles(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Extractor, Vector2PM

        out = tmp_path / "meta_test.pmtiles"
        Vector2PM().convert(sample_geojson, out, max_zoom=8, show_progress=False)
        meta = Extractor().metadata(out)

        assert meta.min_zoom <= meta.max_zoom
        assert meta.format in ("pbf", "mvt", "")


# ---------------------------------------------------------------------------
# Round-trip: GeoJSON → PMTiles → metadata
# ---------------------------------------------------------------------------

class TestRoundTrip:
    def test_roundtrip_metadata(
        self,
        tippecanoe_available: None,
        sample_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Extractor, Vector2PM

        out = tmp_path / "roundtrip.pmtiles"
        Vector2PM().convert(
            sample_geojson,
            out,
            min_zoom=0,
            max_zoom=10,
            show_progress=False,
        )

        meta = Extractor().metadata(out)
        assert meta.min_zoom <= 10
        assert meta.max_zoom <= 22
