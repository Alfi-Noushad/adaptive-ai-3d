"""Command-line runner for AI tasks 4–8 and the connected image workflow."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from task_04_feature_extraction import ImageFeatureExtractor
from task_05_adaptive_pipeline import AdaptivePipeline
from task_06_model_selection import ModelSelectionEngine
from task_07_benchmark import ModelBenchmark
from task_08_confidence import ConfidencePredictor


def read_json(path: str) -> Any:
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(value: Any, output: str | None) -> None:
    rendered = json.dumps(value, indent=2, ensure_ascii=False)
    if output:
        Path(output).write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote {output}")
    else:
        print(rendered)


def add_output(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-o", "--output", help="Write JSON result to this file")


def load_factories(specs: list[str]) -> list[Any]:
    """Load adapter factories named `python.module:factory` from configuration."""
    adapters = []
    for spec in specs:
        module_name, separator, factory_name = spec.partition(":")
        if not separator or not module_name or not factory_name:
            raise ValueError(f"Invalid adapter factory {spec!r}; expected module:factory")
        factory = getattr(importlib.import_module(module_name), factory_name)
        adapters.append(factory())
    return adapters


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Adaptive AI tasks 4–8")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("task4", help="Extract image features")
    p.add_argument("image", help="Path to input image")
    p.add_argument("--category", required=True, help="Category from image classification")
    p.add_argument("--visibility", required=True, type=float, help="Visibility score (0–1 or 0–100)")
    p.add_argument("--mask", help="Optional foreground mask image")
    add_output(p)

    p = commands.add_parser("task6", help="Rank reconstruction models")
    p.add_argument("--features", required=True, help="Task 4 JSON output")
    p.add_argument("--quality", required=True, help="Task 3 quality JSON object")
    add_output(p)

    p = commands.add_parser("task5", help="Choose pipeline actions")
    p.add_argument("--features", required=True, help="Task 4 JSON output")
    p.add_argument("--quality", required=True, help="Task 3 quality JSON object")
    p.add_argument("--model-choice", required=True, help="Task 6 JSON output")
    add_output(p)

    p = commands.add_parser("task7", help="Aggregate benchmark records")
    p.add_argument("--records", required=True, help="JSON file containing a list of benchmark records")
    add_output(p)

    p = commands.add_parser("task8", help="Predict reconstruction confidence")
    p.add_argument("--features", required=True, help="Task 4 JSON output")
    p.add_argument("--quality", required=True, help="Task 3 quality JSON object")
    p.add_argument("--model-choice", required=True, help="Task 6 JSON output")
    p.add_argument("--signals", help="Optional JSON object from the reconstruction adapter")
    add_output(p)

    p = commands.add_parser("run-all", help="Run feature extraction, model selection, pipeline policy, and confidence prediction")
    p.add_argument("image", help="Path to input image")
    p.add_argument("--category", required=True)
    p.add_argument("--visibility", required=True, type=float, help="Visibility score (0–1 or 0–100)")
    p.add_argument("--quality", required=True, help="Task 3 quality JSON object")
    p.add_argument("--mask", help="Optional foreground mask image")
    add_output(p)

    p = commands.add_parser("run-everything", help="Run existing Tasks 2–3, tasks 4–8, and emit a Task 7 status report")
    p.add_argument("image", help="Path to input image")
    p.add_argument("--category", help="Known Task 2 category; omit to run the existing CLIP classifier")
    p.add_argument("--model-id", choices=["Wonder3D", "TripoSR", "Stable Fast 3D", "Hunyuan3D"],
                   help="Force a model choice instead of using the highest-scoring available model")
    p.add_argument("--output-dir", default="ai-task-results", help="Directory for generated JSON reports")
    p.add_argument("--adapter", action="append", default=[], help="Optional reconstruction adapter factory (module:factory); repeat for model comparisons")
    p.add_argument("--simple-mesh", action="store_true",
                   help="Skip pretrained inference and create a quick, labeled 2.5D GLB from the image")
    p.add_argument("--preview-fallback", action="store_true",
                   help="Write a clearly labeled 2.5D preview if the selected pretrained model cannot run")

    args = parser.parse_args()
    if args.command == "task4":
        import cv2

        mask = None
        if args.mask:
            mask = cv2.imread(args.mask, cv2.IMREAD_GRAYSCALE)
            if mask is None:
                parser.error(f"Cannot read mask image: {args.mask}")
        result = ImageFeatureExtractor().extract(
            args.image, object_category=args.category,
            visibility_score=args.visibility, foreground_mask=mask,
        )
        write_json(result.to_dict(), args.output)
    elif args.command == "task6":
        result = ModelSelectionEngine().select(read_json(args.features), read_json(args.quality))
        write_json(result, args.output)
    elif args.command == "task5":
        result = AdaptivePipeline().decide(
            quality=read_json(args.quality), features=read_json(args.features),
            model_choice=read_json(args.model_choice),
        )
        write_json(result.to_dict(), args.output)
    elif args.command == "task7":
        result = ModelBenchmark().build_report(read_json(args.records))
        write_json(result.to_dict(), args.output)
    elif args.command == "task8":
        result = ConfidencePredictor().predict(
            quality=read_json(args.quality), features=read_json(args.features),
            model_choice=read_json(args.model_choice),
            reconstruction_signals=read_json(args.signals) if args.signals else None,
        )
        write_json(result.to_dict(), args.output)
    elif args.command == "run-all":
        import cv2

        mask = None
        if args.mask:
            mask = cv2.imread(args.mask, cv2.IMREAD_GRAYSCALE)
            if mask is None:
                parser.error(f"Cannot read mask image: {args.mask}")
        quality = read_json(args.quality)
        features = ImageFeatureExtractor().extract(
            args.image, object_category=args.category,
            visibility_score=args.visibility, foreground_mask=mask,
        ).to_dict()
        choice = ModelSelectionEngine().select(features, quality)
        policy = AdaptivePipeline().decide(quality=quality, features=features, model_choice=choice)
        confidence = ConfidencePredictor().predict(quality=quality, features=features, model_choice=choice)
        write_json({"features": features, "model_selection": choice,
                    "pipeline_policy": policy.to_dict(), "confidence_prediction": confidence.to_dict()}, args.output)
    elif args.command == "run-everything":
        from dataclasses import asdict
        from classification.classification import ClipZeroShotClassifier
        from evaluaton.eval import ImageEvaluator

        from PIL import Image

        pil_image = Image.open(args.image).convert("RGB")
        if args.category:
            category = args.category
            classification = {"category": category, "source": "command_line"}
        else:
            classified = ClipZeroShotClassifier().classify(pil_image)
            category = classified.category
            classification = asdict(classified)

        # Use the completed Task 3 implementation, including its object detector.
        quality = asdict(ImageEvaluator().evaluate(args.image))
        features = ImageFeatureExtractor().extract(
            pil_image, object_category=category,
            visibility_score=quality["object_visibility"],
        ).to_dict()
        adapter_specs = args.adapter or [
            value.strip() for value in os.environ.get("AI_RECONSTRUCTION_ADAPTERS", "").split(",")
            if value.strip()
        ]
        official_adapters = None
        if args.simple_mesh:
            # The user asked for a lightweight mesh; don't download/run model
            # environments or compile model-specific CUDA extensions.
            available_models = []
        elif adapter_specs:
            adapters = load_factories(adapter_specs)
            available_models = [adapter.model_id for adapter in adapters]
        else:
            from reconstruction.official_adapters import all_official_adapters
            official_adapters = all_official_adapters()
            available_models = [adapter.model_id for adapter in official_adapters
                                if adapter.availability()[0]]
        choice = ModelSelectionEngine().select(features, quality, available_model_ids=available_models)
        if args.model_id:
            requested = args.model_id
            requested_available = requested.casefold() in {
                model.casefold() for model in available_models
            }
            if requested_available:
                selected = next(item for item in choice["rankings"]
                                if item["model_id"].casefold() == requested.casefold())
                choice = {**selected, "rankings": choice["rankings"],
                          "selection_scope": "user_selected",
                          "user_selected": True,
                          "automatic_recommendation": choice["model_id"]}
            elif choice.get("model_id"):
                automatic_model = choice["model_id"]
                choice = {
                    **choice,
                    "selection_scope": "requested_model_unavailable_automatic_fallback",
                    "requested_model": requested,
                    "fallback_reason": (
                        f"{requested} is not available in this runtime; "
                        f"selected the highest-scoring runnable model {automatic_model}."
                    ),
                    "automatic_recommendation": automatic_model,
                    "user_selected": False,
                }
            else:
                choice = {
                    **choice,
                    "selection_scope": "no_runnable_catalog_models",
                    "requested_model": requested,
                    "fallback_reason": (
                        f"{requested} is not available in this runtime and no catalog "
                        "model is runnable."
                    ),
                    "automatic_recommendation": None,
                    "user_selected": False,
                }
        policy = AdaptivePipeline().decide(quality=quality, features=features, model_choice=choice)
        out = Path(args.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        benchmark_result = None
        if args.simple_mesh:
            run_adapters = []
        elif adapter_specs:
            run_adapters = adapters
        else:
            run_adapters = [adapter for adapter in official_adapters
                            if adapter.model_id == choice["model_id"]]

        # Keep model artifacts beside this run's reports instead of sharing a
        # global default directory across separate input images.
        os.environ["AI_MODEL_OUTPUT_DIR"] = str((out / "models").resolve())
        benchmark_result = ModelBenchmark().run_adapters(args.image, run_adapters)
        write_json(benchmark_result.to_dict(), str(out / "benchmark-report.json"))

        chosen_run = next((record for record in (benchmark_result.records if benchmark_result else [])
                           if record["model_id"].casefold() == choice["model_id"].casefold()), None)
        chosen_mesh = Path(chosen_run["mesh_path"]) if chosen_run and chosen_run.get("mesh_path") else None
        if args.simple_mesh:
            from reconstruction.basic_mesh import create_image_relief_mesh

            mesh_generation = {
                **create_image_relief_mesh(args.image, out / "simple-mesh.glb"),
                "selection_reference": choice["model_id"],
                "status": "success",
                "used_fallback": False,
                "note": "Quick procedural 2.5D relief mesh; no pretrained model or CUDA build was used.",
            }
            mesh_generation["actual_generator"] = mesh_generation.pop("generator")
        elif chosen_mesh and chosen_mesh.is_file():
            mesh_generation = {
                "requested_model": choice["model_id"],
                "actual_generator": choice["model_id"],
                "used_fallback": False,
                "status": "success",
                "mesh_path": str(chosen_mesh),
                "note": "Generated by the selected reconstruction adapter.",
            }
        elif args.preview_fallback:
            from reconstruction.basic_mesh import create_image_relief_mesh

            fallback_path = out / "image-relief.glb"
            mesh_generation = {
                "requested_model": choice["model_id"],
                **create_image_relief_mesh(args.image, fallback_path),
                "status": "preview_fallback",
                "used_fallback": True,
                "note": (f"The selected model {choice['model_id']} did not run successfully; this is a 2.5D image-relief preview, "
                         "not output from that model."),
            }
        else:
            mesh_generation = {
                "requested_model": choice["model_id"],
                "status": "failed",
                "used_fallback": False,
                "error": (benchmark_result.failures[0]["error"] if benchmark_result.failures else
                          f"No mesh was produced by {choice['model_id']}"),
            }

        signals = ({key: chosen_run[key] for key in (
            "confidence", "geometry_confidence", "texture_confidence", "completeness",
        ) if chosen_run.get(key) is not None} if chosen_run else {})
        confidence = ConfidencePredictor().predict(
            quality=quality, features=features, model_choice=choice,
            reconstruction_signals=signals or None,
        )

        write_json({"classification": classification, "image_quality": quality, "features": features,
                    "model_selection": choice, "pipeline_policy": policy.to_dict(),
                    "confidence_prediction": confidence.to_dict(),
                    "mesh_generation": mesh_generation}, str(out / "pipeline-results.json"))


if __name__ == "__main__":
    main()
