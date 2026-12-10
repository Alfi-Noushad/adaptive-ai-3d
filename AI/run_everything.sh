#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  cat <<'EOF'
Set up the model environments and run the connected image pipeline.

Usage:
  AI/run_everything.sh [--no-setup] [--simple-mesh] IMAGE [CATEGORY] [OUTPUT_DIR]
  AI/run_everything.sh --setup-only

CATEGORY is optional; omit it to run the existing CLIP classifier.
OUTPUT_DIR defaults to ./ai-task-results. The script runs the existing Task 3
YOLO image evaluator (using the checkpoint bundled under AI/evaluaton when
available), then Tasks 4–6 and 8, and writes a Task 7 status report. The first
run may download Python packages and CLIP classifier weights via uv/HuggingFace.
Model weights download on first inference; gated model access and GPU requirements
may apply. Use --no-setup to skip the uv model-environment setup on later runs.
Set AI_SKIP_MODEL_SETUP=1 for the same behavior. A failed selected model is
reported in the pipeline results. Use --simple-mesh to skip pretrained inference
and quickly create a labeled 2.5D GLB from the image.
EOF
  exit 0
fi

SETUP=1
SIMPLE_MESH=0
while [[ "${1:-}" == "--no-setup" || "${1:-}" == "--simple-mesh" ]]; do
  case "$1" in
    --no-setup) SETUP=0 ;;
    --simple-mesh) SIMPLE_MESH=1; SETUP=0 ;;
  esac
  shift
done

if [[ "${1:-}" == "--setup-only" ]]; then
  command -v uv >/dev/null 2>&1 || { echo "uv is required; install it first." >&2; exit 127; }
  exec "${SCRIPT_DIR}/setup_models.sh" all
fi

if [[ "$#" -lt 1 || "$#" -gt 3 ]]; then
  echo "Usage: AI/run_everything.sh [--no-setup] [--simple-mesh] IMAGE [CATEGORY] [OUTPUT_DIR]" >&2
  exit 2
fi

IMAGE="$1"
CATEGORY="${2:-}"
OUTPUT_DIR="${3:-ai-task-results}"
[[ -f "${IMAGE}" ]] || { echo "Image not found: ${IMAGE}" >&2; exit 2; }

if [[ "${AI_SKIP_MODEL_SETUP:-0}" != 1 && "${SETUP}" == 1 ]]; then
  command -v uv >/dev/null 2>&1 || { echo "uv is required; install it first." >&2; exit 127; }
  echo "Preparing all available model environments with uv..."
  "${SCRIPT_DIR}/setup_models.sh" all
fi

ARGS=(run-everything "${IMAGE}" --output-dir "${OUTPUT_DIR}")
if [[ "${SIMPLE_MESH}" == 1 ]]; then
  ARGS+=(--simple-mesh)
fi
if [[ -n "${CATEGORY}" ]]; then
  ARGS+=(--category "${CATEGORY}")
fi
"${SCRIPT_DIR}/run_tasks.sh" "${ARGS[@]}"

printf 'Done. See %s/pipeline-results.json and %s/benchmark-report.json\n' \
  "${OUTPUT_DIR}" "${OUTPUT_DIR}"
