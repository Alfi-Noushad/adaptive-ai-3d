import os
import httpx
from typing import Dict, Any

AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8001")

class AIClient:
    def __init__(self, base_url: str = AI_SERVICE_URL, timeout: float = 5400.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def classify_and_select(self, image_path: str, project_id: int, model_id: str | None = None) -> Dict[str, Any]:
        """Run the real AI catalog selection and reconstruction pipeline."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/reconstruct",
                    json={"image_path": image_path, "project_id": project_id, "model_id": model_id},
                )
                resp.raise_for_status()
                data = resp.json()
                return data.get("data", data)
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:1000]
            raise RuntimeError(f"AI service returned HTTP {exc.response.status_code}: {detail}") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Cannot reach AI service at {self.base_url}: {exc}") from exc

ai_client = AIClient()
