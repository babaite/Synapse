#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

VERSION="${1:-}"
if [[ -z "$VERSION" ]]; then
  echo "Usage: ./release.sh <version>"
  exit 1
fi
if [[ ! "$VERSION" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]]; then
  echo "Invalid version: $VERSION"
  exit 1
fi

printf '%s\n' "$VERSION" > VERSION
mkdir -p dist
ZIP="dist/Synapse-${VERSION}.zip"
rm -f "$ZIP"

ITEMS=(index.html server.py requirements.txt start-server.sh README.md VERSION assets docs scripts .github)
if [[ -d fallback ]]; then
  ITEMS+=(fallback)
fi
zip -qr "$ZIP" "${ITEMS[@]}" -x '*.DS_Store'
echo "Released: $ZIP"
