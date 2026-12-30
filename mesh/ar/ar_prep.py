import json
import os
import struct
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from trimesh.exchange.gltf import export_glb
from trimesh.visual import TextureVisuals
from trimesh.visual.material import PBRMaterial

from mesh.optimizer.mesh_optimizer import optimize_mesh
from mesh.utils.storage import STORAGE_ROOT


AR_TARGET_FACES = 50_000
_GLTF_ARRAY_BUFFER = 34962
_GLTF_ELEMENT_ARRAY_BUFFER = 34963
_GLTF_UNSIGNED_SHORT = 5123
_GLTF_UNSIGNED_INT = 5125
_GLTF_COMPONENT_SIZES = {
    5120: 1,  # BYTE
    5121: 1,  # UNSIGNED_BYTE
    5122: 2,  # SHORT
    5123: 2,  # UNSIGNED_SHORT
    5125: 4,  # UNSIGNED_INT
    5126: 4,  # FLOAT
}
_GLTF_TYPE_COUNTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def _pad4(data: bytes, fill: bytes = b"\x00") -> bytes:
    remainder = len(data) % 4
    return data if remainder == 0 else data + fill * (4 - remainder)


def _postprocess_ar_gltf(tree: dict) -> None:
    accessors = tree.get("accessors", [])
    buffer_views = tree.get("bufferViews", [])
    materials = tree.setdefault("materials", [])

    def ensure_default_material(has_vertex_colors: bool) -> int:
        if materials:
            return 0
        color = [1.0, 1.0, 1.0, 1.0] if has_vertex_colors else [0.86, 0.86, 0.86, 1.0]
        materials.append({
            "pbrMetallicRoughness": {
                "baseColorFactor": color,
                "metallicFactor": 0.0,
                "roughnessFactor": 0.8,
            },
            "doubleSided": True,
        })
        return 0

    for material in materials:
        material["doubleSided"] = True

    for mesh_def in tree.get("meshes", []):
        mesh_def.pop("extras", None)
        for primitive in mesh_def.get("primitives", []):
            indices_idx = primitive.get("indices")
            if isinstance(indices_idx, int) and indices_idx < len(accessors):
                bv_idx = accessors[indices_idx].get("bufferView")
                if isinstance(bv_idx, int) and bv_idx < len(buffer_views):
                    buffer_views[bv_idx].setdefault("target", _GLTF_ELEMENT_ARRAY_BUFFER)

            attributes = primitive.get("attributes", {})
            for attr_idx in attributes.values():
                if isinstance(attr_idx, int) and attr_idx < len(accessors):
                    accessor = accessors[attr_idx]
                    bv_idx = accessor.get("bufferView")
                    if isinstance(bv_idx, int) and bv_idx < len(buffer_views):
                        bv = buffer_views[bv_idx]
                        bv.setdefault("target", _GLTF_ARRAY_BUFFER)
                        comp_size = _GLTF_COMPONENT_SIZES.get(accessor.get("componentType"))
                        type_count = _GLTF_TYPE_COUNTS.get(accessor.get("type"))
                        if comp_size and type_count:
                            bv.setdefault("byteStride", comp_size * type_count)

            if "material" not in primitive:
                primitive["material"] = ensure_default_material("COLOR_0" in attributes)


def _compact_indices_to_uint16(glb_bytes: bytes) -> bytes:
    """Downcast uint32 index buffers to uint16 when all indices fit (< 65535)."""
    json_len, _ = struct.unpack("<I4s", glb_bytes[12:20])
    tree = json.loads(glb_bytes[20:20 + json_len].decode("utf-8"))
    bin_header_offset = 20 + json_len
    bin_len, _ = struct.unpack("<I4s", glb_bytes[bin_header_offset:bin_header_offset + 8])
    bin_data = glb_bytes[bin_header_offset + 8:bin_header_offset + 8 + bin_len]

    accessors = tree.get("accessors", [])
    buffer_views = tree.get("bufferViews", [])
    downcast_bv: set[int] = set()
    bv_ref_count: dict[int, int] = {}

    for accessor in accessors:
        bv_idx = accessor.get("bufferView")
        if isinstance(bv_idx, int):
            bv_ref_count[bv_idx] = bv_ref_count.get(bv_idx, 0) + 1

    for mesh_def in tree.get("meshes", []):
        for primitive in mesh_def.get("primitives", []):
            indices_idx = primitive.get("indices")
            if not isinstance(indices_idx, int) or indices_idx >= len(accessors):
                continue
            accessor = accessors[indices_idx]
            bv_idx = accessor.get("bufferView")
            if (
                accessor.get("componentType") == _GLTF_UNSIGNED_INT
                and isinstance(bv_idx, int)
                and bv_ref_count.get(bv_idx) == 1
                and accessor.get("byteOffset", 0) == 0
            ):
                bv = buffer_views[bv_idx]
                offset = bv.get("byteOffset", 0)
                raw = bin_data[offset:offset + bv["byteLength"]]
                arr = np.frombuffer(raw, dtype="<u4")
                if arr.size > 0 and int(arr.max()) < 65535:
                    downcast_bv.add(bv_idx)

    if not downcast_bv:
        return glb_bytes

    new_chunks: list[bytes] = []
    new_offset = 0
    for bv_idx, bv in enumerate(buffer_views):
        offset = bv.get("byteOffset", 0)
        raw = bin_data[offset:offset + bv["byteLength"]]
        if bv_idx in downcast_bv:
            raw = np.frombuffer(raw, dtype="<u4").astype("<u2").tobytes()
            bv["byteLength"] = len(raw)
        bv["byteOffset"] = new_offset
        padded = _pad4(raw, b"\x00")
        new_chunks.append(padded)
        new_offset += len(padded)

    for accessor in accessors:
        if accessor.get("bufferView") in downcast_bv:
            accessor["componentType"] = _GLTF_UNSIGNED_SHORT

    new_bin = b"".join(new_chunks)
    tree["buffers"][0]["byteLength"] = len(new_bin)
    new_json = _pad4(json.dumps(tree, separators=(",", ":")).encode("utf-8"), b" ")

    total_len = 12 + 8 + len(new_json) + 8 + len(new_bin)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    json_chunk = struct.pack("<I4s", len(new_json), b"JSON") + new_json
    bin_chunk = struct.pack("<I4s", len(new_bin), b"BIN\x00") + new_bin
    return header + json_chunk + bin_chunk


def prepare_ar_mesh(mesh_path: str) -> dict:
    source = Path(mesh_path).resolve()
    optimized_ply = source.with_name(f"{source.stem}_ar_optimized.ply")
    ar_glb = source.with_name(f"{source.stem}_ar.glb")

    optimization = optimize_mesh(
        str(source),
        str(optimized_ply),
        target_faces=AR_TARGET_FACES,
    )

    mesh = trimesh.load(optimized_ply, force="mesh")
    if (
        not getattr(mesh.visual, "defined", False)
        and getattr(mesh.visual, "material", None) is None
    ):
        mesh.visual = TextureVisuals(
            material=PBRMaterial(
                baseColorFactor=[220, 220, 220, 255],
                metallicFactor=0.0,
                roughnessFactor=0.8,
                doubleSided=True,
            )
        )
    glb_bytes = export_glb(
        mesh,
        include_normals=True,
        unitize_normals=True,
        tree_postprocessor=_postprocess_ar_gltf,
    )
    glb_bytes = _compact_indices_to_uint16(glb_bytes)
    with tempfile.NamedTemporaryFile(
        dir=ar_glb.parent,
        prefix=f".{ar_glb.stem}_",
        suffix=".tmp",
        delete=False,
    ) as tmp_file:
        tmp_file.write(glb_bytes)
        tmp_path = Path(tmp_file.name)
    try:
        os.replace(tmp_path, ar_glb)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    verified = ar_glb.is_file() and ar_glb.stat().st_size > 0
    if not verified:
        raise RuntimeError("AR GLB export was not created")

    # Read from the written file so verification matches the exact bytes served.
    check = trimesh.load(ar_glb, force="mesh")
    face_count = int(len(check.faces))
    return {
        "glb_path": ar_glb.relative_to(STORAGE_ROOT).as_posix(),
        "optimized_mesh_path": optimized_ply.relative_to(STORAGE_ROOT).as_posix(),
        "format": "glb",
        "size_bytes": int(os.path.getsize(ar_glb)),
        "faces": face_count,
        "verified": face_count == int(optimization["faces"]["after"]),
        "optimization": optimization,
        "usdz": {
            "available": False,
            "reason": "USDZ tooling is not installed on this server",
        },
    }
