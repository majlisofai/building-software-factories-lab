#!/usr/bin/env bash
# Generic smoke test for a course lab stack.
#
# Usage: smoke-test.sh [stack-dir]
#   stack-dir  directory holding docker-compose.yml and smoke-checks.txt (default: current directory)
#
# smoke-checks.txt: one check per line, "<name> :: <shell command>".
# Blank lines and lines starting with # are ignored. A check passes when its command exits 0.
# Exits non-zero if the stack fails to start or any check fails.
set -uo pipefail

STACK_DIR="${1:-.}"
cd "$STACK_DIR" || { echo "Stack directory not found: $STACK_DIR"; exit 1; }

CHECKS_FILE="smoke-checks.txt"
[ -f docker-compose.yml ] || [ -f compose.yaml ] || { echo "No compose file in $(pwd)"; exit 1; }
[ -f "$CHECKS_FILE" ] || { echo "No $CHECKS_FILE in $(pwd)"; exit 1; }

PASS=0; FAIL=0
check() {
  local name="$1" cmd="$2"
  if bash -c "$cmd" >/dev/null 2>&1; then
    echo "  [ OK ] $name"; PASS=$((PASS+1))
  else
    echo "  [FAIL] $name"; FAIL=$((FAIL+1))
  fi
}

echo "Starting stack in $(pwd) (waits for health checks)..."
docker compose up -d --wait || { echo "docker compose up failed"; exit 1; }

echo "Checking services:"
while IFS= read -r line || [ -n "$line" ]; do
  [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
  if [[ "$line" != *" :: "* ]]; then
    echo "  [FAIL] malformed line (expected '<name> :: <command>'): $line"; FAIL=$((FAIL+1)); continue
  fi
  check "${line%% :: *}" "${line#* :: }"
done < "$CHECKS_FILE"

echo
echo "Passed: $PASS   Failed: $FAIL"
if [ "$FAIL" -gt 0 ]; then
  echo "Inspect with: docker compose ps   and   docker compose logs <service>"
  exit 1
fi
echo "Stack is ready."
