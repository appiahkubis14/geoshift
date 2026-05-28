# syntax=docker/dockerfile:1
FROM python:3.11-slim AS base

LABEL org.opencontainers.image.title="geoshift"
LABEL org.opencontainers.image.description="Bidirectional vector ↔ PMTiles conversion"
LABEL org.opencontainers.image.url="https://github.com/yourusername/geoshift"
LABEL org.opencontainers.image.licenses="MIT"

# ── System dependencies ────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    # tippecanoe build dependencies
    build-essential \
    libsqlite3-dev \
    zlib1g-dev \
    curl \
    ca-certificates \
    git \
    # GDAL for geopandas/fiona
    libgdal-dev \
    gdal-bin \
    && rm -rf /var/lib/apt/lists/*

# ── tippecanoe ─────────────────────────────────────────────────────────────
ARG TIPPECANOE_VERSION=2.52.0
RUN git clone --depth 1 --branch ${TIPPECANOE_VERSION} \
        https://github.com/felt/tippecanoe.git /tmp/tippecanoe \
    && cd /tmp/tippecanoe \
    && make -j$(nproc) \
    && make install \
    && cd / \
    && rm -rf /tmp/tippecanoe

# ── pmtiles CLI ───────────────────────────────────────────────────────────
ARG PMTILES_VERSION=1.11.1
ARG TARGETARCH
RUN ARCH=${TARGETARCH:-amd64}; \
    if [ "$ARCH" = "arm64" ]; then GOARCH="arm64"; else GOARCH="amd64"; fi; \
    curl -fsSL \
      "https://github.com/protomaps/go-pmtiles/releases/download/v${PMTILES_VERSION}/go-pmtiles_${PMTILES_VERSION}_Linux_${GOARCH}.tar.gz" \
      | tar -xz -C /usr/local/bin pmtiles \
    && chmod +x /usr/local/bin/pmtiles

# ── Python application ────────────────────────────────────────────────────
WORKDIR /app

# Copy pyproject first for layer caching
COPY pyproject.toml README.md LICENSE ./

# Install Python package
COPY geoshift/ ./geoshift/
RUN pip install --no-cache-dir ".[all]"

# ── Runtime setup ─────────────────────────────────────────────────────────
WORKDIR /data
VOLUME ["/data"]

# Verify installations
RUN tippecanoe --version && pmtiles version && geoshift --version

ENTRYPOINT ["geoshift"]
CMD ["--help"]
