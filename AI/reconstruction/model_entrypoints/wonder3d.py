"""Generate six Wonder3D views, then run its official Instant-NSR mesh stage."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import torch
from PIL import Image


ROOT = Path(__file__).resolve().parents[1] / "providers" / "Wonder3D"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: ai_adapter.py INPUT_IMAGE OUTPUT_GLB")
    if not torch.cuda.is_available():
        raise SystemExit("Wonder3D mesh generation requires CUDA for the official mesh stage; none is available.")
    if not (ROOT / "instant-nsr-pl" / "launch.py").is_file():
        raise SystemExit("Wonder3D's instant-nsr-pl checkout is missing; run AI/setup_models.sh Wonder3D")
    from rembg import remove
    import trimesh

    source, target = map(Path, sys.argv[1:])
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wonder3d-") as temp:
        work = Path(temp)
        image_dir = work / "images"
        image_dir.mkdir()
        image_name = "input.png"
        rgba = remove(Image.open(source).convert("RGBA"))
        rgba.save(image_dir / image_name)
        output_dir = work / "generated"
        overrides = [
            f"validation_dataset.root_dir={image_dir}",
            f"validation_dataset.filepaths=['{image_name}']",
            "validation_dataset.num_validation_samples=1",
            "validation_batch_size=1",
            "dataloader_num_workers=0",
            f"save_dir={output_dir}",
            "validation_guidance_scales=[1.0]",
        ]
        subprocess.run(
            [sys.executable, "-m", "accelerate.commands.launch", "--config_file", "1gpu.yaml",
             "test_mvdiffusion_seq.py", "--config", "configs/mvdiffusion-joint-ortho-6views.yaml", *overrides],
            cwd=ROOT, check=True,
        )
        views_root = output_dir / "cropsize-192-cfg1.0" / "input"
        if not (views_root / "normals").is_dir() or not (views_root / "masked_colors").is_dir():
            raise RuntimeError(f"Wonder3D did not generate the expected six-view inputs in {views_root}")

        extraction_root = ROOT / "instant-nsr-pl"
        subprocess.run(
            [sys.executable, "launch.py", "--config", "configs/neuralangelo-ortho-wmask.yaml",
             "--gpu", "0", "--train", f"dataset.root_dir={output_dir / 'cropsize-192-cfg1.0'}",
             "dataset.scene=input"],
            cwd=extraction_root, check=True,
        )
        candidates = sorted((extraction_root / "exp" / "input").glob("*/save/*.obj"))
        if not candidates:
            raise RuntimeError("Wonder3D Instant-NSR did not export a mesh")
        mesh = trimesh.load(candidates[-1], force="mesh")
        mesh.export(target, file_type="glb")


if __name__ == "__main__":
    main()
