#!/usr/bin/env bash
# scripts/download-tippecanoe.sh
# Download and install tippecanoe from a prebuilt binary or from source.
#
# Usage:
#   ./scripts/download-tippecanoe.sh [version]
#
# Environment:
#   TIPPECANOE_VERSION   Override the version to install (default: 2.52.0)
#   INSTALL_PREFIX       Installation prefix (default: /usr/local)

set -euo pipefail

VERSION="${1:-${TIPPECANOE_VERSION:-2.52.0}}"
PREFIX="${INSTALL_PREFIX:-/usr/local}"

OS="$(uname -s)"
ARCH="$(uname -m)"

echo "→ Installing tippecanoe ${VERSION} on ${OS}/${ARCH}"

install_macos() {
  if command -v brew &>/dev/null; then
    echo "→ Using Homebrew..."
    brew install tippecanoe
  else
    echo "Homebrew not found. Installing from source..."
    install_from_source
  fi
}

install_linux() {
  # Try apt first (Ubuntu/Debian)
  if command -v apt-get &>/dev/null; then
    echo "→ Trying apt-get..."
    if sudo apt-get install -y tippecanoe 2>/dev/null; then
      echo "✓ Installed via apt-get"
      return
    fi
  fi
  install_from_source
}

install_from_source() {
  echo "→ Building tippecanoe from source (version ${VERSION})..."

  BUILD_DIR="$(mktemp -d)"
  trap "rm -rf $BUILD_DIR" EXIT

  git clone --depth 1 --branch "${VERSION}" \
    https://github.com/felt/tippecanoe.git "$BUILD_DIR/tippecanoe"

  cd "$BUILD_DIR/tippecanoe"
  make -j"$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 2)"
  sudo make install PREFIX="$PREFIX"
  cd /
  echo "✓ tippecanoe ${VERSION} installed to ${PREFIX}/bin/tippecanoe"
}

case "$OS" in
  Darwin)  install_macos ;;
  Linux)   install_linux ;;
  *)
    echo "Unsupported OS: $OS"
    echo "Please install tippecanoe manually: https://github.com/felt/tippecanoe#installation"
    exit 1
    ;;
esac

# Verify
if command -v tippecanoe &>/dev/null; then
  echo "✓ $(tippecanoe --version)"
else
  echo "✗ tippecanoe installation failed"
  exit 1
fi
