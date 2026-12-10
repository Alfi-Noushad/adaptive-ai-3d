#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_PYTHON="${SCRIPT_DIR}/../.main/bin/python"
if [[ -x "${PROJECT_PYTHON}" ]]; then
  exec "${PROJECT_PYTHON}" "${SCRIPT_DIR}/run_tasks.py" "$@"
fi

if command -v uv >/dev/null 2>&1; then
  exec uv run --no-project \
    --with numpy \
    --with pillow \
    --with opencv-python \
    --with torch \
    --with torchvision \
    --with transformers \
    --with ultralytics \
    --with trimesh \
    python "${SCRIPT_DIR}/run_tasks.py" "$@"
fi

exec python3 "${SCRIPT_DIR}/run_tasks.py" "$@"
