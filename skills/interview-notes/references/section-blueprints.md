# Section Blueprints for Interview Notes

Reusable structural blueprints for `NOTES.md`, `NOTES1.md`, and `NOTES2.md`. Include only sections that apply to the codebase; omit irrelevant ones without padding.

---

## 1. `NOTES.md` — Architecture Reference Blueprint

### Header & Navigation
- Title + 1-sentence scope note.
- Citation convention callout: state the `startLine:endLine:filepath` format used for snippets and link any companion docs (`README.md`, test README, stress/benchmark README).
- **Table of Contents** with anchor links to every numbered section.

### Core Sections (in order)

1. **API / Interface & Wire-Contract Design**
   - **Design principles table**: `Principle | How it shows up`.
   - **Surface tree**: compact ASCII diagram of all client-facing entrypoints, protocols, ports, and auth modes.
   - **Per-surface tables**:
     - HTTP/REST: `Method | Path | Auth | Purpose`, request/response shapes, static-vs-dynamic route ordering notes.
     - Bidirectional realtime (WS / RPC / streams): `Client → server` (`type | Payload | Effect`), `Server → client` (`type | When`), close/error codes, and channel splits (e.g. streams vs datagrams).
     - Read-only / event streams (SSE / webhooks): connection steps, event filter rules, caching/buffering headers.
   - **Auth matrix**: `Surface | Auth`.
   - **Interview one-liner** blockquote summarizing the API split.

2. **System Architecture & Entry Point**
   - **Component diagram** (ASCII or Mermaid) showing clients, runtime processes, ports/protocols, internal modules, stores (with key/table names), and persistence paths.
   - **Key design decisions table**: `Decision | Why`.
   - **Entry point & lifecycle snippet** (`startLine:endLine:filepath`): router/command wiring, middleware, startup initialization, background task spawn, graceful shutdown.

3. **Tech Stack, Core Module Deep-Dives & Configuration**
   - **Tech stack table**: `Layer | Technology | Role in this project`.
   - **Module Deep-Dives** (pick the 1–3 load-bearing libraries/protocols interviewers probe most):
     1. Core fundamentals & guarantees (protocol semantics, algorithm/wire format, mathematical invariants).
     2. Key primitives table: `Primitive / Class | Role & Responsibilities`.
     3. Exact project usage: numbered flow + short code snippet (`startLine:endLine:filepath`).
     4. Interview talking points (comparisons, encoding choices, fast-path optimizations).
   - **All settings table**: `Setting | Default | Purpose` + loader pattern snippet (e.g. `@lru_cache`, env precedence).

4. **Data Model & Auth / Trust Boundaries**
   - **Schema**: tables/collections, columns, constraints, indexes, FKs/cascades, nullability rationale, and secure key/ID generation snippet.
   - **Auth & authz flow**: numbered login/token flow, token claims/algorithm/expiry, client storage & transport nuance (header vs query param vs cookie), server-side enforcement layers, and any moderation/approval workflow.

5. **Core Flow, State/Storage & Concurrency**
   - **Lifecycle walkthrough**: numbered steps + grounded snippets for admission control/caps, session registration & heartbeats, echo/loop prevention, join handshake, hot path, and disconnect cleanup.
   - **Store / Cache Architecture**: key/schema table (`Key pattern | Type | TTL | Purpose`), append/write path vs replay/read path, compaction/checkpointing, **all durability paths** (e.g. periodic background persist vs final flush with `Operation | When | Cache state after | DB state`), and batching/coalescing.
   - **Horizontal scaling**: how stateless workers coordinate across processes/containers and caveats of the chosen bus.
   - **Async & background workers**: connection pools, CPU offload (`to_thread`/worker pools), lifespan loops, cancellation on shutdown.

6. **Testing & Performance**
   - Test pyramid summary (fakes/mocks vs live deps, test count, runner), coverage table (`Area | Key tests` naming real test functions), **measured stress/benchmark numbers** (if present), and an explicit **"Not covered"** boundary list.

7. **Theoretical Concepts & Common "Walk Me Through..." Scripts**
   - Quick comparison tables for core theory touched by the project (e.g. CRDT vs OT, CAP applied, transport comparisons, JWT trade-offs, scaling-beyond-this-design table).
   - **Rehearsable walkthrough answers** (4–6 numbered steps each) for canonical prompts:
     - "What happens when [primary user action occurs]?"
     - "How do you persist / ensure durability?"
     - "How would you deploy this?"
     - "What would you improve next?"

8. **File Map, Glossary & One-Page Day-Of Cheat Sheet**
   - **File map**: `File | Responsibility`.
   - **Glossary**: `Term | Meaning`.
   - **One-page cheat sheet**: single compact monospace block (`Auth:`, `Write:`, `Read:`, `Storage:`, `Persist:`, `Broadcast:`, `Scale:`, `Limits:`, `Caveats:`) for 60-second pre-interview review.

9. **Architectural Trade-offs ("Why This, Not That?")**
   - Pairwise comparisons for every major choice (transport, primary DB, broker/bus, sync/consistency strategy, framework, auth, access control).
   - **Summary matrix**: `Decision | Chosen | Main reason`.
   - **Verbal framing pattern**: `Context → Option A vs B → What we chose (tie to code) → What would change our mind`.

10. **Bottlenecks We Hit — Deep Dive** (when git history, docs, or tests document real issues fixed)
    - **Post-fix architecture diagram** (Mermaid).
    - **Summary table**: `# | Bottleneck | Trigger | Impact | Fix | Proof (test or metric)`.
    - Per-bottleneck card: **Before → After → One-liner / analogy**. When reproducible benchmarks exist, include a **baseline-vs-optimized table** (multi-profile if available), the exact reproduce command, and why any tuned threshold/interval sits at the diminishing-returns knee. Close with a 1-sentence interview summary.

---

## 2. `NOTES1.md` — Concepts Deep-Dive Blueprint

### Header & Navigation
- Title + 1-line framing ("Focused deep-dives into systems concepts this codebase actually implements") + link to `NOTES.md` + **Table of Contents**.

### Per-Concept 5-Part Structure
Apply this exact shape to every concept actually present in the codebase:
1. **General explanation**: 1–2 sentences defining the concept cleanly.
2. **How this project uses it**: mapping table (`Layer/Piece | Role`) and/or compact ASCII/Mermaid flow diagram showing the exact path.
3. **Code path**: `startLine:endLine:filepath` snippets covering **both** sides of the mechanism (e.g. write path + read/recovery path, producer + consumer, lease + sweeper).
4. **Why it matters / tradeoff**: comparison table or explicit failure/durability gap and when it stops being sufficient.
5. **One-sentence summary**: bold blockquote (`> **...**`) for instant recall.

### Concept Taxonomy (scan the codebase; include only what exists)
- **Write-ahead log (hot append log vs cold checkpoint)** & dual durability paths (periodic persist vs final flush).
- **Conflict resolution / replication** (CRDT, OT, LWW, CAS/optimistic locking).
- **Stateless workers + Pub/Sub or broker fan-out** (avoiding sticky sessions).
- **Log compaction / snapshotting + distributed locks** (`SET NX EX`, fencing/TTL caveats).
- **Dirty-bit / write-behind / eventual consistency window**.
- **Soft state: TTL leases + heartbeats + background sweeper** (vs brittle `INCR`/`DECR` counters).
- **Fan-out amplification mitigation** (micro-batching, coalescing, debouncing).
- **Connection multiplexing & lock-free $O(1)$ fan-out** (shared broker socket per worker + bounded ring buffer + `Event`/condition swap vs. per-client queues that risk silent `QueueFull` data loss).
- **Subscribe-before-snapshot ordering** (capturing stream watermark before reading cold/merged state to prevent join-time missed events, relying on idempotent replay).
- **Echo / loop filtering** (sender/connection IDs, origin tags).
- **Capability-based access vs RBAC** (unauthenticated capability tokens vs identity-bound permissions).
- **Transport separation** (reliable streams vs unreliable datagrams, bidirectional write vs unidirectional read).
- **Admission control / room caps / backpressure**.
- **CPU offload from async event loops** (`asyncio.to_thread`, worker processes).

### Closing Sections
- **Store / Key / Resource Catalog**: `Key or Table pattern | Type / TTL | Purpose | Related concept (§)`.
- **Concepts Not Present (Honest Boundaries)**: `Concept | Status here` table listing patterns an interviewer might assume exist (e.g. CAS/version columns, formal rate limiting, strong consistency, durable replay, key rotation, sharding/multi-region) so the candidate never bluffs.
- **Interview closer**: 1 concise blockquote tying all implemented concepts into a single cohesive pitch.

---

## 3. `NOTES2.md` — Interviewer Q&A Gauntlet Blueprint

### Header
- Title + **Practice instruction**: *"Don't memorize answers word-for-word. Read each one, then locate the exact line of code in the repo. Any line you can't find is what to study next."*

### Q&A Themes (25–40 questions total)
Group `**Q:**` / `**A:**` pairs under clear themed sections:
1. **Core Domain & Algorithm** (e.g. CRDT/consistency/data model internals, snapshot vs diff, compaction).
2. **Transport / Protocol Layer** (why dual or chosen protocols, handshake & timeout fallback, reliability matching, TLS/infra operational downsides).
3. **Broker / Cache / Horizontal Scaling** (stateless workers vs in-memory state, sticky sessions, dependency outage behavior + HA vs sharding path, missed-message recovery).
4. **Primary Database / Persistence** (storage format choice, flush timing & data-loss window, write amplification vs write-behind).
5. **Auth & Access Control** (server-side vs UI enforcement, transport-level isolation, token storage/XSS/CORS trade-offs).
6. **Concurrency, Limits & Failure Modes** (non-atomic check-then-act races, subscribe-before-snapshot ordering races, slow-consumer eviction vs. silent data loss, mid-operation drops & reconciliation, reconnect/backoff + thundering-herd jitter).
7. **Testing, Benchmarks & Scale Limits** (measured baseline vs. optimized numbers, how tuned intervals/thresholds were chosen via diminishing-returns sweeps, 10× load failure point, untested production gaps).
8. **Big-Picture Design Critique** ("If rebuilding tomorrow, what would you cut/change?", "Was [complex tech X] actually worth it?").

### 3-Part Depth Inside Technical / Failure / Race Answers
Structure concrete engineering answers with three explicit layers:
1. **Current Implementation**: exact file, function, line/constant, and cross-layer flow (client → server → store/DB → client reconciliation).
2. **Race / Failure / Security Analysis**: name the exact bug, TOCTOU window, SPoF, or leakage vector honestly.
3. **Production Hardening**: specific fix (e.g. atomic Lua script `SADD`+`SCARD`, exponential backoff with full jitter, Redis Sentinel for HA vs sharded Cluster by entity ID, short-lived scoped tokens).

### Required Deep-Dive Closing Sections
Include two dedicated synthesis sections at the end of `NOTES2.md` tailored to THIS codebase:

1. **Architectural Scaling, Bottlenecks & Async Offload**
   - **Scaling Pattern**: name the core pattern (e.g. *Stateless Relay with Pub/Sub Backing*).
   - **Tiered Bottleneck Ladder with First-Principles Math** (e.g. ~10× / ~100× / ~1000× or 10k → 100k → 1M users), decomposing **each layer**:
     - *Application Layer*: per-connection memory/FD math (e.g. `~50 KB/conn × N`), event-loop context-switch CPU ceiling.
     - *Relay / Broker Layer*: single-thread ops/sec ceiling vs message rate (`N` users × msgs/sec), network egress saturation.
     - *Persistence Layer*: disk IOPS, WAL fsync latency, index updates, row-level lock contention.
   - **Message Queues — When and Which One?**: contrast current fire-and-forget bus vs **durable streaming log** (e.g. Kafka for replay/audit/event-sourcing) vs **task queue** (e.g. RabbitMQ/Celery for heavy non-realtime exports/jobs).

2. **Real-Time Observability, Monitoring & Cost Strategy**
   - **Layer-by-layer telemetry** mapped directly to the bottlenecks above:
     - *Application*: event-loop lag / thread-pool queue histogram, active connection gauge, sampled distributed trace propagation across transport → bus → receiver.
     - *Relay / Broker*: pinned single-thread CPU utilization (not aggregate host CPU), active channels/topics (detecting leaks), network bits/sec.
     - *Persistence*: WAL disk queue length & write latency, row-level lock wait count.
   - **Build vs. Managed Trade-off & Pricing Traps**:
     - Self-hosted (OTel → Prometheus + Grafana) vs managed APM (e.g. Datadog): explain **time-to-ship vs. operational cost**.
     - Call out **cardinality explosions** (never tag metrics with unbounded IDs like `doc_id` or `user_id` — use finite dimensions like `instance`, `region`, `error_type`) and **high-frequency span volume** (mitigate with head-based sampling, e.g. `0.1%–1%`, on realtime messages).
