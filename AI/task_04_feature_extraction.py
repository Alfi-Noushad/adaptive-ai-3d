"""Task 4: deterministic, lightweight image feature extraction for model routing."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

import cv2
import numpy as np


@dataclass(frozen=True)
class ImageFeatures:
    symmetry: float  # 0..1, horizontal mirror similarity
    texture_complexity: float  # 0..1, normalized grayscale entropy
    shape_complexity: float  # 0..1, contour perimeter / area proxy
    edge_density: float  # 0..1
    color_distribution: dict[str, float]  # normalized coarse HSV histogram
    object_category: str
    visibility_score: float  # 0..1, passed through from quality assessment

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _image_array(image: Any) -> np.ndarray:
    if isinstance(image, (str, Path)):
        loaded = cv2.imread(str(image), cv2.IMREAD_COLOR)
        if loaded is None:
            raise ValueError(f"Unable to read image: {image}")
        return loaded
    if hasattr(image, "convert"):
        image = np.asarray(image.convert("RGB"))
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    array = np.asarray(image)
    if array.ndim != 3 or array.shape[2] not in (3, 4):
        raise ValueError("Image must be an HxWx3 or HxWx4 array")
    if array.shape[2] == 4:
        array = cv2.cvtColor(array, cv2.COLOR_BGRA2BGR)
    return array.astype(np.uint8, copy=False)


class ImageFeatureExtractor:
    """Extract routing signals without loading a learned model."""

    def extract(
        self,
        image: Any,
        *,
        object_category: str,
        visibility_score: float,
        foreground_mask: np.ndarray | None = None,
    ) -> ImageFeatures:
        bgr = _image_array(image)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if foreground_mask is not None:
            mask = np.asarray(foreground_mask).squeeze().astype(bool)
            if mask.shape != gray.shape:
                raise ValueError("foreground_mask dimensions must match the image")
        else:
            # Otsu mask is only a coarse foreground proxy; caller may provide a better mask.
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            mask = binary > 0

        mirrored = cv2.flip(gray, 1)
        if mask.any():
            symmetry = 1.0 - float(np.mean(np.abs(gray.astype(np.float32) - mirrored) / 255.0))
            values = gray[mask]
        else:
            symmetry, values = 0.0, gray.reshape(-1)
        hist = np.bincount(values, minlength=256).astype(np.float64)
        probabilities = hist / max(hist.sum(), 1.0)
        entropy = -float(np.sum(probabilities[probabilities > 0] * np.log2(probabilities[probabilities > 0])))
        texture_complexity = float(np.clip(entropy / 8.0, 0.0, 1.0))

        contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        areas = [cv2.contourArea(c) for c in contours]
        if not areas or max(areas) <= 0:
            shape_complexity = 0.0
        else:
            contour = contours[int(np.argmax(areas))]
            area = max(cv2.contourArea(contour), 1.0)
            shape_complexity = float(np.clip(cv2.arcLength(contour, True) / (4.0 * np.sqrt(area)), 0, 1))

        edges = cv2.Canny(gray, 100, 200)
        edge_density = float(np.mean(edges > 0))
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        hist_hsv = cv2.calcHist([hsv], [0, 1], None, [8, 4], [0, 180, 0, 256]).flatten()
        hist_hsv /= max(float(hist_hsv.sum()), 1.0)
        colors = {f"h{h}_s{s}": float(hist_hsv[h * 4 + s]) for h in range(8) for s in range(4)}
        visibility = float(visibility_score)
        if visibility > 1.0:  # Task 3's current evaluator emits 0..100.
            visibility /= 100.0
        return ImageFeatures(
            symmetry=float(np.clip(symmetry, 0, 1)), texture_complexity=texture_complexity,
            shape_complexity=shape_complexity, edge_density=edge_density,
            color_distribution=colors, object_category=str(object_category).strip().lower(),
            visibility_score=float(np.clip(visibility, 0, 1)),
        )

