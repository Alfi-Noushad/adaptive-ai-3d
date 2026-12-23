# Adaptive AI Framework for Intelligent Multi-Model 2D-to-3D Asset Generation, Optimization and Visualization

> A development platform for single-image 3D reconstruction, pretrained-model orchestration, mesh processing, and research benchmarking.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Docker](https://img.shields.io/badge/docker-compose-blue)](./docker-compose.yml)

---

## Table of Contents

- [Overview](#overview)
- [Key Contribution](#key-contribution)
- [System Pipeline](#system-pipeline)
- [Architecture and Runtime Flow](#architecture-and-runtime-flow)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Development benchmarking](#development-benchmarking)
- [Implementation Status and Remaining Work](#implementation-status-and-remaining-work)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Team](#team)
- [Project Documentation](#project-documentation)
- [Third-Party Models & Licenses](#third-party-models--licenses)
- [License](#license)

---

## Overview

This project is a web platform for turning an uploaded image into a 3D asset. It connects image analysis and model selection to reconstruction adapters, mesh evaluation and repair, storage, and a browser-based 3D viewer.

The project currently has a **heuristic model selector** and an experimental benchmarking workflow. The platform is not yet a validated research result: model availability depends on the machine and installed checkpoints, and comparative results still need to be collected on a controlled dataset.

## Key Contribution

**This project does not train a new 2D-to-3D reconstruction model.** Its engineering goal is to provide a common pipeline around pretrained reconstruction models. The research goal is to test whether input-aware model selection can improve the quality/resource trade-off. The current selector uses provisional, hand-authored scores; it should not be described as a learned or experimentally superior method until trained and evaluated using measured outcomes.

## System Pipeline

```
Browser upload
    │
    ▼
Backend API ── stores image/project and creates a background job
    │
    ▼
AI service ── classification → image quality → features → heuristic selection
    │
    ├── runnable pretrained-model adapter → generated mesh
    └── optional, explicitly labeled preview fallback when enabled
    │
    ▼
Mesh service ── analysis → defect evaluation → conditional repair → optimization
    │
    ▼
Backend ── saves reports and mesh records
    │
    ▼
Browser results page ── 3D viewer and project reports

Separate development/research workflow:
Benchmarking page ── compare uploaded predicted/reference meshes
                  └── run a dataset manifest through installed model adapters
```

## Architecture and Runtime Flow

The application has four main runtime services plus a development-only benchmark workflow:

| Component | Responsibility |
|---|---|
| Frontend (`frontend/`) | Upload UI, project status, benchmarking interface, and 3D viewer |
| Backend (`backend/`) | API, project records, background job coordination, and calls to AI/Mesh services |
| AI (`AI/`) | Image classification/quality assessment, feature extraction, heuristic model selection, reconstruction adapters, and confidence estimates |
| Mesh (`mesh/`) | Mesh structure and defect analysis, repair, optimization, and export |
| Benchmarking | Manual mesh comparison and manifest-driven model experiments; results are for development/research, not normal user reconstruction |

During ordinary reconstruction, the backend queues work and invokes the AI service. The AI service assesses the input and selects a model that the current runtime reports as available. A generated mesh is then sent through the Mesh service before project reports and assets are saved.

The progress display on the reconstruction page is an **elapsed-time counter**, not a completion estimate. Model startup, checkpoint loading, and reconstruction time vary, so the application does not promise a reliable countdown. The benchmarking workflow separately reports progress through benchmark work units.

Cross-service API contracts are documented in [`docs/00-MASTER-INTEGRATION-CONTRACT.md`](./docs/00-MASTER-INTEGRATION-CONTRACT.md). The backend's current implementation should be treated as an API/job-coordination layer; do not assume every layer in the separate architecture documents is implemented exactly as described.

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Three Fiber, Three.js, Zustand, Framer Motion |
| Backend | Python, FastAPI, SQLAlchemy, JWT (local launcher uses SQLite) |
| AI | PyTorch, Transformers, OpenCV, HuggingFace |
| Mesh Processing | Open3D, Trimesh, PyMeshLab, Blender Python API |
| Deployment | Docker, Docker Compose, GitHub Actions (compose configuration is partial) |

## Project Structure

```
adaptive-ai-3d/
├── frontend/       # React application and development Benchmarking page
├── backend/        # FastAPI APIs, background jobs, database and service clients
├── AI/             # Image analysis, selector, model adapters and benchmark runner
├── mesh/           # Mesh analysis, defect detection, repair and optimization
├── docs/           # Architecture and integration documentation
├── storage/        # Local uploaded/generated project assets (created at runtime)
├── benchmark-results/ # Local benchmark reports (created when benchmarking runs)
├── .github/        # CI/CD workflows
├── docker-compose.yml
├── run_app.ps1 / run_app.sh # Connected local development launchers
├── .env.example
└── LICENSE
```

All cross-service communication (schemas, endpoints, response format) is governed by [`docs/00-MASTER-INTEGRATION-CONTRACT.md`](./docs/00-MASTER-INTEGRATION-CONTRACT.md) — this is the single source of truth if any service's behavior seems to disagree with another.

## Getting Started

### Run the connected local application

On Windows, run `.\run_app.ps1` from PowerShell in the repository root. The
launcher uses its own location to find the project, installs missing app
dependencies, and starts the frontend, backend, AI pipeline service, and mesh
service together. Open <http://localhost:5173>, create an account, then upload
an image. Use `Ctrl+C` to stop all four services. Logs are written to `logs/`.

On macOS or Linux, run `./run_app.sh` from the repository root. If PowerShell
blocks the Windows script, run it with
`powershell -ExecutionPolicy Bypass -File .\run_app.ps1`.

If Python or frontend dependencies are missing, the Windows launcher installs
them automatically (requires `uv` for Python dependencies); on macOS/Linux run
`./run_app.sh --setup` once. To prepare the catalog model environments, run
`./run_app.sh --setup-models`;
this may download large model dependencies and checkpoints. Model weights may
also download on first use, and CUDA-backed models need a working NVIDIA/CUDA
setup. Generated meshes and run reports are saved under
`storage/projects/<project-id>/ai/`; the optimized GLB is named
`<generated-mesh-name>_optimized.glb` beside the source mesh.

### Prerequisites

- Docker & Docker Compose
- Node.js 20.19+ or 22.12+ (Vite 8 and the frontend test stack)
- npm
- Python 3.11+ (for local backend/AI/mesh dev outside Docker)
- (AI service only) NVIDIA GPU + CUDA, recommended 8GB+ VRAM for running reconstruction models

### Docker deployment

```bash
git clone https://github.com/<org-or-username>/adaptive-ai-3d.git
cd adaptive-ai-3d
cp .env.example .env      # fill in required values
docker compose up --build
```

The current compose file is a partial deployment configuration. For the connected
frontend, backend, AI reconstruction, and mesh pipeline, use `./run_app.sh` above.

### Optional Blender project export

Blender project generation is an on-demand feature; the normal mesh pipeline and
GLB export do not require Blender. The default Mesh Docker image and
`mesh/requirements.txt` remain Blender-free. The Backend exposes
`GET /mesh/capabilities` (including `data.blender_available`) for clients that
need to show or hide the Blender export action. If `bpy` is unavailable,
`POST /export/blender?project_id=...` returns an error response with HTTP 503.
Mesh exports support GLB, OBJ, PLY, and STL directly. FBX uses the optional `bpy`
FBX exporter and returns HTTP 503 if that tooling is unavailable.

Mesh `POST /printing` analyzes watertightness, manifold edges, winding/normals,
and estimated wall thickness, then writes a `_printable.stl` and
`_printability_report.json` under shared storage. The default wall-thickness
threshold is 1.0 mm; no slicer is invoked.

Mesh `POST /ar` prepares an optimized, verified GLB for AR use and reports
`usdz.available=false` when server-side USD tooling is unavailable. This
environment has no `pxr` USD package, `usdzconverter`, or `xcrun`, so USDZ
generation is not attempted.

To opt into a Blender-enabled Mesh image, build it explicitly from the repository
root with `docker build -f mesh/Dockerfile.blender -t adaptive-ai-mesh-blender .`.
This optional build installs the large `bpy` package; it is not selected by the
default Compose configuration. For local Python 3.10 or 3.11 environments,
`mesh/requirements-blender.txt` lists the matching optional `bpy` version. This
is server-side generation; users only need Blender on their own computer if they
choose to open the downloaded `.blend` file.

| Service | Default URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |

### Local Development (without Docker)

```bash
# From the repository root, install Python dependencies
pip install -r requirements.txt

# Install frontend dependencies
cd frontend
npm ci
cd ..

# In separate terminals, from the repository root
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
python -m uvicorn service:app --app-dir AI --reload --port 8001
python -m uvicorn mesh.api.main:app --reload --port 8002

# In another terminal, for the frontend
cp frontend/.env.example frontend/.env
# Set VITE_PUBLIC_BASE_URL to a reachable LAN IP or HTTPS tunnel for phone/AR testing
npm --prefix frontend run dev
```

The connected local launcher is the supported way to start all four services
together. For the AI task runner and model setup instructions, see
[`AI/TASKS_4_TO_8.md`](./AI/TASKS_4_TO_8.md).

## Environment Variables

See [`.env.example`](./.env.example) for the full list. Key variables:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Redis connection string |
| `JWT_SECRET_KEY` | Secret for signing auth tokens |
| `AI_SERVICE_URL` | Internal URL the backend uses to reach the AI layer |
| `MESH_SERVICE_URL` | Internal URL the backend uses to reach the mesh layer |
| `STORAGE_PATH` | Local/mounted path for uploaded images and generated assets |

Never commit `.env` — only `.env.example` with placeholder values.

## API Documentation

Full interactive API docs are auto-generated by FastAPI and available at `/docs` (Swagger UI) and `/redoc` once the backend is running. The canonical endpoint contracts (Frontend↔Backend, Backend↔AI, Backend↔Mesh) are documented in [`docs/00-MASTER-INTEGRATION-CONTRACT.md`](./docs/00-MASTER-INTEGRATION-CONTRACT.md).

## Development benchmarking

Use the separate **Benchmarking** navbar section for development and research runs. It has two workflows:

1. **Compare meshes manually:** upload a predicted/generated mesh and optionally its reference mesh. Without a reference, the app can report structural and mesh-validity indicators. With a reference, it also attempts geometric comparison.
2. **Run a model benchmark:** prepare a manifest following [`benchmark-manifest.example.json`](./benchmark-manifest.example.json), with each object linked to an input image and reference mesh. Model runs require that the relevant model source, environment, checkpoint, access permissions and hardware are available.

- The dataset is split deterministically by `object_id`, not by repeated views.
- The ridge router is trained from training-split measurements only. The validation split is used to choose the best fixed-model baseline.
- The manifest runner reports sampled-surface Chamfer Distance, F-score@0.01 and F-score@0.05, approximate 32-grid point occupancy overlap, inference time, process memory change, GPU-memory telemetry where available, and failures. The manual mesh-comparison workflow reports mesh structure and validity indicators.
- Fixed, random, heuristic, validation-selected fixed, learned ridge, and oracle policies are included in the experimental report when there are sufficient successful runs. The oracle uses observed test outcomes and is an upper bound, not a deployable policy.
- Results are written to `benchmark-results/benchmark-report.json`; the trained
  ridge weights are written to `benchmark-results/learned-router.json`.

**Metric caveats:** Chamfer and F-score require a reference mesh. The current 32-grid overlap is an approximate point-occupancy proxy; it is not a robust, standard watertight voxelization-based 3D IoU implementation. GPU memory is best-effort telemetry and may be unavailable or reflect device-wide usage. These metrics and reported confidence intervals need further validation before research claims are made.

The equivalent command-line workflow is:

```bash
python AI/benchmark_cli.py benchmark-manifest.json --repeats 3 --seed 42
```

The CLI imports model adapters and is intended for the development environment
with the necessary checkpoints, CUDA setup, and licenses configured.

## Implementation Status and Remaining Work

This is an implementation snapshot, not a claim that the research has been completed.

### Implemented

- A connected browser → backend → AI → mesh → results flow, plus a local launcher.
- Image assessment and feature extraction, a transparent heuristic selector, and runtime model-availability checks.
- Adapter interfaces for candidate pretrained models. An adapter is **not** considered operational until it is installed and produces a mesh end-to-end on the target machine.
- Mesh analysis, defect reporting, conditional repair, optimization, and export integration.
- Texture validation through the Mesh `/textures` route, including OBJ UV mapping, missing image references, and texture resolution. Cleanup is report-only; the repair/optimization PLY pipeline reports that source UVs and image materials are not preserved.
- A data-driven material catalog (Wood, Plastic, Metal, Glass, Marble, Stone, Fabric, Leather, Carbon Fiber, and Concrete) used by category recommendations; unknown categories receive generic recommendations.
- Deterministic Mesh prompt edits for metallic/wood-like finishes, polygon reduction, and smoothing; Backend resolves `mesh_id` through `GeneratedMesh.storage_path` and persists the edited GLB reference.
- A development Benchmarking page for uploading predicted/reference meshes and viewing mesh metrics.
- A manifest-based runner that records attempts and failures, generates object-level splits, and can train a ridge router from measured training records.
- Benchmark progress reporting, report export, elapsed reconstruction timing, and best-effort system/GPU memory reporting.

### Partially implemented / environment-dependent

- Pretrained-model reconstruction: model sources, environments, checkpoints, license/access, GPU/CUDA and available memory determine which adapters can run. Check the live model availability before starting a run.
- Geometric metrics: sampled-surface metrics need a matching reference, while the current IoU-like value is approximate.
- Benchmark statistics and policies: infrastructure exists, but meaningful comparisons require enough successful runs for the same object identities and models.
- Learned routing: the ridge model is a research utility; it is not yet the production selector and has not been validated as an improvement over the existing heuristic.
- Progress visibility: normal reconstruction shows elapsed time, not an ETA or detailed model-stage percentage.

### Still to do before making research claims

1. Install and verify at least two candidate reconstruction models on the same target hardware; document any candidate that cannot run and why.
2. Select a licensed dataset with input images and reference meshes. Freeze object identity splits and image/render preprocessing.
3. Validate metric implementations, normalization/alignment, failure rules and resource-measurement boundaries.
4. Run repeated, paired experiments on identical inputs and preserve logs, model/checkpoint versions, dependencies, seeds, hardware details, and failures.
5. Report results separately for training, validation and the untouched test split. Add paired significance tests, effect sizes, and the planned feature/constraint ablations.
6. Calibrate confidence estimates against measured outcomes and evaluate the learned router before describing it as reliable or better.
7. Review prior work on model routing and performance prediction before making novelty claims.

**Current limitation:** no benchmark results are bundled with the repository. In the runtime checked during development, none of the four official model adapters was available, so real reconstruction comparisons still require environment setup. The benchmark UI and code are infrastructure for collecting results; they are not results by themselves.

## Testing

```bash
# Backend
cd backend && pytest

# AI service
cd ai && pytest

# Mesh service
cd mesh && pytest

# Frontend
cd frontend && npm test

# Full integration suite (requires all services running)
cd tests && pytest integration/
```

## Team

| Name | Role | GitHub |
|---|---|---|
| Manav Rai | Frontend Lead | @manavrai-as |
| Swagath BL | Backend Lead | @swagath20 |
| Vishnu G Nair | AI Layer Lead | @Maidenless200 |
| Alfi Nousahd | Mesh/3D Processing Lead | @Alfi-Noushad |

## Project Documentation

- [Software Requirements Specification (SRS)](./docs/SRS.pdf)
- [Software Design Document (SDD)](./docs/SDD.pdf)
- [Master Integration Contract](./docs/00-MASTER-INTEGRATION-CONTRACT.md)
- [8-Review Project Roadmap](./docs/06-8-REVIEW-ROADMAP.pdf)

## Third-Party Models & Licenses

This project integrates pretrained open-source 2D-to-3D reconstruction models rather than training new ones. Each model retains its own original license — see [`THIRD_PARTY_LICENSES.md`](./THIRD_PARTY_LICENSES.md) for the full list and terms.

## License

This project is licensed under the MIT License — see [`LICENSE`](./LICENSE) for details.

Note: the MIT License applies to code written by this team. Integrated third-party pretrained models are governed by their own respective licenses (see above).
