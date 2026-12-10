"""Task 7: aggregate benchmark reports from supplied measurements only."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from statistics import mean
from time import perf_counter
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence


METRICS = ("inference_time_ms", "mesh_quality", "texture_quality", "confidence", "polygon_count", "completeness", "memory_usage_mb")


class ReconstructionAdapter(Protocol):
    """Minimal interface implemented by each installed model integration."""
    model_id: str

    def reconstruct(self, image_path: str) -> Mapping[str, Any]:
        """Return at least `mesh_path`; optional telemetry may be returned too."""
        ...


@dataclass(frozen=True)
class BenchmarkRunResult:
    records: list[dict[str, Any]]
    report: "BenchmarkReport"
    failures: list[dict[str, str]]

    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True)
class BenchmarkReport:
    sample_count: int
    status: str
    model_comparisons: list[dict[str, Any]]
    metric_sources: dict[str, str]
    message: str

    def to_dict(self) -> dict[str, Any]: return asdict(self)


class ModelBenchmark:
    """Consumes records reported by inference and Mesh; does not inspect mesh geometry."""
    def build_report(self, records: Iterable[Mapping[str, Any]]) -> BenchmarkReport:
        groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
        count = 0
        for record in records:
            model = str(record.get("model_id", "")).strip()
            if not model: raise ValueError("Each benchmark record requires model_id")
            groups[model].append(record); count += 1
        comparisons = []
        for model, samples in sorted(groups.items()):
            metrics = {}
            for metric in METRICS:
                values = [float(s[metric]) for s in samples if s.get(metric) is not None]
                if values: metrics[metric] = {"mean": mean(values), "min": min(values), "max": max(values), "n": len(values)}
            comparisons.append({"model_id": model, "sample_count": len(samples), "metrics": metrics})
        sources = {"mesh_quality": "Mesh layer evaluation result supplied by caller", "polygon_count": "Mesh layer metadata supplied by caller",
                   "inference_time_ms": "Reconstruction adapter telemetry", "memory_usage_mb": "Runtime telemetry",
                   "texture_quality": "Caller-provided evaluation", "confidence": "AI confidence evaluator", "completeness": "Caller-provided evaluation"}
        return BenchmarkReport(
            sample_count=count,
            status="ready" if count else "awaiting_measurements",
            model_comparisons=comparisons,
            metric_sources=sources,
            message=("Aggregated supplied benchmark measurements." if count else
                     "No benchmark records were supplied. Run reconstruction models and provide their measurements plus Mesh-layer evaluation results to compare models."),
        )

    def run_adapters(
        self,
        image_path: str,
        adapters: Sequence[ReconstructionAdapter],
        *,
        mesh_evaluator: Callable[[str], Mapping[str, Any]] | None = None,
        mesh_metadata_reader: Callable[[str], Mapping[str, Any]] | None = None,
        confidence_predictor: Callable[[str, Mapping[str, Any]], Mapping[str, Any]] | None = None,
    ) -> BenchmarkRunResult:
        """Run installed adapters and collect measurements without mesh inspection here.

        Mesh callbacks must return Mesh-layer evaluation/metadata. Adapter results
        may supply texture quality and memory telemetry directly. A caller-provided
        confidence predictor may use the AI confidence module and adapter signals.
        """
        records: list[dict[str, Any]] = []
        failures: list[dict[str, str]] = []
        for adapter in adapters:
            model_id = str(adapter.model_id)
            try:
                started = perf_counter()
                output = dict(adapter.reconstruct(image_path))
                elapsed_ms = (perf_counter() - started) * 1000.0
                mesh_path = output.get("mesh_path")
                if not mesh_path:
                    raise ValueError("adapter result is missing mesh_path")
                record: dict[str, Any] = {
                    "model_id": model_id,
                    "mesh_path": str(mesh_path),
                    "inference_time_ms": output.get("inference_time_ms", elapsed_ms),
                    "mesh_quality": output.get("mesh_quality"),
                    "texture_quality": output.get("texture_quality"),
                    "confidence": output.get("confidence"),
                    "polygon_count": output.get("polygon_count"),
                    "completeness": output.get("completeness"),
                    "memory_usage_mb": output.get("memory_usage_mb"),
                }
                if mesh_evaluator:
                    report = mesh_evaluator(str(mesh_path))
                    scores = report.get("scores", report)
                    record["mesh_quality"] = scores.get("overall", scores.get("mesh_quality"))
                    record["completeness"] = scores.get("completeness")
                    if record["texture_quality"] is None:
                        record["texture_quality"] = scores.get("texture")
                if mesh_metadata_reader:
                    metadata = mesh_metadata_reader(str(mesh_path))
                    mesh = metadata.get("mesh", metadata)
                    record["polygon_count"] = mesh.get("polygons", mesh.get("faces"))
                if confidence_predictor:
                    confidence = confidence_predictor(model_id, output)
                    record["confidence"] = confidence.get("overall_confidence", confidence.get("overall"))
                elif output.get("confidence") is not None:
                    record["confidence"] = output["confidence"]
                records.append(record)
            except Exception as exc:
                failures.append({"model_id": model_id, "error": str(exc)})
        report = self.build_report(records)
        if failures:
            report = BenchmarkReport(
                sample_count=report.sample_count,
                status="partial" if records else "failed",
                model_comparisons=report.model_comparisons,
                metric_sources=report.metric_sources,
                message=f"{len(failures)} adapter run(s) failed; see failures. " + report.message,
            )
        return BenchmarkRunResult(records=records, report=report, failures=failures)

