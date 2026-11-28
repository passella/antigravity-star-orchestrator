🌐 **Idiomas:** **Português (pt-BR)** | [English](./README.en.md) | [Español](./README.es.md) | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Ecossistema Multi-Agente em Topologia Estrela

Arquitetura global, *host-agnostic* e orientada a contratos para orquestração de agentes autônomos sob `~/.gemini/`. Combina **Topologia Estrela + DAG Fan-Out**, memória cognitiva em **2 camadas (L1 + L2 SQLite FTS5)**, **Biblioteca de Scripts Reutilizáveis**, **Pipeline Universal de Qualidade (`dev <-> qa / appsec / ci-cd`)** e **Roteamento Cognitivo com Failover Cross-Family**.

---

## 1. Arquitetura em Topologia Estrela & Lei Zero

O runtime adota **Boot Polimórfico** definido na constituição global ([`GEMINI.md`](./GEMINI.md)):

- **Sessão Principal (`orchestrator`):** Atua exclusivamente como **Escalonador DAG**, **Roteador Cognitivo**, **Single-Writer** de `CORE.md` e `DIRECTORY.tsv` e sintetizador executivo. Opera sob **Zero Project I/O** (não lê código nem executa comandos de projeto; delega todo *discovery* para `flash_lite`). Pode ler apenas `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md` e `/tmp/agy-handoffs/` somente quando há escalonamento `NEED -> orchestrator` ou pedido explícito do usuário.
- **22 Agentes Especialistas + Herança `agent-dev-base`:** Invocados via `[SUBAGENT_TASK]`, leem em paralelo `CORE.md`, `COMMON_INSTRUCTIONS.md` e seu `AGENT.md` (além de [`agent-dev-base/AGENT.md`](./agents/agent-dev-base/AGENT.md) quando declaram `EXTENDS: agent-dev-base`).
- **Base Abstrata `agent-dev-base`:** Impõe **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Extrema Performance/Volumetria**, **Zero Comentários/Docstrings** (gate `~/.gemini/tools/check-zero-comments`), **Testes Exaustivos (Unitário, Componente, Integração + BVA)**, **Padrões GoF On-Demand**, **Doc-Sync Gate**, **Local CI Gate** (`zizmor`, `actionlint`, paridade 1:1 com workflows) e handoff obrigatório `dev -> ["qa", "appsec"]`.

```mermaid
flowchart LR
    U["Usuário"] --> O["orchestrator (DAG & Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["agent-default"]
    O -->|"Dev Fan-Out"| DEV["Especialistas Dev (EXTENDS: agent-dev-base)"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Reúso de Sessão / quality_gate.py"| QG["agent-qa + agent-appsec + agent-ci-cd"]
    QG -->|"Achados (STATUS: NEED)"| DEV
    QG -->|"Aprovação (STATUS: COMPLETED)"| O
    O -->|"Síntese Executiva"| U
```

### Lei Zero Inviolável

1. **Zero Assumptions:** Nenhum agente decide silenciosamente diante de ambiguidades em regras de negócio, arquitetura, contratos/schemas, dependências ou segurança; deve emitir `STATUS: NEED` (`target_domain: "orchestrator"`) com opções e recomendação técnica.
2. **Git Seguro:** Proibição absoluta de `git commit`, `git tag` ou `git push` sem autorização expressa no turno atual.
3. **Portabilidade Host-Agnostic (SSOT):** Dados do usuário e ambiente local residem exclusivamente em `CORE.md` e L2 (`archival.db`); artefatos estáticos usam apenas `~/` e detecção dinâmica (`/etc/os-release`, `command -v`).
4. **Anti-Amnésia & Claim-Check:** Saídas extensas e payloads `> 500` caracteres são gravados integralmente em `/tmp/agy-handoffs/`.
5. **Auto-Persistência & Doc-Sync:** Correções e preferências são persistidas imediatamente no L2 (`mem`) e nos `AGENT.md`; evoluções do ecossistema mantêm `README.md`, `README.en.md`, `README.es.md` e `README.zh-CN.md` sincronizados no mesmo turno.

---

## 2. Sistema de Memória em 2 Camadas (Tier-1 + Tier-2)

| Camada | Artefato / Engine | Orçamento & Concorrência | Responsabilidade |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` linhas (`mem check-core`); **Single-Writer** (`orchestrator`) | Identidade do usuário, invariantes globais e ponteiros L2 com paridade 1:1 ao template. |
| **Tier-1 (Catálogo O(1))** | `~/.gemini/agents/DIRECTORY.tsv` | TSV 6 colunas (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Índice compacto lido apenas pelo `orchestrator` para roteamento instantâneo. |
| **Tier-2 (L2 Engine)** | `~/.gemini/memory/archival.db` + CLI `~/.gemini/memory/mem` | SQLite WAL + FTS5 Schema v3 (`busy_timeout=30000`, locks seguros em paralelo) | Armazenamento perene com histórico (`memory_history`), proveniência, soft-delete, backup online e `--json`. |

### As 7 Memórias Cognitivas (`kind`) & CLI `mem`

- **Tipos:** `fact` (fatos/configs, TTL padrão 30d), `learning` (diagnósticos pós-bug com `[DEAD-ENDS / TENTATIVAS DESCARTADAS]` obrigatório), `behavior` (heurísticas), `decision` (ADRs), `invariant` (regras permanentes), `playbook` (procedimentos) e **Memória Prospectiva** (`defer` / `due` / `done`).
- **Principais comandos:**
  - Busca híbrida (BM25 + recência + hits + sinônimos): `~/.gemini/memory/mem search "<query>" [--ns <ns>] [--limit 5] [--json]`
  - Leitura exata e upsert com proveniência: `mem get <ns> "<topic>" [--json]` | `mem upsert <ns> <kind> "<topic>" "<conteudo>" ["<tags>"] [--ttl <dias|none>] [--source "<agente>"] [--confidence <0.0..1.0>]`
  - Auditoria, versionamento e manutenção: `mem history`, `mem delete` / `mem restore`, `mem gc`, `mem backup`, `mem verify`, `mem recall-error`, `mem link`, `mem syn`, `mem check-core`, `mem promote`, `mem export-md` / `mem import-md`.

---

## 3. Biblioteca de Scripts Reutilizáveis (`~/.gemini/scripts/`)

Estrutura *host-agnostic* para evitar reinvenção de automações recorrentes:

- **Layout:** `~/.gemini/scripts/{workflows,python,shell}/` com índice O(1) em `~/.gemini/scripts/INDEX.tsv` (`id`, `runner`, `tags`, `args`, `path`, `summary`).
- **CLI `scripts-idx` (`~/.gemini/scripts/scripts-idx`):** Suporta `add`, `update`, `remove` (`rm`/`delete`), `search`, `list` e `validate` (`check`), todos com suporte a `--json` (saída JSON estruturada em `stdout` e erros estruturados em `stderr` preservando códigos de saída).
- **Workflow `workflows/quality_gate.py`:** Script para `run_workflow` que automatiza o loop iterativo `dev <-> qa / appsec` (+ `ci-cd` opcional), aceitando `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` por padrão) e `max_rounds` (`3` por padrão), retornando `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED` ou `EXTERNAL_DOMAIN_NEEDED`.
- **Higiene Automática & CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** Utilitário `python3` para limpeza segura depth-1 (anti-symlink) de arquivos regulares com mais de 24h (`> 1440` min) em `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), também executada automaticamente ao gravar novos handoffs e durante `quality_gate.py`.
- **Contexto de Commit & CLI `python/git_commit_context.py` (`git-commit-context`):** Utilitário `python3` *read-only* de passada única que coleta `status -z` (com detecção de anomalias), manifestos SSOT, tags SemVer, diff filtrado (sem traduções `README.*.md` redundantes nem lockfiles) e varredura mascarada de segredos (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), usado pelo `agent-git` no *fast-path* de commits.

---

## 4. Pipeline de Qualidade, Claim-Check & Auto-Model Routing

### Pipeline Universal (`dev <-> qa / appsec / ci-cd`) & Reúso de Sessão

1. **Handoff Pós-Alteração (`dev -> ["qa", "appsec"]`):** Agentes de desenvolvimento (`EXTENDS: agent-dev-base`) encerram alterações de código, configuração, infra ou scripts emitindo `STATUS: NEED` para `["qa", "appsec"]` (ou `["qa", "appsec", "ci-cd"]` quando aplicável), após validar `check-zero-comments`, SemVer e Doc-Sync Gate.
2. **Devolução Forense & Reúso de Sessão (`send_message`):** Se `agent-qa`, `agent-appsec` ou `agent-ci-cd` encontrarem achados, emitem `STATUS: NEED` para `<dev-stack>` com relatório acionável. O `orchestrator` mantém o `conversationId` vivo de `dev` e dos auditores via `send_message` (cache quente) ou delega o ciclo via `run_workflow` usando `workflows/quality_gate.py` até todos aprovarem com `STATUS: COMPLETED`.
3. **SemVer Ownership & Doc-Sync Gate:** Toda alteração funcional/fix/breaking atualiza automaticamente o manifesto SSOT (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile e `--version` ligado ao manifesto, reportando a tag sugerida `vX.Y.Z` (sem commit/tag/push autônomo) e atualizando `README*`, `docs/` e `CHANGELOG.md` no mesmo turno.

### Protocolo M2M Claim-Check & Modos de Escalonamento

- **Envelope `<= 500` caracteres + `PAYLOAD_FILE`:** Qualquer `NEED`/`RESULT` acima de 500 caracteres ou com relatório/evidências grava 100% do conteúdo bruto em `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` e trafega apenas o envelope curto + `PAYLOAD_FILE`. O `orchestrator` repassa `PAYLOAD_FILE` entre subagentes sem lê-lo. (`agent-git` mantém mensagens de commit/PR em `/tmp/` exibindo apenas o caminho literal puro.)
- **Metadados de Roteamento:** `COMPLEXITY` (`low | medium | high | extreme`) obrigatório e `SEVERITY` (`info | low | medium | high | critical`) obrigatório em achados de `qa`/`appsec`/`ci-cd`.
- **Escalonamento:** `invoke_subagent` (padrão paralelo/ortogonal), `run_workflow` (*fan-out* massivo, pipelines multi-estágio ou `quality_gate.py`) e `/swarm` (board peer-to-peer iniciado apenas sob invocação explícita do usuário, usando o mesmo padrão Claim-Check).

### Auto-Model Routing & Failover Cross-Family (`429 RESOURCE_EXHAUSTED`)

- **SSOT ([`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)) & Regra Cost-First:** Centraliza o catálogo completo dos 27 modelos nativos, níveis de esforço, custo relativo de cota, multiplicadores (`1x` em `low` até `10x–15x+` em `max`) e cadeias de failover. Pela regra **Cost-First**, diante de qualquer ambiguidade de roteamento ou empate técnico, escolha sempre o modelo/tier mais barato capaz.

| Tier Cognitivo | `invoke_subagent` | Níveis de Esforço | Pools & Modelos Nativos (`swarm`) | Failover Automático `429` |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Baixa)** | `"flash_lite"` | `low` | Google Pool (`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`) \| Claude 5.5 (`claude-{sonnet,opus}-5-5-low`) | Pool Google unificado (janela 5h + semanal) $\leftrightarrow$ pools independentes Claude 5.5 |
| **Tier 2 (Média)** | `"flash"` | `medium` (+ `3.8-flash-high`) | Google Pool (`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`) \| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Google Pool $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3 (Alta)** | `"pro"` | `high` / `xhigh` | Google Pool (`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`) \| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Google Pool $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4 (Fronteira)** | `"inherit"` | `xhigh` / `max` | Google Pool (`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`) \| `claude-opus-5-5-high` | Google Pool $\leftrightarrow$ `claude-opus-5-5-high` (ou `swarm(action="model", ...)` in-place) |

---

## 5. Catálogo Completo dos 22 Agentes Especialistas (`DIRECTORY.tsv`)

Além do `orchestrator` e da base abstrata `agent-dev-base`, o ecossistema conta com **22 especialistas registrados**:

| Domínio (`domain`) | Definição (`AGENT.md`) | Herança (`extends`) | Namespace / Tópicos L2 | Escopo Resumido |
| :--- | :--- | :--- | :--- | :--- |
| `default` | [`agent-default`](./agents/agent-default/AGENT.md) | `-` | `default` | Fallback generalista (Shell, Linux, Python/scripts, Web Search, Bootstrap `mem init`). |
| `git` | [`agent-git`](./agents/agent-git/AGENT.md) | `-` | `git` (`commit-message-3-blocks`, `commit-semver-audit`, etc.) | Mensagens de commit (3 blocos) e PRs (4 blocos) em `/tmp/` (caminho literal puro) + auditoria SemVer SSOT; read-only. |
| `ts-mcp` | [`agent-ts-mcp`](./agents/agent-ts-mcp/AGENT.md) | `dev-base` | `ts-mcp` (`architecture-and-mcp-invariants`) | Engenharia TypeScript/Node.js, servidores/clientes MCP, CLIs, Ports & Adapters, álgebra `Result` e proveniência. |
| `android-re` | [`agent-android-re`](./agents/agent-android-re/AGENT.md) | `-` | `android-re` (`android-static-triage-invariants`) | Triagem estática read-only de pacotes Android (`.apk`, `.apkm`, `.xapk`, `.aab`), AXML/DEX/`.so` e JADX headless. |
| `android-dev` | [`agent-android-dev`](./agents/agent-android-dev/AGENT.md) | `dev-base` | `android-dev` (`android-clean-room-dev-invariants`) | Android nativo em Kotlin, Jetpack Compose, Clean Architecture/MVVM, `MediaProjection`, `AccessibilityService` e IA on-device. |
| `python` | [`agent-python`](./agents/agent-python/AGENT.md) | `dev-base` | `python` (`python-engineering-and-scraping-invariants`) | Python 3.11+, empacotamento PEP 517/621 (`hatchling`/`uv`/`venv`), CLIs (`click`/`rich`), HTTP/scraping IPv4 (`httpx`) e EPUB. |
| `linux-desktop` | [`agent-linux-desktop`](./agents/agent-linux-desktop/AGENT.md) | `-` | `linux-desktop` (`linux-desktop-invariants`) | Administração Linux Desktop, pacotes (`apt`/`dnf`/`pacman`/Flatpak `--user`), Wayland/X11 e rede dual-stack IPv4/IPv6. |
| `web` | [`agent-web`](./agents/agent-web/AGENT.md) | `dev-base` | `web` (`modern-web-frontend-invariants`, `responsive-breakpoint-rules`) | Web Frontend moderna e apps estáticos (HTML5 semântico, CSS3 responsivo, Vanilla JS ES6+, Web APIs, a11y, GitHub Pages). |
| `oreilly-dl` | [`agent-oreilly-dl`](./agents/agent-oreilly-dl/AGENT.md) | `dev-base` | `oreilly-dl` (`fast-path-download-playbook`, `architecture-and-pipeline-invariants`, `build-and-install`) | CLI Python (`oreilly-dl`), fast-path direto, scraping IPv4/Firefox UA, extração JWT/cookies e EPUB 3.0. |
| `rust` | [`agent-rust`](./agents/agent-rust/AGENT.md) | `dev-base` | `rust` (`rust-engineering-invariants`) | Rust 2024/2021, Ports & Adapters, borrow checker, Tokio (concorrência/semáforos), streaming ZIP/EPUB e SQLite. |
| `epub-translator` | [`agent-epub-translator`](./agents/agent-epub-translator/AGENT.md) | `dev-base` | `epub-translator` (`translation-pipeline-invariants`) | Tradução autônoma de EPUB via CLI global `epub-translator-google`, Antigravity/Gemini, Google Free/Cloud e cache SQLite. |
| `kotlin` | [`agent-kotlin`](./agents/agent-kotlin/AGENT.md) | `dev-base` | `kotlin` (`kotlin-coding-conventions`, `kotlin-code-examples-and-patterns`) | Kotlin moderno e convenções oficiais, Coroutines estruturadas, Ports & Adapters e MockK. |
| `qa` | [`agent-qa`](./agents/agent-qa/AGENT.md) | `dev-base` | `qa` (`qa-adversarial-testing-invariants`) | Testes adversariais, chaos/fuzzing, auditoria estrita de invariantes (zero comentários, linters, Doc-Sync) e validação E2E. |
| `appsec` | [`agent-appsec`](./agents/agent-appsec/AGENT.md) | `dev-base` | `appsec` (`appsec-pentest-invariants`) | AppSec, pentesting autônomo (OWASP/API/LLM/Agentic), SAST (OpenGrep/Semgrep/AST-grep), STRIDE/CVSS 3.1, SARIF 2.1.0, Caido e CWE-1236. |
| `go` | [`agent-go`](./agents/agent-go/AGENT.md) | `dev-base` | `go` (`go-engineering-and-tui-invariants`) | Go 1.24+ idiomático, CLIs/TUIs Charmbracelet (`bubbletea`/`bubbles`/`lipgloss`), IPC sidecars, `errgroup` e builds `CGO_ENABLED=0`. |
| `docker-sandbox` | [`agent-docker-sandbox`](./agents/agent-docker-sandbox/AGENT.md) | `dev-base` | `docker-sandbox` (`docker-sandbox-hardening-invariants`) | Docker/OCI e sandboxing seguro (multi-stage pinado, least privilege, `.git :ro`, cgroups, TOCTOU, PKI runtime e `docker-py`). |
| `react-ts` | [`agent-react-ts`](./agents/agent-react-ts/AGENT.md) | `dev-base` | `react-ts` (`react-ts-spa-invariants`) | SPA moderna em React 19+, TypeScript estrito (`zero any`), Vite, Tailwind CSS v4, `@xyflow/react`, anti-XSS e WCAG 2.1 AA. |
| `llm-agents` | [`agent-llm-agents`](./agents/agent-llm-agents/AGENT.md) | `dev-base` | `llm-agents` (`llm-multi-agent-engineering-invariants`) | Sistemas multi-agente e LLM (`openai-agents`, LiteLLM, MCP sob demanda), roteamento, coerção JSON Schema, guardrails e RBAC. |
| `ci-cd` | [`agent-ci-cd`](./agents/agent-ci-cd/AGENT.md) | `dev-base` | `ci-cd` (`ci-cd-github-actions-invariants`) | Pipelines CI/CD e GitHub Actions (`zizmor-clean`, SHA-40 pinning, `permissions` mínimas, builds musl, `SHA256SUMS.txt`, Local Parity Gate). |
| `linux-gaming` | [`agent-linux-gaming`](./agents/agent-linux-gaming/AGENT.md) | `-` | `linux-gaming` (`linux-gaming-invariants`, `hardware-profile`) | Otimização Linux Gaming (Steam/Proton, Heroic/Lutris, VKD3D/DXVK, PRIME/RADV, Wayland/X11, `ntsync`, `gamescope`, VDF seguro). |
| `fromsoft-modding` | [`agent-fromsoft-modding`](./agents/agent-fromsoft-modding/AGENT.md) | `-` | `fromsoft-modding` (`fromsoft-modding-invariants`) | Engenharia reversa binária e modding isolado via me3/ModEngine2 para títulos FromSoftware (BND4/PARAM, MSB, EMEVD, BHD5/BDT, `.sl2`). |
| `blender` | [`agent-blender`](./agents/agent-blender/AGENT.md) | `dev-base` | `blender` (`blender-5x-and-mcp-invariants`) | Modelagem procedural e automação Blender 5.x (`bpy` Python 3.13), integração MCP (`mcp-for-blender`), CLI headless e checkpoints `.blend`. |
