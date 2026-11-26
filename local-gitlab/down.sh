#!/usr/bin/env bash
# Stop local GitLab. `down.sh --purge` also deletes all GitLab/runner data and .adlc/local-gitlab.env.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
COMPOSE_FILE="$ROOT/local-gitlab/compose.yml"

case "${1:-}" in
  "")
    docker compose -f "$COMPOSE_FILE" down
    ;;
  --purge)
    docker compose -f "$COMPOSE_FILE" down --volumes
    rm -f "$ROOT/.adlc/local-gitlab.env"
    echo "Removed volumes and .adlc/local-gitlab.env"
    ;;
  *)
    echo "usage: $0 [--purge]" >&2
    exit 2
    ;;
esac
