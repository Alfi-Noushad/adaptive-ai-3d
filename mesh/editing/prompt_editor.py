import re
import tempfile
from pathlib import Path

import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from mesh.materials.recommendations import MATERIAL_LIBRARY
from mesh.optimizer.mesh_optimizer import optimize_mesh
from mesh.utils.storage import STORAGE_ROOT


_METALLIC = re.compile(r"\bmetallic\b")
_WOOD = re.compile(r"\bwood(?:en)?\b")
_REDUCE_POLYGONS = re.compile(
    r"\b(?:reduce|lower|decrease|fewer)\b.{0,40}\b(?:polygons?|faces?|polycount)\b"
    r"|\bdecimat(?:e|ion)\b"
)
_INCREASE_SMOOTHNESS = re.compile(
    r"\b(?:increase|improve|boost)\b.{0,40}\bsmoothness\b"
    r"|\b(?:make|render)\b.{0,20}\bsmoother\b"
    r"|\b(?:smooth|smoothing)\b"
)
_NEGATED_METALLIC = re.compile(r"\b(?:not|less|non)\s+metallic\b")


def _interpret_prompt(prompt: str) -> list[str]:
    normalized = " ".join(prompt.casefold().split())
    actions = []
    if _METALLIC.search(normalized) and not _NEGATED_METALLIC.search(normalized):
        actions.append("metallic")
    if _WOOD.search(normalized):
        actions.append("wood")
    if _REDUCE_POLYGONS.search(normalized):
        actions.append("reduce_polygons")
    if _INCREASE_SMOOTHNESS.search(normalized):
        actions.append("increase_smoothness")
    if not actions:
        raise ValueError(
            "No supported edit found. Try 'make metallic', 'reduce polygons', "
            "'increase smoothness', or 'wood texture'."
        )
    return actions


def _edited_output_path(source_path: Path) -> Path:
    candidate = source_path.with_name(f"{source_path.stem}_edited.glb")
    suffix = 2
    while candidate.exists():
        candidate = source_path.with_name(
            f"{source_path.stem}_edited_{suffix}.glb"
        )
        suffix += 1
    return candidate


def _apply_surface(mesh: trimesh.Trimesh, style: str) -> None:
    visual = getattr(mesh, "visual", None)
    previous_material = getattr(visual, "material", None)
    texture = getattr(previous_material, "baseColorTexture", None)
    if texture is None:
        texture = getattr(previous_material, "image", None)
    uv = getattr(visual, "uv", None)
    settings = MATERIAL_LIBRARY[style]
    color_value = settings["base_color"].lstrip("#")
    color = [int(color_value[index:index + 2], 16) for index in (0, 2, 4)]
    color.append(255)

    mesh.visual = TextureVisuals(
        uv=uv,
        material=PBRMaterial(
            name=style,
            baseColorFactor=color,
            baseColorTexture=texture,
            metallicFactor=settings["metallic"],
            roughnessFactor=settings["roughness"],
        ),
    )


def edit_mesh_from_prompt(path: str, prompt: str) -> dict:
    source_path = Path(path)
    actions = _interpret_prompt(prompt)
    original = trimesh.load(source_path, force="mesh")
    before_faces = len(original.faces)
    geometry_actions = {
        "reduce_polygons",
        "increase_smoothness",
    }.intersection(actions)

    output_path = _edited_output_path(source_path)
    summary_parts = []
    result_mesh = original

    if geometry_actions:
        target_faces = before_faces
        if "reduce_polygons" in actions:
            target_faces = max(4, before_faces // 2)
            if target_faces >= before_faces:
                raise ValueError(
                    "This mesh has too few faces to reduce its polygon count."
                )

        with tempfile.TemporaryDirectory(
            prefix="prompt-edit-", dir=STORAGE_ROOT
        ) as temporary_directory:
            intermediate_path = Path(temporary_directory) / "geometry.ply"
            optimize_mesh(
                str(source_path),
                str(intermediate_path),
                target_faces=target_faces,
                smooth="increase_smoothness" in actions,
            )
            result_mesh = trimesh.load(intermediate_path, force="mesh")

    if "metallic" in actions:
        _apply_surface(result_mesh, "Metal")
        summary_parts.append("Applied a metallic PBR finish.")
    if "wood" in actions:
        _apply_surface(result_mesh, "Wood")
        summary_parts.append(
            "Applied a wood-toned PBR finish; no external image texture was generated."
        )
    if "reduce_polygons" in actions:
        summary_parts.append(
            f"Reduced faces from {before_faces} to {len(result_mesh.faces)}."
        )
    if "increase_smoothness" in actions:
        summary_parts.append("Applied Taubin smoothing to increase surface smoothness.")

    result_mesh.export(output_path)
    return {
        "edited_mesh_path": output_path.relative_to(STORAGE_ROOT).as_posix(),
        "summary": " ".join(summary_parts),
        "actions": actions,
        "faces": {
            "before": before_faces,
            "after": len(result_mesh.faces),
        },
    }
