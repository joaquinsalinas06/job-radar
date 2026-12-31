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
| `APPROVAL_CHANNEL`, `APPROVAL_OWNER`, `APPROVAL_TTL_HOURS` | canal para pedirte el sí antes de cada envío (`file` es el de prueba), quién puede aprobar, y cuántas horas dura un sí (12) |

Pesos, umbrales, ubicaciones y modelo: `config/ranking.yaml` (o Ajustes → Ranking). Preguntas a Kev: `config/classifier.yaml`. Fuentes: `config/sources.yaml`.

## Aprobación antes de enviar

Nada se envía sin tu sí. Cuando un formulario queda completo, Job Radar crea una propuesta con un código (por ejemplo `A123`) que cubre exactamente ese CV y esas respuestas. Apruebas marcándola en **Postular** o, en modo `auto`, respondiendo `A123 sí` por el canal (`A123 no` la descarta). Si al volver a llenar el formulario algo cambia, se pide un sí nuevo. El sí vence a las 12 horas. Cada postulación queda guardada en `data/applications/<id>/`: la oferta, el PDF enviado, las respuestas, las capturas y tu aprobación.

Con el canal de prueba (`file`), las propuestas se escriben en `data/approvals/outbox.jsonl` y respondes con `python scripts/approvals.py reply "A123 sí"`; `python scripts/approvals.py poll` lee las respuestas y envía lo aprobado.

## Postular con Claude (el botón)

En **Postular**, interpreta tu pedido, marca las ofertas y pulsa **Postular con Claude**. Para cada oferta, un agente de Claude (tu suscripción, con su propio navegador vía Playwright MCP) abre el formulario, lo lee y lo llena con tu *mini yo*: elige opciones en selects, radios y casillas, sube el CV adaptado y redacta las preguntas abiertas. No envía nada: cada formulario completo aparece en **Esperan tu sí** con todas sus respuestas, y también te llega por el canal con su código. **Aprobar y enviar** (o responder `A123 sí`) hace que el agente vuelva a llenar exactamente esa versión, la confirme contra tu aprobación y recién ahí envíe. Si respondes `A123` y un cambio, el próximo **Postular con Claude** sobre esa oferta lo rehace con tu cambio.

Antes de la primera vez, en tu Mac:

1. Copia `knowledge/mini-yo/` a `data/mini-yo/` y llénalo con tus datos, tus respuestas largas y tus reglas. Sin eso el botón no arranca.
2. Necesitas Node (para `npx @playwright/mcp`) y Claude Code con tu sesión iniciada.
3. Prueba con el formulario local, sin postular a nada real: `.venv/bin/python scripts/agent_try.py`.

Funciona con todas las fuentes. Si el botón Apply/Postular de la oferta lleva a otro sitio, y ese a otro, el agente lo sigue hasta el formulario. En LinkedIn (Easy Apply), Computrabajo, Bumeran, Indeed y Get on Board usa tu sesión: el navegador dedicado donde iniciaste sesión una vez con `scripts/browser_login.py` (agrega las URLs de inicio de sesión que quieras como argumentos). Esos van de a uno, porque comparten tu perfil de Chrome. En LinkedIn va además más lento y con un tope diario propio, porque LinkedIn restringe cuentas que postulan rápido.

Qué queda para ti: crear cuentas, iniciar sesión (si la sesión venció, vuelve a correr `browser_login.py`), DNI y documentos, captchas, y casillas de términos o declaraciones. Si un sitio pide algo de eso, la postulación queda en "Necesita tu revisión" con el motivo y la URL donde se detuvo.

Los candados están en el código, no en el prompt: el agente no puede hacer clic en enviar, presionar Enter, ejecutar código en la página, escribir contraseñas, pulsar "iniciar sesión" o "crear cuenta", ni subir otro archivo que el CV. Solo puede moverse por la cadena de sitios a la que llega desde el botón Apply de la oferta (o por redirección); escribir otra dirección o seguir otro enlace no le da permiso de actuar ahí. Además, un script en cada página retiene cualquier envío hasta que Job Radar comprueba que las respuestas coinciden con tu aprobación. Topes y paralelo en `.env`:

| Variable | Para qué |
|---|---|
| `MINI_YO_DIR` | carpeta de tu mini yo (`./data/mini-yo`) |
| `AGENT_MODEL` | modelo que llena (`sonnet`) |
| `AGENT_HEADLESS` | `true` para no ver el navegador |
| `AGENT_CONCURRENCY` | formularios a la vez (2) |
| `APPLY_DAILY_LIMIT` | envíos por día (20) |
| `LINKEDIN_DAILY_LIMIT` | envíos por día en LinkedIn (5) |
| `LINKEDIN_STEP_SECONDS` | pausa antes de cada paso en LinkedIn (3, más hasta 2 al azar) |

WhatsApp (Hayloft) todavía no está conectado: el canal es enchufable (`services/apply/approval.py`, dos métodos: enviar y leer respuestas) y se agrega cuando haya una forma real de mandarle mensajes.

## Límites

- El llenado automático de formularios cubre Greenhouse, Lever y Ashby. LinkedIn Easy Apply y Workday se abren con tu sesión y los envías tú.
- LinkedIn limita las consultas; algunas ofertas pueden llegar sin descripción.
- La app no tiene login: solo escucha en `127.0.0.1`.

## Pruebas

```bash
.venv/bin/python -m pytest -q
cd apps/web && node_modules/.bin/tsc --noEmit
```
