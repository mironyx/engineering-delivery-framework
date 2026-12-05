#!/usr/bin/env bash
# Draft-PR-first mode for feature-core: open an early draft pull request so an
# intent check (e.g. FCS V46) can run before implementation, read the comment it
# posts, and re-trigger it after the documents are fixed.
#
# Usage:
#   draft-pr.sh open  --issue <ref> --title "<title>" [--design-ref "<ref>"]
#   draft-pr.sh read  [--pr <number>]
#   draft-pr.sh rerun
#
# Config, read from kb/conventions.md (all off by default — a missing or non-`true`
# value disables the mode, so current behaviour is unchanged):
#   draft-pr-first        — `true` enables the mode
#   intent-comment-marker — substring identifying the intent comment among PR
#                           comments (e.g. `fcs-intent-check`). Must not contain a
#                           double quote.
#   intent-rerun-marker   — marker the intent check looks for in a head commit
#                           message to run again (default `[check intent]`)
#
# `open`, `read` and `rerun` are no-ops (exit 0) when the mode is off, so the skill
# can call them unconditionally. `open` is idempotent: an existing open PR for the
# current branch is reused, never duplicated.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

conv() {
    [ -f kb/conventions.md ] || return 0
    grep "^| *$1 *|" kb/conventions.md | head -n 1 \
        | sed -n "s/^| *$1 *| *\(.*\) *|$/\1/p" \
        | sed 's/<!--.*-->//g; s/`//g; s/^ *//; s/ *$//' || true
}

mode_on() {
    [ "$(conv draft-pr-first)" = "true" ]
}

current_pr_url() {
    local branch
    branch="$(git branch --show-current)"
    gh pr list --head "$branch" --state open --json url -q '.[0].url' 2>/dev/null || true
}

usage() {
    echo "usage: draft-pr.sh open --issue <ref> --title <title> [--design-ref <ref>] | read [--pr <n>] | rerun" >&2
}

open_pr() {
    local issue="" title="" design_ref=""
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --issue)      issue="$2";      shift 2 ;;
            --title)      title="$2";      shift 2 ;;
            --design-ref) design_ref="$2"; shift 2 ;;
            *) echo "Unknown option: $1" >&2; exit 1 ;;
        esac
    done
    if [[ -z "$issue" ]]; then echo "Missing required argument: --issue" >&2; exit 1; fi
    if [[ -z "$title" ]]; then echo "Missing required argument: --title" >&2; exit 1; fi

    if ! mode_on; then
        echo "draft-pr: off"
        return 0
    fi

    local existing
    existing="$(current_pr_url)"
    if [[ -n "$existing" ]]; then
        echo "draft-pr: exists $existing"
        return 0
    fi

    # One empty commit makes the branch pushable so the draft PR can open before any
    # code exists. The message deliberately carries no [skip-prcc] / [skip claims]
    # and no re-run marker — either would stop the intent check from firing.
    if ! git commit --allow-empty -q -m "draft: open pull request for intent check"; then
        echo "draft-pr: error — could not create the empty commit" >&2
        return 0
    fi
    if ! git push -q -u origin HEAD; then
        echo "draft-pr: error — could not push the empty commit" >&2
        return 0
    fi

    local ref_line body url
    ref_line="$("${PLUGIN_ROOT}/hooks/run-python.sh" "${PLUGIN_ROOT}/bin/feature-id.py" reference-lines "$issue")" || {
        echo "draft-pr: error — could not resolve the issue reference line" >&2
        return 0
    }
    body="## Issue
${ref_line}

## Design reference
${design_ref:-see linked issue}"

    if url="$(gh pr create --draft --title "$title" --body "$body" 2>/dev/null)"; then
        echo "draft-pr: opened $url"
    else
        echo "draft-pr: error — could not open the draft PR; continuing without the intent check" >&2
    fi
}

read_comment() {
    local pr=""
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --pr) pr="$2"; shift 2 ;;
            *) echo "Unknown option: $1" >&2; exit 1 ;;
        esac
    done

    if ! mode_on; then
        echo "intent: off"
        return 0
    fi

    local marker
    marker="$(conv intent-comment-marker)"
    if [[ -z "$marker" ]]; then
        echo "intent: no-marker"
        return 0
    fi

    local pr_num="$pr"
    if [[ -z "$pr_num" ]]; then
        pr_num="$(current_pr_url | grep -o '[0-9]*$')"
    fi
    if [[ -z "$pr_num" ]]; then
        echo "intent: none"
        return 0
    fi

    local comment
    # The intent comment is the one issue comment whose body carries the marker.
    # `contains` does a literal substring match — the marker must be quote-free.
    comment="$(gh api "repos/{owner}/{repo}/issues/${pr_num}/comments" \
        -q ".[] | select(.body | contains(\"${marker}\")) | .body" 2>/dev/null)" || true
    if [[ -n "$comment" ]]; then
        echo "intent: present"
        printf '%s\n' "$comment"
    else
        echo "intent: none"
    fi
}

rerun() {
    if ! mode_on; then
        echo "intent: off"
        return 0
    fi

    local marker
    marker="$(conv intent-rerun-marker)"
    marker="${marker:-[check intent]}"

    # The re-run is an empty commit whose head message carries the marker — the
    # documents were fixed, not the code, so there is nothing to push but the marker.
    if ! git commit --allow-empty -q -m "chore: ${marker}"; then
        echo "intent: error — could not create the re-run commit" >&2
        return 0
    fi
    if ! git push -q; then
        echo "intent: error — could not push the re-run commit" >&2
        return 0
    fi
    echo "intent: rerun requested (${marker})"
}

case "${1:-}" in
    open)  shift; open_pr "$@" ;;
    read)  shift; read_comment "$@" ;;
    rerun) shift; rerun "$@" ;;
    *) usage; exit 1 ;;
esac
