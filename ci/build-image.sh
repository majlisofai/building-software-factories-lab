#!/usr/bin/env bash
# Build the factory CI image (default tag adlc-ci:local) from the repo root.
# usage: ci/build-image.sh [extra docker build args...]   e.g. --no-cache
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
docker build -t "${ADLC_IMAGE:-adlc-ci:local}" -f ci/Dockerfile "$@" .
