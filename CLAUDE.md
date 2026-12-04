# CLAUDE.md — Job Intelligence Platform

Reglas permanentes de este proyecto. Léelas antes de tocar cualquier archivo.

---

## Qué es este sistema

Pipeline de automatización de búsqueda de trabajo y generación dinámica de CVs. Diseñado para correr hosteado (DigitalOcean/Railway) sin depender de hardware local. El usuario controla todo desde el frontend — no hay cron automático a menos que se active explícitamente.

---

## Stack — no negociar

| Capa | Tecnología |
|------|-----------|
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLModel |
| Frontend | Next.js 15, TypeScript, Tailwind v4, shadcn/ui |
| Base de datos | SQLite + sqlite-vec |
| AI principal | Gemini API / OpenRouter / Groq (sin Ollama en servidor) |
| AI fallback | Ollama (solo disponible en desarrollo local) |
| Scraping | httpx + BeautifulSoup |
| PDF | pdflatex |
| Scheduling | APScheduler — DESACTIVADO por defecto (SCHEDULER_ENABLED=false) |
| Contenedores | Docker Compose |

---

## Design system — fuente de verdad de la UI

El diseño base del frontend viene de `job-intelligence-dashboard/` (plantilla v0 dentro del repo).

**Reglas de diseño que NO se negocian:**
- **Fuente:** Geist Sans + Geist Mono (Google Fonts) — las mismas del template v0
- **Tema:** Dark mode único, sin light mode
- **Paleta dark:** bg `#09090b`, card `#121214`, border `#27272a`, muted `#a1a1a6`
- **Layout:** Sidebar fijo izquierdo (w-56) + main content + activity panel derecho (w-72)
- **Componentes:** shadcn/ui como base, sin reescribir lo que ya existe
- **Animaciones:** `tw-animate-css` para transiciones sutiles — hover, aparición de cards
- **Score badges:** emerald para ≥85%, amber para ≥70%, zinc para <70%
- **Bordes:** `rounded-lg` (0.625rem), `border-border` consistente en todo
- **Tipografía:** text-sm para contenido, text-xs para metadata, font-medium para títulos

**Antes de cualquier cambio de UI:** consultar `ui-ux-pro-max` con el contexto "SaaS job intelligence dashboard, Geist font, zinc/emerald/amber palette, dark mode, 3-column layout".

**El template v0 está en:** `job-intelligence-dashboard/app/page.tsx` — usarlo como referencia visual antes de construir cualquier página nueva.

---

## Estructura — lo que existe hoy

```
apps/api/
  main.py, config.py, database.py
  routers/ → pipeline.py, cv.py, matching.py, scheduler.py

apps/web/
  app/ → page.tsx, jobs/[id]/, cv/, pipeline/
  components/ → nav.tsx, score-badge.tsx, ui/
  lib/ → api.ts, types.ts

services/
  ingestion/  → pipeline.py, greenhouse.py, lever.py, remoteok.py, remotive.py
  matching/   → engine.py, scorer.py, profile.py
  embeddings/ → client.py, store.py
  cv/         → parser.py, selector.py, renderer.py, validator.py
  llm/        → client.py  ← OllamaClient acoplado, pendiente refactor
  scheduler/  → jobs.py

knowledge/    → profile.md, experience/, projects/, skills/, education/
templates/    → latex/main.j2, prompts/
config/       → sources.yaml
```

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

**AI Provider es intercambiable.** Todo LLM call pasa por `get_ai_client()` en `services/llm/factory.py`. El resto del sistema no sabe qué proveedor está activo. Ollama es fallback solo para desarrollo local.

**Scheduler desactivado por defecto.** Si `SCHEDULER_ENABLED=false` (default), APScheduler no arranca. El pipeline solo corre cuando el usuario lo dispara desde el frontend. Si está hosteado en Railway/DigitalOcean, no hay cron automático.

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
AI_PROVIDER=gemini              # gemini | openrouter | groq | ollama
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
API_HOST=0.0.0.0
API_PORT=8000
DATABASE_URL=sqlite:///./data/jobs.db

# PDF
LATEX_COMPILER=pdflatex
CV_OUTPUT_DIR=./data/generated_cvs

LOG_LEVEL=INFO
```
