# 0042. Spec Traceability Checklist

**Date:** 2026-12-02
**Status:** Proposed
**Deciders:** LS / Claude

## Context

A feature shipped with two specification misses that every gate passed:

1. The LLD said "parse claims and documents with the §4 schemas on write". The
   implementation called a no-op serializer. The TypeScript types compiled, so
   typecheck, lint, and every test passed.
2. An acceptance criterion named `trigger`, `head`, `times`, `tokens` and
   `outcome`. The LLD's type carried only two of them; the implementation copied
   the type. The tests read the database row after each write, proving the RPCs
   store the columns — they never checked what the repository returned.

The process had five checks and none of them compared the spec's words against
the code:

- `edf:test-author` writes tests from its own reading of the spec. It flagged a
  gap here ("does a bad payload throw or return false?"), but a report that is
  read is not a gap that is answered.
- `edf:feature-evaluator` and `edf:pr-review` measure against the LLD. A field
  the LLD's own types omit is invisible to both.
- Typecheck and lint do not read the LLD.
- Step 4dF's self-check compared the tests against the test-author's property
  list — which was derived from the same LLD. Circular.
- Step 3b's four design-challenge questions were prose with nothing behind them,
  and the run skipped them.

Every miss had a rule that mentioned it. None had an artefact that made skipping
visible.

## Decision

### Step 3e: a checklist built before code, gated before the first commit

`/feature-core` Step 3e writes a `## Spec checklist` section into the session log
before any code exists:

- the four Step 3b design-challenge answers, in writing;
- a traceability table with **one row per verb and per field** named in the
  issue's acceptance criteria and the LLD's contract section, each with a blank
  `Done at` cell.

Step 4dF (Full) or Step 4L (Light) fills the cells against the real diff. A gate
runs before the first commit:

```
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/check-spec-checklist.py --issue <N>
```

### The gate judges that a decision exists, never that it matches the LLD

A `Done at` cell passes in exactly four forms:

| Cell | Meaning |
|---|---|
| `src/foo.ts:42` | Implemented as specified |
| `reuse: <helper>` | Implemented by the existing helper named — not new code |
| `deviation: <reason>` | Deliberately built differently; the reason points at the `## Design deviations` entry |
| `dropped: <reason>` | Consciously not done; the reason points at a Concerns & Deferred Items bullet |

A deliberate deviation is therefore a **filled** cell, not a failure. This is what
makes the checklist compatible with Step 3b's licence to deviate: the gate cannot
tell a considered deviation from an oversight, and must not try. What it catches
is the empty cell — the sentence nobody decided about.

The one exception: `dropped:` on a row sourced from an acceptance criterion is
refused. An AC is the contract, and Step 3b already routes dropping one to the
user rather than to a session-log bullet.

### Both tracks, and the Light-track log moves earlier

ADR-0037 exempted the Light track from writing a session log early; `/feature-end`
wrote it in one shot. The checklist needs a file that exists before the commit on
both tracks, so `/feature-core` Step 3d now creates the session log on both:

- **Light:** approach rationale + spec checklist. No `## Cost checkpoints` section,
  no checkpoint rows — the Light track stays a single inline pass with no
  sub-agents.
- **Full:** unchanged from ADR-0037.

`/feature-end` Step 2.1 (write a full log in one pass) now fires only on crash
recovery, where feature-core never reached Step 3d.

### Checkpoint gates tightened

`bin/check-checkpoints.py` requires `4dF` as well as `4bF` and `6b`, so the
self-check pass that was skipped here can no longer be skipped silently.

## Consequences

- Two small files are written before the first line of code on every feature. The
  cost is a table of the spec's own words; the benefit is that no sentence of the
  specification can go untranscribed without an explicit decision.
- A deviation now has to be named at Step 3e rather than discovered by a reviewer,
  which is also what makes it legible to `edf:feature-evaluator` and
  `edf:pr-review` — they compare against the LLD and would otherwise see only an
  unexplained difference.
- The gate is mechanical and cannot judge quality: a checklist filled with
  `deviation: n/a` or a `file:line` pointing at new code that duplicates an existing helper
  passes. It raises the floor (every spec item has a decision, and a data-touching item must
  name the helper it reuses or justify new code) without raising the ceiling; a reviewer
  still reads the reasons.
- The checklist does not remove the need for tests that assert returned values.
  Step 4dF and Step 4L say so explicitly for AC-sourced rows, but a test that
  checks storage where the criterion names a return value remains a test-author
  error this gate cannot see.

## Supersedes

ADR-0037 in part: the Light track is no longer exempt from creating the session
log at Step 3d. The rest of ADR-0037 — feature-ID filenames, incremental
checkpoints on the Full track, `/feature-end` appending rather than rewriting —
stands unchanged.
