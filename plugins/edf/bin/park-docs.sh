#!/usr/bin/env bash
# Keep wrap-up docs off the feature branch: park them before the merge, land them on
# the base branch after it.
#
# Why: pushing a docs-only commit to the PR branch cancels the CI run in flight
# (concurrency) and, where docs/** is paths-ignored, starts no replacement — so the
# head that merges is not the head CI verified.
#
# Usage:
#   park-docs.sh park <ref>     # stash uncommitted docs-dir and kb/ changes (incl. untracked)
#   park-docs.sh land <ref>     # on the up-to-date base branch: restore, commit all docs/ and kb/
#                               # changes (incl. post-merge manifest/kb edits), push
#
# The stash lives in the shared object store, so a stash parked in a /feature-team
# worktree can be landed from the main repo. Prints one line; exit 0 on success.
set -uo pipefail

MODE="${1:-}"
ISSUE="${2:-}"
ISSUE="${ISSUE#\#}"   # accept #12; refs are opaque: 12 (GitHub) or SCRUM-12 (Jira)
if [[ -z "$MODE" || -z "$ISSUE" ]] || ! [[ "$ISSUE" =~ ^([0-9]+|[A-Za-z][A-Za-z0-9]*-[0-9]+)$ ]]; then
  echo "Usage: park-docs.sh <park|land> <issue-ref>   (12, #12 or SCRUM-12)" >&2
  exit 2
fi
# GitHub numbers are written #12 in commit messages; Jira keys are used as they are.
if [[ "$ISSUE" =~ ^[0-9]+$ ]]; then ISSUE_LABEL="#${ISSUE}"; else ISSUE_LABEL="$ISSUE"; fi
TAG="edf-docs-${ISSUE}"
# Docs dir: $EDF_DOCS_DIR, then .env in the main checkout, then `docs` (see _edf_env.docs_dir).
MAIN_ROOT="$(dirname "$(git rev-parse --git-common-dir 2>/dev/null)")"
DOCS_DIR="${EDF_DOCS_DIR:-}"
if [[ -z "$DOCS_DIR" && -f "$MAIN_ROOT/.env" ]]; then
  DOCS_DIR="$(grep -E '^EDF_DOCS_DIR=' "$MAIN_ROOT/.env" | tail -1 | cut -d= -f2- | tr -d "\"'" | tr -d '\r')"
fi
DOCS_DIR="${DOCS_DIR:-docs}"
DOCS_DIR="${DOCS_DIR#/}"; DOCS_DIR="${DOCS_DIR%/}"
PATHS=("$DOCS_DIR" kb)

find_stash() {
  git stash list --format='%gd %s' | awk -v tag="$TAG" '$0 ~ (": " tag "$") {print $1; exit}'
}

case "$MODE" in
  park)
    cd "$(git rev-parse --show-toplevel)" || exit 1
    existing=()
    for p in "${PATHS[@]}"; do [[ -e "$p" ]] && existing+=("$p"); done
    if [[ ${#existing[@]} -eq 0 ]] || [[ -z "$(git status --porcelain -- "${existing[@]}")" ]]; then
      echo "park: nothing to park (no uncommitted changes under docs/ or kb/)"
      exit 0
    fi
    n=$(git status --porcelain -- "${existing[@]}" | wc -l | tr -d ' ')
    if ! git stash push --include-untracked -m "$TAG" -- "${existing[@]}" >/dev/null; then
      echo "park: FAILED — git stash push" >&2
      exit 1
    fi
    echo "park: parked $n path(s) as $TAG"
    ;;
  land)
    cd "$(git rev-parse --show-toplevel)" || exit 1
    # Parallel teammates land on the same base branch from one object store: serialise the
    # pop/commit/push so two lands never interleave. The lock lives in the shared .git dir.
    if command -v flock >/dev/null 2>&1; then
      LOCK_WAIT="${EDF_PARK_DOCS_LOCK_WAIT:-120}"
      exec 9>"$(git rev-parse --git-common-dir)/edf-park-docs.lock"
      if ! flock -w "$LOCK_WAIT" 9; then
        echo "land: FAILED — another park-docs land held the lock for ${LOCK_WAIT}s; re-run when it finishes" >&2
        exit 1
      fi
    else
      echo "land: warning — flock not installed; landing without the lock" >&2
    fi
    ref="$(find_stash)"
    if [[ -z "$ref" ]]; then
      echo "land: nothing parked for $ISSUE_LABEL ($TAG not found)"
      exit 0
    fi
    if ! git stash pop "$ref" >/dev/null; then
      echo "land: FAILED — stash $TAG did not apply cleanly; resolve the conflict, then commit docs by hand" >&2
      exit 1
    fi
    # Also picks up docs/kb edits made on the base branch after the merge (coverage manifest, kb/).
    for p in "${PATHS[@]}"; do [[ -e "$p" ]] && git add -A -- "$p"; done
    if git diff --cached --quiet; then
      echo "land: restored $TAG but nothing differs from $(git branch --show-current) — no commit"
      exit 0
    fi
    git commit -q -m "docs: session log and LLD sync ${ISSUE_LABEL} [skip-prcc]" || {
      echo "land: FAILED — commit (see the commit-msg hook output above)" >&2
      echo "land: docs are staged on $(git branch --show-current) — commit them by hand once the hook is satisfied" >&2
      exit 1
    }
    # One retry after a rebase: parallel teammates land on the same base branch.
    if ! git push -q 2>/dev/null && ! { git pull --rebase -q 2>/dev/null && git push -q 2>/dev/null; }; then
      echo "land: committed $(git rev-parse --short HEAD) but push was rejected (protected branch?) — push it via a docs PR" >&2
      exit 1
    fi
    echo "land: committed and pushed $(git rev-parse --short HEAD) on $(git branch --show-current)"
    ;;
  *)
    echo "Usage: park-docs.sh <park|land> <issue-number>" >&2
    exit 2
    ;;
esac
