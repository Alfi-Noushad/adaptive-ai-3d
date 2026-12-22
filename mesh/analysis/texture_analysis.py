import shlex
from math import isfinite
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from mesh.utils.storage import STORAGE_ROOT


IMAGE_SUFFIXES = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
SUPPORTED_MESH_SUFFIXES = {".glb", ".gltf", ".obj", ".ply", ".stl"}


def _relative_asset_path(path: Path) -> str:
    return path.relative_to(STORAGE_ROOT).as_posix()


def _resolve_asset(base: Path, reference: str) -> Path | None:
    path = (base / reference).resolve()
    return path if path.is_relative_to(STORAGE_ROOT) else None


def _resolution(width: int, height: int) -> str:
    longest_edge = max(width, height)
    if longest_edge < 512:
        return "low"
    if longest_edge <= 2048:
        return "standard"
    return "high"


def _inspect_image(path: Path, kind: str, map_type: str | None = None) -> dict:
    asset = {
        "kind": kind,
        "path": _relative_asset_path(path),
        "exists": path.is_file(),
    }
    if map_type:
        asset["map_type"] = map_type
    if not asset["exists"]:
        asset["issues"] = ["missing_file"]
        return asset

    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
            image_format = image.format
    except (OSError, ValueError, UnidentifiedImageError):
        asset["issues"] = ["invalid_image"]
        return asset

    asset.update({
        "format": image_format,
        "width": int(width),
        "height": int(height),
        "resolution": _resolution(width, height),
        "issues": [],
    })
    return asset


def _obj_uv_report(path: Path) -> dict:
    uv_count = 0
    total_faces = 0
    mapped_faces = 0
    invalid_indices = 0
    invalid_coordinates = 0
    malformed_faces = 0

    with path.open("r", encoding="utf-8", errors="replace") as obj_file:
        for line in obj_file:
            fields = line.strip().split()
            if not fields:
                continue
            if fields[0] == "vt":
                uv_count += 1
                try:
                    coordinates = [float(value) for value in fields[1:3]]
                except ValueError:
                    invalid_coordinates += 1
                    continue
                if len(coordinates) != 2 or not all(isfinite(value) for value in coordinates):
                    invalid_coordinates += 1
            elif fields[0] == "f":
                total_faces += 1
                corners = fields[1:]
                complete = len(corners) >= 3
                if not complete:
                    malformed_faces += 1
                for corner in corners:
                    components = corner.split("/")
                    if len(components) < 2 or not components[1]:
                        complete = False
                        continue
                    try:
                        index = int(components[1])
                    except ValueError:
                        invalid_indices += 1
                        complete = False
                        continue
                    resolved_index = index if index > 0 else uv_count + index + 1
                    if index == 0 or resolved_index < 1 or resolved_index > uv_count:
                        invalid_indices += 1
                        complete = False
                if complete:
                    mapped_faces += 1

    return {
        "present": uv_count > 0,
        "coordinates": uv_count,
        "faces_total": total_faces,
        "faces_with_complete_uvs": mapped_faces,
        "faces_missing_or_invalid_uvs": total_faces - mapped_faces,
        "invalid_uv_indices": invalid_indices,
        "invalid_uv_coordinates": invalid_coordinates,
        "malformed_faces": malformed_faces,
    }


def _obj_materials(path: Path) -> tuple[list[dict], set[Path], list[str]]:
    assets = []
    referenced_images: set[Path] = set()
    errors = []
    material_libraries = []
    used_materials = set()

    with path.open("r", encoding="utf-8", errors="replace") as obj_file:
        for line in obj_file:
            fields = line.strip().split(None, 1)
            if not fields:
                continue
            if fields[0] == "usemtl" and len(fields) == 2:
                used_materials.add(fields[1])
            elif fields[0] == "mtllib" and len(fields) == 2:
                try:
                    material_libraries.extend(
                        shlex.split(fields[1], comments=True)
                    )
                except ValueError:
                    errors.append("invalid_material_library_reference")

    declared_materials = set()
    for library_reference in material_libraries:
        library_path = _resolve_asset(path.parent, library_reference)
        if library_path is None:
            errors.append("material_library_outside_storage")
            continue
        if not library_path.is_file():
            assets.append({
                "kind": "material_library",
                "path": _relative_asset_path(library_path),
                "exists": False,
                "issues": ["missing_file"],
            })
            errors.append("missing_material_library")
            continue

        assets.append({
            "kind": "material_library",
            "path": _relative_asset_path(library_path),
            "exists": True,
            "issues": [],
        })
        with library_path.open("r", encoding="utf-8", errors="replace") as mtl_file:
            for line in mtl_file:
                fields = line.strip().split(None, 1)
                if not fields:
                    continue
                if fields[0] == "newmtl" and len(fields) == 2:
                    declared_materials.add(fields[1])
                    continue
                if not (
                    fields[0].startswith("map_")
                    or fields[0] in {"bump", "decal", "disp", "refl"}
                ):
                    continue
                if len(fields) == 1:
                    errors.append("texture_reference_without_path")
                    continue
                try:
                    tokens = shlex.split(fields[1], comments=True)
                except ValueError:
                    errors.append("invalid_texture_reference")
                    continue
                if not tokens:
                    errors.append("texture_reference_without_path")
                    continue
                image_path = _resolve_asset(library_path.parent, tokens[-1])
                if image_path is None:
                    errors.append("texture_outside_storage")
                    continue
                referenced_images.add(image_path)
                asset = _inspect_image(image_path, "texture", fields[0])
                assets.append(asset)
                if not asset["exists"]:
                    errors.append("missing_texture")
                elif asset["issues"]:
                    errors.extend(asset["issues"])

    if used_materials - declared_materials:
        errors.append("missing_material_definition")
    return assets, referenced_images, errors


def _obj_report(path: Path) -> dict:
    uv_mapping = _obj_uv_report(path)
    assets, referenced_images, errors = _obj_materials(path)
    texture_assets = [asset for asset in assets if asset["kind"] == "texture"]
    if texture_assets and not uv_mapping["present"]:
        errors.append("missing_uv_mapping")
    elif texture_assets and uv_mapping["faces_missing_or_invalid_uvs"]:
        errors.append("incomplete_uv_mapping")
    if uv_mapping["invalid_uv_coordinates"]:
        errors.append("invalid_uv_coordinates")
    if uv_mapping["malformed_faces"]:
        errors.append("malformed_faces")

    referenced_keys = {str(item) for item in referenced_images}
    unused_images = sorted(
        _relative_asset_path(item)
        for item in path.parent.iterdir()
        if item.is_file()
        and item.suffix.lower() in IMAGE_SUFFIXES
        and str(item.resolve()) not in referenced_keys
    )
    return _result(
        path,
        uv_mapping,
        assets,
        errors,
        unused_images,
        bool(texture_assets),
    )


def _generic_report(path: Path) -> dict:
    import trimesh

    loaded = trimesh.load(path, force="scene", process=False)
    geometries = (
        list(loaded.geometry.values())
        if isinstance(loaded, trimesh.Scene)
        else [loaded]
    )
    face_count = 0
    mapped_face_count = 0
    coordinate_count = 0
    invalid_uv_indices = 0
    assets = []
    for geometry in geometries:
        faces = len(geometry.faces)
        face_count += faces
        visual = getattr(geometry, "visual", None)
        uv = getattr(visual, "uv", None)
        if uv is not None:
            coordinate_count += len(uv)
            if len(uv) == len(geometry.vertices):
                mapped_face_count += faces
            else:
                invalid_uv_indices += 1
        material = getattr(visual, "material", None)
        material_images = (
            ("image", getattr(material, "image", None)),
            ("baseColorTexture", getattr(material, "baseColorTexture", None)),
            ("emissiveTexture", getattr(material, "emissiveTexture", None)),
            ("metallicRoughnessTexture", getattr(material, "metallicRoughnessTexture", None)),
            ("normalTexture", getattr(material, "normalTexture", None)),
            ("occlusionTexture", getattr(material, "occlusionTexture", None)),
        )
        for map_type, image in material_images:
            if image is None:
                continue
            width, height = image.size
            assets.append({
                "kind": "texture",
                "path": "embedded",
                "map_type": map_type,
                "exists": True,
                "format": getattr(image, "format", None),
                "width": int(width),
                "height": int(height),
                "resolution": _resolution(width, height),
                "issues": [],
            })

    uv_mapping = {
        "present": coordinate_count > 0,
        "coordinates": coordinate_count,
        "faces_total": face_count,
        "faces_with_complete_uvs": mapped_face_count,
        "faces_missing_or_invalid_uvs": face_count - mapped_face_count,
        "invalid_uv_indices": invalid_uv_indices,
        "invalid_uv_coordinates": 0,
        "malformed_faces": 0,
    }
    errors = []
    if assets and not uv_mapping["present"]:
        errors.append("missing_uv_mapping")
    elif assets and uv_mapping["faces_missing_or_invalid_uvs"]:
        errors.append("incomplete_uv_mapping")
    return _result(path, uv_mapping, assets, errors, [], bool(assets))


def _result(
    path: Path,
    uv_mapping: dict,
    assets: list[dict],
    errors: list[str],
    unused_images: list[str],
    is_textured: bool,
) -> dict:
    warnings = ["unreferenced_images_found"] if unused_images else []
    status = "invalid" if errors else ("warning" if warnings else "valid")
    return {
        "mesh_format": path.suffix.lower().lstrip("."),
        "is_textured": is_textured,
        "validation": {
            "status": status,
            "errors": sorted(set(errors)),
            "warnings": warnings,
        },
        "uv_mapping": uv_mapping,
        "textures": assets,
        "resolution_summary": {
            "low": sum(asset.get("resolution") == "low" for asset in assets),
            "standard": sum(asset.get("resolution") == "standard" for asset in assets),
            "high": sum(asset.get("resolution") == "high" for asset in assets),
            "missing_or_invalid": sum(bool(asset.get("issues")) for asset in assets),
        },
        "cleanup": {
            "mode": "report_only",
            "actions_taken": [],
            "unreferenced_images": unused_images,
        },
    }


def analyze_texture_assets(path: str) -> dict:
    mesh_path = Path(path)
    if mesh_path.suffix.lower() not in SUPPORTED_MESH_SUFFIXES:
        raise ValueError(
            f"Texture analysis does not support '{mesh_path.suffix or 'this'}' mesh format"
        )
    if mesh_path.suffix.lower() == ".obj":
        return _obj_report(mesh_path)
    return _generic_report(mesh_path)
