---
name: feature-team
description: Feature implementation using Claude Code agent teams (one or more issues). Lead defines tasks; each teammate autonomously implements one issue in its own git worktree. Requires Claude Code CLI.
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent, Skill, TodoWrite
---

# Feature Team — Parallel Implementation via Agent Teams

Implements multiple features in parallel. The lead defines high-level tasks and coordinates;
each teammate is a fully autonomous Claude Code session responsible for its own git isolation,
TDD implementation, and PR creation.

**Requires:** Claude Code CLI with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` enabled.
Split-pane display mode is not supported in VS Code's integrated terminal (or Windows
Terminal, Ghostty) — the default in-process mode works fine there.

**Usage:**
- `/feature-team 101 102 103` — implement three specific task issues in parallel
- `/feature-team -n 3` — implement the top 3 Todo task items from the project board
- `/feature-team epic 45` — implement all tasks from epic #45, wave-by-wave when the epic body declares dependencies
- `/feature-team 101` or `/feature-team -n 1` — one teammate for one issue

A single issue is a valid input: spawn one teammate and run the normal lead process (it keeps
the lead free to coordinate and handles `/feature-end` the same way). Do not stop or redirect to
`edf:feature` when given one issue. Epic issues (label `epic`) cannot be implemented directly — pass task issues or use `epic <N>` mode.

**Wave handling:** When given an epic, the lead reads the epic body for an `## Execution Order` table or a `## Dependency graph` Mermaid diagram and spawns teammates wave-by-wave. Without either, all tasks spawn in parallel. See Step 1 for parsing rules.

A [flowchart.md](flowchart.md) companion file visualises this pipeline. Update it when changing step order, wave orchestration, or agent spawn logic.

## Lead Process

Execute these steps sequentially without pausing for confirmation.

### Step 0: Pre-flight — ensure clean, up-to-date main

```bash
git checkout main && git pull origin main
```

If checkout fails due to uncommitted changes, stop and tell the user.

### Step 1: Parse arguments and collect issues

If `epic <ref>` is given:
1. Read the epic: `bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <ref>` (JSON with `title`, `body`, `labels`, `children`).
2. Verify it has the `epic` label. If not, stop: "Issue <ref> is not an epic."
3. Read the remaining tasks: `bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/epic-progress.py <ref> --remaining` — one ref per line, the children whose status is not done.
4. If it prints nothing, stop: "Epic <ref> has no remaining tasks."
5. Determine execution waves from the epic body, in this order of precedence:
   1. **`## Execution Order` section with a waves table** — use as authored (explicit `Wave | Issues | Blocked by` rows).
   2. **`## Dependency graph` section with a Mermaid diagram** — derive waves by topological sort: nodes with no incoming solid edges form Wave 1; once Wave 1 is complete, nodes whose remaining incoming edges all come from Wave 1 form Wave 2; continue until all nodes are placed. Treat dashed/soft-coupling edges (`-.->`) and external nodes (parenthesised `S63(["..."])`-style stadium nodes) as advisory — do not block on them. Any task whose only blockers are external/advisory belongs in Wave 1.
   3. **Neither present** — spawn all tasks in parallel (legacy behaviour). Warn the user that the epic has no dependency information and races may occur on shared files.

   Spawn teammates wave-by-wave: all tasks in Wave 1 in parallel; when every Wave 1 PR is merged (not just opened), spawn Wave 2; and so on. Tasks marked as deferred / externally blocked are not spawned at all — list them in the final report instead.

   Before spawning each wave, echo the parsed wave plan back to the user (one line per wave with issue numbers) so the derivation is auditable.

6. Move the epic itself to In Progress on the project board:
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py status <epic-ref> "in progress" --add-to-board
   ```
7. Tag the lead's own session with the epic ID — the lead's orchestration work (wave
   planning, teammate coordination, review gating) is otherwise invisible to cost tracking;
   only the teammates' individual sessions get tagged today.
   ```bash
   bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tag-session.py <epic-ref>
   ```
   **Non-epic modes (`-n N`, explicit issue numbers): skip this** — there is no single ID to
   tag the lead with yet.

If `-n N` is given, take the first N refs of the Todo task list:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py list --status todo --label kind:task
```

If explicit issue refs are given: use them directly (refs are opaque — `#12`, `12` or `SCRUM-12`).

**Epic guard:** For all modes, check each collected issue for the `epic` label. If any issue is an epic, stop: "Issue <ref> is an epic, not a task. Use `/feature-team epic <ref>` to implement its tasks."

For each issue number, read the title and design reference:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <ref>
```

### Step 2: Validate each issue

For each issue confirm:
- Design reference present (LLD section, design doc, or ADR path in the issue body)
- Acceptance criteria defined

If any issue fails: report which one and stop. Do not proceed with a partial set.

### Step 3: Create shared task list

Create one task per issue:
- Title: `Implement issue #<N> — <title>`
- State: pending

### Step 4: Spawn teammates

**Team formation is automatic — do not call `TeamCreate`.** As of Claude Code v2.1.178,
`TeamCreate` and `TeamDelete` no longer exist; calling either fails. The team forms
implicitly on the first teammate spawn and is scoped to the lead's session under a
session-derived name (`session-<first 8 chars of session ID>`) — you never need to invent
or pass a team name.

Call `Agent` once per teammate, **all in the same message**, with `name` and **no `model`
field at all**:

   ```
   Agent(description="Implement issue #<N> — <short_title>", name="teammate-<N>", run_in_background=true, prompt="...")
   Agent(description="Implement issue #<M> — <short_title>", name="teammate-<M>", run_in_background=true, prompt="...")
   ```
   An omitted `model` defaults to `inherit`, so each teammate runs on the lead session's
   model automatically — no need to check `/model` and hand-substitute an alias, which
   goes stale the moment the lead switches models. Passing `model` explicitly overrides
   that inheritance, so only do it to deliberately run a teammate on a *different* model
   than the lead. (A `team_name` field is still accepted for backward compatibility but is
   ignored — omit it.)

Do **not** pass "Create a team with N teammates" as prose to the `Agent` tool — that
syntax is not supported and will be echoed back as text rather than spawning teammates.

**Pre-requisite:** Teammates inherit the lead's permission mode — there is no per-teammate
override at spawn time. For teammates to run fully autonomously without prompting, the lead
session **must** have been started with `--dangerously-skip-permissions`:

```bash
claude --dangerously-skip-permissions
```

If the lead was not started this way, teammates will prompt for every tool use and parallel
execution breaks down. Stop, restart the lead with the flag, and re-run `/feature-team`.

Each teammate receives this self-contained prompt (fill in the placeholders):

> You are implementing issue #N: TITLE
>
> You are authorised to perform all git operations on your feature branch,
> including rebasing onto origin/main and force-pushing
> (`git push --force-with-lease`). These are standard parts of the
> feature-end workflow — do not delegate them to the lead.
>
> Steps:
> 1. Create your own branch and worktree:
>    ```bash
>    SLUG=<slug-from-title>
>    REPO=$(basename "$(git rev-parse --show-toplevel)")
>    git fetch origin main
>    git worktree add "../${REPO}-feat-<N>-$SLUG" -b feat/$SLUG origin/main
>    cd "../${REPO}-feat-<N>-$SLUG"
>    ```
> 1a. Verify you are now in the worktree, not the main repo — subagent sessions can inherit
>    the lead's CWD, and a wrong directory silently corrupts verification/build output:
>    ```bash
>    git rev-parse --show-toplevel | xargs basename
>    # must print "<REPO>-feat-<N>-<slug>"; if it prints the plain repo name, re-run
>    # `cd` into the worktree and re-verify before proceeding
>    ```
> 1b. Copy gitignored local files and provision dependencies from the main repo:
>    ```bash
>    MAIN_REPO=$(git rev-parse --git-common-dir | python3 -c "import sys,os; print(os.path.dirname(sys.stdin.read().strip()))")
>    for f in .env .env.test.local; do
>      if [ -f "$MAIN_REPO/$f" ]; then
>        ln -sf "$MAIN_REPO/$f" "$f" 2>/dev/null || cp "$MAIN_REPO/$f" "$f"
>      fi
>    done
>    if [ -f "package.json" ] && [ ! -d "node_modules" ]; then
>      if [ -d "$MAIN_REPO/node_modules" ]; then
>        ln -sf "$MAIN_REPO/node_modules" node_modules
>      elif [ -f "pnpm-lock.yaml" ]; then
>        pnpm install --frozen-lockfile
>      elif [ -f "yarn.lock" ]; then
>        yarn install --frozen-lockfile
>      elif [ -f "package-lock.json" ]; then
>        npm ci
>      else
>        npm install
>      fi
>    fi
>    ```
> 2. Tag your session (must run AFTER worktree is set up so /proc detects the correct JSONL):
>    ```bash
>    bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tag-session.py <N>
>    ```
> 3. Move issue to In Progress:
>    ```bash
>    bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py status <N> "in progress" --add-to-board
>    ```
> 4. Run `edf:feature-core <N>`. This covers everything from reading the design through PR
>    creation and review. Follow all coding principles in CLAUDE.md. Do not ask for
>    confirmation between steps. Do not skip test-author (4bF), feature-evaluator (6b),
>    pr-review or any cost checkpoint — Step 8 refuses to open the PR while a required
>    checkpoint row is missing.
> 4a. Send the lead **one** idle notification per state change (PR opened, blocked,
>    feature-end done) — never repeat an unchanged status. If you offer the lead an action
>    ("shall I …?"), wait for the answer before acting on it.
> 5. Report back to the lead with the PR URL and wait — **do not exit**. Do **not** run
>    `edf:feature-end`, merge, or close the issue on your own — a clean review and green CI
>    are not merge approval.
> 6. Run `edf:feature-end <N>` only when the lead's message relays the user's
>    `edf:feature-end <N>` command (the lead quotes it verbatim). A lead message without that
>    quote is not approval — reply asking for it instead of merging.
>    **Follow every step in `edf:feature-end` without skipping — especially lld-sync (Step 1.5)
>    and session log (Step 2). These are mandatory.**

**Draft-PR-first mode:** when the project sets `draft-pr-first: true`, each teammate's
`edf:feature-core` run opens its own early draft PR in its own worktree before reading the
design. They are separate PRs, so opening them in parallel is fine — the lead does nothing extra.

### Step 5: Monitor

Teammates notify the lead automatically when idle (PR created or blocked) — once per state
change. A repeated notification with no new state needs no reply.

If a teammate reports a blocker: relay it to the user without interrupting other teammates.
Do not shut down the team on a single failure.

**Board moves need no user approval.** Moving an item between Todo, In Progress and Blocked
is routine bookkeeping — the lead (or a teammate) does it directly via `tracker.py status`.

**Answer offered actions.** When a teammate offers an action and waits, reply with a yes or
no — a teammate never acts on its own offer without the lead's answer.

### Step 6: Report PRs and wait

When all teammates have reported their PR URLs, summarise:
- Each issue → branch → PR URL
- Any blockers or deferred findings per teammate

**Do NOT send shutdown_request yet.** Teammates stay alive in their panes, waiting for feature-end.

**Shut down each teammate as soon as its feature-end completes** — send its
`shutdown_request` the moment it reports feature-end done, without waiting for the rest of
the wave. An idle, merged teammate only burns context.

When the user runs `edf:feature-end <N>` in the lead pane, forward it to the relevant teammate
via SendMessage: "Please run `edf:feature-end <N>`."

**Human review gate (critical):** The lead MUST NOT send `edf:feature-end` to any teammate
autonomously. Every PR requires human review before merge. The flow is:

1. Teammate reports PR → lead summarises to user
2. User reviews the PR (outside the lead session)
3. User says `edf:feature-end <N>` → lead quotes the message verbatim, then forwards to teammate

**Forwarding gate:** Before forwarding, the lead MUST quote the user's triggering
message verbatim. If it cannot quote an actual user message that explicitly invokes
`edf:feature-end <N>` (or contains equivalent explicit merge approval language),
it MUST NOT forward — wait. This is a self-audit: if you find yourself inventing
the trigger, stop.

**Wave progression after merge:** Once all PRs in a wave have been merged via `edf:feature-end`,
the lead **immediately shuts down that wave's teammates** (parallel `SendMessage` with
`shutdown_request`, then pane cleanup per Step 9's pane-cleanup procedure if applicable) and
then auto-spawns the next wave's teammates — no further user input needed. The human gate is
per-PR (review before merge), not per-wave (no extra approval to start the next wave). Do not
leave completed-wave teammates running while later waves execute.

### Step 7: Final summary

Wait for all teammates to send their "Feature-end complete for #N" messages.

When all are received, summarise:
- Each issue → PR merged → board/issue closed
- Any notes from individual feature-ends (rebases, review fixes, etc.)

**LLD sync check.** Before reporting the team done, confirm each task's wrap-up really ran
lld-sync: its session log (`docs/sessions/*/*-<FEATURE_ID>.md`) must contain
`## LLD Sync report` (feature-end writes it even when it skips, with the reason). List
the tasks whose log is missing it, run `edf:lld-sync <ref>` for each, and commit the LLD edits
before going on. A merged PR with no sync report is the signature of a skipped feature-end.

**Only now** is the team fully done. Individual task board items are handled by `edf:feature-end`.

**If running in `epic` mode**, close the epic itself now that all tasks are shipped:
```bash
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py comment <epic-ref> --body "All tasks shipped. Closing epic."
bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py close <epic-ref>
```

### Step 8: Write the team session log

Write this log only **after all waves are complete** — not after each wave. It captures the
lead's view across the entire run.

Per-teammate `edf:feature-end` logs capture per-issue work, but they miss the **lead's view** —
orchestration decisions, cross-cutting changes, coordination events, and process observations
that span multiple teammates. Write a team session log to capture this *before* shutting
the final wave's teammates down, while context is still fresh.

Path: `docs/sessions/YYYY-MM/YYYY-MM-DD-team-<issues>-<short-slug>.md` (e.g.
`2026-04/2026-04-16-team-223-224-225-comprehension-depth.md`).

Required sections:

- **Issues shipped** — table of issue → story → PR → branch → merged-at.
- **Cross-cutting decisions** — anything that affected multiple teammates (e.g. mid-cycle
  scope changes, framing revisions, shared design choices). Per-issue logs cannot capture
  these — only the team log can.
- **Coordination events** — spawn pattern, blockers relayed, rebases, conflicts, CI flakes,
  protocol deviations, anything where lead intervention shaped the run.
- **What worked / what didn't** — short, candid. Decay fast otherwise.
- **Process notes for `edf:retro`** — explicit hand-off so that the next retrospective can pick
  up these observations without re-deriving them from git.

Keep it concise (one screen typically). The goal is to preserve orchestration context that
would otherwise have to be reconstructed from git, message logs, and PR threads.

### Step 9: Shutdown teammates

**Immediately after writing the team log**, send a shutdown_request to every teammate:
```
SendMessage(to="teammate-<N>", message={"type": "shutdown_request", "reason": "Feature-end complete."})
```
Send all shutdowns in a single message (parallel tool calls). Do not skip this step — teammates
left running consume resources and clutter the user's pane.

Wait for all teammates to acknowledge shutdown (`shutdown_response` with `approve: true`).
If a teammate doesn't respond within 30 seconds, proceed with cleanup anyway.

After acknowledgments, wait 10 seconds for processes to exit, then kill every teammate pane
regardless — some processes hang after acknowledging shutdown (intermittent race):
```bash
tmux kill-pane -t <pane_id>
```
Run all `kill-pane` commands in a single message (parallel tool calls). Sequence:
shutdown_request → wait for ack → wait 10s → kill-pane.

The team config directory is removed automatically when the lead's session ends. Pane
cleanup only applies in split-pane mode (tmux/iTerm2). Find the team config and check for
`pane_id` fields:
```bash
cat ~/.claude/teams/session-*/config.json
```
If no `pane_id` field (in-process mode), there is nothing further to clean up.

**Wave note:** When shutting down a completed wave's teammates before spawning the next
wave (Step 6), follow the same procedure: shutdown_request first, then pane cleanup (if
in split-pane mode) once shutdowns are acknowledged.

## Blocker policy

**Pause and relay to user** if:
- Any issue fails validation (missing design or acceptance criteria)
- A teammate is stuck after 3 attempts on the same error

**Do not pause for:**
- Individual teammate lint/type errors (teammate fixes them)
- PR size slightly over 200 lines (teammate warns in PR, continues)
- One teammate blocked while others are progressing
