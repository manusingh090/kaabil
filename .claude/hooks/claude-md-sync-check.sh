#!/usr/bin/env bash
# SessionStart hook: warn when the team CLAUDE.md on origin/main is ahead of this checkout,
# and when the member has no personal CLAUDE.local.md yet. Never blocks: always exits 0.
# Output on stdout is added to Claude's context so Claude can relay it to the user.

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0

if [ ! -f CLAUDE.local.md ]; then
  echo "Kaabil: no personal CLAUDE.local.md found. Tell the user to run 'cp CLAUDE.local.md.example CLAUDE.local.md' and fill it in."
fi

# Offline or no remote: stay silent.
git fetch --quiet origin main 2>/dev/null || exit 0

pending=$(git log --oneline HEAD..origin/main -- CLAUDE.md 2>/dev/null)
if [ -n "$pending" ]; then
  count=$(printf '%s\n' "$pending" | wc -l | tr -d ' ')
  echo "Kaabil: the team CLAUDE.md on origin/main has ${count} newer commit(s) that this checkout does not have:"
  printf '%s\n' "$pending" | sed 's/^/  /'
  echo "Tell the user to run 'git pull' and restart Claude so the latest team instructions load, before making changes."
fi

exit 0
