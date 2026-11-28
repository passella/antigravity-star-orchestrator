# 🧠 SSOT de Roteamento de Modelos, Esforços, Cotas & Failover (`MODEL_ROUTING.md`)

> **Papel:** Fonte Única de Verdade (SSOT) do catálogo de modelos nativos `agy`, níveis de esforço, custo relativo de cota, classificação `COMPLEXITY`/`SEVERITY` e failover cross-family.
> **Nota de Manutenção:** Atualizar este arquivo **sempre que o usuário solicitar** ou quando novos modelos, níveis de esforço, multiplicadores ou regimes de cota mudarem no ecossistema.

---

## ⚖️ 1. Regra Soberana Cost-First (Cheapest-On-Ambiguity)

1. **Em Ambiguidade, Escolha SEMPRE o Mais Barato:** Sempre que houver dúvida, empate técnico ou ambiguidade entre dois modelos, níveis de esforço (`low`, `medium`, `high`, `xhigh`, `max`) ou tiers de `invoke_subagent` (`flash_lite`, `flash`, `pro`, `inherit`) capazes de cumprir a subtarefa, escolha **obrigatoriamente a opção mais barata** (menor tier, menor esforço e menor custo relativo de cota).
2. **Promoção Apenas por Evidência:** Só promova para um tier/esforço superior diante de **evidência objetiva** de complexidade (ex.: arquitetura multi-camada, concorrência crítica, auditoria adversarial) ou após falha/insuficiência verificada no tier inferior.
3. **Aplicação Universal (Orquestração + Subagentes + Failover):**
   * **Orquestrador:** Roteia `invoke_subagent` e `swarm` pelo piso econômico viável.
   * **Subagentes (`STATUS: NEED`):** Ao classificar `COMPLEXITY` em caso de dúvida entre dois níveis (ex.: `low` vs. `medium` ou `medium` vs. `high`), devem classificar no **nível mais barato**.
   * **Failover `429`:** Ao migrar para pools independentes, priorizar primeiro a alternativa equivalente **mais barata** do pool destino antes de subir para modelos premium.

---

## 📊 2. Catálogo Completo dos 27 Modelos Nativos `agy`

> **Regimes de Cota:**
> * **Pool Google Unificado (20 modelos):** Todos os modelos `Gemini 3.8 Flash`, `Gemini 4 Hydrogen/Neon/Carbon/Argon` e `gemini-pro-orchestrator*` compartilham a **mesma cota unificada (janela de 5 horas + limite semanal)**.
> * **Pools Independentes (7 modelos):** `Claude 5.5` (`claude-sonnet-5-5-*`, `claude-opus-5-5-*` — 6 modelos) e `GPT-OSS 120B` (`gpt-oss-120b-medium` — 1 modelo) operam em pools isolados do Pool Google, viabilizando failover cross-family real.

| # | Família / Modelo (`swarm`) | Esforço | Tier `invoke_subagent` | Pool de Cota | Custo Relativo | Uso Recomendado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `gemini-3.8-flash-low` | `low` | `flash_lite` | Pool Google Unificado (5h + Semanal) | `★☆☆☆☆` | Discovery estrutural, listagens, diffs, buscas L2 e formatação rápida |
| 2 | `gemini-4-hydrogen-low` | `low` | `flash_lite` | Pool Google Unificado (5h + Semanal) | `★☆☆☆☆` | Triagem rápida, inspeção de logs/configs e checagens mecânicas |
| 3 | `gemini-4-neon-low` | `low` | `flash_lite` | Pool Google Unificado (5h + Semanal) | `★☆☆☆☆` | I/O rápido e tarefas determinísticas com baixa latência |
| 4 | `gemini-4-carbon-low` | `low` | `flash_lite` | Pool Google Unificado (5h + Semanal) | `★☆☆☆☆` | Leitura sintética, sumários curtos e triagem determinística |
| 5 | `gemini-4-argon-low` | `low` | `flash_lite` | Pool Google Unificado (5h + Semanal) | `★★☆☆☆` | Triagem rápida quando exigida maior precisão semântica em `low` |
| 6 | `claude-sonnet-5-5-low` | `low` | `flash_lite` | Pool Independente Claude 5.5 | `★☆☆☆☆` | Failover cross-family econômico para discovery e tarefas `low` |
| 7 | `claude-opus-5-5-low` | `low` | `flash_lite` | Pool Independente Claude 5.5 | `★★☆☆☆` | Fallback `low` cross-family quando `sonnet-5-5-low` estiver indisponível |
| 8 | `gemini-3.8-flash-medium` | `medium` | `flash` | Pool Google Unificado (5h + Semanal) | `★★☆☆☆` | Scripts utilitários, testes unitários diretos e fixes pontuais econômicos |
| 9 | `gemini-4-hydrogen-medium` | `medium` | `flash` | Pool Google Unificado (5h + Semanal) | `★★☆☆☆` | Implementação delimitada ágil, queries SQL e automações |
| 10 | `gemini-4-neon-medium` | `medium` | `flash` | Pool Google Unificado (5h + Semanal) | `★★☆☆☆` | **Sessão principal recomendada** (frontier ágil, zero dupla orquestração) e workers padrão |
| 11 | `gemini-4-carbon-medium` | `medium` | `flash` | Pool Google Unificado (5h + Semanal) | `★★☆☆☆` | Implementação padrão de engenharia e documentação técnica |
| 12 | `gemini-3.8-flash-high` | `high` | `flash` | Pool Google Unificado (5h + Semanal) | `★★★☆☆` | Implementação média-alta com maior profundidade mantendo custo de família Flash |
| 13 | `gpt-oss-120b-medium` | `medium` | `flash` | Pool Independente GPT-OSS 120B | `★☆☆☆☆` | **1º failover cross-family Cost-First** em `medium` (pool independente econômico) |
| 14 | `claude-sonnet-5-5-medium` | `medium` | `flash` | Pool Independente Claude 5.5 | `★★☆☆☆` | Failover cross-family padrão para implementação delimitada e refatorações médias |
| 15 | `gemini-4-hydrogen-high` | `high` | `pro` | Pool Google Unificado (5h + Semanal) | `★★★☆☆` | Arquitetura, debugging multi-arquivo e validação de invariantes |
| 16 | `gemini-4-neon-high` | `high` | `pro` | Pool Google Unificado (5h + Semanal) | `★★★☆☆` | Clean Architecture / Ports & Adapters, concorrência e suítes BVA |
| 17 | `gemini-4-carbon-high` | `high` *(teto `max`)* | `pro` / `inherit` | Pool Google Unificado (5h + Semanal) | `★★★☆☆` | Refatoração estrutural pesada, revisão profunda e contratos críticos |
| 18 | `gemini-4-hydrogen-xhigh` | `xhigh` *(teto `max`)* | `pro` / `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★☆` | Raciocínio estendido para provas, concorrência complexa e auditoria profunda |
| 19 | `gemini-4-neon-xhigh` | `xhigh` *(teto `max`)* | `pro` / `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★☆` | Problemas algorítmicos avançados, debugging forense e revisão de fronteira |
| 20 | `claude-sonnet-5-5-high` | `high` | `pro` | Pool Independente Claude 5.5 | `★★★☆☆` | **1º failover cross-family Cost-First** em `high` (arquitetura e code review) |
| 21 | `claude-opus-5-5-medium` | `medium` | `pro` | Pool Independente Claude 5.5 | `★★★☆☆` | Failover cross-family equilibrado para raciocínio complexo sem custo de `opus-high` |
| 22 | `gemini-4-argon-medium` | `medium` | `inherit` | Pool Google Unificado (5h + Semanal) | `★★★☆☆` | Raciocínio de fronteira com latência moderada (alternativa para sessão principal) |
| 23 | `gemini-4-argon-high` | `high` *(teto `max`)* | `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★☆` | Decisões arquiteturais inéditas, design de fronteira e auditorias críticas |
| 24 | `claude-opus-5-5-high` | `high` *(teto `max`)* | `inherit` | Pool Independente Claude 5.5 | `★★★★☆` | Failover cross-family de fronteira máxima (auditoria adversarial e provas) |
| 25 | `gemini-pro-orchestrator-neon` | `max` | `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★★` | Modo Orquestrador nativo (Neon) — evitar na sessão principal por dupla orquestração |
| 26 | `gemini-pro-orchestrator` | `max` | `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★★` | Modo Orquestrador nativo padrão — teto máximo de planejamento multi-estágio |
| 27 | `gemini-pro-orchestrator-argon` | `max` | `inherit` | Pool Google Unificado (5h + Semanal) | `★★★★★` | Modo Orquestrador nativo (Argon) — teto máximo de planejamento de fronteira |

---

## ⏱️ 3. Multiplicadores de Esforço

| Nível de Esforço | Multiplicador Aproximado de Cota | Perfil Cognitivo |
| :--- | :--- | :--- |
| **`low`** | **1x** | Triagem rápida, discovery estrutural, I/O e mecânica determinística |
| **`medium`** | **~2x–3x** | Operação padrão de engenharia, implementação delimitada e orquestração ágil |
| **`high`** | **~4x–6x** | Arquitetura profunda, refatoração complexa, concorrência e raciocínio multi-etapa |
| **`xhigh`** | **~8x–12x** | Raciocínio estendido de fronteira para problemas algorítmicos, provas e auditorias |
| **`max`** | **~10x–15x+** | Teto máximo de raciocínio, planejamento multi-estágio e orquestradores nativos |

> **Regra de Economia:** Nunca escale de `low` (1x) para `high` (4x–6x) ou `xhigh` (8x–12x) se `medium` (~2x–3x) resolver com segurança. Na dúvida, comece no nível inferior (Cost-First).

---

## 🧭 4. Guia de Classificação `COMPLEXITY` / `SEVERITY` $\rightarrow$ Tier (`invoke_subagent`)

Aplicável ao `orchestrator` (roteamento) e aos subagentes ao preencher `STATUS: NEED`:

| `COMPLEXITY` / `SEVERITY` | Tier `invoke_subagent` | Critério Objetivo | Regra Cost-First (Em Ambiguidade) |
| :--- | :--- | :--- | :--- |
| `COMPLEXITY: low` | **`"flash_lite"`** | Discovery, listagem, leitura de manifestos/logs, status Git, checagem rápida, formatação | Empate `low` vs `medium` $\rightarrow$ usar **`low` (`"flash_lite"`)** |
| `COMPLEXITY: medium` | **`"flash"`** | Implementação delimitada, fix pontual, script, query, Dockerfile, teste unitário, docs | Empate `medium` vs `high` $\rightarrow$ usar **`medium` (`"flash"`)** |
| `COMPLEXITY: high` *(ou `SEVERITY: high \| critical`)* | **`"pro"`** | Arquitetura/Ports & Adapters, concorrência crítica, refatoração pesada, BVA exaustivo, falhas `high`/`critical` de QA/AppSec/CI | Empate `high` vs `extreme` $\rightarrow$ usar **`high` (`"pro"`)** |
| `COMPLEXITY: extreme` | **`"inherit"`** | Decisão arquitetural inédita, algoritmo/prova extrema, auditoria adversarial multi-perspectiva | Usar apenas quando `"pro"` for insuficiente por evidência objetiva |

---

## 🔄 5. Cadeias de Failover Cross-Family (`429 RESOURCE_EXHAUSTED`)

Quando um subagente (`invoke_subagent`) ou worker (`swarm`) falhar na largada ou interromper no meio com `RESOURCE_EXHAUSTED (HTTP 429)`, o `orchestrator` deve redirecionar automaticamente preservando progresso parcial no workspace (ou usando `swarm(action="model", name="<worker>", model="<novo-modelo>")` para preservar 100% do histórico), seguindo **sempre a ordem Cost-First (mais barato capaz primeiro)**:

1. **Em `invoke_subagent`:**
   * Manter preferência pelo menor tier capaz: `"flash_lite"` $\rightarrow$ `"flash"` $\rightarrow$ `"pro"` $\rightarrow$ `"inherit"` (ou retornar para `"flash"`/`"flash_lite"` se o pool do tier superior esgotar e a subtarefa couber).
   * Se o Pool Google unificado esgotar na sessão, recomende ou redirecione workers para pools independentes (`gpt-oss-120b-medium` / `claude-sonnet-5-5-*`).
2. **Em `swarm` (Failover In-Place Ordenado por Cost-First):**
   * **Esforço `low` (Tier 1 — `flash_lite`):**
     `[Pool Google: gemini-3.8-flash-low -> gemini-4-hydrogen-low -> gemini-4-neon-low -> gemini-4-carbon-low -> gemini-4-argon-low]` $\rightarrow$ **Cross-Family:** **`claude-sonnet-5-5-low`** (`★☆☆☆☆`) $\rightarrow$ `gpt-oss-120b-medium` (`★☆☆☆☆`, fallback independente econômico) $\rightarrow$ `claude-opus-5-5-low` (`★★☆☆☆`).
   * **Esforço `medium` (Tier 2 — `flash`):**
     `[Pool Google: gemini-3.8-flash-medium -> gemini-4-hydrogen-medium -> gemini-4-neon-medium -> gemini-4-carbon-medium -> gemini-3.8-flash-high -> gemini-4-argon-medium]` $\rightarrow$ **Cross-Family:** **`gpt-oss-120b-medium`** (`★☆☆☆☆`) $\rightarrow$ **`claude-sonnet-5-5-medium`** (`★★☆☆☆`) $\rightarrow$ `claude-opus-5-5-medium` (`★★★☆☆`).
   * **Esforço `high` (Tier 3 — `pro`):**
     `[Pool Google: gemini-4-hydrogen-high -> gemini-4-neon-high -> gemini-4-carbon-high -> gemini-3.8-flash-high -> gemini-4-argon-high]` $\rightarrow$ **Cross-Family:** **`claude-sonnet-5-5-high`** (`★★★☆☆`) $\rightarrow$ `claude-opus-5-5-medium` (`★★★☆☆`) $\rightarrow$ `claude-opus-5-5-high` (`★★★★☆`).
   * **Esforço `xhigh` (Tier 3/4 — `pro` / `inherit`):**
     `[Pool Google: gemini-4-hydrogen-xhigh -> gemini-4-neon-xhigh]` $\rightarrow$ **Cross-Family:** **`claude-sonnet-5-5-high`** (`★★★☆☆`, se suficiente) $\rightarrow$ **`claude-opus-5-5-high`** (`★★★★☆`).
   * **Esforço `max` / Frontier & Orquestradores (Tier 4 — `inherit`):**
     `[Pool Google: gemini-4-argon-medium -> gemini-4-carbon-high -> gemini-4-argon-high -> gemini-4-hydrogen-xhigh -> gemini-4-neon-xhigh -> gemini-pro-orchestrator-neon -> gemini-pro-orchestrator -> gemini-pro-orchestrator-argon]` $\rightarrow$ **Cross-Family:** **`claude-opus-5-5-medium`** (`★★★☆☆`, se suficiente) $\rightarrow$ **`claude-opus-5-5-high`** (`★★★★☆`).
