---
name: feature-core
description: Core implementation cycle: read design, TDD, verify, diagnostics, commit, PR, CI probe, review, report. Called by edf:feature and edf:feature-team skills after branch setup.
allowed-tools: Read, Write, Edit, MultiEdit, Bash, Glob, Grep, Agent, Skill, TodoWrite, WebFetch, WebSearch
---

# Feature Core — Implementation Cycle

Executes the implementation cycle from design reading through PR review. Called after:

- The feature branch is checked out and current
- The board item is set to In Progress
- The session has been tagged

**Usage:** `/feature-core <issue-number>` — not typically invoked directly; called by `/feature` and `/feature-team` skills.

## Critical rules

These override any conflicting instinct. Violations are the top cost drivers.

1. **Pass fully-resolved `bash ${CLAUDE_PLUGIN_ROOT}/starters/scripts/run-*.sh` commands to sub-agents.** `${CLAUDE_PLUGIN_ROOT}` is resolved by Claude Code in skill markdown. No `EDF_SCRIPTS` variable, no `.env` reading — the `bash` prefix avoids execute-bit issues.
2. **Never run tests without a file filter in Step 4.** Use `edf:test <test-file>`. The full
   suite runs once in Step 5 — nowhere else, **except** Step 4L's inline run (explicitly
   scoped to the target test file, not the suite) and `edf:feature-evaluator`'s Step 5
   (explicitly scoped to `test_files` plus its own new eval file, not the suite).
3. **Step 5 uses `edf:test` skill.** All verification runs through the skill — zero test
   output reaches the main context. This applies to single-file runs during the fix loop
   too. **Exception: Step 4L** runs its target test file directly via Bash — the Light track
   has no sub-agent involvement by design, and the output is small enough to stay compact
   in the main context.
4. **Pass pointers to sub-agents, not content.** File paths, issue numbers, LLD paths. Never paste diffs or file contents into agent prompts.
5. **Review agents run in-process, not out-of-process.** All review agents (`edf:feature-evaluator`, `edf:pr-review`, `edf:ci-probe`, `edf:lld-review`, `edf:hld-review`, `edf:requirements-review`) are spawned via `Agent({subagent_type: "edf:feature-evaluator"})` (substituting whichever review agent applies) — they run inside the calling session and return findings directly to the caller. `edf:pr-review` is a Skill, not a registered agent — invoke it with `Skill: edf:pr-review`, not `Agent(...)`. **Do not assume CWD is reliably shared with a spawned review agent** — sub-agent spawns do not reliably inherit the calling session's CWD (the same failure mode `edf:test` was fixed for); any review agent that runs its own verification commands must capture and pin its own CWD explicitly rather than relying on inheritance. Only `edf:feature-team` teammates should be out-of-process (separate git worktree, separate session). Do not launch review agents with worktree isolation or as external processes.
6. **Never invoke `/simplify`.** Only if the user explicitly asks.
7. **Do not move the board item to Done.** `/feature-end` handles that.
8. **Record concerns, deferred items, and deviations in the session log immediately** —
   the moment they are found, not saved for the Step 10 report or PR body. The PR body and
   Step 10 report are read once, at PR-creation time; the session log is what a reviewer or
   `/feature-end` reads later, potentially hours or days after the PR was opened. A concern
   that exists only in the PR body is invisible to anyone reading the session log before
   `/feature-end` appends its narrative sections — which may never happen, if the PR sits for
   review first. Every other call site that would otherwise restate this justification now
   says only "…(see Critical rules)" — the step-specific detail stays, the justification
   doesn't repeat.
   **Each bullet is at most 3 lines:** what was found, where (`file:line`, PR comment,
   issue), and what was decided. No re-derivation, no narrative — if the evidence is long,
   it belongs in the PR comment, issue or LLD, and the bullet links to it. Do not record
   script verdicts that already say "pre-existing" (audit, CI infra) — the checkpoint note
   carries them.

A [flowchart.md](flowchart.md) companion file visualises this pipeline. Update it when changing step order, adding/removing agent spawns, or modifying branching logic.

## Managing technical debt

For the TODO convention used throughout this pipeline (format, examples, when-to/not-to),
see [Managing technical debt](reference/tech-debt.md). All rules and examples in that file
are binding — it is a relocation, not a downgrade.

## Draft-PR-first mode (optional)

An optional mode that opens a draft PR *before* implementation so an intent check (e.g.
FCS V46) can run while the design is still cheap to fix. Off by default — every project
not listed below is unchanged.

Per-project settings live in `kb/conventions.md`:

| Key | Meaning |
|---|---|
| `draft-pr-first` | `true` enables the mode |
| `intent-comment-marker` | substring identifying the intent comment among PR comments (e.g. `fcs-intent-check`) |
| `intent-rerun-marker` | head-commit-message marker that re-runs the check (default `[check intent]`) |

The mode changes four places in this pipeline: Step 2 (open the draft PR), the early
look + re-run after Step 3c, Step 8 (reuse the PR), and the Step 10 gate before marking
ready. With the mode off, all four are no-ops.

## Fidelity ledger gate (optional)

FCS posts a fidelity ledger on a ready PR and edits the same comment on each later
push. It compares the recorded intent with the code in both directions: the **forward**
ledger lists every claim not fully realised (with a triage reason), and the **reverse**
ledger under *Unrequested behaviour* lists what the code does that no claim asks for.

| Key | Meaning |
|---|---|
| `fidelity-comment-marker` | substring identifying the ledger comment among PR comments (e.g. `fcs-fidelity-ledger`). Absent or blank — gate off |

The gate runs at Step 10 after `gh pr ready` — the ready event is what triggers FCS — and
is checked again in `/feature-end` (Step 3.8) before the merge. FCS runs take minutes, so
the ledger is often not ready at Step 10; it usually is by merge time. With the key unset
both checks are no-ops.

## Steps — Shared preamble

Execute sequentially. Do not skip steps. Do not ask for confirmation — only pause on blockers.

### Step 2: Open the early draft PR (only when draft-pr-first is on)

Opens a draft PR **before any code exists** so the intent check can run. With the setting
off (the default), this step is a no-op.

1. Read the issue to get its title and design reference:
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <ref>
   ```
   Step 3 re-reads the issue for the full design context — here you need only the title
   and the design-reference path from the body.
2. Open the draft PR:
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/bin/draft-pr.sh open \
     --issue <ref> \
     --title "<issue title>" \
     --design-ref "<design doc path from the issue body>"
   ```

Read the first word of the output:

- `draft-pr: off` — the project has not enabled the mode; skip the intent-check
  checkpoints in Steps 3c and 10.
- `draft-pr: opened <url>` / `draft-pr: exists <url>` — note the PR number; Step 8 reuses
  it and Step 10 gates on its comment.
- `draft-pr: error …` — opening failed; continue, and record in the Step 8 PR body that
  no intent comment is expected.

The body carries only `Closes #N` (or `Jira: KEY`) and the design reference — never
`[skip-prcc]` or `[skip claims]`, which would suppress the run. **Do not wait** for the
comment here: the check runs after the webhook is answered.

### Step 3: Read design context

1. Read the issue: `bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <issue-ref>` (JSON with `title`, `body`, `labels`, `status`, `parent`, `children`).
2. **Epic guard:** Check the issue labels. If the issue has the `epic` label, stop: "Issue <ref> is an epic, not a task. Use `/feature epic <ref>` to pick a task within it."
3. Read all files referenced in the issue body (design docs, LLDs, type files, related source).
   **Path resolution:** Issue body paths are repo-root-relative (e.g. `docs/design/v1/lld-foo.md`).
   Resolve them to absolute before passing to sub-agents — sub-agents may not share your CWD.
   ```bash
   REPO_ROOT=$(git rev-parse --show-toplevel)
   # Then read/use: $REPO_ROOT/docs/design/v1/lld-foo.md
   ```
4. Read any existing source files in the target directory.
5. Understand the contract: inputs, outputs, types, error cases.

### Step 3a: Verify external surfaces

Read the `## External Surfaces` table at the top of Part B of the LLD. **The pinned version
is binding** — implement against the version or dated revision in the table, not the one you
recall as current.

| Row state | Action before writing code |
|-----------|---------------------------|
| `New to repo: Yes` | Delegate to a sub-agent to fetch the Doc URL. Mandatory — no in-repo precedent to imitate, so the alternative is writing it from training recall. |
| `Verified: Unverified` | Delegate to a sub-agent to fetch the Doc URL, or web-search the pinned version's docs if no URL is given. |
| Otherwise | No research — grep for the existing in-repo usage and match it. The common case. |

**No table** (LLD predates the convention, or there is no LLD): identify the surfaces this
change codes against, grep for prior use, and research docs for any with none. Note the gap
under `## Design deviations` so `/lld-sync` backfills the table.

**How to research a surface (delegated sub-agent):**

For each surface that needs research, spawn a lightweight sub-agent — do not call
`WebFetch`/`WebSearch` directly. The sub-agent fetches the docs and returns only a compact
summary; the main context never sees the raw fetched page.

```
Launch Agent: general-purpose (foreground — implementation is blocked on the result)
Input:
  instruction: |
    1. Fetch the doc at <Doc URL> (or web-search "<surface name> <pinned version> docs" if no URL).
    2. Extract only what Step 3 needs to implement against this surface:
       - Exact function/endpoint signatures (names, parameters, return types)
       - Request/response wire shapes (fields, types, required vs optional)
       - Any version-specific gotchas or deprecations relevant to the pinned version
    3. Return a compact summary, never the raw page.

Return contract (sub-agent): at most 20-30 lines. Start with the surface name, doc URL,
and confirmed version for citation. Then list the extracted signatures, shapes, and
gotchas. If the doc is unavailable (broken link, auth wall), report that as a one-line
finding — do not fabricate signatures.
```

The sub-agent's return is the only context the calling agent receives. The doc URL and
confirmed version are preserved for citation in `## Design deviations` / the session log
if needed.

### Step 3b: Pick the simplest approach and challenge the LLD

Before writing any code, list 2-3 approaches in 1-2 sentences each. Pick the one that fixes the root cause with the least code. State why. Prefer fixing data at the source over adding complexity downstream.

**Challenge the LLD in writing.** Answer these five questions before coding.
Write an answer to each, even when the answer is "no change needed" — silence
is not an answer. **Record the five answers in Step 3e's `### Design challenge` block** —
they are part of the checklist artifact, not a scratchpad.

1. Does the LLD reinvent something the repo already has? (grep before answering)
2. Is there a simpler way to get the same behaviour? "Simpler" means fewer of
   something you can count — statements, round trips, branches, files, concepts,
   moving parts. If you cannot name what got smaller, it is not simpler. This test
   judges *alternatives to what the LLD proposes*; it does not argue against adding
   something the change genuinely needs (see question 4).
3. Would you build it this way if the LLD didn't exist? If not, what differs?
4. **What does this change need that the LLD is silent on?** The LLD can only contain what
   its author thought of; omissions are invisible to every downstream check (tests,
   evaluator and conformance review all measure against the LLD). Walk this list against
   the queries, writes and flows you are about to build:
   - **Indexes** for every new filter, join, sort or foreign-key column on a table that can grow
   - **Constraints** — uniqueness, NOT NULL, foreign keys, check constraints
   - **Idempotency / retries / concurrency** — duplicate delivery, double submit, races
   - **Failure paths** — what happens on partial failure; cleanup and rollback
   - **Bounds** — pagination or limits on unbounded reads; timeouts on outbound calls
   - **Observability** — logging of failures a human would need to diagnose

   "LLD didn't mention it" is not a reason to skip an item. Skipping needs a reason
   the item does not apply.
5. **Which existing module does this most resemble?** List the new file's parent
   directory and read one or two peers — not from memory. Say whether your
   placement and export shape match theirs; a new data-access module goes where
   the other data-access modules go, in the shape they use. No peer of that
   kind? Name the nearest structural analogue.

Then act on what you found:

- **Your version keeps the acceptance criteria and the public contract
  identical** — build your version. This includes **additive, backwards-compatible
  additions the LLD omitted** (an index, a constraint that existing data already
  satisfies, a limit, a log line, a retry guard): just add them. Do not stop to ask.
  Note each under `## Design deviations` so `/lld-sync` reconciles the LLD later.
- **Your version changes acceptance criteria, the public contract, the schema's
  existing shape (dropping/renaming/retyping columns, constraints that could reject
  existing rows), or another task's files** — stop and ask the user first. Adding an
  index or a new nullable column is *not* in this category — unless the project's
  CLAUDE.md reserves schema changes for a designated task (e.g. an epic's schema-foundations
  task). Then a missing index is a stop-and-ask, or a Concerns & Deferred Items entry, not
  an in-task addition.
- **Considered but not done** — if you weighed an improvement and decided against it,
  append a bullet to the session log's Concerns & Deferred Items section
  **immediately** (see Critical rules): what, why not. Mentioning it only in the Step 10
  report does not count.

The LLD is a strong starting point, not a specification to transcribe. Most of
the time you will keep its shape and improve details within it.

Do not deviate silently — traceability matters. `/lld-sync` reads the PR body to pick up these
notes and update the design doc accordingly.

### Step 3c: Classify change pressure

After picking the approach but before writing code, estimate the change size and set the
**pressure tier**. This determines which track you follow for the rest of the pipeline.

**How to estimate:** Count the lines of production code you expect to add or modify —
every source file counts, including scripts, tooling, utilities, and migration helpers.
The only exclusions are test files, docs, and config. Use your approach from Step 3b
as the basis — you know the fix by now.

**Critical — "Files touched" means source files only.** Test files are excluded from
the file count. A change touching 1 source file and 5 test files counts as 1 file,
not 6. State both numbers explicitly: src lines, src files, and test files separately.

| Tier | Estimated src lines | Source files touched | Track |
|------|-------------------|---------------------|-------|
| **Light** | < 30 lines | <= 3 files | Inline tests, no sub-agents, `edf:diag` on `src/` only, skip evaluator |
| **Standard** | 30-150 lines | any | test-agent -> implement, full `edf:diag`, evaluator |
| **Heavy** | 150+ lines | any | Same as Standard; consider splitting into sub-issues |

**Do not default on instinct.** The table is the decision, not a suggestion. "It's just
tooling" or "it's a bug fix" are not tier criteria — line count and file count are.
Estimate both explicitly before picking a tier. If you find yourself reasoning backward
from a desired tier, stop and count.

**When in doubt, round up.** The cost of over-classification is a few extra steps. The
cost of under-classification means missing the test-author and evaluator sub-agents and
their coverage validation. If you are unsure between Light and Standard, pick Standard.

**Security-sensitive changes escalate verification.** If the change touches authN/Z,
payments, PII, secrets, or parsing untrusted external input, raise the *verification tier*
to Standard even if under 30 lines: Step 6 `edf:diag` runs on all changed files (not just
`src/`), and Step 6b `edf:feature-evaluator` runs its security-boundary adversarial pass.
Implementation stays inline (Step 4L) — this is verification depth, not process weight.

State the estimated line count, file count, tier, and reasoning before proceeding:
> **Pressure: Standard** — ~45 lines across 2 source files (3 test files).

### Intent check — early look and re-run (only when draft-pr-first is on)

After the design is read and the approach chosen (Steps 3–3c), read the intent comment
if it has arrived. **Non-blocking — never poll for it.**

```bash
bash ${CLAUDE_PLUGIN_ROOT}/bin/draft-pr.sh read --pr <pr-number>
```

- `intent: off` / `intent: no-marker` — nothing to read; continue.
- `intent: none` — the check has not finished; carry on, the Step 10 gate reads it.
- `intent: present` — read the comment. For each **flagged** claim (*too vague* / *not in
  the intent*):
  - If it changes *what* gets built, fix the issue or LLD **before** Step 3e so the
    checklist reflects the corrected spec.
  - If it is wording only, fix the document where cheap.

**Re-run is deliberate — offer it, do not auto-fire it.** The check runs once at draft
open; every later run costs allowance and needs a deliberate marker commit (FCS's "runs are
deliberate" rule). Offer a re-run only when a flagged claim changed *what* gets built and
you fixed the document — a wording-only fix does not justify the cost:

```bash
bash ${CLAUDE_PLUGIN_ROOT}/bin/draft-pr.sh rerun
```

`rerun` pushes an empty commit whose head message carries the re-run marker (default
`[check intent]`). Do not wait for its result — the Step 10 gate reads the comment again.

### Step 3d: Create session log

Create the session log **now**, before writing any code, on **both tracks** — it holds
Step 3e's checklist, which Step 7's gate reads. The Full track also appends cost checkpoints
as the pipeline runs; the Light track writes no cost rows. `/feature-end` adds the narrative
sections later.

1. Derive the feature ID:
   ```bash
   FEATURE_ID=$(bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/feature-id.py id <issue-ref>)
   ```
   The resolver returns the Jira key on Jira, or `<prefix>-<n>` on GitHub. Never derive the ID in prose.
2. Derive the slug from the issue title (kebab-case, 2-4 words).
3. Determine N: count existing session logs for today in `docs/sessions/YYYY-MM/` and increment.
4. Create the file at `docs/sessions/YYYY-MM/YYYY-MM-DD-session-N-<slug>-<FEATURE_ID>.md`:
   ````markdown
   # Session log — [FEATURE_ID]

   ## Approach rationale
   - **Issue:** #<N>
   - **Approach chosen:** <1-2 sentences from Step 3b>
   - **LLD deviations:** <what changed and why, or "none">
   - **Pressure:** <light | standard | heavy> — <reasoning from Step 3c>

   ## Cost checkpoints
   | Step | Timestamp | Cost (cumulative) | Tokens (cumulative) | Note |
   |------|-----------|--------------------|----------------------|------|

   ## Concerns & Deferred Items
   ````
   Leave this section with only its heading — no placeholder text. Every step below that
   would otherwise "note it in the Step 10 report" appends a bullet here **immediately**,
   not just at Step 10 (see Critical rules for the full justification).
   **Light track: omit the `## Cost checkpoints` section and skip the checkpoint append
   below** — Step 8's gate is Full-track only too (see its note).
   **Full track only:** then immediately append the Step 3c checkpoint row with a live
   timestamp and cost query:
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
     --step "3c" \
     --note "pressure: <tier> — <reasoning>" \
     --issue <N>
   ```
   The script finds the session log from `--issue`, captures the timestamp and queries
   Prometheus at the moment it runs. **Never write or edit a checkpoint row by hand** — if
   the script fails, report the error; a hand-written row has a guessed timestamp and cost.
   **If cost is unavailable:** Prometheus is not configured or unreachable.
   The script writes "unavailable" for cost/tokens and continues. To enable cost
   tracking, set up a Prometheus instance scraping the node_exporter textfile
   collector from the directory in `EDF_FEATURE_PROM_DIR` (see `.env`).
5. Stage the file immediately so it survives:
   ```bash
   git add docs/sessions/YYYY-MM/YYYY-MM-DD-session-N-<slug>-<FEATURE_ID>.md
   ```
   Do NOT commit yet — the file is live and will be amended with Step 3e's checklist and,
   on the Full track, cost checkpoints.

This file is the session log. No rename later — `/feature-end` appends the remaining
sections (work completed, LLD sync report, cost retrospective) into the same file.
Do NOT use a `-draft` suffix — that is reserved for the compaction hook.

### Step 3e: Build the spec traceability checklist (both tracks)

Write the checklist **before any code exists**. It is the only step that compares the
specification's words to the code: `edf:test-author` tests its reading of the spec, and the
evaluator, `edf:pr-review`, typecheck and lint all measure against everything but it.

Append to the session log:

````markdown
## Spec checklist

### Design challenge (Step 3b)

1. **Reinvents something in the repo?** <answer, with the grep result>
2. **Simpler way?** <answer — name what got smaller, or "no smaller alternative">
3. **Would you build it this way without the LLD?** <answer, or "yes — LLD shape kept">
4. **What the LLD is silent on?** <answer, or "nothing found">
5. **Which existing module does this most resemble?** <sibling path + shape match, or "no peer of this kind — nearest analogue: <path>">

### Traceability

| Spec item | Source | Done at |
|-----------|--------|---------|
| <verb or field, as the spec words it> | LLD §6 | |

### FCS checks (filled at Step 10)

- Intent check: <flagged claims addressed/recorded | fallback — manual: N claims checked>
- Fidelity ledger: <rows fixed/recorded/dismissed | fallback — manual: N claims checked, M extras>
````

**One row per verb and per field — not per function, not per file.** Decompose the
specification as written:

- **Every verb** in an LLD contract sentence — "parse", "store", "return", "emit",
  "reject", "log". "Parse claims and documents with the §4 schemas on write" is one verb
  and gets one row; a TypeScript type annotation is not an implementation of it.
- **Every field** named in an acceptance criterion, including ones the LLD's types leave
  out. An AC naming `trigger`, `head`, `times`, `tokens` and `outcome` needs five rows; the
  two the LLD's type happens to carry are not the criterion.
- **Every column, header, config key or CLI flag** the spec names.

Tag each row's `Source` as `AC <n>` or `LLD §<n>`. Leave `Done at` blank — Step 4dF (Full)
or Step 4L (Light) fills it against the real diff.

**Before filling any row whose verb reads, writes or computes, check reuse first.** Grep
Step 4a's reuse findings (and the codebase) for an existing helper that already does it. If
one exists, the cell is `reuse: <helper>` — a `file:line` pointing at new code is only for
what no helper covers. A new reader/parser/writer that re-implements an existing one is the
duplication this row exists to make visible.

The gate accepts exactly four answers for a row:

| `Done at` cell | Meaning |
|---|---|
| `src/foo.ts:42` | Implemented as the spec says |
| `reuse: <helper>` | Implemented by the existing helper named — not new code |
| `deviation: <reason>` | Deliberately built differently — the reason points at the `## Design deviations` entry |
| `dropped: <reason>` | Consciously not done — the reason points at a Concerns & Deferred Items bullet |

Deviating is not a failure of the checklist; **an empty cell is.** A deliberate deviation is
a decision, and recording it is what makes it legible to `edf:feature-evaluator` and
`edf:pr-review`, which otherwise see only an unexplained difference from the LLD. Step 3b's
rules still apply: contract-preserving is built and noted, contract-changing stops and asks.

**`dropped:` on an AC-sourced row is refused by the gate** — an AC is the contract, so
dropping one is the stop-and-ask case above, not a log entry. It is legal only for
something the *LLD* added on top of the ACs.

### Step 4a: Pre-implementation reuse search (both tracks)

Before writing any code on either track, spend one short pass finding what the change
should reuse and which project rules apply to it. Post-PR rework most often comes from
re-implementing something the repo already has, or from breaking a rule the kb already
records.

1. **Reuse search** — grep the codebase for existing code the change could reuse instead
   of re-creating it:
   - UI changes: existing components (same role, same props shape) and shared style
     classes, design tokens or utility classes — never hand-roll a button, card, table or
     colour that already exists.
   - Non-UI changes: helpers, types and fixtures with the same job (`kb/architecture.md`
     lists the curated ones).
2. **Matching anti-patterns** — read the `kb/anti-patterns.md` sections (skip if absent)
   that match the changed area: the layer, framework or language of the files you are about
   to touch, plus the general and helper-reuse sections. Treat each matching rule as a
   constraint on the implementation, not something for `/pr-review` to catch later.

Carry the findings into the implementation (Step 4L or Step 4bF onwards). If a match was
considered and not reused, append the reason to the session log's Concerns & Deferred Items
section immediately (see Critical rules). If nothing matched, say so in one line in the next
checkpoint note — do not leave the pass unrecorded.

---

## Light track — bug fixes, <30 src lines, <=3 files

No sub-agents. Write the fix and regression tests in one pass.

### Step 4L: Implement with inline tests

1. **Write the fix** directly in the source file.
2. **Write 2-5 focused regression tests** in the target test file. Each test should:
   - Reference the issue number in a comment or test name
   - Test through the public interface, not internals
   - Include at least one test that would fail on the pre-fix behaviour (for bug fixes)
   - Match the style of neighbouring test files (grep for sibling tests first)
   - **Mocking is the exception to matching neighbours.** Code that calls `fetch` or a
     third-party SDK is tested through the project's HTTP mocking library (MSW for
     TypeScript) — never `spyOn(global, 'fetch')`, `stubGlobal('fetch')`, or hand-built
     SDK clients with `vi.fn()` methods (`{ graphql: vi.fn() }`), even if sibling tests do.
     Those siblings are legacy. Full rule: `agents/test-author.md` § HTTP and SDK mocking
3. **Run the target test file** to confirm tests pass:
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/starters/scripts/run-tests.sh <ts|p> <test-file>
   ```
   Runs only the affected test file (the script takes an optional path argument). Do not launch a sub-agent for this — the output is compact and belongs in the main context.
4. **Tick the spec checklist (Step 3e) against the real diff.** Fill each `Done at` cell
   from the code as it now exists — a `file:line`, a `reuse:`, a `deviation:`, or a
   `dropped:`. A row you cannot fill is a sentence you did not implement. **For an AC-sourced
   row the test must assert the value the unit returns**, not a row a helper wrote: that
   proves the write path and says nothing about the read path the criterion names.
5. **Boy Scout rule** — when you edit a file, leave it cleaner than you found it: fix dead
   code, duplication, or obvious naming problems on the lines you touch; never leave the
   touched code worse than it was. Scoped to touched lines only — never refactor unrelated code.

Proceed to Step 5. Step 7's `check-spec-checklist.py` gate blocks the commit on any row
still empty.

---

## Full track — features, >=30 src lines

Tests must be written by a separate agent against the spec only, before implementation.

Flow: test-agent writes tests against spec -> implement against tests.

### Step 4bF: Write stubs and hand off tests

**Build the implementation brief once**, before writing stubs, for the sub-agents spawned
later in this cycle (this step's `edf:test-author`, Step 6b's `edf:feature-evaluator`).
This avoids each of them independently re-reading the full requirements doc(s) and LLD.
Full track only — Light track's Step 4L has no sub-agents to hand a brief to, so building
one there would be pure overhead for a result nothing consumes:
```bash
BRIEF_OUT=$(bash ${CLAUDE_PLUGIN_ROOT}/bin/brief-package.sh \
  --issue <issue-number> \
  --lld <absolute lld_path or "none"> \
  --requirements <absolute requirements_path> [--requirements <absolute requirements_path> ...])
BRIEF_PATH=$(echo "$BRIEF_OUT" | grep '^brief:' | sed 's/^brief: //')
```
Capture `BRIEF_PATH` for use in this step and Step 6b. If the script fails (non-zero exit
— e.g. `gh` unauthenticated), do not block: proceed without a brief, pass the full
`requirements_paths`/`lld_path` to those agents instead (same as before this existed), and
append a note to the session log's Concerns & Deferred Items section immediately — a
fallback that runs on every remaining sub-agent spawn for this feature is worth surfacing,
not just swallowing.

**Write the public interface first.** Create the *public surface* of the unit under change:
exported types, schemas, function signatures, and stub bodies that throw `not implemented`.
No behaviour logic, no happy-path code, no error handling. The surface is derived from the
LLD or issue contract, not from any implementation choice.

**Do not fill in the stub bodies while the test-author runs.** Tests written against code
that already exists pass on their first run, so they cannot show they would ever have
failed — and a test that never failed is not evidence. Wait for the report, then Step 4cF.

For bug fixes the interface usually already exists — skip the stub step and go straight to
launching test-author. If the fix requires a new signature (e.g. adding a parameter), commit
the signature change first.

**Resolve `target_test_file` from the project's convention — do not construct it freehand.**
Read `kb/file-map.md` for its `test-dir` value and `kb/conventions.md` for `test-suffix` (if
named), the same way Step 5 resolves `e2e-dir`, and build the path under that directory. A
path built by pattern-matching nearby files (e.g. mirroring a `src/`-colocated example) has
shipped tests outside the project's actual test directory before — verify against the
convention, not an example.

Then launch the `edf:test-author` agent with:

```
Launch Agent: edf:test-author
Input:
  issue_number: <N>
  brief_path: <BRIEF_PATH built earlier in this step, or omit if the brief build failed>
  requirements_paths: <list of absolute paths, e.g. ["/absolute/path/to/docs/requirements/v1-requirements.md"]>
  lld_path: <absolute path or "none"> (resolved in Step 3)
  target_test_file: <tests/.../<unit>.test.ts>
  unit_under_test: <src/.../<unit>.ts>
  mode: "feature" | "bugfix"
  pressure: "standard"
```

For `requirements_paths`: pass the project requirements doc plus any per-feature
requirements files the issue or LLD references. Pass this list regardless of whether
`brief_path` is set — it is the fallback `edf:test-author` uses if the brief is missing or
found insufficient.

**A reported gap blocks implementation.** If the sub-agent reports fewer than three
observable properties or unresolved spec gaps, stop: resolve each gap against the spec and
state the resolution, or escalate to the user. Reading the report is not the same as
answering its gaps, and an unanswered gap is where an invented behaviour gets in. Do not
write the tests yourself. Give each resolution its own `## Spec checklist` row.

**If `brief_path` was passed and the sub-agent's report shows `Brief usage: fell back`:**
falling back after already reading the brief costs strictly more than never having built one
— this is the token-efficiency mechanism failing on this feature, not neutral. Include the
fallback and its stated reason in the checkpoint note below, and append it **to the session
log's Concerns & Deferred Items section, immediately** — a fact that lives only in a cost
checkpoint's note field is easy to skim past; this is exactly the kind of signal that
section exists to make visible to a later reader (or a future `/retro` pass across many
session logs) auditing whether `brief_path` is actually saving tokens.

**Full track:** after the test-author returns, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "4bF" \
  --note "test-author complete — <N> BDD properties, <all covered | N gaps, each resolved or escalated> — brief: <used as-is | fell back (<reason>) | none provided>" \
  --issue <N>
```

### Step 4cF: Implement against the tests

Main agent reads the test file written by the sub-agent and implements the stub bodies
to make the tests pass.

- You MAY NOT modify the tests to match what you built, except for: fixing typos in
  test names, fixing imports the sub-agent got wrong, and renaming a test for clarity
  without changing its assertion.
- If a test looks semantically wrong (sub-agent misread the spec), stop and report to the user.
- If a test is uncompilable because a type is wrong, fix the type annotation but keep the assertion.
- **Boy Scout rule** — when you edit a file, leave it cleaner than you found it: fix dead
  code, duplication, or obvious naming problems on the lines you touch; never leave the
  touched code worse than it was. Scoped to touched lines — no unrelated refactoring.

Run only the target test file after each increment:

```bash
CWD=$(pwd)
cd "$CWD" && bash ${CLAUDE_PLUGIN_ROOT}/starters/scripts/run-tests.sh <ts|p> <test-file>
```

`run-tests.sh` already pipes output through a summarizer, so the `edf:test`/`edf:test-runner`
round trip adds no further compression here — mirrors Step 4L. Other test-related calls in
this pipeline (Step 5's `full`, `e2e`, `audit` modes) still go through `edf:test`/`edf:test-runner`,
since their underlying scripts have no summarizer step and can produce large output.

### Step 4dF: Self-check coverage before Step 5

Before running the full suite, re-read the sub-agent's report and confirm every listed
property maps to a passing test. If the sub-agent missed a property you can see in the
spec, add the test yourself and note this **in the session log's Concerns & Deferred
Items section, immediately** (so we can feed it back into the sub-agent's prompt) — not
only in the Step 10 report.

**The report is not the source of truth — Step 3e's checklist is.** The property list came
from the same agent reading the same LLD, so checking tests against it is circular. Tick
every `## Spec checklist` row against the real diff instead, and for each AC-sourced row
confirm the test asserts **the value the unit returns** — not a row a helper wrote. A row
the tests cannot demonstrate is a missing test, not a covered criterion.

**Second challenge pass — the implementation now exists, so re-ask Step 3b question 4.**
Gaps like a missing index only become visible once the real query or loop is written.
Re-read your own diff and answer in one line each: what did writing this show that the LLD
did not anticipate (new query predicates needing an index, unbounded reads, unguarded
retries, missing constraints, unlogged failures)? Apply Step 3b's rules: additive,
contract-preserving fixes are built now (with a `## Design deviations` note); contract or
existing-schema changes stop and ask; anything considered but not done goes into
Concerns & Deferred Items immediately. If there is truly nothing, write "none found" in
the checkpoint note below — do not leave the pass unrecorded.

**Full track:** after self-check passes, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "4dF" \
  --note "implementation complete — second challenge pass: <none found | N additions, M deferred>" \
  --issue <N>
```

---

## Verification & diagnostics (both tracks)

### Step 5: Full verification

**CWD guard:** Confirm the shell is in the correct working directory *before* any
verification run. Subagent sessions can inherit the caller's CWD; running tests/typecheck
from the wrong directory silently corrupts results. Verify with:
```bash
git rev-parse --show-toplevel
# must be the repo (or the worktree, for team mode) you intend to verify
```

Delegate all checks to the `edf:test` skill — **do not run these as Bash directly**.
This keeps verbose output out of the main context.

```
Skill: edf:test full <ts|p>
```

Decide whether E2E runs with the gate script — **do not decide by judgement**:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/bin/e2e-needed.sh
```
It prints one line starting with `run` or `skip`. It skips when `e2e-dir` is unset/empty, or
when `kb/conventions.md` sets `e2e-trigger-paths` and no changed file (committed, staged,
unstaged or untracked) matches those globs — e.g. an engine-only change in a project whose
E2E suite only exercises `src/app/**`. Without `e2e-trigger-paths` it always prints `run`.
Record the printed line in the Step 5 checkpoint note. On `run`, also run:

```
Skill: edf:test e2e <ts|p>
```

The project's `run-e2e.sh` is responsible for setting any environment variables the build or
`edf:test` needs (e.g. placeholder service URLs, test API keys, etc.). The script-contract
keeps that detail inside the project, not in the skill.

Then run the dependency security audit:

```
Skill: edf:test audit <ts|p> --baseline
```

`run-audit.sh` fails only on high/critical vulnerabilities in production dependencies, and
self-skips (exit 0) when there is no lockfile/manifest, the tool is missing, or the registry
is unreachable. With `--baseline` it also decides whether findings are this branch's:

- `audit: PRE-EXISTING — …` — no dependency file changed on this branch. Copy that line into
  the Step 5 checkpoint note and move on. Do not investigate the advisories, do not re-prove
  they predate the branch, do not ask whether to file an issue — that is backlog work.
- `audit: FAIL — dependency files changed …` — this branch touched dependencies; fix the
  vulnerable dependency (bump/update) before proceeding.

All must pass — zero failures, including integration tests — before proceeding.
If any fail, fix and re-run via `edf:test`. If stuck after 3 attempts on the same failure, pause and report.

After Step 5 passes, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "5" \
  --note "green on attempt <N>$(<any extra context like audit deferrals>)" \
  --issue <N>
```
Count the verification attempts since Step 4cF.

### Step 6: Diagnostics (blocking gate)

Run `edf:diag` on changed files. This is a **blocking gate** — do not proceed until clean.

**Scope by track:**

- **Light track:** Run `edf:diag` on changed `src/` files only. Skip test files.
- **Full track:** Run `edf:diag` on all changed files — including test files under `tests/`.

**Step 6, local loop (diagnostics-exporter + CodeScene only — not to be confused with the
Step 6b evaluator below):**

1. Run `edf:diag` (no `sonar` argument) on the scoped file set.
2. If any findings exist, fix them all. **Exception: ignore smells on generated files** (e.g. content under `<migration-dir>` for projects that generate migrations from a declarative schema).
3. After fixing, re-run `edf:diag` to confirm the findings are gone.
4. Repeat until `edf:diag` reports zero findings on non-generated files.
5. Re-run Step 5 (full verification) after any fixes.

Do **not** pass `sonar` in this loop.

**Step 6, SonarQube (once, after the local loop above is clean):**

Run `edf:diag sonar` exactly once. It analyses the changed files through the SonarQube MCP: fix every issue on
changed lines plus the top 2 pre-existing ones (diag Step 3 has the rule), then re-run Step 5
if anything changed. Do not check the project quality gate — on a feature branch it describes
`main`, not this change.

**Step 6, justification check:**

```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/check-justification.py --lld <absolute lld_path or "none">
```

It lists new functions the LLD does not name that lack a `Justification:` comment —
`edf:pr-review` blocks on each. For every one listed, add a comment directly above it:
`// Justification: <concrete reason it is a separate function — reuse, complexity gate,
testability>` (`#` in Python). "Readability" alone is not a reason. If a listed function is
**exported** and not in the LLD, it is a contract addition — also note it under
`## Design deviations`. Re-run until it prints `justification: ok`.

**Step 6, HTTP mocking check (blocker, both tracks):** run this over every test file created or modified in this cycle; any hit means the tests must be rewritten to use the project's HTTP mocking library (see `agents/test-author.md` § HTTP and SDK mocking) before the feature can proceed:

```bash
grep -nE "spyOn\((global|globalThis), *'fetch'\)|stubGlobal\('fetch'|fetchImpl|(graphql|request|create|completions): *vi\.fn|vi\.mock\('(openai|@anthropic-ai/sdk|@octokit/[a-z-]+|octokit)'" <test_files>
```

A `create: vi.fn` hit on a mock of the project's *own* adapter (not an SDK client object) is a false positive — say so explicitly in the report rather than skipping the check.

**Both tracks:** after diagnostics pass clean, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "6" \
  --note "diag pass$(<concise findings summary if notable>)" \
  --issue <N>
```

### Step 6b: Evaluate (Full track only)

**Light track: skip this step.** Proceed to Step 7.

**Full track:** Launch the `edf:feature-evaluator` agent. Pass it:

- `brief_path` — the `BRIEF_PATH` built in Step 4bF, if the brief build succeeded there;
  omit otherwise. Same file already passed to `edf:test-author`.
- `requirements_paths` — same absolute list passed to the edf:test-author in Step 4bF
- `lld_path` — the LLD file absolute path from Step 3, or the literal string `"none"` if no
  LLD exists (same sentinel used for `edf:test-author` in Step 4bF — do not pass the issue
  number here, `edf:feature-evaluator` does not treat it as an LLD path)
- `issue_number` — the current issue number
- `changed_files` — all `src/` files created or modified in this cycle (absolute paths)
- `test_files` — all `tests/` files created or modified in this cycle (absolute paths; including the
  file the `edf:test-author` sub-agent produced in Step 4bF)
- `coverage_manifest` — if `lld_path` is not `"none"`, resolve the coverage manifest next to
  it: derive the epic slug (`v{N}-e{M}`) from the LLD filename and glob for a matching file
  in the same directory:
  ```bash
  LLD_DIR=$(dirname "<lld_path>")
  EPIC_SLUG=$(basename "<lld_path>" | sed -n 's/^lld-\(v[0-9]\+-e[0-9]\+\).*/\1/p')
  COVERAGE_MANIFEST=$(ls "$LLD_DIR"/coverage-${EPIC_SLUG}*.yaml 2>/dev/null | head -1)
  ```
  Pass the resolved absolute path, or `"none"` if the glob finds nothing or `lld_path` is `"none"`.

```
Launch Agent: edf:feature-evaluator
Input: brief_path=<absolute path, or omit> requirements_paths=<absolute list> lld_path=<absolute path or "none"> issue_number=<N> changed_files=<absolute list> test_files=<absolute list> coverage_manifest=<absolute path or "none">
```

**Triage the verdict:**

- **PASS** — every acceptance criterion maps to at least one passing test, no gaps. Proceed to Step 7.
- **PASS WITH WARNINGS** — minor gaps found, evaluator added a small number of adversarial tests. Review warnings, fix quick wins, note the rest **in the session log's Concerns & Deferred Items section, immediately** (and in the PR body). Proceed to Step 7.
- **FAIL** — a criterion is uncovered or an adversarial test exposed a real defect. Fix the implementation, re-run Step 5 (verification) and Step 6's local `edf:diag` loop (no code has been pushed yet, so there's nothing new for the Step 6 sonar gate to see), then re-run the evaluator once to confirm the previously-uncovered criteria now pass — **as a scoped recheck, not a second full audit**:
  ```
  Launch Agent: edf:feature-evaluator
  Input: issue_number=<N> changed_files=<same list as the first call> test_files=<same list as the first call> recheck={prior_gaps: <the GAPS list from the FAIL return>, fix_files: <absolute paths touched by this fix>}
  ```
  `changed_files`/`test_files` are still passed as path lists — cheap, and `recheck` mode uses them only to locate the specific file(s) `prior_gaps` and `fix_files` point at, never to read the full sets. Omit `brief_path`/`requirements_paths`/`lld_path`/`coverage_manifest` — recheck mode (feature-evaluator Step 0) doesn't need them. PASS or PASS WITH WARNINGS → proceed to Step 7. FAIL again → pause and report. One re-run only — if it still fails, stop.

If evaluator writes > 3 adversarial tests, note count **in the session log's Concerns &
Deferred Items section, immediately**, and in the Step 10 report and PR body — but do not
block.

Evaluator tests follow the project's test file convention, committed in Step 7.

**If the evaluator's return shows `BRIEF USAGE: fell back`:** same logging duty as Step
4bF — include the fallback and its reason in the checkpoint note below, and append it to
the session log's Concerns & Deferred Items section, immediately.

**Full track:** after the evaluator verdict, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "6b" \
  --note "evaluator: <verdict>$(<concise blocker summary if any>) — brief: <used as-is | fell back (<reason>) | none provided>" \
  --issue <N>
```

---

## Shared delivery (Steps 7-10)

### Step 7: Commit

**Checklist gate — both tracks, before the first commit:**

```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/check-spec-checklist.py \
  --issue <N>
```

It reads the session log's `## Spec checklist` table. **Exit 1 (`spec: N untraced …`,
`spec: AC item dropped …` or `missing: spec checklist`) — do not commit.** Fill each blank
`Done at` cell from the real diff; a row that cannot be filled is a sentence of the spec
that nothing implements. Re-run until it prints `spec: ok`.

Then stage and commit with a conventional commit message referencing the issue number:

```bash
git add <specific-files>
git commit -m "feat: <description> #<issue-number>"
```

One commit per issue. Do not batch multiple issues.

### Step 8: Push and create PR

**Checkpoint gate — Full track (Standard/Heavy) only, run before pushing.** The Light track
writes no cost rows, so this gate has nothing to require of it — it does still write the
session log at Step 3d, whose `## Spec checklist` was already gated at Step 7.

```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/check-checkpoints.py --issue <N>
```

It reads the session log's `Pressure:` line and `## Cost checkpoints` table. **Exit 1
(`missing: 4bF,4dF,6b` or `missing: session log`) — stop: do not push or create the PR.** Go back
and run each missing step with its checkpoint (test-author for 4bF, self-check for 4dF,
feature-evaluator for 6b), then re-run the gate. A hand-written row does not count — the rows come only
from `append-checkpoint.py`. A `bulk: <steps>` line is a warning (several rows written
within a minute, i.e. batched rather than live): append it to the session log's
Concerns & Deferred Items section and continue.

```bash
git push -u origin HEAD
```

Create the PR using the script (handles PR body template, cost tracking, and session ID).
The script opens it as a **draft** — review (Step 9) and CI (Step 10) may still produce fixes,
and marking it ready only afterwards avoids ready-for-review automation (e.g. PR assessment
bots) running on code that is about to change. Step 10 marks it ready.

**Draft-PR-first mode:** reuse the draft PR opened in Step 2 instead of creating a second
one. An open PR for the current branch is that early draft PR:

```bash
EXISTING_PR=$(gh pr list --head "$(git branch --show-current)" --state open --json number -q '.[0].number' 2>/dev/null || true)
REUSE_ARG=""
[ -n "$EXISTING_PR" ] && REUSE_ARG="--reuse $EXISTING_PR"

PR_URL=$(bash ${CLAUDE_PLUGIN_ROOT}/bin/create-feature-pr.sh \
  --issue <number> \
  --title "<short title>" \
  --summary "<1-3 bullet points>" \
  --design-ref "<path to design doc section>" \
  --tests-added <N> \
  --tests-total "<N (M test files)>" \
  $REUSE_ARG)
PR_NUMBER=$(echo "$PR_URL" | grep -o '[0-9]*$')
```

**One PR for several issues** (the user asked to combine them): repeat `--issue` once per
issue — the script writes one reference line each (`Closes #N` on GitHub, `Jira: <KEY>` on Jira).
The first issue is the primary one.
If the script warns that main is not green, note it in the Step 10 report — this PR's CI
will inherit that failure.

If you deviated from the LLD (Step 3b), patch the PR body to add a `## Design deviations` section.

**PR body patch guard:** When editing the PR body, **append** to the existing body — never replace it.
The `create-feature-pr.sh` script auto-generates a reference line in the PR body (`Closes #<N>` on
GitHub, `Jira: <KEY>` on Jira). Replacing the body silently drops it, which means the GitHub issue
won't auto-close on merge and `/feature-end` can no longer find the PR for the issue.

How to append safely:
```bash
gh pr view <pr-number> --json body -q '.body' > updated-body.md  # capture existing body
cat >> updated-body.md << 'EOF'

## Design deviations
...
EOF
gh api repos/$(gh repo view --json nameWithOwner -q '.nameWithOwner')/pulls/<pr-number> \
  --method PATCH -F "body=@updated-body.md"
```
Note: the file must contain the **full** body (existing + appended). Read the existing body first,
concatenate, then push.

After patching, verify the reference line is intact:
```bash
REF_LINE=$(bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/feature-id.py reference-lines <issue-ref>)
gh pr view <pr-number> --json body -q '.body' | grep -cF "$REF_LINE"
```
Must return `>= 1`. If not, fix immediately.

Append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "8" \
  --note "[PR #<pr-number>](<pr-url>)" \
  --issue <N>
```
The PR number and URL are available from the `create-feature-pr.sh` output above.

### Step 8b: CI probe (background)

Launch `edf:ci-probe` in the background (uses status polling). **Do not wait** — continue with Step 9.

```
Launch Agent: edf:ci-probe
Input: pr=<pr-number> status_cmd="bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/ci-status.py --pr <pr-number> --wait 9"
run_in_background: true
```

The background agent's completion notification only fires at a turn boundary, so the probe's report may not arrive before Step 9 starts. **Do not insert no-op tool calls to "advance turns" and force the notification** — Step 10 reconciles the CI outcome synchronously.

When the probe reports back during Step 9, act on its first line (see Step 10 for the verdicts).

### Step 9: Review

Run `edf:pr-review <pr-number>` on the PR just created. This posts a comment on the PR and
returns findings.

Record the HEAD SHA before triaging — this is the baseline for measuring fix size if fixes
are needed later:
```bash
REVIEWED_SHA=$(git rev-parse HEAD)
```

**As soon as the review returns, before triage**, append the Step 9 cost checkpoint row —
every time, including a clean review with nothing to fix, and again after each re-review
(each `edf:pr-review` run gets its own `9` row). The pr-review cost line is a
report, not this checkpoint; only `append-checkpoint.py` writes the row and the Grafana
marker, and feature-end's audit (`check-checkpoints.py --stage end`) reports a missing one:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "9" \
  --note "review: <N blockers, M warnings | clean>" \
  --issue <N>
```

Triage each finding:

- **Blocker / correctness issue** — fix it: update the code, re-run Step 5 (verification), add a commit. **Do not push yet** — see below. If fixing it surfaced something a future reader needs to know (a bug in the task's own tests, a measured finding outside this issue's scope, an assumption that turned out wrong), append it to the session log's Concerns & Deferred Items section immediately, not just the fix itself.
- **Design contract mismatch** — check whether the design or the implementation is wrong:
  if the implementation is wrong, fix it; if the design is outdated, update the design doc in the same branch. Note which one was wrong, and why, in the session log's Concerns & Deferred Items section.
- **Non-blocking suggestion** — decide whether it is worth fixing now (quick win) or deferring. If deferring, **leave a `TODO` comment in the affected file** (see [Managing technical debt](reference/tech-debt.md)) and append it **to the session log's Concerns & Deferred Items section, immediately** (see Critical rules).
- **Style / minor** — fix if trivial; otherwise note in the session log's Concerns & Deferred Items section and move on.

**Push once, after triage — not per finding** (only when triage produced fixes). Each
push starts a full CI run against the PR head, so finding-by-finding pushes turn one
review round into three or four runs. Commit each fix separately (history stays readable)
and push after the last one:

```bash
git push
```

Anything that changes code later — a Step 10 CI failure, an `lld-sync` correction — gets
its own push; that is the point of deferring this one. Do not push merely to see whether
CI is happy: Step 5's verification already ran locally.

**If no fixes were needed** (no blockers found, or only deferred non-blockers): skip the
re-review section below and proceed to Step 10.

**If fixes were applied**, compute the fix size before deciding whether to re-review:

1. Get the fix diff since the recorded review baseline:
   ```bash
   git diff "$REVIEWED_SHA"..HEAD --stat
   ```
2. Count added + removed lines, **excluding test files** per the same test-file-exclusion
   convention as pr-review Step 2. That convention: paths under `tests/`, `test/`, or
   matching `*.test.*`, `*.spec.*`, `test_*.py`, `*_test.py` are test files — exclude them
   from the count. (If the host project's `kb/conventions.md` names a `test-suffix`, honour
   that instead.)
3. Check for new source files (same exclusion):
   ```bash
   git diff "$REVIEWED_SHA"..HEAD --diff-filter=A --name-only | grep -vE '/(tests?|test|spec)/|\.(test|spec)\.|_test\.|test_' | wc -l
   ```

Then branch on fix size:

- **Fix ≤ 20 source lines, no new files added:** skip the full re-review. Instead, do a
  lightweight self-check:
  1. Re-read the specific finding(s) that were fixed and confirm the fix addresses each one.
  2. Run the target test file(s) for the changed source to confirm tests still pass:
     ```bash
     bash ${CLAUDE_PLUGIN_ROOT}/starters/scripts/run-tests.sh <ts|p> <test-file>
     ```
  3. Note in the session log's Concerns & Deferred Items section: `Fix: N source lines — self-checked, skipped re-review.`
- **Fix > 20 source lines, or new files added:** re-run `edf:pr-review <pr-number>` to
  confirm no new issues were introduced. The same `REVIEWED_SHA` baseline persists —
  cumulative fixes across rounds grow the diff, so a series of small fixes that together
  exceed the threshold will trigger re-review.

**Threshold rationale:** 20 lines mirrors the spirit of pr-review Step 2's `DIFF_LINE_COUNT
< 300` single-vs-two-agent split — a post-review fix is inherently smaller than the original
change, so the threshold is proportionally lower (~7% of the 300-line split). At ≤20 lines
a reviewer can verify correctness at a glance; above that, or when new files enter the diff,
the change is large enough to warrant automated review. This threshold makes the second
pr-review invocation conditional — most post-review fixes are small and take the lightweight
path.

### Step 10: Report

**Before summarising, reconcile CI outcome.** The Step 8b background probe may not have
reported back yet. Check directly with one synchronous call — the script classifies the
failure, do not diagnose CI by hand:

```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/ci-status.py --pr <pr-number> --wait 9
```

`--wait 9` polls while CI runs and returns within 9 minutes — give the Bash call a 600000 ms
timeout.

| First line | Action |
|---|---|
| `ci: pass` | Note **CI pass** in the report. |
| `ci: fail(code)` | Fix the root cause, push, re-run the script. |
| `ci: fail(infra)` | Not a code failure. Do not change code. Run the `gh run rerun` it prints once; if it fails the same way, report it to the user as infra and stop. |
| `ci: pending` | Still running after 9 min — run the same command once more. |
| `ci: none` | No run for the head commit — usually a docs-only push that CI path-ignores. Report it; do not push again to trigger CI. |

**Intent-check gate (only when draft-PR-first is on):** before marking the PR ready,
read the intent comment one final time and resolve every flagged claim:

```bash
bash ${CLAUDE_PLUGIN_ROOT}/bin/draft-pr.sh read --pr <pr-number>
```

- `intent: none` or `intent: no-marker` — no comment arrived (or none is configured).
  Append one line to the PR body: "Intent check: no comment arrived before review."
- `intent: present` — for every **flagged** claim, confirm it is either addressed (a
  document or code fix, linked) or recorded in the session log and PR body with the
  reason it stands. Anything unresolved must be recorded before `gh pr ready`.

**Fallback when no comment is available** (`off`, `none`, `no-marker`): do the read
yourself — re-read the issue's ACs, the LLD and the PR body, and flag any claim that is too
vague to check or that the design does not cover; resolve it as if the check had flagged it.

Write the outcome on the session log's `### FCS checks` → `Intent check:` line — one phrase:
`present — N flagged, all addressed/recorded` or `fallback — manual: N claims checked`.

**Mark the PR ready** once CI is `ci: pass` or `ci: none` and no review fixes remain — this
is the single point where ready-for-review automation should fire. Push nothing after it,
unless the fidelity ledger gate below produces a fix: that push is what makes FCS re-assess
the new head.

```bash
gh pr ready <pr-number>
```

If CI ended as unresolved infra failure, leave the PR as a draft and say so in the report.

**Fidelity ledger gate (only when `fidelity-comment-marker` is set):** FCS runs the
ledger on the ready PR. Read it and act on every row — it is the last check that the code
does what the intent said, and that anything extra is seen.

```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/fidelity-ledger.py --pr <pr-number> --wait 9
```

`--wait 9` polls until the ledger has been assessed against the current head commit — give
the Bash call a 600000 ms timeout.

| First line | Action |
|---|---|
| `ledger: off` | `fidelity-comment-marker` is not configured — do the fallback below. |
| `ledger: ready` | The comment body follows. Triage every row below. |
| `ledger: pending` | Still running (or still on an earlier commit) after 9 min — normal for FCS, which is slow. If a body is printed below the verdict, the forward ledger is complete and only the reverse section is still running: triage the forward rows now and treat the reverse ledger as pending. Append one line to the PR body: "Fidelity ledger: pending at report time." Do the fallback below for the rest, then continue to the report — `/feature-end` reads the ledger again before merging. Do not re-run the command here. |
| `ledger: none` | No ledger comment appeared. Append one line to the PR body: "Fidelity ledger: no comment arrived before report." Do the fallback below. |
| `ledger: unknown` | `gh` query failed (auth, network, missing `gh`). Record it in the PR body and report — not `pending`, and not retried. Do the fallback below. |

Write the outcome on the session log's `### FCS checks` → `Fidelity ledger:` line — one
phrase: `ready — X fixed, Y recorded, Z dismissed` or, when no ledger is available
(`off`, `none`, `pending`, `unknown`), `fallback — manual: N claims checked, M extras`.

**Fallback when no ledger is available** (`off`, `none`, `pending`, `unknown`): do the check
yourself before finishing. The forward half is already in the session log — confirm every
row of the `## Spec checklist` Traceability table against the diff (a row the diff does not
back is a claim not realised). For the reverse half, read your own diff against the recorded
intent (issue ACs, LLD, PR body) and note any behaviour none of them asks for.

**Triage (`ledger: ready`).** Every row is LLM-judged evidence, not a verdict — but every
row gets looked at: fix it, or record why it stands.

- **A claim not fully realised** (verdict *Partially realised* / *Not realised*; triage
  *Not implemented* / *Implemented differently* / *Can't tell*) — one of:
  - **Code is missing it** → implement it (Steps 4–5), add the test, commit.
  - **The claim is wrong** (overstated, or pulled from a wider design document) →
    correct the source document (issue / LLD / PR body) and record the dismissal with
    its reason in the session log and PR body.
  - **Built differently on purpose** → record it under `## Design deviations` in the
    PR body and in the session log.
- **Unrequested behaviour** (the reverse ledger — not automatically wrong) — one of:
  - **Remove it** if it is scope creep or accidental.
  - **Keep it and say so**: it is not in the intent yet, so add it to the LLD (or
    `## Design deviations` in the PR body) and note why in the session log.
  - **Dismiss it** as a ledger miss (claims extraction can miss intent) — record the
    reason in the session log, no code change.
- **Could not verify** rows — no action; check by hand if cheap and note the result.

**If triage changed code or docs**, commit and push. The PR is already ready, so the push
re-runs CI and FCS replaces the ledger for the new head:

```bash
git push
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/ci-status.py --pr <pr-number> --wait 9
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/fidelity-ledger.py --pr <pr-number> --wait 9
```

Reconcile the CI outcome as at the top of Step 10, then triage the new ledger the same
way. If the re-read is `pending`, record it and stop here — `/feature-end` reads the ledger
again before merge. **Two rounds is the cap** — anything still open after the second
re-read is recorded in the session log and the report, not fixed in a third.

A **docs-only commit** pushed after a clean ledger (session log, LLD text) would still
replace it with a docs-only ledger — put `[skip claims]` in its commit message so FCS
keeps the current ledger. Never add that token to a commit that changes code.

Then summarise what was done:

- Issue number and title
- Branch and PR link
- Tests added / total
- Review outcome: what was found, what was fixed, what was deferred
- CI outcome: pass / fail (always known by this point — no "pending" in the report), and whether the PR was marked ready
- Fidelity ledger outcome: fixed / recorded / dismissed rows, or "pending" / "not configured" / "no comment arrived"
- Any warnings or notes (PR size, diagnostics findings, design drift)
- Suggested next item from the board

After the report is delivered, append a cost checkpoint row:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/append-checkpoint.py \
  --step "10" \
  --note "report done$(<concise CI/review outcome>)" \
  --issue <N>
```

**The pipeline ends here. STOP after the Step 10 checkpoint.** Do not invoke `/feature-end`,
do not merge the PR, do not close the issue, and do not start the next board item. The human
reviews the PR and runs `/feature-end` themselves — that command is their merge approval, and
it is never yours to issue (see `/feature-end` Step 0).

## Blocker policy

**Pause and report** (do not attempt workarounds) if:

- Design doc is missing or ambiguous for this issue
- Tests fail after 3 fix attempts on the same error
- Type errors that suggest a design contract mismatch
- External dependency is unavailable (e.g., a function from an unmerged PR)
- Issue has no acceptance criteria

**Do NOT pause for:** lint issues, minor test adjustments, missing exports, diagnostic warnings, PR slightly over 200 lines.

If you write a workaround (e.g. stub, backfill, hardcoded value) to unblock progress when a
dependency is missing or a full fix is not possible in this PR, **leave a `TODO` comment**
(see [Managing technical debt](reference/tech-debt.md)) so the stub is discoverable later.
