#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${ROOT}/.main/bin/python"
UV="$(command -v uv || true)"
FRONTEND_PORT_OVERRIDE="${FRONTEND_PORT+x}"
FRONTEND_PORT="${FRONTEND_PORT:-5177}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
AI_PORT="${AI_PORT:-8001}"
MESH_PORT="${MESH_PORT:-8002}"
SERVICE_HOST="${SERVICE_HOST:-0.0.0.0}"
NPM_BIN="$(command -v npm || true)"
WINDOWS_FRONTEND=false
if [[ "${NPM_BIN}" == /mnt/* ]]; then
  WINDOWS_FRONTEND=true
  CLOUDFLARED_BIN="$(command -v cloudflared.exe || true)"
  if [[ -z "${CLOUDFLARED_BIN}" ]] && command -v powershell.exe >/dev/null 2>&1; then
    WINDOWS_LOCAL_APP_DATA="$(powershell.exe -NoProfile -Command '[Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)' | tr -d '\r')"
    if [[ -n "${WINDOWS_LOCAL_APP_DATA}" ]] && command -v wslpath >/dev/null 2>&1; then
      candidate="$(wslpath -u "${WINDOWS_LOCAL_APP_DATA}\\Programs\\cloudflared\\cloudflared.exe")"
      if [[ -x "${candidate}" ]]; then
        CLOUDFLARED_BIN="${candidate}"
      fi
    fi
  fi
else
  CLOUDFLARED_BIN="$(command -v cloudflared || command -v cloudflared.exe || true)"
fi

usage() {
  cat <<EOF
Run the complete local application (frontend + backend + AI + mesh).

Usage:
  ./run_app.sh                 Start all four services
  ./run_app.sh --setup         Install Python and frontend dependencies with uv/npm
  ./run_app.sh --setup-models  Prepare all available catalog model environments
  ./run_app.sh --setup-all     Do both setup steps

The launcher creates a temporary Cloudflare Quick Tunnel HTTPS link for phone access.
Generated files are in storage/projects/<id>/ai/.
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
  (cd "${ROOT}/frontend" && npm ci --no-audit --no-fund)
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

PIDS=()
NAMES=()
LAST_PID=""
FRONTEND_WINDOWS_PID=""
CLOUDFLARED_WINDOWS_PID=""
VITE_RUNTIME_ENV_FILE="${ROOT}/logs/vite-env/.env.local"
cleanup() {
  trap - EXIT INT TERM
  if [[ -n "${CLOUDFLARED_WINDOWS_PID}" ]] && command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command "Stop-Process -Id ${CLOUDFLARED_WINDOWS_PID} -Force -ErrorAction SilentlyContinue" >/dev/null 2>&1 || true
  fi
  if [[ -n "${FRONTEND_WINDOWS_PID}" ]] && command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command "Stop-Process -Id ${FRONTEND_WINDOWS_PID} -Force -ErrorAction SilentlyContinue" >/dev/null 2>&1 || true
  fi
  for pid in "${PIDS[@]:-}"; do kill "${pid}" 2>/dev/null || true; done
  for pid in "${PIDS[@]:-}"; do wait "${pid}" 2>/dev/null || true; done
  rm -f -- "${VITE_RUNTIME_ENV_FILE}"
  echo "All application services stopped."
}
start_service() {
  local name="$1"; shift
  (cd "${ROOT}" && exec "$@") >"${ROOT}/logs/${name}.log" 2>&1 &
  LAST_PID="$!"
  PIDS+=("${LAST_PID}"); NAMES+=("${name}")
  echo "Started ${name} (log: logs/${name}.log)"
}

port_is_in_use() {
  local port="$1"
  if command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command "if (Get-NetTCPConnection -LocalPort ${port} -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >/dev/null 2>&1
  elif command -v ss >/dev/null 2>&1; then
    ss -ltn | grep -qE "[:.]${port}[[:space:]]"
  else
    return 1
  fi
}

if [[ ! "${FRONTEND_PORT}" =~ ^[0-9]+$ ]] || (( FRONTEND_PORT < 1 || FRONTEND_PORT > 65535 )); then
  echo "FRONTEND_PORT must be a valid TCP port." >&2
  exit 2
fi
if [[ -z "${FRONTEND_PORT_OVERRIDE}" ]]; then
  first_frontend_port="${FRONTEND_PORT}"
  while port_is_in_use "${FRONTEND_PORT}"; do
    if (( FRONTEND_PORT >= 65535 )); then
      echo "No available frontend port starting at ${first_frontend_port}." >&2
      exit 1
    fi
    FRONTEND_PORT=$((FRONTEND_PORT + 1))
  done
  if [[ "${FRONTEND_PORT}" != "${first_frontend_port}" ]]; then
    echo "Port ${first_frontend_port} is busy; using frontend port ${FRONTEND_PORT}."
  fi
elif port_is_in_use "${FRONTEND_PORT}"; then
  echo "Frontend port ${FRONTEND_PORT} is already in use. Stop its process or choose another FRONTEND_PORT." >&2
  exit 1
fi

ensure_cloudflared() {
  if [[ -z "${CLOUDFLARED_BIN}" ]]; then
    if [[ "${WINDOWS_FRONTEND}" == true ]]; then
      echo "The frontend uses Windows Node from WSL, so install the Windows cloudflared executable to serve it." >&2
    else
      echo "cloudflared is required for the public QR link. Install it in WSL: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/" >&2
    fi
    return 1
  fi
}
ensure_cloudflared || exit 1

wait_for_tunnel_url() {
  local name="$1"
  local log_file="$2"
  local pid="$3"
  local deadline=$((SECONDS + 120))
  local tunnel_url=""

  while (( SECONDS < deadline )); do
    tunnel_url="$(grep -Eo 'https://[[:alnum:]-]+\.trycloudflare\.com' "${log_file}" 2>/dev/null | head -n 1 || true)"
    if [[ -n "${tunnel_url}" ]]; then
      printf '%s\n' "${tunnel_url}"
      return 0
    fi
    if ! kill -0 "${pid}" 2>/dev/null; then
      echo "${name} tunnel stopped before providing a URL. Recent log:" >&2
      tail -n 40 "${log_file}" >&2 || true
      return 1
    fi
    sleep 1
  done

  echo "Timed out waiting for the ${name} tunnel URL. Recent log:" >&2
  tail -n 40 "${log_file}" >&2 || true
  return 1
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

start_service ai "${PYTHON}" -m uvicorn service:app --app-dir "${ROOT}/AI" --host "${SERVICE_HOST}" --port "${AI_PORT}"
start_service mesh "${PYTHON}" -m uvicorn mesh.api.main:app --app-dir "${ROOT}" --host "${SERVICE_HOST}" --port "${MESH_PORT}"
start_service backend "${PYTHON}" -m uvicorn app.main:app --app-dir "${ROOT}/backend" --host "${SERVICE_HOST}" --port "${BACKEND_PORT}"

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

echo "Starting a temporary Cloudflare Quick Tunnel for the phone QR link..."
start_service tunnel_frontend "${CLOUDFLARED_BIN}" tunnel --no-autoupdate --url "http://127.0.0.1:${FRONTEND_PORT}"
FRONTEND_TUNNEL_URL="$(wait_for_tunnel_url "Cloudflare" "${ROOT}/logs/tunnel_frontend.log" "${LAST_PID}")" || exit 1

if command -v powershell.exe >/dev/null 2>&1; then
  CLOUDFLARED_WINDOWS_PID="$(powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.Name -like 'cloudflared*' -and \$_.CommandLine -like '*tunnel*--url*127.0.0.1:${FRONTEND_PORT}*' } | Select-Object -First 1 -ExpandProperty ProcessId" 2>/dev/null | tr -d '\r' | head -n 1)"
  if [[ -z "${CLOUDFLARED_WINDOWS_PID}" ]] && [[ "${CLOUDFLARED_BIN}" == *.exe ]]; then
    echo "Could not identify the Cloudflare tunnel process for cleanup." >&2
    exit 1
  fi
fi

VITE_API_BASE_URL="${VITE_API_BASE_URL:-/api}"
VITE_PUBLIC_BASE_URL="${VITE_PUBLIC_BASE_URL:-${FRONTEND_TUNNEL_URL}}"
VITE_TUNNEL_HOST="${VITE_TUNNEL_HOST:-${FRONTEND_TUNNEL_URL#https://}}"
BACKEND_PROXY_TARGET="http://127.0.0.1:${BACKEND_PORT}"
mkdir -p "$(dirname "${VITE_RUNTIME_ENV_FILE}")"
printf 'VITE_API_BASE_URL=%s\nVITE_PUBLIC_BASE_URL=%s\nVITE_TUNNEL_HOST=%s\nBACKEND_PROXY_TARGET=%s\n' \
  "${VITE_API_BASE_URL}" "${VITE_PUBLIC_BASE_URL}" "${VITE_TUNNEL_HOST}" "${BACKEND_PROXY_TARGET}" \
  >"${VITE_RUNTIME_ENV_FILE}"
start_service frontend bash -lc "cd '${ROOT}/frontend' && npm run dev -- --host '${SERVICE_HOST}' --port '${FRONTEND_PORT}' --strictPort"

if command -v curl.exe >/dev/null 2>&1; then
  url="http://127.0.0.1:${FRONTEND_PORT}/"
  deadline=$((SECONDS + 60))
  while (( SECONDS < deadline )); do
    if curl.exe -fsS -o NUL --noproxy "*" "${url}" 2>/dev/null; then
      echo "Ready: ${url}"
      break
    fi
    sleep 1
  done
  if (( SECONDS >= deadline )) && ! curl.exe -fsS -o NUL --noproxy "*" "${url}" 2>/dev/null; then
    echo "Frontend did not become ready: ${url}; inspect logs/frontend.log" >&2
    exit 1
  fi
else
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
fi

if command -v powershell.exe >/dev/null 2>&1; then
  FRONTEND_WINDOWS_PID="$(powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort ${FRONTEND_PORT} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess" 2>/dev/null | tr -d '\r' | head -n 1)"
  if [[ -z "${FRONTEND_WINDOWS_PID}" ]]; then
    echo "Could not identify the Vite process on frontend port ${FRONTEND_PORT}." >&2
    exit 1
  fi
fi

public_api_url="${FRONTEND_TUNNEL_URL}/api/health"
public_api_marker='"service":"2d-to-3d-converter-backend"'
public_api_responds() {
  if command -v curl.exe >/dev/null 2>&1; then
    curl.exe -fsS --max-time 8 "${public_api_url}" 2>/dev/null | grep -F "${public_api_marker}" >/dev/null
  else
    curl -fsS --max-time 8 "${public_api_url}" 2>/dev/null | grep -F "${public_api_marker}" >/dev/null
  fi
}

public_api_deadline=$((SECONDS + 30))
public_api_ready=false
while (( SECONDS < public_api_deadline )); do
  if public_api_responds; then
    public_api_ready=true
    break
  fi
  sleep 2
done
if [[ "${public_api_ready}" != true ]]; then
  echo "Warning: Cloudflare has not confirmed the QR/API link yet: ${public_api_url}" >&2
  echo "The laptop app will stay available. The phone link may need time to resolve or may be unavailable on this network." >&2
  tail -n 10 "${ROOT}/logs/tunnel_frontend.log" >&2 || true
fi

if command -v curl.exe >/dev/null 2>&1; then
  api_module="$(curl.exe -fsS --noproxy "*" "http://127.0.0.1:${FRONTEND_PORT}/src/services/api.ts" 2>/dev/null || true)"
  public_url_module="$(curl.exe -fsS --noproxy "*" "http://127.0.0.1:${FRONTEND_PORT}/src/config/publicUrl.ts" 2>/dev/null || true)"
  if [[ "${api_module}" != *"${VITE_API_BASE_URL}"* || "${public_url_module}" != *"${FRONTEND_TUNNEL_URL}"* ]]; then
    echo "Vite did not load the temporary tunnel URLs. Check logs/frontend.log and restart the launcher." >&2
    exit 1
  fi
fi

echo
echo "Laptop app: http://localhost:${FRONTEND_PORT}"
echo "Scan the QR code in the app with your phone."
echo "Direct phone link: ${FRONTEND_TUNNEL_URL}"
if [[ "${public_api_ready}" == true ]]; then
  echo "Cloudflare verified the phone link."
else
  echo "New Quick Tunnel DNS can take several minutes. Keep this run alive and retry this same URL; restarting creates a new URL."
fi
echo "Anyone with the URL can reach this temporary app. Treat it as public."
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
