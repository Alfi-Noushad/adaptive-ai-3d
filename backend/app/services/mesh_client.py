import os
from typing import Any

import httpx


MESH_SERVICE_URL = os.getenv("MESH_SERVICE_URL", "http://127.0.0.1:8002")


class MeshServiceError(RuntimeError):
    """Raised when the Mesh layer cannot process a backend-supplied mesh."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class MeshClient:
    def __init__(self, base_url: str = MESH_SERVICE_URL, timeout: float = 600.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _post_data(self, endpoint: str, payload: dict[str, Any]) -> Any:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{self.base_url}{endpoint}", json=payload)
                response.raise_for_status()
                envelope = response.json()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:500]
            raise MeshServiceError(
                f"Mesh service {endpoint} returned HTTP {exc.response.status_code}: {body}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise MeshServiceError(
                f"Cannot reach Mesh service at {self.base_url}: {exc}"
            ) from exc

        if not isinstance(envelope, dict):
            raise MeshServiceError(f"Mesh service {endpoint} returned an invalid envelope")
        if envelope.get("status") != "success":
            raise MeshServiceError(
                envelope.get("message") or f"Mesh service {endpoint} failed"
            )
        data = envelope.get("data")
        if not isinstance(data, (dict, list)):
            raise MeshServiceError(f"Mesh service {endpoint} returned invalid data")
        return data

    async def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = await self._post_data(endpoint, payload)
        if not isinstance(data, dict):
            raise MeshServiceError(f"Mesh service {endpoint} returned invalid data")
        return data

    async def _post_list(self, endpoint: str, payload: dict[str, Any]) -> list[Any]:
        data = await self._post_data(endpoint, payload)
        if not isinstance(data, list):
            raise MeshServiceError(f"Mesh service {endpoint} returned invalid data")
        return data

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/health")
                response.raise_for_status()
                envelope = response.json()
        except httpx.HTTPError as exc:
            raise MeshServiceError(f"Cannot reach Mesh service at {self.base_url}: {exc}") from exc
        if envelope.get("status") != "success":
            raise MeshServiceError(envelope.get("message") or "Mesh service health check failed")
        return envelope.get("data", {})

    async def capabilities(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/capabilities")
                response.raise_for_status()
                envelope = response.json()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:500]
            raise MeshServiceError(
                f"Mesh service /capabilities returned HTTP "
                f"{exc.response.status_code}: {body}",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise MeshServiceError(
                f"Cannot reach Mesh service at {self.base_url}: {exc}"
            ) from exc

        if not isinstance(envelope, dict) or envelope.get("status") != "success":
            raise MeshServiceError(
                "Mesh service /capabilities returned an invalid envelope"
            )
        data = envelope.get("data")
        if not isinstance(data, dict) or not isinstance(
            data.get("blender_available"), bool
        ):
            raise MeshServiceError(
                "Mesh service /capabilities returned invalid data"
            )
        return data

    async def evaluate_repair_optimize(self, mesh_path: str) -> dict[str, Any]:
        """Send a shared-storage mesh reference through Mesh evaluation and healing."""
        current_path = mesh_path
        initial_analysis = await self._post("/analyze", {"mesh_path": mesh_path})
        texture_report = await self._post("/textures", {"mesh_path": mesh_path})
        evaluation = await self._post("/evaluate", {"mesh_path": current_path})
        defect_report = evaluation.get("defect_report", {})
        found_defects = defect_report.get("summary", {}).get("found", [])

        repair_result: dict[str, Any] = {}
        if found_defects:
            repair_result = await self._post("/repair", {"mesh_path": current_path})
            current_path = repair_result.get("repaired_mesh_path", current_path)

        optimization = await self._post("/optimize", {"mesh_path": current_path})
        optimized_path = optimization.get("optimized_mesh_path", current_path)
        optimized_analysis = await self._post("/analyze", {"mesh_path": optimized_path})
        topology_score = evaluation.get("scores", {}).get("topology")
        uv_mapping = texture_report.get("uv_mapping")
        source_uvs = (
            isinstance(uv_mapping, dict) and bool(uv_mapping.get("present"))
        )
        source_has_texture = bool(texture_report.get("is_textured"))
        if source_uvs or source_has_texture:
            optimization["texture_handling"] = {
                "source_has_uvs": bool(source_uvs),
                "source_has_texture": bool(source_has_texture),
                "preserved": False,
                "reason": (
                    "The Mesh pipeline repairs and optimizes to PLY, which cannot "
                    "retain UV coordinates or image-based materials."
                ),
            }

        return {
            "source_mesh_path": mesh_path,
            "repaired_mesh_path": current_path if repair_result else None,
            "optimized_mesh_path": optimized_path,
            "initial_analysis": initial_analysis,
            "texture_report": texture_report,
            "optimized_analysis": optimized_analysis,
            "topology_grade": self._grade(topology_score),
            "quality_scores": evaluation.get("scores", {}),
            "defect_list": found_defects,
            "defect_report": defect_report,
            "repair_actions_taken": repair_result.get("actions", []),
            "optimization_stats": optimization,
        }

    @staticmethod
    def _grade(score: Any) -> str | None:
        if not isinstance(score, (int, float)):
            return None
        if score >= 0.95:
            return "A"
        if score >= 0.85:
            return "B"
        if score >= 0.70:
            return "C"
        if score >= 0.50:
            return "D"
        return "F"

    async def export_mesh(self, mesh_path: str, format: str = "glb") -> dict[str, Any]:
        return await self._post("/export", {"mesh_path": mesh_path, "format": format})

    async def export_blender(self, mesh_path: str) -> dict[str, Any]:
        """Ask the Mesh layer to create a Blender project for a shared mesh."""
        return await self._post("/blender", {"mesh_path": mesh_path})

    async def prepare_for_printing(self, mesh_path: str) -> dict[str, Any]:
        """Ask the Mesh layer to analyze a shared mesh for 3D printing."""
        return await self._post("/printing", {"mesh_path": mesh_path})

    async def prepare_for_ar(self, mesh_path: str) -> dict[str, Any]:
        """Ask the Mesh layer to generate an AR-ready GLB."""
        return await self._post("/ar", {"mesh_path": mesh_path})

    async def recommend_materials(self, object_category: str) -> list[dict[str, Any]]:
        recommendations = await self._post_list(
            "/materials", {"object_category": object_category}
        )
        expected_category = " ".join(object_category.casefold().split())
        valid_recommendations = (
            len(recommendations) >= 2
            and all(
                isinstance(recommendation, dict)
                and isinstance(recommendation.get("rank"), int)
                and isinstance(recommendation.get("object_category"), str)
                and recommendation["object_category"] == expected_category
                and isinstance(recommendation.get("material"), str)
                and isinstance(recommendation.get("finish"), str)
                and isinstance(recommendation.get("reason"), str)
                and isinstance(recommendation.get("properties"), dict)
                and isinstance(recommendation.get("used_default"), bool)
                for recommendation in recommendations
            )
        )
        if not valid_recommendations:
            raise MeshServiceError(
                "Mesh service /materials returned invalid recommendations"
            )
        return recommendations

    async def prompt_edit(self, mesh_path: str, prompt: str) -> dict[str, Any]:
        data = await self._post(
            "/prompt-edit", {"mesh_path": mesh_path, "prompt": prompt}
        )
        edited_mesh_path = data.get("edited_mesh_path")
        summary = data.get("summary")
        if not isinstance(edited_mesh_path, str) or not edited_mesh_path.strip():
            raise MeshServiceError(
                "Mesh service /prompt-edit returned no edited mesh reference"
            )
        if not isinstance(summary, str) or not summary.strip():
            raise MeshServiceError("Mesh service /prompt-edit returned no edit summary")
        return data


mesh_client = MeshClient()
