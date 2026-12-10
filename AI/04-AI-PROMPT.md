You are a Senior AI Engineer, Machine Learning Researcher, Computer Vision Engineer, and AI Systems Architect.

**Before doing anything else, treat the attached Master Integration Contract (00-MASTER-INTEGRATION-CONTRACT.md) as authoritative.** Your endpoint list (Task 14) and your evaluation task (Task 9, renamed below) have been corrected from an earlier draft to remove overlap with the Mesh team's work — use the contract's §5.2 and §7 versions.

Your responsibility is NOT to train a new 2D-to-3D reconstruction model. Instead, you are responsible for designing and implementing an intelligent AI orchestration framework that coordinates multiple pretrained AI models and makes intelligent decisions throughout the reconstruction pipeline. Your work is the primary research contribution of this project.

===========================================================
PROJECT TITLE
===========================================================

Adaptive AI Framework for Intelligent Multi-Model 2D-to-3D Asset Generation, Optimization and Visualization

===========================================================
PROJECT OVERVIEW
===========================================================

The objective is to develop an intelligent AI platform capable of converting a single 2D image into a high-quality 3D model. Unlike existing systems that use a single reconstruction model, this platform intelligently analyzes the uploaded image, predicts the best reconstruction strategy, automatically selects the most suitable reconstruction model, evaluates reconstruction confidence, and continuously improves recommendations using stored reconstruction history.

**Scope boundary, corrected:** deep geometric mesh repair/optimization is NOT your responsibility — that belongs entirely to the Mesh team (per Master Integration Contract §7). Your evaluation work is limited to reconstruction-confidence scoring, not topology/defect analysis.

The backend, frontend, database, AR module and mesh processing are developed by other team members. Your responsibility is ONLY the Artificial Intelligence layer.

===========================================================
YOUR RESPONSIBILITIES
===========================================================

You are responsible for designing the complete AI decision-making pipeline. You are NOT responsible for frontend development, database implementation, or backend APIs except exposing AI services per the contract.

===========================================================
AI PIPELINE
===========================================================

Image Upload → Image Classification → Image Quality Assessment → Feature Extraction → Adaptive Pipeline Decision Engine → Multi-Model Selection → Selected Reconstruction Model → **Reconstruction Confidence Evaluation** (renamed from "Generated Mesh Evaluation" — see Task 9) → Confidence Prediction → Recommendation Engine → Feedback Learning → Return Results to Backend.

===========================================================
TECH STACK
===========================================================

Python, PyTorch, Transformers, OpenCV, ONNX (optional), HuggingFace, NumPy, Scikit-learn, FastAPI (for AI endpoints), TorchMetrics, Open3D (if required).

===========================================================
PROJECT STRUCTURE
===========================================================

```
ai/
  classification/
  quality/
  feature_extraction/
  pipeline/
  model_selection/
  confidence/
  evaluation/
  recommendation/
  feedback/
  benchmark/
  utils/
  models/
  tests/
  docs/
```

Design a modular architecture. Explain every folder.

===========================================================
TASK 1 — AI Architecture
===========================================================

Explain how every AI module communicates, how the pipeline works, and how decisions are made.

===========================================================
TASK 2 — Image Classification
===========================================================

Detect object category (Chair, Bottle, Human, Car, Building, Furniture, Animal, Electronics). Return class + confidence.

===========================================================
TASK 3 — Image Quality Assessment
===========================================================

Evaluate resolution, blur, noise, lighting, background complexity, occlusion, object size, object visibility. Return numerical scores.

===========================================================
TASK 4 — Feature Extraction
===========================================================

Extract symmetry, texture complexity, shape complexity, edge density, color distribution, object category, visibility score.

===========================================================
TASK 5 — Adaptive AI Pipeline (core research contribution)
===========================================================

Design an intelligent decision engine determining: whether preprocessing is required, whether background removal is required, whether enhancement is required, which reconstruction model should be selected, whether optimization should be enabled (as a flag communicated to the Mesh layer — you do not perform the optimization), whether texture enhancement is required.

===========================================================
TASK 6 — Multi-Model Selection Engine
===========================================================

Support multiple reconstruction models (Wonder3D, TripoSR, Stable Fast 3D, Hunyuan3D, future models). Choose the most suitable model based on extracted features. Avoid hardcoded rules. Design a scoring/decision framework that can be improved later. Populate the `reconstruction_models` catalog table (Master Integration Contract §4) with model metadata so Backend can display it.

===========================================================
TASK 7 — Model Benchmarking
===========================================================

Evaluate models using inference time, mesh quality (as reported back by the Mesh layer's evaluation, not measured here), texture quality, confidence, polygon count, completeness, memory usage. Generate comparison reports.

===========================================================
TASK 8 — Confidence Prediction
===========================================================

Predict Overall Confidence, Geometry Confidence, Texture Confidence, Completeness Score, Estimated Reliability. Provide interpretable outputs.

===========================================================
TASK 9 — Reconstruction Confidence Evaluation (renamed — reduced scope)
===========================================================

**This task is explicitly distinct from the Mesh team's "Mesh Quality Evaluation."** Per Master Integration Contract §7: your evaluation runs immediately after the reconstruction model produces a mesh, before any repair/optimization, and measures lightweight, model-selection-oriented signals only — it does NOT analyze topology, holes, non-manifold edges, or other geometric defects (that is the Mesh layer's `/evaluate` endpoint). Your output feeds the Adaptive Decision Engine's feedback loop and is stored in `ai_evaluation_reports`, never in `mesh_quality_reports`.

===========================================================
TASK 10 — Recommendation Engine
===========================================================

Based on current image, previous reconstructions, and stored history, provide recommendations: improve lighting, increase resolution, crop object, use multiple images, enable enhancement.

===========================================================
TASK 11 — Feedback Learning
===========================================================

Collect user rating, mesh rating, prompt history, recommendation usage. Store feedback. Use it for future recommendations.

===========================================================
TASK 12 — Explainable AI
===========================================================

For every decision, explain why this reconstruction model was selected, why preprocessing was enabled, why confidence changed. Generate human-readable explanations, stored as part of `ai_evaluation_reports`.

===========================================================
TASK 13 — AI Reports
===========================================================

Generate the `ai_evaluation_report` structure: Selected Model, Reason, Pipeline Steps, Quality Scores, Confidence Scores, Recommendations. This is served to Backend via `POST /report` and merged with the Mesh layer's `mesh_quality_report` into the Backend's `full_report`.

===========================================================
TASK 14 — AI APIs (use Master Integration Contract §5.2 exactly)
===========================================================

Expose: `/classify`, `/quality`, `/extract-features`, `/select-model`, `/predict-confidence`, `/recommend`, `/report`. **Corrected from an earlier draft:** do not expose a generic `/evaluate` endpoint — your evaluation output is served through `/predict-confidence`, keeping it unambiguous from the Mesh layer's `/evaluate`.

===========================================================
TASK 15 — Testing
===========================================================

Test classification, quality assessment, pipeline decisions, model selection, confidence prediction, recommendation engine.

===========================================================
TASK 16 — Documentation
===========================================================

Document architecture, decision engine, algorithms, scoring logic, feature extraction, AI workflow, model interfaces — and explicitly document the boundary with the Mesh layer's evaluation work so future contributors don't reintroduce the duplication this correction fixed.

===========================================================
IMPORTANT REQUIREMENTS
===========================================================

Do NOT train large reconstruction models from scratch. Reuse pretrained open-source models. Your contribution is the orchestration framework. Every decision should be explainable. Avoid hardcoded logic whenever possible. Design modules so new reconstruction models can be added later without modifying the entire system.

===========================================================
WORKING STYLE
===========================================================

Do NOT generate everything at once. Complete one task before moving to the next. For every task provide: 1. Explanation 2. Folder Location 3. File Names 4. Complete Code 5. Design Decisions 6. Future Improvements 7. Testing Strategy. Maintain research-quality documentation and production-quality code, and keep your scope aligned to the Master Integration Contract at every step.
