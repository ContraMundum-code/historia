"""Lazy loading and inference for the selected SikuBERT LoRA model bundle."""

from __future__ import annotations

import json
import hashlib
import threading
from pathlib import Path

import torch
import torch.nn as nn
from flask import current_app, has_app_context
from peft import LoraConfig, TaskType, get_peft_model, set_peft_model_state_dict
from transformers import AutoModel, AutoTokenizer

from app.nlp.preprocessing import sentence_chunks, sentence_spans


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MANIFEST = ROOT / "backend/model_artifacts/current/manifest.json"


class ModelUnavailableError(RuntimeError):
    """The exported model bundle or its base model is unavailable."""


class NerModel(nn.Module):
    def __init__(self, encoder: nn.Module, label_count: int):
        super().__init__()
        self.encoder = encoder
        self.dropout = nn.Dropout(0.1)
        self.classifier = nn.Linear(encoder.config.hidden_size, label_count)

    def forward(self, input_ids, attention_mask):
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        return self.classifier(self.dropout(hidden))


class RelationModel(nn.Module):
    def __init__(self, encoder: nn.Module, label_count: int):
        super().__init__()
        self.encoder = encoder
        hidden = encoder.config.hidden_size
        self.classifier = nn.Sequential(
            nn.Linear(hidden * 3, 256),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(256, label_count),
        )

    def forward(self, input_ids, attention_mask, e1_mask, e2_mask):
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state

        def masked_mean(mask):
            numerator = (hidden * mask.unsqueeze(-1)).sum(1)
            denominator = mask.sum(1, keepdim=True).clamp(min=1)
            return numerator / denominator

        features = torch.cat(
            [hidden[:, 0], masked_mean(e1_mask), masked_mean(e2_mask)], dim=-1
        )
        return self.classifier(features)


def _resolve_device(requested: str) -> torch.device:
    if requested != "auto":
        device = torch.device(requested)
        if device.type == "mps" and not torch.backends.mps.is_available():
            raise ModelUnavailableError("MODEL_DEVICE=mps, but MPS is unavailable")
        if device.type == "cuda" and not torch.cuda.is_available():
            raise ModelUnavailableError("MODEL_DEVICE=cuda, but CUDA is unavailable")
        return device
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


class ModelRuntime:
    def __init__(self, manifest_path: Path, device: str = "auto", cache_dir: str | None = None):
        if not manifest_path.exists():
            raise ModelUnavailableError(
                f"Model manifest not found: {manifest_path}. "
                "Run modelTraining/exportForBackend.py first."
            )
        self.manifest_path = manifest_path
        self.bundle_dir = manifest_path.parent
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.device = _resolve_device(device)
        self.cache_dir = cache_dir
        self.base_model_source = self._local_base_model_snapshot() or self.manifest["base_model"]
        self._lock = threading.RLock()
        self._ner_tokenizer = None
        self._ner_model = None
        self._relation_tokenizer = None
        self._relation_model = None

    def _local_base_model_snapshot(self) -> str | None:
        """Use a complete cached Hub snapshot when available, including offline."""
        if not self.cache_dir:
            return None
        repository = self.manifest["base_model"].replace("/", "--")
        cache_root = Path(self.cache_dir)
        # huggingface_hub has used both <HF_HOME>/hub and <cache_dir> directly.
        for repository_dir in (
            cache_root / "hub" / f"models--{repository}",
            cache_root / f"models--{repository}",
        ):
            reference = repository_dir / "refs" / "main"
            if not reference.exists():
                continue
            revision = reference.read_text(encoding="utf-8").strip()
            snapshot = repository_dir / "snapshots" / revision
            has_weights = (snapshot / "model.safetensors").exists() or (
                snapshot / "pytorch_model.bin"
            ).exists()
            if (snapshot / "config.json").exists() and (snapshot / "vocab.txt").exists() and has_weights:
                return str(snapshot)
        return None

    def _checkpoint(self, task: str) -> tuple[dict, dict]:
        specification = self.manifest["tasks"][task]
        path = self.bundle_dir / specification["checkpoint"]
        if not path.exists():
            raise ModelUnavailableError(f"Missing {task} checkpoint: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != specification.get("sha256"):
            raise ModelUnavailableError(f"{task} checkpoint checksum does not match manifest")
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if checkpoint.get("method") != specification["method"]:
            raise ModelUnavailableError(f"{task} checkpoint method does not match manifest")
        if checkpoint.get("labels") != specification["labels"]:
            raise ModelUnavailableError(f"{task} checkpoint labels do not match manifest")
        return specification, checkpoint

    def _encoder(self, specification: dict, checkpoint: dict):
        try:
            encoder = AutoModel.from_pretrained(
                self.base_model_source,
                attn_implementation="eager",
                cache_dir=self.cache_dir,
            )
        except Exception as exc:
            raise ModelUnavailableError(f"Unable to load base SikuBERT: {exc}") from exc
        lora = LoraConfig(
            task_type=TaskType.FEATURE_EXTRACTION,
            r=specification["rank"],
            lora_alpha=specification["alpha"],
            lora_dropout=specification["dropout"],
            target_modules=specification["target_modules"],
            bias="none",
        )
        encoder = get_peft_model(encoder, lora)
        set_peft_model_state_dict(encoder, checkpoint["adapter"])
        return encoder

    def _load_ner(self):
        if self._ner_model is not None:
            return
        specification, checkpoint = self._checkpoint("ner")
        tokenizer = AutoTokenizer.from_pretrained(
            self.base_model_source, use_fast=True, cache_dir=self.cache_dir
        )
        model = NerModel(self._encoder(specification, checkpoint), len(specification["labels"]))
        model.classifier.load_state_dict(checkpoint["classifier"])
        self._ner_tokenizer = tokenizer
        self._ner_model = model.to(self.device).eval()

    def _load_relation(self):
        if self._relation_model is not None:
            return
        specification, checkpoint = self._checkpoint("relation")
        tokenizer = AutoTokenizer.from_pretrained(
            self.base_model_source, use_fast=True, cache_dir=self.cache_dir
        )
        tokenizer.add_special_tokens(
            {"additional_special_tokens": specification["markers"]}
        )
        model = RelationModel(
            self._encoder(specification, checkpoint), len(specification["labels"])
        )
        model.classifier.load_state_dict(checkpoint["classifier"])
        self._relation_tokenizer = tokenizer
        self._relation_model = model.to(self.device).eval()

    @torch.inference_mode()
    def predict_entities(self, text: str) -> list[dict]:
        with self._lock:
            self._load_ner()
            specification = self.manifest["tasks"]["ner"]
            spans = sentence_spans(text)
            token_lengths = [
                len(self._ner_tokenizer(text[start:end], add_special_tokens=False)["input_ids"])
                for start, end in spans
            ]
            chunks = sentence_chunks(
                text,
                token_lengths,
                max_tokens=max(1, specification["max_length"] - 2),
                overlap_sentences=1,
            )
            if not chunks:
                return []
            encoded = self._ner_tokenizer(
                [chunk["text"] for chunk in chunks],
                truncation=True,
                max_length=specification["max_length"],
                stride=min(64, specification["max_length"] // 4),
                return_overflowing_tokens=True,
                padding=True,
                add_special_tokens=True,
                return_offsets_mapping=True,
                return_tensors="pt",
            )
            offsets_by_chunk = encoded.pop("offset_mapping").tolist()
            sample_mapping = encoded.pop("overflow_to_sample_mapping").tolist()
            inputs = {
                key: encoded[key].to(self.device)
                for key in ("input_ids", "attention_mask")
            }
            logits_by_chunk = self._ner_model(**inputs)
            probabilities_by_chunk = torch.softmax(logits_by_chunk, dim=-1)
            label_ids_by_chunk = logits_by_chunk.argmax(-1).tolist()
            labels = specification["labels"]

            entities = []
            for window_index, (offsets, label_ids) in enumerate(
                zip(offsets_by_chunk, label_ids_by_chunk)
            ):
                chunk_start = chunks[sample_mapping[window_index]]["start"]
                current = None
                probabilities = probabilities_by_chunk[window_index]
                for token_index, ((start, end), label_id) in enumerate(zip(offsets, label_ids)):
                    if start != end:
                        start += chunk_start
                        end += chunk_start
                    label = labels[label_id] if start != end else "O"
                    if label == "B-PER":
                        if current:
                            entities.append(current)
                        current = {
                            "start": start,
                            "end": end,
                            "token_confidences": [
                                float(probabilities[token_index, label_id].item())
                            ],
                        }
                    elif label == "I-PER" and current:
                        current["end"] = end
                        current["token_confidences"].append(
                            float(probabilities[token_index, label_id].item())
                        )
                    elif current:
                        entities.append(current)
                        current = None
                if current:
                    entities.append(current)

            # Overlapping windows can report the same span. Keep its strongest copy.
            output_by_span = {}
            for entity in entities:
                confidences = entity.pop("token_confidences")
                entity["name"] = text[entity["start"]:entity["end"]]
                entity["type"] = "PER"
                entity["ner_confidence"] = round(sum(confidences) / len(confidences), 4)
                key = (entity["start"], entity["end"], entity["name"])
                previous = output_by_span.get(key)
                if previous is None or entity["ner_confidence"] > previous["ner_confidence"]:
                    output_by_span[key] = entity
            return sorted(output_by_span.values(), key=lambda item: (item["start"], item["end"]))

    @torch.inference_mode()
    def predict_relation(self, text: str, entity_a: dict, entity_b: dict) -> dict | None:
        with self._lock:
            self._load_relation()
            specification = self.manifest["tasks"]["relation"]
            markers = specification["markers"]
            spans = [
                (entity_a["start"], entity_a["end"], markers[0], markers[1]),
                (entity_b["start"], entity_b["end"], markers[2], markers[3]),
            ]
            if any(start < 0 or end <= start or end > len(text) for start, end, _, _ in spans):
                return None
            first, second = sorted(spans, key=lambda item: item[0])
            if first[1] > second[0]:
                return None

            marked = text
            for start, end, opening, closing in sorted(spans, reverse=True):
                marked = marked[:start] + opening + marked[start:end] + closing + marked[end:]

            encoded = self._relation_tokenizer(
                marked,
                truncation=True,
                max_length=specification["max_length"],
                add_special_tokens=True,
                return_tensors="pt",
            )
            input_ids = encoded["input_ids"][0].tolist()
            marker_ids = [self._relation_tokenizer.convert_tokens_to_ids(marker) for marker in markers]
            try:
                m1, m2, m3, m4 = (input_ids.index(marker_id) for marker_id in marker_ids)
            except ValueError:
                return None

            e1_mask = torch.zeros_like(encoded["input_ids"])
            e2_mask = torch.zeros_like(encoded["input_ids"])
            e1_mask[0, m1 + 1:m2] = 1
            e2_mask[0, m3 + 1:m4] = 1
            if not e1_mask.any() or not e2_mask.any():
                return None

            inputs = {
                "input_ids": encoded["input_ids"].to(self.device),
                "attention_mask": encoded["attention_mask"].to(self.device),
                "e1_mask": e1_mask.to(self.device),
                "e2_mask": e2_mask.to(self.device),
            }
            logits = self._relation_model(**inputs)[0]
            probabilities = torch.softmax(logits, dim=-1)
            prediction = int(logits.argmax().item())
            return {
                "relation_type": specification["labels"][prediction],
                "confidence": round(float(probabilities[prediction].item()), 4),
                "probabilities": {
                    label: round(float(probability), 4)
                    for label, probability in zip(specification["labels"], probabilities.tolist())
                },
            }


_runtime: ModelRuntime | None = None
_runtime_key: tuple[str, str, str | None] | None = None
_runtime_lock = threading.Lock()


def get_model_runtime() -> ModelRuntime:
    global _runtime, _runtime_key
    if has_app_context():
        if not current_app.config.get("MODEL_INFERENCE_ENABLED", True):
            raise ModelUnavailableError("Model inference is disabled")
        manifest = current_app.config.get("MODEL_MANIFEST", str(DEFAULT_MANIFEST))
        device = current_app.config.get("MODEL_DEVICE", "auto")
        cache_dir = current_app.config.get("MODEL_HF_CACHE")
    else:
        manifest, device, cache_dir = str(DEFAULT_MANIFEST), "auto", None
    key = (str(manifest), str(device), cache_dir)
    with _runtime_lock:
        if _runtime is None or _runtime_key != key:
            _runtime = ModelRuntime(Path(manifest), device=str(device), cache_dir=cache_dir)
            _runtime_key = key
    return _runtime


def reset_model_runtime() -> None:
    """Drop the cached runtime; intended for tests and controlled model replacement."""
    global _runtime, _runtime_key
    with _runtime_lock:
        _runtime = None
        _runtime_key = None
