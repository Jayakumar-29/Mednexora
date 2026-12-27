"""
NexoraLens TrOCR Multi-Font Medical & Handwritten Script Training Pipeline.

Generates a diverse, realistic multi-font prescription & clinical report line dataset
across 30+ distinct fonts (Handwritten/Script, Serif, Sans-Serif, Monospace, Bold, Italic)
with clinical vocabulary from MedNexora's prescription catalog, realistic ink colors,
paper tints, slight skew, and scan noise.

Trains the TrOCR decoder (`microsoft/trocr-small-handwritten` with frozen ViT encoder
to preserve cursive recognition), benchmarks Baseline vs Fine-Tuned strictly on unseen
held-out test lines (CER, WER, CharAcc per font family), applies a production quality
gate, and saves the best model + telemetry JSON.
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import torch
from jiwer import cer as compute_cer, wer as compute_wer
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from torch.utils.data import DataLoader, Dataset
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.nexoralens_trocr import (
    BASE_TROCR_REPO,
    MODELS_DIR,
    TROCR_METRICS_PATH,
    TROCR_MODEL_DIR,
)

WIN_FONTS_DIR = Path(r"C:\Windows\Fonts")
EVAL_OUT_PATH = BACKEND_DIR / "evaluation_outputs" / "nexoralens_fonts_trocr_eval.json"

FONT_FAMILIES: Dict[str, List[str]] = {
    "handwritten_script": [
        "Inkfree.ttf",
        "segoepr.ttf",
        "segoeprb.ttf",
        "segoesc.ttf",
        "segoescb.ttf",
        "LHANDW.TTF",
        "BRUSHSCI.TTF",
        "MISTRAL.TTF",
        "PRISTINA.TTF",
        "SCRIPTBL.TTF",
        "FRSCRIPT.TTF",
        "Gabriola.ttf",
        "comic.ttf",
        "comici.ttf",
    ],
    "sans_serif": [
        "arial.ttf",
        "arialbd.ttf",
        "ariali.ttf",
        "ARIALN.TTF",
        "calibri.ttf",
        "calibrib.ttf",
        "calibrii.ttf",
        "verdana.ttf",
        "tahoma.ttf",
        "trebuc.ttf",
        "Candara.ttf",
        "corbel.ttf",
        "segoeui.ttf",
        "bahnschrift.ttf",
    ],
    "serif": [
        "times.ttf",
        "timesbd.ttf",
        "timesi.ttf",
        "georgia.ttf",
        "georgiab.ttf",
        "georgiai.ttf",
        "cambriab.ttf",
        "cambriai.ttf",
        "sylfaen.ttf",
    ],
    "monospace": [
        "cour.ttf",
        "courbd.ttf",
        "couri.ttf",
        "consola.ttf",
        "consolab.ttf",
        "consolai.ttf",
    ],
}

# Disjoint Train vs Held-Out Test clinical texts
TRAIN_TEXTS: List[str] = [
    "Tab. Paracetamol 650mg 1-0-1 After Food 3 Days",
    "Tab. Dolo 650mg SOS for fever",
    "Tab. Pantoprazole 40mg 1-0-0 Before Food 5 Days",
    "Tab. Pan 40mg OD empty stomach",
    "Tab. Azithromycin 500mg 1-0-0 After Food 5 Days",
    "Cap. Amoxicillin 500mg 1-1-1 5 Days",
    "Tab. Augmentin 625mg BD x 5 Days",
    "Tab. Cetirizine 10mg 0-0-1 Night 5 Days",
    "Tab. Montelukast 10mg HS After Food",
    "Tab. Ibuprofen 400mg 1-0-1 After Food",
    "Tab. Metformin 500mg 1-0-1 After Food 30 Days",
    "Tab. Amlodipine 5mg 1-0-0 Morning",
    "Tab. Telmisartan 40mg OD After Breakfast",
    "Tab. Atorvastatin 10mg 0-0-1 Bedtime",
    "Tab. Ecosprin 75mg 0-1-0 After Lunch",
    "Tab. Aceclofenac 100mg BD x 5 Days",
    "Syr. Ambroxol 10ml TDS After Food",
    "Tab. Rabeprazole 20mg Before Breakfast",
    "Tab. Omeprazole 20mg 1-0-0 Before Food",
    "Cap. Doxycycline 100mg BD x 7 Days",
    "Tab. Levocetirizine 5mg 0-0-1 5 Days",
    "Tab. Cefixime 200mg BD x 5 Days",
    "Tab. Ciprofloxacin 500mg BD 5 Days",
    "Tab. Multivitamin OD After Lunch 15 Days",
    "ORS Powder 1 sachet in 1L water",
    "Dr. Rajesh Sharma, MD Cardiology",
    "Dr. Anitha Rao, MD General Medicine",
    "Dr. R. Sundaram, MBBS MD",
    "Diagnosis: Acute Viral Fever",
    "Diagnosis: Essential Hypertension",
    "Diagnosis: Type 2 Diabetes Mellitus",
    "Diagnosis: Allergic Rhinitis",
    "Diagnosis: Acid Peptic Disease",
    "BP 120/80 mmHg Pulse 76 bpm",
    "BP 138/88 mmHg SpO2 98%",
    "Temp 100.2 F Pulse 88 bpm",
    "Hemoglobin 12.8 g/dL Normal",
    "HbA1c 6.5% Fasting Glucose 118 mg/dL",
    "TSH 2.9 uIU/mL Within Range",
    "Review after 5 days with reports",
    "Drink plenty of warm fluids and rest",
    "Avoid spicy and oily foods",
    "Apollo Medical Centre, Coimbatore",
    "KMCH Multi-Specialty Hospital",
    "GKNM Hospital Outpatient Dept",
]

TEST_TEXTS: List[str] = [
    "Tab. Paracetamol 500mg 1-1-1 After Food",
    "Tab. Pan 40mg 1-0-0 Before Breakfast",
    "Tab. Azithral 500mg OD x 3 Days",
    "Cap. Augmentin 625 Duo BD 5 Days",
    "Tab. Telma 40mg Morning After Food",
    "Tab. Atorva 10mg 0-0-1 After Dinner",
    "Tab. Glycomet 500mg 1-0-1 After Meals",
    "Tab. Montair LC 0-0-1 Night 10 Days",
    "Tab. Hifenac TH BD After Food 5 Days",
    "Tab. Razo 20mg OD Before Food",
    "Dr. Malathi Narayanan, DM Cardio",
    "Diagnosis: Upper Respiratory Infection",
    "Diagnosis: Mild Iron Deficiency Anemia",
    "BP 126/82 mmHg Temp 98.6 F",
    "Hemoglobin 10.6 g/dL Low",
    "Total Cholesterol 218 mg/dL High",
    "Follow up after 7 days in OPD",
    "Complete full antibiotic course",
    "City Care Multispeciality Clinic",
    "PSG Hospitals Emergency Desk",
]

INK_COLORS = [
    (15, 20, 28),    # black
    (12, 34, 92),    # dark blue pen
    (22, 46, 128),   # royal blue ballpoint
    (40, 40, 48),    # charcoal
    (30, 30, 75),    # navy ink
]

BG_COLORS = [
    (255, 255, 255),
    (250, 248, 242),
    (245, 247, 250),
    (252, 250, 245),
]


def _discover_available_fonts() -> List[Tuple[str, str, Path]]:
    found: List[Tuple[str, str, Path]] = []
    for family, names in FONT_FAMILIES.items():
        for fname in names:
            p = WIN_FONTS_DIR / fname
            if p.exists():
                found.append((family, fname, p))
    return found


def _render_text_line(text: str, font_path: Path, rng: random.Random) -> Image.Image:
    font_size = rng.randint(28, 38)
    font = ImageFont.truetype(str(font_path), font_size)
    bg = rng.choice(BG_COLORS)
    ink = rng.choice(INK_COLORS)

    # Measure text bounding box accurately
    dummy = Image.new("RGB", (10, 10), bg)
    d0 = ImageDraw.Draw(dummy)
    bbox = d0.textbbox((0, 0), text, font=font)
    tw = max(40, bbox[2] - bbox[0])
    th = max(24, bbox[3] - bbox[1])

    pad_x, pad_y = 20, 14
    img = Image.new("RGB", (tw + pad_x * 2, th + pad_y * 2), bg)
    draw = ImageDraw.Draw(img)
    draw.text((pad_x - bbox[0], pad_y - bbox[1]), text, fill=ink, font=font)

    # Slight realistic rotation
    angle = rng.uniform(-1.8, 1.8)
    img = img.rotate(angle, expand=True, fillcolor=bg)

    # Subtle paper noise / scan blur on subset
    if rng.random() < 0.35:
        arr = np.asarray(img, dtype=np.int16)
        noise = np.random.default_rng(rng.randint(0, 99999)).integers(-7, 8, size=arr.shape)
        img = Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8), mode="RGB")
    if rng.random() < 0.25:
        img = img.filter(ImageFilter.GaussianBlur(radius=0.5))

    return img


def build_multifont_datasets(seed: int = 42) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Tuple[str, str, Path]]]:
    rng = random.Random(seed)
    fonts = _discover_available_fonts()
    if not fonts:
        raise RuntimeError("No Windows TrueType fonts discovered in C:\\Windows\\Fonts")

    train_samples: List[Dict[str, Any]] = []
    # 7 diverse samples per font (~300 total crisp multi-font training images)
    for family, fname, fpath in fonts:
        chosen = rng.sample(TRAIN_TEXTS, k=min(7, len(TRAIN_TEXTS)))
        for txt in chosen:
            train_samples.append({
                "image": _render_text_line(txt, fpath, rng),
                "text": txt,
                "font_family": family,
                "font_file": fname,
            })

    rng.shuffle(train_samples)

    test_samples: List[Dict[str, Any]] = []
    # 2 unseen held-out test lines per font (~86 total across all font families)
    for family, fname, fpath in fonts:
        chosen = rng.sample(TEST_TEXTS, k=min(2, len(TEST_TEXTS)))
        for txt in chosen:
            test_samples.append({
                "image": _render_text_line(txt, fpath, rng),
                "text": txt,
                "font_family": family,
                "font_file": fname,
            })

    return train_samples, test_samples, fonts


class FontOCRDataset(Dataset):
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


def evaluate_model(
    model: VisionEncoderDecoderModel,
    processor: TrOCRProcessor,
    samples: List[Dict[str, Any]],
    batch_size: int = 8,
) -> Dict[str, Any]:
    model.eval()
    preds: List[str] = []
    refs: List[str] = []
    by_family_raw: Dict[str, Tuple[List[str], List[str]]] = {}

    t0 = time.perf_counter()
    with torch.no_grad():
        for i in range(0, len(samples), batch_size):
            batch = samples[i : i + batch_size]
            pv = processor(images=[s["image"] for s in batch], return_tensors="pt").pixel_values
            gen_ids = model.generate(pv, max_new_tokens=48, min_length=2, num_beams=1)
            batch_preds = processor.batch_decode(gen_ids, skip_special_tokens=True)
            for s, pr in zip(batch, batch_preds):
                ref_n = " ".join(s["text"].strip().split())
                pred_n = " ".join((pr or "").strip().split()) or "-"
                refs.append(ref_n)
                preds.append(pred_n)
                rf, pf = by_family_raw.setdefault(s["font_family"], ([], []))
                rf.append(ref_n)
                pf.append(pred_n)

    elapsed_s = round(time.perf_counter() - t0, 2)
    overall_cer = round(float(compute_cer(refs, preds)), 4)
    overall_wer = round(float(compute_wer(refs, preds)), 4)
    char_acc = round(max(0.0, (1.0 - overall_cer) * 100.0), 2)

    by_family = {}
    for fam, (rf, pf) in by_family_raw.items():
        f_cer = round(float(compute_cer(rf, pf)), 4)
        f_wer = round(float(compute_wer(rf, pf)), 4)
        by_family[fam] = {
            "samples": len(rf),
            "cer": f_cer,
            "wer": f_wer,
            "char_accuracy_pct": round(max(0.0, (1.0 - f_cer) * 100.0), 2),
        }

    examples = [
        {
            "font_family": samples[i]["font_family"],
            "font_file": samples[i]["font_file"],
            "ground_truth": refs[i],
            "predicted": preds[i],
        }
        for i in range(min(10, len(samples)))
    ]

    return {
        "evaluated_samples": len(refs),
        "cer": overall_cer,
        "wer": overall_wer,
        "char_accuracy_pct": char_acc,
        "eval_time_s": elapsed_s,
        "per_font_family": by_family,
        "sample_predictions": examples,
    }


def train_fonts_trocr() -> Dict[str, Any]:
    print("=== Step 1/4: Generating Multi-Font Medical Prescription Dataset ===")
    train_samples, test_samples, fonts = build_multifont_datasets()
    print(f"Fonts loaded: {len(fonts)} | Train images: {len(train_samples)} | Held-Out Test images: {len(test_samples)}")

    print("=== Step 2/4: Loading Pretrained TrOCR Small Handwritten Model ===")
    processor = TrOCRProcessor.from_pretrained(BASE_TROCR_REPO, local_files_only=True)
    model = VisionEncoderDecoderModel.from_pretrained(BASE_TROCR_REPO, local_files_only=True)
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

    print("=== Step 3/4: Evaluating Baseline TrOCR on Multi-Font Held-Out Test Set ===")
    baseline = evaluate_model(model, processor, test_samples)
    print(f"Baseline CER={baseline['cer']} | WER={baseline['wer']} | CharAcc={baseline['char_accuracy_pct']}%")

    print("=== Step 4/4: Fine-Tuning Decoder (Frozen ViT Encoder) Across All Font Families ===")
    for p in model.encoder.parameters():
        p.requires_grad = False

    loader = DataLoader(FontOCRDataset(train_samples, processor), batch_size=8, shuffle=True)
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=2e-5, weight_decay=0.01)

    t0 = time.perf_counter()
    epochs = 2
    epoch_losses: List[float] = []
    model.train()
    for ep in range(epochs):
        tot = 0.0
        steps = 0
        for batch in loader:
            optimizer.zero_grad()
            loss = model(pixel_values=batch["pixel_values"], labels=batch["labels"]).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable, 1.0)
            optimizer.step()
            tot += float(loss.item())
            steps += 1
        avg_loss = round(tot / max(1, steps), 4)
        epoch_losses.append(avg_loss)
        print(f"  Epoch {ep + 1}/{epochs} avg_loss={avg_loss}")
    train_time_s = round(time.perf_counter() - t0, 2)

    print("=== Evaluating Fine-Tuned Multi-Font TrOCR ===")
    finetuned = evaluate_model(model, processor, test_samples)
    print(f"Fine-Tuned CER={finetuned['cer']} | WER={finetuned['wer']} | CharAcc={finetuned['char_accuracy_pct']}%")

    promoted = finetuned["cer"] <= baseline["cer"]
    if not promoted:
        print("Quality gate: reverting to baseline weights because fine-tuned CER did not beat baseline.")
        model = VisionEncoderDecoderModel.from_pretrained(BASE_TROCR_REPO, local_files_only=True)
        active = baseline
    else:
        active = finetuned

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(TROCR_MODEL_DIR))
    processor.save_pretrained(str(TROCR_MODEL_DIR))

    family_summary = {
        fam: [fn for f, fn, _ in fonts if f == fam]
        for fam in FONT_FAMILIES
    }

    report = {
        "model_name": "NexoraLens TrOCR v2.0 (Multi-Font Prescription & Script Decoder)" if promoted else "NexoraLens TrOCR v2.0 (Base Handwritten Checkpoint)",
        "base_architecture": BASE_TROCR_REPO,
        "parameter_count": int(sum(p.numel() for p in model.parameters())),
        "is_fine_tuned": promoted,
        "datasets_count": len(fonts),
        "font_families": family_summary,
        "total_train_samples": len(train_samples),
        "total_test_samples": len(test_samples),
        "training_epochs": epochs,
        "epoch_losses": epoch_losses,
        "training_time_s": train_time_s,
        "baseline_before": baseline,
        "finetuned_after": finetuned,
        "cer": active["cer"],
        "wer": active["wer"],
        "char_accuracy_pct": active["char_accuracy_pct"],
    }
    TROCR_METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    EVAL_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved model -> {TROCR_MODEL_DIR}")
    print(f"Saved metrics -> {TROCR_METRICS_PATH}")
    return report


if __name__ == "__main__":
    train_fonts_trocr()
