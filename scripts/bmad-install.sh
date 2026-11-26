#!/usr/bin/env bash
# Install the pinned BMad Method skills (MIT, https://docs.bmad-method.org/) into this repo for
# Claude Code (.claude/skills/) and Codex and others (.agents/skills/), then run BMad setup
# non-interactively (writes _bmad/). The result is committed, so learners need no network for it.
# BMad is a trademark of BMad Code, LLC.
#
# Usage: scripts/bmad-install.sh            install or refresh at the pinned ref
#        BMAD_REF=<tag-or-sha> scripts/bmad-install.sh
set -euo pipefail
cd "$(dirname "$0")/.."

# Pinned: BMad main at 6.13.0-next. The v6.12.4 release tag predates the skills/<module>/ layout,
# Sofia (bmad-agent-po) and the ticket tree this course uses; see README "BMad version".
BMAD_REF="${BMAD_REF:-e435a22574fe55722841086e5566420178b98df3}"
REPO="bmad-code-org/BMAD-METHOD"

command -v npx >/dev/null || { echo "npx (Node.js) is required for the Skills CLI"; exit 1; }
command -v uv >/dev/null || { echo "uv is required for BMad setup (https://docs.astral.sh/uv/)"; exit 1; }

for module in core-tools method; do
  echo "== npx skills add $REPO/skills/$module#$BMAD_REF"
  npx --yes skills add "$REPO/skills/$module#$BMAD_REF" --skill '*' \
    --agent claude-code --agent codex --copy --yes
done

echo "== bmad setup (non-interactive: setup.py with no config questions pending)"
SKILL=.claude/skills/bmad
questions=$(uv run --no-cache "$SKILL/scripts/setup.py" --project-root . --skill "$SKILL" \
  --root .claude/skills --root .agents/skills --list-config-questions)
if [ "$questions" != "[]" ]; then
  echo "BMad setup has config questions; answer them with the bmad skill ('bmad setup'):"
  echo "$questions"
  exit 1
fi
uv run --no-cache "$SKILL/scripts/setup.py" --project-root . --skill "$SKILL" \
  --root .claude/skills --root .agents/skills >/dev/null
uv run --no-cache "$SKILL/scripts/setup.py" --project-root . --skill "$SKILL" \
  --root .claude/skills --root .agents/skills --status \
  | python3 -c 'import json, sys
for m in json.load(sys.stdin).get("modules", []):
    print("  {} {} ({})".format(m["module"], m["version"], m["scope"]))'
echo "BMad installed at $BMAD_REF. Commit .claude/skills .agents/skills _bmad skills-lock.json."
