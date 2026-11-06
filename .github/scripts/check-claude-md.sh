#!/usr/bin/env bash
# Fails when a push/PR makes a structural change without touching CLAUDE.md.
# Escape hatch: put "[skip claude-md]" in a commit message in the range.
# Inputs (env): EVENT, PR_BASE, PUSH_BEFORE. Optional: BASE (overrides both, for local runs).
set -euo pipefail

if [ -n "${BASE:-}" ]; then
  base="$BASE"
elif [ "${EVENT:-}" = "pull_request" ]; then
  base="${PR_BASE:-}"
else
  base="${PUSH_BEFORE:-}"
fi

if [ -z "$base" ] || [ "$base" = "0000000000000000000000000000000000000000" ] || ! git cat-file -e "${base}^{commit}" 2>/dev/null; then
  echo "No earlier commit to compare against (first push or new branch); skipping."
  exit 0
fi

changed=$(git diff --name-only "$base" HEAD)

if printf '%s\n' "$changed" | grep -qx 'CLAUDE.md'; then
  echo "CLAUDE.md updated in this change. OK."
  exit 0
fi

if git log --format=%B "$base..HEAD" | grep -qF '[skip claude-md]'; then
  echo "[skip claude-md] found in a commit message; skipping."
  exit 0
fi

structural_re='^(infra/openapi\.yaml|infra/docker-compose\.yml|infra/\.env\.example|infra/supabase/migrations/|rules/SPEC\.md|server/pyproject\.toml|server/app/routers/__init__\.py|app/pubspec\.yaml|partner_web/pubspec\.yaml|packages/kaabil_core/pubspec\.yaml|\.github/workflows/|\.claude/settings\.json)'
hits=$(printf '%s\n' "$changed" | grep -E "$structural_re" || true)

# New or removed top-level folders also count as structural.
before_top=$(git ls-tree --name-only -d "$base" | sort)
after_top=$(git ls-tree --name-only -d HEAD | sort)
top_diff=$(comm -3 <(printf '%s\n' "$before_top") <(printf '%s\n' "$after_top") | tr -d '\t' || true)

if [ -z "$hits" ] && [ -z "$top_diff" ]; then
  echo "No structural changes. OK."
  exit 0
fi

echo "::error title=CLAUDE.md not updated::Structural change without a CLAUDE.md update. Update CLAUDE.md (and its Change log) in the same change, or add [skip claude-md] to the commit message if no update is needed."
[ -n "$hits" ] && printf 'Structural files changed:\n%s\n' "$hits"
[ -n "$top_diff" ] && printf 'Top-level folders added/removed:\n%s\n' "$top_diff"
exit 1
