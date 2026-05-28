#!/usr/bin/env python3
"""Performance benchmarking script for geoshift.

Generates synthetic datasets of varying sizes and measures conversion speed.

Usage:
    python scripts/benchmark.py
    python scripts/benchmark.py --features 100000 --max-zoom 14
    python scripts/benchmark.py --output results.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from pathlib import Path


def generate_point_geojson(n: int, path: Path) -> None:
    """Generate n random point features within the NYC area."""
    features = []
    for i in range(n):
        lon = random.uniform(-74.5, -73.5)
        lat = random.uniform(40.4, 41.0)
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "id": i,
                "name": f"Feature {i}",
                "value": round(random.random() * 1000, 2),
                "category": ["residential", "commercial", "industrial"][i % 3],
                "population": random.randint(100, 100_000),
            },
        })
    with open(path, "w") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh)


def generate_polygon_geojson(n: int, path: Path) -> None:
    """Generate n small random polygon features."""
    features = []
    for i in range(n):
        cx = random.uniform(-74.5, -73.5)
        cy = random.uniform(40.4, 41.0)
        sz = random.uniform(0.001, 0.003)
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [cx - sz, cy - sz],
                    [cx + sz, cy - sz],
                    [cx + sz, cy + sz],
                    [cx - sz, cy + sz],
                    [cx - sz, cy - sz],
                ]],
            },
            "properties": {
                "id": i,
                "block": f"Block-{i}",
                "area": round(sz * sz * 1e8, 2),
                "zoning": ["R1", "C2", "M1"][i % 3],
            },
        })
    with open(path, "w") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh)


def run_benchmark(
    feature_counts: list[int],
    geom_types: list[str],
    max_zoom: int,
    output_json: Path | None,
) -> None:
    """Run benchmarks and print results."""
    import shutil

    if not shutil.which("tippecanoe"):
        print("✗ tippecanoe not found. Skipping conversion benchmarks.")
        sys.exit(1)

    try:
        from geoshift import Vector2PM
    except ImportError:
        print("✗ geoshift not installed. Run: pip install -e '.[dev]'")
        sys.exit(1)

    results = []
    converter = Vector2PM()

    print(f"\n{'='*70}")
    print(f"  geoshift Benchmark  (max_zoom={max_zoom})")
    print(f"{'='*70}")
    print(f"  {'Type':<12} {'Features':>10} {'Gen(s)':>8} {'Conv(s)':>9} {'MB':>7} {'feat/s':>10}")
    print(f"  {'-'*12} {'-'*10} {'-'*8} {'-'*9} {'-'*7} {'-'*10}")

    with tempfile.TemporaryDirectory() as tmpdir:
        for geom_type in geom_types:
            for n in feature_counts:
                src = Path(tmpdir) / f"{geom_type}_{n}.geojson"
                dst = Path(tmpdir) / f"{geom_type}_{n}.pmtiles"

                # Generate
                t0 = time.monotonic()
                if geom_type == "point":
                    generate_point_geojson(n, src)
                else:
                    generate_polygon_geojson(n, src)
                gen_time = time.monotonic() - t0

                # Convert
                t1 = time.monotonic()
                try:
                    result = converter.convert(
                        src, dst, max_zoom=max_zoom, show_progress=False
                    )
                    conv_time = time.monotonic() - t1
                    feat_per_sec = n / conv_time if conv_time > 0 else 0
                    size_mb = result.size_mb

                    print(
                        f"  {geom_type:<12} {n:>10,} {gen_time:>8.2f} "
                        f"{conv_time:>9.2f} {size_mb:>7.1f} {feat_per_sec:>10,.0f}"
                    )
                    results.append({
                        "geometry_type": geom_type,
                        "feature_count": n,
                        "gen_seconds": round(gen_time, 3),
                        "conv_seconds": round(conv_time, 3),
                        "size_mb": size_mb,
                        "features_per_second": round(feat_per_sec, 1),
                        "max_zoom": max_zoom,
                        "success": True,
                    })
                except Exception as exc:
                    conv_time = time.monotonic() - t1
                    print(f"  {geom_type:<12} {n:>10,} {gen_time:>8.2f}  ERROR: {exc}")
                    results.append({
                        "geometry_type": geom_type,
                        "feature_count": n,
                        "error": str(exc),
                        "success": False,
                    })

    print(f"{'='*70}\n")

    if output_json:
        with open(output_json, "w") as fh:
            json.dump(results, fh, indent=2)
        print(f"Results written to: {output_json}")


def main() -> None:
    parser = argparse.ArgumentParser(description="geoshift performance benchmarks")
    parser.add_argument(
        "--features",
        nargs="+",
        type=int,
        default=[1_000, 10_000, 100_000],
        help="Feature counts to test (default: 1000 10000 100000)",
    )
    parser.add_argument(
        "--geom-types",
        nargs="+",
        choices=["point", "polygon"],
        default=["point", "polygon"],
        help="Geometry types to test",
    )
    parser.add_argument(
        "--max-zoom",
        type=int,
        default=14,
        help="Maximum zoom level (default: 14)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write results to JSON file",
    )
    args = parser.parse_args()

    run_benchmark(
        feature_counts=args.features,
        geom_types=args.geom_types,
        max_zoom=args.max_zoom,
        output_json=args.output,
    )


if __name__ == "__main__":
    main()
