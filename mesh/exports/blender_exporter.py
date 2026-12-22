import importlib
import os
import threading
from pathlib import Path
from types import ModuleType

import numpy as np
import trimesh


_BLENDER_LOCK = threading.Lock()


class BlenderUnavailableError(RuntimeError):
    """Raised when the optional bpy runtime is not installed or cannot load."""


class FBXExportUnavailableError(BlenderUnavailableError):
    """Raised when bpy or its FBX exporter is unavailable."""


def _load_bpy() -> ModuleType | None:
    try:
        return importlib.import_module("bpy")
    except (ImportError, OSError, RuntimeError):
        return None


def blender_available() -> bool:
    return _load_bpy() is not None


def _load_triangle_mesh(mesh_path: str) -> trimesh.Trimesh:
    mesh = trimesh.load(mesh_path, force="mesh")
    if (
        not isinstance(mesh, trimesh.Trimesh)
        or len(mesh.vertices) == 0
        or len(mesh.faces) == 0
        or not np.isfinite(mesh.vertices).all()
    ):
        raise ValueError("The source file does not contain a valid triangle mesh")
    return mesh


def _create_blender_scene(bpy: ModuleType, mesh_path: str, mesh: trimesh.Trimesh):
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mesh_data = bpy.data.meshes.new(Path(mesh_path).stem)
    mesh_data.from_pydata(mesh.vertices.tolist(), [], mesh.faces.tolist())
    mesh_data.update()

    mesh_object = bpy.data.objects.new(Path(mesh_path).stem, mesh_data)
    bpy.context.scene.collection.objects.link(mesh_object)

    material = bpy.data.materials.new(name="Mesh Material")
    material.diffuse_color = (0.72, 0.72, 0.72, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    if shader:
        shader.inputs["Base Color"].default_value = (0.72, 0.72, 0.72, 1.0)
        shader.inputs["Roughness"].default_value = 0.5
    mesh_object.data.materials.append(material)

    from mathutils import Vector

    center = Vector(mesh.bounding_box.centroid.tolist())
    dimensions = mesh.extents
    distance = max(float(dimensions.max()), 1.0) * 2.5

    camera_data = bpy.data.cameras.new("Camera")
    camera = bpy.data.objects.new("Camera", camera_data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = center + Vector((distance, -distance, distance * 0.75))
    camera.rotation_euler = (center - camera.location).to_track_quat(
        "-Z", "Y"
    ).to_euler()
    bpy.context.scene.camera = camera

    light_data = bpy.data.lights.new(name="Key Light", type="AREA")
    light_data.energy = 1500
    light_data.shape = "DISK"
    light_data.size = distance
    light = bpy.data.objects.new("Key Light", light_data)
    bpy.context.scene.collection.objects.link(light)
    light.location = center + Vector((distance, -distance, distance * 1.5))
    light.rotation_euler = (center - light.location).to_track_quat(
        "-Z", "Y"
    ).to_euler()

    scene = bpy.context.scene
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100

    for scene_object in scene.objects:
        scene_object.select_set(False)
    mesh_object.select_set(True)
    bpy.context.view_layer.objects.active = mesh_object
    return mesh_object


def export_blender_file(mesh_path: str, output_path: str) -> dict:
    bpy = _load_bpy()
    if bpy is None:
        raise BlenderUnavailableError("Blender export unavailable")

    mesh = _load_triangle_mesh(mesh_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with _BLENDER_LOCK:
        _create_blender_scene(bpy, mesh_path, mesh)
        bpy.ops.wm.save_as_mainfile(filepath=str(destination))

    return {
        "format": "blend",
        "size_bytes": os.path.getsize(destination),
    }


def export_fbx_file(mesh_path: str, output_path: str) -> dict:
    bpy = _load_bpy()
    if bpy is None:
        raise FBXExportUnavailableError("FBX export unavailable")

    fbx_export = getattr(getattr(bpy.ops, "export_scene", None), "fbx", None)
    if fbx_export is None:
        raise FBXExportUnavailableError(
            "FBX export unavailable: the bpy FBX exporter is not installed"
        )

    mesh = _load_triangle_mesh(mesh_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with _BLENDER_LOCK:
        _create_blender_scene(bpy, mesh_path, mesh)
        result = fbx_export(filepath=str(destination), use_selection=True)
        if "FINISHED" not in result:
            raise RuntimeError("Blender did not complete the FBX export")

    size_bytes = os.path.getsize(destination)
    if size_bytes == 0:
        raise RuntimeError("Blender produced an empty FBX file")

    return {
        "format": "fbx",
        "size_bytes": size_bytes,
        "faces": int(len(mesh.faces)),
        "verified": True,
    }
