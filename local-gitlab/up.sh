#!/usr/bin/env bash
# Start local GitLab CE + runner and wait until GitLab answers (timeout 15 minutes).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
COMPOSE_FILE="$ROOT/local-gitlab/compose.yml"
URL=http://localhost:8929
TIMEOUT=${GITLAB_UP_TIMEOUT:-900}
INTERVAL=10

if ! docker info >/dev/null 2>&1; then
  echo "Docker daemon not reachable: start Docker Desktop (>= 8 GB memory) and retry." >&2
  exit 1
fi

docker compose -f "$COMPOSE_FILE" up -d

http_code() { curl -s -o /dev/null -m 5 -w '%{http_code}' "$1" || true; }

echo "Waiting for GitLab at $URL (first boot takes several minutes, timeout ${TIMEOUT}s)"
start=$(date +%s)
while :; do
  ready=$(http_code "$URL/-/readiness?all=1")
  signin=$(http_code "$URL/users/sign_in")
  # readiness 404 = caller not in monitoring_whitelist; then the sign-in page decides.
  if [[ $ready == 200 || ($ready == 404 && $signin == 200) ]]; then
    echo "GitLab is ready: $URL (user root)"
    exit 0
  fi
  elapsed=$(( $(date +%s) - start ))
  if (( elapsed >= TIMEOUT )); then
    echo "Timed out after ${elapsed}s (readiness=$ready sign_in=$signin)." >&2
    echo "Inspect: docker compose -f $COMPOSE_FILE logs --tail 100 gitlab" >&2
    exit 1
  fi
  echo "  ${elapsed}s: readiness=$ready sign_in=$signin"
  sleep "$INTERVAL"
done
