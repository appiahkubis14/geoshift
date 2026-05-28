"""Merge multiple PMTiles files into one using the pmtiles CLI."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional, Union

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from .exceptions import MergeError, PMTilesNotFoundError
from .utils import file_size_bytes

console = Console(stderr=True)


def merge_pmtiles(
    inputs: list[Union[str, Path]],
    output_path: Union[str, Path],
    *,
    overwrite: bool = True,
    show_progress: bool = True,
) -> Path:
    """Merge multiple PMTiles files into a single output file.

    Uses the ``pmtiles`` CLI if available.  When tiles overlap at the same
    z/x/y coordinate, later files take precedence.

    Args:
        inputs: List of input ``.pmtiles`` file paths.
        output_path: Destination ``.pmtiles`` file path.
        overwrite: If ``True``, overwrite an existing output file.
        show_progress: Show a Rich progress spinner.

    Returns:
        :class:`Path` to the merged output file.

    Raises:
        PMTilesNotFoundError: If the ``pmtiles`` CLI is not installed.
        MergeError: If the merge command fails.
        FileNotFoundError: If any input file is missing.

    Example:
        >>> merge_pmtiles(["a.pmtiles", "b.pmtiles"], "merged.pmtiles")
    """
    if not shutil.which("pmtiles"):
        raise PMTilesNotFoundError()

    input_paths = [Path(p) for p in inputs]
    for p in input_paths:
        if not p.exists():
            raise FileNotFoundError(f"Input file not found: {p}")

    out = Path(output_path)
    if out.exists() and not overwrite:
        raise MergeError(f"Output file already exists: {out}. Use overwrite=True to replace.")

    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = ["pmtiles", "merge", "--output", str(out)] + [str(p) for p in input_paths]
    if overwrite and out.exists():
        out.unlink()

    start = time.monotonic()
    with Progress(
        SpinnerColumn(),
        TextColumn("[bold green]Merging {task.description}…"),
        TimeElapsedColumn(),
        console=console,
        disable=not show_progress,
    ) as progress:
        n = len(input_paths)
        progress.add_task(f"{n} PMTiles files", total=None)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

    if result.returncode != 0:
        raise MergeError(
            f"pmtiles merge failed (exit {result.returncode}):\n{result.stderr.strip()}"
        )

    size = file_size_bytes(out)
    duration = time.monotonic() - start
    console.print(
        f"[green]✓[/green] Merged {n} files → {out.name} "
        f"({size / (1024*1024):.1f} MB, {duration:.1f}s)"
    )
    return out


def validate_pmtiles(path: Union[str, Path]) -> dict[str, object]:
    """Validate the integrity of a PMTiles file.

    Checks:
    - File exists and is readable.
    - Magic bytes are correct.
    - Header parses successfully.
    - ``pmtiles verify`` command passes (if CLI available).

    Args:
        path: Path to the ``.pmtiles`` file.

    Returns:
        Dict with keys ``valid`` (bool), ``errors`` (list[str]),
        ``warnings`` (list[str]), ``size_bytes`` (int).
    """
    import struct

    p = Path(path)
    errors: list[str] = []
    warnings_list: list[str] = []

    if not p.exists():
        return {"valid": False, "errors": [f"File not found: {p}"], "warnings": [], "size_bytes": 0}

    size = file_size_bytes(p)
    if size == 0:
        errors.append("File is empty")
        return {"valid": False, "errors": errors, "warnings": warnings_list, "size_bytes": size}

    # Check magic bytes
    try:
        with open(p, "rb") as fh:
            header = fh.read(127)
        if not header.startswith(b"PMTiles"):
            errors.append("Invalid magic bytes – not a PMTiles file")
        elif len(header) < 127:
            errors.append("Header is truncated")
        else:
            version = header[7]
            if version not in (2, 3):
                warnings_list.append(f"Unsupported PMTiles spec version: {version}")
    except OSError as exc:
        errors.append(f"Cannot read file: {exc}")

    # pmtiles CLI verify (optional)
    if shutil.which("pmtiles") and not errors:
        result = subprocess.run(
            ["pmtiles", "verify", str(p)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            errors.append(f"pmtiles verify failed: {result.stderr.strip()}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings_list,
        "size_bytes": size,
    }
