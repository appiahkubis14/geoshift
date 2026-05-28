"""Click-based CLI interface for geoshift (15+ commands)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

from .version import __version__

console = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# Root group
# ---------------------------------------------------------------------------

@click.group(
    context_settings={"help_option_names": ["-h", "--help"], "max_content_width": 100},
)
@click.version_option(__version__, "-V", "--version", message="geoshift %(version)s")
def main() -> None:
    """🌍  geoshift — universal geo-format converter.

    \b
    FORWARD (any vector → PMTiles):
      convert     Convert any vector file to PMTiles (requires tippecanoe)
      batch       Batch-convert a directory of vector files

    \b
    REVERSE (PMTiles → any vector):
      extract     Extract PMTiles → GeoJSON/SHP/GPKG/KML/Parquet/FGB/CSV
      extract-all Extract every layer to separate files

    \b
    TRANSFORM (any vector → any vector):
      transform   Convert any vector format to any other vector format
      batch-transform  Batch-transform a directory

    \b
    INSPECTION:
      info        Show PMTiles metadata
      layers      List layers in any multi-layer file
      stats       Show per-layer statistics
      formats     List all supported input/output formats

    \b
    UTILITIES:
      preview     Generate an interactive HTML map preview
      validate    Validate a PMTiles file
      merge       Merge multiple PMTiles files
      schema      Print field names and types for a vector file

    \b
    CONFIG:
      config show   Show current configuration
      config set    Set a configuration value
      config reset  Reset to defaults
    """


# ---------------------------------------------------------------------------
# FORWARD: convert
# ---------------------------------------------------------------------------

@main.command("convert")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", required=True,
              type=click.Path(dir_okay=False),
              help="Output .pmtiles file path.")
@click.option("--min-zoom", default=None, type=click.IntRange(0, 22),
              help="Minimum zoom level [default: 0].")
@click.option("--max-zoom", default=None, type=click.IntRange(0, 22),
              help="Maximum zoom level [default: 14].")
@click.option("--simplification", default=None, type=float,
              help="Douglas-Peucker simplification factor [default: 10.0].")
@click.option("--layer", "layer_name", default=None,
              help="Override output layer name.")
@click.option("--input-layer", default=None,
              help="Source layer to read (for GPKG/KML multi-layer files).")
@click.option("--filter", "attribute_filter", default=None,
              help="SQL WHERE clause to filter features (e.g. \"area > 1000\").")
@click.option("--include-attr", "include_attrs", multiple=True,
              help="Attribute columns to retain (repeatable).")
@click.option("--exclude-attr", "exclude_attrs", multiple=True,
              help="Attribute columns to drop (repeatable).")
@click.option("--limit", "limit_features", default=None, type=int,
              help="Maximum number of features to include.")
@click.option("--tile-size", default=None, type=click.Choice(["256", "512"]),
              help="Tile size in pixels [default: 512].")
@click.option("--drop-densest/--no-drop-densest", "drop_densest", default=None,
              help="Drop densest tiles when oversized [default: enabled].")
@click.option("--shared-borders/--no-shared-borders", default=None,
              help="Preserve shared polygon borders [default: enabled].")
@click.option("--extra-arg", "extra_args", multiple=True,
              help="Extra raw arguments forwarded to tippecanoe (repeatable).")
@click.option("-q", "--quiet", is_flag=True, help="Suppress progress output.")
def convert_cmd(
    input_file: str,
    output_file: str,
    min_zoom: Optional[int],
    max_zoom: Optional[int],
    simplification: Optional[float],
    layer_name: Optional[str],
    input_layer: Optional[str],
    attribute_filter: Optional[str],
    include_attrs: tuple[str, ...],
    exclude_attrs: tuple[str, ...],
    limit_features: Optional[int],
    tile_size: Optional[str],
    drop_densest: Optional[bool],
    shared_borders: Optional[bool],
    extra_args: tuple[str, ...],
    quiet: bool,
) -> None:
    """Convert a vector file to PMTiles format.

    \b
    Supported inputs: GeoJSON, Shapefile (.shp), GeoPackage (.gpkg),
    KML, KMZ, GPX, GeoParquet.

    \b
    Examples:
      geoshift convert data.geojson -o data.pmtiles
      geoshift convert buildings.shp -o buildings.pmtiles --min-zoom 8 --max-zoom 16
      geoshift convert cities.gpkg --input-layer cities -o cities.pmtiles
      geoshift convert data.geojson -o data.pmtiles --filter "population > 10000"
    """
    from .forward import Vector2PM
    from .models import Vector2PMConfig

    try:
        cfg_kwargs = {}
        if min_zoom is not None:
            cfg_kwargs["min_zoom"] = min_zoom
        if max_zoom is not None:
            cfg_kwargs["max_zoom"] = max_zoom
        if simplification is not None:
            cfg_kwargs["simplification"] = simplification
        if layer_name:
            cfg_kwargs["layer_name"] = layer_name
        if attribute_filter:
            cfg_kwargs["attribute_filter"] = attribute_filter
        if include_attrs:
            cfg_kwargs["include_attributes"] = list(include_attrs)
        if exclude_attrs:
            cfg_kwargs["exclude_attributes"] = list(exclude_attrs)
        if limit_features is not None:
            cfg_kwargs["limit_features"] = limit_features
        if tile_size is not None:
            cfg_kwargs["tile_size"] = int(tile_size)
        if drop_densest is not None:
            cfg_kwargs["drop_densest_as_needed"] = drop_densest
        if shared_borders is not None:
            cfg_kwargs["detect_shared_borders"] = shared_borders
        if extra_args:
            cfg_kwargs["extra_args"] = list(extra_args)

        cfg = Vector2PMConfig(**cfg_kwargs) if cfg_kwargs else None

        converter = Vector2PM()
        result = converter.convert(
            input_file,
            output_file,
            config=cfg,
            input_layer=input_layer,
            show_progress=not quiet,
        )

        if not quiet:
            _print_conversion_result(result)
        else:
            click.echo(str(result.output_path))

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# FORWARD: batch
# ---------------------------------------------------------------------------

@main.command("batch")
@click.argument("input_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--output", "-o", "output_dir", required=True,
              type=click.Path(file_okay=False),
              help="Output directory for .pmtiles files.")
@click.option("--pattern", default="*.{shp,geojson,gpkg}",
              help="Glob pattern for input files [default: *.{shp,geojson,gpkg}].")
@click.option("--recursive", "-r", is_flag=True, help="Search subdirectories.")
@click.option("--parallel", "-j", default=1, type=click.IntRange(1, 32),
              help="Number of parallel workers [default: 1].")
@click.option("--min-zoom", default=0, type=int, help="Minimum zoom level.")
@click.option("--max-zoom", default=14, type=int, help="Maximum zoom level.")
@click.option("-q", "--quiet", is_flag=True)
def batch_cmd(
    input_dir: str,
    output_dir: str,
    pattern: str,
    recursive: bool,
    parallel: int,
    min_zoom: int,
    max_zoom: int,
    quiet: bool,
) -> None:
    """Batch-convert all matching vector files in a directory.

    \b
    Examples:
      geoshift batch ./data/ --output ./tiles/ --recursive
      geoshift batch ./data/ -o ./tiles/ --parallel 4 --pattern "*.geojson"
    """
    from .forward import Vector2PM
    from .models import Vector2PMConfig

    try:
        cfg = Vector2PMConfig(min_zoom=min_zoom, max_zoom=max_zoom)
        converter = Vector2PM()
        batch = converter.batch_convert(
            input_dir,
            output_dir,
            pattern=pattern,
            recursive=recursive,
            parallel=parallel,
            config=cfg,
            show_progress=not quiet,
        )

        table = Table(title="Batch Conversion Results", show_lines=True)
        table.add_column("File", style="cyan")
        table.add_column("Status", justify="center")
        table.add_column("Features", justify="right")
        table.add_column("Size")

        for r in batch.results:
            status = "[green]✓[/green]" if r.success else "[red]✗[/red]"
            size_str = f"{r.size_mb:.1f} MB" if r.success else "–"
            feat_str = str(r.feature_count) if r.success else str(r.warnings[:1])
            table.add_row(r.output_path.name, status, feat_str, size_str)

        if not quiet:
            console.print(table)
            console.print(
                f"\n[bold]Total:[/bold] {batch.total}  "
                f"[green]✓ {batch.succeeded}[/green]  "
                f"[red]✗ {batch.failed}[/red]  "
                f"({batch.duration_seconds:.1f}s)"
            )
    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# REVERSE: extract
# ---------------------------------------------------------------------------

@main.command("extract")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", required=True,
              type=click.Path(dir_okay=False),
              help="Output file. Extension sets format: .geojson .shp .gpkg .kml .parquet .fgb .csv")
@click.option("--bbox", default=None,
              help="Bounding box: \"xmin,ymin,xmax,ymax\" (WGS84).")
@click.option("--zoom", default=None, type=click.IntRange(0, 22),
              help="Zoom level to extract.")
@click.option("--layer", "layer_name", default=None,
              help="Single layer name to extract.")
@click.option("--filter", "attribute_filter", default=None,
              help="pandas query() filter string.")
@click.option("--simplify", "simplification", default=0.0, type=float,
              help="Simplification tolerance in degrees [default: 0 = disabled].")
@click.option("--limit", default=None, type=int,
              help="Maximum features to extract.")
@click.option("-q", "--quiet", is_flag=True)
def extract_cmd(
    input_file: str,
    output_file: str,
    bbox: Optional[str],
    zoom: Optional[int],
    layer_name: Optional[str],
    attribute_filter: Optional[str],
    simplification: float,
    limit: Optional[int],
    quiet: bool,
) -> None:
    """Extract features from PMTiles to any vector format.

    The output format is determined by the file extension of OUTPUT:
      .geojson  →  GeoJSON
      .shp      →  Shapefile
      .gpkg     →  GeoPackage
      .kml      →  KML
      .parquet  →  GeoParquet
      .fgb      →  FlatGeobuf
      .csv      →  CSV (points only — lon/lat columns added)

    \b
    Examples:
      geoshift extract data.pmtiles -o output.geojson
      geoshift extract data.pmtiles -o output.shp
      geoshift extract data.pmtiles -o output.gpkg
      geoshift extract data.pmtiles -o output.parquet
      geoshift extract data.pmtiles --bbox "-74.1,40.6,-73.7,40.9" -o subset.geojson
      geoshift extract data.pmtiles --zoom 12 --layer roads -o roads.gpkg
      geoshift extract data.pmtiles --filter "population > 1000" -o filtered.csv
    """
    from .reverse import Extractor
    from .utils import parse_bbox

    try:
        parsed_bbox = parse_bbox(bbox) if bbox else None

        extractor = Extractor()
        result = extractor.extract(
            input_file,
            output_file,
            bbox=parsed_bbox,
            zoom=zoom,
            layer=layer_name,
            attribute_filter=attribute_filter,
            simplification=simplification,
            limit_features=limit,
            show_progress=not quiet,
        )

        if not quiet:
            from .models import ExtractionResult
            if isinstance(result, ExtractionResult):
                out_fmt = Path(output_file).suffix.upper().lstrip(".")
                console.print(
                    Panel(
                        f"[green]✓ Extraction complete[/green]\n"
                        f"  Format   : {out_fmt}\n"
                        f"  Features : {result.feature_count:,}\n"
                        f"  Output   : {result.output_path}\n"
                        f"  Size     : {result.size_bytes / 1024:.1f} KB\n"
                        f"  Time     : {result.duration_seconds:.2f}s",
                        title="geoshift extract",
                        border_style="green",
                    )
                )
        else:
            from .models import ExtractionResult
            if isinstance(result, ExtractionResult):
                click.echo(str(result.output_path))

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


@main.command("extract-all")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output-dir", "output_dir", required=True,
              type=click.Path(file_okay=False),
              help="Directory where per-layer files are written.")
@click.option("--format", "output_fmt", default="geojson",
              type=click.Choice(
                  ["geojson", "shp", "gpkg", "kml", "parquet", "fgb", "csv"],
                  case_sensitive=False,
              ),
              help="Output format for all extracted layers [default: geojson].")
@click.option("--bbox", default=None, help="Bounding box filter.")
@click.option("-q", "--quiet", is_flag=True)
def extract_all_cmd(
    input_file: str,
    output_dir: str,
    output_fmt: str,
    bbox: Optional[str],
    quiet: bool,
) -> None:
    """Extract every layer from a PMTiles file to separate files.

    \b
    Examples:
      geoshift extract-all data.pmtiles -o ./output/ --format gpkg
      geoshift extract-all data.pmtiles -o ./layers/ --format parquet
    """
    from .reverse import Extractor
    from .utils import parse_bbox

    try:
        parsed_bbox = parse_bbox(bbox) if bbox else None
        extractor = Extractor()
        kwargs = {}
        if parsed_bbox:
            kwargs["bbox"] = parsed_bbox

        results = extractor.extract_all_layers(
            input_file,
            output_dir,
            output_format=output_fmt,
            show_progress=not quiet,
            **kwargs,
        )

        if not quiet:
            table = Table(title=f"Extracted Layers → {output_fmt.upper()}", show_lines=True)
            table.add_column("Layer", style="magenta")
            table.add_column("Status", justify="center")
            table.add_column("Features", justify="right")
            table.add_column("Size")

            for layer_name, r in results.items():
                status = "[green]✓[/green]" if r.success else "[red]✗[/red]"
                size_str = f"{r.size_bytes / 1024:.1f} KB" if r.success else "–"
                table.add_row(layer_name, status, str(r.feature_count), size_str)

            console.print(table)

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# INSPECTION: info
# ---------------------------------------------------------------------------

@main.command("info")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Output as JSON.")
def info_cmd(input_file: str, as_json: bool) -> None:
    """Show metadata for a PMTiles file.

    \b
    Examples:
      geoshift info data.pmtiles
      geoshift info data.pmtiles --json
    """
    from .reverse import Extractor

    try:
        meta = Extractor().metadata(input_file)

        if as_json:
            click.echo(meta.model_dump_json(indent=2))
            return

        table = Table(title=f"PMTiles Metadata: {Path(input_file).name}", show_lines=False)
        table.add_column("Property", style="cyan bold")
        table.add_column("Value")

        table.add_row("Version", str(meta.version))
        table.add_row("Format", meta.format)
        table.add_row("Zoom range", f"{meta.min_zoom} – {meta.max_zoom}")
        if meta.bounds:
            xmin, ymin, xmax, ymax = meta.bounds
            table.add_row("Bounds", f"{xmin:.4f}, {ymin:.4f}, {xmax:.4f}, {ymax:.4f}")
        table.add_row("Layers", str(len(meta.layers)))
        if meta.description:
            table.add_row("Description", meta.description)
        if meta.attribution:
            table.add_row("Attribution", meta.attribution)

        console.print(table)

        if meta.layers:
            layer_table = Table(title="Layers", show_lines=True)
            layer_table.add_column("Name", style="magenta")
            layer_table.add_column("Zoom range")
            layer_table.add_column("Geometry types")
            layer_table.add_column("Fields", overflow="fold")

            for layer in meta.layers:
                geom_str = ", ".join(layer.geometry_types) or "–"
                fields_str = ", ".join(layer.fields.keys()) or "–"
                zoom_str = f"{layer.min_zoom} – {layer.max_zoom}"
                layer_table.add_row(layer.name, zoom_str, geom_str, fields_str)

            console.print(layer_table)

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# INSPECTION: layers
# ---------------------------------------------------------------------------

@main.command("layers")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
def layers_cmd(input_file: str) -> None:
    """List the layer names in any multi-layer file (PMTiles, GPKG, KML…).

    \b
    Example:
      geoshift layers data.pmtiles
      geoshift layers data.gpkg
    """
    from .formats import list_layers
    from pathlib import Path as _Path

    try:
        p = _Path(input_file)
        if p.suffix.lower() == ".pmtiles":
            from .reverse import Extractor
            meta = Extractor().metadata(input_file)
            names = [layer.name for layer in meta.layers]
        else:
            names = list_layers(p)
        for name in names:
            click.echo(name)
    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# INSPECTION: stats
# ---------------------------------------------------------------------------

@main.command("stats")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Output as JSON.")
def stats_cmd(input_file: str, as_json: bool) -> None:
    """Show per-layer statistics for a PMTiles file.

    \b
    Example:
      geoshift stats data.pmtiles
    """
    from .reverse import Extractor

    try:
        stats = Extractor().statistics(input_file)

        if as_json:
            click.echo(json.dumps(stats, indent=2))
            return

        console.print(f"[bold]File:[/bold] {Path(input_file).name}")
        console.print(f"[bold]Bounds:[/bold] {stats['bounds']}")
        console.print(f"[bold]Zoom range:[/bold] {stats['zoom_range']}")
        console.print(f"[bold]Tile count:[/bold] {stats['tile_count']:,}")
        console.print()

        for name, info in stats["layers"].items():
            table = Table(title=f"Layer: {name}", show_lines=False)
            table.add_column("Property", style="cyan")
            table.add_column("Value")
            table.add_row("Feature count", f"{info['feature_count']:,}")
            table.add_row("Geometry types", ", ".join(info["geometry_types"]) or "–")
            table.add_row("Zoom range", str(info["zoom_range"]))
            fields = ", ".join(f"{k}:{v}" for k, v in info["fields"].items()) or "–"
            table.add_row("Fields", fields)
            console.print(table)
            console.print()

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: preview
# ---------------------------------------------------------------------------

@main.command("preview")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", default=None,
              type=click.Path(dir_okay=False),
              help="Output HTML file [default: <input_stem>_preview.html].")
@click.option("--title", default=None, help="Page title.")
@click.option("--url", "pmtiles_url", default=None,
              help="URL the browser uses to load the PMTiles file.")
@click.option("--open", "auto_open", is_flag=True, help="Open preview in browser.")
def preview_cmd(
    input_file: str,
    output_file: Optional[str],
    title: Optional[str],
    pmtiles_url: Optional[str],
    auto_open: bool,
) -> None:
    """Generate an interactive HTML map preview of a PMTiles file.

    \b
    Example:
      geoshift preview data.pmtiles -o preview.html --open
    """
    from .preview import generate_preview

    src = Path(input_file)
    out = Path(output_file) if output_file else src.parent / f"{src.stem}_preview.html"

    try:
        result_path = generate_preview(src, out, title=title, pmtiles_url=pmtiles_url)
        console.print(f"[green]✓[/green] Preview written to: {result_path}")

        if auto_open:
            import webbrowser
            webbrowser.open(result_path.as_uri())

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: validate
# ---------------------------------------------------------------------------

@main.command("validate")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Output as JSON.")
def validate_cmd(input_file: str, as_json: bool) -> None:
    """Validate the integrity of a PMTiles file.

    \b
    Example:
      geoshift validate data.pmtiles
    """
    from .merge import validate_pmtiles

    try:
        report = validate_pmtiles(input_file)

        if as_json:
            click.echo(json.dumps(report, indent=2))
            return

        valid = report["valid"]
        icon = "[green]✓ VALID[/green]" if valid else "[red]✗ INVALID[/red]"
        console.print(f"{icon}  {Path(input_file).name}")

        for err in report.get("errors", []):
            console.print(f"  [red]ERROR:[/red] {err}")
        for warn in report.get("warnings", []):
            console.print(f"  [yellow]WARN:[/yellow] {warn}")

        size = report.get("size_bytes", 0)
        if isinstance(size, int) and size > 0:
            console.print(f"  Size: {size / (1024*1024):.1f} MB")

        if not valid:
            sys.exit(1)

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: merge
# ---------------------------------------------------------------------------

@main.command("merge")
@click.argument("input_files", nargs=-1, type=click.Path(exists=True, dir_okay=False), required=True)
@click.option("-o", "--output", "output_file", required=True,
              type=click.Path(dir_okay=False),
              help="Output merged .pmtiles file.")
@click.option("--no-overwrite", is_flag=True, help="Fail if output already exists.")
@click.option("-q", "--quiet", is_flag=True)
def merge_cmd(
    input_files: tuple[str, ...],
    output_file: str,
    no_overwrite: bool,
    quiet: bool,
) -> None:
    """Merge multiple PMTiles files into one.

    \b
    Example:
      geoshift merge roads.pmtiles buildings.pmtiles -o merged.pmtiles
    """
    from .merge import merge_pmtiles

    try:
        out = merge_pmtiles(
            list(input_files),
            output_file,
            overwrite=not no_overwrite,
            show_progress=not quiet,
        )
        if not quiet:
            console.print(f"[green]✓[/green] Merged output: {out}")
        else:
            click.echo(str(out))
    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: transform (any vector → any vector)
# ---------------------------------------------------------------------------

@main.command("transform")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", required=True,
              type=click.Path(dir_okay=False),
              help="Output file. Extension sets format: .geojson .shp .gpkg .kml .parquet .fgb .csv .topojson")
@click.option("--input-layer", default=None, help="Layer to read (multi-layer sources).")
@click.option("--output-layer", default=None, help="Layer name to write.")
@click.option("--filter", "attribute_filter", default=None,
              help="pandas query() filter string.")
@click.option("--fields", "include_attributes", default=None,
              help="Comma-separated list of field names to keep.")
@click.option("--bbox", default=None, help="Bounding box filter: xmin,ymin,xmax,ymax")
@click.option("--no-reproject", is_flag=True,
              help="Skip re-projection to WGS84.")
@click.option("--no-fix", is_flag=True,
              help="Skip invalid geometry repair.")
@click.option("-q", "--quiet", is_flag=True)
def transform_cmd(
    input_file: str,
    output_file: str,
    input_layer: Optional[str],
    output_layer: Optional[str],
    attribute_filter: Optional[str],
    include_attributes: Optional[str],
    bbox: Optional[str],
    no_reproject: bool,
    no_fix: bool,
    quiet: bool,
) -> None:
    """Convert any vector format to any other vector format.

    Supported input  → output pairs:
      GeoJSON   → Shapefile, GeoPackage, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
      Shapefile → GeoJSON, GeoPackage, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
      GeoPackage→ GeoJSON, Shapefile, KML, GPX, GeoParquet, FlatGeobuf, CSV, TopoJSON
      KML/KMZ   → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf, CSV
      GPX       → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf, CSV
      GeoParquet→ GeoJSON, Shapefile, GeoPackage, KML, FlatGeobuf, CSV, TopoJSON
      FlatGeobuf→ GeoJSON, Shapefile, GeoPackage, KML, GeoParquet, CSV, TopoJSON
      CSV       → GeoJSON, Shapefile, GeoPackage, GeoParquet, FlatGeobuf

    \b
    Examples:
      geoshift transform data.shp -o data.geojson
      geoshift transform data.gpkg -o data.parquet
      geoshift transform roads.kml -o roads.fgb
      geoshift transform points.csv -o points.gpkg
      geoshift transform data.geojson -o data.topojson
      geoshift transform data.shp -o data.kml --filter "type == 'highway'"
      geoshift transform data.gpkg --input-layer buildings -o buildings.parquet
    """
    from .formats import convert_format
    from .utils import parse_bbox

    try:
        fields = [f.strip() for f in include_attributes.split(",")] if include_attributes else None
        parsed_bbox = parse_bbox(bbox) if bbox else None

        summary = convert_format(
            Path(input_file),
            Path(output_file),
            input_layer=input_layer,
            output_layer=output_layer,
            reproject_to_wgs84=not no_reproject,
            fix_invalid=not no_fix,
            attribute_filter=attribute_filter,
            include_attributes=fields,
            bbox=parsed_bbox,
        )

        if not quiet:
            console.print(
                Panel(
                    f"[green]✓ Transform complete[/green]\n"
                    f"  {summary.input_format} → {summary.output_format}\n"
                    f"  Features  : {summary.output_features:,}"
                    + (f" (from {summary.input_features:,})" if summary.input_features != summary.output_features else "")
                    + f"\n"
                    f"  Output    : {summary.output_path}\n"
                    f"  Size      : {summary.size_mb} MB",
                    title="geoshift transform",
                    border_style="green",
                )
            )
        else:
            click.echo(str(summary.output_path))

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


@main.command("batch-transform")
@click.argument("input_dir", type=click.Path(exists=True, file_okay=False))
@click.option("-o", "--output-dir", "output_dir", required=True,
              type=click.Path(file_okay=False))
@click.option("--from-format", "from_fmt",
              type=click.Choice(["geojson", "shp", "gpkg", "kml", "gpx", "parquet", "fgb", "csv"],
                                case_sensitive=False),
              required=True, help="Input format to look for.")
@click.option("--to-format", "to_fmt",
              type=click.Choice(["geojson", "shp", "gpkg", "kml", "gpx", "parquet", "fgb", "csv", "topojson"],
                                case_sensitive=False),
              required=True, help="Output format.")
@click.option("--recursive", is_flag=True)
@click.option("-q", "--quiet", is_flag=True)
def batch_transform_cmd(
    input_dir: str,
    output_dir: str,
    from_fmt: str,
    to_fmt: str,
    recursive: bool,
    quiet: bool,
) -> None:
    """Batch-convert all vector files of one format to another.

    \b
    Examples:
      geoshift batch-transform ./shapefiles/ -o ./geojson/ --from-format shp --to-format geojson
      geoshift batch-transform ./data/ -o ./parquet/ --from-format gpkg --to-format parquet -R
    """
    from .formats import convert_format, EXTENSION_TO_FORMAT

    in_dir  = Path(input_dir)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ext_map = {v.lower(): k for k, v in EXTENSION_TO_FORMAT.items()}
    in_ext  = f".{from_fmt.lower()}"
    out_ext = f".{to_fmt.lower()}"

    pattern = f"**/*{in_ext}" if recursive else f"*{in_ext}"
    files = sorted(in_dir.glob(pattern))

    if not files:
        err_console.print(f"No {in_ext} files found in {in_dir}")
        sys.exit(1)

    ok = fail = 0
    for src in files:
        dst = out_dir / (src.stem + out_ext)
        try:
            convert_format(src, dst)
            ok += 1
            if not quiet:
                console.print(f"  [green]✓[/green] {src.name} → {dst.name}")
        except Exception as exc:
            fail += 1
            err_console.print(f"  [red]✗[/red] {src.name}: {exc}")

    if not quiet:
        console.print(f"\n[bold]Total:[/bold] {ok+fail}  [green]✓ {ok}[/green]  [red]✗ {fail}[/red]")

    if fail > 0:
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: formats
# ---------------------------------------------------------------------------

@main.command("formats")
def formats_cmd() -> None:
    """List all supported input and output formats."""
    from .formats import READABLE_FORMATS, WRITABLE_FORMATS, EXTENSION_TO_FORMAT

    in_table = Table(title="Supported Input Formats", show_lines=False)
    in_table.add_column("Format", style="cyan bold")
    in_table.add_column("Extensions")

    out_table = Table(title="Supported Output Formats", show_lines=False)
    out_table.add_column("Format", style="green bold")
    out_table.add_column("Extensions")

    fmt_to_exts: dict = {}
    for ext, fmt in EXTENSION_TO_FORMAT.items():
        fmt_to_exts.setdefault(fmt, []).append(ext)

    for fmt in READABLE_FORMATS:
        exts = ", ".join(fmt_to_exts.get(fmt, []))
        in_table.add_row(fmt, exts)

    for fmt in WRITABLE_FORMATS:
        exts = ", ".join(fmt_to_exts.get(fmt, []))
        out_table.add_row(fmt, exts)

    console.print(in_table)
    console.print()
    console.print(out_table)


# ---------------------------------------------------------------------------
# UTILITIES: schema
# ---------------------------------------------------------------------------

@main.command("schema")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--layer", "layer_name", default=None)
@click.option("--json", "as_json", is_flag=True)
def schema_cmd(input_file: str, layer_name: Optional[str], as_json: bool) -> None:
    """Print field names and dtypes for a vector file.

    \b
    Examples:
      geoshift schema data.gpkg
      geoshift schema data.gpkg --layer buildings --json
    """
    from .formats import read_geodataframe

    try:
        gdf = read_geodataframe(Path(input_file), layer=layer_name, chunk_size=1)
        schema = {col: str(dtype) for col, dtype in gdf.dtypes.items()}

        if as_json:
            click.echo(json.dumps(schema, indent=2))
            return

        table = Table(title=f"Schema: {Path(input_file).name}", show_lines=False)
        table.add_column("Field", style="cyan")
        table.add_column("Type")
        for col, dtype in schema.items():
            table.add_row(col, dtype)
        console.print(table)

    except Exception as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# UTILITIES: convert-format (kept as alias for backwards compat)
# ---------------------------------------------------------------------------

@main.command("convert-format", hidden=True)
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", required=True,
              type=click.Path(dir_okay=False))
@click.option("--input-layer", default=None)
@click.option("--output-layer", default=None)
@click.option("-q", "--quiet", is_flag=True)
@click.pass_context
def convert_format_cmd(
    ctx: click.Context,
    input_file: str,
    output_file: str,
    input_layer: Optional[str],
    output_layer: Optional[str],
    quiet: bool,
) -> None:
    """Alias for ``transform`` (deprecated — use ``geoshift transform`` instead)."""
    ctx.invoke(
        transform_cmd,
        input_file=input_file,
        output_file=output_file,
        input_layer=input_layer,
        output_layer=output_layer,
        attribute_filter=None,
        include_attributes=None,
        bbox=None,
        no_reproject=False,
        no_fix=False,
        quiet=quiet,
    )


# ---------------------------------------------------------------------------
# CONFIG group
# ---------------------------------------------------------------------------

@main.group("config")
def config_group() -> None:
    """Manage geoshift configuration (~/.geoshift/config.yaml)."""


@config_group.command("show")
@click.option("--json", "as_json", is_flag=True)
def config_show(as_json: bool) -> None:
    """Show the current configuration.

    \b
    Example:
      geoshift config show
    """
    from .utils import load_config_file

    data = load_config_file()
    if as_json:
        click.echo(json.dumps(data, indent=2))
        return

    if not data:
        console.print("[dim]No configuration file found. Using defaults.[/dim]")
        console.print("[dim]Location: ~/.geoshift/config.yaml[/dim]")
        return

    table = Table(title="geoshift configuration", show_lines=False)
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    for k, v in data.items():
        table.add_row(str(k), str(v))
    console.print(table)


@config_group.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    """Set a configuration value.

    \b
    Example:
      geoshift config set max_zoom 18
      geoshift config set simplification 5.0
    """
    from .utils import load_config_file, save_config_file

    data = load_config_file()
    # Coerce numeric values
    try:
        data[key] = int(value)
    except ValueError:
        try:
            data[key] = float(value)
        except ValueError:
            data[key] = value

    save_config_file(data)
    console.print(f"[green]✓[/green] Set {key} = {data[key]}")


@config_group.command("reset")
@click.confirmation_option(prompt="Remove all saved configuration?")
def config_reset() -> None:
    """Remove the configuration file and reset to defaults."""
    config_path = Path.home() / ".geoshift" / "config.yaml"
    if config_path.exists():
        config_path.unlink()
        console.print("[green]✓[/green] Configuration reset.")
    else:
        console.print("[dim]No configuration file to remove.[/dim]")


# ---------------------------------------------------------------------------
# Helper: pretty-print ConversionResult
# ---------------------------------------------------------------------------

def _print_conversion_result(result: "ConversionResult") -> None:  # type: ignore[name-defined]
    from .models import ConversionResult
    panel_content = (
        f"[green]✓ Conversion complete[/green]\n"
        f"  Features  : {result.feature_count:,}\n"
        f"  Output    : {result.output_path}\n"
        f"  Size      : {result.size_mb:.2f} MB\n"
        f"  Time      : {result.duration_seconds:.2f}s\n"
        f"  tippecanoe: {result.tippecanoe_version}"
    )
    if result.warnings:
        for w in result.warnings:
            panel_content += f"\n  [yellow]⚠[/yellow] {w}"
    console.print(Panel(panel_content, title="geoshift convert", border_style="green"))
