"""Small, dependency-light 2.5D relief mesh fallback for preview workflows.

This is not a pretrained reconstruction model. It preserves image color on a
closed shallow height-field so the orchestration pipeline can produce a GLB
preview before a selected pretrained model adapter has been installed.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from PIL import Image


def create_image_relief_mesh(image_path: str | Path, output_path: str | Path,
                             resolution: int = 96) -> dict[str, object]:
    """Create and export a closed shallow color relief from an input image."""
    source = Image.open(image_path).convert("RGB")
    source.thumbnail((resolution, resolution), Image.Resampling.LANCZOS)
    rgb = np.asarray(source, dtype=np.uint8)
    height, width = rgb.shape[:2]
    if width < 2 or height < 2:
        raise ValueError("Input image is too small to create a mesh")

    gray = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]) / 255.0
    # Keep relief shallow; geometry encodes image luminance while vertex colors
    # preserve the original image appearance.
    depth = 0.025 + 0.045 * gray
    aspect = height / width
    xs = np.linspace(-0.5, 0.5, width, dtype=np.float32)
    ys = np.linspace(aspect / 2, -aspect / 2, height, dtype=np.float32)
    xx, yy = np.meshgrid(xs, ys)
    front = np.column_stack((xx.ravel(), yy.ravel(), depth.astype(np.float32).ravel()))
    back = np.column_stack((xx.ravel(), yy.ravel(), np.zeros(width * height, dtype=np.float32)))
    vertices = np.vstack((front, back))
    vertex_colors = np.vstack((rgb.reshape(-1, 3), rgb.reshape(-1, 3)))

    front_faces: list[tuple[int, int, int]] = []
    back_faces: list[tuple[int, int, int]] = []
    for row in range(height - 1):
        for col in range(width - 1):
            a = row * width + col
            b, c, d = a + 1, a + width, a + width + 1
            front_faces.extend(((a, c, b), (b, c, d)))
            offset = width * height
            back_faces.extend(((a + offset, b + offset, c + offset),
                               (b + offset, d + offset, c + offset)))

    # Join both image surfaces around their perimeter to make a closed solid.
    ring = list(range(width))
    ring += [row * width + width - 1 for row in range(1, height)]
    ring += [(height - 1) * width + col for col in range(width - 2, -1, -1)]
    ring += [row * width for row in range(height - 2, 0, -1)]
    side_faces = []
    offset = width * height
    for idx, current in enumerate(ring):
        nxt = ring[(idx + 1) % len(ring)]
        side_faces.extend(((current, nxt, nxt + offset),
                           (current, nxt + offset, current + offset)))

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=np.asarray(front_faces + back_faces + side_faces, dtype=np.int64),
        vertex_colors=np.column_stack((vertex_colors, np.full(len(vertex_colors), 255, dtype=np.uint8))),
        process=True,
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(target, file_type="glb")
    return {
        "mesh_path": str(target),
        "generator": "procedural_2_5d_image_relief",
        "is_pretrained_model": False,
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
        "note": "Preview fallback only; it is a shallow relief of the image, not a semantic 3D reconstruction.",
    }
