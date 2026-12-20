# Conventions

File naming and path conventions. Referenced by EDF skills.

| Concept | Pattern |
|---|---|
| test-suffix | <!-- e.g. `.test.ts` --> |
| test-path | <!-- e.g. `tests/<area>/<unit>.test.ts` --> |
| eval-test-path | <!-- e.g. `tests/evaluation/<slug>.eval.test.ts` --> |
| e2e-dir | <!-- e.g. `tests/e2e/` --> |
| e2e-trigger-paths | <!-- e.g. `src/app/**`, `src/components/**` — E2E runs only when a changed file matches; blank = always run --> |
| fixture-dir | <!-- e.g. `tests/fixtures/` --> |
| helper-dir | <!-- e.g. `tests/helpers/` --> |

## Schema & migrations

`schema-is-declarative` distinguishes two workflows:

- `true` — `schema-dir` is the source of truth and migrations are generated from it. All four concepts below are required.
- blank/false — migrations are hand-authored directly in `migration-dir`. Only `migration-dir` (in file-map) is required; the commands below are not used.

| Concept | Pattern |
|---|---|
| schema-is-declarative | <!-- e.g. `true` --> |
| migration-generate-cmd | <!-- e.g. `npx supabase db diff -f <name>` (declarative only) --> |
| db-reset-cmd | <!-- e.g. `npx supabase db reset` --> |
| migration-verify-cmd | <!-- e.g. `npx supabase db reset && npx supabase db diff` — must produce empty output (declarative only) --> |

## Intent check (draft-PR-first mode)

Off by default. `draft-pr-first: true` makes `feature-core` open a draft PR *before*
implementation so an intent check (e.g. FCS V46) can run while the design is still cheap
to fix. The other two keys only matter when the mode is on.

| Concept | Pattern |
|---|---|
| draft-pr-first | <!-- e.g. `true` (blank/false = off) --> |
| intent-comment-marker | <!-- substring identifying the intent comment among PR comments, e.g. `fcs-intent-check` --> |
| intent-rerun-marker | <!-- head-commit-message marker that re-runs the check (default `[check intent]`) --> |

## Fidelity ledger (FCS)

Off by default. Setting `fidelity-comment-marker` makes `feature-core` read FCS's
fidelity ledger at Step 10 once the PR is ready, triage the forward ledger (claims not
fully realised) and the reverse ledger (unrequested behaviour), and push fixes.

| Concept | Pattern |
|---|---|
| fidelity-comment-marker | <!-- substring identifying the fidelity ledger comment among PR comments, e.g. `fcs-fidelity-ledger` --> |
