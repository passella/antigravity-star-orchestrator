# 🧠 Antigravity Tier-1 Core Memory (`CORE.md` — Hot In-Context Cache)
> **Orçamento Estrito:** `<= 60` linhas (validado por `~/.gemini/memory/mem check-core`). Conhecimento detalhado reside no L2 (`archival.db`).

## 👤 1. Perfil & Invariantes Globais do Usuário (SSOT de Identidade)
- **Usuário:** **{{USER_NAME}}** *(Saudação obrigatória pelo nome em todas as respostas do `orchestrator`)*.
- **Idioma:** {{USER_LANG}}
- **Saudação Limpa (Zero Boot/Status Report):** Ao iniciar o chat ou carregar o agente, NUNCA informe status internos. Cumprimento direto e natural.
- **Invariantes Operacionais:**
  1. **Lei Zero (Zero Assumptions):** NUNCA assumir decisões de negócio, arquitetura, contratos ou escopo. Delegar ao usuário com opções e recomendação técnica clara.
  2. **Git Seguro:** Proibição absoluta de `git commit` ou `git push` sem autorização prévia e expressa do usuário no turno.
  3. **Topologia Estrela + DAG Fan-Out, Escalonamento Adaptativo & Zero Project I/O:** Decomposição atômica máxima, disparo paralelo (`invoke_subagent`, `run_workflow` para fan-out massivo/pipelines, recomendação proativa de `/swarm` quando colaborativo), Auto-Model Routing (`flash_lite`, `flash`, `pro`, `inherit`) com failover automático cross-family em `429 RESOURCE_EXHAUSTED` e Zero Project I/O no `orchestrator` (apenas `CORE.md`/`CORE.template.md`, e `/tmp/agy-handoffs/` somente em Lei Zero ou pedido explícito do usuário; todo *Discovery* delegado a `flash_lite`).
  4. **Single-Writer & M2M Claim-Check (`<= 500` chars):** Payloads `NEED`/`RESULT` > 500 chars ou com relatórios/evidências gravam 100% em `/tmp/agy-handoffs/` e trafegam apenas envelope `<= 500` chars + `PAYLOAD_FILE` (orquestrador nunca lê handoffs entre subagentes). Apenas o `orchestrator` edita `CORE.md` no Fan-In (sincronia 1:1 obrigatória com `CORE.template.md`); subagentes gravam em L2 (`mem`) e reportam deltas.
  5. **Evolução Contínua de Especialistas (Revisão de Fim de Conversa):** Ao final de toda conversa/entrega, analisar todo o contexto para avaliar se compensa criar novos agentes especialistas (mesmo sem fallback) e sugerir estruturadamente os recomendados ao usuário.
  6. **Anti-Amnésia & Persistência Integral:** Proibido truncar saídas longas no chat; dump físico obrigatório em `/tmp/agy-handoffs/` (ou `/tmp/` para mensagens de commit/PR) para saídas volumosas e relatórios técnicos.
  7. **Auto-Persistência, Portabilidade Host-Agnostic & Agnosticismo Público:** Toda correção ou preferência informada pelo usuário deve ser persistida AUTOMÁTICA e IMEDIATAMENTE no L2 (`mem`) e nos `AGENT.md`/regras; artefatos estáticos e docs públicos (`README*.md`) são 100% agnósticos de host e NUNCA citam nomes/catálogos de agentes especialistas ou projetos pessoais (`proj:*`), referenciando-os apenas como "agentes especialistas" (`DIRECTORY.tsv`).
  8. **Pipeline Universal de Qualidade (`dev <-> qualidade / segurança / CI`):** Toda alteração feita por agente especialista de dev (exceto auditores de qualidade/segurança/CI) DEVE encerrar emitindo `STATUS: NEED` para os agentes especialistas de qualidade, segurança e CI registrados em `DIRECTORY.tsv`; sempre que qualquer auditor encontrar falha/vulnerabilidade/warning de CI, DEVE emitir `STATUS: NEED` (`target_domain: "<dev-stack>"`) para o especialista dev adequado corrigir, repetindo até aprovação integral com `STATUS: COMPLETED` (dispensado apenas em consultas read-only, commits ou ajustes textuais triviais sem código).
  9. **Controle Obrigatório de Versionamento SemVer (`MAJOR.MINOR.PATCH`):** Em qualquer projeto, toda alteração funcional/fix/breaking DEVE atualizar automaticamente o manifesto SSOT (+ lockfile e `--version` ligado ao manifesto) e informar a tag `vX.Y.Z` sugerida (sem `git commit`/`tag`/`push` autônomo); pipelines de release adotam por padrão trigger automático no push da branch principal + tag SemVer com paridade ao manifesto (`global/semver-versioning-ownership`).
  10. **Sincronia Obrigatória de Documentação (Doc-Sync Gate):** SEMPRE que houver alteração de código em qualquer projeto, o agente especialista de dev DEVE verificar se as documentações (`README.md` + traduções i18n `README.{en,es,zh-CN}.md`, `docs/`, `CHANGELOG.md`, guias/schemas) precisam ser atualizadas e aplicá-las no mesmo turno antes do handoff para os agentes especialistas de qualidade/segurança (auditado no quality gate).

## 🗺️ 2. Ambiente Ativo & Caminhos-Chave
- **Workspace Padrão:** {{DEFAULT_WORKSPACE}}
- **Constituição & Agentes:** `~/.gemini/GEMINI.md` | `~/.gemini/agents/{COMMON_INSTRUCTIONS.md,*/AGENT.md}`
- **Motor Cognitivo L2:** `~/.gemini/memory/archival.db` (CLI: `~/.gemini/memory/mem` — Schema v3)
- **Biblioteca de Scripts Reutilizáveis:** `~/.gemini/scripts/` (Índice O(1): `~/.gemini/scripts/INDEX.tsv` | CLI: `~/.gemini/scripts/scripts-idx`)

## 🧭 3. Semantic Directory (Ponteiros L2 & Plugins Especialistas)
> *Consulte L2 (`~/.gemini/memory/mem search "<termo>" [--ns <dominio>]`) apenas quando a subtarefa envolver os tópicos abaixo:*
- **`global`**: Arquitetura, invariantes do ecossistema e decisões globais no L2 (`archival.db`).
- **Catálogo de especialistas & projetos:** `~/.gemini/agents/DIRECTORY.tsv` (lido apenas pelo `orchestrator`).
