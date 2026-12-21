# 0044. Fidelity Ledger Gate at Step 10

**Date:** 2026-12-20
**Status:** Proposed
**Deciders:** LS / Claude

## Context

The draft-PR-first mode (ADR-0043) reads FCS's intent check before code is
written. FCS also produces a *fidelity ledger* once the PR is ready — comparing
the claims in the recorded intent against the delivered code. It reports two
directions in one PR comment:

- the **forward** ledger: claims not fully realised, with a triage reason
  (*Not implemented* / *Implemented differently* / *Can't tell*);
- the **reverse** ledger under *Unrequested behaviour*: what the code does that
  no claim asks for.

Without a harness step, the ledger is a comment nobody opens: `/feature-core`
finishes at `gh pr ready`, the comment arrives afterwards, and nothing reads it.

## Decision

An optional **fidelity ledger gate** at Step 10 of `/feature-core`, off by default
via `kb/conventions.md`:

| Key | Meaning |
|---|---|
| `fidelity-comment-marker` | substring identifying the fidelity ledger comment among PR comments (e.g. `fcs-fidelity-ledger`). Absent or blank — gate off |

1. **Two checkpoints.** FCS only assesses non-draft PRs (`pr.draft` returns early),
   and the ready event starts the assessment — so the first read is after `gh pr ready`
   (Step 10). FCS is slow (the forward ledger is an LLM extraction and assessment; the
   reverse ledger adds several reviewer passes after the comment is already posted), so
   the ledger is often `pending` at Step 10. Step 10 then records `pending` in the PR
   body and finishes; `/feature-end` reads it again before merging (Step 3.8), when it
   has usually completed, and triages it there. Still `pending` at merge time is
   recorded in the session log and does not block the merge — the ledger is advisory.
2. **Matches the comment to the head commit.** FCS edits one comment in place on
   each later push (`Assessed against \`<sha>\``). `bin/fidelity-ledger.py --pr N
   --wait 9` classifies it as `ready` / `pending` (a comment assessed against an
   earlier commit, or the reverse ledger still running) / `none` (no comment yet)
   / `off` / `unknown` (a failed `gh` query), and prints the body when ready.
   `--wait` polls like `ci-status.py` while the verdict is `pending` or `none`;
   `unknown` is not retried. A status line with no commit id (`no_code_change`,
   `no_intent`, `extraction_timed_out`) carries no verdicts to triage and is
   accepted as ready.
3. **Every row is triaged, not obeyed.** A claim not fully realised is fixed in
   code, or the source document is corrected, or the difference is recorded under
   `## Design deviations` and in the session log. An unrequested behaviour row is
   removed, or kept and added to the LLD / deviations, or dismissed as a ledger
   miss with a reason. The ledger is LLM-judged evidence; the point is that every
   row is seen.
4. **Push and re-read, capped at two rounds.** A triage fix is committed and
   pushed after the PR is ready — that push re-runs CI and replaces the ledger for
   the new head. Anything still open after the second re-read is recorded in the
   session log and the report. A docs-only commit after a clean ledger carries
   `[skip claims]` in its commit message so FCS keeps the current ledger.

## Consequences

- A project that enables the key adds one wait (up to 9 min, usually less) and
  possibly one or two extra CI runs per feature, in exchange for checking that
  the delivered code matches the intent and that nothing extra went unnoticed.
- Projects without `fidelity-comment-marker` are unaffected: the script prints
  `ledger: off` and the step is a no-op.
- The gate is advisory, like FCS itself: `none` / `pending` are recorded in the
  PR body, not treated as failures.
