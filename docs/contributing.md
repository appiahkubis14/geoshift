# Contributing to geoshift

Thank you for your interest in contributing! This guide covers everything you need
to get started.

---

## Development Setup

```bash
# 1. Fork and clone
git clone https://github.com/YOUR_USERNAME/geoshift
cd geoshift

# 2. Install dev dependencies
pip install -e ".[dev,all]"

# 3. Install pre-commit hooks
pre-commit install

# 4. Verify setup
make check-tippecanoe
make test
```

---

## Running Tests

```bash
make test              # unit tests (fast)
make test-integration  # requires tippecanoe
make test-perf         # performance benchmarks
make coverage          # open htmlcov/index.html
```

---

## Code Quality

```bash
make lint      # ruff + black check
make format    # auto-fix formatting
make type-check # mypy
```

All PRs must pass lint and maintain ≥ 95% test coverage.

---

## Commit Message Convention

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add GPX input format support
fix: handle empty GeoDataFrame in forward.py
docs: add batch conversion example
test: add CLI extract_bbox test
refactor: extract _build_cmd helper
```

---

## Pull Request Checklist

- [ ] Tests pass: `make test`
- [ ] Lint passes: `make lint`
- [ ] New features have tests
- [ ] Docstrings added/updated (Google style)
- [ ] CHANGELOG entry added
- [ ] PR description explains the change

---

## Reporting Issues

Please include:
1. geoshift version (`geoshift --version`)
2. tippecanoe version (`tippecanoe --version`)
3. Python version (`python --version`)
4. OS and architecture
5. Minimal reproduction script
6. Full error traceback

---

## Architecture Overview

```
geoshift/
├── __init__.py      # Public API exports
├── cli.py           # Click CLI (all commands)
├── core.py          # Converter convenience class
├── forward.py       # Vector → PMTiles (Vector2PM)
├── reverse.py       # PMTiles → Vector (Extractor)
├── pmtiles_reader.py # Pure-Python PMTiles parser
├── formats.py       # Format detection & I/O
├── models.py        # Pydantic data models
├── exceptions.py    # Exception hierarchy
├── utils.py         # Subprocess, geometry, CRS helpers
├── preview.py       # HTML preview generation
└── merge.py         # Merge & validate
```

---

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
