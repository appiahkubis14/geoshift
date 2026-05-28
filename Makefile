.PHONY: help install dev-install test test-unit test-integration test-perf \
        coverage lint format type-check clean build publish-test publish \
        docker-build docker-push docs

PYTHON := python
PIP    := pip
PYTEST := pytest
BLACK  := black
RUFF   := ruff
MYPY   := mypy

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ── Installation ────────────────────────────────────────────────────────────

install: ## Install the package (production)
	$(PIP) install .

dev-install: ## Install with all development dependencies
	$(PIP) install -e ".[dev,all]"
	pre-commit install

# ── Testing ─────────────────────────────────────────────────────────────────

test: ## Run all unit tests with coverage
	$(PYTEST) tests/ -m "not integration and not performance" -v

test-unit: ## Run only unit tests
	$(PYTEST) tests/ -m "not integration and not performance and not slow" -v

test-integration: ## Run integration tests (requires tippecanoe)
	$(PYTEST) tests/ -m integration -v --no-cov

test-perf: ## Run performance benchmarks
	$(PYTEST) tests/ -m performance --no-cov -v -s

test-all: ## Run ALL tests including integration
	$(PYTEST) tests/ -v

coverage: ## Generate HTML coverage report
	$(PYTEST) tests/ -m "not integration and not performance" \
	  --cov=geoshift \
	  --cov-report=html:htmlcov \
	  --cov-report=term-missing
	@echo "Coverage report: htmlcov/index.html"

# ── Code quality ────────────────────────────────────────────────────────────

lint: ## Run ruff linter
	$(RUFF) check geoshift/ tests/
	$(BLACK) --check geoshift/ tests/

format: ## Format code with black and ruff
	$(BLACK) geoshift/ tests/
	$(RUFF) check --fix geoshift/ tests/

type-check: ## Run mypy type checking
	$(MYPY) geoshift/

# ── Build & publish ─────────────────────────────────────────────────────────

clean: ## Remove build artifacts
	rm -rf dist/ build/ *.egg-info htmlcov/ .coverage coverage.xml .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete

build: clean ## Build wheel and sdist
	$(PYTHON) -m build
	twine check dist/*

publish-test: build ## Publish to TestPyPI
	twine upload --repository testpypi dist/*

publish: build ## Publish to PyPI
	twine upload dist/*

# ── Docker ──────────────────────────────────────────────────────────────────

docker-build: ## Build Docker image locally
	docker build -t geoshift:latest .

docker-build-multi: ## Build multi-arch Docker image
	docker buildx build --platform linux/amd64,linux/arm64 -t geoshift:latest .

docker-run: ## Run Docker container interactively
	docker run --rm -it -v $(PWD):/data geoshift:latest bash

docker-test: docker-build ## Test Docker image
	docker run --rm geoshift:latest --version
	docker run --rm geoshift:latest convert --help

# ── Documentation ────────────────────────────────────────────────────────────

docs-serve: ## Serve docs locally with mkdocs
	mkdocs serve

docs-build: ## Build docs site
	mkdocs build

# ── Utility ─────────────────────────────────────────────────────────────────

check-tippecanoe: ## Check tippecanoe installation
	@which tippecanoe && tippecanoe --version || \
	  (echo "tippecanoe not found. Install: brew install tippecanoe (macOS) or sudo apt-get install tippecanoe (Ubuntu)"; exit 1)

check-all-deps: check-tippecanoe ## Check all system dependencies
	@which pmtiles && pmtiles version || echo "pmtiles CLI not found (optional)"
	@$(PYTHON) -c "import geopandas; print('geopandas', geopandas.__version__)"
	@$(PYTHON) -c "import shapely; print('shapely', shapely.__version__)"
	@$(PYTHON) -c "import rich; print('rich', rich.__version__)"

version: ## Print package version
	@$(PYTHON) -c "from geoshift import __version__; print(__version__)"
