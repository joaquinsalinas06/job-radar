> Documento antiguo, desactualizado. La guía vigente es [README.md](README.md).

# Quickstart Guide

Esta guía rápida te permitirá poner en marcha los componentes esenciales del proyecto **Job Intelligence Platform** para probar y explorar su estructura de forma manual y sin activar los procesos automáticos (cron jobs) todavía.

---

## 1. Requisitos Previos Generales

Asegúrate de contar con lo siguiente instalado en tu entorno Windows:
- **Python 3.12+**
- **Node.js 20+**
- (Opcional por ahora) **pdflatex / MiKTeX** para compilar los CVs.

---

## 2. Iniciar el Backend (API en FastAPI)

El Backend es el motor de los servicios (la base de datos, los controladores y la orquestación AI).

1. **Abre tu terminal** y navega a la raíz del proyecto (`JobSearch`).
2. **Crea y activa tu entorno virtual**:
   ```bash
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   ```
3. **Instala las dependencias**:
   ```bash
   pip install -r apps/api/requirements.txt
   ```
4. **Configura tus variables de entorno**:
   - Copia el archivo de ejemplo a uno definitivo:
   ```bash
   cp .env.example .env
   ```
   *(Las opciones por defecto funcionarán para este test)*
5. **Inicia el servidor**:
   ```bash
   uvicorn apps.api.main:app --reload
   ```
   Tu API estará corriendo en: `http://localhost:8000`. Puedes visitar `http://localhost:8000/docs` para ver el entorno visual de la API (Swagger UI).

---

## 3. Iniciar el Frontend (Web en Next.js)

El Frontend proporciona el "SaaS Dashboard" desde el cual administrarás todo.

1. **Abre otra ventana de terminal** y navega a la carpeta de la web:
   ```bash
   cd apps/web
   ```
2. **Instala las dependencias de Node**:
   ```bash
   npm install
   ```
3. **Arranca el entorno de desarrollo**:
   ```bash
   npm run dev
   ```
   Tu aplicación frontend estará corriendo en: `http://localhost:3000`.

---

## 4. Setup de Ollama

Ollama es el motor que procesa las representaciones semánticas y extrae datos de manera local y privada.

### ¿Cómo instalar y probar Ollama?

1. Dirígete a [https://ollama.com/download](https://ollama.com/download) e instala el ejecutable para Windows.
2. Una vez instalado, asegúrate de que el proceso en background de Ollama esté ejecutándose.
3. Abre una terminal y descarga los dos modelos necesarios ejecutando:
   ```bash
   ollama pull nomic-embed-text
   ollama pull llama3.1:8b
   ```
   *(Este paso puede tardar dependiendo de tu velocidad de conexión, ya que descargará alrededor de 5-6 GB de peso combinado).*
4. Si quieres comprobar que todo funciona:
   ```bash
   ollama run llama3.1:8b
   ```
   Y podrás chatear con el modelo de forma inmediata en la terminal. Presiona `Ctrl+D` para salir.

---

## 5. Probar el proyecto SIN Ollama (Modo UI-Only / Bypass)

Si deseas probar el ecosistema para "ver qué tal está" antes de descargar los modelos masivos de Ollama, **puedes hacerlo**. 

Debes tener en cuenta que la plataforma funcionará con limitaciones:
1. **El Frontend cargará perfectamente** (arrancando el backend y el frontend como en los pasos 2 y 3).
2. **La base de datos (SQLite) se inicializará y responderá.**
3. Podrás explorar la interfaz de usuario en `http://localhost:3000`.

**¿Qué fallará si usas el proyecto sin Ollama?**
- Si solicitas en `http://localhost:8000/health`, el endpoint de `/health` identificará que el modelo de IA está "unavailable" (no disponible).
- Si ejecutas un comando de ingesta o "matching", estos procesos internamente arrojarán errores en los logs de FastAPI porque intentarán realizar llamadas al puerto local `11434` (Ollama), sin éxito.

### Test de Conexión Recomendado
Para probarlo de inmediato:
1. Asegúrate que FastAPI está corriendo.
2. Ingresa a `http://localhost:8000/health`. 
Verás un JSON similar a:
```json
{
  "status": "ok",
  "db": "ok",
  "ollama": "unavailable",
  "scheduler": "running",
  "stats": {"total_jobs": 0, "scored_jobs": 0, "applied_jobs": 0}
}
```
Si ves ese JSON, significa que la API y SQLite funcionan. Ya estás listo para explorar el Frontend y, posteriormente, instalar e inicializar Ollama.
