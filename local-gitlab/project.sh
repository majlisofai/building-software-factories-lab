#!/usr/bin/env bash
# usage: [ADLC_PROJECT_NAME=nimbus-factory] local-gitlab/project.sh <path-to-git-checkout> [ref]
# Create (or reuse) root/$ADLC_PROJECT_NAME on local GitLab, set its CI/CD variables, force-push <ref>
# (default HEAD) to main plus all tags, and record ADLC_PROJECT in .adlc/local-gitlab.env.
# OPENROUTER_API_KEY is set by project-setup (masked and protected), not here.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE="$ROOT/.adlc/local-gitlab.env"
PROJECT_NAME=${ADLC_PROJECT_NAME:-nimbus-factory}
PROJECT_PATH=root/$PROJECT_NAME
PROJECT_ENC=root%2F$PROJECT_NAME
JOB_GITLAB_URL=http://gitlab:8929

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 <path-to-git-checkout> [ref]" >&2
  exit 2
fi
SRC=$1
REF=${2:-HEAD}
if ! git -C "$SRC" rev-parse --verify --quiet "$REF^{commit}" >/dev/null; then
  echo "$SRC is not a git checkout with ref $REF" >&2
  exit 1
fi

if [[ ! -f $ENV_FILE ]]; then
  echo "Missing ${ENV_FILE#"$ROOT"/}: run local-gitlab/token.sh first." >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
. "$ENV_FILE"
set +a
: "${ADLC_GITLAB_URL:?missing in $ENV_FILE}" "${ADLC_GITLAB_TOKEN:?missing in $ENV_FILE}"

BODY=$(mktemp)
trap 'rm -f "$BODY"' EXIT

# api METHOD PATH [curl args...]: prints the HTTP status; the response body is in $BODY.
api() {
  local method=$1 path=$2
  shift 2
  curl -sS -o "$BODY" -w '%{http_code}' -X "$method" \
    -H "PRIVATE-TOKEN: $ADLC_GITLAB_TOKEN" "$ADLC_GITLAB_URL/api/v4$path" "$@"
}
fail() { echo "$1 returned $2: $(cat "$BODY")" >&2; exit 1; }
json_field() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$BODY" "$1"; }

status=$(api GET "/projects/$PROJECT_ENC")
case $status in
  200) echo "Reusing project $PROJECT_PATH" ;;
  404)
    status=$(api POST /projects \
      --data-urlencode "name=$PROJECT_NAME" \
      --data-urlencode "path=$PROJECT_NAME" \
      --data-urlencode default_branch=main \
      --data-urlencode visibility=private \
      --data-urlencode initialize_with_readme=false)
    [[ $status == 201 ]] || fail "POST /projects" "$status"
    echo "Created project $PROJECT_PATH"
    ;;
  *) fail "GET /projects/$PROJECT_ENC" "$status" ;;
esac
PROJECT_ID=$(json_field id)

# set_var KEY VALUE: create the project variable when absent; an existing one is kept (FORCE=1 overwrites).
set_var() {
  local key=$1 value=$2 status
  local args=(--data-urlencode "value=$value" --data-urlencode masked=false
    --data-urlencode protected=false --data-urlencode raw=true)
  status=$(api GET "/projects/$PROJECT_ID/variables/$key")
  if [[ $status == 200 && -z ${FORCE:-} ]]; then
    echo "  CI/CD variable $key kept (exists; FORCE=1 overwrites)"
    return
  fi
  if [[ $status == 200 ]]; then
    status=$(api PUT "/projects/$PROJECT_ID/variables/$key" "${args[@]}")
  else
    status=$(api POST "/projects/$PROJECT_ID/variables" --data-urlencode "key=$key" "${args[@]}")
  fi
  [[ $status == 200 || $status == 201 ]] || fail "variable $key" "$status"
  echo "  CI/CD variable $key = $value"
}

# Variables first, so the pipeline triggered by the push already sees them. The factory's token and
# OPENROUTER_API_KEY are set by project-setup (masked, protected).
echo "Setting CI/CD variables"
set_var ADLC_GITLAB_URL "$JOB_GITLAB_URL"
set_var ADLC_AGENT "${ADLC_AGENT:-replay}"
set_var ADLC_IMAGE "${ADLC_IMAGE:-adlc-ci:local}"

# Allow re-running with new history: force pushes to the protected main branch.
allow_force_push() {
  api PATCH "/projects/$PROJECT_ID/protected_branches/main" --data-urlencode allow_force_push=true >/dev/null
}
allow_force_push

host=${ADLC_GITLAB_URL#*://}
scheme=${ADLC_GITLAB_URL%%://*}
remote="$scheme://oauth2:$ADLC_GITLAB_TOKEN@$host/$PROJECT_PATH.git"
echo "Pushing $REF to main and all tags"
# credential.helper= keeps the token out of the OS keychain.
# One push: a tags-only glob push fails when the checkout has no tags.
git -C "$SRC" -c credential.helper= push --force "$remote" "$REF:refs/heads/main" 'refs/tags/*:refs/tags/*'

# Real agent stages (specs, plan, build) can run longer than GitLab's default 1 h job timeout.
status=$(api PUT "/projects/$PROJECT_ID" --data-urlencode default_branch=main --data-urlencode build_timeout=14400)
[[ $status == 200 ]] || fail "PUT /projects/$PROJECT_ID" "$status"
allow_force_push

tmp=$(mktemp)
{ grep -v '^ADLC_PROJECT=' "$ENV_FILE" || true; echo "ADLC_PROJECT=$PROJECT_PATH"; } > "$tmp"
mv "$tmp" "$ENV_FILE"
chmod 600 "$ENV_FILE"

echo "Project: $ADLC_GITLAB_URL/$PROJECT_PATH"
echo "Pipelines: $ADLC_GITLAB_URL/$PROJECT_PATH/-/pipelines"
