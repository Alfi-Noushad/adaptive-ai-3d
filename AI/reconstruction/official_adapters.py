"""Adapters for the official single-image reconstruction model repositories.

Each model lives in its own checkout and uv environment because their pinned
PyTorch and native dependencies conflict. Model weights are fetched by the
official inference code on first use.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


AI_DIR = Path(__file__).resolve().parents[1]
PROVIDERS = AI_DIR / "reconstruction" / "providers"
VENV_ROOT = AI_DIR / "reconstruction" / ".venvs"
LOCAL_CUDA = AI_DIR / "reconstruction" / ".toolchains" / "cuda-11.8"
LOCAL_GCC = AI_DIR / "reconstruction" / ".toolchains" / "gcc-11" / "usr" / "bin"


def _cuda_root() -> Path | None:
    configured = os.environ.get("CUDA_HOME") or os.environ.get("CUDA_PATH")
    if configured and (Path(configured) / "bin" / "nvcc").is_file():
        return Path(configured)
    if (LOCAL_CUDA / "bin" / "nvcc").is_file():
        return LOCAL_CUDA
    nvcc = shutil.which("nvcc")
    return Path(nvcc).parent.parent if nvcc else None


def _slug(model_id: str) -> str:
    return model_id.casefold().replace(" ", "-").replace(".", "")


class OfficialRepositoryAdapter:
    """Run one official model entry point in its isolated environment."""

    def __init__(self, model_id: str):
        self.model_id = model_id
        self.provider = PROVIDERS / {
            "Wonder3D": "Wonder3D",
            "TripoSR": "TripoSR",
            "Stable Fast 3D": "stable-fast-3d",
            "Hunyuan3D": "Hunyuan3D-2",
        }[model_id]
        self.python = VENV_ROOT / _slug(model_id) / "bin" / "python"

    def availability(self) -> tuple[bool, str]:
        """Return whether this host has the adapter environment and needed hardware."""
        if not self.provider.is_dir() or not self.python.is_file():
            if self.model_id in {"Wonder3D", "Hunyuan3D"}:
                return False, "official inference requires a CUDA GPU"
            return False, "model source or isolated environment is missing"
        probe_python = (AI_DIR.parent / ".main" / "bin" / "python"
                        if self.model_id == "Hunyuan3D" else self.python)
        probe = subprocess.run(
            [str(probe_python), "-c", "import torch; print(int(torch.cuda.is_available()))"],
            capture_output=True, text=True,
        )
        if probe.returncode:
            return False, "PyTorch is not installed in the model environment"
        has_cuda = probe.stdout.strip().endswith("1")
        if self.model_id in {"Wonder3D", "Hunyuan3D"} and not has_cuda:
            return False, "official inference requires a CUDA GPU"
        if self.model_id == "Wonder3D" and _cuda_root() is None:
            return False, "Wonder3D mesh reconstruction needs the CUDA Toolkit (nvcc) for Instant-NSR"
        if self.model_id == "Wonder3D" and not (self.provider / "instant-nsr-pl" / "launch.py").is_file():
            return False, "Wonder3D Instant-NSR mesh reconstruction is not installed"
        if self.model_id == "Stable Fast 3D":
            hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
            hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
            token_file = hf_home / "token"
            cached_model = hf_home / "hub" / "models--stabilityai--stable-fast-3d"
            if not hf_token and not token_file.is_file() and not cached_model.exists():
                return False, "Stable Fast 3D requires approved Hugging Face model access"
        return True, "ready"

    def _require_install(self) -> None:
        if not self.provider.is_dir():
            raise RuntimeError(f"Official source checkout is missing: {self.provider}")
        if not self.python.is_file():
            raise RuntimeError(
                f"{self.model_id} dependencies are not installed. Run AI/setup_models.sh {self.model_id!r}."
            )

    def reconstruct(self, image_path: str) -> dict[str, Any]:
        self._require_install()
        output_dir = Path(os.environ.get("AI_MODEL_OUTPUT_DIR", "ai-task-results/models")).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        model_output = output_dir / _slug(self.model_id)
        model_output.mkdir(parents=True, exist_ok=True)
        started = time.perf_counter()
        cache_dir = (AI_DIR / "reconstruction" / "model-cache").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "u2net").mkdir(parents=True, exist_ok=True)

        if self.model_id == "TripoSR":
            command = [str(self.python), "run.py", str(Path(image_path).resolve()),
                       "--device", "cpu",
                       "--model-save-format", "glb",
                       "--output-dir", str(model_output)]
            env = os.environ.copy()
            env.setdefault("OMP_NUM_THREADS", str(max(1, (os.cpu_count() or 2) - 1)))
            cwd = self.provider
            expected = model_output / "0" / "mesh.glb"
        elif self.model_id == "Stable Fast 3D":
            command = [str(self.python), "run.py", str(Path(image_path).resolve()),
                       "--output-dir", str(model_output)]
            env = os.environ.copy()
            cwd = self.provider
            expected = model_output / "0" / "mesh.glb"
        elif self.model_id == "Hunyuan3D":
            command = [str(self.python), str(AI_DIR / "reconstruction" / "model_entrypoints" / "hunyuan3d.py"), str(Path(image_path).resolve()),
                       str(model_output / "mesh.glb")]
            env = os.environ.copy()
            main_site = AI_DIR.parent / ".main" / "lib" / "python3.10" / "site-packages"
            model_site = self.python.parent.parent / "lib" / "python3.10" / "site-packages"
            existing_pythonpath = env.get("PYTHONPATH", "")
            paths = [str(model_site), str(main_site)]
            if existing_pythonpath:
                paths.append(existing_pythonpath)
            env["PYTHONPATH"] = ":".join(paths)
            cwd = self.provider
            expected = model_output / "mesh.glb"
        else:
            command = [str(self.python), str(AI_DIR / "reconstruction" / "model_entrypoints" / "wonder3d.py"), str(Path(image_path).resolve()),
                       str(model_output / "mesh.glb")]
            env = os.environ.copy()
            cwd = self.provider
            expected = model_output / "mesh.glb"

        if self.model_id == "Wonder3D":
            env["PATH"] = f"{self.python.parent}:{env.get('PATH', '')}"
            cuda_root = _cuda_root()
            if cuda_root is not None:
                env["CUDA_HOME"] = str(cuda_root)
                env["PATH"] = f"{cuda_root / 'bin'}:{env.get('PATH', '')}"
                cuda_libraries = [str(cuda_root / "lib64")]
                wsl_driver_libraries = Path("/usr/lib/wsl/lib")
                if wsl_driver_libraries.is_dir():
                    cuda_libraries.insert(0, str(wsl_driver_libraries))
                if env.get("LD_LIBRARY_PATH"):
                    cuda_libraries.append(env["LD_LIBRARY_PATH"])
                env["LD_LIBRARY_PATH"] = ":".join(cuda_libraries)
                env["LIBRARY_PATH"] = f"{cuda_root / 'lib64' / 'stubs'}:{env.get('LIBRARY_PATH', '')}"
            if (LOCAL_GCC / "g++-11").is_file():
                env["PATH"] = f"{LOCAL_GCC}:{env.get('PATH', '')}"
                env["CC"] = str(LOCAL_GCC / "gcc-11")
                env["CXX"] = str(LOCAL_GCC / "g++-11")
                env["CUDAHOSTCXX"] = str(LOCAL_GCC / "g++-11")

        env["HF_HOME"] = env.get("HF_HOME", str(cache_dir))
        env.setdefault("U2NET_HOME", str(cache_dir / "u2net"))

        try:
            subprocess.run(command, cwd=cwd, env=env, check=True)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"{self.model_id} inference failed with exit code {exc.returncode}") from exc
        if not expected.is_file():
            raise RuntimeError(f"{self.model_id} completed without producing {expected}")
        return {"mesh_path": str(expected.resolve()),
                "inference_time_ms": (time.perf_counter() - started) * 1000.0,
                "generator": self.model_id, "is_pretrained_model": True}


def all_official_adapters() -> list[OfficialRepositoryAdapter]:
    """Return adapters for every model in Task 6's current catalog."""
    return [OfficialRepositoryAdapter(name) for name in (
        "Wonder3D", "TripoSR", "Stable Fast 3D", "Hunyuan3D",
    )]


def selected_official_adapter(model_id: str) -> OfficialRepositoryAdapter:
    supported = {item.model_id: item for item in all_official_adapters()}
    try:
        return supported[model_id]
    except KeyError as exc:
        raise ValueError(f"No official adapter is registered for {model_id!r}") from exc


def available_official_adapters() -> list[OfficialRepositoryAdapter]:
    return [adapter for adapter in all_official_adapters() if adapter.availability()[0]]
