🌐 **Languages:** [Português (pt-BR)](./README.md) | **English** | [Español](./README.es.md) | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Star-Topology Multi-Agent Ecosystem

Global, host-agnostic, contract-driven architecture for orchestrating autonomous agents under `~/.gemini/`. It combines **Star-Topology + DAG Fan-Out**, **2-Tier Cognitive Memory (L1 + L2 SQLite FTS5)**, a **Reusable Scripts Library**, a **Universal Quality Pipeline (`dev <-> quality / security / CI`)**, and **Cognitive Auto-Model Routing with Cross-Family Failover**.

---

## 1. Star-Topology Architecture & Zero Law

The runtime uses **Polymorphic Boot** defined in the global constitution ([`GEMINI.md`](./GEMINI.md)):

- **Main Session (`orchestrator`):** Acts strictly as **DAG Scheduler**, **Cognitive Router**, **Single-Writer** for `CORE.md` and `DIRECTORY.tsv`, and executive synthesizer. Operates under **Zero Project I/O** (never reads source code or runs project commands; delegates all discovery to `flash_lite`). Permitted to read only `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md`, and `/tmp/agy-handoffs/` only on `NEED -> orchestrator` escalations or explicit user request.
- **Modular Specialist Agents (Discovered via `DIRECTORY.tsv`):** Invoked via `[SUBAGENT_TASK]`, reading `CORE.md`, `COMMON_INSTRUCTIONS.md`, and their own `AGENT.md` in parallel (plus an optional shared base definition when declaring `EXTENDS: <path>`).
- **Shared Engineering Inheritance (`EXTENDS`):** Development specialist agents can extend a shared base contract enforcing **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Extreme Performance/Volumetry**, **Zero Comments/Docstrings**, **Exhaustive Testing (Unit, Component, Integration + BVA)**, **GoF Patterns On-Demand**, **Doc-Sync Gate**, **Local CI Gate**, and mandatory handoff to quality and security specialist agents.

```mermaid
flowchart LR
    U["User"] --> O["orchestrator (DAG & Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["Generalist Fallback Agent"]
    O -->|"Dev Fan-Out"| DEV["Development Specialist Agents"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Session Reuse / quality_gate.py"| QG["Quality, Security & CI Specialist Agents"]
    QG -->|"Findings (STATUS: NEED)"| DEV
    QG -->|"Approval (STATUS: COMPLETED)"| O
    O -->|"Executive Synthesis"| U
```

### Inviolable Zero Law

1. **Zero Assumptions:** No agent may silently decide on ambiguities in business rules, architecture, contracts/schemas, dependencies, or security; it must emit `STATUS: NEED` (`target_domain: "orchestrator"`) with options and a technical recommendation.
2. **Safe Git:** Absolute prohibition on `git commit`, `git tag`, or `git push` without explicit user authorization in the current turn.
3. **Host-Agnostic Portability & Public Agnosticism (SSOT):** User identity, local host details, and private catalogs of specialist agents or personal projects live exclusively in `CORE.md`, `DIRECTORY.tsv`, and L2 (`archival.db`); static artifacts and public docs (`README*.md`) use only `~/`, dynamic detection (`/etc/os-release`, `command -v`), and generic references to **specialist agents**.
4. **Anti-Amnesia & Claim-Check:** Large outputs and payloads `> 500` chars are written in full to `/tmp/agy-handoffs/`.
5. **Auto-Persistence & Doc-Sync:** User corrections and preferences are persisted immediately to L2 (`mem`) and `AGENT.md` files; ecosystem evolutions keep `README.md`, `README.en.md`, `README.es.md`, and `README.zh-CN.md` synchronized in the same turn.

---

## 2. 2-Tier Memory System (Tier-1 + Tier-2)

| Tier | Artifact / Engine | Budget & Concurrency | Responsibility |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` lines (`mem check-core`); **Single-Writer** (`orchestrator`) | User identity, global invariants, and L2 pointers with 1:1 template parity. |
| **Tier-1 (O(1) Catalog)** | `~/.gemini/agents/DIRECTORY.tsv` | 6-column TSV (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Compact index read only by `orchestrator` for instant routing across specialist agents. |
| **Tier-2 (L2 Engine)** | `~/.gemini/memory/archival.db` + CLI `~/.gemini/memory/mem` | SQLite WAL + FTS5 Schema v3 (`busy_timeout=30000`, parallel-safe locks) | Persistent store with audit history (`memory_history`), provenance, soft-delete, online backup, and `--json`. |

### The 7 Cognitive Memories (`kind`) & `mem` CLI

- **Kinds:** `fact` (facts/configs, default 30d TTL), `learning` (post-fix diagnostics with mandatory `[DEAD-ENDS / TENTATIVAS DESCARTADAS]`), `behavior` (heuristics), `decision` (ADRs), `invariant` (permanent rules), `playbook` (procedures), and **Prospective Memory** (`defer` / `due` / `done`).
- **Key commands:**
  - Hybrid search (BM25 + recency + hits + synonyms): `~/.gemini/memory/mem search "<query>" [--ns <ns>] [--limit 5] [--json]`
  - Exact read and provenance upsert: `mem get <ns> "<topic>" [--json]` | `mem upsert <ns> <kind> "<topic>" "<content>" ["<tags>"] [--ttl <days|none>] [--source "<agent>"] [--confidence <0.0..1.0>]`
  - Audit, versioning, and maintenance: `mem history`, `mem delete` / `mem restore`, `mem gc`, `mem backup`, `mem verify`, `mem recall-error`, `mem link`, `mem syn`, `mem check-core`, `mem promote`, `mem export-md` / `mem import-md`.

---

## 3. Reusable Scripts Library (`~/.gemini/scripts/`)

Host-agnostic structure to avoid reinventing recurring automations:

- **Layout:** `~/.gemini/scripts/{workflows,python,shell}/` with an O(1) index at `~/.gemini/scripts/INDEX.tsv` (`id`, `runner`, `tags`, `args`, `path`, `summary`).
- **`scripts-idx` CLI (`~/.gemini/scripts/scripts-idx`):** Supports `add`, `update`, `remove` (`rm`/`delete`), `search`, `list`, and `validate` (`check`), all supporting `--json` (structured JSON on `stdout` and structured JSON errors on `stderr` preserving exit codes).
- **Workflow `workflows/quality_gate.py`:** `run_workflow` script automating the iterative loop between development specialist agents and quality/security auditors (+ optional CI), accepting `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` by default), and `max_rounds` (`3` by default), returning `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED`, or `EXTERNAL_DOMAIN_NEEDED`.
- **Automatic Hygiene & CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** `python3` utility for safe depth-1 (anti-symlink) pruning of regular files older than 24h (`> 1440` min) in `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), also triggered automatically when writing new handoffs and during `quality_gate.py` runs.
- **Commit Context & CLI `python/git_commit_context.py` (`git-commit-context`):** Single-pass read-only `python3` utility collecting `status -z` (with anomaly detection), SSOT manifests, SemVer tags, filtered diffs (excluding redundant `README.*.md` translations and lockfiles), and masked secret scanning (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), used by version-control specialist agents in the commit fast-path.

---

## 4. Quality Pipeline, Claim-Check & Auto-Model Routing

### Universal Pipeline (`dev <-> quality / security / CI`) & Session Reuse

1. **Post-Change Handoff (`dev -> auditors`):** Development specialist agents finish code, config, infra, or script changes by emitting `STATUS: NEED` to the quality and security specialist agents (and CI when applicable) registered in `DIRECTORY.tsv`, after validating zero comments, SemVer, and the Doc-Sync Gate.
2. **Forensic Return & Session Reuse (`send_message`):** If quality, security, or CI specialist agents report findings, they emit `STATUS: NEED` to `<dev-stack>` with an actionable report. The `orchestrator` keeps the `conversationId` warm for `dev` and auditors via `send_message` or delegates the loop via `run_workflow` using `workflows/quality_gate.py` until all approve with `STATUS: COMPLETED`.
3. **SemVer Ownership & Doc-Sync Gate:** Every functional change/fix/breaking update bumps the SSOT manifest (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile, and manifest-linked `--version`, reporting the suggested `vX.Y.Z` tag (no autonomous commit/tag/push) and updating `README*`, `docs/`, and `CHANGELOG.md` in the same turn.

### M2M Claim-Check Protocol & Scaling Modes

- **`<= 500` chars Envelope + `PAYLOAD_FILE`:** Any `NEED`/`RESULT` exceeding 500 chars or containing reports/evidence writes 100% of raw content to `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` and sends only the short envelope + `PAYLOAD_FILE`. The `orchestrator` forwards `PAYLOAD_FILE` between subagents without reading it. (Version-control specialist agents keep commit/PR messages in `/tmp/` displaying only the literal absolute path.)
- **Routing Metadata:** Required `COMPLEXITY` (`low | medium | high | extreme`) and required `SEVERITY` (`info | low | medium | high | critical`) on quality/security/CI specialist findings.
- **Scaling:** `invoke_subagent` (parallel/orthogonal default), `run_workflow` (massive fan-out, multi-stage pipelines, or `quality_gate.py`), and `/swarm` (peer-to-peer board started only on explicit user invocation, enforcing the same Claim-Check standard).

### Auto-Model Routing & Cross-Family Failover (`429 RESOURCE_EXHAUSTED`)

- **SSOT ([`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)) & Cost-First Rule:** Centralizes the full catalog of 27 native models, effort levels, relative quota cost, multipliers (`1x` for `low` up to `10x–15x+` for `max`), and failover chains. Under the **Cost-First** rule, on any routing ambiguity or tie, always choose the cheapest capable model/tier.

| Cognitive Tier | `invoke_subagent` | Effort Levels | Native Pools & Models (`swarm`) | Automatic `429` Failover |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Low)** | `"flash_lite"` | `low` | Google Pool (`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`) \| Claude 5.5 (`claude-{sonnet,opus}-5-5-low`) | Unified Google Pool (5h + weekly window) $\leftrightarrow$ independent Claude 5.5 pools |
| **Tier 2 (Medium)** | `"flash"` | `medium` (+ `3.8-flash-high`) | Google Pool (`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`) \| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Google Pool $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3 (High)** | `"pro"` | `high` / `xhigh` | Google Pool (`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`) \| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Google Pool $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4 (Frontier)** | `"inherit"` | `xhigh` / `max` | Google Pool (`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`) \| `claude-opus-5-5-high` | Google Pool $\leftrightarrow$ `claude-opus-5-5-high` (or in-place `swarm(action="model", ...)`) |

---

## 5. Modular Specialist Agent Architecture (`DIRECTORY.tsv`)

Beyond `orchestrator`, the ecosystem uses a **pluggable, dynamically discovered specialist agent model** isolated by domain, with zero hardcoded catalogs in public documentation:

- **Dynamic Discovery & Registration (`~/.gemini/agents/DIRECTORY.tsv`):** All local **specialist agents** and project contexts are indexed dynamically in `DIRECTORY.tsv` (6 columns: `domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`, with `kind` in `global | specialist | project`). Only `orchestrator` reads this index on Turn 1 for O(1) routing.
- **Declarative Contract (`AGENT.md`) & Optional Inheritance (`EXTENDS`):** Each specialist agent defines its rules, invariants, and scope in `~/.gemini/agents/<agent-id>/AGENT.md`, optionally extending a shared base via `EXTENDS` and persisting durable knowledge in its L2 namespace via `~/.gemini/memory/mem`.
- **Continuous Evolution & Generalist Fallback:** Tasks without a dedicated domain route to a generalist fallback agent; at the end of every delivery, `orchestrator` evaluates whether new **specialist agents** should be proposed to expand modular coverage.
- **Public Agnosticism Invariant (Zero-Leak):** Versioned public documentation (`README*.md`) and shared core artifacts never expose personal specialist catalogs, specific specialist names, or private project namespaces, keeping a strict boundary between the portable core and local plugins.
