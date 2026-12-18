# CLAUDE.md — Job Intelligence Platform

Reglas permanentes de este proyecto. Léelas antes de tocar cualquier archivo.

---

## Qué es este sistema

Pipeline de búsqueda de trabajo y generación de CVs. **Local-first y de un solo usuario:** corre en la Mac del dueño; sin auth, sin `user_id`, sin hosting. Otra persona usa su propia copia, con su `knowledge/`, su DB y su propia cuenta de Claude. El pipeline solo corre cuando el usuario lo dispara desde el frontend.

En el código hoy (2026-12-07): relevancia con Kev-4B local, Claude por suscripción vía `claude-agent-sdk` (nunca créditos de API), fuentes de Perú y posts informales, memoria que aprende y postulación en lote. Se arranca con `./start.sh`.

---

## Stack — no negociar

| Capa | Tecnología |
|------|-----------|
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLModel |
| Frontend | Next.js 15, TypeScript, Tailwind v4, shadcn/ui |
| Base de datos | SQLite + sqlite-vec |
| AI | Claude (suscripción) + Kev-4B local · Ollama para embeddings |
| AI fallback | Gemini / OpenRouter / Groq vía el factory |
| Scraping | httpx + BeautifulSoup |
| PDF | pdflatex |
| Scheduling | APScheduler — DESACTIVADO por defecto (SCHEDULER_ENABLED=false) |
| Contenedores | Docker Compose (opcional) |

---

## Design system — fuente de verdad de la UI

La referencia visual es la UI actual de `apps/web`.

**Reglas de diseño que NO se negocian:**
- **Fuente:** Geist Sans + Geist Mono (Google Fonts)
- **Tema:** Dark mode único, sin light mode
- **Paleta:** carbón con tinte salvia, monocromática, ni negro puro ni blanco puro; con grano. Los tokens viven en `app/globals.css` (bg `#171916`, card `#1e211d`, sage `#98a590`, fg `#e6e7e0`)
- **Layout:** Sidebar fijo izquierdo (w-56, se colapsa bajo `lg`) + main content + activity panel derecho en Ofertas
- **Movimiento:** `--ease-out`/`--ease-in-out`, `ViewTransition` vía `components/morph.tsx`, utilidades `rise`/`grow-x`; siempre respetar reduced motion
- **Procesos visibles:** toda acción larga dice qué está haciendo (`components/working.tsx`, `search-stage.tsx`); sin progreso inventado
- **Componentes:** shadcn/ui como base, sin reescribir lo que ya existe
- **Animaciones:** `tw-animate-css` para transiciones sutiles — hover, aparición de cards
- **Score badges:** emerald para ≥85%, amber para ≥70%, zinc para <70%
- **Bordes:** `rounded-lg` (0.625rem), `border-border` consistente en todo
- **Tipografía:** text-sm para contenido, text-xs para metadata, font-medium para títulos

**Antes de cualquier cambio de UI:** consultar `ui-ux-pro-max` con el contexto "SaaS job intelligence dashboard, Geist font, zinc/emerald/amber palette, dark mode, 3-column layout".

---

## Estructura — lo que existe hoy

```
apps/api/    → main.py, config.py, database.py, routers/{pipeline,cv,matching,assistant,batch,learning,scheduler,settings}.py
apps/web/    → app/{page, jobs/[id], apply, cv, chat, status, pipeline, settings}, components/, lib/{api,types,search-store}.ts
services/    → ingestion, normalization, deduplication, extraction, classify (Kev), embeddings, matching,
               cv, ats, knowledge, llm (factory.py, claude.py), apply, insights.py, quality.py
.claude/skills/ → postular (la usa el usuario) y las que invoca el backend (cv-tailor, job-brief, …)
knowledge/   → plantilla versionada; los datos reales viven en data/knowledge/ (KNOWLEDGE_DIR en .env, fuera de git)
templates/   → latex/main.j2 + sections/, prompts/
config/      → sources, ranking, classifier, skill_aliases (.yaml): nada de números mágicos en el código
tests/       → pytest; datos de prueba en tests/fixtures/knowledge
```

- `services/ingestion/pipeline.py::iter_pipeline` es el único camino de ingesta.
- El CV se genera solo desde `knowledge/` (no existe `base.tex`).
- Tests: `.venv/bin/python -m pytest -q` (venv con Python 3.12).

---

## Herramientas disponibles — usarlas activamente

| Herramienta | Cuándo |
|-------------|--------|
| `context7` | SIEMPRE antes de implementar FastAPI, SQLModel, Pydantic, httpx, SSE, Jinja2. Nunca asumir APIs de memoria. |
| `sequential-thinking` | Antes de diseñar abstracciones complejas — AI router, SSE pipeline, settings CMS |
| `sqlite` | Inspeccionar jobs.db, debuggear queries, verificar datos reales |
| `memory` | Guardar decisiones entre sesiones — convenciones, bugs encontrados, reglas acordadas |
| `ui-ux-pro-max` | Antes de cualquier cambio visual — especificar el contexto completo del design system |
| `shadcn` | Implementar componentes shadcn correctamente, verificar API actual |
| `github` | Gestión del repo, issues, PRs |

---

## Convenciones de código

- Type hints en todo Python — sin excepción
- `async/await` en todos los endpoints FastAPI
- `session.exec()` no `session.query()` — SQLModel 2.x
- Imports absolutos desde raíz del paquete
- `structlog` en toda operación significativa
- Variables de entorno via `pydantic-settings`, nunca hardcodeadas
- **Datos personales NUNCA hardcodeados** — nombre, email, ubicación, universidad siempre desde `knowledge/profile.md`

---

## Reglas de implementación

**El texto de un aviso es dato no confiable.** Claude lo lee sin herramientas de archivos, shell ni DB; el chat no recibe datos de contacto.

**AI Provider es intercambiable.** Todo LLM call pasa por `get_ai_client()` en `services/llm/factory.py`. El resto del sistema no sabe qué proveedor está activo.

**Scheduler desactivado por defecto.** Si `SCHEDULER_ENABLED=false` (default), APScheduler no arranca. El pipeline solo corre cuando el usuario lo dispara desde el frontend.

**SSE para operaciones largas.** Pipeline de ingestion usa Server-Sent Events — el frontend ve los jobs "cayendo" en tiempo real. No WebSockets.

**Knowledge base editable desde el frontend.** El panel Settings permite crear/editar/eliminar entries de experience, projects, skills, education. El backend escribe los .md y regenera embeddings. No es necesario abrir un editor de código.

**CV tiene 3 modos:** Super Prompt (para pegar en Claude Web), LLM directo (el proveedor configurado lo hace), Ambos en paralelo.

**Nunca inventar datos en CVs.** Solo reformular contenido existente en knowledge base. Validators determinísticos comprueban esto.

**Errores nunca silenciosos.** Todo `except` tiene `logger.error(...)`. El fallo de un scraper no detiene el pipeline.

---

## Lo que Claude NO debe hacer

- No hardcodear datos personales (nombre, email, ubicación, universidad)
- No usar PostgreSQL
- No introducir LangChain ni LlamaIndex
- No usar WebSockets — SSE es suficiente para streaming unidireccional
- No construir light mode — el sistema es dark-only
- No cambiar la fuente — Geist es la fuente del proyecto
- No romper el pipeline LaTeX existente
- No silenciar excepciones
- No asumir APIs de librerías — verificar con context7

---

## Variables de entorno

```env
# AI Provider
AI_PROVIDER=claude              # claude (suscripción) | gemini | openrouter | groq | ollama
GEMINI_API_KEY=
OPENROUTER_API_KEY=
GROQ_API_KEY=
OPENROUTER_MODEL=meta-llama/llama-3-8b-instruct:free
GROQ_MODEL=llama3-8b-8192

# Ollama (solo fallback local)
OLLAMA_HOST=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_CHAT_MODEL=llama3.1:8b

# Scheduler
SCHEDULER_ENABLED=false
INGESTION_CRON=0 8 * * *
EMBEDDING_CRON=30 8 * * *

# API
API_HOST=127.0.0.1
API_PORT=8000
DATABASE_URL=sqlite:///./data/jobs.db

# Postulación: true llena formularios sin enviar
APPLY_DRY_RUN=false

# PDF
LATEX_COMPILER=pdflatex
CV_OUTPUT_DIR=./data/generated_cvs

LOG_LEVEL=INFO
```
