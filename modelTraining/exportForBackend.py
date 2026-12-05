#!/usr/bin/env python3
"""Export the validation-selected checkpoints as a versioned backend bundle."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "backend/model_artifacts/current"
NER_SOURCE = ROOT / "modelTraining/runs/ner_lora_qkv_r16/best.pt"
RE_SOURCE = ROOT / "modelTraining/runs/re_lora_qkv/best.pt"

EXPECTED = {
    "ner": {
        "source": NER_SOURCE,
        "method": "lora_qkv_r16",
        "labels": ["O", "B-PER", "I-PER"],
        "rank": 16,
        "alpha": 32,
        "target_modules": ["query", "key", "value"],
        "max_length": 512,
    },
    "relation": {
        "source": RE_SOURCE,
        "method": "lora_qkv",
        "labels": ["无关系", "合作", "对立", "师生", "家族", "朋友", "君臣"],
        "rank": 8,
        "alpha": 16,
        "target_modules": ["query", "key", "value"],
        "max_length": 512,
        "markers": ["[unused1]", "[unused2]", "[unused3]", "[unused4]"],
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_checkpoint(task: str, specification: dict) -> dict:
    source = specification["source"]
    if not source.exists():
        raise FileNotFoundError(f"Missing selected {task} checkpoint: {source}")
    checkpoint = torch.load(source, map_location="cpu", weights_only=True)
    for key in ("model_name", "method", "labels", "adapter", "classifier"):
        if key not in checkpoint:
            raise ValueError(f"{source} is missing checkpoint field: {key}")
    if checkpoint["method"] != specification["method"]:
        raise ValueError(f"{task} method mismatch: {checkpoint['method']}")
    if checkpoint["labels"] != specification["labels"]:
        raise ValueError(f"{task} label order mismatch")
    return checkpoint


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "selection_rule": {
            "ner": "highest validation strict-span F1",
            "relation": "highest validation macro-F1",
        },
        "tasks": {},
    }

    base_model = None
    for task, specification in EXPECTED.items():
        checkpoint = validate_checkpoint(task, specification)
        base_model = base_model or checkpoint["model_name"]
        if checkpoint["model_name"] != base_model:
            raise ValueError("NER and relation checkpoints use different base models")

        destination = OUTPUT / f"{task}.pt"
        shutil.copy2(specification["source"], destination)
        task_manifest = {
            key: value
            for key, value in specification.items()
            if key != "source"
        }
        task_manifest.update(
            checkpoint=f"{task}.pt",
            sha256=sha256(destination),
            dropout=0.1,
        )
        manifest["tasks"][task] = task_manifest

    manifest["base_model"] = base_model
    (OUTPUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Exported backend model bundle to {OUTPUT}")


if __name__ == "__main__":
    main()
