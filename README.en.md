🌐 **Languages:** [Português (pt-BR)](./README.md) | **English** | [Español](./README.es.md) | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Star-Topology Multi-Agent Ecosystem

Global, host-agnostic, contract-driven architecture for orchestrating autonomous agents under `~/.gemini/`. It combines **Star-Topology + DAG Fan-Out**, **2-Tier Cognitive Memory (L1 + L2 SQLite FTS5)**, a **Reusable Scripts Library**, a **Universal Quality Pipeline (`dev <-> qa / appsec / ci-cd`)**, and **Cognitive Auto-Model Routing with Cross-Family Failover**.

---

## 1. Star-Topology Architecture & Zero Law

The runtime uses **Polymorphic Boot** defined in the global constitution ([`GEMINI.md`](./GEMINI.md)):

- **Main Session (`orchestrator`):** Acts strictly as **DAG Scheduler**, **Cognitive Router**, **Single-Writer** for `CORE.md` and `DIRECTORY.tsv`, and executive synthesizer. Operates under **Zero Project I/O** (never reads source code or runs project commands; delegates all discovery to `flash_lite`). Permitted to read only `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md`, and `/tmp/agy-handoffs/` only on `NEED -> orchestrator` escalations or explicit user request.
- **22 Specialist Agents + `agent-dev-base` Inheritance:** Invoked via `[SUBAGENT_TASK]`, reading `CORE.md`, `COMMON_INSTRUCTIONS.md`, and their `AGENT.md` in parallel (plus [`agent-dev-base/AGENT.md`](./agents/agent-dev-base/AGENT.md) when declaring `EXTENDS: agent-dev-base`).
- **Abstract Base `agent-dev-base`:** Enforces **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Extreme Performance/Volumetry**, **Zero Comments/Docstrings** (`~/.gemini/tools/check-zero-comments` gate), **Exhaustive Testing (Unit, Component, Integration + BVA)**, **GoF Patterns On-Demand**, **Doc-Sync Gate**, **Local CI Gate** (`zizmor`, `actionlint`, 1:1 workflow parity), and mandatory `dev -> ["qa", "appsec"]` handoff.

```mermaid
flowchart LR
    U["User"] --> O["orchestrator (DAG & Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["agent-default"]
    O -->|"Dev Fan-Out"| DEV["Dev Specialists (EXTENDS: agent-dev-base)"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Session Reuse / quality_gate.py"| QG["agent-qa + agent-appsec + agent-ci-cd"]
    QG -->|"Findings (STATUS: NEED)"| DEV
    QG -->|"Approval (STATUS: COMPLETED)"| O
    O -->|"Executive Synthesis"| U
```

### Inviolable Zero Law

1. **Zero Assumptions:** No agent may silently decide on ambiguities in business rules, architecture, contracts/schemas, dependencies, or security; it must emit `STATUS: NEED` (`target_domain: "orchestrator"`) with options and a technical recommendation.
2. **Safe Git:** Absolute prohibition on `git commit`, `git tag`, or `git push` without explicit user authorization in the current turn.
3. **Host-Agnostic Portability (SSOT):** User identity and local host details live exclusively in `CORE.md` and L2 (`archival.db`); static artifacts use only `~/` and dynamic detection (`/etc/os-release`, `command -v`).
4. **Anti-Amnesia & Claim-Check:** Large outputs and payloads `> 500` chars are written in full to `/tmp/agy-handoffs/`.
5. **Auto-Persistence & Doc-Sync:** User corrections and preferences are persisted immediately to L2 (`mem`) and `AGENT.md` files; ecosystem evolutions keep `README.md`, `README.en.md`, `README.es.md`, and `README.zh-CN.md` synchronized in the same turn.

---

## 2. 2-Tier Memory System (Tier-1 + Tier-2)

| Tier | Artifact / Engine | Budget & Concurrency | Responsibility |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` lines (`mem check-core`); **Single-Writer** (`orchestrator`) | User identity, global invariants, and L2 pointers with 1:1 template parity. |
| **Tier-1 (O(1) Catalog)** | `~/.gemini/agents/DIRECTORY.tsv` | 6-column TSV (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Compact index read only by `orchestrator` for instant specialist routing. |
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
- **Workflow `workflows/quality_gate.py`:** `run_workflow` script automating the iterative `dev <-> qa / appsec` (+ optional `ci-cd`) loop, accepting `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` by default), and `max_rounds` (`3` by default), returning `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED`, or `EXTERNAL_DOMAIN_NEEDED`.
- **Automatic Hygiene & CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** `python3` utility for safe depth-1 (anti-symlink) pruning of regular files older than 24h (`> 1440` min) in `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), also triggered automatically when writing new handoffs and during `quality_gate.py` runs.
- **Commit Context & CLI `python/git_commit_context.py` (`git-commit-context`):** Single-pass read-only `python3` utility collecting `status -z` (with anomaly detection), SSOT manifests, SemVer tags, filtered diffs (excluding redundant `README.*.md` translations and lockfiles), and masked secret scanning (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), used by `agent-git` in its commit fast-path.

---

## 4. Quality Pipeline, Claim-Check & Auto-Model Routing

### Universal Pipeline (`dev <-> qa / appsec / ci-cd`) & Session Reuse

1. **Post-Change Handoff (`dev -> ["qa", "appsec"]`):** Development agents (`EXTENDS: agent-dev-base`) finish code, config, infra, or script changes by emitting `STATUS: NEED` to `["qa", "appsec"]` (or `["qa", "appsec", "ci-cd"]` when applicable), after validating `check-zero-comments`, SemVer, and the Doc-Sync Gate.
2. **Forensic Return & Session Reuse (`send_message`):** If `agent-qa`, `agent-appsec`, or `agent-ci-cd` reports findings, it emits `STATUS: NEED` to `<dev-stack>` with an actionable report. The `orchestrator` keeps the `conversationId` warm for `dev` and auditors via `send_message` or delegates the loop via `run_workflow` using `workflows/quality_gate.py` until all approve with `STATUS: COMPLETED`.
3. **SemVer Ownership & Doc-Sync Gate:** Every functional change/fix/breaking update bumps the SSOT manifest (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile, and manifest-linked `--version`, reporting the suggested `vX.Y.Z` tag (no autonomous commit/tag/push) and updating `README*`, `docs/`, and `CHANGELOG.md` in the same turn.

### M2M Claim-Check Protocol & Scaling Modes

- **`<= 500` chars Envelope + `PAYLOAD_FILE`:** Any `NEED`/`RESULT` exceeding 500 chars or containing reports/evidence writes 100% of raw content to `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` and sends only the short envelope + `PAYLOAD_FILE`. The `orchestrator` forwards `PAYLOAD_FILE` between subagents without reading it. (`agent-git` keeps commit/PR messages in `/tmp/` displaying only the literal absolute path.)
- **Routing Metadata:** Required `COMPLEXITY` (`low | medium | high | extreme`) and `SEVERITY` (`info | low | medium | high | critical`) on `qa`/`appsec`/`ci-cd` findings.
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

## 5. Complete Catalog of the 22 Specialist Agents (`DIRECTORY.tsv`)

Beyond `orchestrator` and the abstract base `agent-dev-base`, the ecosystem includes **22 registered specialists**:

| Domain (`domain`) | Definition (`AGENT.md`) | Inheritance (`extends`) | L2 Namespace / Topics | Summary Scope |
| :--- | :--- | :--- | :--- | :--- |
| `default` | [`agent-default`](./agents/agent-default/AGENT.md) | `-` | `default` | Generalist fallback (Shell, Linux, Python/scripts, Web Search, `mem init` bootstrap). |
| `git` | [`agent-git`](./agents/agent-git/AGENT.md) | `-` | `git` (`commit-message-3-blocks`, `commit-semver-audit`, etc.) | 3-block commit messages and 4-block PRs written to `/tmp/` (literal path only) + SSOT SemVer audit; read-only. |
| `ts-mcp` | [`agent-ts-mcp`](./agents/agent-ts-mcp/AGENT.md) | `dev-base` | `ts-mcp` (`architecture-and-mcp-invariants`) | TypeScript/Node.js engineering, MCP servers/clients, CLIs, Ports & Adapters, `Result` algebra, and evidence provenance. |
| `android-re` | [`agent-android-re`](./agents/agent-android-re/AGENT.md) | `-` | `android-re` (`android-static-triage-invariants`) | Read-only static triage of Android packages (`.apk`, `.apkm`, `.xapk`, `.aab`), AXML/DEX/`.so`, and headless JADX. |
| `android-dev` | [`agent-android-dev`](./agents/agent-android-dev/AGENT.md) | `dev-base` | `android-dev` (`android-clean-room-dev-invariants`) | Native Android in Kotlin, Jetpack Compose, Clean Architecture/MVVM, `MediaProjection`, `AccessibilityService`, and on-device AI. |
| `python` | [`agent-python`](./agents/agent-python/AGENT.md) | `dev-base` | `python` (`python-engineering-and-scraping-invariants`) | Python 3.11+, PEP 517/621 packaging (`hatchling`/`uv`/`venv`), CLIs (`click`/`rich`), IPv4 HTTP/scraping (`httpx`), and EPUB. |
| `linux-desktop` | [`agent-linux-desktop`](./agents/agent-linux-desktop/AGENT.md) | `-` | `linux-desktop` (`linux-desktop-invariants`) | Linux Desktop administration, packages (`apt`/`dnf`/`pacman`/Flatpak `--user`), Wayland/X11, and dual-stack IPv4/IPv6 networking. |
| `web` | [`agent-web`](./agents/agent-web/AGENT.md) | `dev-base` | `web` (`modern-web-frontend-invariants`, `responsive-breakpoint-rules`) | Modern Web Frontend and static apps (semantic HTML5, responsive CSS3, Vanilla JS ES6+, Web APIs, a11y, GitHub Pages). |
| `oreilly-dl` | [`agent-oreilly-dl`](./agents/agent-oreilly-dl/AGENT.md) | `dev-base` | `oreilly-dl` (`fast-path-download-playbook`, `architecture-and-pipeline-invariants`, `build-and-install`) | Python CLI (`oreilly-dl`), direct fast-path, IPv4/Firefox UA scraping, JWT/cookie extraction, and EPUB 3.0. |
| `rust` | [`agent-rust`](./agents/agent-rust/AGENT.md) | `dev-base` | `rust` (`rust-engineering-invariants`) | Rust 2024/2021, Ports & Adapters, borrow checker, Tokio runtime (concurrency/semaphores), streaming ZIP/EPUB, and SQLite. |
| `epub-translator` | [`agent-epub-translator`](./agents/agent-epub-translator/AGENT.md) | `dev-base` | `epub-translator` (`translation-pipeline-invariants`) | Autonomous EPUB translation via global `epub-translator-google` CLI, Antigravity/Gemini, Google Free/Cloud, and SQLite cache. |
| `kotlin` | [`agent-kotlin`](./agents/agent-kotlin/AGENT.md) | `dev-base` | `kotlin` (`kotlin-coding-conventions`, `kotlin-code-examples-and-patterns`) | Modern Kotlin and official coding conventions, structured Coroutines, Ports & Adapters, and MockK. |
| `qa` | [`agent-qa`](./agents/agent-qa/AGENT.md) | `dev-base` | `qa` (`qa-adversarial-testing-invariants`) | Adversarial testing, chaos/fuzzing, strict invariant auditing (zero comments, linters, Doc-Sync), and E2E validation. |
| `appsec` | [`agent-appsec`](./agents/agent-appsec/AGENT.md) | `dev-base` | `appsec` (`appsec-pentest-invariants`) | AppSec, autonomous pentesting (OWASP/API/LLM/Agentic), SAST (OpenGrep/Semgrep/AST-grep), STRIDE/CVSS 3.1, SARIF 2.1.0, Caido, and CWE-1236. |
| `go` | [`agent-go`](./agents/agent-go/AGENT.md) | `dev-base` | `go` (`go-engineering-and-tui-invariants`) | Idiomatic Go 1.24+, Charmbracelet CLIs/TUIs (`bubbletea`/`bubbles`/`lipgloss`), IPC sidecars, `errgroup`, and `CGO_ENABLED=0` builds. |
| `docker-sandbox` | [`agent-docker-sandbox`](./agents/agent-docker-sandbox/AGENT.md) | `dev-base` | `docker-sandbox` (`docker-sandbox-hardening-invariants`) | Docker/OCI and secure sandboxing (pinned multi-stage, least privilege, `.git :ro`, cgroups, TOCTOU, runtime PKI, `docker-py`). |
| `react-ts` | [`agent-react-ts`](./agents/agent-react-ts/AGENT.md) | `dev-base` | `react-ts` (`react-ts-spa-invariants`) | Modern SPA in React 19+, strict TypeScript (`zero any`), Vite, Tailwind CSS v4, `@xyflow/react`, anti-XSS, and WCAG 2.1 AA. |
| `llm-agents` | [`agent-llm-agents`](./agents/agent-llm-agents/AGENT.md) | `dev-base` | `llm-agents` (`llm-multi-agent-engineering-invariants`) | Multi-agent and LLM systems (`openai-agents`, LiteLLM, on-demand MCP), routing, JSON Schema coercion, guardrails, and RBAC. |
| `ci-cd` | [`agent-ci-cd`](./agents/agent-ci-cd/AGENT.md) | `dev-base` | `ci-cd` (`ci-cd-github-actions-invariants`) | CI/CD pipelines and GitHub Actions (`zizmor-clean`, SHA-40 pinning, minimal `permissions`, musl builds, `SHA256SUMS.txt`, Local Parity Gate). |
| `linux-gaming` | [`agent-linux-gaming`](./agents/agent-linux-gaming/AGENT.md) | `-` | `linux-gaming` (`linux-gaming-invariants`, `hardware-profile`) | Linux Gaming optimization (Steam/Proton, Heroic/Lutris, VKD3D/DXVK, PRIME/RADV, Wayland/X11, `ntsync`, `gamescope`, safe VDF). |
| `fromsoft-modding` | [`agent-fromsoft-modding`](./agents/agent-fromsoft-modding/AGENT.md) | `-` | `fromsoft-modding` (`fromsoft-modding-invariants`) | Binary reverse engineering and isolated modding via me3/ModEngine2 for FromSoftware titles (BND4/PARAM, MSB, EMEVD, BHD5/BDT, `.sl2`). |
| `blender` | [`agent-blender`](./agents/agent-blender/AGENT.md) | `dev-base` | `blender` (`blender-5x-and-mcp-invariants`) | Procedural modeling and Blender 5.x automation (`bpy` Python 3.13), MCP (`mcp-for-blender`), headless CLI, and `.blend` checkpoints. |
