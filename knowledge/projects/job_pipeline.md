---
name: Job Intelligence Platform
stack: [Python, FastAPI, SQLite, sqlite-vec, Next.js, TypeScript, Ollama, Docker]
url: https://github.com/joaquinsalinas06/job-intelligence
status: active
keywords: [job search automation, NLP, vector search, embeddings, REST API, CV generation, pdflatex]
---

## Summary

Local-first job search automation platform. Ingests job listings from multiple sources (RemoteOK, Remotive, Greenhouse, Lever), normalizes and deduplicates them, scores each job against the user's profile using a hybrid scoring engine (semantic similarity + keyword overlap + skill matching), and generates tailored CVs with LaTeX + pdflatex.

## Key Features

- Multi-source job ingestion with async HTTP client (httpx) and rate limiting
- SHA-256 deduplication to prevent duplicate job entries
- Hybrid matching engine: semantic (nomic-embed-text via Ollama) + regex extractors + skill scoring
- Vector search with sqlite-vec (768-dim float embeddings)
- Dynamic CV generation: Jinja2 templates → pdflatex → PDF
- ATS keyword coverage analysis

## Stack

Python 3.12, FastAPI, SQLModel, SQLite, sqlite-vec, httpx, BeautifulSoup4, Jinja2, pdflatex, Next.js 15, TypeScript, Tailwind CSS, Docker Compose, Ollama.
