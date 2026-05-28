"""Forward conversion: vector data → PMTiles via tippecanoe."""

from __future__ import annotations

import glob
import json
import os
import tempfile
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Generator, Optional, Union

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)

from .exceptions import ConversionError, InvalidInputFileError
from .formats import detect_format, read_geodataframe
from .models import BatchResult, ConversionResult, Vector2PMConfig
from .utils import (
    apply_attribute_filter,
    check_tippecanoe,
    ensure_epsg4326,
    file_size_bytes,
    fix_geometries,
    run_command,
    safe_unlink,
    warn_if_large_file,
    write_geojson_tempfile,
)

console = Console(stderr=True)

SUPPORTED_INPUT_EXTS = {".geojson", ".json", ".shp", ".gpkg", ".kml", ".kmz", ".gpx", ".parquet"}


class Vector2PM:
    """Main class for converting vector data to PMTiles format.

    Args:
        config: Default :class:`~geoshift.models.Vector2PMConfig` to use.
            Individual :meth:`convert` calls can override these defaults.

    Example:
        >>> from geoshift import Vector2PM
        >>> v = Vector2PM()
        >>> result = v.convert("buildings.geojson", "buildings.pmtiles", max_zoom=16)
        >>> print(result.feature_count, result.size_mb)
    """

    def __init__(self, config: Optional[Vector2PMConfig] = None) -> None:
        self._default_config = config or Vector2PMConfig()
        self._tippecanoe_version: Optional[str] = None

    @property
    def tippecanoe_version(self) -> str:
        """Return (and cache) the tippecanoe version string."""
        if self._tippecanoe_version is None:
            self._tippecanoe_version = check_tippecanoe()
        return self._tippecanoe_version

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def convert(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        *,
        min_zoom: Optional[int] = None,
        max_zoom: Optional[int] = None,
        simplification: Optional[float] = None,
        attribute_filter: Optional[str] = None,
        layer_name: Optional[str] = None,
        include_attributes: Optional[list[str]] = None,
        exclude_attributes: Optional[list[str]] = None,
        limit_features: Optional[int] = None,
        drop_densest_as_needed: Optional[bool] = None,
        detect_shared_borders: Optional[bool] = None,
        tile_size: Optional[int] = None,
        extra_args: Optional[list[str]] = None,
        config: Optional[Vector2PMConfig] = None,
        show_progress: bool = True,
        input_layer: Optional[str] = None,
    ) -> ConversionResult:
        """Convert a vector file to PMTiles format.

        Keyword parameters override values from *config* (or the instance default).

        Args:
            input_path: Path to the source vector file.
            output_path: Desired path for the output ``.pmtiles`` file.
            min_zoom: Minimum tile zoom level.
            max_zoom: Maximum tile zoom level.
            simplification: Douglas-Peucker simplification factor.
            attribute_filter: SQL WHERE clause to filter features before tiling.
            layer_name: Override the layer name in the output.
            include_attributes: Attributes to retain (empty = all).
            exclude_attributes: Attributes to drop.
            limit_features: Cap on the number of features to tile.
            drop_densest_as_needed: Let tippecanoe drop features to stay within limits.
            detect_shared_borders: Preserve topology along shared borders.
            tile_size: Tile pixel size (256 or 512).
            extra_args: Raw extra arguments for tippecanoe.
            config: Full config object (takes precedence over instance default).
            show_progress: Display a Rich progress bar.
            input_layer: Layer to read from multi-layer formats (GPKG, KML…).

        Returns:
            :class:`~geoshift.models.ConversionResult`

        Raises:
            TippecanoeNotFoundError: If tippecanoe is missing.
            InvalidInputFileError: If the input file cannot be read.
            ConversionError: If tippecanoe exits with a non-zero code.
        """
        input_path = Path(input_path)
        output_path = Path(output_path)

        # Merge config hierarchy
        cfg = self._build_config(
            config,
            min_zoom=min_zoom,
            max_zoom=max_zoom,
            simplification=simplification,
            attribute_filter=attribute_filter,
            layer_name=layer_name,
            include_attributes=include_attributes,
            exclude_attributes=exclude_attributes,
            limit_features=limit_features,
            drop_densest_as_needed=drop_densest_as_needed,
            detect_shared_borders=detect_shared_borders,
            tile_size=tile_size,
            extra_args=extra_args,
        )

        warn_if_large_file(input_path)
        version = self.tippecanoe_version
        start = time.monotonic()

        tmp_files: list[Path] = []
        try:
            geojson_path = self._prepare_geojson(
                input_path, cfg, tmp_files, layer=input_layer, show_progress=show_progress
            )
            feature_count = _count_features(geojson_path)
            self._run_tippecanoe(geojson_path, output_path, cfg, show_progress=show_progress)
        finally:
            for f in tmp_files:
                safe_unlink(f)

        duration = time.monotonic() - start
        size = file_size_bytes(output_path)

        return ConversionResult(
            success=True,
            output_path=output_path.resolve(),
            feature_count=feature_count,
            size_bytes=size,
            size_mb=round(size / (1024 * 1024), 3),
            duration_seconds=round(duration, 2),
            tippecanoe_version=version,
            config=cfg,
        )

    def batch_convert(
        self,
        input_dir: Union[str, Path],
        output_dir: Union[str, Path],
        *,
        pattern: str = "*.{shp,geojson,gpkg}",
        recursive: bool = False,
        parallel: int = 1,
        config: Optional[Vector2PMConfig] = None,
        show_progress: bool = True,
    ) -> BatchResult:
        """Convert all matching vector files in a directory.

        Args:
            input_dir: Source directory.
            output_dir: Directory to write output ``.pmtiles`` files.
            pattern: Glob pattern to match input files.
            recursive: If ``True``, search subdirectories.
            parallel: Number of parallel worker processes.
            config: Shared conversion config.
            show_progress: Show progress bars.

        Returns:
            :class:`~geoshift.models.BatchResult`
        """
        input_dir = Path(input_dir)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        files = _collect_files(input_dir, pattern, recursive)
        if not files:
            console.print(f"[yellow]No files matching '{pattern}' found in {input_dir}[/yellow]")
            return BatchResult(total=0)

        start = time.monotonic()
        results: list[ConversionResult] = []

        cfg = config or self._default_config

        if parallel > 1:
            results = self._parallel_batch(files, output_dir, cfg, parallel)
        else:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                TimeElapsedColumn(),
                console=console,
                disable=not show_progress,
            ) as progress:
                task = progress.add_task("Batch converting…", total=len(files))
                for src in files:
                    out = output_dir / (src.stem + ".pmtiles")
                    try:
                        result = self.convert(src, out, config=cfg, show_progress=False)
                    except Exception as exc:
                        result = ConversionResult(
                            success=False,
                            output_path=out,
                            warnings=[str(exc)],
                        )
                    results.append(result)
                    progress.advance(task)

        duration = time.monotonic() - start
        succeeded = sum(1 for r in results if r.success)
        return BatchResult(
            total=len(results),
            succeeded=succeeded,
            failed=len(results) - succeeded,
            results=results,
            duration_seconds=round(duration, 2),
        )

    def validate_input(self, input_path: Union[str, Path]) -> dict[str, Any]:
        """Validate that a file can be read and report basic statistics.

        Args:
            input_path: Path to a vector file.

        Returns:
            Dict with keys: ``format``, ``feature_count``, ``crs``, ``geometry_types``,
            ``has_invalid_geom``, ``columns``.
        """
        import geopandas as gpd

        path = Path(input_path)
        fmt = detect_format(path)
        gdf: gpd.GeoDataFrame = read_geodataframe(path)

        invalid_count = int((~gdf.geometry.is_valid).sum())
        geom_types = list(gdf.geometry.geom_type.unique())

        return {
            "format": fmt,
            "feature_count": len(gdf),
            "crs": str(gdf.crs) if gdf.crs else None,
            "geometry_types": geom_types,
            "has_invalid_geom": invalid_count > 0,
            "invalid_geom_count": invalid_count,
            "columns": list(gdf.columns),
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_config(
        self,
        override_config: Optional[Vector2PMConfig],
        **kwargs: Any,
    ) -> Vector2PMConfig:
        """Build a merged config: instance default → override_config → kwargs."""
        base = (override_config or self._default_config).model_copy()
        filtered = {k: v for k, v in kwargs.items() if v is not None}
        if filtered:
            return base.model_copy(update=filtered)
        return base

    def _prepare_geojson(
        self,
        path: Path,
        cfg: Vector2PMConfig,
        tmp_files: list[Path],
        layer: Optional[str] = None,
        show_progress: bool = True,
    ) -> Path:
        """Return path to a ready-to-tile GeoJSON file.

        If the input is already GeoJSON and no filtering is needed, returns the
        original path.  Otherwise creates a temporary file.
        """
        fmt = detect_format(path)

        needs_transform = (
            fmt != "GeoJSON"
            or cfg.attribute_filter
            or cfg.include_attributes
            or cfg.exclude_attributes
            or cfg.limit_features
            or layer
        )

        if not needs_transform:
            return path

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]Reading {task.description}…"),
            TimeElapsedColumn(),
            console=console,
            disable=not show_progress,
        ) as progress:
            progress.add_task(path.name, total=None)
            gdf = read_geodataframe(path, layer=layer)

        gdf = fix_geometries(gdf)
        gdf = ensure_epsg4326(gdf)

        if cfg.attribute_filter:
            gdf = apply_attribute_filter(gdf, cfg.attribute_filter)

        if cfg.include_attributes:
            keep = list(cfg.include_attributes) + ["geometry"]
            gdf = gdf[[c for c in keep if c in gdf.columns]]

        if cfg.exclude_attributes:
            gdf = gdf.drop(
                columns=[c for c in cfg.exclude_attributes if c in gdf.columns],
                errors="ignore",
            )

        if cfg.limit_features:
            gdf = gdf.iloc[: cfg.limit_features]

        features = json.loads(gdf.to_json())["features"]
        tmp = write_geojson_tempfile(features)
        tmp_files.append(tmp)
        return tmp

    def _run_tippecanoe(
        self,
        geojson_path: Path,
        output_path: Path,
        cfg: Vector2PMConfig,
        show_progress: bool = True,
    ) -> None:
        """Build and execute the tippecanoe command."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = _build_tippecanoe_cmd(geojson_path, output_path, cfg)

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold green]Running tippecanoe…"),
            TimeElapsedColumn(),
            console=console,
            disable=not show_progress,
        ) as progress:
            progress.add_task("tippecanoe", total=None)
            result = run_command(cmd, timeout=3600)

        if result.returncode != 0:
            raise ConversionError(result.returncode, result.stderr)

    def _parallel_batch(
        self,
        files: list[Path],
        output_dir: Path,
        cfg: Vector2PMConfig,
        workers: int,
    ) -> list[ConversionResult]:
        """Execute batch conversion in parallel worker processes."""
        results: list[ConversionResult] = []
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(
                    _convert_one, str(f), str(output_dir / (f.stem + ".pmtiles")), cfg
                ): f
                for f in files
            }
            for future in as_completed(futures):
                try:
                    results.append(future.result())
                except Exception as exc:
                    src = futures[future]
                    results.append(
                        ConversionResult(
                            success=False,
                            output_path=output_dir / (src.stem + ".pmtiles"),
                            warnings=[str(exc)],
                        )
                    )
        return results


# ---------------------------------------------------------------------------
# Module-level helpers (used by ProcessPoolExecutor – must be picklable)
# ---------------------------------------------------------------------------

def _convert_one(src: str, dst: str, cfg: Vector2PMConfig) -> ConversionResult:
    """Top-level function for parallel batch workers."""
    converter = Vector2PM(config=cfg)
    return converter.convert(src, dst, config=cfg, show_progress=False)


def _build_tippecanoe_cmd(
    geojson_path: Path, output_path: Path, cfg: Vector2PMConfig
) -> list[str]:
    """Assemble the tippecanoe command-line argument list."""
    cmd = [
        "tippecanoe",
        "-o", str(output_path),
        f"--minimum-zoom={cfg.min_zoom}",
        f"--maximum-zoom={cfg.max_zoom}",
        f"--simplification={cfg.simplification}",
        f"--full-detail={cfg.full_detail}",
        f"--low-detail={cfg.low_detail}",
        f"--minimum-detail={cfg.minimum_detail}",
        f"--buffer={cfg.buffer}",
        "--force",  # overwrite existing file
    ]

    if cfg.layer_name:
        cmd += ["--layer", cfg.layer_name]
    if cfg.drop_densest_as_needed:
        cmd.append("--drop-densest-as-needed")
    if cfg.detect_shared_borders:
        cmd.append("--detect-shared-borders")
    if cfg.no_tile_compression:
        cmd.append("--no-tile-compression")
    if cfg.limit_features:
        cmd += [f"--maximum-tile-features={cfg.limit_features}"]
    if cfg.tile_size == 256:
        cmd.append("--no-tile-size-limit")

    cmd.extend(cfg.extra_args)
    cmd.append(str(geojson_path))
    return cmd


def _count_features(geojson_path: Path) -> int:
    """Count features in a GeoJSON file without fully loading it."""
    try:
        with open(geojson_path) as fh:
            data = json.load(fh)
        return len(data.get("features", []))
    except Exception:
        return 0


def _collect_files(
    directory: Path, pattern: str, recursive: bool
) -> list[Path]:
    """Collect vector files matching *pattern* in *directory*."""
    exts = SUPPORTED_INPUT_EXTS
    all_files: list[Path] = []

    # Expand brace patterns like *.{shp,geojson}
    if "{" in pattern and "}" in pattern:
        # Extract extensions from brace group
        import re
        match = re.search(r"\*\.\{([^}]+)\}", pattern)
        if match:
            inner = match.group(1)
            patterns = [f"*.{e}" for e in inner.split(",")]
        else:
            patterns = [pattern]
    else:
        patterns = [pattern]

    for pat in patterns:
        if recursive:
            all_files.extend(directory.rglob(pat))
        else:
            all_files.extend(directory.glob(pat))

    return [f for f in all_files if f.suffix.lower() in exts]
