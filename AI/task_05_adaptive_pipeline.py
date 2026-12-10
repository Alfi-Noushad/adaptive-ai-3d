"""Task 5: configurable utility-based pipeline policy; optimization is a Mesh flag only."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class PipelinePolicy:
    preprocessing_required: bool
    background_removal_required: bool
    enhancement_required: bool
    reconstruction_model: str
    optimization_enabled: bool
    texture_enhancement_required: bool
    score_components: dict[str, float]
    explanations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PipelineThresholds:
    low_visibility: float = 0.55
    low_quality: float = 60.0
    low_resolution: float = 55.0
    high_texture_complexity: float = 0.62
    high_shape_complexity: float = 0.68
    optimization_risk: float = 0.55


class AdaptivePipeline:
    """Translate measured signals into explicit, auditable actions."""

    def __init__(self, thresholds: PipelineThresholds | None = None):
        self.thresholds = thresholds or PipelineThresholds()

    def decide(self, *, quality: Mapping[str, float], features: Mapping[str, Any],
               model_choice: Mapping[str, Any]) -> PipelinePolicy:
        t = self.thresholds
        visibility = float(features.get("visibility_score", quality.get("object_visibility", 0)))
        if visibility > 1.0:  # Task 3 currently returns visibility on a 0..100 scale.
            visibility /= 100.0
        quality_score = float(quality.get("overall_score", 100))
        resolution = float(quality.get("resolution", 100))
        blur = float(quality.get("blur", 100))
        noise = float(quality.get("noise", 100))
        bg_score = float(quality.get("background_complexity", 100))
        texture = float(features.get("texture_complexity", 0))
        shape = float(features.get("shape_complexity", 0))
        preprocess = quality_score < t.low_quality or resolution < t.low_resolution or blur < t.low_quality or noise < t.low_quality
        remove_bg = visibility < t.low_visibility or bg_score < t.low_quality
        enhance = resolution < t.low_resolution or blur < t.low_quality or noise < t.low_quality
        texture_enhance = texture >= t.high_texture_complexity
        optimize = max(texture, shape) >= t.optimization_risk
        reasons = []
        if preprocess: reasons.append("Preprocessing is enabled because image quality, resolution, blur, or noise is below policy thresholds.")
        if remove_bg: reasons.append("Background removal is enabled because visibility is low or the background is complex.")
        if enhance: reasons.append("Image enhancement is enabled to address low resolution, blur, or noise.")
        if texture_enhance: reasons.append("Texture enhancement is recommended because measured texture complexity is high.")
        if optimize: reasons.append("Optimization is requested as a Mesh-layer flag because image-derived shape or texture complexity is high.")
        if not reasons: reasons.append("Input signals do not cross configured action thresholds; reconstruction can proceed without optional processing.")
        return PipelinePolicy(
            preprocessing_required=preprocess, background_removal_required=remove_bg,
            enhancement_required=enhance, reconstruction_model=str(model_choice["model_id"]),
            optimization_enabled=optimize, texture_enhancement_required=texture_enhance,
            score_components={"quality": quality_score, "visibility": visibility, "texture_complexity": texture, "shape_complexity": shape},
            explanations=reasons,
        )

