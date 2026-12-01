#!/usr/bin/env bash
# Build the factory Actions image locally (default tag adlc-ci:local).
# usage: ADLC_IMAGE=ghcr.io/owner/adlc-ci:dev ci/build-image.sh [docker build arguments]
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
docker build -t "${ADLC_IMAGE:-adlc-ci:local}" -f ci/Dockerfile "$@" .
