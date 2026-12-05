---
name: interview-notes
description: >-
  Use when the user asks to create or update interview notes, prep docs, system
  design notes, or "NOTES files" (NOTES.md, NOTES1.md, NOTES2.md) for a codebase,
  or wants to prepare to explain and defend a project's architecture in an interview.
---

# Interview Notes Generator

Act as a Staff Software Engineer preparing a candidate to defend THIS codebase in a senior system design / backend interview. Produce three grounded markdown files at the repository root (unless the user specifies another location):

- **`NOTES.md`** — Architecture reference ("what & how")
- **`NOTES1.md`** — CS & distributed-systems concepts deep-dive ("why it works")
- **`NOTES2.md`** — Adversarial interviewer Q&A, scaling math & observability

**REQUIRED REFERENCE:** Before drafting, read `references/section-blueprints.md` in this skill directory for the exact per-file section templates, table schemas, concept taxonomy, scaling-math ladder, and observability checklist.

## Inputs to Check First

Note any user-supplied options (ask only if genuinely ambiguous):
- **Focus area**: specific directories/components to emphasize.
- **Benchmarks**: paths to stress/benchmark results to cite.
- **Versions/rewrites**: multiple implementations to compare.
- **Target level**: new grad / senior / staff (controls Q&A depth; default: senior).
- **Output location**: default repo root. If files already exist, run **Sync-Update Mode** (below) rather than overwriting user-written content; ask if unsure.

## Sync-Update Mode (when `NOTES*.md` already exist)

When updating existing notes after code changes, refactors, or new benchmarks:
1. Run `git log --stat -n 15` (and `git diff` if uncommitted) to capture every added, renamed, or deleted file, config default, test, and benchmark.
2. Grep all existing `NOTES*.md` for every deleted/renamed path, symbol, or old test count so **zero stale references** remain.
3. Propagate every architectural change across **all cross-cutting surfaces**:
   - `NOTES.md`: affected section + Config table + Mermaid/ASCII diagram + Testing count/table + File Map + Glossary + One-Page Cheat Sheet + Bottlenecks table & card.
   - `NOTES1.md`: update moved code citations, add any new systems concept (5-part anatomy), update TOC and Interview Closer.
   - `NOTES2.md`: add grounded Q&As defending each new design choice, ordering invariant (e.g. subscribe-before-snapshot), and empirically tuned constant.

## Step 1 — Discovery (mandatory, before writing)

Inventory the codebase by actually reading the code (for large repos, fan out survey work to a research subagent):

1. Entry points, dependency manifests (`pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`, …), config/env vars with defaults, `README.md`, and companion docs.
2. Data models, schemas/migrations, storage layers (DB, cache/KV, queues, files), and exact key/table patterns.
3. Interfaces & wire contracts: HTTP routes (note ordering/auth), RPC, WebSocket/WebTransport frames & close codes, SSE, CLI, scheduled jobs.
4. Core domain flow end-to-end: client → server → store/bus → cross-instance fan-out → persistence → client reconciliation.
5. Concurrency model, background workers, locks, leases/heartbeats, batching, CPU offload, error handling, shutdown.
6. Tests (unit/integration fakes vs live deps), benchmarks, stress scripts, and recorded metrics.
7. Git history (`git log --oneline -n 50`, notable diffs) and comments revealing bugs fixed, design changes, or bottlenecks.

Only document what exists. Omit sections that don't apply — never pad.

## Step 2 — Write the Three Files

Follow the exact blueprints in `references/section-blueprints.md`:

### `NOTES.md` — Architecture Reference
Include a Table of Contents, `startLine:endLine:filepath` citation convention, and companion doc links, then cover applicable sections:
1. **API / Interface & Wire-Contract Design**: design principles, surface ASCII tree, endpoint & bidirectional wire-protocol tables, close/error codes, auth matrix, and an interview one-liner.
2. **System Architecture & Entry Point**: component diagram (ASCII/Mermaid), key design decisions table, entry-point wiring & lifespan snippet.
3. **Tech Stack, Core Module Deep-Dives & Config**: stack table; deep-dives on 1–3 load-bearing libraries/protocols (fundamentals, primitives table, code usage, talking points); full settings table with defaults.
4. **Data Model & Auth / Trust Boundaries**: entities/constraints/indexes, token claims/storage/delivery nuances, server-side vs UI enforcement, moderation/approval flows.
5. **Core Flow, Store Architecture & Concurrency**: step-by-step lifecycle snippets, cache/store key schema, write-vs-read paths, compaction, dual durability paths (periodic persist vs final flush), horizontal Pub/Sub, async/CPU offload.
6. **Testing & Performance**: coverage table naming real tests, measured stress/benchmark numbers, explicit **"Not covered"** list.
7. **Theoretical Comparisons & Walk-Through Scripts**: theory tables + rehearsable numbered answers ("What happens when a user...", "How do you persist...", "How would you deploy...", "What next?").
8. **File Map, Glossary & One-Page Cheat Sheet**: rapid day-of monospace summary block.
9. **Architectural Trade-offs ("Why This, Not That?")**: pairwise comparisons + summary matrix + 4-part framing (`Context → A vs B → Chosen → What changes our mind`).
10. **Bottlenecks We Hit** (when real fixes exist in history/docs): post-fix Mermaid diagram, `Bottleneck | Trigger | Impact | Fix | Proof` table, `Before → After → Analogy` cards.

### `NOTES1.md` — Concepts Deep-Dive
Include a Table of Contents and cover every applicable CS/distributed-systems concept using the **5-part anatomy**:
1. General explanation.
2. How this project uses it (mapping table and/or ASCII/Mermaid flow).
3. Code path (`startLine:endLine:filepath` covering both write/producer and read/recovery/cleanup sides).
4. Why it matters / trade-off & breaking point.
5. One-sentence summary (`> **...**`).

Close with a **Store / Key Catalog** (`Key/Table | Type/TTL | Purpose | Concept §`), **"Concepts Not Present"** (`Concept | Status here` honest boundaries table), and a 1-paragraph **Interview Closer**.

### `NOTES2.md` — Interviewer Q&A Gauntlet
Start with the practice note (*don't memorize verbatim — trace each answer to the exact line of code*). Write **25–40 themed Q&As** (`**Q:**` / `**A:**`) where technical/failure/concurrency answers explicitly separate:
- **Current Implementation** (exact files, functions, constants, client↔server recovery flow)
- **Race / Failure / Security Analysis** (TOCTOU windows, SPoF, token/XSS risks)
- **Production Hardening** (atomic Lua/transactions, exponential backoff + full jitter, HA vs sharding)

Include candid meta-critique questions (what to cut/change; whether complex tech choices paid off) and close with two required synthesis sections:
- **Architectural Scaling, Bottlenecks & Message Queues**: tiered quantitative math (e.g. 10×/100×/1000× or 10k/100k/1M) decomposing **App (RAM/FD/event loop) → Relay/Broker (single-thread CPU/bandwidth) → Persistence (disk IOPS/WAL/locks)**, plus when to add a streaming log vs task queue.
- **Observability, Monitoring & Cost Strategy**: layer-by-layer telemetry (event-loop lag, active sockets, sampled traces, broker single-thread CPU, WAL I/O, lock waits) plus build-vs-managed trade-offs (**cardinality explosions** from unbounded IDs and **APM span volume** solved via head-based sampling).

## Quality Rules (all files)

- **Grounded**: cite real files, line ranges (`startLine:endLine:filepath`), functions, types, and config defaults. Never invent components, metrics, or history.
- **Empirical evidence**: whenever a benchmark or stress test exists, cite the exact reproduce command, a baseline-vs-optimized table, and why tuned constants sit at the diminishing-returns knee.
- Every major decision gets a **"why this, not that"** and states **what would change your mind**.
- Explicitly separate **implemented** vs **inferred** vs **suggested improvement**.
- Prefer tables, ASCII/Mermaid diagrams, and short code snippets over walls of prose.
- Use clickable file links where the environment supports them.

## Step 3 — Self-Verification (before finishing)

1. **Zero-stale-reference check**: grep `NOTES*.md` for any deleted/renamed files, old module names, or outdated test counts — confirm 0 stale hits.
2. **Citation spot-check**: verify a sample of `startLine:endLine:filepath` citations, functions, tests, and config keys exist at the cited locations.
3. **Cross-file alignment**: confirm every major bottleneck or new component added to `NOTES.md` is reflected in its File Map + One-Page Cheat Sheet, in `NOTES1.md` (if a distinct systems pattern), and in `NOTES2.md` (at least one adversarial Q&A).
4. **No filler**: confirm every quoted number comes from code defaults, test output, or benchmarks (or is explicitly labeled as first-principles rough math), and delete generic prose that could describe any project.
5. Report to the user: files written/updated, sections omitted (and why), and any areas where the code was ambiguous.
