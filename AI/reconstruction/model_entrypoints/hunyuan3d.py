"""Small image-to-GLB entry point for the official Hunyuan3D pipelines."""
from __future__ import annotations

import sys
from pathlib import Path

import torch
from PIL import Image

REPO = Path(__file__).resolve().parents[1] / "providers" / "Hunyuan3D-2"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: ai_adapter.py INPUT_IMAGE OUTPUT_GLB")
    if not torch.cuda.is_available():
        raise SystemExit("Hunyuan3D official generation requires a CUDA GPU; none is available.")
    sys.path.insert(0, str(REPO))
    from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

    source, target = map(Path, sys.argv[1:])
    vram_gib = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
    image = Image.open(source).convert("RGBA")
    if vram_gib < 16:
        # Tencent's 0.6B variant is appropriate for a 6 GB card. Generate
        # geometry only; the official texture stage needs substantially more VRAM.
        shape = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
            "tencent/Hunyuan3D-2mini", subfolder="hunyuan3d-dit-v2-mini",
        )
        texture = None
    else:
        model_id = "tencent/Hunyuan3D-2"
        shape = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(model_id)
        from hy3dgen.texgen import Hunyuan3DPaintPipeline
        texture = Hunyuan3DPaintPipeline.from_pretrained(model_id)
    mesh = shape(image=image)[0]
    if texture is not None:
        mesh = texture(mesh, image=image)
    target.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(target))


if __name__ == "__main__":
    main()
