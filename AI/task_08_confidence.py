"""Task 8: interpretable reconstruction confidence prediction.

This scores image/model suitability and optional adapter-provided signals. It does
not inspect mesh geometry or replace the Mesh layer's mesh evaluation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping


def _unit(value: Any, *, scale_100: bool = False) -> float:
    score = float(value)
    if scale_100 and score > 1.0:
        score /= 100.0
    return min(1.0, max(0.0, score))


@dataclass(frozen=True)
class ConfidencePrediction:
    overall_confidence: float
    geometry_confidence: float
    texture_confidence: float
    completeness_score: float
    estimated_reliability: float
    factors: dict[str, float]
    explanations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ConfidencePredictor:
    """Estimate confidence from measurable upstream signals.

    `reconstruction_signals` may provide adapter confidence, completeness,
    geometry confidence, or texture confidence in either 0..1 or 0..100 form.
    Such signals should be calibrated to the adapter; unprovided values are
    estimated from input quality and model-selection scores.
    """

    def predict(
        self,
        *,
        quality: Mapping[str, Any],
        features: Mapping[str, Any],
        model_choice: Mapping[str, Any],
        reconstruction_signals: Mapping[str, Any] | None = None,
    ) -> ConfidencePrediction:
        signals = reconstruction_signals or {}
        overall_quality = _unit(quality.get("overall_score", 50), scale_100=True)
        visibility = _unit(features.get("visibility_score", quality.get("object_visibility", 50)), scale_100=True)
        resolution = _unit(quality.get("resolution", 50), scale_100=True)
        blur = _unit(quality.get("blur", 50), scale_100=True)
        noise = _unit(quality.get("noise", 50), scale_100=True)
        model_fit = _unit(model_choice.get("score", 0))
        texture_complexity = _unit(features.get("texture_complexity", 0))
        shape_complexity = _unit(features.get("shape_complexity", 0))

        # Adapter signals, when present, replace their corresponding prior.
        geometry_prior = 0.30 * overall_quality + 0.25 * resolution + 0.20 * blur + 0.15 * visibility + 0.10 * model_fit
        texture_prior = 0.25 * overall_quality + 0.25 * resolution + 0.20 * noise + 0.15 * visibility + 0.15 * model_fit
        geometry = _unit(signals.get("geometry_confidence", geometry_prior), scale_100="geometry_confidence" in signals)
        texture = _unit(signals.get("texture_confidence", texture_prior), scale_100="texture_confidence" in signals)
        completeness_prior = (0.45 * visibility + 0.30 * model_fit + 0.25 * (1.0 - shape_complexity))
        completeness = _unit(signals.get("completeness", completeness_prior), scale_100="completeness" in signals)
        adapter_confidence = signals.get("confidence")
        overall = _unit(adapter_confidence, scale_100=True) if adapter_confidence is not None else (
            0.40 * geometry + 0.25 * texture + 0.20 * completeness + 0.15 * overall_quality
        )

        # Reliability discounts uncertain estimates when image complexity is high
        # and rewards an adapter confidence signal when one has been supplied.
        risk = 0.55 * texture_complexity + 0.45 * shape_complexity
        reliability = _unit(0.75 * overall + 0.25 * (1.0 - risk))
        factors = {
            "image_quality": round(overall_quality, 4),
            "visibility": round(visibility, 4),
            "resolution": round(resolution, 4),
            "blur_quality": round(blur, 4),
            "noise_quality": round(noise, 4),
            "model_fit": round(model_fit, 4),
            "texture_complexity": round(texture_complexity, 4),
            "shape_complexity": round(shape_complexity, 4),
            "adapter_signals_used": float(bool(signals)),
        }
        explanations = [
            f"Geometry confidence combines image quality, resolution, blur, visibility, and model fit (0–1 normalized).",
            f"Texture confidence combines image quality, resolution, noise, visibility, and model fit (0–1 normalized).",
            f"Completeness is estimated from visibility, model fit, and shape complexity; it is not a topology measurement.",
            f"Estimated reliability discounts high image-derived shape and texture complexity.",
        ]
        if signals:
            explanations.append("Adapter-provided reconstruction signals override corresponding upstream estimates.")
        else:
            explanations.append("No reconstruction adapter signals were supplied; these are pre-generation estimates.")
        return ConfidencePrediction(
            overall_confidence=round(overall, 4), geometry_confidence=round(geometry, 4),
            texture_confidence=round(texture, 4), completeness_score=round(completeness, 4),
            estimated_reliability=round(reliability, 4), factors=factors, explanations=explanations,
        )

