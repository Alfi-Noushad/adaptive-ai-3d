#!/usr/bin/env bash
set -euo pipefail

AI_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROVIDERS="${AI_DIR}/reconstruction/providers"
VENV_ROOT="${AI_DIR}/reconstruction/.venvs"
CUDA_LOCAL="${AI_DIR}/reconstruction/.toolchains/cuda-11.8"
GCC_LOCAL="${AI_DIR}/reconstruction/.toolchains/gcc-11"
PYTHON_VERSION="${AI_MODEL_PYTHON:-3.10}"
TARGET="${1:-all}"

slug() {
  case "$1" in
    Wonder3D) printf wonder3d ;;
    TripoSR) printf triposr ;;
    'Stable Fast 3D') printf stable-fast-3d ;;
    Hunyuan3D) printf hunyuan3d ;;
    *) echo "Unknown model: $1" >&2; return 2 ;;
  esac
}

has_cuda_device() {
  local project_python="${AI_DIR}/../.main/bin/python"
  if [[ -x "$project_python" ]]; then
    "$project_python" -c 'import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)' >/dev/null 2>&1
    return $?
  fi
  command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1
}

has_cuda_toolchain() {
  [[ -x "${CUDA_LOCAL}/bin/nvcc" ]] || command -v nvcc >/dev/null 2>&1
}

cuda_root() {
  if [[ -x "${CUDA_LOCAL}/bin/nvcc" ]]; then
    printf '%s' "$CUDA_LOCAL"
  elif command -v nvcc >/dev/null 2>&1; then
    dirname "$(dirname "$(command -v nvcc)")"
  fi
}

setup_env() {
  local model="$1" repo="$2" venv="${VENV_ROOT}/$(slug "$1")"
  [[ -d "$repo" ]] || { echo "Missing model source: $repo" >&2; return 1; }
  if [[ "$model" == Wonder3D || "$model" == Hunyuan3D ]] && ! has_cuda_device; then
    echo "$model source and adapter are ready; CUDA-only dependencies are skipped because this host has no NVIDIA GPU."
    return 0
  fi
  if [[ "$model" == Wonder3D ]] && ! has_cuda_toolchain; then
    echo "Wonder3D source and view-generation adapter are ready; the full mesh adapter needs nvcc to build Instant-NSR, and this host has no CUDA Toolkit."
    return 0
  fi
  if [[ "$model" == 'Stable Fast 3D' ]] && [[ -z "${HF_TOKEN:-${HUGGINGFACE_HUB_TOKEN:-}}" ]] \
     && [[ ! -s "${HF_HOME:-${HOME}/.cache/huggingface}/token" ]] \
     && [[ ! -d "${HF_HOME:-${HOME}/.cache/huggingface}/hub/models--stabilityai--stable-fast-3d" ]]; then
    echo "Stable Fast 3D source and adapter are ready; its dependency install and checkpoint need approved Hugging Face access first."
    return 0
  fi
  uv venv --allow-existing --python "$PYTHON_VERSION" "$venv"
  local python="${venv}/bin/python"
  if [[ "$model" != TripoSR && "$model" != Wonder3D && "$model" != Hunyuan3D ]] && has_cuda_device; then
    uv pip install --python "$python" 'torch==2.4.1' 'torchvision==0.19.1'
  elif [[ "$model" != Wonder3D && "$model" != TripoSR && "$model" != Hunyuan3D ]]; then
    uv pip install --python "$python" 'torch==2.4.1+cpu' 'torchvision==0.19.1+cpu' --index-url https://download.pytorch.org/whl/cpu
  fi

  case "$model" in
    TripoSR)
      # Upstream trimesh uses ndarray.ptp(), removed in NumPy 2. Pin NumPy
      # until its GLB exporter supports NumPy 2.
      uv pip install --python "$python" 'numpy<2'
      uv pip install --python "$python" scikit-build-core cmake ninja pybind11
      uv pip install --python "$python" --no-deps --no-build-isolation git+https://github.com/tatsy/torchmcubes.git
      sed -e '/^git+https:\/\/github.com\/tatsy\/torchmcubes.git/d' \
          -e '/^gradio$/d' \
          -e 's/^imageio\[ffmpeg\]$/imageio/' \
          "${repo}/requirements.txt" > "${VENV_ROOT}/triposr-requirements.txt"
      uv pip install --python "$python" -r "${VENV_ROOT}/triposr-requirements.txt"
      uv pip install --python "$python" onnxruntime
      ;;
    'Stable Fast 3D')
      # SF3D's upstream requirements request the GPU extra for rembg. CPU
      # inference uses plain rembg and the repo still downloads its gated model.
      sed '/^rembg\[gpu\]/d; /^rembg==/d' "${repo}/requirements.txt" > "${VENV_ROOT}/sf3d-requirements.txt"
      (cd "$repo" && uv pip install --python "$python" -r "${VENV_ROOT}/sf3d-requirements.txt")
      uv pip install --python "$python" rembg
      (cd "$repo" && uv pip install --python "$python" -e .)
      ;;
    Wonder3D)
      local toolkit gcc_prefix
      toolkit="$(cuda_root)"
      gcc_prefix="${GCC_LOCAL}"
      "$python" "${AI_DIR}/reconstruction/patch_wonder3d_compat.py" "$repo"
      printf '%s\n' '--extra-index-url https://download.pytorch.org/whl/cu117' \
        'torch==1.13.1' 'torchvision==0.14.1' > "${VENV_ROOT}/wonder3d-torch.txt"
      sed -e '/^--extra-index-url /d' -e '/^torch==/d' -e '/^torchvision==/d' \
          -e '/^xformers==/d' -e 's/^transformers>=4.25.1$/transformers==4.30.2/' \
          -e 's/^accelerate$/accelerate==0.21.0/' \
          "${repo}/requirements.txt" > "${VENV_ROOT}/wonder3d-requirements.txt"
      printf '%s\n' 'huggingface-hub==0.19.4' >> "${VENV_ROOT}/wonder3d-requirements.txt"
      if [[ -x "${gcc_prefix}/usr/bin/g++-11" ]]; then
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${gcc_prefix}/usr/bin:${PATH}" \
          CC="${gcc_prefix}/usr/bin/gcc-11" CXX="${gcc_prefix}/usr/bin/g++-11" \
          CUDAHOSTCXX="${gcc_prefix}/usr/bin/g++-11"; \
          uv pip install --python "$python" 'numpy<2' 'setuptools<81' wheel 'Cython<3' ninja && \
          uv pip install --index-strategy unsafe-best-match --python "$python" -r "${VENV_ROOT}/wonder3d-torch.txt" && \
          uv pip install --no-build-isolation --index-strategy unsafe-best-match --python "$python" -r "${VENV_ROOT}/wonder3d-requirements.txt")
      else
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${PATH}"; \
          uv pip install --python "$python" 'numpy<2' 'setuptools<81' wheel 'Cython<3' ninja && \
          uv pip install --index-strategy unsafe-best-match --python "$python" -r "${VENV_ROOT}/wonder3d-torch.txt" && \
          uv pip install --no-build-isolation --index-strategy unsafe-best-match --python "$python" -r "${VENV_ROOT}/wonder3d-requirements.txt")
      fi
      uv pip install --python "$python" onnxruntime
      if [[ ! -d "${repo}/instant-nsr-pl" ]]; then
        git clone --depth 1 https://github.com/bennyguo/instant-nsr-pl.git "${repo}/instant-nsr-pl"
      fi
      if [[ -x "${gcc_prefix}/usr/bin/g++-11" ]]; then
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${gcc_prefix}/usr/bin:${PATH}" \
          CC="${gcc_prefix}/usr/bin/gcc-11" CXX="${gcc_prefix}/usr/bin/g++-11" \
          CUDAHOSTCXX="${gcc_prefix}/usr/bin/g++-11"; \
          uv pip install --python "$python" -r "${repo}/instant-nsr-pl/requirements.txt")
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${gcc_prefix}/usr/bin:${PATH}" \
          CC="${gcc_prefix}/usr/bin/gcc-11" CXX="${gcc_prefix}/usr/bin/g++-11" \
          CUDAHOSTCXX="${gcc_prefix}/usr/bin/g++-11" TCNN_CUDA_ARCHITECTURES=86 \
          LIBRARY_PATH="${toolkit}/lib64/stubs:${LIBRARY_PATH:-}"; \
          uv pip install --no-build-isolation --no-deps --python "$python" \
            'git+https://github.com/NVlabs/tiny-cuda-nn/#subdirectory=bindings/torch')
      else
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${PATH}"; \
          uv pip install --python "$python" -r "${repo}/instant-nsr-pl/requirements.txt")
        (export CUDA_HOME="$toolkit" PATH="${toolkit}/bin:${PATH}" TCNN_CUDA_ARCHITECTURES=86 \
          LIBRARY_PATH="${toolkit}/lib64/stubs:${LIBRARY_PATH:-}"; \
          uv pip install --no-build-isolation --no-deps --python "$python" \
            'git+https://github.com/NVlabs/tiny-cuda-nn/#subdirectory=bindings/torch')
      fi
      ;;
    Hunyuan3D)
      if ! has_cuda_device; then
        echo "Hunyuan3D source is installed, but official shape+texture inference requires a CUDA GPU; dependencies skipped on this CPU-only machine."
        return 0
      fi
      sed -e '/^torch$/d' -e '/^torchvision$/d' \
          -e '/^gradio$/d' -e '/^fastapi$/d' -e '/^uvicorn$/d' \
          -e '/^opencv-python$/d' -e '/^pymeshlab$/d' -e '/^pygltflib$/d' -e '/^xatlas$/d' \
          -e '/^rembg$/d' -e '/^onnxruntime$/d' \
          "${repo}/requirements.txt" > "${VENV_ROOT}/hunyuan3d-requirements.txt"
      uv pip install --python "$python" --no-deps -r "${VENV_ROOT}/hunyuan3d-requirements.txt"
      uv pip install --python "$python" --no-deps 'transformers==4.51.3' 'diffusers==0.32.2'
      uv pip install --python "$python" --no-deps 'tokenizers==0.21.4' 'huggingface-hub==0.30.2'
      uv pip install --python "$python" --no-deps 'scikit-image==0.25.2' lazy-loader imageio tifffile
      if [[ "${HUNYUAN3D_TEXTURES:-0}" == 1 ]]; then
        (cd "${repo}/hy3dgen/texgen/custom_rasterizer" && uv pip install --python "$python" .)
        (cd "${repo}/hy3dgen/texgen/differentiable_renderer" && uv pip install --python "$python" .)
      else
        echo "Installed Hunyuan3D shape generation only; set HUNYUAN3D_TEXTURES=1 to build the GPU texture extensions (16 GB VRAM recommended)."
      fi
      ;;
  esac
  echo "Ready: $model (${venv})"
}

case "$TARGET" in
  all)
    setup_env TripoSR "${PROVIDERS}/TripoSR"
    setup_env 'Stable Fast 3D' "${PROVIDERS}/stable-fast-3d"
    setup_env Wonder3D "${PROVIDERS}/Wonder3D"
    setup_env Hunyuan3D "${PROVIDERS}/Hunyuan3D-2"
    ;;
  Wonder3D) setup_env Wonder3D "${PROVIDERS}/Wonder3D" ;;
  TripoSR) setup_env TripoSR "${PROVIDERS}/TripoSR" ;;
  'Stable Fast 3D') setup_env 'Stable Fast 3D' "${PROVIDERS}/stable-fast-3d" ;;
  Hunyuan3D) setup_env Hunyuan3D "${PROVIDERS}/Hunyuan3D-2" ;;
  *) echo "Usage: AI/setup_models.sh [all|Wonder3D|TripoSR|Stable Fast 3D|Hunyuan3D]" >&2; exit 2 ;;
esac
