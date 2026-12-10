"""Task 6: extensible capability scoring and reconstruction model catalog."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ReconstructionModel:
    model_id: str
    version: str
    provider: str
    active: bool
    capabilities: Mapping[str, float] = field(default_factory=dict)
    category_support: tuple[str, ...] = ()
    resource_cost: float = 0.5  # normalized 0..1, lower is cheaper
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def catalog_record(self) -> dict[str, Any]:
        """Shape maps to reconstruction_models(name, version, is_active, metadata_info)."""
        return {"name": self.model_id, "version": self.version, "is_active": self.active,
                "metadata_info": {"provider": self.provider, "capabilities": dict(self.capabilities),
                                  "category_support": list(self.category_support),
                                  "resource_cost": self.resource_cost, **dict(self.metadata)}}


DEFAULT_MODEL_CATALOG: tuple[ReconstructionModel, ...] = (
    ReconstructionModel("Wonder3D", "unversioned", "Community", True, {"geometry": .85, "texture": .68, "detail": .82, "speed": .40}, ("human", "animal", "furniture", "object"), .75, {"integration_status": "adapter_required", "profile_status": "provisional_prior_not_benchmarked", "source": "https://github.com/xxlong0/Wonder3D"}),
    ReconstructionModel("TripoSR", "unversioned", "Stability AI / Tripo AI", True, {"geometry": .72, "texture": .50, "detail": .65, "speed": .95}, ("object", "furniture", "electronics"), .25, {"integration_status": "adapter_required", "profile_status": "provisional_prior_not_benchmarked", "source": "https://github.com/VAST-AI-Research/TripoSR"}),
    ReconstructionModel("Stable Fast 3D", "unversioned", "Stability AI", True, {"geometry": .78, "texture": .88, "detail": .78, "speed": .88}, ("object", "furniture", "electronics"), .35, {"integration_status": "adapter_required", "profile_status": "provisional_prior_not_benchmarked", "source": "https://github.com/Stability-AI/stable-fast-3d"}),
    ReconstructionModel("Hunyuan3D", "unversioned", "Tencent", True, {"geometry": .90, "texture": .92, "detail": .90, "speed": .35}, ("object", "furniture", "animal", "human", "electronics"), .90, {"integration_status": "adapter_required", "profile_status": "provisional_prior_not_benchmarked", "source": "https://github.com/Tencent/Hunyuan3D-2"}),
)


class ModelSelectionEngine:
    """Rank model capability profiles against normalized image requirements."""
    def __init__(self, catalog: Sequence[ReconstructionModel] = DEFAULT_MODEL_CATALOG,
                 weights: Mapping[str, float] | None = None):
        self.catalog = tuple(catalog)
        self.weights = dict(weights or {"geometry": .28, "texture": .18, "detail": .20, "speed": .14, "category": .12, "resource": .08})
        total = sum(self.weights.values())
        if total <= 0 or any(v < 0 for v in self.weights.values()):
            raise ValueError("Scoring weights must be nonnegative with positive total")
        self.weights = {k: v / total for k, v in self.weights.items()}

    def select(self, features: Mapping[str, Any], quality: Mapping[str, float],
               available_model_ids: Sequence[str] | None = None) -> dict[str, Any]:
        category = str(features.get("object_category", "object")).lower()
        complexity = max(float(features.get("shape_complexity", 0)), float(features.get("texture_complexity", 0)))
        visibility = float(features.get("visibility_score", 1))
        low_quality = max(0.0, 1.0 - float(quality.get("overall_score", 100)) / 100.0)
        needs = {"geometry": .45 + .4 * complexity + .15 * (1.0 - visibility), "texture": .35 + .5 * float(features.get("texture_complexity", 0)),
                 "detail": .4 + .5 * complexity, "speed": .9 - .45 * low_quality, "resource": .9 - .5 * complexity}
        scored = []
        for model in self.catalog:
            if not model.active: continue
            components = {}
            for key, weight in self.weights.items():
                if key == "category": components[key] = float(category in model.category_support or "object" in model.category_support)
                elif key == "resource": components[key] = 1 - abs((1 - model.resource_cost) - needs["resource"])
                else: components[key] = 1 - abs(float(model.capabilities.get(key, .5)) - needs.get(key, .5))
            score = sum(self.weights[key] * components[key] for key in self.weights)
            scored.append({"model_id": model.model_id, "score": round(score, 6), "components": components,
                           "explanation": f"Ranked for category={category}, complexity={complexity:.2f}, visibility={visibility:.2f}; component scores are exposed for review."})
        if not scored: raise ValueError("No active reconstruction models are available")
        scored.sort(key=lambda item: (-item["score"], item["model_id"]))
        if available_model_ids is None:
            return {**scored[0], "rankings": scored}

        available = {name.casefold() for name in available_model_ids}
        ranked_with_status = [{**item, "available_in_runtime": item["model_id"].casefold() in available}
                              for item in scored]
        runnable = [item for item in ranked_with_status if item["available_in_runtime"]]
        if not runnable:
            return {**ranked_with_status[0], "rankings": ranked_with_status,
                    "selection_scope": "no_runnable_catalog_models"}
        return {**runnable[0], "rankings": ranked_with_status,
                "selection_scope": "highest_scoring_runnable_model",
                "unavailable_top_model": scored[0]["model_id"] if runnable[0]["model_id"] != scored[0]["model_id"] else None}

    @staticmethod
    def catalog_records() -> list[dict[str, Any]]:
        return [model.catalog_record() for model in DEFAULT_MODEL_CATALOG]

    @staticmethod
    def upsert_catalog(session: Any, model_orm: Any) -> int:
        """Insert/update catalog rows using the existing ORM model; caller commits.

        `model_orm` is `app.models.entities.ReconstructionModel`, supplied by the
        backend integration so this AI module does not import backend internals.
        """
        records = ModelSelectionEngine.catalog_records()
        for record in records:
            row = session.query(model_orm).filter_by(name=record["name"]).one_or_none()
            if row is None:
                row = model_orm(**record)
                session.add(row)
            else:
                row.version = record["version"]
                row.is_active = record["is_active"]
                row.metadata_info = record["metadata_info"]
        session.flush()
        return len(records)

