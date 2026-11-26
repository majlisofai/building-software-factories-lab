#!/usr/bin/env bash
# Register the compose `runner` service as an instance runner (docker executor, image adlc-ci:local,
# jobs on network local-gitlab_default). Idempotent: skips when the runner config already has a runner.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
COMPOSE_FILE="$ROOT/local-gitlab/compose.yml"
ENV_FILE="$ROOT/.adlc/local-gitlab.env"
IMAGE=${ADLC_IMAGE:-adlc-ci:local}
NETWORK=local-gitlab_default
INTERNAL_URL=http://gitlab:8929
RUNNER_CONFIG=/etc/gitlab-runner/config.toml

compose() { docker compose -f "$COMPOSE_FILE" "$@"; }

if [[ ! -f $ENV_FILE ]]; then
  echo "Missing ${ENV_FILE#"$ROOT"/}: run local-gitlab/token.sh first." >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
. "$ENV_FILE"
set +a
: "${ADLC_GITLAB_URL:?missing in $ENV_FILE}" "${ADLC_GITLAB_TOKEN:?missing in $ENV_FILE}"

set_concurrent() {
  compose exec -T runner sed -i 's/^concurrent = .*/concurrent = 2/' "$RUNNER_CONFIG"
}

if compose exec -T runner grep -q '^\[\[runners\]\]' "$RUNNER_CONFIG" 2>/dev/null; then
  set_concurrent
  echo "Runner already registered (${RUNNER_CONFIG} has a [[runners]] entry); concurrent = 2."
  exit 0
fi

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Note: image $IMAGE not built yet; jobs fail until you run ci/build-image.sh." >&2
fi

body=$(mktemp)
trap 'rm -f "$body"' EXIT
status=$(curl -sS -o "$body" -w '%{http_code}' -X POST \
  -H "PRIVATE-TOKEN: $ADLC_GITLAB_TOKEN" \
  --data-urlencode runner_type=instance_type \
  --data-urlencode run_untagged=true \
  --data-urlencode "description=adlc-local-runner" \
  "$ADLC_GITLAB_URL/api/v4/user/runners")
if [[ $status != 201 ]]; then
  echo "POST /api/v4/user/runners returned $status: $(cat "$body")" >&2
  exit 1
fi
glrt=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])' < "$body")

compose exec -T runner gitlab-runner register --non-interactive \
  --url "$INTERNAL_URL" \
  --token "$glrt" \
  --name adlc-local-runner \
  --executor docker \
  --docker-image "$IMAGE" \
  --docker-pull-policy if-not-present \
  --docker-network-mode "$NETWORK" \
  --clone-url "$INTERNAL_URL"
set_concurrent
echo "Runner registered: executor docker, image $IMAGE, network $NETWORK, concurrent = 2."
