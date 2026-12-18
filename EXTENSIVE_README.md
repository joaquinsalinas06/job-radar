> Documento antiguo, desactualizado. La guía vigente es [README.md](README.md).

# Job Intelligence Platform - Análisis y Guía Extensa del Proyecto

Este documento proporciona un análisis exhaustivo del proyecto **Job Intelligence Platform**. Explica en detalle la arquitectura, el stack tecnológico elegido, los módulos desarrollados y el flujo de la aplicación.

---

## 1. Visión General del Proyecto

Job Intelligence Platform es un sistema avanzado "local-first" diseñado para automatizar la búsqueda de empleo y personalizar la creación de CVs según las ofertas de trabajo.
Todo el ecosistema corre en la máquina local del usuario, utilizando modelos locales (Ollama) para garantizar la privacidad y mantener un control total sobre los datos personales (no se usa OpenAI u otras APIs externas).

### Características Principales:
- **Ingesta Automatizada:** Obtiene periódicamente ofertas de trabajo de plataformas como RemoteOK, Remotive, Greenhouse y Lever.
- **Scoring Híbrido:** Las ofertas son evaluadas usando un modelo híbrido que pondera similitud semántica (embeddings), palabras clave (ATS), habilidades, nivel de experiencia (seniority) y preferencias del usuario.
- **Generación de CVs Dinámicos:** El sistema filtra y extrae viñetas (bullet points) de tu base de conocimiento local para generar un CV en formato PDF (usando LaTeX) sumamente optimizado para una vacante específica.
- **Sin Alucinaciones:** El LLM no inventa datos; extrae rigurosamente del contenido preexistente en la base de conocimiento en texto plano/Markdown.

---

## 2. Stack Tecnológico

El proyecto se divide en diferentes capas que colaboran de manera robusta:

### Backend
- **Framework:** FastAPI y Python 3.12+ (Aprovecha `async/await`).
- **Base de Datos:** SQLite junto con `sqlite-vec` o equivalente para búsquedas vectoriales. ORM mediante **SQLModel** y **Pydantic v2**.
- **Planificador de Tareas (Scheduler):** APScheduler para ejecutar la ingesta de forma periódica dentro del mismo proceso de FastAPI.
- **IA Local:** Ollama, corriendo `nomic-embed-text` para representaciones vectoriales (embeddings) y `llama3.1:8b` para la extracción y clasificación de texto.

### Frontend
- **Framework:** Next.js 15 (usando Turbopack).
- **Lenguaje:** TypeScript.
- **Estilos y Componentes:** Tailwind CSS v4, shadcn/ui, base-ui, Lucide React.
- **Características UI:** Interfaz moderna (SaaS analytics dashboard) con soporte "dark mode", enfocado en alta densidad de datos para manejar decenas de ofertas de trabajo con facilidad.

---

## 3. Arquitectura y Estructura de Directorios

El repositorio usa una estructura de monorepo:

```text
/
├── apps/
│   ├── api/                    # API construida en FastAPI (Backend)
│   │   ├── main.py             # Punto de entrada de la API. Declara los routers y lifespan events.
│   │   ├── config.py           # Gestión de configuración mediante pydantic-settings
│   │   ├── database.py         # Modelos de SQLModel y conexión a SQLite
│   │   └── routers/            # Controladores de la API (matching, cv, pipeline, scheduler)
│   └── web/                    # Dashboard UI en Next.js (Frontend)
├── services/                   # Lógica de Negocio Central (Core)
│   ├── ingestion/              # Scraping y conexión a las bolsas de trabajo
│   ├── normalization/          # Limpieza y estructuración del texto plano
│   ├── deduplication/          # Asegurar que no se ingresen trabajos duplicados (hash sha256)
│   ├── extraction/             # Extraer entidades con Regex o LLMs
│   ├── embeddings/             # Conexión con nomic-embed-text para incrustaciones
│   ├── matching/               # Algoritmo de calificación (0.0 a 1.0)
│   ├── cv/                     # Pipeline para generar el currículum
│   ├── ats/                    # Análisis de compatibilidad ATS
│   └── scheduler/              # Tareas Cron configuradas
├── knowledge/                  # Base de Conocimiento personal del Usuario (Markdown/YAML)
├── templates/                  # Plantillas para LaTeX (PDF) y prompts del LLM
├── data/                       # Base de datos local (jobs.db) y CVs generados (PDFs)
├── scripts/                    # Scripts de CLI para operar de manera manual (setup, ingest, rescore)
├── config/                     # Configuraciones como sources.yaml
└── docker/                     # Archivos para Docker Compose (Imágenes y configuración de servicios)
```

---

## 4. Análisis de Módulos (Parte por Parte)

### 4.1 Ingesta y Deduplicación (`services/ingestion` & `services/deduplication`)
El módulo de ingesta se conecta a la red utilizando `httpx` y parsea con `BeautifulSoup` (evitando navegadores headless salvo que sea absolutamente necesario). Luego de obtener los datos de la web, la deduplicación crea un hash SHA-256 combinando `empresa + título + URL` para garantizar que un trabajo no se evalúe o se guarde más de una vez.

### 4.2 Lógica de "Matching" (Scoring) (`services/matching`)
Al procesar un nuevo trabajo, no solo se utiliza IA, se aprovecha una función híbrida determinística:
- **35% Semántico:** Distancia de coseno (Cosine Similarity) obtenida por `nomic-embed-text` de Ollama.
- **25% Palabras Clave (ATS):** Superposición de términos ATS.
- **25% Habilidades:** Match de tu Stack tecnológico contra los requisitos.
- **10% Seniority:** Distancia entre el "nivel del cargo" y tu "nivel actual".
- **5% Preferencias:** Trabajo remoto y salario objetivo vs realidad de la oferta.

### 4.3 Base de Conocimiento (`knowledge/`)
Aquí es donde almacenas tu historia laboral (por ejemplo, en `knowledge/experience/company_a.md`). El sistema fragmenta estos archivos. Cuando requieres un CV a la medida, selecciona los fragmentos que mejor hagan 'match' con el trabajo en cuestión, evitando por diseño que un LLM tenga margen para "alucinar" tus logros.

### 4.4 Generación de CV (`services/cv` y `templates/latex`)
Una vez los datos óptimos (bullets de experiencia) han sido seleccionados por el módulo LLM/Matching, son inyectados en una plantilla `.tex`. Luego, el sistema compila este archivo internamente ejecutando `pdflatex` (un requisito a tener instalado a nivel de sistema). El CV en formato PDF termina en tu carpeta `data/generated_cvs/`.

### 4.5 Scheduler (`services/scheduler`)
Permite automatizar el ciclo diario. Durante el ciclo de vida (Lifespan) de FastAPI en `main.py`, se levanta APScheduler. Las tareas cronográficas (como la recolección o el cálculo de embeddings) pueden ser puestas en pausa, reiniciadas, o lanzadas manualmente desde los endpoints REST `/api/scheduler/*`.

---

## 5. Decisiones de Diseño Críticas

- **Local-first absoluto:** Sin OpenAI. Para usar Ollama, se asume un host local (`http://localhost:11434`).
- **Resiliencia de Errores:** Se implementó un manejo de excepciones con `structlog`. Un scraper que falle no tumba todo el pipeline, la ejecución continúa con las siguientes ofertas.
- **Idempotencia:** Puedes volver a procesar (`rescore.py`) un trabajo indefinidamente, especialmente útil tras actualizar la carpeta `knowledge/`.
- **Regex Primero:** La extracción de salarios, formato de remoto y niveles de experiencia usan expresiones regulares. El LLM se invoca exclusivamente cuando la tarea exige interpretación natural (como sacar las palabras clave del stack tecnológico).

## Conclusión

El proyecto está sólidamente estructurado y separando sus áreas de interés (Clean Architecture). La combinación de procesamiento manual (Regex) + Modelos AI ligeros en local (Llama3.1) + Generación determinística de PDF (LaTeX) crea una herramienta altamente privada, rápida y personalizable para la postulación a empleos modernos.

---

## 6. ¿Cómo personalizar el sistema a tu medida?

Por diseño, el proyecto está preparado para que lo modifiques y adaptes a tus necesidades de búsqueda de empleo. Aquí están los principales puntos de personalización que puedes alterar fácilmente:

### 6.1 Tu Base de Conocimiento (`knowledge/`)
Esta es la fuente de la verdad para tu CV.
- Agrega o elimina tus experiencias en la carpeta `knowledge/experience/`. Cada trabajo debe ser un archivo `.md`.
- Puedes editar `knowledge/profile.md` para ajustar el resumen o tu objetivo profesional principal.
- **Importante:** Recuerda ejecutar `python scripts/embed_knowledge.py` o su equivalente cada vez que modifiques estos archivos para que el motor vectorial actualice sus representaciones.

### 6.2 Preferencias de Búsqueda (`.env` / `apps/api/config.py`)
Puedes alterar las variables de entorno principales sin tocar código:
- `TARGET_SENIORITY=mid` (Cámbialo a `junior`, `senior`, etc.)
- `TARGET_REMOTE=remote` (Ajusta la modalidad deseada)
- `TARGET_SALARY_MIN=80000` (El filtro monetario para descartar opciones no viables).

### 6.3 Ajuste de Pesos en el Scoring (Motor de Matching)
Si consideras que la similitud semántica es muy baja, o que las palabras clave (ATS) deberían tener más impacto:
- Revisa los archivos dentro de `services/matching/` (probablemente el calculador principal o config del scorer).
- Puedes modificar los pesos actuales (`semantic: 0.35`, `keyword: 0.25`, `skill: 0.25`, `seniority: 0.10`, `preferences: 0.05`) para priorizar lo que consideres más relevante.

### 6.4 Fuentes de Trabajo (`config/sources.yaml`)
El sistema hace scraping basado en este archivo.
- Si quieres buscar en nuevas plataformas (o excluir alguna de las existentes como RemoteOK, Remotive, etc.), edita directamente `config/sources.yaml`.

### 6.5 Diseño visual de tu CV (`templates/latex/`)
El CV generado usa LaTeX.
- Si quieres cambiar colores, márgenes, la fuente o la estructura visual final del PDF generado, modifica la plantilla base ubicada en `templates/latex/`. 

### 6.6 Comportamiento del LLM (`templates/prompts/`)
- Puedes modificar los prompts del sistema para cambiar cómo el LLM local extrae la información y selecciona los "bullets" de tu experiencia. Si notas que es muy conservador o ignora detalles, ajusta la directriz en el archivo del prompt correspondiente.
