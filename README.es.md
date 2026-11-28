🌐 **Idiomas:** [Português (pt-BR)](./README.md) | [English](./README.en.md) | **Español** | [简体中文](./README.zh-CN.md)

# 🚀 Antigravity: Ecosistema Multi-Agente en Topología Estrella

Arquitectura global, *host-agnostic* y orientada a contratos para orquestar agentes autónomos bajo `~/.gemini/`. Combina **Topología Estrella + DAG Fan-Out**, **Memoria Cognitiva en 2 Capas (L1 + L2 SQLite FTS5)**, **Biblioteca de Scripts Reutilizables**, **Pipeline Universal de Calidad (`dev <-> qa / appsec / ci-cd`)** y **Enrutamiento Cognitivo con Failover Cross-Family**.

---

## 1. Arquitectura en Topología Estrella y Ley Cero

El runtime adopta **Arranque Polimórfico** definido en la constitución global ([`GEMINI.md`](./GEMINI.md)):

- **Sesión Principal (`orchestrator`):** Actúa estrictamente como **Planificador DAG**, **Enrutador Cognitivo**, **Single-Writer** de `CORE.md` y `DIRECTORY.tsv`, y sintetizador ejecutivo. Opera bajo **Zero Project I/O** (nunca lee código ni ejecuta comandos de proyecto; delega todo *discovery* a `flash_lite`). Solo puede leer `CORE.md`, `CORE.template.md`, `DIRECTORY.tsv`, `orchestrator/AGENT.md`, [`agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md), `~/.gemini/scripts/INDEX.tsv`, `run-workflow/SKILL.md` y `/tmp/agy-handoffs/` únicamente ante escalados `NEED -> orchestrator` o petición explícita del usuario.
- **22 Agentes Especialistas + Herencia `agent-dev-base`:** Invocados mediante `[SUBAGENT_TASK]`, leen en paralelo `CORE.md`, `COMMON_INSTRUCTIONS.md` y su `AGENT.md` (además de [`agent-dev-base/AGENT.md`](./agents/agent-dev-base/AGENT.md) cuando declaran `EXTENDS: agent-dev-base`).
- **Base Abstracta `agent-dev-base`:** Impone **SOLID**, **Ports & Adapters (Hexagonal)**, **KISS**, **DRY**, **Rendimiento y Volumetría Extremos**, **Cero Comentarios/Docstrings** (gate `~/.gemini/tools/check-zero-comments`), **Pruebas Exhaustivas (Unitarias, Componente, Integración + BVA)**, **Patrones GoF Bajo Demanda**, **Doc-Sync Gate**, **Local CI Gate** (`zizmor`, `actionlint`, paridad 1:1 con workflows) y handoff obligatorio `dev -> ["qa", "appsec"]`.

```mermaid
flowchart LR
    U["Usuario"] --> O["orchestrator (DAG y Auto-Model Router)"]
    O -->|"Discovery (flash_lite)"| D["agent-default"]
    O -->|"Dev Fan-Out"| DEV["Especialistas Dev (EXTENDS: agent-dev-base)"]
    DEV -->|"STATUS: NEED + PAYLOAD_FILE"| O
    O -->|"Reúso de Sesión / quality_gate.py"| QG["agent-qa + agent-appsec + agent-ci-cd"]
    QG -->|"Hallazgos (STATUS: NEED)"| DEV
    QG -->|"Aprobación (STATUS: COMPLETED)"| O
    O -->|"Síntesis Ejecutiva"| U
```

### Ley Cero Inviolable

1. **Zero Assumptions:** Ningún agente decide silenciosamente ante ambigüedades en reglas de negocio, arquitectura, contratos/schemas, dependencias o seguridad; debe emitir `STATUS: NEED` (`target_domain: "orchestrator"`) con opciones y recomendación técnica.
2. **Git Seguro:** Prohibición absoluta de `git commit`, `git tag` o `git push` sin autorización expresa en el turno actual.
3. **Portabilidad Host-Agnostic (SSOT):** Los datos del usuario y entorno local residen exclusivamente en `CORE.md` y L2 (`archival.db`); los artefactos estáticos solo usan `~/` y detección dinámica (`/etc/os-release`, `command -v`).
4. **Anti-Amnesia y Claim-Check:** Las salidas extensas y payloads `> 500` caracteres se escriben íntegramente en `/tmp/agy-handoffs/`.
5. **Auto-Persistencia y Doc-Sync:** Las correcciones y preferencias del usuario se persisten de inmediato en L2 (`mem`) y en los `AGENT.md`; las evoluciones del ecosistema mantienen `README.md`, `README.en.md`, `README.es.md` y `README.zh-CN.md` sincronizados en el mismo turno.

---

## 2. Sistema de Memoria en 2 Capas (Tier-1 + Tier-2)

| Capa | Artefacto / Motor | Presupuesto y Concurrencia | Responsabilidad |
| :--- | :--- | :--- | :--- |
| **Tier-1 (L1 Hot Cache)** | `~/.gemini/memory/CORE.md` + `CORE.template.md` | `<= 60` líneas (`mem check-core`); **Single-Writer** (`orchestrator`) | Identidad del usuario, invariantes globales y punteros L2 con paridad 1:1 respecto al template. |
| **Tier-1 (Catálogo O(1))** | `~/.gemini/agents/DIRECTORY.tsv` | TSV de 6 columnas (`domain`, `kind`, `path`, `extends`, `l2_topics`, `summary`) | Índice compacto leído únicamente por `orchestrator` para enrutamiento instantáneo. |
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
- **Workflow `workflows/quality_gate.py`:** Script para `run_workflow` que automatiza el ciclo iterativo `dev <-> qa / appsec` (+ `ci-cd` opcional), aceptando `dev_domain`, `change_summary`, `payload_file`, `paths`, `include_cicd` (`false` por defecto) y `max_rounds` (`3` por defecto), devolviendo `COMPLETED`, `LEI_ZERO_BLOCKED`, `MAX_ROUNDS_REACHED` o `EXTERNAL_DOMAIN_NEEDED`.
- **Higiene Automática y CLI `python/handoff_cleanup.py` (`handoff-cleanup`):** Utilidad `python3` para limpieza segura depth-1 (anti-symlink) de archivos regulares con más de 24h (`> 1440` min) en `/tmp/agy-handoffs/` (`--dir`, `--max-age-minutes`, `--dry-run`, `--ensure-dir`, `--json`), ejecutada también automáticamente al escribir nuevos handoffs y durante `quality_gate.py`.
- **Contexto de Commit y CLI `python/git_commit_context.py` (`git-commit-context`):** Utilidad `python3` *read-only* de pasada única que recopila `status -z` (con detección de anomalías), manifiestos SSOT, etiquetas SemVer, diffs filtrados (sin traducciones `README.*.md` redundantes ni lockfiles) y escaneo enmascarado de secretos (`--repo`, `--mode`, `--files`, `--max-diff-lines`, `--json`), usada por `agent-git` en su *fast-path* de commits.

---

## 4. Pipeline de Calidad, Claim-Check y Auto-Model Routing

### Pipeline Universal (`dev <-> qa / appsec / ci-cd`) y Reutilización de Sesión

1. **Handoff Post-Cambio (`dev -> ["qa", "appsec"]`):** Los agentes de desarrollo (`EXTENDS: agent-dev-base`) cierran cambios de código, configuración, infra o scripts emitiendo `STATUS: NEED` hacia `["qa", "appsec"]` (o `["qa", "appsec", "ci-cd"]` cuando aplica), tras validar `check-zero-comments`, SemVer y Doc-Sync Gate.
2. **Devolución Forense y Reutilización de Sesión (`send_message`):** Si `agent-qa`, `agent-appsec` o `agent-ci-cd` detectan hallazgos, emiten `STATUS: NEED` hacia `<dev-stack>` con un informe accionable. El `orchestrator` mantiene activo el `conversationId` de `dev` y los auditores vía `send_message` (caché caliente) o delega el bucle vía `run_workflow` usando `workflows/quality_gate.py` hasta aprobar con `STATUS: COMPLETED`.
3. **SemVer Ownership y Doc-Sync Gate:** Todo cambio funcional/fix/breaking actualiza automáticamente el manifiesto SSOT (`Cargo.toml`, `package.json`, `pyproject.toml`, etc.), lockfile y `--version` vinculado al manifiesto, reportando el tag sugerido `vX.Y.Z` (sin commit/tag/push autónomo) y actualizando `README*`, `docs/` y `CHANGELOG.md` en el mismo turno.

### Protocolo M2M Claim-Check y Modos de Escalado

- **Sobre `<= 500` caracteres + `PAYLOAD_FILE`:** Cualquier `NEED`/`RESULT` mayor a 500 caracteres o con informes/evidencias guarda el 100% del contenido bruto en `/tmp/agy-handoffs/<YYYYMMDD-HHMMSS>-<agent-id>-<need|result>.md` y envía solo el sobre corto + `PAYLOAD_FILE`. El `orchestrator` reenvía `PAYLOAD_FILE` entre subagentes sin leerlo. (`agent-git` mantiene mensajes de commit/PR en `/tmp/` mostrando solo la ruta absoluta literal.)
- **Metadatos de Enrutamiento:** `COMPLEXITY` (`low | medium | high | extreme`) obligatorio y `SEVERITY` (`info | low | medium | high | critical`) obligatorio en hallazgos de `qa`/`appsec`/`ci-cd`.
- **Escalado:** `invoke_subagent` (por defecto paralelo/ortogonal), `run_workflow` (*fan-out* masivo, pipelines multi-etapa o `quality_gate.py`) y `/swarm` (tablero peer-to-peer iniciado solo bajo invocación explícita del usuario, aplicando el mismo patrón Claim-Check).

### Auto-Model Routing y Failover Cross-Family (`429 RESOURCE_EXHAUSTED`)

- **SSOT ([`~/.gemini/agents/MODEL_ROUTING.md`](./agents/MODEL_ROUTING.md)) y Regla Cost-First:** Centraliza el catálogo completo de 27 modelos nativos, niveles de esfuerzo, costo relativo de cuota, multiplicadores (`1x` en `low` hasta `10x–15x+` en `max`) y cadenas de failover. Bajo la regla **Cost-First**, ante cualquier ambigüedad de enrutamiento o empate técnico, elige siempre el modelo/nivel más barato capaz.

| Nivel Cognitivo | `invoke_subagent` | Niveles de Esfuerzo | Pools y Modelos Nativos (`swarm`) | Failover Automático `429` |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Baja)** | `"flash_lite"` | `low` | Pool Google (`gemini-3.8-flash-low`, `gemini-4-{hydrogen,neon,carbon,argon}-low`) \| Claude 5.5 (`claude-{sonnet,opus}-5-5-low`) | Pool Google unificado (ventana 5h + semanal) $\leftrightarrow$ pools independientes Claude 5.5 |
| **Tier 2 (Media)** | `"flash"` | `medium` (+ `3.8-flash-high`) | Pool Google (`gemini-3.8-flash-{medium,high}`, `gemini-4-{hydrogen,neon,carbon}-medium`) \| `gpt-oss-120b-medium`, `claude-sonnet-5-5-medium` | Pool Google $\leftrightarrow$ `gpt-oss-120b-medium` $\leftrightarrow$ `claude-sonnet-5-5-medium` |
| **Tier 3 (Alta)** | `"pro"` | `high` / `xhigh` | Pool Google (`gemini-4-{neon,carbon,hydrogen}-high`, `gemini-4-{neon,hydrogen}-xhigh`) \| `claude-sonnet-5-5-high`, `claude-opus-5-5-medium` | Pool Google $\leftrightarrow$ `claude-sonnet-5-5-high` $\leftrightarrow$ `claude-opus-5-5-{medium,high}` |
| **Tier 4 (Frontera)** | `"inherit"` | `xhigh` / `max` | Pool Google (`gemini-4-argon-{medium,high}`, `gemini-4-carbon-high`, `gemini-4-{neon,hydrogen}-xhigh`, `gemini-pro-orchestrator*`) \| `claude-opus-5-5-high` | Pool Google $\leftrightarrow$ `claude-opus-5-5-high` (o `swarm(action="model", ...)` in-place) |

---

## 5. Catálogo Completo de los 22 Agentes Especialistas (`DIRECTORY.tsv`)

Además de `orchestrator` y la base abstracta `agent-dev-base`, el ecosistema cuenta con **22 especialistas registrados**:

| Dominio (`domain`) | Definición (`AGENT.md`) | Herencia (`extends`) | Namespace / Tópicos L2 | Alcance Resumido |
| :--- | :--- | :--- | :--- | :--- |
| `default` | [`agent-default`](./agents/agent-default/AGENT.md) | `-` | `default` | Fallback generalista (Shell, Linux, Python/scripts, Web Search, Bootstrap `mem init`). |
| `git` | [`agent-git`](./agents/agent-git/AGENT.md) | `-` | `git` (`commit-message-3-blocks`, `commit-semver-audit`, etc.) | Mensajes de commit (3 bloques) y PRs (4 bloques) en `/tmp/` (ruta literal pura) + auditoría SemVer SSOT; read-only. |
| `ts-mcp` | [`agent-ts-mcp`](./agents/agent-ts-mcp/AGENT.md) | `dev-base` | `ts-mcp` (`architecture-and-mcp-invariants`) | Ingeniería TypeScript/Node.js, servidores/clientes MCP, CLIs, Ports & Adapters, álgebra `Result` y procedencia. |
| `android-re` | [`agent-android-re`](./agents/agent-android-re/AGENT.md) | `-` | `android-re` (`android-static-triage-invariants`) | Triaje estático read-only de paquetes Android (`.apk`, `.apkm`, `.xapk`, `.aab`), AXML/DEX/`.so` y JADX headless. |
| `android-dev` | [`agent-android-dev`](./agents/agent-android-dev/AGENT.md) | `dev-base` | `android-dev` (`android-clean-room-dev-invariants`) | Android nativo en Kotlin, Jetpack Compose, Clean Architecture/MVVM, `MediaProjection`, `AccessibilityService` e IA on-device. |
| `python` | [`agent-python`](./agents/agent-python/AGENT.md) | `dev-base` | `python` (`python-engineering-and-scraping-invariants`) | Python 3.11+, empaquetado PEP 517/621 (`hatchling`/`uv`/`venv`), CLIs (`click`/`rich`), HTTP/scraping IPv4 (`httpx`) y EPUB. |
| `linux-desktop` | [`agent-linux-desktop`](./agents/agent-linux-desktop/AGENT.md) | `-` | `linux-desktop` (`linux-desktop-invariants`) | Administración Linux Desktop, paquetes (`apt`/`dnf`/`pacman`/Flatpak `--user`), Wayland/X11 y red dual-stack IPv4/IPv6. |
| `web` | [`agent-web`](./agents/agent-web/AGENT.md) | `dev-base` | `web` (`modern-web-frontend-invariants`, `responsive-breakpoint-rules`) | Web Frontend moderna y apps estáticas (HTML5 semántico, CSS3 responsivo, Vanilla JS ES6+, Web APIs, a11y, GitHub Pages). |
| `oreilly-dl` | [`agent-oreilly-dl`](./agents/agent-oreilly-dl/AGENT.md) | `dev-base` | `oreilly-dl` (`fast-path-download-playbook`, `architecture-and-pipeline-invariants`, `build-and-install`) | CLI Python (`oreilly-dl`), fast-path directo, scraping IPv4/Firefox UA, extracción JWT/cookies y EPUB 3.0. |
| `rust` | [`agent-rust`](./agents/agent-rust/AGENT.md) | `dev-base` | `rust` (`rust-engineering-invariants`) | Rust 2024/2021, Ports & Adapters, borrow checker, Tokio (concurrencia/semáforos), streaming ZIP/EPUB y SQLite. |
| `epub-translator` | [`agent-epub-translator`](./agents/agent-epub-translator/AGENT.md) | `dev-base` | `epub-translator` (`translation-pipeline-invariants`) | Traducción autónoma de EPUB vía CLI global `epub-translator-google`, Antigravity/Gemini, Google Free/Cloud y caché SQLite. |
| `kotlin` | [`agent-kotlin`](./agents/agent-kotlin/AGENT.md) | `dev-base` | `kotlin` (`kotlin-coding-conventions`, `kotlin-code-examples-and-patterns`) | Kotlin moderno y convenciones oficiales, Coroutines estructuradas, Ports & Adapters y MockK. |
| `qa` | [`agent-qa`](./agents/agent-qa/AGENT.md) | `dev-base` | `qa` (`qa-adversarial-testing-invariants`) | Pruebas adversarias, chaos/fuzzing, auditoría estricta de invariantes (cero comentarios, linters, Doc-Sync) y validación E2E. |
| `appsec` | [`agent-appsec`](./agents/agent-appsec/AGENT.md) | `dev-base` | `appsec` (`appsec-pentest-invariants`) | AppSec, pentesting autónomo (OWASP/API/LLM/Agentic), SAST (OpenGrep/Semgrep/AST-grep), STRIDE/CVSS 3.1, SARIF 2.1.0, Caido y CWE-1236. |
| `go` | [`agent-go`](./agents/agent-go/AGENT.md) | `dev-base` | `go` (`go-engineering-and-tui-invariants`) | Go 1.24+ idiomático, CLIs/TUIs Charmbracelet (`bubbletea`/`bubbles`/`lipgloss`), sidecars IPC, `errgroup` y builds `CGO_ENABLED=0`. |
| `docker-sandbox` | [`agent-docker-sandbox`](./agents/agent-docker-sandbox/AGENT.md) | `dev-base` | `docker-sandbox` (`docker-sandbox-hardening-invariants`) | Docker/OCI y sandboxing seguro (multi-stage fijado, mínimo privilegio, `.git :ro`, cgroups, TOCTOU, PKI runtime y `docker-py`). |
| `react-ts` | [`agent-react-ts`](./agents/agent-react-ts/AGENT.md) | `dev-base` | `react-ts` (`react-ts-spa-invariants`) | SPA moderna en React 19+, TypeScript estricto (`zero any`), Vite, Tailwind CSS v4, `@xyflow/react`, anti-XSS y WCAG 2.1 AA. |
| `llm-agents` | [`agent-llm-agents`](./agents/agent-llm-agents/AGENT.md) | `dev-base` | `llm-agents` (`llm-multi-agent-engineering-invariants`) | Sistemas multi-agente y LLM (`openai-agents`, LiteLLM, MCP bajo demanda), enrutamiento, coerción JSON Schema, guardrails y RBAC. |
| `ci-cd` | [`agent-ci-cd`](./agents/agent-ci-cd/AGENT.md) | `dev-base` | `ci-cd` (`ci-cd-github-actions-invariants`) | Pipelines CI/CD y GitHub Actions (`zizmor-clean`, SHA-40 pinning, `permissions` mínimas, builds musl, `SHA256SUMS.txt`, Local Parity Gate). |
| `linux-gaming` | [`agent-linux-gaming`](./agents/agent-linux-gaming/AGENT.md) | `-` | `linux-gaming` (`linux-gaming-invariants`, `hardware-profile`) | Optimización Linux Gaming (Steam/Proton, Heroic/Lutris, VKD3D/DXVK, PRIME/RADV, Wayland/X11, `ntsync`, `gamescope`, VDF seguro). |
| `fromsoft-modding` | [`agent-fromsoft-modding`](./agents/agent-fromsoft-modding/AGENT.md) | `-` | `fromsoft-modding` (`fromsoft-modding-invariants`) | Ingeniería inversa binaria y modding aislado vía me3/ModEngine2 para títulos FromSoftware (BND4/PARAM, MSB, EMEVD, BHD5/BDT, `.sl2`). |
| `blender` | [`agent-blender`](./agents/agent-blender/AGENT.md) | `dev-base` | `blender` (`blender-5x-and-mcp-invariants`) | Modelado procedural y automatización Blender 5.x (`bpy` Python 3.13), integración MCP (`mcp-for-blender`), CLI headless y checkpoints `.blend`. |
