# Job Radar

Buscador de empleo local, de un solo usuario: trae ofertas (incluye fuentes de Perú y posts informales), las filtra según tu carrera, adapta tu CV a cada una y te ayuda a postular. Corre en tu Mac, solo cuando tú lo disparas. Usa tu **suscripción** de Claude, nunca créditos de API.

```mermaid
flowchart LR
  F[Fuentes] --> N[Normalizar<br/>y deduplicar] --> K[Kev: ¿es<br/>de tu carrera?]
  K --> S[Puntaje<br/>explicable] --> C[Claude revisa<br/>y etiqueta el top]
  C --> UI[Tu lista] --> CV[CV adaptado] --> P[Postular]
```

## Arrancar

```bash
./start.sh          # enciende Ollama, Kev, API y web, y abre el navegador
```

Requisitos: Python 3.12, Node 20+, Claude Code con tu sesión iniciada, Ollama (`ollama pull nomic-embed-text`), `pdflatex`, Google Chrome y [Kev](https://github.com/jaredpalmer/kev) en `~/dev/kev` (o define `KEV_DIR`).

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r apps/api/requirements.txt
cp .env.example .env
```

## Primer uso

1. **Tus datos**: `knowledge/` trae ejemplos y está versionada. Pon los tuyos en `data/knowledge/` (git la ignora) y define `KNOWLEDGE_DIR=./data/knowledge` en `.env`. Se editan desde Ajustes. Con datos de ejemplo no se envía nada.
2. **Ofertas → Buscar ofertas**. La primera vez tarda unos 12 minutos; después solo procesa lo nuevo.
3. Abre una oferta: **Resumen**, **Encaje**, **Mi CV** (eliges, editas y ordenas logros) y **Chat**.
4. **Postular**: escribe el pedido en tus palabras. Desde Claude Code, `/postular <pedido>`.
5. **Estado**: qué funciona, qué falta y una autoprueba.

Para iniciar sesión en LinkedIn una vez, en el navegador dedicado: `.venv/bin/python scripts/browser_login.py`.

## Opcionales (`.env`)

| Variable | Para qué |
|---|---|
| `JOOBLE_API_KEY` | fuente Jooble |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | fuente Reddit |
| `APPLY_DRY_RUN=true` | llena formularios sin enviar |

Pesos, umbrales, ubicaciones y modelo: `config/ranking.yaml` (o Ajustes → Ranking). Preguntas a Kev: `config/classifier.yaml`. Fuentes: `config/sources.yaml`.

## Límites

- El llenado automático de formularios cubre Greenhouse, Lever y Ashby. LinkedIn Easy Apply y Workday se abren con tu sesión y los envías tú.
- LinkedIn limita las consultas; algunas ofertas pueden llegar sin descripción.
- La app no tiene login: solo escucha en `127.0.0.1`.

## Pruebas

```bash
.venv/bin/python -m pytest -q
cd apps/web && node_modules/.bin/tsc --noEmit
```
