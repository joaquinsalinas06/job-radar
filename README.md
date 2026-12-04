# Job Intelligence Platform

Local-first job search automation and dynamic CV generation. Scrapes job boards, scores listings against your profile using hybrid semantic + keyword matching, and generates tailored LaTeX CVs — all running on your machine with no external AI APIs.

---

## What it does

1. **Ingests** job listings from RemoteOK, Remotive, Greenhouse, and Lever on a daily schedule
2. **Scores** each job using a hybrid algorithm (semantic embeddings + keyword + skill + seniority + preferences)
3. **Generates** a tailored CV for any job, selecting the most relevant bullets from your knowledge base
4. **Validates** the CV output against your knowledge base to prevent hallucinated content
5. **Analyzes** ATS compatibility of the generated CV against the job's keywords

---

## Requirements

| Tool | Version | Notes |
|------|---------|-------|
| Python | 3.12+ | `py -3.12` on Windows |
| Node.js | 20+ | For the dashboard |
| Docker + Docker Compose | Any recent | For containerized setup |
| Ollama | Latest | Local LLM and embeddings |
| pdflatex | MiKTeX or TeX Live | For PDF generation |

### Models (Ollama)

```bash
ollama pull nomic-embed-text   # embeddings
ollama pull llama3.1:8b        # LLM extraction
```

---

## Setup — 5 steps

### 1. Clone and create environment

```bash
git clone <repo-url> && cd JobSearch
py -3.12 -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac
pip install -r apps/api/requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your preferences (see Variables section below)
```

### 3. Verify setup

```bash
python scripts/setup.py
```

All checks should be green before proceeding.

### 4. Start services

```bash
# Option A — Docker Compose (recommended)
docker-compose up -d

# Option B — local
uvicorn apps.api.main:app --reload     # API on :8000
cd apps/web && npm install && npm run dev  # Dashboard on :3000
```

### 5. Add your knowledge base and embed

Edit the Markdown files in `knowledge/` with your actual experience, then:

```bash
python scripts/embed_knowledge.py
```

---

## Knowledge base structure

```
knowledge/
├── profile.md           # target role, skills, preferences
├── experience/
│   ├── company_a.md     # bullet points from each job
│   └── company_b.md
├── projects/
│   └── project_x.md
├── skills/
│   └── tech.md
└── education/
    └── university.md
```

Each file is parsed into chunks. CV bullets are only selected from content that exists verbatim in these files — no hallucination possible.

Example `experience/company_a.md`:

```markdown
---
company: Acme Corp
role: Backend Engineer
period: 2022-2024
---

- Reduced API response time from 800ms to 120ms by introducing Redis caching.
- Built an async job queue with Celery + Redis, processing 10k+ tasks/day.
- Mentored 3 junior engineers through bi-weekly code reviews.
```

---

## Running manually

```bash
# Ingest all sources
python scripts/ingest.py

# Ingest specific source only
python scripts/ingest.py --source remoteok

# Dry run (fetch without saving)
python scripts/ingest.py --dry-run

# Re-score all jobs (useful after updating knowledge base)
python scripts/rescore.py

# Re-score a single job
python scripts/rescore.py --job-id 42

# Generate embeddings + scores for all jobs
python scripts/embed_knowledge.py
```

---

## How scoring works

Each job gets a match score `0.0–1.0` computed as a weighted sum:

| Component | Weight | How computed |
|-----------|--------|--------------|
| Semantic | 35% | Cosine similarity between job and profile embeddings (nomic-embed-text) |
| Keyword | 25% | Overlap between job ATS keywords and your profile keywords |
| Skill | 25% | Overlap between job stack and your skill set |
| Seniority | 10% | Distance between job level and your target level |
| Preferences | 5% | Remote/salary match against your preferences |

Score badges: green ≥75%, amber ≥50%, red <50%.

---

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | System health + scheduler state + DB stats |
| `GET` | `/api/jobs` | List jobs with filters (min_score, remote, seniority, sort) |
| `GET` | `/api/jobs/{id}` | Job detail with score breakdown |
| `PATCH` | `/api/jobs/{id}/status` | Update job status (new/reviewing/applied/rejected/offer) |
| `GET` | `/api/scheduler/status` | Next scheduled runs + last result |
| `POST` | `/api/scheduler/run-now?job=ingestion` | Trigger immediate run |
| `PUT` | `/api/scheduler/config` | Update cron expressions at runtime |
| `POST` | `/api/scheduler/pause?job=ingestion` | Pause a scheduled job |
| `POST` | `/api/scheduler/resume?job=ingestion` | Resume a paused job |
| `POST` | `/api/cv/generate/{job_id}` | Generate tailored CV for a job |
| `GET` | `/api/cv/{id}/pdf` | Download PDF |
| `GET` | `/api/cv/{id}/latex` | View LaTeX source |
| `GET` | `/api/cv/{id}/ats` | ATS analysis for a CV |
| `GET` | `/api/cv/history` | List all generated CVs |
| `POST` | `/api/pipeline/run` | Trigger manual ingestion |
| `GET` | `/api/pipeline/status` | Manual pipeline run state |
| `POST` | `/api/pipeline/embed` | Trigger manual embed + score pipeline |

---

## Variables de entorno

Create `.env` at project root:

```env
OLLAMA_HOST=http://localhost:11434
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_CHAT_MODEL=llama3.1:8b

API_HOST=0.0.0.0
API_PORT=8000

DATABASE_URL=sqlite:///./data/jobs.db
LATEX_COMPILER=pdflatex
CV_OUTPUT_DIR=./data/generated_cvs

# Scheduler (UTC cron expressions)
INGESTION_CRON=0 8 * * *
EMBEDDING_CRON=30 8 * * *

# Your profile
TARGET_SENIORITY=mid
TARGET_REMOTE=remote
TARGET_SALARY_MIN=80000
KNOWLEDGE_DIR=./knowledge
```

---

## Tests

```bash
pytest tests/ -v --tb=short
```

Tests cover: ingestion pipeline, deduplication, matching scorer, embeddings store, CV renderer, ATS analyzer, anti-hallucination validator.

---

## Project structure

```
apps/api/          FastAPI backend
apps/web/          Next.js 15 dashboard
services/          Business logic (ingestion, matching, cv, ats, scheduler)
scripts/           CLI tools (ingest, rescore, setup, embed_knowledge)
templates/latex/   LaTeX templates + Jinja2 section templates
knowledge/         Your personal knowledge base (Markdown)
config/            sources.yaml — which job boards to scrape
data/              SQLite DB + generated CVs (gitignored)
tests/             pytest test suite
docker/            Dockerfiles
```
