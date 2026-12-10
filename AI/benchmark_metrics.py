"""Controlled 2D-to-3D benchmark metrics and routing baselines."""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np
import trimesh
from scipy.spatial import cKDTree


@dataclass(frozen=True)
class GeometryMetrics:
    chamfer_distance: float
    fscore_001: float
    fscore_005: float
    iou_32: float
    sampled_points: int
    normalization: str

    def to_dict(self) -> dict:
        return asdict(self)


def _load_mesh(path: str) -> trimesh.Trimesh:
    loaded = trimesh.load(path, force="mesh", process=False)
    if isinstance(loaded, trimesh.Scene):
        loaded = trimesh.util.concatenate(tuple(loaded.geometry.values()))
    if not isinstance(loaded, trimesh.Trimesh) or len(loaded.faces) == 0:
        raise ValueError(f"Invalid mesh: {path}")
    return loaded


def _sample_surface(mesh: trimesh.Trimesh, count: int) -> np.ndarray:
    return np.asarray(mesh.sample(count), dtype=np.float64)


def _normalize_pair(generated: np.ndarray, reference: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ref_min, ref_max = reference.min(axis=0), reference.max(axis=0)
    ref_scale = float(np.linalg.norm(ref_max - ref_min))
    if ref_scale <= 1e-12:
        raise ValueError("Reference mesh bounding box is degenerate")
    ref_center = (ref_min + ref_max) / 2.0
    gen_center = (generated.min(axis=0) + generated.max(axis=0)) / 2.0
    gen_scale = max(float(np.linalg.norm(generated.max(axis=0) - generated.min(axis=0))), 1e-12)
    generated_normalized = (generated - gen_center) * (ref_scale / gen_scale)
    reference_normalized = (reference - ref_center)
    try:
        import open3d as o3d

        source = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(generated_normalized))
        target = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(reference_normalized))
        result = o3d.pipelines.registration.registration_icp(
            source,
            target,
            0.05,
            np.eye(4),
            o3d.pipelines.registration.TransformationEstimationPointToPoint(),
            o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=50),
        )
        generated_normalized = np.asarray(source.transform(result.transformation).points)
    except (ImportError, RuntimeError, AttributeError, ValueError):
        pass
    return generated_normalized / ref_scale, reference_normalized / ref_scale


def chamfer_fscore_iou(
    generated_path: str,
    reference_path: str,
    *,
    sample_count: int = 5000,
    fscore_thresholds: Sequence[float] = (0.01, 0.05),
) -> GeometryMetrics:
    """Compute scale-normalized surface metrics without claiming native units.

    Objects are normalized by the reference bounding-box diagonal and centered
    on the reference centroid. Generated geometry is first normalized by its
    bounding-box scale and centroid-aligned to the reference.
    """
    generated = _load_mesh(generated_path)
    reference = _load_mesh(reference_path)
    gen_points = _sample_surface(generated, sample_count)
    ref_points = _sample_surface(reference, sample_count)
    gen_points, ref_points = _normalize_pair(gen_points, ref_points)

    gen_tree = cKDTree(gen_points)
    ref_tree = cKDTree(ref_points)
    gen_to_ref = gen_tree.query(ref_points, k=1)[0]
    ref_to_gen = ref_tree.query(gen_points, k=1)[0]
    chamfer = float((gen_to_ref.mean() + ref_to_gen.mean()) / 2.0)

    threshold_scores: dict[float, float] = {}
    for threshold in fscore_thresholds:
        precision = float(np.mean(ref_to_gen <= threshold))
        recall = float(np.mean(gen_to_ref <= threshold))
        threshold_scores[threshold] = float(
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )

    def occupancy(points: np.ndarray, grid_size: int = 32) -> set[tuple[int, int, int]]:
        indices = np.floor((points - points.min(axis=0)) /
                           np.maximum(points.ptp(axis=0), 1e-12) * (grid_size - 1))
        indices = np.clip(indices, 0, grid_size - 1).astype(int)
        occupied: set[tuple[int, int, int]] = set()
        for i, j, k in indices:
            for di in (-2, -1, 0, 1, 2):
                for dj in (-2, -1, 0, 1, 2):
                    for dk in (-2, -1, 0, 1, 2):
                        ni, nj, nk = i + di, j + dj, k + dk
                        if 0 <= ni < grid_size and 0 <= nj < grid_size and 0 <= nk < grid_size:
                            occupied.add((int(ni), int(nj), int(nk)))
        return occupied

    gen_voxels = occupancy(gen_points)
    ref_voxels = occupancy(ref_points)
    union = gen_voxels | ref_voxels
    iou = float(len(gen_voxels & ref_voxels) / len(union) if union else 0.0)
    return GeometryMetrics(
        chamfer_distance=chamfer,
        fscore_001=threshold_scores.get(0.01, float("nan")),
        fscore_005=threshold_scores.get(0.05, float("nan")),
        iou_32=iou,
        sampled_points=sample_count,
        normalization="reference bounding-box diagonal = 1",
    )


def split_dataset(records: Sequence[Mapping], seed: int = 42) -> dict[str, list[dict]]:
    """Deterministically split by object identity if object_id is available."""
    by_object: dict[str, list[dict]] = {}
    for record in records:
        object_id = str(record.get("object_id") or record.get("image"))
        by_object.setdefault(object_id, []).append(dict(record))
    ids = sorted(by_object)
    rng = random.Random(seed)
    rng.shuffle(ids)
    train_count = int(round(len(ids) * 0.70))
    val_count = int(round(len(ids) * 0.15))
    train = ids[:train_count]
    val = ids[train_count:train_count + val_count]
    test = ids[train_count + val_count:]
    return {
        "train": [record for object_id in train for record in by_object[object_id]],
        "validation": [record for object_id in val for record in by_object[object_id]],
        "test": [record for object_id in test for record in by_object[object_id]],
    }


def _feature_vector(record: Mapping) -> np.ndarray:
    features = record.get("features", {})
    quality = record.get("quality", {})
    return np.asarray([
        float(features.get("symmetry", 0)),
        float(features.get("texture_complexity", 0)),
        float(features.get("shape_complexity", 0)),
        float(features.get("edge_density", 0)),
        float(features.get("visibility_score", 0)),
        float(quality.get("overall_score", 0)) / 100.0,
        float(quality.get("resolution", 0)) / 100.0,
        float(quality.get("blur", 0)) / 100.0,
        float(quality.get("noise", 0)) / 100.0,
        float(quality.get("lighting", 0)) / 100.0,
        float(quality.get("background_complexity", 0)) / 100.0,
        float(quality.get("object_visibility", 0)) / 100.0,
    ], dtype=np.float64)


class LearnedModelRouter:
    """Small ridge-regression router trained only from measured benchmark outcomes."""

    def __init__(self, ridge_lambda: float = 1e-2):
        self.ridge_lambda = ridge_lambda
        self.weights: dict[str, np.ndarray] | None = None
        self.models: list[str] = []

    def fit(self, records: Sequence[Mapping]) -> dict:
        grouped: dict[str, list[tuple[np.ndarray, float]]] = {}
        for record in records:
            model = str(record.get("model_id", "")).strip()
            quality = record.get("geometry")
            if not model or not quality:
                continue
            target = quality.get("chamfer_distance")
            if target is None:
                continue
            grouped.setdefault(model, []).append((_feature_vector(record), -float(target)))
        if not grouped:
            raise ValueError("No valid training records with reference geometry")

        self.models = sorted(grouped)
        first_size = len(next(iter(grouped.values()))[0][0])
        self.weights = {}
        for model in self.models:
            samples = grouped[model]
            x = np.vstack([item[0] for item in samples])
            y = np.asarray([item[1] for item in samples], dtype=np.float64)
            x_aug = np.column_stack([x, np.ones(len(x))])
            gram = x_aug.T @ x_aug
            gram += self.ridge_lambda * np.eye(gram.shape[0])
            coefficient = np.linalg.solve(gram, x_aug.T @ y)
            self.weights[model] = coefficient
        return {"trained_models": self.models, "training_samples": len(records),
                "ridge_lambda": self.ridge_lambda}

    def predict(self, record: Mapping) -> dict[str, float]:
        if not self.weights:
            raise ValueError("Router is not fitted")
        x = np.append(_feature_vector(record), 1.0)
        return {model: float(x @ coefficient) for model, coefficient in self.weights.items()}

    def select(self, record: Mapping) -> str:
        predictions = self.predict(record)
        return max(predictions, key=predictions.get)

    def export(self, path: str) -> None:
        if not self.weights:
            raise ValueError("Router is not fitted")
        payload = {
            "models": self.models,
            "ridge_lambda": self.ridge_lambda,
            "weights": {model: values.tolist() for model, values in self.weights.items()},
            "feature_order": [
                "symmetry", "texture_complexity", "shape_complexity", "edge_density",
                "visibility_score", "quality_overall", "quality_resolution",
                "quality_blur", "quality_noise", "quality_lighting",
                "quality_background", "object_visibility",
            ],
        }
        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def bootstrap_ci(values: Sequence[float], *, seed: int = 42, repeats: int = 2000) -> dict:
    rng = np.random.default_rng(seed)
    array = np.asarray(values, dtype=np.float64)
    if len(array) == 0:
        return {"mean": None, "std": None, "ci95_low": None, "ci95_high": None}
    samples = rng.choice(array, size=(repeats, len(array)), replace=True).mean(axis=1)
    return {
        "mean": float(array.mean()),
        "std": float(array.std(ddof=1)) if len(array) > 1 else 0.0,
        "ci95_low": float(np.quantile(samples, 0.025)),
        "ci95_high": float(np.quantile(samples, 0.975)),
        "n": len(array),
    }
