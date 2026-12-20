# /feature-core — Process flowchart

Visual overview of the implementation pipeline. The pressure tier decision at Step 3c routes
into one of two parallel tracks, which converge at Step 5. Agent spawns are purple, decisions
are orange, blocking gates are red.

```mermaid
flowchart TD
    START(["fa:fa-play /feature-core invoked"]) --> S2

    %% ── Shared preamble ──
    subgraph PREAMBLE["Shared Preamble"]
        S2["S2: draft-pr.sh open<br/>early DRAFT PR"] --> S2_CFG{"draft-pr-first?"}
        S2_CFG -->|"off (no-op)"| S3
        S2_CFG -->|"on — PR opened"| S3["S3: Read issue<br/>tracker.py view"]
        S3 --> S3_EPIC{"Epic label?"}
        S3_EPIC -->|"Yes"| STOP_EPIC(["fa:fa-ban Stop: use /feature epic"])
        S3_EPIC -->|"No"| S3_READ["Read referenced docs,<br/>LLDs, source files"]
        S3_READ --> S3A["S3a: Read LLD<br/>External Surfaces table"]
        S3A --> S3A_NEW{"Row is New to repo,<br/>or Unverified?"}
        S3A_NEW -->|"Yes"| S3A_FETCH(("Sub-agent: fetch docs<br/>return compact summary"))
        S3A_FETCH --> S3B
        S3A_NEW -->|"No"| S3B["S3b: List 2-3 approaches,<br/>pick simplest"]
        S3B --> S3B_Q["S3b: Answer 5 LLD challenge<br/>questions in writing<br/>reinvention / simpler / would you / silent-on / sibling"]
        S3B_Q --> S3B_LLD{"Improvement found?"}
        S3B_LLD -->|"Changes AC, contract,<br/>schema, other tasks' files"| STOP_ASK(["fa:fa-ban Stop: ask user"])
        S3B_LLD -->|"AC + contract unchanged<br/>— build your version"| S3B_DEV["Note deviation for<br/>PR Design deviations"]
        S3B_DEV --> S3C
        S3B_LLD -->|"No — keep LLD shape"| S3C["S3c: Classify pressure<br/>Estimate src lines"]
        S3C --> S3C_SEC{"Security-sensitive?<br/>auth / payments / PII /<br/>secrets / external input"}
        S3C_SEC -->|"No"| S3_INTENT
        S3C_SEC -->|"Yes — verification = Standard"| S3_INTENT["Early look + re-run<br/>(only if draft-pr-first):<br/>draft-pr.sh read —<br/>flagged claims? fix docs,<br/>then draft-pr.sh rerun"]
        S3_INTENT --> F3DF["3d: Create session log<br/>Approach rationale<br/>(+ cost table — Full track)"]
    end

    F3DF --> S3E["3e: Spec checklist — one row per verb<br/>and field from the ACs and LLD contract,<br/>+ the 5 design-challenge answers"]
    S3E --> S4A["4a: Pre-implementation reuse search<br/>grep UI components, shared style classes,<br/>helpers + matching kb/anti-patterns.md rules"]
    S4A --> S3C_TIER{"Tier?"}

    %% ── Light track ──
    subgraph LIGHT["Light Track (<30 lines)"]
        L1["4L: Write fix directly"] --> L2["4L: Write 2-5 regression<br/>tests inline"]
        L2 --> L3["4L: Run target test file<br/>bash run-tests.sh ts &lt;test-file&gt;"]
        L3 --> L4["4L: Tick spec checklist<br/>against the real diff"]
    end

    %% ── Full track ──
    subgraph FULL["Full Track (>=30 lines)"]
        S3_BRIEF["4bF: Build brief once<br/>bin/brief-package.sh<br/>-&gt; brief_path"] --> F2(("4bF: Write stubs + test-author agent<br/>(brief_path)")) --> F2_CHK{"3+ observable<br/>properties?"}
        F2_CHK -->|"No"| STOP_SPEC(["fa:fa-ban Escalate to user"])
        F2_CHK -->|"Yes"| F2_CP["Append cost checkpoint<br/>step 4bF: test-author"]
        F2_CP --> F3["4cF: Implement against tests<br/>bash run-tests.sh &lt;test-file&gt;<br/>(direct, no agent)"]
        F3 --> F3_CHK{"Tests pass?"}
        F3_CHK -->|"No"| F3_FIX["Fix implementation"]
        F3_FIX --> F3
        F3_CHK -->|"Yes"| F4["4dF: Tick spec checklist against the real diff<br/>(AC rows: assert the returned value)<br/>+ second challenge pass (LLD omissions)"]
        F4 --> F4_CP["Append cost checkpoint<br/>step 4dF: implementation"]
    end

    S3C_TIER -->|"Light"| L1
    S3C_TIER -->|"Standard / Heavy"| F2

    L4 --> S5
    F4_CP --> S5

    %% ── Verification & diagnostics ──
    subgraph VERIFY["Verification & Diagnostics"]
        S5(("S5: edf:test skill<br/>tests + typecheck + lint")) --> S5_CHK{"All pass?"}
        S5_CHK -->|"No"| S5_FIX["Fix, max 3 attempts"]
        S5_FIX --> S5
        S5_CHK -->|"Yes"| S5_E2E{"e2e-needed.sh<br/>prints run?"}
        S5_E2E -->|"Yes"| S5_E2E_RUN(("edf:test e2e<br/>build + e2e"))
        S5_E2E -->|"No"| S5_AUDIT(("S5: edf:test audit --baseline<br/>PRE-EXISTING passes"))
        S5_E2E_RUN --> S5_AUDIT
        S5_AUDIT --> S5_CP["Append cost checkpoint<br/>step 5: green on attempt N"]
        S5_CP --> S6
        S6["S6: edf:diag (local)<br/>Light: src/ only<br/>Standard: all files"] --> S6_CHK{"Zero findings?"}
        S6_CHK -->|"No"| S6_FIX["Fix -> re-run edf:diag -> re-run S5"]
        S6_FIX --> S6
        S6_CHK -->|"Yes"| S6S["S6: edf:diag sonar (once)<br/>local analysis of changed files:<br/>fix new + top 2 pre-existing"]
        S6S --> S6J["S6: check-justification.py<br/>add Justification: comments<br/>until ok"]
        S6J --> S6_CP["Append cost checkpoint<br/>step 6: diag pass"]
        S6_CP --> S6B_GATE
    end

    S6B_GATE{"Verification level?<br/>(Standard — Full track<br/>or security escalation)"} -->|"Light"| S7_GATE
    S6B_GATE -->|"Standard"| S6B(("S6b: edf:feature-evaluator<br/>(brief_path)"))
    S6B --> S6B_CP["Append cost checkpoint<br/>step 6b: evaluator"]
    S6B_CP --> S6B_V{"Verdict?"}
    S6B_V -->|"PASS"| S7_GATE
    S6B_V -->|"WARNINGS"| S6B_W["Fix quick wins,<br/>note rest in PR"]
    S6B_W --> S7_GATE
    S6B_V -->|"FAIL"| S6B_F["Fix -> re-run S5 + S6"]
    S6B_F --> S6B_REV(("Re-run evaluator, scoped<br/>recheck mode: prior_gaps<br/>+ fix_files only"))
    S6B_REV --> S6B_V2{"Verdict?"}
    S6B_V2 -->|"PASS / WARNINGS"| S7_GATE
    S6B_V2 -->|"FAIL again"| S6B_STOP(["fa:fa-ban Pause and report"])

    %% ── Shared delivery ──
    subgraph DELIVER["Shared Delivery"]
        S7_GATE{"S7 gate:<br/>check-spec-checklist.py<br/>exit code?"} -->|"1: untraced /<br/>dropped AC"| S7_FIX["Fill Done at cells<br/>from the real diff"]
        S7_FIX --> S7_GATE
        S7_GATE -->|"0"| S7["S7: git add & commit"] --> S8_TRACK{"Full track?"}
        S8_TRACK -->|"Light: skip gate"| S8
        S8_TRACK -->|"Standard / Heavy"| S8_GATE{"S8 gate:<br/>check-checkpoints.py<br/>exit code?"}
        S8_GATE -->|"1: missing 4bF / 4dF / 6b"| S8_BACK["Run the missing step(s)<br/>with their checkpoints"]
        S8_BACK --> S8_GATE
        S8_GATE -->|"0 (bulk = warning,<br/>log it)"| S8["S8: git push + create DRAFT PR<br/>(reuse Step 2 draft if present<br/>— create-feature-pr.sh --reuse)"]
        S8 --> S8_DEV{"Design<br/>deviations?"}
        S8_DEV -->|"Yes"| S8_PATCH["Patch PR body"]
        S8_DEV -->|"No"| S8_CP["Append cost checkpoint<br/>step 8: PR link"]
        S8_PATCH --> S8_CP
        S8_CP --> S8B(("S8b: edf:ci-probe<br/>background"))
        S8B --> S9["S9: edf:pr-review<br/>Record REVIEWED_SHA"]
        S9 --> S9_CP["Checkpoint: step 9<br/>(every review, before triage)"]
        S9_CP --> S9_T["Triage findings"]
        S9_T --> S9_B{"Blocker?"}
        S9_B -->|"Yes"| S9_FIX["Fix -> re-run S5 -> commit<br/>(no push yet)"]
        S9_FIX --> S9_SZ["Push once (not per finding)<br/>-> compute fix size:<br/>git diff REVIEWED_SHA..HEAD"]
        S9_SZ --> S9_SZ_CHK{"Fix ≤20 src lines<br/>AND no new files?"}
        S9_SZ_CHK -->|"Yes"| S9_SELF["Lightweight self-check:<br/>confirm findings fixed,<br/>run target test file(s)"]
        S9_SELF --> S9_D
        S9_SZ_CHK -->|"No"| S9RERUN["Re-run edf:pr-review"]
        S9RERUN --> S9_CP
        S9_B -->|"No"| S9_D["Fix or defer<br/>(push once if anything was committed)"]
        S9_D --> S10["S10: Reconcile CI<br/>ci-status.py --wait 9"]
        S10 --> S10_CI{"CI?"}
        S10_CI -->|"pass / none"| S10_RDY["Intent gate (if on): read<br/>comment, resolve flagged claims<br/>→ gh pr ready"]
        S10_RDY --> S10_L["Fidelity ledger gate (if set):<br/>fidelity-ledger.py --wait 9<br/>triage claims + unrequested rows"]
        S10_L --> S10_L_CHK{"Triage changed<br/>code or docs?"}
        S10_L_CHK -->|"No"| S10_OK["Summarize report"]
        S10_L_CHK -->|"Yes (max 2 rounds)"| S10_L_FIX["Commit -> push<br/>re-check CI + ledger"]
        S10_L_FIX --> S10_L
        S10_CI -->|"fail(code)"| S10_F["Fix -> push"]
        S10_F --> S10
        S10_CI -->|"fail(infra)"| S10_W["gh run rerun once<br/>(no code change)"]
        S10_W --> S10_CI
    end

    S10_OK --> S10_CP["Append cost checkpoint<br/>step 10: report done"]
    S10_CP --> DONE(["fa:fa-hand-paper STOP — human reviews PR<br/>and runs /feature-end (never the agent)"])

    %% ── Styles ──
    classDef startend fill:#d4f0d4,stroke:#2d7d2d,color:#1a3a1a
    classDef process fill:#d6e8f7,stroke:#2d5f8a,color:#1a2f44
    classDef agent fill:#e8d6f7,stroke:#6b2d8a,color:#2d1a3a
    classDef decision fill:#f7eed6,stroke:#8a6d2d,color:#443a1a
    classDef stop fill:#f7d6d6,stroke:#8a2d2d,color:#441a1a

    class START,DONE startend
    class S3,S3_READ,S3_BRIEF,S3A,S3B,S3B_Q,S3B_DEV,S3C,F3DF,S3E,S4A,S2,S3_INTENT,L1,L2,L3,L4,F2_CP,F3,F3_FIX,F4,F4_CP,S5_CP,S6,S6_FIX,S6S,S6J,S6_CP,S6B_CP,S6B_W,S6B_F,S7,S8,S8_BACK,S8_CP,S8_PATCH,S9,S9_T,S9_D,S9_CP,S9_FIX,S9_SZ,S9_SELF,S9RERUN,S7_FIX,S10,S10_F,S10_RDY,S10_L,S10_L_FIX,S10_OK,S10_CP,S10_W process
    class S3A_FETCH,S8B,F2,S5,S5_E2E_RUN,S5_AUDIT,S6B,S6B_REV agent
    class S3_EPIC,S3A_NEW,S3B_LLD,S3C_SEC,S3C_TIER,S2_CFG,F2_CHK,F3_CHK,S5_CHK,S5_E2E,S6_CHK,S6B_GATE,S6B_V,S6B_V2,S8_DEV,S8_TRACK,S8_GATE,S7_GATE,S9_B,S9_SZ_CHK,S10_CI,S10_L_CHK decision
    class STOP_EPIC,STOP_SPEC,STOP_ASK,S6B_STOP stop
```
