#!/usr/bin/env bash
# Host smoke test: runs smoke-checks.txt with the same format and output as smoke-test.sh,
# without starting a Docker Compose stack (this course has no services).
# Usage: smoke-host.sh [repo-dir]
set -uo pipefail
cd "${1:-.}" || { echo "Directory not found: ${1:-.}"; exit 1; }
CHECKS_FILE="smoke-checks.txt"
[ -f "$CHECKS_FILE" ] || { echo "No $CHECKS_FILE in $(pwd)"; exit 1; }
PASS=0; FAIL=0
echo "Checking host in $(pwd):"
while IFS= read -r line || [ -n "$line" ]; do
  [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
  if [[ "$line" != *" :: "* ]]; then
    echo "  [FAIL] malformed line (expected '<name> :: <command>'): $line"; FAIL=$((FAIL+1)); continue
  fi
  name="${line%% :: *}"; cmd="${line#* :: }"
  if bash -c "$cmd" >/dev/null 2>&1; then echo "  [ OK ] $name"; PASS=$((PASS+1))
  else echo "  [FAIL] $name"; FAIL=$((FAIL+1)); fi
done < "$CHECKS_FILE"
echo
echo "Passed: $PASS   Failed: $FAIL"
[ "$FAIL" -gt 0 ] && { echo "Fix the failing checks (see README Troubleshooting)."; exit 1; }
echo "Host is ready."
