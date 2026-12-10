from pathlib import Path

import numpy as np
import trimesh

from benchmark_metrics import chamfer_fscore_iou, split_dataset


def test_identical_mesh_metrics(tmp_path: Path) -> None:
    cube = trimesh.creation.box(extents=[1, 1, 1])
    generated_path = tmp_path / "generated.glb"
    reference_path = tmp_path / "reference.glb"
    cube.export(generated_path)
    cube.export(reference_path)

    metrics = chamfer_fscore_iou(
        str(generated_path),
        str(reference_path),
        sample_count=1000,
    )

    assert metrics.chamfer_distance < 0.05
    assert metrics.fscore_001 > 0.1
    assert metrics.fscore_005 > 0.9
    assert metrics.iou_32 > 0.5


def test_split_never_separates_object_views() -> None:
    records = [
        {"object_id": "chair", "image": "chair-a.jpg"},
        {"object_id": "chair", "image": "chair-b.jpg"},
        {"object_id": "table", "image": "table-a.jpg"},
        {"object_id": "lamp", "image": "lamp-a.jpg"},
    ]

    split = split_dataset(records, seed=7)
    chair_splits = [
        name for name, samples in split.items()
        for sample in samples if sample["object_id"] == "chair"
    ]

    assert len(set(chair_splits)) == 1
