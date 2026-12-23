import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import projects as projects_api
from app.api import health as health_api
from app.database.session import Base, get_db
from app.jobs import queue
from app.main import app
from app.models.entities import (
    AIEvaluationReport,
    ExportJob,
    GeneratedMesh,
    Log,
    PromptEdit,
    Project,
    Recommendation,
    User,
)
from app.services.mesh_client import MeshClient, MeshServiceError


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    user = User(email="review5@example.test", hashed_password="test-hash")
    session.add(user)
    session.flush()
    project = Project(user_id=user.id, title="Review 5 project", status="completed")
    session.add(project)
    session.flush()
    session.add(GeneratedMesh(
        project_id=project.id,
        mesh_type="initial",
        version=1,
        storage_path="projects/1/mesh.obj",
    ))
    session.commit()

    try:
        yield session, project.id
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    session, _ = db_session

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_blender_export_is_relayed_and_tracked(client, db_session, monkeypatch):
    _, project_id = db_session
    calls = []

    class FakeMeshClient:
        async def export_blender(self, mesh_path):
            calls.append(mesh_path)
            return {"export_path": "exports/project.blend"}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/export/blender?project_id={project_id}")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["data"]["format"] == "BLENDER"
    assert body["data"]["status"] == "Completed"
    assert body["data"]["download_url"] == "/mesh-assets/exports/project.blend"
    assert calls == ["projects/1/mesh.obj"]

    export_job = db_session[0].query(ExportJob).one()
    assert export_job.export_format == "BLENDER"
    assert export_job.status == "completed"
    assert export_job.download_url == body["data"]["download_url"]


def test_existing_glb_export_still_uses_mesh_export(client, db_session, monkeypatch):
    _, project_id = db_session
    calls = []

    class FakeMeshClient:
        async def export_mesh(self, mesh_path, export_format):
            calls.append((mesh_path, export_format))
            return {"export_path": "exports/project.glb"}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/export/glb?project_id={project_id}")

    assert response.status_code == 200
    assert response.json()["data"]["format"] == "GLB"
    assert calls == [("projects/1/mesh.obj", "glb")]


@pytest.mark.parametrize("export_format", ["obj", "fbx", "ply", "stl"])
def test_additional_mesh_exports_are_relayed(
    client, db_session, monkeypatch, export_format
):
    _, project_id = db_session
    calls = []

    class FakeMeshClient:
        async def export_mesh(self, mesh_path, requested_format):
            calls.append((mesh_path, requested_format))
            return {"export_path": f"projects/1/mesh.{requested_format}"}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(
        f"/export/{export_format}?project_id={project_id}"
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["data"]["format"] == export_format.upper()
    assert body["data"]["download_url"] == (
        f"/mesh-assets/projects/1/mesh.{export_format}"
    )
    assert calls == [("projects/1/mesh.obj", export_format)]


def test_blender_mesh_failure_marks_export_job_failed(client, db_session, monkeypatch):
    _, project_id = db_session

    class FakeMeshClient:
        async def export_blender(self, mesh_path):
            raise MeshServiceError("Mesh service unavailable")

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/export/blender?project_id={project_id}")

    assert response.status_code == 502
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    export_job = db_session[0].query(ExportJob).one()
    assert export_job.export_format == "BLENDER"
    assert export_job.status == "failed"


def test_blender_unavailable_is_relayed_as_503_and_marks_job_failed(
    client, db_session, monkeypatch
):
    _, project_id = db_session

    class FakeMeshClient:
        async def export_blender(self, mesh_path):
            raise MeshServiceError(
                "Blender export unavailable", status_code=503
            )

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/export/blender?project_id={project_id}")

    assert response.status_code == 503
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    assert body["message"] == "Blender export unavailable"
    assert db_session[0].query(ExportJob).one().status == "failed"


def test_fbx_unavailable_is_relayed_as_503_and_marks_job_failed(
    client, db_session, monkeypatch
):
    _, project_id = db_session

    class FakeMeshClient:
        async def export_mesh(self, mesh_path, export_format):
            raise MeshServiceError("FBX exporter missing", status_code=503)

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/export/fbx?project_id={project_id}")

    assert response.status_code == 503
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    assert body["message"] == "FBX export unavailable"
    assert db_session[0].query(ExportJob).one().status == "failed"


def test_mesh_capabilities_are_exposed_through_backend(client, monkeypatch):
    class FakeMeshClient:
        async def capabilities(self):
            return {"blender_available": False}

    monkeypatch.setattr(health_api, "mesh_client", FakeMeshClient())

    response = client.get("/mesh/capabilities")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "success"
    assert body["data"] == {"blender_available": False}


def test_mesh_capabilities_failure_uses_contract_envelope(client, monkeypatch):
    class FakeMeshClient:
        async def capabilities(self):
            raise MeshServiceError("Cannot reach Mesh service")

    monkeypatch.setattr(health_api, "mesh_client", FakeMeshClient())

    response = client.get("/mesh/capabilities")

    assert response.status_code == 502
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"


def test_printability_report_is_relayed_and_reference_persisted(client, db_session, monkeypatch):
    _, project_id = db_session
    calls = []

    class FakeMeshClient:
        async def prepare_for_printing(self, mesh_path):
            calls.append(mesh_path)
            return {"report_reference": "reports/printability/1.json", "printable": True}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/projects/{project_id}/printing")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["data"]["report_reference"] == "reports/printability/1.json"
    assert calls == ["projects/1/mesh.obj"]

    log_entry = db_session[0].query(Log).one()
    assert log_entry.source == "MESH"
    assert log_entry.context_data["report_reference"] == "reports/printability/1.json"
    assert log_entry.context_data["project_id"] == project_id


def test_printing_rejects_missing_report_reference_in_contract_envelope(
    client, db_session, monkeypatch
):
    _, project_id = db_session

    class FakeMeshClient:
        async def prepare_for_printing(self, mesh_path):
            return {"printable": True}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/projects/{project_id}/printing")

    assert response.status_code == 502
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    assert "report_reference" in body["message"]
    assert db_session[0].query(Log).count() == 0


def test_ar_preparation_is_relayed_and_reference_persisted(
    client, db_session, monkeypatch
):
    _, project_id = db_session
    calls = []

    class FakeMeshClient:
        async def prepare_for_ar(self, mesh_path):
            calls.append(mesh_path)
            return {
                "glb_path": "projects/1/mesh_ar.glb",
                "verified": True,
                "usdz": {
                    "available": False,
                    "reason": "USDZ tooling is not installed",
                },
            }

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/projects/{project_id}/ar")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["data"]["glb_path"] == "projects/1/mesh_ar.glb"
    assert body["data"]["download_url"] == "/mesh-assets/projects/1/mesh_ar.glb"
    assert body["data"]["report"]["usdz"]["available"] is False
    assert calls == ["projects/1/mesh.obj"]

    log_entry = db_session[0].query(Log).one()
    assert log_entry.source == "MESH"
    assert log_entry.context_data["glb_path"] == "projects/1/mesh_ar.glb"


def test_ar_rejects_missing_glb_reference_in_contract_envelope(
    client, db_session, monkeypatch
):
    _, project_id = db_session

    class FakeMeshClient:
        async def prepare_for_ar(self, mesh_path):
            return {"verified": True}

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post(f"/projects/{project_id}/ar")

    assert response.status_code == 502
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    assert "glb_path" in body["message"]
    assert db_session[0].query(Log).count() == 0


def test_mesh_client_uses_review5_mesh_endpoints(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")
    calls = []

    async def fake_post(endpoint, payload):
        calls.append((endpoint, payload))
        return {"ok": True}

    monkeypatch.setattr(client, "_post", fake_post)

    assert asyncio.run(client.export_blender("projects/1/mesh.obj")) == {"ok": True}
    assert asyncio.run(client.prepare_for_printing("projects/1/mesh.obj")) == {"ok": True}
    assert asyncio.run(client.prepare_for_ar("projects/1/mesh.obj")) == {"ok": True}
    assert calls == [
        ("/blender", {"mesh_path": "projects/1/mesh.obj"}),
        ("/printing", {"mesh_path": "projects/1/mesh.obj"}),
        ("/ar", {"mesh_path": "projects/1/mesh.obj"}),
    ]


def test_mesh_client_reads_blender_capability(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")
    expected = {"blender_available": False}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "success", "data": expected}

    class FakeAsyncClient:
        def __init__(self, timeout):
            assert timeout == 5

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url):
            assert url == "http://mesh.test/capabilities"
            return FakeResponse()

    # Stub the httpx client at the service boundary without making a network call.
    monkeypatch.setattr(
        "app.services.mesh_client.httpx.AsyncClient", FakeAsyncClient
    )

    assert asyncio.run(client.capabilities()) == expected


def test_mesh_client_includes_texture_report_before_repair_and_optimization(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")
    calls = []

    async def fake_post(endpoint, payload):
        calls.append(endpoint)
        return {
            "/analyze": {"mesh": {}},
            "/textures": {"is_textured": True},
            "/evaluate": {"defect_report": {"summary": {"found": []}}, "scores": {}},
            "/optimize": {"optimized_mesh_path": "projects/1/mesh_optimized.ply"},
        }[endpoint]

    monkeypatch.setattr(client, "_post", fake_post)
    result = asyncio.run(client.evaluate_repair_optimize("projects/1/mesh.obj"))

    assert result["texture_report"] == {"is_textured": True}
    assert result["optimization_stats"]["texture_handling"]["preserved"] is False
    assert result["optimization_stats"]["texture_handling"]["source_has_texture"] is True
    assert calls == ["/analyze", "/textures", "/evaluate", "/optimize", "/analyze"]


def test_mesh_client_requests_material_recommendations(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")
    calls = []
    expected = [
        {
            "object_category": "chair",
            "rank": 1,
            "material": "Wood",
            "finish": "Satin",
            "reason": "grain",
            "properties": {},
            "used_default": False,
        },
        {
            "object_category": "chair",
            "rank": 2,
            "material": "Metal",
            "finish": "Brushed",
            "reason": "durable",
            "properties": {},
            "used_default": False,
        },
    ]

    async def fake_post_list(endpoint, payload):
        calls.append((endpoint, payload))
        return expected

    monkeypatch.setattr(client, "_post_list", fake_post_list)

    assert asyncio.run(client.recommend_materials("chair")) == expected
    assert calls == [("/materials", {"object_category": "chair"})]


def test_mesh_client_rejects_malformed_material_recommendations(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")

    async def fake_post_list(endpoint, payload):
        return [{"material": "Wood"}]

    monkeypatch.setattr(client, "_post_list", fake_post_list)

    with pytest.raises(MeshServiceError, match="invalid recommendations"):
        asyncio.run(client.recommend_materials("chair"))


def test_mesh_client_relays_prompt_edit(monkeypatch):
    client = MeshClient(base_url="http://mesh.test")
    calls = []
    expected = {
        "edited_mesh_path": "projects/1/mesh_edited.glb",
        "summary": "Applied a metallic PBR finish.",
    }

    async def fake_post(endpoint, payload):
        calls.append((endpoint, payload))
        return expected

    monkeypatch.setattr(client, "_post", fake_post)

    assert asyncio.run(
        client.prompt_edit("projects/1/mesh.obj", "make metallic")
    ) == expected
    assert calls == [(
        "/prompt-edit",
        {"mesh_path": "projects/1/mesh.obj", "prompt": "make metallic"},
    )]


def test_prompt_edit_maps_mesh_id_and_persists_result(
    client, db_session, monkeypatch
):
    session, project_id = db_session
    source_mesh = session.query(GeneratedMesh).filter_by(
        project_id=project_id
    ).one()
    calls = []

    class FakeMeshClient:
        async def prompt_edit(self, mesh_path, prompt):
            calls.append((mesh_path, prompt))
            return {
                "edited_mesh_path": "projects/1/mesh_edited.glb",
                "summary": "Applied a metallic PBR finish.",
                "faces": {"before": 100, "after": 100},
                "vertices": 52,
            }

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post("/prompt-edit", json={
        "mesh_id": source_mesh.id,
        "prompt": "make metallic",
    })

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["data"]["source_mesh_id"] == source_mesh.id
    assert body["data"]["edited_mesh_path"] == "projects/1/mesh_edited.glb"
    assert body["data"]["summary"] == "Applied a metallic PBR finish."
    assert body["data"]["status"] == "completed"
    assert calls == [("projects/1/mesh.obj", "make metallic")]

    edit_record = session.query(PromptEdit).one()
    assert edit_record.edit_status == "completed"
    assert edit_record.result_mesh_path == "projects/1/mesh_edited.glb"
    edited_mesh = session.query(GeneratedMesh).filter_by(
        mesh_type="edited"
    ).one()
    assert edited_mesh.version == 2
    assert edited_mesh.storage_path == "projects/1/mesh_edited.glb"
    assert body["data"]["mesh_id"] == edited_mesh.id


def test_prompt_edit_keeps_project_id_compatibility(client, db_session, monkeypatch):
    session, project_id = db_session
    source_mesh = session.query(GeneratedMesh).filter_by(
        project_id=project_id
    ).one()
    calls = []

    class FakeMeshClient:
        async def prompt_edit(self, mesh_path, prompt):
            calls.append((mesh_path, prompt))
            return {
                "edited_mesh_path": "projects/1/mesh_edited.glb",
                "summary": "Applied Taubin smoothing.",
                "faces": {"before": 100, "after": 100},
            }

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post("/prompt-edit", json={
        "project_id": project_id,
        "prompt": "increase smoothness",
    })

    assert response.status_code == 200
    assert response.json()["data"]["source_mesh_id"] == source_mesh.id
    assert calls == [("projects/1/mesh.obj", "increase smoothness")]


def test_prompt_edit_maps_mesh_client_status_and_marks_failure(
    client, db_session, monkeypatch
):
    session, project_id = db_session
    source_mesh = session.query(GeneratedMesh).filter_by(
        project_id=project_id
    ).one()

    class FakeMeshClient:
        async def prompt_edit(self, mesh_path, prompt):
            raise MeshServiceError("Unsupported prompt", status_code=400)

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.post("/prompt-edit", json={
        "mesh_id": source_mesh.id,
        "prompt": "make it blue",
    })

    assert response.status_code == 400
    assert response.json()["status"] == "error"
    assert session.query(PromptEdit).one().edit_status == "failed"


def test_prompt_edit_requires_exactly_one_mesh_or_project_id(client):
    response = client.post("/prompt-edit", json={"prompt": "make metallic"})

    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"


def test_project_recommendations_use_mesh_category_recommendations(
    client, db_session, monkeypatch
):
    session, project_id = db_session
    session.add(AIEvaluationReport(project_id=project_id, classification="chair"))
    session.add(Recommendation(
        project_id=project_id,
        category="texture",
        suggestion_text="Retain the source texture detail.",
    ))
    session.commit()
    calls = []

    class FakeMeshClient:
        async def recommend_materials(self, object_category):
            calls.append(object_category)
            return [
                {
                    "object_category": object_category,
                    "rank": rank,
                    "material": material,
                    "finish": "Matte",
                    "reason": "suitable",
                    "properties": {"roughness": 0.5},
                    "used_default": False,
                }
                for rank, material in enumerate(("Wood", "Metal", "Fabric"), start=1)
            ]

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.get(f"/recommendations/{project_id}")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    material_recs = [item for item in body["data"] if item["category"] == "material"]
    assert [item["material"] for item in material_recs] == ["Wood", "Metal", "Fabric"]
    assert all(item["object_category"] == "chair" for item in material_recs)
    assert any(item["suggestion"] == "Retain the source texture detail."
               for item in body["data"])
    assert calls == ["chair"]
    assert session.query(Recommendation).filter_by(
        project_id=project_id, category="material"
    ).count() == 3

    client.get(f"/recommendations/{project_id}")
    assert calls == ["chair"]
    assert session.query(Recommendation).filter_by(
        project_id=project_id, category="material"
    ).count() == 3


def test_project_recommendations_surface_mesh_service_failure(
    client, db_session, monkeypatch
):
    _, project_id = db_session

    class FakeMeshClient:
        async def recommend_materials(self, object_category):
            raise MeshServiceError("Mesh service unavailable")

    monkeypatch.setattr(projects_api, "mesh_client", FakeMeshClient())

    response = client.get(f"/recommendations/{project_id}")

    assert response.status_code == 502
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
    assert "Mesh service unavailable" in body["message"]


def test_project_recommendations_return_not_found_envelope(client):
    response = client.get("/recommendations/999")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"


def test_job_status_exposes_progress_estimate_and_logs(client):
    job_id = queue.create_job("image_reconstruction")
    job = queue._JOB_REGISTRY[job_id]
    job["created_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=10)
    ).isoformat()
    queue._update_job_progress(
        job_id,
        "AI reconstruction",
        10,
        "AI reconstruction started",
        status="Running",
    )
    job["started_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=10)
    ).isoformat()
    queue._update_job_progress(
        job_id,
        "Mesh evaluation",
        50,
        "Mesh evaluation started",
    )

    try:
        response = client.get(f"/jobs/{job_id}")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["current_stage"] == "Mesh evaluation"
        assert data["percentage"] == 50
        assert data["estimated_time_remaining_seconds"] >= 1
        assert data["logs"][-1]["message"] == "Mesh evaluation started"
    finally:
        queue._JOB_REGISTRY.pop(job_id, None)


def test_not_found_error_uses_contract_envelope(client):
    response = client.post("/projects/999/printing")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"


def test_validation_error_uses_contract_envelope(client):
    response = client.post("/export/blender")

    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"status", "message", "data", "error", "timestamp"}
    assert body["status"] == "error"
