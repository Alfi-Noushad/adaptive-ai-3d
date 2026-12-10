# Adaptive AI tasks 4–8

## Run the connected image workflow

From the repository root:

```bash
AI/run_everything.sh path/to/image.jpg
```

The optional second argument supplies an already-known category and skips Task 2's CLIP classifier:

```bash
AI/run_everything.sh path/to/image.jpg chair
```

Install the model environments once with `AI/setup_models.sh all`, then run the image workflow. Each model gets an isolated `uv` environment because their Python and PyTorch dependencies conflict. The integrated runner selects the highest-scoring model that is runnable on this machine and calls that model's official adapter; the full Task 6 ranking still shows every catalog model and its runtime availability. Model checkpoints download on first inference into `AI/reconstruction/model-cache/`. Stable Fast 3D requires Hugging Face access approval; Hunyuan3D is subject to Tencent's non-commercial license. This host has an RTX 3050 Laptop GPU with 6 GB VRAM, but no CUDA Toolkit (`nvcc`), so Wonder3D's official Instant-NSR mesh stage cannot be built here. Hunyuan3D is configured for its small shape-only checkpoint on cards below 16 GB; TripoSR runs its official CPU path. The launcher does not silently replace a failed model with a relief mesh. `--preview-fallback` on `run-everything` explicitly opts into that labeled preview.

The four official source checkouts are under `AI/reconstruction/providers/` and excluded from Git. Adapters and setup scripts remain in the project. Wonder3D runs six-view generation followed by Instant-NSR reconstruction; the setup script fetches Instant-NSR on CUDA systems. Task 7 stores actual adapter output and failures; one selected model produces one run record. Optional Python plugins can still be supplied with the `module:factory` syntax through `--adapter` or `AI_RECONSTRUCTION_ADAPTERS`.

## Task 4 — Feature extraction

**File:** `task_04_feature_extraction.py`. `ImageFeatureExtractor` returns normalized mirror similarity, grayscale entropy, contour complexity, edge density, a normalized coarse HSV histogram, object category and visibility. It accepts an optional foreground mask. Without a mask it uses Otsu thresholding as a rough proxy. Category and visibility come from Tasks 2 and 3 in the integrated runner.

**Design and future work:** Deterministic OpenCV/NumPy signals avoid another model dependency. The estimates should be calibrated against labeled images; a segmentation mask can replace Otsu's proxy.

**Verification strategy:** Check ranges, histogram normalization, mask dimension validation, and differences between synthetic symmetric/asymmetric inputs.

## Task 5 — Adaptive pipeline

**File:** `task_05_adaptive_pipeline.py`. `AdaptivePipeline` consumes quality, extracted features and selected-model output. It returns preprocessing, background removal, enhancement, texture-enhancement and optimization flags with explanations. Optimization remains a flag for the Mesh layer; this module does not alter meshes.

**Design and future work:** Thresholds are injectable in `PipelineThresholds` to support calibration from outcomes. A later policy can learn weights while preserving human-readable reason fields.

**Verification strategy:** Exercise values on both sides of every threshold and confirm that enabled actions include explanations.

## Task 6 — Multi-model selection

**File:** `task_06_model_selection.py`. `ModelSelectionEngine` ranks catalog profiles using geometry, texture, detail, speed, category fit and resource cost, returning component scores and explanations. `catalog_records()` maps to the existing database columns `name`, `version`, `is_active` and `metadata_info`; `upsert_catalog()` updates rows through a caller-provided SQLAlchemy session and ORM class.

**Design and future work:** Add model profiles without changing the scoring engine. Current scores are provisional priors, not measured capabilities; replace or tune them with Task 7 results. The four official adapters connect the selected catalog model to actual inference, subject to each model's hardware and checkpoint access requirements.

**Verification strategy:** Check deterministic rankings, weight validation, inactive-model filtering and catalog upserts against a test database.

## Task 7 — Benchmarking

**File:** `task_07_benchmark.py`. `ModelBenchmark.build_report()` aggregates supplied run records by model. `run_adapters()` invokes registered reconstruction adapters, measures inference time, and accepts Mesh-layer evaluation/metadata callbacks. Reports include inference time, Mesh-reported mesh quality, texture quality, confidence, polygon count, completeness and memory use when present. Missing values remain missing. The AI benchmark module does not inspect mesh topology; mesh quality and polygon counts must come from the Mesh/reconstruction integration.

**Design and future work:** Provide Mesh evaluation results for quality and polygon counts. Then add confidence intervals and hardware/model-version grouping. Metrics not returned by the selected adapter remain missing rather than fabricated.

**Verification strategy:** Check multiple models, repeated samples, missing fields, empty input and invalid records.

## Task 8 — Confidence prediction

**File:** `task_08_confidence.py`. `ConfidencePredictor` returns overall, geometry and texture confidence, estimated completeness, estimated reliability, normalized contributing factors and explanations. It uses Tasks 3, 4 and 6. Optional reconstruction-adapter signals override the corresponding estimates.

These scores are pre-generation predictions unless adapter signals are supplied. Completeness is an image/model estimate; this is not mesh topology evaluation and does not replace the Mesh layer.

**Design and future work:** Calibrate against held-out reconstructions, stratify by model/version/category and measure calibration (for example, with Brier score and reliability curves).

**Verification strategy:** Check output ranges, changes when upstream signals change, adapter overrides and missing-signal behavior.
