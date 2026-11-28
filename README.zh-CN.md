🌐 **语言:** [Português (pt-BR)](./README.md) | [English](./README.en.md) | [Español](./README.es.md) | **简体中文**

# 🚀 Antigravity：星型拓扑多智能体生态系统

位于 `~/.gemini/` 下的全局、主机无关（host-agnostic）、契约驱动的自主智能体编排架构。结合了**星型拓扑 + DAG 扇出（Fan-Out）**、**双层认知记忆（L1 + L2 SQLite FTS5）**、**可复用脚本库**、**通用质量流水线（`dev <-> 质量 / 安全 / CI`）**以及**跨模型家族故障转移的认知自动路由**。

---

## 1. 星型拓扑架构与第零定律（Lei Zero）

运行时采用全局宪章（[`GEMINI.md`](./GEMINI.md)）定义的**多态启动（Polymorphic Boot）**：

- **主会话（`orchestrator`）：** 严格充当 **DAG 调度器**、**认知模型路由器**、`CORE.md` 与 `DIRECTORY.tsv` 的**唯一写入者（Single-Writer）**及执行摘要合成器。遵循 **Zero Project I/O**（不直接读取项目源码或执行项目命令；所有探索发现均委派给 `flash_lite`）。仅允许读取 `CORE.md`、`CORE.template.md`、`DIRECTORY.tsv`、`orchestrator/AGENT.md`、[`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)、`~/.gemini/scripts/INDEX.tsv`、`run-workflow/SKILL.md`，且仅在出现 `NEED -> orchestrator` 升级或用户明确要求时读取 `/tmp/agy-handoffs/` 中的特定文件。
- **模块化专家智能体（通过 `DIRECTORY.tsv` 动态发现）：** 通过 `[SUBAGENT_TASK]` 调用，在首轮并行读取 `CORE.md`、`COMMON_INSTRUCTIONS.md` 及其自身 `AGENT.md`（若声明 `EXTENDS: <path>`，则同时读取可选的共享基类定义）。
- **共享工程继承（`EXTENDS`）：** 开发类专家智能体可扩展共享基类契约，强制执行 **SOLID**、**端口与适配器（六边形架构）**、**KISS**、**DRY**、**极致性能与吞吐**、**零注释/文档字符串**、**穷举测试（单元、组件、集成 + 边界值分析 BVA）**、**按需 GoF 设计模式**、**Doc-Sync Gate**、**Local CI Gate** 以及强制向质量与安全专家智能体移交。

```mermaid
flowchart LR
    U["用户"] --> O["orchestrator (DAG 与自动模型路由)"]
    O -->|"Discovery (flash_lite)"| D["通用兜底智能体"]
    O -->|"Dev 扇出"| DEV["开发类专家智能体"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"会话复用 / quality_gate.py"| QG["质量、安全与 CI 专家智能体"]
    QG -->|"发现问题 (STATUS: NEED)"| DEV
    QG -->|"批准通过 (STATUS: COMPLETED)"| O
    O -->|"执行摘要"| U
```

### 不可违背的第零定律

1. **零假设（Zero Assumptions）：** 任何智能体在业务规则、架构、契约/Schema、依赖或安全存在歧义时均不得静默决策；必须发出 `STATUS: NEED`（`target_domain: "orchestrator"`），提供结构化备选方案与技术推荐。
2. **安全 Git：** 严禁在未获当前轮次用户明确授权的情况下执行 `git commit`、`git tag` 或 `git push`。
3. **主机无关可移植性与公开文档无关性（SSOT）：** 用户身份、本地主机信息以及个人专家智能体或私有项目目录仅存放在 `CORE.md`、`DIRECTORY.tsv` 与 L2（`archival.db`）；静态文件与公开文档（`README*.md`）仅使用 `~/`、动态检测（`/etc/os-release`、`command -v`）以及泛称“**专家智能体**”。
4. **防遗忘与 Claim-Check：** 冗长输出及 `> 500` 字符的负载均完整写入 `/tmp/agy-handoffs/`。
5. **自动持久化与 Doc-Sync：** 用户纠正与偏好立即持久化至 L2（`mem`）与相关 `AGENT.md`；生态演进须在同一轮次同步更新 `README.md`、`README.en.md`、`README.es.md` 与 `README.zh-CN.md`。

---

## 2. 双层记忆系统（Tier-1 + Tier-2）

| 层级 | 工件 / 引擎 | 预算与并发 | 职责 |
| :--- | :--- | :--- | :--- |
| **Tier-1（L1 热缓存）** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` 行（`mem check-core`）；**唯一写入者**（`orchestrator`） | 用户身份、全局不变量及 L2 指针，并与模板保持 1:1 严格一致。 |
| **Tier-1（O(1) 目录）** | `~/.gemini/agents/DIRECTORY.tsv` | 6 列 TSV（`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`） | 仅由 `orchestrator` 读取的紧凑索引，用于在专家智能体间实现 O(1) 路由。 |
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
- **工作流 `workflows/quality_gate.py`：** 供 `run_workflow` 调用的自动化循环脚本，执行开发专家与质量/安全审计专家（及可选 CI）的迭代循环，接收 `dev_domain`、`change_summary`、`payload_file`、`paths`、`include_cicd`（默认 `false`）与 `max_rounds`（默认 `3`），返回 `COMPLETED`、`LEI_ZERO_BLOCKED`、`MAX_ROUNDS_REACHED` 或 `EXTERNAL_DOMAIN_NEEDED`。
- **自动清理与 CLI `python/handoff_cleanup.py`（`handoff-cleanup`）：** `python3` 工具，用于对 `/tmp/agy-handoffs/` 中超过 24 小时（`> 1440` 分钟）的常规文件执行安全 depth-1（防符号链接）清理（支持 `--dir`、`--max-age-minutes`、`--dry-run`、`--ensure-dir`、`--json`），并在写入新移交文件及运行 `quality_gate.py` 时自动触发。
- **提交上下文与 CLI `python/git_commit_context.py`（`git-commit-context`）：** 单次遍历的只读 `python3` 工具，用于收集 `status -z`（含异常状态检测）、SSOT 清单、SemVer 标签、智能过滤后的 diff（跳过冗余 `README.*.md` 翻译与 lockfiles）及脱敏密钥扫描（支持 `--repo`、`--mode`、`--files`、`--max-diff-lines`、`--json`），供版本控制专家智能体在提交快速路径（fast-path）中使用。

---

## 4. 质量流水线、Claim-Check 与自动模型路由

### 通用质量流水线（`dev <-> 质量 / 安全 / CI`）与会话复用

1. **变更后移交（`dev -> 审计专家`）：** 开发类专家智能体在完成代码、配置、基础设施或脚本变更并验证零注释、SemVer 与 Doc-Sync Gate 后，必须向 `DIRECTORY.tsv` 中注册的质量与安全专家智能体（适用时含 CI）发出 `STATUS: NEED`。
2. **取证退回与会话复用（`send_message`）：** 若质量、安全或 CI 专家智能体发现问题，须向 `<dev-stack>` 发出 `STATUS: NEED` 并附可执行报告。`orchestrator` 通过 `send_message` 保持 `dev` 与审计者 `conversationId` 热会话复用，或通过 `run_workflow` 调用 `workflows/quality_gate.py`，直至全部返回 `STATUS: COMPLETED`。
3. **SemVer 所有权与 Doc-Sync Gate：** 任何功能/修复/破坏性变更均自动更新 SSOT 清单（`Cargo.toml`、`package.json`、`pyproject.toml` 等）、锁文件及绑定清单的 `--version`，报告建议标签 `vX.Y.Z`（不自主 commit/tag/push），并在同一轮次更新 `README*`、`docs/` 与 `CHANGELOG.md`。

### M2M Claim-Check 协议与扩缩模式

- **`<= 500` 字符信封 + `PAYLOAD_FILE`：** 任何超过 500 字符或包含报告/证据的 `NEED`/`RESULT` 均将 100% 原始内容写入 `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md`，聊天消息仅传递短信封 + `PAYLOAD_FILE`。`orchestrator` 在子智能体间直接转发 `PAYLOAD_FILE` 而不读取内容。（版本控制专家智能体将 commit/PR 文本存于 `/tmp/`，仅输出字面绝对路径。）
- **路由元数据：** 必填 `COMPLEXITY`（`low | medium | high | extreme`），质量/安全/CI 专家发现项必填 `SEVERITY`（`info | low | medium | high | critical`）。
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

## 5. 模块化专家智能体架构（`DIRECTORY.tsv`）

除 `orchestrator` 外，生态系统采用按领域隔离的**可插拔、动态发现的专家智能体模型**，公开文档中不硬编码固定专家目录或私有项目：

- **动态发现与注册（`~/.gemini/agents/DIRECTORY.tsv`）：** 所有本地**专家智能体**与项目上下文均动态索引于 `DIRECTORY.tsv`（6 列：`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`，`kind` 取值为 `global | specialist | project`）。仅 `orchestrator` 在首轮读取该索引以实现 O(1) 路由。
- **声明式契约（`AGENT.md`）与可选继承（`EXTENDS`）：** 每个专家智能体在 `~/.gemini/agents/<agent-id>/AGENT.md` 中定义规则、不变量与职责范围，可通过 `EXTENDS` 继承共享基类，并通过 `~/.gemini/memory/mem` 在各自的 L2 命名空间中持久化长期知识。
- **持续演进与通用兜底：** 尚无专用领域的任务路由至通用兜底智能体；每次交付结束时，`orchestrator` 会评估是否建议新增**专家智能体**以扩展模块化覆盖。
- **公开无关性不变量（Zero-Leak）：** 版本控制的公开文档（`README*.md`）与共享基础文件绝不暴露个人专家列表、具体专家名称或私有项目命名空间，严格保持可移植核心与本地插件的边界隔离。
