🌐 **语言:** [Português (pt-BR)](./README.md) | [English](./README.en.md) | [Español](./README.es.md) | **简体中文**

# 🚀 Antigravity：星型拓扑多智能体生态系统

位于 `~/.gemini/` 下的全局、主机无关（host-agnostic）、契约驱动的自主智能体编排架构。结合了**星型拓扑 + DAG 扇出（Fan-Out）**、**双层认知记忆（L1 + L2 SQLite FTS5）**、**可复用脚本库**、**通用质量流水线（`dev <-> qa / appsec / ci-cd`）**以及**跨模型家族故障转移的认知自动路由**。

---

## 1. 星型拓扑架构与第零定律（Lei Zero）

运行时采用全局宪章（[`GEMINI.md`](./GEMINI.md)）定义的**多态启动（Polymorphic Boot）**：

- **主会话（`orchestrator`）：** 严格充当 **DAG 调度器**、**认知模型路由器**、`CORE.md` 与 `DIRECTORY.tsv` 的**唯一写入者（Single-Writer）**及执行摘要合成器。遵循 **Zero Project I/O**（不直接读取项目源码或执行项目命令；所有探索发现均委派给 `flash_lite`）。仅允许读取 `CORE.md`、`CORE.template.md`、`DIRECTORY.tsv`、`orchestrator/AGENT.md`、[`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)、`~/.gemini/scripts/INDEX.tsv`、`run-workflow/SKILL.md`，且仅在出现 `NEED -> orchestrator` 升级或用户明确要求时读取 `/tmp/agy-handoffs/` 中的特定文件。
- **22 个专家智能体 + `agent-dev-base` 继承：** 通过 `[SUBAGENT_TASK]` 调用，在首轮并行读取 `CORE.md`、`COMMON_INSTRUCTIONS.md` 及其自身 `AGENT.md`（若声明 `EXTENDS: agent-dev-base`，则同时读取 [`agent-dev-base/AGENT.md`](./agents/agent-dev-base/AGENT.md)）。
- **抽象基类 `agent-dev-base`：** 强制执行 **SOLID**、**端口与适配器（六边形架构）**、**KISS**、**DRY**、**极致性能与吞吐**、**零注释/文档字符串**（`~/.gemini/tools/check-zero-comments` 门禁）、**穷举测试（单元、组件、集成 + 边界值分析 BVA）**、**按需 GoF 设计模式**、**Doc-Sync Gate**、**Local CI Gate**（`zizmor`、`actionlint`、与工作流 1:1 对等）及强制 `dev -> ["qa", "appsec"]` 移交。

```mermaid
flowchart LR
    U["用户"] --> O["orchestrator (DAG 与自动模型路由)"]
    O -->|"Discovery (flash_lite)"| D["agent-default"]
    O -->|"Dev 扇出"| DEV["开发专家 (EXTENDS: agent-dev-base)"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"会话复用 / quality_gate.py"| QG["agent-qa + agent-appsec + agent-ci-cd"]
    QG -->|"发现问题 (STATUS: NEED)"| DEV
    QG -->|"批准通过 (STATUS: COMPLETED)"| O
    O -->|"执行摘要"| U
```

### 不可违背的第零定律

1. **零假设（Zero Assumptions）：** 任何智能体在业务规则、架构、契约/Schema、依赖或安全存在歧义时均不得静默决策；必须发出 `STATUS: NEED`（`target_domain: "orchestrator"`），提供结构化备选方案与技术推荐。
2. **安全 Git：** 严禁在未获当前轮次用户明确授权的情况下执行 `git commit`、`git tag` 或 `git push`。
3. **主机无关可移植性（SSOT）：** 用户身份与本地主机信息仅存放在 `CORE.md` 与 L2（`archival.db`）；静态文件仅使用 `~/` 与动态检测（`/etc/os-release`、`command -v`）。
4. **防遗忘与 Claim-Check：** 冗长输出及 `> 500` 字符的负载均完整写入 `/tmp/agy-handoffs/`。
5. **自动持久化与 Doc-Sync：** 用户纠正与偏好立即持久化至 L2（`mem`）与相关 `AGENT.md`；生态演进须在同一轮次同步更新 `README.md`、`README.en.md`、`README.es.md` 与 `README.zh-CN.md`。

---

## 2. 双层记忆系统（Tier-1 + Tier-2）

| 层级 | 工件 / 引擎 | 预算与并发 | 职责 |
| :--- | :--- | :--- | :--- |
| **Tier-1（L1 热缓存）** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` 行（`mem check-core`）；**唯一写入者**（`orchestrator`） | 用户身份、全局不变量及 L2 指针，并与模板保持 1:1 严格一致。 |
| **Tier-1（O(1) 目录）** | `~/.gemini/agents/DIRECTORY.tsv` | 6 列 TSV（`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`） | 仅由 `orchestrator` 读取的紧凑索引，用于 O(1) 专家路由。 |
| **Tier-2（L2 引擎）** | `~/.gemini/memory/archival.db` + CLI `~/.gemini/memory/mem` | SQLite WAL + FTS5 Schema v3（`busy_timeout=30000`，并发锁安全） | 持久化存储，支持审计历史（`memory_history`）、来源追溯、软删除、在线备份与 `--json`。 |

### 7 种认知记忆类型（`kind`）与 `mem` CLI

- **类型：** `fact`（事实/配置，默认 30 天 TTL）、`learning`（缺陷修复后诊断，强制包含 `[DEAD-ENDS / TENTATIVAS DESCARTADAS]`）、`behavior`（启发式行为准则）、`decision`（架构决策 ADR）、`invariant`（永久技术不变量）、`playbook`（可复用操作手册）与**前瞻性记忆**（`defer` / `due` / `done`）。
- **常用命令：**
  - 混合检索（BM25 + 时效性 + 命中数 + 同义词）：`~/.gemini/memory/mem search "<query>" [--ns <ns>] [--limit 5] [--json]`
  - 精确读取与带来源写入：`mem get <ns> "<topic>" [--json]` | `mem upsert <ns> <kind> "<topic>" "<内容>" ["<tags>"] [--ttl <天数|none>] [--source "<智能体>"] [--confidence <0.0..1.0>]`
  - 审计、版本与维护：`mem history`、`mem delete` / `mem restore`、`mem gc`、`mem backup`、`mem verify`、`mem recall-error`、`mem link`、`mem syn`、`mem check-core`、`mem promote`、`mem export-md` / `mem import-md`。

---

## 3. 可复用脚本库（`~/.gemini/scripts/`）

主机无关（host-agnostic）的自动化资产库，防止重复造轮子：

- **目录布局：** `~/.gemini/scripts/{workflows,python,shell}/`，O(1) 索引位于 `~/.gemini/scripts/INDEX.tsv`（`id`, `runner`, `tags`, `args`, `path`, `summary`）。
- **`scripts-idx` CLI（`~/.gemini/scripts/scripts-idx`）：** 支持 `add`、`update`、`remove`（`rm`/`delete`）、`search`、`list` 与 `validate`（`check`），所有子命令均支持 `--json`（`stdout` 输出结构化 JSON，`stderr` 输出结构化 JSON 错误并保留非零退出码）。
- **工作流 `workflows/quality_gate.py`：** 供 `run_workflow` 调用的自动化循环脚本，执行 `dev <-> qa / appsec`（及可选 `ci-cd`）迭代，接收 `dev_domain`、`change_summary`、`payload_file`、`paths`、`include_cicd`（默认 `false`）与 `max_rounds`（默认 `3`），返回 `COMPLETED`、`LEI_ZERO_BLOCKED`、`MAX_ROUNDS_REACHED` 或 `EXTERNAL_DOMAIN_NEEDED`。
- **自动清理与 CLI `python/handoff_cleanup.py`（`handoff-cleanup`）：** `python3` 工具，用于对 `/tmp/agy-handoffs/` 中超过 24 小时（`> 1440` 分钟）的常规文件执行安全 depth-1（防符号链接）清理（支持 `--dir`、`--max-age-minutes`、`--dry-run`、`--ensure-dir`、`--json`），并在写入新移交文件及运行 `quality_gate.py` 时自动触发。
- **提交上下文与 CLI `python/git_commit_context.py`（`git-commit-context`）：** 单次遍历的只读 `python3` 工具，用于收集 `status -z`（含异常状态检测）、SSOT 清单、SemVer 标签、智能过滤后的 diff（跳过冗余 `README.*.md` 翻译与 lockfiles）及脱敏密钥扫描（支持 `--repo`、`--mode`、`--files`、`--max-diff-lines`、`--json`），供 `agent-git` 在提交快速路径（fast-path）中使用。

---

## 4. 质量流水线、Claim-Check 与自动模型路由

### 通用质量流水线（`dev <-> qa / appsec / ci-cd`）与会话复用

1. **变更后移交（`dev -> ["qa", "appsec"]`）：** 开发智能体（`EXTENDS: agent-dev-base`）在完成代码、配置、基础设施或脚本变更并验证 `check-zero-comments`、SemVer 与 Doc-Sync Gate 后，必须向 `["qa", "appsec"]`（适用时含 `ci-cd`）发出 `STATUS: NEED`。
2. **取证退回与会话复用（`send_message`）：** 若 `agent-qa`、`agent-appsec` 或 `agent-ci-cd` 发现问题，须向 `<dev-stack>` 发出 `STATUS: NEED` 并附可执行报告。`orchestrator` 通过 `send_message` 保持 `dev` 与审计者 `conversationId` 热会话复用，或通过 `run_workflow` 调用 `workflows/quality_gate.py`，直至全部返回 `STATUS: COMPLETED`。
3. **SemVer 所有权与 Doc-Sync Gate：** 任何功能/修复/破坏性变更均自动更新 SSOT 清单（`Cargo.toml`、`package.json`、`pyproject.toml` 等）、锁文件及绑定清单的 `--version`，报告建议标签 `vX.Y.Z`（不自主 commit/tag/push），并在同一轮次更新 `README*`、`docs/` 与 `CHANGELOG.md`。

### M2M Claim-Check 协议与扩缩模式

- **`<= 500` 字符信封 + `PAYLOAD_FILE`：** 任何超过 500 字符或包含报告/证据的 `NEED`/`RESULT` 均将 100% 原始内容写入 `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md`，聊天消息仅传递短信封 + `PAYLOAD_FILE`。`orchestrator` 在子智能体间直接转发 `PAYLOAD_FILE` 而不读取内容。（`agent-git` 将 commit/PR 文本存于 `/tmp/`，仅输出字面绝对路径。）
- **路由元数据：** 必填 `COMPLEXITY`（`low | medium | high | extreme`），`qa`/`appsec`/`ci-cd` 发现项必填 `SEVERITY`（`info | low | medium | high | critical`）。
- **扩缩方式：** `invoke_subagent`（默认并行/正交任务）、`run_workflow`（大规模扇出、多阶段流水线或 `quality_gate.py`）与 `/swarm`（仅在用户显式触发时启动的点对点协作面板，同样执行 Claim-Check 规范）。

### 自动模型路由与跨家族故障转移（`429 RESOURCE_EXHAUSTED`）

- **SSOT（[`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)）与 Cost-First 规则：** 集中维护 27 个原生模型的完整目录、推理力度、相对配额成本、倍率（从 `low` 的 `1x` 到 `max` 的 `10x–15x+`）及故障转移链。遵循 **Cost-First** 规则：在任何路由歧义或技术平局时，始终选择能胜任的最便宜模型/层级。

| 认知层级 | `invoke_subagent` | 推理力度 | 原生模型池（`swarm`） | 自动 `429` 故障转移 |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1（低）** | `"flash_lite"` | `low` | Google 池（`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`）\| Claude 5.5（`claude-{sonnet,opus}-5-5-low`） | 统一 Google 池（5 小时窗口 + 周限额）$\leftrightarrow$ 独立 Claude 5.5 池 |
| **Tier 2（中）** | `"flash"` | `medium` (+ `3.8-flash-high`) | Google 池（`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`）\| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Google 池 $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3（高）** | `"pro"` | `high` / `xhigh` | Google 池（`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`）\| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Google 池 $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4（前沿）** | `"inherit"` | `xhigh` / `max` | Google 池（`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`）\| `claude-opus-5-5-high` | Google 池 $\leftrightarrow$ `claude-opus-5-5-high`（或原位 `swarm(action="model", ...)`） |

---

## 5. 22 个专家智能体完整目录（`DIRECTORY.tsv`）

除 `orchestrator` 与抽象基类 `agent-dev-base` 外，生态系统中共注册了 **22 个专家智能体**：

| 领域（`domain`） | 定义（`AGENT.md`） | 继承（`extends`） | L2 命名空间 / 主题 | 职责摘要 |
| :--- | :--- | :--- | :--- | :--- |
| `default` | [`agent-default`](./agents/agent-default/AGENT.md) | `-` | `default` | 通用兜底（Shell、Linux、Python/脚本、Web 搜索、`mem init` 引导）。 |
| `git` | [`agent-git`](./agents/agent-git/AGENT.md) | `-` | `git`（`commit-message-3-blocks`, `commit-semver-audit` 等） | 生成存于 `/tmp/` 的 3 段式 commit 与 4 段式 PR（仅输出字面路径）+ SSOT SemVer 审计；只读治理。 |
| `ts-mcp` | [`agent-ts-mcp`](./agents/agent-ts-mcp/AGENT.md) | `dev-base` | `ts-mcp`（`architecture-and-mcp-invariants`） | TypeScript/Node.js 工程、MCP 服务端/客户端、CLI、Ports & Adapters、`Result` 代数与证据溯源。 |
| `android-re` | [`agent-android-re`](./agents/agent-android-re/AGENT.md) | `-` | `android-re`（`android-static-triage-invariants`） | Android 包（`.apk`, `.apkm`, `.xapk`, `.aab`）、AXML/DEX/`.so` 与无头 JADX 的只读静态分析。 |
| `android-dev` | [`agent-android-dev`](./agents/agent-android-dev/AGENT.md) | `dev-base` | `android-dev`（`android-clean-room-dev-invariants`） | 原生 Kotlin Android、Jetpack Compose、Clean Architecture/MVVM、`MediaProjection`、`AccessibilityService` 与端侧 AI。 |
| `python` | [`agent-python`](./agents/agent-python/AGENT.md) | `dev-base` | `python`（`python-engineering-and-scraping-invariants`） | Python 3.11+、PEP 517/621 打包（`hatchling`/`uv`/`venv`）、CLI（`click`/`rich`）、IPv4 HTTP/抓取（`httpx`）与 EPUB。 |
| `linux-desktop` | [`agent-linux-desktop`](./agents/agent-linux-desktop/AGENT.md) | `-` | `linux-desktop`（`linux-desktop-invariants`） | Linux 桌面管理、软件包（`apt`/`dnf`/`pacman`/Flatpak `--user`）、Wayland/X11 与 IPv4/IPv6 双栈网络。 |
| `web` | [`agent-web`](./agents/agent-web/AGENT.md) | `dev-base` | `web`（`modern-web-frontend-invariants`, `responsive-breakpoint-rules`） | 现代 Web 前端与静态应用（语义化 HTML5、响应式 CSS3、原生 JS ES6+、Web API、无障碍 a11y、GitHub Pages）。 |
| `oreilly-dl` | [`agent-oreilly-dl`](./agents/agent-oreilly-dl/AGENT.md) | `dev-base` | `oreilly-dl`（`fast-path-download-playbook`, `architecture-and-pipeline-invariants`, `build-and-install`） | Python CLI（`oreilly-dl`）、直连 fast-path、IPv4/Firefox UA 抓取、JWT/Cookie 提取与 EPUB 3.0 生成。 |
| `rust` | [`agent-rust`](./agents/agent-rust/AGENT.md) | `dev-base` | `rust`（`rust-engineering-invariants`） | Rust 2024/2021、Ports & Adapters、借用检查、Tokio 运行时（并发/信号量）、流式 ZIP/EPUB 与 SQLite。 |
| `epub-translator` | [`agent-epub-translator`](./agents/agent-epub-translator/AGENT.md) | `dev-base` | `epub-translator`（`translation-pipeline-invariants`） | 通过全局 `epub-translator-google` CLI、Antigravity/Gemini、Google Free/Cloud 与 SQLite 缓存进行自主 EPUB 翻译。 |
| `kotlin` | [`agent-kotlin`](./agents/agent-kotlin/AGENT.md) | `dev-base` | `kotlin`（`kotlin-coding-conventions`, `kotlin-code-examples-and-patterns`） | 现代 Kotlin 与官方编码规范、结构化协程（Coroutines）、Ports & Adapters 与 MockK。 |
| `qa` | [`agent-qa`](./agents/agent-qa/AGENT.md) | `dev-base` | `qa`（`qa-adversarial-testing-invariants`） | 对抗性测试、混沌/模糊测试、严格不变量审计（零注释、linter、Doc-Sync）与端到端 E2E 验证。 |
| `appsec` | [`agent-appsec`](./agents/agent-appsec/AGENT.md) | `dev-base` | `appsec`（`appsec-pentest-invariants`） | AppSec、自主渗透测试（OWASP/API/LLM/Agentic）、SAST（OpenGrep/Semgrep/AST-grep）、STRIDE/CVSS 3.1、SARIF 2.1.0、Caido 与 CWE-1236。 |
| `go` | [`agent-go`](./agents/agent-go/AGENT.md) | `dev-base` | `go`（`go-engineering-and-tui-invariants`） | 惯用 Go 1.24+、Charmbracelet CLI/TUI（`bubbletea`/`bubbles`/`lipgloss`）、IPC sidecar、`errgroup` 与 `CGO_ENABLED=0` 静态构建。 |
| `docker-sandbox` | [`agent-docker-sandbox`](./agents/agent-docker-sandbox/AGENT.md) | `dev-base` | `docker-sandbox`（`docker-sandbox-hardening-invariants`） | Docker/OCI 与安全沙箱（固定版本多阶段构建、最小权限、`.git :ro`、cgroups、TOCTOU、运行时 PKI 与 `docker-py`）。 |
| `react-ts` | [`agent-react-ts`](./agents/agent-react-ts/AGENT.md) | `dev-base` | `react-ts`（`react-ts-spa-invariants`） | React 19+ 现代单页应用、严格 TypeScript（零 `any`）、Vite、Tailwind CSS v4、`@xyflow/react`、防 XSS 与 WCAG 2.1 AA。 |
| `llm-agents` | [`agent-llm-agents`](./agents/agent-llm-agents/AGENT.md) | `dev-base` | `llm-agents`（`llm-multi-agent-engineering-invariants`） | 多智能体与 LLM 系统（`openai-agents`、LiteLLM、按需 MCP）、路由、JSON Schema 强制转换、护栏与 RBAC。 |
| `ci-cd` | [`agent-ci-cd`](./agents/agent-ci-cd/AGENT.md) | `dev-base` | `ci-cd`（`ci-cd-github-actions-invariants`） | CI/CD 与 GitHub Actions（`zizmor-clean`、SHA-40 锁定、最小 `permissions`、musl 构建、`SHA256SUMS.txt`、本地对等门禁）。 |
| `linux-gaming` | [`agent-linux-gaming`](./agents/agent-linux-gaming/AGENT.md) | `-` | `linux-gaming`（`linux-gaming-invariants`, `hardware-profile`） | Linux 游戏优化（Steam/Proton、Heroic/Lutris、VKD3D/DXVK、PRIME/RADV、Wayland/X11、`ntsync`、`gamescope`、安全 VDF）。 |
| `fromsoft-modding` | [`agent-fromsoft-modding`](./agents/agent-fromsoft-modding/AGENT.md) | `-` | `fromsoft-modding`（`fromsoft-modding-invariants`） | FromSoftware 游戏二进制逆向与 me3/ModEngine2 隔离模组开发（BND4/PARAM、MSB、EMEVD、BHD5/BDT、`.sl2`）。 |
| `blender` | [`agent-blender`](./agents/agent-blender/AGENT.md) | `dev-base` | `blender`（`blender-5x-and-mcp-invariants`） | Blender 5.x 程序化建模与自动化（`bpy` Python 3.13）、MCP 集成（`mcp-for-blender`）、无头 CLI 与 `.blend` 检查点。 |
