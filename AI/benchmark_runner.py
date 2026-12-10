"""Dataset manifest runner for controlled manual reconstruction benchmarking."""
from __future__ import annotations

import json
import random
import time
import subprocess
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np
import psutil
from dataclasses import asdict

from benchmark_metrics import LearnedModelRouter, bootstrap_ci, chamfer_fscore_iou, split_dataset
from evaluaton.eval import ImageEvaluator
from reconstruction.official_adapters import all_official_adapters
from task_04_feature_extraction import ImageFeatureExtractor
from task_06_model_selection import DEFAULT_MODEL_CATALOG, ModelSelectionEngine


def read_manifest(path: str) -> list[dict]:
    manifest_path = Path(path)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = payload if isinstance(payload, list) else payload.get("samples")
    if not isinstance(records, list) or not records:
        raise ValueError("Manifest must be a non-empty list or contain a 'samples' array")
    return records


def resolve_manifest_path(manifest_path: str, value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str((Path(manifest_path).parent / path).resolve())


def aggregate(values: Sequence[float]) -> dict:
    return bootstrap_ci([float(value) for value in values if value is not None])


def gpu_memory_mb() -> dict:
    result = {"device_count": 0, "peak_allocated_mb": None, "nvidia_smi_used_mb": None}
    try:
        import torch

        if torch.cuda.is_available():
            result["device_count"] = torch.cuda.device_count()
            result["peak_allocated_mb"] = float(torch.cuda.max_memory_allocated() / (1024 * 1024))
            torch.cuda.reset_peak_memory_stats()
    except Exception:
        pass
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            output = subprocess.run(
                [nvidia_smi, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            values = [float(value.strip()) for value in output.stdout.splitlines() if value.strip()]
            if values:
                result["nvidia_smi_used_mb"] = max(values)
        except Exception:
            pass
    return result


class BenchmarkRunner:
    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(
        self,
        manifest_path: str,
        repeats: int = 1,
        seed: int = 42,
        progress: Callable[[dict], None] | None = None,
    ) -> dict:
        manifest = read_manifest(manifest_path)
        split = split_dataset(manifest, seed)
        adapters = all_official_adapters()
        adapter_by_id = {adapter.model_id: adapter for adapter in adapters}
        run_records: list[dict] = []
        failures: list[dict] = []
        total_items = sum(len(split[name]) for name in ("train", "validation", "test"))
        completed_items = 0
        if progress:
            progress({
                "status": "running",
                "phase": "loading_dataset",
                "completed": 0,
                "total": total_items,
                "percent": 0,
                "message": "Preparing object-level split",
            })

        for split_name in ("train", "validation", "test"):
            for sample in split[split_name]:
                image_path = resolve_manifest_path(manifest_path, str(sample["image"]))
                reference_path = resolve_manifest_path(manifest_path, str(sample["reference"]))
                category = str(sample.get("category", "object"))
                object_id = str(sample.get("object_id", Path(image_path).stem))
                quality = asdict(ImageEvaluator().evaluate(image_path))
                features = ImageFeatureExtractor().extract(
                    image_path,
                    object_category=category,
                    visibility_score=quality["object_visibility"],
                ).to_dict()

                requested_models = sample.get("models")
                models = (
                    [str(model) for model in requested_models]
                    if requested_models
                    else [model.model_id for model in DEFAULT_MODEL_CATALOG]
                )
                for model_id in models:
                    adapter = adapter_by_id.get(model_id)
                    if adapter is None:
                        failures.append({"object_id": object_id, "model_id": model_id,
                                         "split": split_name, "error": "No adapter registered"})
                        continue
                    availability, reason = adapter.availability()
                    if not availability:
                        failures.append({"object_id": object_id, "model_id": model_id,
                                         "split": split_name, "error": reason})
                        if progress:
                            progress({
                                "status": "running",
                                "phase": "model_benchmark",
                                "completed": len(run_records) + len(failures),
                                "total": total_items * max(repeats, 1),
                                "percent": min(99, round((len(run_records) + len(failures)) / max(total_items * max(repeats, 1), 1) * 100)),
                                "message": f"{model_id}: unavailable ({reason})",
                            })
                        continue
                    for repetition in range(repeats):
                        try:
                            process = psutil.Process()
                            memory_before = process.memory_info().rss / (1024 * 1024)
                            gpu_before = gpu_memory_mb()
                            started = time.perf_counter()
                            output = adapter.reconstruct(image_path)
                            elapsed = (time.perf_counter() - started) * 1000
                            memory_after = process.memory_info().rss / (1024 * 1024)
                            gpu_after = gpu_memory_mb()
                            mesh_path = str(output["mesh_path"])
                            geometry = chamfer_fscore_iou(mesh_path, reference_path).to_dict()
                            run_records.append({
                                "object_id": object_id,
                                "split": split_name,
                                "model_id": model_id,
                                "image": image_path,
                                "reference": reference_path,
                                "mesh": mesh_path,
                                "repetition": repetition,
                                "features": features,
                                "quality": quality,
                                "geometry": geometry,
                                "inference_time_ms": elapsed,
                                "peak_process_memory_mb": float(memory_after - memory_before),
                                "gpu_memory_mb": gpu_after,
                                "gpu_device_count": gpu_after["device_count"],
                            })
                        except Exception as exc:
                            failures.append({"object_id": object_id, "model_id": model_id,
                                             "split": split_name, "repetition": repetition,
                                             "error": str(exc)})
                        finally:
                            if progress:
                                completed_items += 1
                                progress({
                                    "status": "running",
                                    "phase": "model_benchmark",
                                    "completed": completed_items,
                                    "total": total_items * repeats,
                                    "percent": min(99, round(completed_items / max(total_items * repeats, 1) * 100)),
                                    "message": f"Processed {object_id} with {model_id}",
                                })

        report = self._build_report(run_records, failures, split, seed)
        report_path = self.output_dir / "benchmark-report.json"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        if progress:
            progress({
                "status": "completed",
                "phase": "report_ready",
                "completed": len(run_records) + len(failures),
                "total": len(run_records) + len(failures),
                "percent": 100,
                "message": "Benchmark report completed",
            })
        return report

    def _build_report(
        self,
        records: Sequence[Mapping],
        failures: Sequence[Mapping],
        split: Mapping[str, Sequence],
        seed: int,
    ) -> dict:
        model_records: dict[str, list[Mapping]] = defaultdict(list)
        for record in records:
            model_records[str(record["model_id"])].append(record)

        model_comparisons = {}
        for model, samples in sorted(model_records.items()):
            gpu_values = []
            for sample in samples:
                gpu = sample.get("gpu_memory_mb", {})
                value = gpu.get("nvidia_smi_used_mb")
                if value is None:
                    value = gpu.get("peak_allocated_mb")
                if value is not None:
                    gpu_values.append(float(value))
            model_comparisons[model] = {
                "sample_count": len(samples),
                "chamfer_distance": aggregate([
                    r["geometry"]["chamfer_distance"] for r in samples
                ]),
                "fscore_001": aggregate([r["geometry"]["fscore_001"] for r in samples]),
                "fscore_005": aggregate([r["geometry"]["fscore_005"] for r in samples]),
                "iou_32": aggregate([r["geometry"]["iou_32"] for r in samples]),
                "inference_time_ms": aggregate([r["inference_time_ms"] for r in samples]),
                "memory_mb": aggregate([r["peak_process_memory_mb"] for r in samples]),
                "gpu_memory_mb": aggregate(gpu_values),
                "failures": sum(1 for failure in failures if failure["model_id"] == model),
            }

        policy_comparisons: dict[str, dict] = {}
        train_records = [r for r in records if r["split"] == "train"]
        learned = None
        if train_records:
            learned = LearnedModelRouter()
            learning = learned.fit(train_records)
            learned.export(str(self.output_dir / "learned-router.json"))
        else:
            learning = {"trained_models": [], "training_samples": 0}

        for model in model_comparisons:
            policy_comparisons[model] = {
                "policy": "fixed_model",
                "model_id": model,
                "measured_samples": sum(
                    1 for r in records if r["model_id"] == model
                ),
            }
        policy_comparisons["heuristic"] = {
            "policy": "current_heuristic",
            "model_id": "see test selections",
        }
        if learned:
            policy_comparisons["learned_ridge"] = {
                "policy": "learned_ridge",
                "model_id": "per-example prediction",
            }

        test_records = [record for record in records if record["split"] == "test"]
        validation_records = [record for record in records if record["split"] == "validation"]
        by_object_test: dict[str, list[Mapping]] = defaultdict(list)
        for record in test_records:
            by_object_test[str(record["object_id"])].append(record)

        def selected_records(policy: str) -> tuple[list[Mapping], dict[str, str]]:
            selections: dict[str, str] = {}
            chosen: list[Mapping] = []
            for object_id, samples in by_object_test.items():
                available = {str(sample["model_id"]) for sample in samples}
                if not available:
                    continue
                if policy == "random":
                    rng = random.Random(seed + sum(ord(char) for char in object_id))
                    model_id = rng.choice(sorted(available))
                elif policy == "heuristic":
                    source = samples[0]
                    model_id = ModelSelectionEngine().select(
                        source["features"],
                        source["quality"],
                        available_model_ids=sorted(available),
                    )["model_id"]
                elif policy == "learned":
                    if learned is None:
                        continue
                    model_id = learned.select(samples[0])
                    if model_id not in available:
                        model_id = sorted(available)[0]
                else:
                    model_id = policy
                selections[object_id] = model_id
                matching = next(
                    (sample for sample in samples if sample["model_id"] == model_id),
                    None,
                )
                if matching:
                    chosen.append(matching)
            return chosen, selections

        # Select the strongest fixed model on validation, never on test.
        fixed_models = sorted(model_comparisons)
        best_fixed = None
        best_fixed_score = float("inf")
        for model in fixed_models:
            validation = [
                record["geometry"]["chamfer_distance"]
                for record in validation_records
                if record["model_id"] == model
            ]
            if validation:
                mean_score = float(np.mean(validation))
                if mean_score < best_fixed_score:
                    best_fixed_score = mean_score
                    best_fixed = model

        policy_test_results: dict[str, dict] = {}
        policy_selections: dict[str, dict[str, str]] = {}
        for policy_name in (
            [f"fixed_{model}" for model in fixed_models]
            + ([f"fixed_{best_fixed}"] if best_fixed else [])
            + ["random", "heuristic", "learned"]
        ):
            policy = policy_name.removeprefix("fixed_")
            if policy_name.startswith("fixed_") and policy not in fixed_models:
                continue
            chosen, selections = selected_records(policy)
            policy_selections[policy_name] = selections
            chamfers = [
                float(record["geometry"]["chamfer_distance"])
                for record in chosen
                if record.get("geometry", {}).get("chamfer_distance") is not None
            ]
            times = [float(record["inference_time_ms"]) for record in chosen]
            policy_test_results[policy_name] = {
                "test_chamfer": aggregate(chamfers),
                "test_inference_time_ms": aggregate(times),
                "test_samples": len(chosen),
            }

        if best_fixed:
            policy_comparisons["best_fixed_validation"] = {
                "policy": "best_fixed_selected_on_validation",
                "model_id": best_fixed,
            }
        policy_comparisons["random"] = {"policy": "random_routing", "model_id": "seeded"}
        policy_comparisons["heuristic"] = {
            "policy": "current_heuristic",
            "model_id": "Task 6 rule-based selector",
        }

        oracle_selected: dict[str, str] = {}
        oracle_records: list[Mapping] = []
        for object_id, samples in by_object_test.items():
            oracle = min(
                samples,
                key=lambda sample: sample["geometry"]["chamfer_distance"],
            )
            oracle_selected[object_id] = str(oracle["model_id"])
            oracle_records.append(oracle)
        policy_test_results["oracle"] = {
            "test_chamfer": aggregate([
                float(record["geometry"]["chamfer_distance"])
                for record in oracle_records
            ]),
            "test_inference_time_ms": aggregate([
                float(record["inference_time_ms"]) for record in oracle_records
            ]),
            "test_samples": len(oracle_records),
            "description": "Upper-bound policy; uses test outcomes and is not deployable",
        }
        policy_selections["oracle"] = oracle_selected

        pareto: list[dict] = []
        for model, comparison in model_comparisons.items():
            chamfer = comparison["chamfer_distance"]["mean"]
            latency = comparison["inference_time_ms"]["mean"]
            if chamfer is None or latency is None:
                continue
            dominated = any(
                other["chamfer_distance"]["mean"] is not None
                and other["inference_time_ms"]["mean"] is not None
                and other["chamfer_distance"]["mean"] <= chamfer
                and other["inference_time_ms"]["mean"] <= latency
                and (
                    other["chamfer_distance"]["mean"] < chamfer
                    or other["inference_time_ms"]["mean"] < latency
                )
                for other_model, other in model_comparisons.items()
                if other_model != model
            )
            pareto.append({
                "model_id": model,
                "chamfer_distance": chamfer,
                "inference_time_ms": latency,
                "pareto_dominated": dominated,
            })

        return {
            "status": "ready" if records else "failed",
            "seed": seed,
            "split_counts": {name: len(values) for name, values in split.items()},
            "record_count": len(records),
            "failure_count": len(failures),
            "model_comparisons": model_comparisons,
            "policy_comparisons": policy_comparisons,
            "learned_router": learning,
            "policy_test_results": policy_test_results,
            "policy_selections": policy_selections,
            "pareto": pareto,
            "records": records,
            "failures": failures,
        }
