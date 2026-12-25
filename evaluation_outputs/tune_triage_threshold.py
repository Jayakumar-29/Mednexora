"""
Part A.4: Select low-confidence thresholds STRICTLY using 5-fold stratified CV on
training data + a training/dev-only vague-query set (ZERO test queries used).
"""
import os
import sys
import warnings
warnings.filterwarnings("ignore")

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedKFold

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.ai.clinical_engine import (
    ClinicalIntelligenceEngine,
    EVERYDAY_TRAINING_CORPUS,
    _clean_issue_prototype_text,
    _load_embedder,
)

# Dev-only non-specific / vague inputs (strictly disjoint from any eval/test queries)
DEV_VAGUE_QUERIES = [
    "Not feeling great overall today",
    "Just feel strange and a bit off",
    "I feel weird without any specific symptom",
    "Hard to describe what feels wrong right now",
    "General odd feeling since this morning",
    "Something seems wrong but no clear pain",
]


def main():
    recs = ClinicalIntelligenceEngine._load_csv()
    embedder = _load_embedder()

    issue_texts = [_clean_issue_prototype_text(r) for r in recs]
    issue_embs = embedder.encode(issue_texts, normalize_embeddings=True, show_progress_bar=False)

    # Use single unique everyday training utterances + CSV issue titles for clean CV (avoid duplicate leakage across folds)
    X_texts = []
    y_depts = []
    for dept, exs in EVERYDAY_TRAINING_CORPUS.items():
        for ex in exs:
            X_texts.append(ex)
            y_depts.append(dept)
    for r in recs:
        X_texts.append(r["health_issue"])
        y_depts.append(r["department_name"])

    X_emb = embedder.encode(X_texts, normalize_embeddings=True, show_progress_bar=False)
    y_arr = np.array(y_depts)

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    val_probs = np.zeros(len(X_texts))
    val_margins = np.zeros(len(X_texts))
    val_sims = np.max(cosine_similarity(X_emb, issue_embs), axis=1)
    val_correct = np.zeros(len(X_texts), dtype=bool)

    for tr_idx, va_idx in skf.split(X_emb, y_arr):
        clf = LogisticRegression(C=6.0, max_iter=1500, class_weight="balanced", random_state=42)
        clf.fit(X_emb[tr_idx], y_arr[tr_idx])
        probs = clf.predict_proba(X_emb[va_idx])
        sorted_p = np.sort(probs, axis=1)[:, ::-1]
        val_probs[va_idx] = sorted_p[:, 0]
        val_margins[va_idx] = sorted_p[:, 0] - sorted_p[:, 1]
        preds = clf.classes_[np.argmax(probs, axis=1)]
        val_correct[va_idx] = (preds == y_arr[va_idx])

    # Fit full model on train only to inspect dev vague queries
    full_clf = LogisticRegression(C=6.0, max_iter=1500, class_weight="balanced", random_state=42)
    full_clf.fit(X_emb, y_arr)
    vague_emb = embedder.encode(DEV_VAGUE_QUERIES, normalize_embeddings=True, show_progress_bar=False)
    vague_probs_all = full_clf.predict_proba(vague_emb)
    vague_sorted = np.sort(vague_probs_all, axis=1)[:, ::-1]
    vague_probs = vague_sorted[:, 0]
    vague_sims = np.max(cosine_similarity(vague_emb, issue_embs), axis=1)

    print("5-Fold Stratified CV on Training Corpus (n={}): raw acc = {:.2f}%".format(len(X_texts), 100 * val_correct.mean()))
    print("CV Val max_prob quantiles (incorrect):", np.quantile(val_probs[~val_correct], [0.1, 0.25, 0.5, 0.75]))
    print("CV Val max_prob quantiles (correct):  ", np.quantile(val_probs[val_correct], [0.1, 0.25, 0.5, 0.75]))
    print("CV Val max_sim quantiles (all):       ", np.quantile(val_sims, [0.05, 0.1, 0.25, 0.5]))
    print("\nDev Vague Distractors (disjoint from test):")
    for q, p, s in zip(DEV_VAGUE_QUERIES, vague_probs, vague_sims):
        print(f"  p={p:.3f}, max_sim={s:.3f} | {q!r}")

    # Grid search thresholds on CV Val + Dev Vague ONLY:
    # Goal: catch 100% of dev vague phrases while keeping >=90% of CV-correct clinical utterances confident.
    best = None
    for p_th in [0.22, 0.25, 0.28, 0.30]:
        for s_th in [0.35, 0.40, 0.44, 0.48, 0.52]:
            vague_caught = float(np.mean((vague_probs < p_th) | (vague_sims < s_th)))
            cv_kept = float(np.mean(~((val_probs[val_correct] < p_th) | (val_sims[val_correct] < s_th))))
            cv_wrong_flagged = float(np.mean((val_probs[~val_correct] < p_th) | (val_sims[~val_correct] < s_th)))
            score = vague_caught * 2.0 + cv_kept + 0.5 * cv_wrong_flagged
            print(f"  p<{p_th:.2f} OR sim<{s_th:.2f} -> vague_caught={100*vague_caught:5.1f}%, cv_correct_kept={100*cv_kept:5.1f}%, cv_wrong_flagged={100*cv_wrong_flagged:5.1f}%")
            if vague_caught == 1.0 and (best is None or score > best[0]):
                best = (score, p_th, s_th, vague_caught, cv_kept, cv_wrong_flagged)

    if best:
        print(f"\nSELECTED THRESHOLDS (Val-Only): LOW_CONFIDENCE_PROB_THRESHOLD={best[1]}, LOW_CONFIDENCE_SIM_THRESHOLD={best[2]} (vague_caught={100*best[3]:.1f}%, cv_correct_kept={100*best[4]:.1f}%)")


if __name__ == "__main__":
    main()
