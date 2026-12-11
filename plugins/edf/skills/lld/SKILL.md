---
name: lld
description: Generate Low-Level Design documents for implementation plan sections. Produces LLDs with implementation-level detail, file paths, internal types, and task breakdowns. Use for preparing a phase or section before implementation.
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent, Skill, WebFetch, WebSearch
---

# Low-Level Design — Generation Skill

Generates implementation-ready Low-Level Design documents from the implementation plan and high-level design.

## Arguments

`$ARGUMENTS` determines the scope:

- **Epic mode** (e.g., `epic 45`, `epic <number>`): Generate **one LLD per epic** containing one Part B section per task. This is the primary mode for new work. Reads the epic issue, identifies tasks, and produces `docs/design/v{N}/lld-<epic-id>-<short-name>.md`.
- **Phase mode** (e.g., `phase2`, `phase 2`): Generate LLDs for ALL sections in the phase. Legacy mode for existing phase-based work.
- **Section mode** (e.g., `2.3`, `2.1`): Regenerate or refine a single section's LLD. Use after reviewing phase output.
- **No arguments**: Ask the user which epic, phase, or section to target.
- **`--non-interactive`** (optional, with epic mode): Skip the Step 1 overview and confirmation. Used by `/architect` when it calls `/lld` — the parent skill already obtained user approval on the batch. Example: `epic 462 v12 --non-interactive`.

A [flowchart.md](flowchart.md) companion file visualises this pipeline. Update it when changing mode routing, quality gates, or the self-critique/review loop.

## Process

### Step 0: Resolve version

Determine the version slug `v<N>` from `$ARGUMENTS` or by asking the user (e.g. `epic 45 v11` ⇒ `v11`). All version-scoped paths derive from it:

- Requirements: `docs/requirements/v<N>-requirements.md`
- High-level design: `docs/design/v<N>/v<N>-design.md`
- Implementation plan: newest match for `docs/plans/*-v<N>-*.md` (use `ls -t` if multiple)

If any of these are missing, stop and ask. Do not guess.

### Step 0b: Read context

**Always read first (both modes):** `kb/architecture.md` — the curated catalogue of reusable helpers, types, and composition roots (API composition pattern section). The LLD must reference kb entries by import path in its "Reused helpers — DO NOT re-implement" table at the top of Part B; code samples elsewhere must call reusable helpers by name, never inline their bodies. If a topic in scope is not yet covered by kb/architecture.md, flag it as an Open Question AND add a `## kb/ additions` block at the end of Part B with a ready-to-paste entry matching the kb's own section structure and format. The implementer copies this block into kb/architecture.md as part of the PR — no separate follow-up, no format inference.

`/architect` now calls `/lld` directly (see `--non-interactive` flag) rather than duplicating LLD generation inline.

**Epic mode:**

1. Read the epic issue: `bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <epic-ref>` (its `children` lists the tasks). Extract the task list and scope.
2. For each task issue, read the issue body: `bash ${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh ${CLAUDE_PLUGIN_ROOT}/bin/tracker.py view <task-ref>`.
3. Read the resolved HLD. Identify relevant sections.
4. Read existing LLDs in `docs/design/` (search recursively — old LLDs are flat, new ones are in `v{N}/` folders) to understand the established format and avoid duplication.
5. Read relevant ADRs from `docs/adr/`.
6. Read the resolved requirements file.
7. Read existing source code in `src/` to understand what already exists.

**Phase mode:**

1. Read the resolved implementation plan. Extract all sections for the target phase.
2. Read the resolved HLD. Identify which L4 contract sections are relevant.
3. Read existing LLDs in `docs/design/` (search recursively — old LLDs are flat, new ones are in `v{N}/` folders) to understand the established format and avoid duplication.
4. Read relevant ADRs from `docs/adr/` referenced by the phase sections.
5. Read the resolved requirements file for the stories referenced.
6. Read existing source code in `src/` to understand what already exists.

### Step 0c: Optional context brief via subagent

For large epics (≥ 4 tasks, or touching ≥ 3 layers), delegate context-gathering to the `feature-dev:code-explorer` agent **instead of** doing the reads above directly. Hand it: the epic/task issue numbers, the resolved doc paths, and the scope summary. Ask it to return a structured brief:

- HLD sections in scope (with anchors)
- Existing LLDs that overlap or constrain this work
- Existing `src/` files/modules already implementing parts of this scope (with paths)
- Existing helpers/types/services that should be reused (not re-implemented)
- ADRs that bind decisions
- Open questions the LLD must surface

Keep the brief in your context; do not re-read the underlying files unless the brief points to a specific section you need verbatim. This keeps the main context clean for the actual design work.

For small epics (1–3 tasks, single layer), skip the subagent and read directly.

### Step 1: Overview (epic mode or phase mode)

**When `--non-interactive` is set:** skip this step. Proceed directly to Step 2 (Generate LLD). The calling skill already obtained user approval.

**Otherwise,** before generating individual LLDs, produce a brief analysis for the user:

- List all sections in the phase with their inferred layers (DB / BE / FE)
- Identify cross-cutting concerns (e.g., auth touches DB + BE + FE)
- Identify dependency ordering (e.g., 2.1 DB schema must exist before 2.2 auth)
- Identify shared foundations (e.g., types used across multiple sections)
- Propose which sections need a full LLD vs which are sufficiently covered by the HLD

Present this overview and **wait for user confirmation** before generating the LLD files.

### Step 2: Generate LLD

**Writing:** follow `${CLAUDE_PLUGIN_ROOT}/skills/shared/doc-writing.md` — concise, never thin. Template sections whose "when required" signal is absent are omitted, not filled.

**Epic mode:** Generate **one file per epic**, with one Part B section per task within it. File naming: `docs/design/v{N}/lld-<epic-id>-<short-name>.md` where `<epic-id>` is the canonical epic identifier (format: `v<N>-e<X>` for top-level epics, `v<N>-e<X>-<Y>` for nested epics) and `<short-name>` is a lower-kebab-case domain phrase. Reuse the convention of existing LLDs in `docs/design/`.

**Deriving `<short-name>`:** take the epic title's distinguishing nouns and reduce to a 1–3-word lower-kebab phrase that names the domain concept. Drop filler words (the, a, and, of, for), version prefixes (`v<N>-`), epic-id prefixes (`e<N>-`), and process verbs (build, implement, add). Generic example: epic title *"V<N> E<X> — <Domain Concept>"* → `<domain-concept>`. The short-name must be unique among existing LLDs for this version (`docs/design/v{N}/`).

**Phase mode:** Generate a **single file per phase** containing all sections. Each implementation plan section becomes a top-level heading within the file. File naming: `docs/design/v{N}/lld-phase-<N>-<short-name>.md`.

**Stable LLD anchors (per ADR-0026):** every Part B section heading must be preceded by an HTML anchor:

```markdown
<a id="LLD-<epic-id>-<section-slug>"></a>

### B.<N> — Task T<N>.<M>: <Section title>
```

- Format: `LLD-<epic-id>-<section-slug>` — uppercase `LLD-` prefix, the epic identifier as in the file name, then a section slug.
- `<section-slug>` is lower-kebab-case of the Part B section heading (e.g. `schema`, `create-api`, `pending-queue`). It must be unique within the file.
- Emit anchors only on Part B section headings — not on Part A, not on the document title, not on sub-sub-headings inside a section.
- On collision, append `-2`, `-3` and add an HTML comment explaining the collision.
- **Scope:** pilot epics only (those tagged for the structured-prompt rollout). Existing LLDs are not retrofitted unless the Stage 7 retro promotes the convention project-wide.

**Layer inference rules** — determine which layers a section needs by examining its content:
- **DB**: Mentions tables, migrations, RLS, schema, database functions, seed data
- **BE**: Mentions API routes, middleware, server-side logic, webhooks, services, ports/adapters
- **FE**: Mentions pages, components, UI, forms, navigation, client-side state

**DRY principle** — do NOT duplicate content from the HLD. Instead:
- Reference HLD sections by link: `See [v<N>-design.md §<X.Y>](v<N>-design.md#<X.Y>-<section-anchor>)`
- Only add implementation-level detail the HLD does not contain: file paths, internal function signatures, component trees, state machines, error handling strategies, internal types not in the public contract

**Visual specifications (FE sections)** — when a section includes a Frontend layer,
check for existing HTML wireframes in `docs/design/v{N}/` (`vis-<screen>.html`) that
match the screen or page. If found:
1. Open each wireframe in Playwright and capture screenshots for each state
   (loading, error, empty, success, and any edge cases from BDD specs).
2. Save screenshots to `docs/design/v{N}/vis-<screen>-<state>.png`.
3. Populate the Visual Specifications table in Part A with the screen name,
   wireframe link, states shown, REQ- anchors, and HLD component references.
4. Embed the screenshots below the table.

If the LLD refines visual details (e.g. a new state discovered during LLD that
wasn't in the requirements wireframe), update the HTML wireframe and capture new
screenshots.

If no wireframe exists for an FE section, flag it as a gap — the requirements
review gate should have caught this, but if it didn't, surface it to the human
rather than proceeding without a visual reference.

**Diagram generation rules** — when producing diagrams for Part A, apply the rules below.
[`template.md`](template.md) is the single source of truth for the *values*: its gate table,
canonical palette table, role tie-break, support matrix and path form are normative. Read them
there and apply them — never restate them here or in the generated LLD. What follows is the
*generation logic* only.

**Co-versioning.** Every template feature has a corresponding generation rule below. Add a
feature to the template and you add its rule here in the same change; if a rule names a
template section that no longer exists, the rule is stale — reread the template rather than
guessing. Copying a template value into a rule is the failure this prevents: the copy stays
correct until the template changes, and then nothing flags it.

1. **Type selection — select diagram types by content signal, not by habit.** For each
   section, apply the template's *Behavioural Flows* gate table, matching each row's
   "When required — content signal" against what the section actually does. Decide from
   content, not from the section title or from what the previous section used.
   `sequenceDiagram` is the unconditional primary; a section that trips no other row gets it
   alone. The signal to look for, in short: `erDiagram` — an entity-graph change;
   `stateDiagram-v2` — a non-trivial UI transition; `flowchart TD` — a multi-condition branch;
   `classDiagram` — a module-boundary change. Those four labels are a lookup key, not the
   gate: read the exact condition, and its "When optional" counterpart, from the table.

   *Worked example — type selection.*

   ```text
   Section adds a webhook_deliveries table with an FK to orders, and retries
   failed deliveries on a backoff schedule.
   → erDiagram        — trips "adds a table or an FK relationship"
   → stateDiagram-v2  — trips "at least one transition is non-trivial" (retry from error)
   → flowchart        — not emitted: one branch point, below the two-condition gate
   Emit: sequenceDiagram (primary) + erDiagram + stateDiagram-v2.
   ```

2. **Palette — exactly one class per participant.** Take fill values from the template's
   canonical palette table; never write a hex value outside a syntax-demonstration snippet.
   Where a participant matches more than one role, resolve it with the template's role
   tie-break instead of assigning two classes — a second `class` on the same node silently
   overwrites the first, so the diagram never reports the rule was ignored.
   Repeat in every diagram the `classDef` lines that diagram uses: a `classDef` is fence-local
   and does not carry over into the next fenced block, so a `class` naming a role the current
   block never defined renders unstyled, with no error and no warning.

   *Worked example — palette.*

   ```text
   PaymentGateway is new code (role: new) that calls a third-party API (role: external).
   Tie-break: external outranks new → one class, not two:  class PaymentGateway external
   ```

3. **Link emission — follow the support matrix.** Apply the template's *Support matrix* as
   written. `flowchart` and `classDiagram` take `click X href "<target>" _self`.
   `stateDiagram-v2` takes the same directive without _self — the _self target is a parse
   error there.
   `erDiagram` and `sequenceDiagram` — emit nothing, in any form: a `click` is fatal to the
   whole sequence diagram, and a silent no-op on an entity diagram. Do not emit the
   sequence-diagram `link` directive either — it parses, but the section's Structural Overview
   already provides the click path, so it is a second navigation surface to maintain.
   - **Order.** Emit each `click` after the declaration of the node it names. Placed before,
     it is silently dropped in `classDiagram` and `flowchart`: the diagram renders with no
     anchors at all, and looks exactly like one that never carried links.
   - **Existing source file** → a document-relative path. The base is the LLD's own directory,
     so `..` segments are permitted and normally required. No leading slash. The path must
     resolve inside `design-root` (declared in `kb/file-map.md`) and name a file that exists —
     confirm with the Step 0c brief or a grep, because a wrong path 404s silently.
   - **Component specified in Part B of this document** → `#LLD-<epic-id>-<section-slug>`,
     matching its `<a id>` exactly, case-sensitive. A fragment with no target is a silent
     no-op.
   - A participant wrapping both existing and new behaviour links to the existing file — the
     reviewer wants the current state first.
   - A `classDiagram` identifier cannot contain `/`. Keep the module path visible with a
     display label instead.

   *Worked example — link emission.* Both target forms, and the display label:

   ```mermaid
   classDiagram
       class EngineScoring["engine/scoring"]
       class PayoutApi["api/payouts"]
       EngineScoring --> PayoutApi
       click EngineScoring href "../../../src/engine/scoring.ts" _self
       click PayoutApi href "#LLD-v1-e2-payout-api" _self
   ```

   The same two participants in this section's `sequenceDiagram` carry no link of either kind:
   a `click` there is a fatal parse error, and `link` is redundant with the click path above.

4. **Annotation — annotate every trust boundary.** One `Note` per boundary the flow crosses
   (authZ check, input validation, external service call, error propagation), adjacent to the
   interaction it governs. State the mechanism and the rejection behaviour, comma separated. A
   semicolon in `Note` text is a parse error — it terminates the note and takes the diagram
   with it, so use a comma or an em dash. A reviewer reading the diagram should get the
   security and validation story without cross-referencing the prose.

   *Worked example — annotation.*

   ```mermaid
   sequenceDiagram
       participant API
       participant DB
       API->>DB: select order rows
       Note over API,DB: RLS on tenant_id enforces the read, a cross-tenant<br/>row returns empty rather than 403
   ```

5. **Decompose long sequence diagrams.** If a diagram exceeds ~12 interactions,
   split into: a top-level flow (showing the main path), plus separate detail
   diagrams for the error path and any async/webhook side paths. Link between
   them with prose: "See error-path detail below."

6. **Mermaid syntax.** Wrap labels containing punctuation or special characters in quotes.
   Link targets are bare — a path or fragment with no trailing punctuation and no URL scheme.
   Mermaid's sanitizer strips every unrecognised scheme in every diagram type, so a
   custom-scheme href never reaches the DOM and the link silently does nothing.

**Section mode** (`/lld 2.3`): Update the relevant section within the existing phase LLD file rather than creating a new file.

**Cross-cutting LLDs** (e.g., `lld-artefact-pipeline.md`) remain as standalone files when they span multiple phases or cover a topic orthogonal to the phase structure.

### Step 2.5: Self-critique pass

After producing the draft LLD (or each LLD in epic mode), run a critical re-read against the checklist below **before** moving to task breakdown. For each item that fails, fix the LLD in place. Do not skip — write the checklist results inline as a temporary "Critique" comment block, then remove it once issues are addressed.

Be adversarial. The goal is to find the gaps a future `/feature` run will fall into, not to pat yourself on the back.

- **Necessity gate — every branch names a reachable scenario.** For every `alt`/`else`/fallback/alternative branch in a behavioural flow or decision chain, name the concrete input state that reaches it. A branch whose triggering scenario cannot be named is defensive-only — remove it and let that case fail loudly rather than resolve to a wrong target. Fallback chains accrete during design discussion; each branch makes the behaviour less predictable and costs tests, and "cover everything just in case" is what turns a three-branch chain into a ten-branch one.
- **Acceptance ↔ BDD ↔ Invariant coverage.** Does every Acceptance Criterion map to at least one BDD spec? Does every Invariant have a `Verification` method that is *executable* (test, type check, grep, lint) — not "code review" or "manual check"?
- **Internal decomposition is concrete.** For every non-trivial route or component, is every function/class/helper named with a signature? "Service does X" is a failure — name `serviceFn(ctx, params): Promise<T>` and its private helpers.
- **Type contracts match the DB.** For any type referencing a DB column or enum, did I confirm the LLD type matches the canonical DB-types source in this project (e.g. generated types from the DB schema, ORM-generated types, or hand-authored DB type modules)? Mismatches cause casts and workarounds downstream.
- **External API surfaces verified against docs.** For every concrete claim about a *third-party* surface the LLD did not read from this repo — SDK/library config shapes, function or hook signatures, cloud-provider resource arguments, query-language or IaC semantics — did I verify it against the official documentation with `WebFetch`/`WebSearch` rather than recalling it from memory? Author and reviewer both reason from training knowledge, which can be confidently wrong in a way that stays internally consistent, so a second read does not catch it. Cite the doc URL next to the claim, and record the surface in the External Surfaces table. If a surface genuinely cannot be verified, mark it inline as `> **Unverified — recall-based:**` and set its `Verified` column to `Unverified`. Scope this to surfaces the implementing `/feature` agent codes directly against — do not chase every transitive dependency.
- **Delivery assumptions checked against `kb/anti-patterns.md` — a contradiction is a blocker.** For every third-party delivery the design relies on (webhooks, queues, event streams, callbacks), list what it assumes about retries, redelivery, duplicates and ordering. Read `kb/anti-patterns.md` (skip if absent) for rules on those topics. If the LLD contradicts one — e.g. assumes exactly-once or in-order delivery where the kb records at-least-once or unordered — it is a **blocker**: fix the design (idempotency key, dedupe, ordering tolerance) before Step 2.6, or raise it under "Open questions" if fixing changes scope. Never carry the contradiction into task breakdown.
- **External Surfaces table complete.** Does Part B open with an `## External Surfaces` table listing *every* surface whose contract is defined outside this repo, each with a pinned version, constraint, or dated revision? Surfaces with no dependency-manifest entry (an MCP or OAuth spec revision, a webhook payload format) are the easiest to omit and the worst to omit — nothing downstream can recover a version for them.
- **`New to repo` decided by grep, not memory.** Did I actually grep for prior use of each surface? The column gates doc-reading during implementation and research at PR review, so a wrong `No` silently disables both. When unsure, mark `Yes` — the cost is one doc read, paid once per surface for the life of the repo.
- **Prompt economy (verbatim LLM prompt text).** Does this LLD include verbatim text destined for an LLM system prompt (instructions, worked examples, field descriptions, output format rules)? If so, run a short prompt-economy pass before marking the section ready: (a) check for internally contradictory logical wording — e.g. "strictly greater than or equal to" mixes a strict and a non-strict comparator and will confuse both the LLM and the reviewer; (b) check for non-functional meta-commentary — dates, review-attribution text, rationale for why an example was rejected — this adds token cost on every generation call and provides zero signal to the LLM; (c) verify every referenced source and test file path exists in the repo. These defects are cheap to fix in the LLD but expensive to rework post-PR: each one doubles the pre-PR cost of the feature.
- **Data-access completeness.** For every new or changed query, list the columns it filters, joins and sorts on. Does the LLD specify an index for each on any table that can grow beyond a trivial size (and say "no index needed — small/bounded table" where it does not)? Are uniqueness, NOT NULL and foreign-key constraints stated, and are unbounded reads paginated or limited? An omitted index is invisible to every downstream check — tests, evaluator and conformance review all measure against the LLD — so the implementing `/feature` agent can only catch it by its own judgement. Do not rely on that.
- **DB privilege level annotated.** For every DB function, is the privilege level explicitly stated (e.g. `SECURITY DEFINER` vs `SECURITY INVOKER` in PostgreSQL, or the project's equivalent)? The project's DB function conventions — including privilege, volatility, and search-path — should be recorded in `kb/architecture.md`. Missing privilege on functions that read restricted tables causes runtime permission errors (#792).
- **Test seams.** Do not introduce HTTP-injection seams (e.g. `fetchImpl?: typeof fetch`) in `*Deps` interfaces — use the project's HTTP-mocking convention as declared in CLAUDE.md (e.g. MSW for TypeScript, `respx` for Python). Only inject genuine behavioural dependencies (auth-token providers, clocks, ID generators).
- **Task sizing.** Does each task plausibly fit in < 200 lines of diff? If unsure, split. Tasks > 200 lines are the single biggest cause of bad `/feature` runs.
- **No HLD duplication.** Is anything in Part B copy-pasted from the HLD? Replace with a link.
- **Open decisions surfaced.** Are there design questions still unresolved that the LLD silently picks a side on? List them at the top of the LLD as "Open questions" and flag to the user — do not decide in the LLD.
- **Layer placement.** For each behaviour, is it in the right layer (DB constraint vs API guard vs UI guard)? Defence-in-depth is fine but the *primary* enforcement layer must be explicit.
- **Sibling conformance.** For every file in the "Files to create" list, name the existing module it most resembles and check that its placement and export shape match. Compare against the *parent directory*, not just `kb/architecture.md`: where do its peers live, and are they factories, classes, free functions or hooks? A new `src/lib/memory/query-log.ts` exporting free functions is wrong when every peer under `src/lib/supabase/` exports a `create*Repository(db)` factory returning an interface — even though nothing else in the repo does its specific job. A reuse check asks "is this behaviour already implemented?"; this asks "is this shaped like the code around it?", and only the second catches a second data-access style. If the design departs from the sibling shape deliberately, say so and why.
- **Attack surface / STRIDE-lite.** For each flow crossing a trust boundary or handling untrusted input, state the enforcement point for: injection (SQL/NoSQL/command/HTML), authZ (ownership/RLS on reads and writes), secrets (never in code/logs/URLs), error leakage, SSRF (server-side fetch of client-supplied URLs). No threat without a stated enforcement point.
- **Diagram parse checks — run these FIRST; they gate every diagram check below.** A diagram
  that fails to parse renders as nothing, so a navigability finding against it names the wrong
  defect. Check each fenced block for the four cases measured against the pinned Mermaid
  version:
  - A `click` directive in a `sequenceDiagram` — fatal, it takes the whole diagram down.
  - A `_self` target on a `stateDiagram-v2` `click` — the directive is supported there, the
    `_self` argument is not.
  - A `/` inside a `classDiagram` identifier — keep the module path visible with a display
    label instead.
  - A `;` inside `Note` text — it terminates the note and fails the diagram; use a comma or an
    em dash.
  If a diagram fails any of these, report the offending block — by diagram type and line — and
  **stop assessing that diagram**. Do not report navigability, path, palette or annotation
  findings against a diagram that does not render.
- **Diagram navigability** (only once every diagram parses). Scope: `flowchart`,
  `classDiagram`, `stateDiagram-v2`. The other two types carry no links by design —
  `sequenceDiagram` and `erDiagram` participants are reached through the Structural Overview,
  so their absence of links is not a finding. Within the scoped types, is every participant
  navigable? A participant with no link is a fix — no dead labels. Name the participant that
  lacks one.
- **Link path form.** Is every path-valued link target document-relative, with no leading
  slash, resolving inside `design-root` (declared in `kb/file-map.md`)? `..` segments are
  expected — the base is the LLD's own directory. Name the offending path.
- **Link target exists** — a separate check, deliberately. Does each resolved path name a file
  that actually exists? A path that escapes `design-root` still resolves on the author's own
  machine, so form and existence cannot be collapsed into one check without passing locally and
  failing for every other reader. Confirm with a grep or the Step 0c brief; a wrong path 404s
  silently. Name the offending path.
- **Link fragments resolve.** Does every `#LLD-` fragment match a Part B `<a id>` in this
  document exactly, case-sensitive? A fragment with no target is a silent no-op — no scroll, no
  error. Name the offending fragment.
- **Diagram palette applied.** Is the palette definition block present and fenced as `text`? A
  bare `mermaid` fence holding only `classDef` lines is not a valid diagram and fails to
  render. Within each diagram: does every participant matching a defined role carry that role's
  class, exactly one class each, and does the block repeat the `classDef` lines it uses? A
  `classDef` is fence-local, so a `class` naming a role the block never defined applies no
  styling, with no error. Name the participant and the role. (Measured on the pinned version: a
  `classDef` in a `classDiagram` applies no styling even when correctly declared, unlike
  `flowchart` and `stateDiagram-v2`. Consistent class assignment is still required for review,
  but an unstyled `classDiagram` is not an authoring defect — do not report it as one.)
- **Trust-boundary annotations.** Does every interaction crossing a trust boundary — authZ
  check, input validation, external service call, error propagation — carry an adjacent `Note`
  stating the mechanism? A reviewer should get the security and validation story from the
  diagram alone. Name the interaction that is missing one.

> **Report format for the diagram checks:** name the specific participant, path, fragment,
> interaction or diagram type at fault. "Diagram could be improved" is not a finding — it gives
> the author nothing to fix and hides whether the check ran at all.

- **Error paths.** Is there at least one BDD spec per non-trivial error case, or did I only spec the happy path?
- **Waste pass.** Run the self-edit pass in `doc-writing.md`: cut restated HLD/ADR/template content (link instead), prose that narrates a diagram, constraints repeated across Purpose/Invariants/ACs/Tasks, and N/A sections. Then confirm every contract, invariant, AC, and error case is still present.
- **Reused helpers table is mandatory.** Read kb/architecture.md and list every catalogued helper whose layer matches the section: backend (auth, context, validation, DB clients), frontend (shared UI components, design tokens, client-side hooks), database (migration helpers, RLS patterns). Add the "Reused helpers — DO NOT re-implement" table to Part B.0 listing each helper, its import path, and what re-implementing pattern it replaces. Code samples must call helpers by name — not inline the equivalent logic (no raw queries against access-controlled tables). The table at B.0 is the agent's first stop before any implementation code. If no helper covers the exact shape needed, note it and propose extending an existing helper or adding a new one in the `## kb/ additions` block.
- **Reinvention check — does the design rebuild what the repo already has?** For each new module, helper, component, type or utility the design specifies, grep `src/` (beyond the `kb/architecture.md` catalogue) for an existing implementation that already covers it. A design that specifies a new reader/parser/writer/component re-implementing an existing one is the duplication this check exists to catch: reference the existing one in the Reused helpers table instead, and drop the new building block. Catching it here costs one grep; letting it reach `/feature` costs a rework cycle — this is the design-time counterpart to feature-core's Step 3b "reinvents something in the repo?" challenge.
- **Single RPC write per response.** For any endpoint that persists data, does the flow use exactly one RPC call to write all related rows? Multiple sequential writes to the same table within one request are a race-condition risk and waste DB round-trips (#788).
- **Performance at design time.** Is every non-trivial data path's round-trip / network-call count bounded — no N+1, no unbounded loop baked into the design? If the requirement implies latency, throughput, or a bulk path, does the design state a budget or batch size? Apply the project's efficiency convention.
- **Visual specs populated (FE sections).** For every section with a Frontend layer, does Part A have a Visual Specifications subsection with a populated table and screenshots? Flag sections where FE work is described but no visual reference exists.
### Step 2.6: Automated LLD review

After the self-critique pass, launch the `edf:lld-review` agent as an independent
second pair of eyes:

```
Agent({subagent_type: "edf:lld-review", description: "Review LLD design", prompt: "lld_path: docs/design/v{N}/lld-<epic-id>-<short-name>.md\nrequirements_path: docs/requirements/<version>-requirements.md\nhld_path: docs/design/v{N}/<version>-design.md\nkb_architecture_path: kb/architecture.md\nissue_context: epic <number>"})
```

Triage findings by tier:

**Tier 1 (design quality):**
- **block** — unjustified deviation from best practices, violated constraint,
  security or performance gap a /feature agent would bake into implementation.
  Fix before Step 3.
- **warn** — over-engineering concern, unstated trade-off. Present to human;
  authoring agent applies judgment.

**Tier 2 (mechanical completeness):**
- **block** — broken file path, unverifiable invariant, contract gap. Fix
  before Step 3.
- **warn** — missing helper reuse table, happy-path-only section. Fix quick
  wins; note the rest.

Re-run self-critique + review after fixing blockers. Do not proceed to Step 3
until clean.

### Step 3: Task breakdown

The LLD ends with a single `## Tasks` section covering all sections in the phase. Tasks should be:

- Concrete and implementable in a single PR (target < 200 lines)
- Ordered by dependency (earlier tasks unblock later ones)
- Sized appropriately — split large work, combine trivial items
- Written with enough context for the `/feature` skill to pick them up

Each task entry follows this format:

```markdown
### Task N: [Short title]

**Issue title:** [Title for the GitHub issue]
**Layer:** DB | BE | FE
**Depends on:** Task M (if any), or — (no dependencies)
**Stories:** [requirement story numbers]
**HLD reference:** [link to relevant HLD section — only when this version's HLD (`docs/design/v<N>/v<N>-design.md`) exists; otherwise omit the line. Never fall back to an older version's HLD.]

**What:** [1-2 sentences on what to implement]

**Acceptance criteria:**
- [ ] [Concrete, testable criterion]
- [ ] [Another criterion]

**BDD specs:**
```
describe('[context]')
  it('[behaviour]')
```

**Files to create/modify:**
- `src/path/to/file.ts` — [what this file does]
```

### Step 3b: Execution order

After defining all tasks, produce an **Execution Order** section that makes parallelism
explicit. This section has two parts:

1. **Dependency DAG** — a mermaid `graph LR` showing which tasks block which. This is the
   primary visual for human reviewers.

2. **Execution waves table** — groups tasks into numbered waves. All tasks within a wave
   can run in parallel; a wave starts only after all predecessor waves complete. This is
   the primary artifact for `/feature-team`.

```markdown
## Execution Order

### Dependency DAG

` ` `mermaid
graph LR
  T1[Task 1: Schema migration] --> T3[Task 3: Service layer]
  T2[Task 2: Auth helper] --> T4[Task 4: API route]
  T3 --> T4
  T3 --> T5[Task 5: Webhook handler]
` ` `

### Execution Waves

| Wave | Tasks | Blocked by | Notes |
|------|-------|------------|-------|
| 1 | Task 1, Task 2 | — | No dependencies — start immediately, parallelisable |
| 2 | Task 3 | Wave 1 (Task 1) | |
| 3 | Task 4, Task 5 | Wave 2 (Task 3) | Parallelisable — no shared files |
```

**Rules for wave assignment:**

- A task with no `Depends on` goes into Wave 1.
- A task whose dependencies are all in Wave N goes into Wave N+1.
- Tasks in the same wave must not modify the same files (otherwise they cannot run in parallel safely). If two otherwise-independent tasks share files, place the smaller one in the next wave and note the reason.
- If all tasks are sequential (each depends on the previous), there is one task per wave — still produce the table for consistency.

### Step 3c: Coverage manifest (epic mode, pilot epics only)

After the LLD is generated, write a coverage manifest at
`docs/design/v{N}/coverage-<epic-id>.yaml` linking requirements stories to LLD sections.

Schema:

```yaml
epic: <epic-id>
entries:
  - req: REQ-<epic-slug>-<story-slug>
    lld: lld-<epic-id>-<short-name>.md#LLD-<epic-id>-<section-slug>
    issue: null      # GitHub issue number; populated by /feature-end
    files: []        # populated by /feature-end after merge
    status: Approved # Draft | Approved | Implemented | Revised
    lld_revision: r1 # latest LLD revision shipped; bumped by /lld-sync
```

**Valid statuses and who sets them:**

| Status | Meaning | Set by |
|--------|---------|--------|
| `Draft` | Story deferred — no implementing LLD section yet | `/lld` at creation |
| `Approved` | LLD written, not yet implemented | `/lld` at creation |
| `Implemented` | PR merged, `files:` populated | `/feature-end` after merge |
| `Revised` | LLD corrected post-implementation (regression or design gap found) | `/lld-sync` on LLD patch |

Rules:

- One entry per REQ- anchor in the pilot epic's requirements doc. Read REQ- anchors with
  `grep -o 'id="REQ-[^"]*"' docs/requirements/v*-requirements.md`.
- The `lld:` value points at the Part B section that satisfies the story. If a story is
  satisfied across multiple sections, pick the primary one and note the others in a YAML
  comment.
- Initial `files: []` and `status: Approved` — `/feature-end` populates them at merge time.
- If a story has no implementing LLD section yet (deferred or carried by a future task),
  emit the entry with `lld: null` and `status: Draft`, and flag it in the Step 1 overview.
- Do NOT add fields outside the schema. `fix_issue:`, `fix_pr:`, and similar are not valid. Use YAML comments for notes.
- Do NOT invent status values — `Regression`, `Pending`, etc. are not valid. Use `Revised` + a comment when an LLD is corrected.

**Verify before exit:**

1. Every REQ- anchor in the requirements doc has a manifest row.
2. Every non-null `lld:` value resolves to an actual `<a id="LLD-...">` anchor in the named file
   (`grep -F 'id="<anchor>"' <file>`).
3. The manifest is committed alongside the LLD files in the same change.

### Step 4: Cross-references (epic mode and phase mode)

Add a `## Cross-References` section at the end of the phase LLD (before Tasks) noting:
- **Internal dependencies** between sections within this phase (as anchor links)
- **External dependencies** on other phase LLDs or cross-cutting LLDs (as file links)
- **Shared types or interfaces** that span multiple sections

## LLD Template

The full template — Document Control, Part A (Purpose / Behavioural Flows / Structural Overview / Invariants / Acceptance / BDD / HLD coverage), Part B (Database / Backend / Frontend with internal decomposition), Cross-References, Tasks, and Execution Order — lives in [`template.md`](template.md). Read it once at the start of a run and follow it verbatim. Do not paraphrase from memory.

Key points the template encodes (do not violate):

- **Two parts.** Part A is reviewer-readable and self-contained; Part B is for the `/feature` agent and adds file paths, types, function signatures, and internal decomposition.
- **Contiguous parts — never interleave.** All Part A blocks (`## N.k [Section Name]`) are emitted together under the `# Part A` heading; all Part B blocks (`## N.k [Section Name] — Implementation`) follow under the `# Part B` heading. Each section number appears exactly twice — a Part A block and a Part B block. Do not emit a section's Part A + Part B content in one place; finish all Part A blocks before starting Part B.
- **Diagrams are required**, not decorative — sequence diagram per non-trivial flow, classDiagram per new module boundary.
- **Invariants** must each have an executable verification method.
- **Internal decomposition** names every function ≥ a few lines with its signature, before implementation begins.


## Guidelines

- The LLD is an **implementation guide**, not a design discussion. Decisions should already be made in the HLD and ADRs. If you find an undecided question, flag it to the user rather than deciding in the LLD.
- **Part A is the shared foundation.** Both the human reviewer and the implementing agent read Part A. For the reviewer, it is sufficient on its own to build theory. For the agent, it provides the conceptual model that Part B's details depend on. Part A must be self-contained: a reviewer who reads only Part A should understand what the feature does, how the parts interact, what must always be true, and how success is verified.
- **Part B extends Part A with implementation precision.** The `/feature` agent reads both parts. Part B adds file paths, types, function signatures, and decomposition rules. A human reviewer may scan Part B for completeness but does not need to review it line-by-line.
- **Diagrams are not optional decoration.** Sequence diagrams and structural overviews are primary review artefacts. Generate them whenever the "when required" conditions are met. Use mermaid syntax so they render in GitHub and editors.
- **Invariants must be verifiable.** Every invariant needs a verification method (test, type check, grep, lint rule). If you cannot state how to verify it, it is not an invariant — it is a wish.
- **Concise, never thin** — per `doc-writing.md`. LLD length tracks decisions and contracts, not template sections; a docs-only or single-file change gets a short LLD.
- Task granularity: each task should be completable in one `/feature` cycle. If a task would produce > 200 lines of changes, split it.
- BDD specs in tasks should be concrete enough for the `/feature` skill to write tests directly from them.
- Use British English in all documentation.
- **No HTTP-injection seams in dependency interfaces.** Do not add `fetchImpl?: typeof fetch` (or equivalents) to `*Deps` interfaces as a test seam — use the project's HTTP-mocking convention instead (typically MSW or its equivalent; check the project's CLAUDE.md / testing docs). Only inject real behavioural dependencies (auth-token providers, clocks, ID generators).
