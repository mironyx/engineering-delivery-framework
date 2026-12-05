#!/usr/bin/env bash
# Create a feature PR with cost tracking and session ID embedding.
#
# Usage:
#   ${CLAUDE_PLUGIN_ROOT}/bin/create-feature-pr.sh \
#     --issue <number> [--issue <number> ...] \
#     --title "<short title>" \
#     --summary "<1-3 bullet points>" \
#     --design-ref "<path to design doc section>" \
#     --tests-added <N> \
#     --tests-total "<N (M test files)>" \
#     [--dry-run] [--reuse <pr-number>]
#
# --issue may repeat: a PR fixing several issues gets one `Closes #N` (GitHub) or `Jira: KEY` line per issue.
# The first issue is the primary one — it names the feature ID for cost tracking.
# --dry-run prints the PR body and exits without calling gh.
# --reuse updates an existing draft PR's title and body instead of creating a new one
# (draft-pr-first mode: feature-core opened the PR before Step 3 and reuses it at Step 8).
#
# The PR is created as a draft: review fixes follow, and a draft keeps ready-for-review
# automation (PR assessment bots) from running before the code settles. /feature-core
# marks it ready once review and CI are resolved.
#
# Output:
#   Prints the PR URL on success, exits non-zero on error. Warns on stderr when
#   main's latest CI run is not green (a red main fails every PR built on it).
set -euo pipefail

# Derive plugin root from the script location. CLAUDE_PLUGIN_ROOT is only resolved
# by Claude Code in hooks.json and skill markdown — it is not exported into the
# Bash environment of tool-invoked commands, so the script cannot rely on it.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# --- Parse arguments ---
ISSUES=()
DRY_RUN=0
REUSE=""
TITLE=""
SUMMARY=""
DESIGN_REF=""
TESTS_ADDED=""
TESTS_TOTAL=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --issue)       ISSUES+=("$2");   shift 2 ;;
    --dry-run)     DRY_RUN=1;        shift ;;
    --reuse)       REUSE="$2";       shift 2 ;;
    --title)       TITLE="$2";       shift 2 ;;
    --summary)     SUMMARY="$2";     shift 2 ;;
    --design-ref)  DESIGN_REF="$2";  shift 2 ;;
    --tests-added) TESTS_ADDED="$2"; shift 2 ;;
    --tests-total) TESTS_TOTAL="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

# --- Validate required arguments ---
if [[ ${#ISSUES[@]} -eq 0 ]]; then
  echo "Missing required argument: --issue" >&2
  exit 1
fi
ISSUE="${ISSUES[0]}"

for var in TITLE SUMMARY TESTS_ADDED TESTS_TOTAL; do
  if [[ -z "${!var}" ]]; then
    echo "Missing required argument: --$(echo "$var" | tr '[:upper:]' '[:lower:]' | tr '_' '-')" >&2
    exit 1
  fi
done

DESIGN_REF="${DESIGN_REF:-N/A}"

# --- Derive feature ID and issue lines (aborts before any PR on invalid config/ref) ---
FEATURE_ID=$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/feature-id.py" id "$ISSUE") || exit 1
ISSUE_LINES=$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/feature-id.py" reference-lines "${ISSUES[@]}") || exit 1

# --- Create PR with placeholder Usage section ---
PR_BODY="$(cat <<EOF
## Summary
${SUMMARY}

## Issue
${ISSUE_LINES}

## Design reference
${DESIGN_REF}

## Test plan
- [ ] All tests pass
- [ ] Type check clean
- [ ] Lint clean

## Verification
- **Tests added:** ${TESTS_ADDED}
- **Total tests:** ${TESTS_TOTAL}

## Usage
- **Cost:** TBD
- **Tokens:** TBD
- **Time to PR:** TBD

<!-- claude-session-id: TBD -->
EOF
)"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "$PR_BODY"
  exit 0
fi

# --- Warn when main is red (best-effort, never blocks) ---
MAIN_STATUS=$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/ci-status.py" --branch main 2>/dev/null | head -n 1) || true
case "$MAIN_STATUS" in
  "ci: fail"*) echo "WARNING: main is not green — $MAIN_STATUS. This PR's CI will inherit the failure." >&2 ;;
esac

if [[ -n "$REUSE" ]]; then
  gh pr edit "$REUSE" --title "$TITLE" --body "$PR_BODY" > /dev/null
  PR_NUMBER="$REUSE"
  PR_URL=$(gh pr view "$REUSE" --json url -q '.url')
else
  PR_URL=$(gh pr create --draft --title "$TITLE" --base main --body "$PR_BODY")
  PR_NUMBER=$(echo "$PR_URL" | grep -o '[0-9]*$')
fi

# --- Cost tracking (best-effort) ---
COST_OUTPUT=$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/query-feature-cost.py" \
  "$FEATURE_ID" --issue "$ISSUE" --pr "$PR_NUMBER" --stage pr 2>/dev/null) || true

COST_LINE=$(echo "$COST_OUTPUT" | grep '^\- \*\*Cost:' || echo "- **Cost:** unavailable")
TOKEN_LINE=$(echo "$COST_OUTPUT" | grep '^\- \*\*Tokens:' || echo "- **Tokens:** unavailable")
TIME_LINE=$(echo "$COST_OUTPUT" | grep '^\- \*\*Time to PR:' || echo "- **Time to PR:** unavailable")

# --- Resolve session ID (best-effort) ---
# Prefer CLAUDE_CODE_SESSION_ID env var; fall back to legacy get-session-id.py
SESSION_ID="${CLAUDE_CODE_SESSION_ID:-$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/get-session-id.py" 2>/dev/null)}"
SESSION_ID="${SESSION_ID:-unknown}"

# --- Patch the PR body with actual cost figures ---
CURRENT_BODY=$(gh pr view "$PR_NUMBER" --json body -q '.body')
UPDATED_BODY=$(echo "$CURRENT_BODY" | "${PLUGIN_ROOT}/hooks/run-python.sh" -c "
import sys
cost_line = '''$COST_LINE'''
token_line = '''$TOKEN_LINE'''
time_line = '''$TIME_LINE'''
session_id = '''$SESSION_ID'''
body = sys.stdin.read()
body = body.replace('- **Cost:** TBD', cost_line)
body = body.replace('- **Tokens:** TBD', token_line)
body = body.replace('- **Time to PR:** TBD', time_line)
body = body.replace('<!-- claude-session-id: TBD -->', f'<!-- claude-session-id: {session_id} -->')
print(body, end='')
")

gh api "repos/{owner}/{repo}/pulls/$PR_NUMBER" --method PATCH -f body="$UPDATED_BODY" > /dev/null

echo "$PR_URL"
