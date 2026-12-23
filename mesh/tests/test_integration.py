import shutil
import tempfile

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient

from mesh.api.main import app
from mesh.api import routes_blender
from mesh.exports import blender_exporter
from mesh.tests.make_textured_mesh import generate_textured_mesh
from mesh.materials.recommendations import (
    MATERIAL_LIBRARY,
    MATERIAL_RECOMMENDATIONS,
    get_material_recommendations,
)
from mesh.utils.storage import STORAGE_ROOT

client = TestClient(app)
ENVELOPE_KEYS = {"status", "message", "data", "error", "timestamp"}


def call(endpoint: str, body: dict):
    """POST like Backend would, and enforce the Contract section 2 envelope."""
    r = client.post(endpoint, json=body)
    j = r.json()
    assert set(j.keys()) == ENVELOPE_KEYS, f"{endpoint}: envelope deviates: {sorted(j)}"
    return r.status_code, j


@pytest.fixture(scope="module")
def source():
    if not (STORAGE_ROOT / "broken_knot.ply").exists():
        pytest.skip("Run: python -m mesh.tests.make_broken_mesh")
    return "broken_knot.ply"


@pytest.fixture
def textured_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="texture-test-", dir=STORAGE_ROOT)
    try:
        mesh_path = generate_textured_mesh(asset_dir)
        yield mesh_path.relative_to(STORAGE_ROOT).as_posix(), asset_dir
    finally:
        shutil.rmtree(asset_dir)


@pytest.fixture
def prompt_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="prompt-edit-test-", dir=STORAGE_ROOT)
    try:
        source_path = STORAGE_ROOT / asset_dir / "prompt_source.ply"
        trimesh.creation.icosphere(subdivisions=2).export(source_path)
        yield source_path.relative_to(STORAGE_ROOT).as_posix(), asset_dir
    finally:
        shutil.rmtree(asset_dir)


@pytest.fixture
def export_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="export-test-", dir=STORAGE_ROOT)
    try:
        source_path = STORAGE_ROOT / asset_dir / "export_source.glb"
        trimesh.creation.icosphere(subdivisions=1).export(source_path)
        yield source_path.relative_to(STORAGE_ROOT).as_posix()
    finally:
        shutil.rmtree(asset_dir)


@pytest.fixture
def ar_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="ar-test-", dir=STORAGE_ROOT)
    try:
        source_path = STORAGE_ROOT / asset_dir / "ar_source.ply"
        trimesh.creation.icosphere(subdivisions=3, radius=1.0).export(source_path)
        yield source_path.relative_to(STORAGE_ROOT).as_posix(), asset_dir
    finally:
        shutil.rmtree(asset_dir)


@pytest.fixture
def printing_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="printing-test-", dir=STORAGE_ROOT)
    try:
        sphere = trimesh.creation.icosphere(subdivisions=2, radius=2.0)
        source_path = STORAGE_ROOT / asset_dir / "printing_sphere.ply"
        sphere.export(source_path)
        yield source_path.relative_to(STORAGE_ROOT).as_posix(), asset_dir
    finally:
        shutil.rmtree(asset_dir)


@pytest.fixture
def thin_printing_source():
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    asset_dir = tempfile.mkdtemp(prefix="thin-printing-test-", dir=STORAGE_ROOT)
    try:
        sphere = trimesh.creation.icosphere(subdivisions=2, radius=2.0)
        sphere.apply_scale((1.0, 1.0, 0.1))
        source_path = STORAGE_ROOT / asset_dir / "thin_sphere.ply"
        sphere.export(source_path)
        yield source_path.relative_to(STORAGE_ROOT).as_posix(), asset_dir
    finally:
        shutil.rmtree(asset_dir)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert set(r.json().keys()) == ENVELOPE_KEYS


def test_printing_returns_printability_report_and_stl(printing_source):
    mesh_path, _ = printing_source

    code, body = call("/printing", {"mesh_path": mesh_path})

    assert code == 200 and body["status"] == "success"
    data = body["data"]
    assert data["printable"] is True
    assert data["checks"]["watertight"] is True
    assert data["checks"]["manifold"] is True
    assert data["checks"]["normals_consistent"] is True
    assert data["checks"]["normals_outward"] is True
    assert data["checks"]["wall_thickness"] is True
    assert data["wall_thickness"]["measured"] is True
    assert data["wall_thickness"]["minimum_mm"] >= 1.0
    assert data["printable_stl_path"].endswith("_printable.stl")
    assert data["report_reference"].endswith("_printability_report.json")
    assert (STORAGE_ROOT / data["printable_stl_path"]).is_file()
    assert (STORAGE_ROOT / data["report_reference"]).is_file()


def test_printing_marks_thin_mesh_non_printable(thin_printing_source):
    mesh_path, _ = thin_printing_source

    code, body = call("/printing", {"mesh_path": mesh_path})

    assert code == 200 and body["status"] == "success"
    data = body["data"]
    assert data["printable"] is False
    assert data["checks"]["wall_thickness"] is False
    assert data["wall_thickness"]["measured"] is True
    assert data["wall_thickness"]["minimum_mm"] < 1.0
    assert (STORAGE_ROOT / data["printable_stl_path"]).is_file()


def test_printing_missing_file_and_bad_body_use_error_envelope():
    code, body = call("/printing", {"mesh_path": "does_not_exist.ply"})
    assert code == 404 and body["status"] == "error" and body["data"] == {}

    code, body = call("/printing", {})
    assert code == 422 and body["status"] == "error" and body["data"] == {}


def test_ar_preparation_generates_verified_glb(ar_source):
    mesh_path, _ = ar_source

    code, body = call("/ar", {"mesh_path": mesh_path})

    assert code == 200 and body["status"] == "success"
    data = body["data"]
    assert data["format"] == "glb"
    assert data["verified"] is True
    assert data["glb_path"].endswith("_ar.glb")
    assert data["size_bytes"] > 0
    assert data["faces"] > 0
    assert data["usdz"]["available"] is False
    glb_path = STORAGE_ROOT / data["glb_path"]
    assert glb_path.is_file()
    assert len(trimesh.load(glb_path, force="mesh").faces) == data["faces"]


def test_ar_missing_file_and_bad_body_use_error_envelope():
    code, body = call("/ar", {"mesh_path": "does_not_exist.ply"})
    assert code == 404 and body["status"] == "error" and body["data"] == {}

    code, body = call("/ar", {})
    assert code == 422 and body["status"] == "error" and body["data"] == {}


def test_capabilities_reports_blender_availability():
    response = client.get("/capabilities")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == ENVELOPE_KEYS
    assert body["status"] == "success"
    assert isinstance(body["data"]["blender_available"], bool)
    assert body["data"]["usdz_available"] is False


def test_blender_export_unavailable_returns_503_envelope(
    prompt_source, monkeypatch
):
    mesh_path, _ = prompt_source
    monkeypatch.setattr(routes_blender, "blender_available", lambda: False)

    code, body = call("/blender", {"mesh_path": mesh_path})

    assert code == 503
    assert body["status"] == "error"
    assert body["message"] == "Blender export unavailable"
    assert body["data"] == {}


def test_blender_export_rejects_missing_file_and_invalid_request():
    code, body = call("/blender", {"mesh_path": "does_not_exist.ply"})
    assert code == 404 and body["status"] == "error" and body["data"] == {}

    code, body = call("/blender", {})
    assert code == 422 and body["status"] == "error" and body["data"] == {}


def test_blender_export_creates_project_when_bpy_is_installed(prompt_source):
    pytest.importorskip("bpy")
    mesh_path, _ = prompt_source

    code, body = call("/blender", {"mesh_path": mesh_path})

    assert code == 200 and body["status"] == "success"
    export_path = body["data"]["export_path"]
    assert export_path.endswith("_blender.blend")
    assert (STORAGE_ROOT / export_path).is_file()
    assert body["data"]["format"] == "blend"
    assert body["data"]["size_bytes"] > 0


def test_core_happy_path(source):
    # 1. Evaluate the raw mesh: defects must be found
    code, j = call("/evaluate", {"mesh_path": source})
    assert code == 200 and j["status"] == "success"
    assert j["data"]["defect_report"]["summary"]["defect_types_found"] > 0
    print("\n[evaluate raw] scores:", j["data"]["scores"])

    # 2. Repair
    code, j = call("/repair", {"mesh_path": source})
    assert code == 200 and j["status"] == "success"
    assert j["data"]["unresolved"] == []
    repaired = j["data"]["repaired_mesh_path"]
    print("[repair] ->", repaired)

    # 3. Re-evaluate the repaired mesh: must be clean
    code, j = call("/evaluate", {"mesh_path": repaired})
    assert j["data"]["defect_report"]["summary"]["defect_types_found"] == 0
    assert j["data"]["signals"]["watertight"] is True
    print("[evaluate repaired] scores:", j["data"]["scores"])

    # 4. Optimize (target below 2,874 faces so decimation actually runs)
    code, j = call("/optimize", {"mesh_path": repaired, "target_faces": 1500})
    assert code == 200 and j["status"] == "success"
    assert j["data"]["faces"]["after"] < j["data"]["faces"]["before"]
    optimized = j["data"]["optimized_mesh_path"]
    print("[optimize] faces:", j["data"]["faces"], "deviation:", j["data"]["deviation"])

    # 5. Export GLB
    code, j = call("/export", {"mesh_path": optimized, "format": "glb"})
    assert code == 200 and j["data"]["verified"] is True
    assert (STORAGE_ROOT / j["data"]["export_path"]).is_file()
    print("[export]", j["data"])


@pytest.mark.parametrize(
    "endpoint",
    ["/analyze", "/evaluate", "/repair", "/optimize", "/export", "/textures"],
)
def test_missing_file_returns_error_envelope(endpoint):
    code, j = call(endpoint, {"mesh_path": "does_not_exist.ply"})
    assert code == 404 and j["status"] == "error" and j["data"] == {}


def test_path_traversal_blocked():
    for endpoint in ("/analyze", "/textures", "/blender", "/export", "/printing", "/ar"):
        code, j = call(endpoint, {"mesh_path": "../README.obj"})
        assert code == 400 and j["status"] == "error"


def test_bad_body_returns_error_envelope():
    code, j = call("/textures", {})
    assert code == 422 and j["status"] == "error"


def test_unsupported_export_format():
    code, j = call("/export", {"mesh_path": "knot.ply", "format": "dae"})
    assert code == 400 and j["status"] == "error"


@pytest.mark.parametrize("fmt", ["obj", "PLY", "stl"])
def test_export_obj_ply_and_stl_round_trip(export_source, fmt):
    source_path = STORAGE_ROOT / export_source
    expected_faces = len(trimesh.load(source_path, force="mesh").faces)

    code, body = call(
        "/export", {"mesh_path": export_source, "format": fmt}
    )

    assert code == 200 and body["status"] == "success"
    data = body["data"]
    assert data["format"] == fmt.lower()
    assert data["verified"] is True
    assert data["faces"] == expected_faces
    exported_path = STORAGE_ROOT / data["export_path"]
    assert exported_path.is_file() and exported_path.stat().st_size > 0
    exported_mesh = trimesh.load(exported_path, force="mesh")
    assert len(exported_mesh.faces) == expected_faces


def test_fbx_export_returns_503_without_optional_bpy(export_source, monkeypatch):
    monkeypatch.setattr(blender_exporter, "_load_bpy", lambda: None)

    code, body = call(
        "/export", {"mesh_path": export_source, "format": "fbx"}
    )

    assert code == 503
    assert body["status"] == "error"
    assert body["message"] == "FBX export unavailable"
    assert body["data"] == {}


def test_fbx_export_creates_file_when_optional_operator_is_available(
    export_source,
):
    bpy = pytest.importorskip("bpy")
    fbx_export = getattr(getattr(bpy.ops, "export_scene", None), "fbx", None)
    if fbx_export is None:
        pytest.skip("The installed bpy package has no FBX export operator")

    code, body = call(
        "/export", {"mesh_path": export_source, "format": "fbx"}
    )

    assert code == 200 and body["status"] == "success"
    assert body["data"]["verified"] is True
    assert body["data"]["export_path"].endswith(".fbx")
    assert (STORAGE_ROOT / body["data"]["export_path"]).is_file()


def test_textures_report_uv_and_resolution_with_contract_envelope(textured_source):
    mesh_path, _ = textured_source
    code, j = call("/textures", {"mesh_path": mesh_path})

    assert code == 200 and j["status"] == "success"
    data = j["data"]
    assert data["is_textured"] is True
    assert data["validation"]["status"] == "valid"
    assert data["uv_mapping"]["present"] is True
    assert data["uv_mapping"]["faces_with_complete_uvs"] == 2
    assert data["textures"][1]["width"] == 64
    assert data["textures"][1]["height"] == 32
    assert data["resolution_summary"]["low"] == 1
    assert data["cleanup"]["actions_taken"] == []


def test_textures_report_missing_maps_uv_errors_and_cleanup_candidates(textured_source):
    _, asset_dir = textured_source
    mesh_path = generate_textured_mesh(
        asset_dir,
        missing_texture=True,
        incomplete_uv=True,
        add_orphan_image=True,
    )
    relative_path = mesh_path.relative_to(STORAGE_ROOT).as_posix()

    code, j = call("/textures", {"mesh_path": relative_path})

    assert code == 200 and j["status"] == "success"
    data = j["data"]
    assert data["validation"]["status"] == "invalid"
    assert "missing_texture" in data["validation"]["errors"]
    assert "incomplete_uv_mapping" in data["validation"]["errors"]
    assert data["cleanup"]["mode"] == "report_only"
    assert data["cleanup"]["actions_taken"] == []
    assert any(path.endswith("orphan.png") for path in data["cleanup"]["unreferenced_images"])
    assert (STORAGE_ROOT / data["cleanup"]["unreferenced_images"][0]).is_file()


def test_textures_report_corrupt_image(textured_source):
    mesh_path, asset_dir = textured_source
    (STORAGE_ROOT / asset_dir / "texture.png").write_bytes(b"not an image")

    code, j = call("/textures", {"mesh_path": mesh_path})

    assert code == 200 and j["status"] == "success"
    assert j["data"]["validation"]["status"] == "invalid"
    assert j["data"]["textures"][1]["issues"] == ["invalid_image"]


def test_textures_analyze_embedded_glb_material(textured_source):
    mesh_path, asset_dir = textured_source
    glb_path = STORAGE_ROOT / asset_dir / "sample.glb"
    scene = trimesh.load(STORAGE_ROOT / mesh_path, force="scene", process=False)
    scene.export(glb_path)

    code, j = call("/textures", {"mesh_path": glb_path.relative_to(STORAGE_ROOT).as_posix()})

    assert code == 200 and j["status"] == "success"
    data = j["data"]
    assert data["is_textured"] is True
    assert data["uv_mapping"]["faces_with_complete_uvs"] == 2
    assert any(texture["map_type"] == "baseColorTexture" for texture in data["textures"])


def test_textures_reject_unsupported_mesh_format():
    code, j = call("/textures", {"mesh_path": "sample.txt"})
    assert code == 400 and j["status"] == "error" and j["data"] == {}


def test_optimize_reports_texture_loss_for_ply_output(textured_source):
    mesh_path, _ = textured_source
    code, j = call("/optimize", {"mesh_path": mesh_path, "target_faces": 1})

    assert code == 200 and j["status"] == "success"
    assert j["data"]["optimized_mesh_path"].endswith("_optimized.ply")
    assert j["data"]["texture_handling"]["source_has_uvs"] is True
    assert j["data"]["texture_handling"]["preserved"] is False
    assert "PLY" in j["data"]["texture_handling"]["reason"]


@pytest.mark.parametrize(
    "category",
    [
        "chair",
        "laptop",
        "phone",
        "water bottle",
        "table",
        "keyboard",
        "mouse",
        "cat",
        "backpack",
        "book",
        "object",
    ],
)
def test_material_recommendations_by_category(category):
    code, j = call("/materials", {"object_category": category.upper()})

    assert code == 200 and j["status"] == "success"
    data = j["data"]
    assert isinstance(data, list) and len(data) == 3
    assert {item["object_category"] for item in data} == {category}
    assert [item["rank"] for item in data] == [1, 2, 3]
    assert all(item["material"] and item["finish"] and item["reason"]
               and item["properties"] and not item["used_default"]
               for item in data)


def test_material_recommendations_use_default_for_unknown_category():
    code, j = call("/materials", {"object_category": "spaceship"})
    assert code == 200 and j["status"] == "success"
    assert [item["material"] for item in j["data"]] == ["Wood", "Metal", "Plastic"]
    assert {item["object_category"] for item in j["data"]} == {"spaceship"}
    assert all(item["used_default"] for item in j["data"])


@pytest.mark.parametrize("body", [{}, {"object_category": "   "}])
def test_material_recommendations_reject_invalid_body(body):
    code, j = call("/materials", body)
    assert code == 422 and j["status"] == "error" and j["data"] == {}


def test_data_driven_material_library_covers_all_recommendation_entries():
    recommended_materials = {
        recommendation["material"]
        for category in MATERIAL_RECOMMENDATIONS
        for recommendation in get_material_recommendations(category)
    }

    assert set(MATERIAL_LIBRARY) == {
        "Wood",
        "Plastic",
        "Metal",
        "Glass",
        "Marble",
        "Stone",
        "Fabric",
        "Leather",
        "Carbon Fiber",
        "Concrete",
    }
    assert recommended_materials == set(MATERIAL_LIBRARY)
    assert all(
        0 <= properties["metallic"] <= 1
        and 0 <= properties["roughness"] <= 1
        and 0 <= properties["transmission"] <= 1
        for properties in MATERIAL_LIBRARY.values()
    )


def test_prompt_edit_applies_metallic_finish_and_returns_reference(prompt_source):
    mesh_path, _ = prompt_source
    code, j = call("/prompt-edit", {
        "mesh_path": mesh_path,
        "prompt": "make metallic",
    })

    assert code == 200 and j["status"] == "success"
    edited_path = j["data"]["edited_mesh_path"]
    assert edited_path.endswith("_edited.glb")
    assert (STORAGE_ROOT / edited_path).is_file()
    edited_mesh = trimesh.load(STORAGE_ROOT / edited_path, force="mesh")
    assert edited_mesh.visual.material.metallicFactor == 1.0
    assert "metallic PBR finish" in j["data"]["summary"]


def test_prompt_edit_reduces_polygons(prompt_source):
    mesh_path, _ = prompt_source
    code, j = call("/prompt-edit", {
        "mesh_path": mesh_path,
        "prompt": "reduce polygons",
    })

    assert code == 200 and j["status"] == "success"
    assert j["data"]["faces"]["after"] < j["data"]["faces"]["before"]
    edited_mesh = trimesh.load(
        STORAGE_ROOT / j["data"]["edited_mesh_path"], force="mesh"
    )
    assert len(edited_mesh.faces) == j["data"]["faces"]["after"]


def test_prompt_edit_increases_smoothness(prompt_source):
    mesh_path, _ = prompt_source
    code, j = call("/prompt-edit", {
        "mesh_path": mesh_path,
        "prompt": "increase smoothness",
    })

    assert code == 200 and j["status"] == "success"
    assert "increase_smoothness" in j["data"]["actions"]
    assert j["data"]["faces"]["after"] == j["data"]["faces"]["before"]
    assert "Taubin smoothing" in j["data"]["summary"]
    original = trimesh.load(STORAGE_ROOT / mesh_path, force="mesh")
    smoothed = trimesh.load(
        STORAGE_ROOT / j["data"]["edited_mesh_path"], force="mesh"
    )
    assert np.max(np.linalg.norm(smoothed.vertices - original.vertices, axis=1)) > 0


def test_prompt_edit_supports_wood_texture_panel(prompt_source):
    mesh_path, _ = prompt_source
    code, j = call("/prompt-edit", {
        "mesh_path": mesh_path,
        "prompt": "Wood texture",
    })

    assert code == 200 and j["status"] == "success"
    edited_mesh = trimesh.load(
        STORAGE_ROOT / j["data"]["edited_mesh_path"], force="mesh"
    )
    assert edited_mesh.visual.material.name == "Wood"
    assert "no external image texture was generated" in j["data"]["summary"]


def test_prompt_edit_rejects_unsupported_prompt(prompt_source):
    mesh_path, _ = prompt_source
    code, j = call("/prompt-edit", {
        "mesh_path": mesh_path,
        "prompt": "make it blue",
    })
    assert code == 400 and j["status"] == "error" and j["data"] == {}


def test_prompt_edit_missing_file_uses_error_envelope():
    code, j = call("/prompt-edit", {
        "mesh_path": "does_not_exist.ply",
        "prompt": "make metallic",
    })
    assert code == 404 and j["status"] == "error" and j["data"] == {}


def test_prompt_edit_rejects_bad_body_and_path_traversal():
    code, j = call("/prompt-edit", {})
    assert code == 422 and j["status"] == "error" and j["data"] == {}

    code, j = call("/prompt-edit", {
        "mesh_path": "../README.ply",
        "prompt": "make metallic",
    })
    assert code == 400 and j["status"] == "error" and j["data"] == {}