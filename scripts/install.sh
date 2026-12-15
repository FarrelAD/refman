#!/bin/sh
# Standalone installer for refman (macOS & Linux).
# Usage:
#   curl -LsSf https://github.com/LostDocument/refman/releases/latest/download/install.sh | sh
# Optional env vars:
#   REFMAN_VERSION      Release tag (e.g. v0.2.0) or "latest" (default: latest)
#   REFMAN_INSTALL_DIR  Destination bin directory (default: $HOME/.local/bin)

set -eu

REPO="LostDocument/refman"
VERSION="${REFMAN_VERSION:-latest}"
INSTALL_DIR="${REFMAN_INSTALL_DIR:-$HOME/.local/bin}"

need_cmd() {
    if ! command -v "$1" >/dev/null 2>&1; then
        echo "Error: required command '$1' not found." >&2
        exit 1
    fi
}

need_cmd curl
need_cmd tar

OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
    Linux)
        case "$ARCH" in
            x86_64|amd64) TARGET="x86_64-unknown-linux-gnu" ;;
            *)
                echo "Error: unsupported Linux architecture: $ARCH" >&2
                exit 1
                ;;
        esac
        ;;
    Darwin)
        case "$ARCH" in
            arm64|aarch64) TARGET="aarch64-apple-darwin" ;;
            x86_64) TARGET="x86_64-apple-darwin" ;;
            *)
                echo "Error: unsupported macOS architecture: $ARCH" >&2
                exit 1
                ;;
        esac
        ;;
    *)
        echo "Error: unsupported OS: $OS (on Windows, use install.ps1)" >&2
        exit 1
        ;;
esac

ARCHIVE="refman-${TARGET}.tar.gz"
if [ "$VERSION" = "latest" ]; then
    BASE_URL="https://github.com/${REPO}/releases/latest/download"
else
    BASE_URL="https://github.com/${REPO}/releases/download/${VERSION}"
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "Downloading ${ARCHIVE} (${VERSION})..."
curl -fLsS "${BASE_URL}/${ARCHIVE}" -o "${TMP_DIR}/${ARCHIVE}"
curl -fLsS "${BASE_URL}/SHA256SUMS.txt" -o "${TMP_DIR}/SHA256SUMS.txt"

EXPECTED="$(grep "  ${ARCHIVE}\$" "${TMP_DIR}/SHA256SUMS.txt" | awk '{print $1}' || true)"
if [ -z "$EXPECTED" ]; then
    echo "Error: ${ARCHIVE} not found in SHA256SUMS.txt" >&2
    exit 1
fi

if command -v sha256sum >/dev/null 2>&1; then
    ACTUAL="$(sha256sum "${TMP_DIR}/${ARCHIVE}" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
    ACTUAL="$(shasum -a 256 "${TMP_DIR}/${ARCHIVE}" | awk '{print $1}')"
else
    echo "Warning: neither sha256sum nor shasum found; skipping checksum verification." >&2
    ACTUAL="$EXPECTED"
fi

if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "Error: SHA-256 checksum mismatch for ${ARCHIVE}" >&2
    echo "  Expected: ${EXPECTED}" >&2
    echo "  Actual:   ${ACTUAL}" >&2
    exit 1
fi

mkdir -p "$INSTALL_DIR"
tar -xzf "${TMP_DIR}/${ARCHIVE}" -C "$TMP_DIR"
mv "${TMP_DIR}/refman" "${INSTALL_DIR}/refman"
chmod +x "${INSTALL_DIR}/refman"

echo "Installed refman to ${INSTALL_DIR}/refman"
case ":${PATH}:" in
    *":${INSTALL_DIR}:"*) ;;
    *)
        echo ""
        echo "Add ${INSTALL_DIR} to your PATH:"
        echo "  export PATH=\"${INSTALL_DIR}:\$PATH\""
        ;;
esac
