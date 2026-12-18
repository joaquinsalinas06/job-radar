#!/usr/bin/env bash
# Levanta todo (Ollama, Kev, API y web) y abre la app. Ctrl+C apaga lo que este script encendió.
#   ./start.sh          modo normal (web compilada, fluida)
#   ./start.sh --dev    web en modo desarrollo
set -euo pipefail
cd "$(dirname "$0")"

KEV_DIR="${KEV_DIR:-$HOME/dev/kev}"
API_PORT=8000
mkdir -p data/logs
pids=()
cleanup() { [ ${#pids[@]} -gt 0 ] && kill "${pids[@]}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

up() { curl -fs -o /dev/null --max-time 2 "$1"; }
busy() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

start() { # nombre, url de salud, comando...
  local name=$1 url=$2; shift 2
  if up "$url"; then echo "✓ $name ya estaba encendido"; return; fi
  echo "… encendiendo $name (log: data/logs/$name.log)"
  "$@" >"data/logs/$name.log" 2>&1 &
  pids+=($!)
  for _ in $(seq 1 180); do up "$url" && { echo "✓ $name"; return; }; sleep 1; done
  echo "✗ $name no respondió; revisa data/logs/$name.log"
}

command -v claude >/dev/null || echo "✗ Falta Claude Code (claude): instálalo e inicia sesión"
command -v pdflatex >/dev/null || echo "✗ Falta pdflatex (MacTeX): no se podrán crear PDFs"
[ -x .venv/bin/python ] || { echo "✗ Falta .venv: python3.12 -m venv .venv && .venv/bin/pip install -r apps/api/requirements.txt"; exit 1; }

command -v ollama >/dev/null && start ollama http://localhost:11434/api/tags ollama serve
if [ -d "$KEV_DIR" ]; then
  start kev http://127.0.0.1:8009/v1/models \
    bash -c "cd '$KEV_DIR' && exec uv run --extra serve python -m kev.serve --run jaredpalmer/kev-4b --port 8009"
else
  echo "✗ No encuentro Kev en $KEV_DIR: las ofertas quedarán sin filtro de relevancia"
fi
start api "http://127.0.0.1:$API_PORT/health" .venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port $API_PORT

WEB_PORT=""
for port in 3000 3002 3003; do busy "$port" || { WEB_PORT=$port; break; }; done
[ -n "$WEB_PORT" ] || { echo "✗ Los puertos 3000, 3002 y 3003 están ocupados"; exit 1; }

cd apps/web
[ -d node_modules ] || npm install
export NEXT_PUBLIC_API_URL="http://localhost:$API_PORT"
if [ "${1:-}" = "--dev" ]; then
  node_modules/.bin/next dev -H 127.0.0.1 -p "$WEB_PORT" &
else
  if [ ! -f .next/BUILD_ID ] || [ -n "$(find app components lib next.config.ts package.json -newer .next/BUILD_ID -print -quit)" ]; then
    echo "… compilando la web (solo cuando cambió)"
    node_modules/.bin/next build
  fi
  node_modules/.bin/next start -H 127.0.0.1 -p "$WEB_PORT" &
fi
web=$!
pids+=($web)

for _ in $(seq 1 90); do up "http://localhost:$WEB_PORT" && break; sleep 1; done
echo
echo "Listo: http://localhost:$WEB_PORT   (Ctrl+C para apagar)"
command -v open >/dev/null && open "http://localhost:$WEB_PORT"
wait $web
