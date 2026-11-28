🌐 **Idiomas:** [Português (pt-BR)](./README.md) | [English](./README.en.md) | **Español** | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Ecosistema Multi-Agente en Topología Estrella

Arquitectura global, *host-agnostic* y orientada a contratos para orquestar agentes autónomos bajo `~/.gemini/`. Combina **Topología Estrella + DAG Fan-Out**, **Memoria Cognitiva en 2 Capas (L1 + L2 SQLite FTS5)**, **Biblioteca de Scripts Reutilizables**, **Pipeline Universal de Calidad (`dev <-> calidad / seguridad / CI`)** y **Enrutamiento Cognitivo con Failover Cross-Family**.

---

## 1. Arquitectura en Topología Estrella y Ley Cero

El runtime adopta **Arranque Polimórfico** definido en la constitución global ([`GEMINI.md`](./GEMINI.md)):

- **Sesión Principal (`orchestrator`):** Actúa estrictamente como **Planificador DAG**, **Enrutador Cognitivo**, **Single-Writer** de `CORE.md` y `DIRECTORY.tsv`, y sintetizador ejecutivo. Opera bajo **Zero Project I/O** (nunca lee código ni ejecuta comandos de proyecto; delega todo *discovery* a `flash_lite`). Solo puede leer `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md` y `/tmp/agy-handoffs/` únicamente ante escalados `NEED -> orchestrator` o petición explícita del usuario.
- **Agentes Especialistas Modulares (Descubiertos vía `DIRECTORY.tsv`):** Invocados mediante `[SUBAGENT_TASK]`, leen en paralelo `CORE.md`, `COMMON_INSTRUCTIONS.md` y su propio `AGENT.md` (además de una definición base compartida opcional cuando declaran `EXTENDS: <ruta>`).
- **Herencia Base de Ingeniería (`EXTENDS`):** Los agentes especialistas de desarrollo pueden extender un contrato base compartido para imponer **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Rendimiento y Volumetría Extremos**, **Cero Comentarios/Docstrings**, **Pruebas Exhaustivas (Unitarias, Componente, Integración + BVA)**, **Patrones GoF Bajo Demanda**, **Doc-Sync Gate**, **Local CI Gate** y handoff obligatorio hacia agentes especialistas de calidad y seguridad.

```mermaid
flowchart LR
    U["Usuario"] --> O["orchestrator (DAG y Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["Agente Generalista de Fallback"]
    O -->|"Dev Fan-Out"| DEV["Agentes Especialistas de Desarrollo"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Reúso de Sesión / quality_gate.py"| QG["Agentes Especialistas de Calidad, Seguridad y CI"]
    QG -->|"Hallazgos (STATUS: NEED)"| DEV
    QG -->|"Aprobación (STATUS: COMPLETED)"| O
    O -->|"Síntesis Ejecutiva"| U
```

### Ley Cero Inviolable

1. **Zero Assumptions:** Ningún agente decide silenciosamente ante ambigüedades en reglas de negocio, arquitectura, contratos/schemas, dependencias o seguridad; debe emitir `STATUS: NEED` (`target_domain: "orchestrator"`) con opciones y recomendación técnica.
2. **Git Seguro:** Prohibición absoluta de `git commit`, `git tag` o `git push` sin autorización expresa en el turno actual.
3. **Portabilidad Host-Agnostic y Agnosticismo Público (SSOT):** Los datos del usuario, el entorno local y los catálogos privados de agentes especialistas o proyectos personales residen exclusivamente en `CORE.md`, `DIRECTORY.tsv` y L2 (`archival.db`); los artefactos estáticos y docs públicos (`README*.md`) solo usan `~/`, detección dinámica (`/etc/os-release`, `command -v`) y referencias genéricas a **agentes especialistas**.
4. **Anti-Amnesia y Claim-Check:** Las salidas extensas y payloads `> 500` caracteres se escriben íntegramente en `/tmp/agy-handoffs/`.
5. **Auto-Persistencia y Doc-Sync:** Las correcciones y preferencias del usuario se persisten de inmediato en L2 (`mem`) y en los `AGENT.md`; las evoluciones del ecosistema mantienen `README.md`, `README.en.md`, `README.es.md` y `README.zh-CN.md` sincronizados en el mismo turno.

---

## 2. Sistema de Memoria en 2 Capas (Tier-1 + Tier-2)

| Capa | Artefacto / Motor | Presupuesto y Concurrencia | Responsabilidad |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` líneas (`mem check-core`); **Single-Writer** (`orchestrator`) | Identidad del usuario, invariantes globales y punteros L2 con paridad 1:1 respecto al template. |
| **Tier-1 (Catálogo O(1))** | `~/.gemini/agents/DIRECTORY.tsv` | TSV de 6 columnas (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Índice compacto leído únicamente por `orchestrator` para enrutamiento instantáneo entre agentes especialistas. |
| **Tier-2 (Motor L2)** | `~/.gemini/memory/archival.db` + CLI `~/.gemini/memory/mem` | SQLite WAL + FTS5 Schema v3 (`busy_timeout=30000`, bloqueos seguros en paralelo) | Almacenamiento perenne con historial (`memory_history`), procedencia, soft-delete, backup online y `--json`. |

### Las 7 Memorias Cognitivas (`kind`) y CLI `mem`

- **Tipos:** `fact` (hechos/configs, TTL por defecto 30d), `learning` (diagnósticos post-error con `[DEAD-ENDS / TENTATIVAS DESCARTADAS]` obligatorio), `behavior` (heurísticas), `decision` (ADRs), `invariant` (reglas permanentes), `playbook` (procedimientos) y **Memoria Prospectiva** (`defer` / `due` / `done`).
- **Comandos principales:**
  - Búsqueda híbrida (BM25 + recencia + hits + sinónimos): `~/.gemini/memory/mem search "<query>" [--ns <ns>] [--limit 5] [--json]`
  - Lectura exacta y upsert con procedencia: `mem get <ns> "<topic>" [--json]` | `mem upsert <ns> <kind> "<topic>" "<contenido>" ["<tags>"] [--ttl <días|none>] [--source "<agente>"] [--confidence <0.0..1.0>]`
  - Auditoría, versionado y mantenimiento: `mem history`, `mem delete` / `mem restore`, `mem gc`, `mem backup`, `mem verify`, `mem recall-error`, `mem link`, `mem syn`, `mem check-core`, `mem promote`, `mem export-md` / `mem import-md`.

---

## 3. Biblioteca de Scripts Reutilizables (`~/.gemini/scripts/`)

Estructura *host-agnostic* para evitar reinventar automatizaciones recurrentes:

- **Estructura:** `~/.gemini/scripts/{workflows,python,shell}/` con índice O(1) en `~/.gemini/scripts/INDEX.tsv` (`id`, `runner`, `tags`, `args`, `path`, `summary`).
- **CLI `scripts-idx` (`~/.gemini/scripts/scripts-idx`):** Soporta `add`, `update`, `remove` (`rm`/`delete`), `search`, `list` y `validate` (`check`), todos con soporte para `--json` (salida JSON estructurada en `stdout` y errores JSON estructurados en `stderr` preservando códigos de salida).
- **Workflow `workflows/quality_gate.py`:** Script para `run_workflow` que automatiza el ciclo iterativo entre agentes especialistas de desarrollo y auditores de calidad/seguridad (+ CI opcional), aceptando `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` por defecto) y `max_rounds` (`3` por defecto), devolviendo `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED` o `EXTERNAL_DOMAIN_NEEDED`.
- **Higiene Automática y CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** Utilidad `python3` para limpieza segura depth-1 (anti-symlink) de archivos regulares con más de 24h (`> 1440` min) en `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), ejecutada también automáticamente al escribir nuevos handoffs y durante `quality_gate.py`.
- **Contexto de Commit y CLI `python/git_commit_context.py` (`git-commit-context`):** Utilidad `python3` *read-only* de passada única que recopila `status -z` (con detección de anomalías), manifiestos SSOT, etiquetas SemVer, diffs filtrados (sin traducciones `README.*.md` redundantes ni lockfiles) y escaneo enmascarado de secretos (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), usada por agentes especialistas de control de versiones en el *fast-path* de commits.

---

## 4. Pipeline de Calidad, Claim-Check y Auto-Model Routing

### Pipeline Universal (`dev <-> calidad / seguridad / CI`) y Reutilización de Sesión

1. **Handoff Post-Cambio (`dev -> auditores`):** Los agentes especialistas de desarrollo cierran cambios de código, configuración, infra o scripts emitiendo `STATUS: NEED` hacia los agentes especialistas de calidad y seguridad (y CI cuando aplica) registrados en `DIRECTORY.tsv`, tras validar cero comentarios, SemVer y Doc-Sync Gate.
2. **Devolución Forense y Reutilización de Sesión (`send_message`):** Si los agentes especialistas de calidad, seguridad o CI detectan hallazgos, emiten `STATUS: NEED` hacia `<dev-stack>` con un informe accionable. El `orchestrator` mantiene activo el `conversationId` de `dev` y los auditores vía `send_message` (caché caliente) o delega el bucle vía `run_workflow` usando `workflows/quality_gate.py` hasta aprobar con `STATUS: COMPLETED`.
3. **SemVer Ownership y Doc-Sync Gate:** Todo cambio funcional/fix/breaking actualiza automáticamente el manifiesto SSOT (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile y `--version` vinculado al manifiesto, reportando el tag sugerido `vX.Y.Z` (sin commit/tag/push autónomo) y actualizando `README*`, `docs/` y `CHANGELOG.md` en el mismo turno.

### Protocolo M2M Claim-Check y Modos de Escalado

- **Sobre `<= 500` caracteres + `PAYLOAD_FILE`:** Cualquier `NEED`/`RESULT` mayor a 500 caracteres o con informes/evidencias guarda el 100% del contenido bruto en `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` y envía solo el sobre corto + `PAYLOAD_FILE`. El `orchestrator` reenvía `PAYLOAD_FILE` entre subagentes sin leerlo. (Los agentes especialistas de control de versiones mantienen mensajes de commit/PR en `/tmp/` mostrando solo la ruta absoluta literal.)
- **Metadatos de Enrutamiento:** `COMPLEXITY` (`low | medium | high | extreme`) obligatorio y `SEVERITY` (`info | low | medium | high | critical`) obligatorio en hallazgos de agentes especialistas de calidad, seguridad y CI.
- **Escalado:** `invoke_subagent` (por defecto paralelo/ortogonal), `run_workflow` (*fan-out* masivo, pipelines multi-etapa o `quality_gate.py`) y `/swarm` (tablero peer-to-peer iniciado solo bajo invocación explícita del usuario, aplicando el mismo patrón Claim-Check).

### Auto-Model Routing y Failover Cross-Family (`429 RESOURCE_EXHAUSTED`)

- **SSOT ([`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)) y Regla Cost-First:** Centraliza el catálogo completo de 27 modelos nativos, niveles de esfuerzo, costo relativo de cuota, multiplicadores (`1x` en `low` hasta `10x–15x+` en `max`) y cadenas de failover. Bajo la regla **Cost-First**, ante cualquier ambigüedad de enrutamiento o empate técnico, elige siempre el modelo/nivel más barato capaz.

| Nivel Cognitivo | `invoke_subagent` | Niveles de Esforzo | Pools y Modelos Nativos (`swarm`) | Failover Automático `429` |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Baja)** | `"flash_lite"` | `low` | Pool Google (`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`) \| Claude 5.5 (`claude-{sonnet,opus}-5-5-low`) | Pool Google unificado (ventana 5h + semanal) $\leftrightarrow$ pools independientes Claude 5.5 |
| **Tier 2 (Media)** | `"flash"` | `medium` (+ `3.8-flash-high`) | Pool Google (`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`) \| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Pool Google $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3 (Alta)** | `"pro"` | `high` / `xhigh` | Pool Google (`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`) \| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Pool Google $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4 (Frontera)** | `"inherit"` | `xhigh` / `max` | Pool Google (`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`) \| `claude-opus-5-5-high` | Pool Google $\leftrightarrow$ `claude-opus-5-5-high` (o `swarm(action="model", ...)` in-place) |

---

## 5. Arquitectura Modular de Agentes Especialistas (`DIRECTORY.tsv`)

Además de `orchestrator`, el ecosistema adopta un **modelo conectable y dinámico de agentes especialistas** aislados por dominio, sin listados fijos ni acoplamiento en la documentación pública:

- **Descubrimiento y Registro Dinámico (`~/.gemini/agents/DIRECTORY.tsv`):** Todos los **agentes especialistas** locales y contextos de proyecto se indexan dinámicamente en `DIRECTORY.tsv` (6 columnas: `domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`, con `kind` en `global | specialist | project`). Solo `orchestrator` lee este índice en el Turno 1 para enrutar subtareas en O(1).
- **Contrato Declarativo (`AGENT.md`) y Herencia Opcional (`EXTENDS`):** Cada agente especialista define sus reglas, invariantes y alcance en `~/.gemini/agents/<agent-id>/AGENT.md`, pudiendo extender una base compartida mediante `EXTENDS` y persistir conocimiento perenne en su espacio de nombres L2 vía `~/.gemini/memory/mem`.
- **Evolución Continua y Fallback Generalista:** Las tareas sin dominio dedicado recurren a un agente generalista de fallback; al cierre de cada entrega, `orchestrator` evalúa si conviene proponer nuevos **agentes especialistas** para ampliar la cobertura modular.
- **Invariante de Agnosticismo Público (Zero-Leak):** Los documentos públicos versionados (`README*.md`) y artefactos base compartibles nunca exponen catálogos personales, nombres específicos de especialistas ni espacios de nombres de proyectos privados, manteniendo estricta separación entre el núcleo portátil y los plugins locales.
