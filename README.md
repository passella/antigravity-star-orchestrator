🌐 **Idiomas:** **Português (pt-BR)** | [English](./README.en.md) | [Español](./README.es.md) | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Ecossistema Multi-Agente em Topologia Estrela

Arquitetura global, *host-agnostic* e orientada a contratos para orquestração de agentes autônomos sob `~/.gemini/`. Combina **Topologia Estrela + DAG Fan-Out**, memória cognitiva em **2 camadas (L1 + L2 SQLite FTS5)**, **Biblioteca de Scripts Reutilizáveis**, **Pipeline Universal de Qualidade (`dev <-> qualidade / segurança / CI`)** e **Roteamento Cognitivo com Failover Cross-Family**.

---

## 1. Arquitetura em Topologia Estrela & Lei Zero

O runtime adota **Boot Polimórfico** definido na constituição global ([`GEMINI.md`](./GEMINI.md)):

- **Sessão Principal (`orchestrator`):** Atua exclusivamente como **Escalonador DAG**, **Roteador Cognitivo**, **Single-Writer** de `CORE.md` e `DIRECTORY.tsv` e sintetizador executivo. Opera sob **Zero Project I/O** (não lê código nem executa comandos de projeto; delega todo *discovery* para `flash_lite`). Pode ler apenas `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md` e `/tmp/agy-handoffs/` somente quando há escalonamento `NEED -> orchestrator` ou pedido explícito do usuário.
- **Agentes Especialistas Modulares (Descobertos via `DIRECTORY.tsv`):** Invocados via `[SUBAGENT_TASK]`, leem em paralelo `CORE.md`, `COMMON_INSTRUCTIONS.md` e seu próprio `AGENT.md` (além de uma definição base compartilhada opcional quando declaram `EXTENDS: <caminho>`).
- **Herança Base de Engenharia (`EXTENDS`):** Agentes especialistas de desenvolvimento podem estender um contrato base compartilhado para impor **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Extrema Performance/Volumetria**, **Zero Comentários/Docstrings**, **Testes Exaustivos (Unitário, Componente, Integração + BVA)**, **Padrões GoF On-Demand**, **Doc-Sync Gate**, **Local CI Gate** e handoff obrigatório para agentes especialistas de qualidade e segurança.

```mermaid
flowchart LR
    U["Usuário"] --> O["orchestrator (DAG & Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["Agente Generalista de Fallback"]
    O -->|"Dev Fan-Out"| DEV["Agentes Especialistas de Desenvolvimento"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Reúso de Sessão / quality_gate.py"| QG["Agentes Especialistas de Qualidade, Segurança & CI"]
    QG -->|"Achados (STATUS: NEED)"| DEV
    QG -->|"Aprovação (STATUS: COMPLETED)"| O
    O -->|"Síntese Executiva"| U
```

### Lei Zero Inviolável

1. **Zero Assumptions:** Nenhum agente decide silenciosamente diante de ambiguidades em regras de negócio, arquitetura, contratos/schemas, dependências ou segurança; deve emitir `STATUS: NEED` (`target_domain: "orchestrator"`) com opções e recomendação técnica.
2. **Git Seguro:** Proibição absoluta de `git commit`, `git tag` ou `git push` sem autorização expressa no turno atual.
3. **Portabilidade Host-Agnostic & Agnosticismo Público (SSOT):** Dados do usuário, ambiente local e catálogos privados de agentes especialistas ou projetos pessoais residem exclusivamente em `CORE.md`, `DIRECTORY.tsv` e L2 (`archival.db`); artefatos estáticos e docs públicos (`README*.md`) usam apenas `~/`, detecção dinâmica (`/etc/os-release`, `command -v`) e referências genéricas a **agentes especialistas**.
4. **Anti-Amnésia & Claim-Check:** Saídas extensas e payloads `> 500` caracteres são gravados integralmente em `/tmp/agy-handoffs/`.
5. **Auto-Persistência & Doc-Sync:** Correções e preferências são persistidas imediatamente no L2 (`mem`) e nos `AGENT.md`; evoluções do ecossistema mantêm `README.md`, `README.en.md`, `README.es.md` e `README.zh-CN.md` sincronizados no mesmo turno.

---

## 2. Sistema de Memória em 2 Camadas (Tier-1 + Tier-2)

| Camada | Artefato / Engine | Orçamento & Concorrência | Responsabilidade |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` linhas (`mem check-core`); **Single-Writer** (`orchestrator`) | Identidade do usuário, invariantes globais e ponteiros L2 com paridade 1:1 ao template. |
| **Tier-1 (Catálogo O(1))** | `~/.gemini/agents/DIRECTORY.tsv` | TSV 6 colunas (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Índice compacto lido apenas pelo `orchestrator` para roteamento instantâneo entre agentes especialistas. |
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
- **Workflow `workflows/quality_gate.py`:** Script para `run_workflow` que automatiza o loop iterativo entre agentes especialistas de desenvolvimento e auditores de qualidade/segurança (+ CI opcional), aceitando `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` por padrão) e `max_rounds` (`3` por padrão), retornando `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED` ou `EXTERNAL_DOMAIN_NEEDED`.
- **Higiene Automática & CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** Utilitário `python3` para limpeza segura depth-1 (anti-symlink) de arquivos regulares com mais de 24h (`> 1440` min) em `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), também executada automaticamente ao gravar novos handoffs e durante `quality_gate.py`.
- **Contexto de Commit & CLI `python/git_commit_context.py` (`git-commit-context`):** Utilitário `python3` *read-only* de passada única que recopila `status -z` (com detecção de anomalias), manifestos SSOT, tags SemVer, diff filtrado (sem traduções `README.*.md` redundantes nem lockfiles) e varredura mascarada de segredos (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), usado por agentes especialistas de controle de versão no *fast-path* de commits.

---

## 4. Pipeline de Qualidade, Claim-Check & Auto-Model Routing

### Pipeline Universal (`dev <-> qualidade / segurança / CI`) & Reúso de Sessão

1. **Handoff Pós-Alteração (`dev -> auditores`):** Agentes especialistas de desenvolvimento encerram alterações de código, configuração, infra ou scripts emitindo `STATUS: NEED` para os agentes especialistas de qualidade e segurança (e CI quando aplicável) registrados em `DIRECTORY.tsv`, após validar zero comentários, SemVer e Doc-Sync Gate.
2. **Devolução Forense & Reúso de Sessão (`send_message`):** Se os agentes especialistas de qualidade, segurança ou CI encontrarem achados, emitem `STATUS: NEED` para `<dev-stack>` com relatório acionável. O `orchestrator` mantém o `conversationId` vivo de `dev` e dos auditores via `send_message` (cache quente) ou delega o ciclo via `run_workflow` usando `workflows/quality_gate.py` até todos aprovarem com `STATUS: COMPLETED`.
3. **SemVer Ownership & Doc-Sync Gate:** Toda alteração funcional/fix/breaking atualiza automaticamente o manifesto SSOT (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile e `--version` ligado ao manifesto, reportando a tag sugerida `vX.Y.Z` (sem commit/tag/push autônomo) e atualizando `README*`, `docs/` e `CHANGELOG.md` no mesmo turno.

### Protocolo M2M Claim-Check & Modos de Escalado

- **Envelope `<= 500` caracteres + `PAYLOAD_FILE`:** Qualquer `NEED`/`RESULT` acima de 500 caracteres ou com relatório/evidências grava 100% do conteúdo bruto em `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` e trafega apenas o envelope curto + `PAYLOAD_FILE`. O `orchestrator` repassa `PAYLOAD_FILE` entre subagentes sem lê-lo. (Agentes especialistas de controle de versão mantêm mensagens de commit/PR em `/tmp/` exibindo apenas o caminho literal puro.)
- **Metadados de Roteamento:** `COMPLEXITY` (`low | medium | high | extreme`) obrigatório e `SEVERITY` (`info | low | medium | high | critical`) obrigatório em achados dos agentes especialistas de qualidade, segurança e CI.
- **Escalonamento:** `invoke_subagent` (padrão paralelo/ortogonal), `run_workflow` (*fan-out* massivo, pipelines multi-estágio ou `quality_gate.py`) e `/swarm` (board peer-to-peer iniciado apenas sob invocação explícita do usuário, usando o mesmo padrão Claim-Check).

### Auto-Model Routing & Failover Cross-Family (`429 RESOURCE_EXHAUSTED`)

- **SSOT ([`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)) & Regra Cost-First:** Centraliza o catálogo completo dos 27 modelos nativos, níveis de esforço, custo relativo de cota, multiplicadores (`1x` em `low` até `10x–15x+` em `max`) e cadeias de failover. Pela regra **Cost-First**, ante qualquer ambiguidade de roteamento ou empate técnico, escolha sempre o modelo/tier mais barato capaz.

| Tier Cognitivo | `invoke_subagent` | Níveis de Esforço | Pools & Modelos Nativos (`swarm`) | Failover Automático `429` |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Baixa)** | `"flash_lite"` | `low` | Google Pool (`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`) \| Claude 5.5 (`claude-{sonnet,opus}-5-5-low`) | Pool Google unificado (janela 5h + semanal) $\leftrightarrow$ pools independentes Claude 5.5 |
| **Tier 2 (Média)** | `"flash"` | `medium` (+ `3.8-flash-high`) | Google Pool (`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`) \| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Google Pool $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3 (Alta)** | `"pro"` | `high` / `xhigh` | Google Pool (`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`) \| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Google Pool $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4 (Fronteira)** | `"inherit"` | `xhigh` / `max` | Google Pool (`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`) \| `claude-opus-5-5-high` | Google Pool $\leftrightarrow$ `claude-opus-5-5-high` (ou `swarm(action="model", ...)` in-place) |

---

## 5. Arquitetura Modular de Agentes Especialistas (`DIRECTORY.tsv`)

Além do `orchestrator`, o ecossistema adota um **modelo plugável e dinâmico de agentes especialistas** isolados por domínio, sem acoplamento nem listagens fixas na documentação pública:

- **Descoberta & Registro Dinâmico (`~/.gemini/agents/DIRECTORY.tsv`):** Todos os **agentes especialistas** locais e contextos de projeto são indexados dinamicamente em `DIRECTORY.tsv` (6 colunas: `domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`, com `kind` em `global | specialist | project`). Apenas o `orchestrator` lê esse índice no Turno 1 para rotear subtarefas em O(1).
- **Contrato Declarativo (`AGENT.md`) & Herança Opcional (`EXTENDS`):** Cada agente especialista define suas regras, invariantes e escopo em `~/.gemini/agents/<agent-id>/AGENT.md`, podendo estender uma base compartilhada via `EXTENDS` e persistir conhecimento perene no seu respectivo namespace L2 via `~/.gemini/memory/mem`.
- **Evolução Contínua & Fallback Generalista:** Tarefas sem domínio dedicado recorrem ao agente generalista de fallback; ao final de cada entrega, o `orchestrator` avalia se novos **agentes especialistas** devem ser propostos para ampliar a cobertura modular.
- **Invariante de Agnosticismo Público (Zero-Leak):** Documentos públicos versionados (`README*.md`) e artefatos base compartilháveis não expõem catálogos, nomes específicos de especialistas pessoais nem namespaces de projetos privados, mantendo a separação estrita entre núcleo portátil e plugins locais.
