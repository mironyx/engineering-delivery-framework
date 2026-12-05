# 0043. Draft-PR-First Mode for the Intent Check

**Date:** 2026-12-05
**Status:** Proposed
**Deciders:** LS / Claude

## Context

`/feature-core` opens the pull request at Step 8, after implementation. Tools that
review a change's *intent* before the code is written — FCS's V46 intent check is
the concrete case — cannot run at the right time: FCS runs once, automatically,
when a pull request is opened as a draft, and reads the intent documents then.

Because EDF opens the PR only after implementation:

- the automatic draft-open run never happens for EDF-built features;
- the `[check intent]` marker route works, but only after the code exists, which
  defeats the purpose of catching vague or conflicting intent before implementation.

## Decision

An optional **draft-PR-first mode** in `/feature-core`, off by default:

1. **Early draft PR.** Step 2 (new) opens a draft PR before Step 3 reads the design
   — an empty commit makes the branch pushable, the body carries only `Closes #N`
   (or `Jira: KEY`) and the design reference, and never `[skip-prcc]` or
   `[skip claims]`, which would suppress the run. The PR is opened by the user's
   identity (`gh`), satisfying FCS's bot/non-member skip rules.
2. **Never wait.** The comment is read at two checkpoints, never polled:
   - **Early look, non-blocking,** after Step 3c: read the comment if present.
     Flagged claims that change *what* gets built are fixed in the issue or LLD
     before Step 3e. A document fix offers a re-run — an empty commit whose head
     message carries `[check intent]` (configurable).
   - **Gate, blocking,** before Step 10's `gh pr ready`: the comment must have been
     read; each flagged claim is addressed or recorded in the session log and PR
     body with the reason it stands. No comment by then → say so in the PR body.
3. **Reuse the same PR.** Step 8 updates the Step 2 draft's title/body
   (`create-feature-pr.sh --reuse`) instead of creating a second PR. The
   ready-for-review automation still fires only at Step 10's `gh pr ready`.

Config lives in `kb/conventions.md`, the same surface as `e2e-dir`:

| Key | Meaning |
|---|---|
| `draft-pr-first` | `true` enables the mode |
| `intent-comment-marker` | substring identifying the intent comment among PR comments |
| `intent-rerun-marker` | head-commit-message marker that re-runs the check (default `[check intent]`) |

`bin/draft-pr.sh open | read | rerun` implements the mode; all three are no-ops
(exit 0) when `draft-pr-first` is not `true`, so the pipeline is byte-for-byte
unchanged for every project that has not opted in.

## Consequences

- A project that enables the mode pushes one empty commit and opens one draft PR
  per feature before any code exists. Nothing waits on the intent check.
- Trade accepted: not waiting can mean rework when a flagged claim changes the
  design after code was written. Most findings are wording or vagueness (doc-only
  fixes), so the early look catches the costly ones without slowing every run.
- The gate is prose, not a script verdict: it cannot judge whether a claim was
  *really* addressed, only that the agent read the comment and recorded a decision
  — the same floor-vs-ceiling stance ADR-0042 takes for the spec checklist.
- Projects without an intent check (including this repo) are unaffected; the mode
  is a no-op unless `draft-pr-first: true` is set.
