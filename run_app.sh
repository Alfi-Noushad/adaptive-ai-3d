#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${ROOT}/.main/bin/python"
UV="$(command -v uv || true)"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
AI_PORT="${AI_PORT:-8001}"
MESH_PORT="${MESH_PORT:-8002}"
SERVICE_HOST="${SERVICE_HOST:-127.0.0.1}"

usage() {
  cat <<EOF
Run the complete local application (frontend + backend + AI + mesh).

Usage:
  ./run_app.sh                 Start all four services
  ./run_app.sh --setup         Install Python and frontend dependencies with uv/npm
  ./run_app.sh --setup-models  Prepare all available catalog model environments
  ./run_app.sh --setup-all     Do both setup steps

Open http://localhost:${FRONTEND_PORT}; generated files are in storage/projects/<id>/ai/.
Press Ctrl+C to stop all services.
EOF
}

setup_app() {
  if [[ ! -x "${PYTHON}" ]]; then
    [[ -n "${UV}" ]] || { echo "Install uv first: https://docs.astral.sh/uv/" >&2; exit 127; }
    "${UV}" venv --python 3.10 "${ROOT}/.main"
  fi
  [[ -n "${UV}" ]] || { echo "uv is required to install dependencies." >&2; exit 127; }
  "${UV}" pip install --python "${PYTHON}" -r "${ROOT}/requirements.txt"
  npm --prefix "${ROOT}/frontend" ci --no-audit --no-fund
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  --setup) setup_app; exit 0 ;;
  --setup-models) "${ROOT}/AI/setup_models.sh" all; exit $? ;;
  --setup-all) setup_app; "${ROOT}/AI/setup_models.sh" all; exit $? ;;
  "") ;;
  *) usage >&2; exit 2 ;;
esac

if [[ ! -x "${PYTHON}" ]]; then
  echo "Python environment .main is missing. Run: ./run_app.sh --setup" >&2
  exit 1
fi
if [[ ! -x "${ROOT}/frontend/node_modules/.bin/vite" ]]; then
  echo "Frontend dependencies are missing. Run: ./run_app.sh --setup" >&2
  exit 1
fi
"${PYTHON}" -c 'import fastapi, httpx, sqlalchemy, uvicorn, pymeshlab, trimesh' >/dev/null 2>&1 || {
  echo "Required Python packages are missing. Run: ./run_app.sh --setup" >&2
  exit 1
}

mkdir -p "${ROOT}/storage" "${ROOT}/logs"
export DATABASE_URL="${DATABASE_URL:-sqlite:////${ROOT#/}/meshgen.db}"
export MESH_STORAGE_ROOT="${MESH_STORAGE_ROOT:-${ROOT}/storage}"
export AI_SERVICE_URL="${AI_SERVICE_URL:-http://127.0.0.1:${AI_PORT}}"
export MESH_SERVICE_URL="${MESH_SERVICE_URL:-http://127.0.0.1:${MESH_PORT}}"
export AI_PROJECT_ROOT="${ROOT}"
export VITE_API_BASE_URL="${VITE_API_BASE_URL:-http://localhost:${BACKEND_PORT}}"

PIDS=()
NAMES=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${PIDS[@]:-}"; do kill "${pid}" 2>/dev/null || true; done
  for pid in "${PIDS[@]:-}"; do wait "${pid}" 2>/dev/null || true; done
  echo "All application services stopped."
}
start_service() {
  local name="$1"; shift
  (cd "${ROOT}" && exec "$@") >"${ROOT}/logs/${name}.log" 2>&1 &
  PIDS+=("$!"); NAMES+=("${name}")
  echo "Started ${name} (log: logs/${name}.log)"
}
trap cleanup EXIT INT TERM

start_service ai "${PYTHON}" -m uvicorn service:app --app-dir "${ROOT}/AI" --host "${SERVICE_HOST}" --port "${AI_PORT}"
start_service mesh "${PYTHON}" -m uvicorn mesh.api.main:app --app-dir "${ROOT}" --host "${SERVICE_HOST}" --port "${MESH_PORT}"
start_service backend "${PYTHON}" -m uvicorn app.main:app --app-dir "${ROOT}/backend" --host "${SERVICE_HOST}" --port "${BACKEND_PORT}"
start_service frontend npm --prefix "${ROOT}/frontend" run dev -- --host "${SERVICE_HOST}" --port "${FRONTEND_PORT}"

echo "Waiting for services..."
"${PYTHON}" - "${AI_PORT}" "${MESH_PORT}" "${BACKEND_PORT}" <<'PY'
import sys, time, urllib.error, urllib.request
for port in sys.argv[1:]:
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    print(f"Ready: {url}")
                    break
        except (urllib.error.URLError, TimeoutError):
            time.sleep(1)
    else:
        raise SystemExit(f"Service did not become ready: {url}; inspect logs/ for details")
PY

"${PYTHON}" - "${FRONTEND_PORT}" <<'PY'
import sys, time, urllib.error, urllib.request
url = f"http://127.0.0.1:{sys.argv[1]}/"
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status == 200:
                print(f"Ready: {url}")
                break
    except (urllib.error.URLError, TimeoutError):
        time.sleep(1)
else:
    raise SystemExit(f"Frontend did not become ready: {url}; inspect logs/frontend.log")
PY

echo
echo "Application ready: http://localhost:${FRONTEND_PORT}"
echo "Backend API:      http://localhost:${BACKEND_PORT}/docs"
echo "Mesh output:      ${ROOT}/storage/projects/<project-id>/ai/"
echo "Press Ctrl+C to stop."
while true; do
  for index in "${!PIDS[@]}"; do
    if ! kill -0 "${PIDS[$index]}" 2>/dev/null; then
      echo "${NAMES[$index]} stopped unexpectedly. Recent log: logs/${NAMES[$index]}.log" >&2
      tail -n 40 "${ROOT}/logs/${NAMES[$index]}.log" >&2 || true
      exit 1
    fi
  done
  sleep 2
done
