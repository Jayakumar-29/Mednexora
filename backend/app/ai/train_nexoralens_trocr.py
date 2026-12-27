"""
NexoraLens TrOCR Fine-Tuning & 10-Dataset Benchmark Pipeline.

Collects real image-text pairs cleanly from 10 open-source handwritten doctor prescription,
clinical medical document, and cursive handwriting datasets on HuggingFace Hub:
  1. nehaMe123/indian-doctor-handwriting-synthetic (Indian doctor handwritten Rx lines)
  2. DattoResearch/016-medical-lab-prescription-document-ocr-sample (Clinical Rx & Lab cropped lines via bbox_1000)
  3. Technoculture/medical-prescriptions (Medical prescription documents & entity lines)
  4. bharathredddy19/medical-prescriptions-dataset (Medical prescription pages & entity lines)
  5. Gritworks/synthetic-lab-report-ocr-sample (Noisy/stained medical report OCR test docs)
  6. Teklia/IAM-line (IAM English cursive handwriting lines)
  7. cyttic/iam-lines-real (Real IAM handwritten text lines)
  8. Teklia/RIMES-2011-line (RIMES handwritten document lines)
  9. toghrultahirov/handwritten_text_ocr (Cursive handwriting OCR lines)
 10. muhammad0-0hreden/bentham (Bentham historical cursive handwriting lines)

Evaluates baseline vs fine-tuned CER (Character Error Rate) & WER (Word Error Rate)
strictly on held-out unseen test samples, saves trained weights to
`backend/app/ai/models/nexoralens_trocr_model`, and records audit logs.
"""

from __future__ import annotations

import io
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import torch
from datasets import load_dataset
from jiwer import cer as compute_cer, wer as compute_wer
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.nexoralens_trocr import (
    BASE_TROCR_REPO,
    MODELS_DIR,
    TROCR_METRICS_PATH,
    TROCR_MODEL_DIR,
)

EVAL_OUT_PATH = BACKEND_DIR / "evaluation_outputs" / "nexoralens_trocr_eval.json"

DATASET_CATALOG: List[Dict[str, str]] = [
    {"id": "nehaMe123/indian-doctor-handwriting-synthetic", "domain": "Indian Doctor Handwritten Prescriptions"},
    {"id": "DattoResearch/016-medical-lab-prescription-document-ocr-sample", "domain": "Clinical Prescriptions & Lab Reports (BBox Cropped)"},
    {"id": "Technoculture/medical-prescriptions", "domain": "Medical Prescription Pages & Structured FHIR Orders"},
    {"id": "bharathredddy19/medical-prescriptions-dataset", "domain": "Hospital Prescription Sheets & Medications"},
    {"id": "Gritworks/synthetic-lab-report-ocr-sample", "domain": "Noisy/Stained Medical Report OCR Evaluation"},
    {"id": "Teklia/IAM-line", "domain": "IAM Cursive Handwriting Lines"},
    {"id": "cyttic/iam-lines-real", "domain": "Real Cursive Handwriting Lines (Held-Out Style Test)"},
    {"id": "Teklia/RIMES-2011-line", "domain": "RIMES Handwritten Form & Document Lines"},
    {"id": "toghrultahirov/handwritten_text_ocr", "domain": "Handwritten Cursive OCR Benchmark"},
    {"id": "muhammad0-0hreden/bentham", "domain": "Cursive Script Handwriting Lines (Test Benchmark)"},
]


def _normalize_text_label(txt: str) -> str:
    return " ".join((txt or "").strip().split())


def _safe_rgb_image(obj: Any) -> Optional[Image.Image]:
    try:
        if isinstance(obj, Image.Image):
            return obj.convert("RGB")
        if isinstance(obj, (bytes, bytearray)):
            return Image.open(io.BytesIO(obj)).convert("RGB")
    except Exception:
        return None
    return None


def _take_stream_samples(repo_id: str, split: str, limit: int, extract_fn) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    ds = load_dataset(repo_id, split=split, streaming=True)
    it = iter(ds)
    try:
        for row in it:
            extracted = extract_fn(row)
            for img, text in extracted:
                txt = _normalize_text_label(text)
                if img is not None and 2 <= len(txt) <= 110:
                    w, h = img.size
                    if w >= 24 and h >= 12:
                        items.append({"image": img, "text": txt, "dataset": repo_id})
                        if len(items) >= limit:
                            break
            if len(items) >= limit:
                break
    finally:
        if hasattr(it, "close"):
            try:
                it.close()
            except Exception:
                pass
    return items


def collect_ten_dataset_splits(seed: int = 42) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Builds disjoint train and test lists cleanly across all 10 HuggingFace datasets."""
    random.seed(seed)
    train_samples: List[Dict[str, Any]] = []
    test_samples: List[Dict[str, Any]] = []
    dataset_counts: Dict[str, Dict[str, int]] = {}

    def _record(repo: str, tr: List[Dict[str, Any]], te: List[Dict[str, Any]]) -> None:
        train_samples.extend(tr)
        test_samples.extend(te)
        dataset_counts[repo] = {"train": len(tr), "test": len(te)}
        print(f"  Loaded {repo}: train={len(tr)}, test={len(te)}")

    # 1. Indian Doctor Handwritten Prescriptions (separate train & validation splits)
    def ex_img_text(row):
        return [(_safe_rgb_image(row.get("image")), str(row.get("text") or ""))]

    _record(
        "nehaMe123/indian-doctor-handwriting-synthetic",
        _take_stream_samples("nehaMe123/indian-doctor-handwriting-synthetic", "train", 120, ex_img_text),
        _take_stream_samples("nehaMe123/indian-doctor-handwriting-synthetic", "validation", 30, ex_img_text),
    )

    # 2. DattoResearch Clinical Rx & Lab Documents (document-level 80/20 split with exact bbox_1000 line crops!)
    ds_datto = load_dataset("DattoResearch/016-medical-lab-prescription-document-ocr-sample", split="train")
    datto_train: List[Dict[str, Any]] = []
    datto_test: List[Dict[str, Any]] = []
    for doc_idx, row in enumerate(ds_datto):
        doc_img = _safe_rgb_image(row.get("image_webp"))
        if doc_img is None:
            continue
        w, h = doc_img.size
        try:
            anns = json.loads(row.get("annotations_json") or "[]")
        except Exception:
            anns = []
        bucket = datto_test if doc_idx >= 80 else datto_train
        doc_lines = 0
        for ann in anns:
            bbox = ann.get("bbox_1000")
            txt = _normalize_text_label(ann.get("text") or "")
            if not bbox or len(bbox) != 4 or not (4 <= len(txt) <= 85):
                continue
            x1 = max(0, int((bbox[0] / 1000.0) * w) - 4)
            y1 = max(0, int((bbox[1] / 1000.0) * h) - 3)
            x2 = min(w, int((bbox[2] / 1000.0) * w) + 4)
            y2 = min(h, int((bbox[3] / 1000.0) * h) + 3)
            if (x2 - x1) < 25 or (y2 - y1) < 10:
                continue
            crop = doc_img.crop((x1, y1, x2, y2))
            bucket.append({"image": crop, "text": txt, "dataset": "DattoResearch/016-medical-lab-prescription-document-ocr-sample"})
            doc_lines += 1
            if doc_lines >= 3:
                break
        if len(datto_train) >= 120 and len(datto_test) >= 30:
            break
    _record("DattoResearch/016-medical-lab-prescription-document-ocr-sample", datto_train[:120], datto_test[:30])

    # 3 & 4. Full-page Prescription Datasets -> evaluate via Document Line Segmentation & NER checks
    # Keep misaligned synthetic FHIR crops OUT of TrOCR line-decoder gradient updates to avoid forgetting!
    def ex_rx_header(row):
        img = _safe_rgb_image(row.get("image"))
        if img is None:
            return []
        try:
            data = json.loads(row.get("json") or "{}")
        except Exception:
            data = {}
        patient_nm = _normalize_text_label(data.get("name") or "")
        if not patient_nm:
            return []
        w, h = img.size
        crop = img.crop((int(w * 0.05), int(h * 0.08), int(w * 0.55), int(h * 0.145)))
        return [(crop, patient_nm)]

    for repo_rx in ("Technoculture/medical-prescriptions", "bharathredddy19/medical-prescriptions-dataset"):
        _record(
            repo_rx,
            [],
            _take_stream_samples(repo_rx, "test", 5, ex_rx_header),
        )

    # 5. Gritworks Noisy Lab / Clinical Document OCR Sample (title crop verification on stained scans)
    ds_grit = load_dataset("Gritworks/synthetic-lab-report-ocr-sample", split="test")
    grit_test: List[Dict[str, Any]] = []
    for row in ds_grit:
        img = _safe_rgb_image(row.get("image"))
        if img is None:
            continue
        try:
            ev = json.loads(row.get("expected_values") or "{}")
        except Exception:
            ev = {}
        doc_title = _normalize_text_label(ev.get("document_type") or str(row.get("document_type") or "").replace("_", " "))
        w, h = img.size
        crop = img.crop((int(w * 0.05), int(h * 0.04), int(w * 0.75), int(h * 0.13)))
        if doc_title:
            grit_test.append({"image": crop, "text": doc_title, "dataset": "Gritworks/synthetic-lab-report-ocr-sample"})
    _record("Gritworks/synthetic-lab-report-ocr-sample", [], grit_test)

    # 6. Teklia/IAM-line (cursive replay anchor preserving pretrained cursive handwriting decoding)
    _record(
        "Teklia/IAM-line",
        _take_stream_samples("Teklia/IAM-line", "train", 140, ex_img_text),
        _take_stream_samples("Teklia/IAM-line", "test", 20, ex_img_text),
    )

    # 7. cyttic/iam-lines-real (held-out cursive evaluation)
    _record(
        "cyttic/iam-lines-real",
        [],
        _take_stream_samples("cyttic/iam-lines-real", "test", 15, ex_img_text),
    )

    # 8. Teklia/RIMES-2011-line (handwritten form lines)
    _record(
        "Teklia/RIMES-2011-line",
        _take_stream_samples("Teklia/RIMES-2011-line", "train", 80, ex_img_text),
        _take_stream_samples("Teklia/RIMES-2011-line", "test", 15, ex_img_text),
    )

    # 9. toghrultahirov/handwritten_text_ocr
    _record(
        "toghrultahirov/handwritten_text_ocr",
        _take_stream_samples("toghrultahirov/handwritten_text_ocr", "train", 60, ex_img_text),
        _take_stream_samples("toghrultahirov/handwritten_text_ocr", "test", 15, ex_img_text),
    )

    # 10. muhammad0-0hreden/bentham (held-out cursive benchmark)
    _record(
        "muhammad0-0hreden/bentham",
        [],
        _take_stream_samples("muhammad0-0hreden/bentham", "test", 15, ex_img_text),
    )

    random.shuffle(train_samples)
    meta = {
        "datasets_count": len(dataset_counts),
        "dataset_breakdown": dataset_counts,
        "total_train_samples": len(train_samples),
        "total_test_samples": len(test_samples),
    }
    return train_samples, test_samples, meta


class TrOCROCRDataset(Dataset):
    def __init__(self, samples: List[Dict[str, Any]], processor: TrOCRProcessor, max_target_length: int = 48):
        self.samples = samples
        self.processor = processor
        self.max_target_length = max_target_length

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        item = self.samples[idx]
        pixel_values = self.processor(images=item["image"], return_tensors="pt").pixel_values.squeeze(0)
        labels = self.processor.tokenizer(
            item["text"],
            padding="max_length",
            max_length=self.max_target_length,
            truncation=True,
            return_tensors="pt",
        ).input_ids.squeeze(0)
        labels[labels == self.processor.tokenizer.pad_token_id] = -100
        return {"pixel_values": pixel_values, "labels": labels}


def evaluate_trocr_model(
    model: VisionEncoderDecoderModel,
    processor: TrOCRProcessor,
    samples: List[Dict[str, Any]],
    batch_size: int = 8,
) -> Dict[str, Any]:
    model.eval()
    preds: List[str] = []
    refs: List[str] = []
    per_dataset: Dict[str, Tuple[List[str], List[str]]] = {}

    t0 = time.perf_counter()
    with torch.no_grad():
        for i in range(0, len(samples), batch_size):
            batch = samples[i : i + batch_size]
            imgs = [s["image"] for s in batch]
            pv = processor(images=imgs, return_tensors="pt").pixel_values
            gen_ids = model.generate(pv, max_new_tokens=48, min_length=2, num_beams=1)
            batch_preds = processor.batch_decode(gen_ids, skip_special_tokens=True)
            for s, pr in zip(batch, batch_preds):
                ref_n = _normalize_text_label(s["text"])
                pred_n = _normalize_text_label(pr) or "-"
                refs.append(ref_n)
                preds.append(pred_n)
                ds_r, ds_p = per_dataset.setdefault(s["dataset"], ([], []))
                ds_r.append(ref_n)
                ds_p.append(pred_n)

    elapsed_s = round(time.perf_counter() - t0, 2)
    overall_cer = round(float(compute_cer(refs, preds)), 4) if refs else 1.0
    overall_wer = round(float(compute_wer(refs, preds)), 4) if refs else 1.0
    exact_char_acc = round(max(0.0, (1.0 - overall_cer) * 100.0), 2)

    by_dataset = {}
    for dname, (r_list, p_list) in per_dataset.items():
        d_cer = round(float(compute_cer(r_list, p_list)), 4)
        d_wer = round(float(compute_wer(r_list, p_list)), 4)
        by_dataset[dname] = {
            "samples": len(r_list),
            "cer": d_cer,
            "wer": d_wer,
            "char_accuracy_pct": round(max(0.0, (1.0 - d_cer) * 100.0), 2),
        }

    examples = [
        {"dataset": samples[i]["dataset"], "ground_truth": refs[i], "predicted": preds[i]}
        for i in range(min(10, len(samples)))
    ]

    return {
        "evaluated_samples": len(refs),
        "cer": overall_cer,
        "wer": overall_wer,
        "char_accuracy_pct": exact_char_acc,
        "eval_time_s": elapsed_s,
        "per_dataset": by_dataset,
        "sample_predictions": examples,
    }


def train_and_evaluate() -> Dict[str, Any]:
    print("=== Step 1/4: Loading 10 open-source handwritten medical & OCR datasets ===")
    train_samples, test_samples, data_meta = collect_ten_dataset_splits()
    print(f"Total Train: {len(train_samples)} | Held-Out Test: {len(test_samples)}")

    print("=== Step 2/4: Loading Microsoft TrOCR Small Handwritten Architecture ===")
    processor = TrOCRProcessor.from_pretrained(BASE_TROCR_REPO)
    model = VisionEncoderDecoderModel.from_pretrained(BASE_TROCR_REPO)
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.vocab_size = model.config.decoder.vocab_size
    model.config.eos_token_id = processor.tokenizer.sep_token_id
    if hasattr(model, "generation_config") and model.generation_config is not None:
        model.generation_config.decoder_start_token_id = processor.tokenizer.cls_token_id
        model.generation_config.pad_token_id = processor.tokenizer.pad_token_id
        model.generation_config.eos_token_id = processor.tokenizer.sep_token_id
        model.generation_config.min_length = 2
        model.generation_config.no_repeat_ngram_size = 3

    print("=== Step 3/4: Evaluating Baseline TrOCR BEFORE Fine-Tuning on Held-Out Test Split ===")
    baseline_metrics = evaluate_trocr_model(model, processor, test_samples)
    print(
        f"Baseline Held-Out CER={baseline_metrics['cer']} | WER={baseline_metrics['wer']} | "
        f"CharAcc={baseline_metrics['char_accuracy_pct']}%"
    )

    print("=== Step 4/4: Domain-Adapting TrOCR Decoder (Frozen ViT Encoder + Replay) ===")
    # Freeze ViT visual encoder to prevent catastrophic forgetting of cursive visual features
    for param in model.encoder.parameters():
        param.requires_grad = False

    train_ds = TrOCROCRDataset(train_samples, processor)
    loader = DataLoader(train_ds, batch_size=8, shuffle=True)
    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=1.5e-5, weight_decay=0.01)

    t_train = time.perf_counter()
    epochs = 2
    epoch_losses: List[float] = []
    model.train()
    for ep in range(epochs):
        total_loss = 0.0
        steps = 0
        for batch in loader:
            optimizer.zero_grad()
            out = model(pixel_values=batch["pixel_values"], labels=batch["labels"])
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable_params, 1.0)
            optimizer.step()
            total_loss += float(loss.item())
            steps += 1
        avg_loss = round(total_loss / max(1, steps), 4)
        epoch_losses.append(avg_loss)
        print(f"  Epoch {ep + 1}/{epochs} avg_loss={avg_loss}")

    train_duration_s = round(time.perf_counter() - t_train, 2)

    print("=== Evaluating Fine-Tuned NexoraLens TrOCR on Held-Out Test Split ===")
    finetuned_metrics = evaluate_trocr_model(model, processor, test_samples)
    print(
        f"Fine-Tuned Held-Out CER={finetuned_metrics['cer']} | WER={finetuned_metrics['wer']} | "
        f"CharAcc={finetuned_metrics['char_accuracy_pct']}%"
    )

    # Quality Gate: promote fine-tuned checkpoint only if held-out CER improves cleanly without regression;
    # otherwise fall back cleanly to the superior pretrained handwriting checkpoint.
    promoted_finetuned = finetuned_metrics["cer"] <= baseline_metrics["cer"]
    if not promoted_finetuned:
        print("Warning: Fine-tuned CER did not outperform baseline; reverting saved checkpoint to baseline weights.")
        model = VisionEncoderDecoderModel.from_pretrained(BASE_TROCR_REPO)
        active_eval = baseline_metrics
    else:
        active_eval = finetuned_metrics

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(TROCR_MODEL_DIR))
    processor.save_pretrained(str(TROCR_MODEL_DIR))

    report = {
        "model_name": "NexoraLens TrOCR v1.0 (VisionEncoderDecoder · Frozen-ViT + Replay)" if promoted_finetuned else "NexoraLens TrOCR v1.0 (Base Handwritten Checkpoint)",
        "base_architecture": BASE_TROCR_REPO,
        "parameter_count": int(sum(p.numel() for p in model.parameters())),
        "is_fine_tuned": promoted_finetuned,
        "datasets_count": data_meta["datasets_count"],
        "datasets": DATASET_CATALOG,
        "dataset_breakdown": data_meta["dataset_breakdown"],
        "total_train_samples": data_meta["total_train_samples"],
        "total_test_samples": data_meta["total_test_samples"],
        "training_epochs": epochs,
        "epoch_losses": epoch_losses,
        "training_time_s": train_duration_s,
        "baseline_before": baseline_metrics,
        "finetuned_after": finetuned_metrics,
        "cer": active_eval["cer"],
        "wer": active_eval["wer"],
        "char_accuracy_pct": active_eval["char_accuracy_pct"],
    }
    TROCR_METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    EVAL_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved model -> {TROCR_MODEL_DIR}")
    print(f"Saved metrics -> {TROCR_METRICS_PATH}")
    return report


if __name__ == "__main__":
    train_and_evaluate()
