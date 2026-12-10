"""Apply small compatibility changes for Wonder3D's non-xFormers inference path."""
from __future__ import annotations

import sys
from pathlib import Path


def replace_once(path: Path, old: str, new: str) -> None:
    content = path.read_text()
    if new in content:
        return
    if old not in content:
        raise RuntimeError(f"Could not apply expected Wonder3D compatibility patch to {path}")
    path.write_text(content.replace(old, new, 1))


def main() -> None:
    root = Path(sys.argv[1])
    pipeline_test = root / "test_mvdiffusion_seq.py"
    content = pipeline_test.read_text()
    old_enable = "    pipeline.unet.enable_xformers_memory_efficient_attention()\n\n\n    if torch.cuda.is_available():"
    if old_enable in content:
        pipeline_test.write_text(content.replace(
            old_enable,
            "    # The adapter uses the built-in attention processor when xFormers is unavailable.\n\n\n    if torch.cuda.is_available():",
            1,
        ))
    elif "# xFormers is optional for inference" not in content and "# The adapter uses the built-in attention processor" not in content:
        raise RuntimeError(f"Could not patch xFormers call in {pipeline_test}")
    replace_once(
        root / "mvdiffusion" / "models" / "transformer_mv2d.py",
        "        multiview_attention=True\n    ):\n        residual = hidden_states",
        "        multiview_attention=True,\n        sparse_mv_attention=False,\n        mvcd_attention=False,\n    ):\n        residual = hidden_states",
    )
    # Instant-NSR's single-image data loaders default to every logical CPU.
    # In WSL this can spawn many copies of PyTorch while its CUDA extension is
    # compiling, exhausting memory and making the distro appear to crash.
    replace_once(
        root / "instant-nsr-pl" / "datasets" / "ortho.py",
        "num_workers=os.cpu_count(),",
        'num_workers=int(os.environ.get("WONDER3D_DATALOADER_WORKERS", "0")),',
    )
    config = root / "configs" / "mvdiffusion-joint-ortho-6views.yaml"
    content = config.read_text()
    config.write_text(content.replace("enable_xformers_memory_efficient_attention: true", "enable_xformers_memory_efficient_attention: false"))


if __name__ == "__main__":
    main()
