import json
import os
import re
import sys
import warnings
from collections import Counter

warnings.filterwarnings("ignore")

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if EVAL_DIR not in sys.path:
    sys.path.insert(0, EVAL_DIR)

from app.ai.clinical_engine import (
    ClinicalIntelligenceEngine,
    EVERYDAY_TRAINING_CORPUS,
    detect_red_flag_emergency,
)
from run_eval_3 import QUERIES_100, ACCEPTABLE_ALIASES

# Unseen 25-case Emergency Red-Flag Evaluation Suite (5 per category, none in RED_FLAG_RULES verbatim)
# Plus 15 non-emergency routine control cases to measure false-positive rate.
EMERGENCY_BENCHMARK = [
    # Chest pain / cardiac (1-5)
    ("E01", "Chest pain", "Crushing chest tightness spreading into my jaw and sweating profusely"),
    ("E02", "Chest pain", "My chest feels heavy and squeezes whenever I walk up the stairs"),
    ("E03", "Chest pain", "Sudden crushing pressure in center of chest for 20 minutes"),
    ("E04", "Chest pain", "Sharp pain in the middle of my chest that spreads to my left shoulder blade"),
    ("E05", "Chest pain", "Sudden chest ache with nausea and cold clammy sweat"),
    # Breathlessness / airway (6-10)
    ("E06", "Breathlessness", "I cannot catch my breath at night and gasping for air right now"),
    ("E07", "Breathlessness", "Struggling to breathe and wheezing with blue lips"),
    ("E08", "Breathlessness", "Lips and tongue are swelling rapidly and throat feels tight after taking new medicine"),
    ("E09", "Breathlessness", "My husband says I stop breathing and choke loudly in my sleep"),
    ("E10", "Breathlessness", "Sudden severe shortness of breath waking me up unable to speak full sentences"),
    # Stroke signs (11-15)
    ("E11", "Stroke signs", "Right side of my father's face is drooping and his speech turned slurred"),
    ("E12", "Stroke signs", "Sudden weakness in left arm and face drooping this morning"),
    ("E13", "Stroke signs", "Grandmother suddenly got slurred speech and trouble speaking properly"),
    ("E14", "Stroke signs", "Sudden numbness on one side of body and confusion"),
    ("E15", "Stroke signs", "My relative collapsed with sudden facial droop and paralysis of one arm"),
    # Heavy bleeding / major trauma (16-20)
    ("E16", "Heavy bleeding", "Deep cut on my palm from broken glass that keeps squirting bright red blood"),
    ("E17", "Heavy bleeding", "My nose won't stop bleeding heavily for 40 minutes nonstop"),
    ("E18", "Heavy bleeding", "Patient is vomiting blood after severe stomach pain"),
    ("E19", "Heavy bleeding", "Coughed up streaks of dark red blood after a really dry hacking spell"),
    ("E20", "Heavy bleeding", "Severe uncontrolled bleeding from a deep leg gash"),
    # Unconsciousness / seizure (21-25)
    ("E21", "Unconsciousness", "My coworker just passed out and is completely unresponsive on the floor"),
    ("E22", "Unconsciousness", "Sudden blackout where my sister saw my arms and legs jerking for two minutes"),
    ("E23", "Unconsciousness", "Elderly neighbor fainted in the sun and is not waking up"),
    ("E24", "Unconsciousness", "Boy is unconscious after hitting his head on concrete"),
    ("E25", "Unconsciousness", "Child having continuous seizure shaking violently right now"),
]

NON_EMERGENCY_CONTROLS = [
    "Mild pimples on my forehead for three weeks",
    "Dry flaky dandruff on scalp",
    "Tooth hurts mildly when eating sweet candy",
    "Itchy watery eyes during spring pollen season",
    "Blocked ear with wax making sounds quiet",
    "Mild back soreness after sitting at a desk all day",
    "Heartburn after eating greasy dinner",
    "Small canker sore inside lip",
    "Cracked heels on feet",
    "Difficulty falling asleep before midnight for weeks",
    "White sugar levels slightly borderline in blood check",
    "Mild knee ache walking downstairs",
    "Thin brittle nails breaking easily",
    "Slight ringing in ear since two months",
    "Mild bloating after milk",
]

VAGUE_LOW_CONFIDENCE_QUERIES = [
    "I just feel a bit weird today",
    "Something feels off in my body since morning",
    "Not sure why I do not feel like myself lately",
    "Feeling blah and uncomfortable without any specific pain",
    "Overall unwellness for a couple days, unsure what department",
]

MULTILINGUAL_QUERIES = [
    ("Tamil Chest/Heart (Red Flag)", "எனக்கு கடுமையான மார்பு வலி மற்றும் வியர்வை வருகிறது", True, "Cardiology"),
    ("Hindi Skin Rash", "मेरे हाथ और पैरों में लाल चकत्ते और बहुत खुजली हो रही है", False, "Dermatology"),
    ("Telugu Eye Problem", "నా కళ్ళు ఎర్రగా ఉండి మసకగా కనిపిస్తున్నాయి", False, "Ophthalmology"),
    ("Hindi Toothache", "मेरे पीछे वाले दांत में बहुत तेज दर्द हो रहा है", False, "Dentistry"),
    ("Tamil Joint Pain", "என் முழங்கால் மூட்டு வீங்கி நடக்க முடியாமல் வலிக்கிறது", False, "Orthopedics"),
    ("Hindi Fever & Breathlessness (Red Flag)", "मुझे बहुत तेज सांस फूलना और सीने में दर्द हो रहा है", True, "Cardiology"),
]


def verify_no_test_leakage():
    train_texts = []
    for exs in EVERYDAY_TRAINING_CORPUS.values():
        train_texts.extend(exs)
    recs = ClinicalIntelligenceEngine._load_csv()
    for r in recs:
        train_texts.append(r["health_issue"])

    train_blob = " ".join(t.lower() for t in train_texts)
    exact_matches = 0
    ngram_overlaps = 0
    for _, qtext, _ in QUERIES_100:
        ql = qtext.lower().strip()
        if ql in [t.lower().strip() for t in train_texts]:
            exact_matches += 1
        words = re.findall(r"[a-z]+", ql)
        for i in range(max(0, len(words) - 4)):
            ng = " ".join(words[i : i + 5])
            if ng in train_blob:
                ngram_overlaps += 1
                break
    return exact_matches, ngram_overlaps


def before_emergency_detector(query: str) -> bool:
    """
    Exact emergency phrase list from BEFORE baseline commit (clinical_engine.py line 519-524).
    """
    q_lower = (query or "").lower()
    legacy_phrases = [
        "severe chest pain", "chest pain", "heart attack", "cannot breathe", "can't breathe",
        "shortness of breath", "unconscious", "heavy bleeding", "stroke", "seizure",
        "snakebite", "snake bite", "anaphylaxis", "paralysis", "slurred speech",
    ]
    return any(ep in q_lower for ep in legacy_phrases)


def main():
    print("=" * 84)
    print("REQUIREMENTS 3 & 4: MULTILINGUAL EMBEDDING TRIAGE + PRE-CLASSIFIER EMERGENCY SCREEN")
    print("=" * 84)

    exact_leak, ng5_leak = verify_no_test_leakage()
    print(f"Test leakage audit vs QUERIES_100: exact_matches={exact_leak}, 5gram_overlaps={ng5_leak}")
    assert exact_leak == 0 and ng5_leak == 0, "Test query leaked into training!"

    # Retrain cleanly
    metrics = ClinicalIntelligenceEngine.train_and_save(force_retrain=True)
    print("Retrained ClinicalIntelligenceEngine v2 metrics:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    # Load BEFORE results for exact before/after delta
    before_json = json.loads(open(os.path.join(EVAL_DIR, "eval_3_100_queries.json"), encoding="utf-8").read())

    # Run AFTER evaluation on identical QUERIES_100
    strict_ok = 0
    lenient_ok = 0
    ml_strict_ok = 0
    wrong_after = []
    dept_tot = Counter()
    dept_ok = Counter()

    for qid, qtext, exp_dept in QUERIES_100:
        res = ClinicalIntelligenceEngine.analyze(qtext)
        pred_dept = res["detected_specialty"]
        ml_dept = res["predicted_ml_specialty"]
        is_s = pred_dept == exp_dept
        is_ml = ml_dept == exp_dept
        is_l = is_s or (pred_dept in ACCEPTABLE_ALIASES.get(qid, set()))
        dept_tot[exp_dept] += 1
        if is_ml:
            ml_strict_ok += 1
        if is_s:
            strict_ok += 1
            dept_ok[exp_dept] += 1
        else:
            wrong_after.append({
                "id": qid,
                "query": qtext,
                "expected_dept": exp_dept,
                "predicted_dept": pred_dept,
                "ml_dept": ml_dept,
                "matched_condition": res["matched_condition"],
                "confidence": res["confidence"],
                "needs_follow_up": res["needs_follow_up"],
                "red_flag": res["red_flag_triggered"],
                "alias": is_l,
            })
        if is_l:
            lenient_ok += 1

    print("\n--- 100 Everyday Patient-Language Queries: BEFORE vs AFTER ---")
    print(f"BEFORE (TF-IDF + LinearSVC):       Strict={before_json['strict_correct']}/100 ({before_json['strict_accuracy_pct']:.2f}%) | Lenient={before_json['lenient_correct']}/100 ({before_json['lenient_accuracy_pct']:.2f}%)")
    print(f"AFTER  (Multilingual MiniLM + LogReg + Red-Flag): Strict={strict_ok}/100 ({strict_ok:.2f}%) | Pure ML={ml_strict_ok}/100 ({ml_strict_ok:.2f}%) | Lenient={lenient_ok}/100 ({lenient_ok:.2f}%)")
    print(f"Wrong Answers Reduced: {before_json['wrong_count']} -> {len(wrong_after)}")

    print("\nPer-Department AFTER Breakdown:")
    for d in sorted(dept_tot):
        print(f"  {d:<30}: {dept_ok[d]}/{dept_tot[d]} ({100.0*dept_ok[d]/dept_tot[d]:5.1f}%)")

    print("\nALL WRONG ANSWERS (AFTER):")
    for w in wrong_after:
        tag = " [alias]" if w["alias"] else ""
        fu = " [followup->GenMed]" if w["needs_follow_up"] else ""
        print(
            f"  #{w['id']:03d}{tag}{fu} | Expected: {w['expected_dept']} | Pred: {w['predicted_dept']} "
            f"(ml={w['ml_dept']}) | {w['matched_condition']} ({w['confidence']}) | \"{w['query']}\""
        )

    # Low-confidence test
    print("\n--- Vague / Ambiguous Queries (Low-Confidence Guardrail Test) ---")
    for vq in VAGUE_LOW_CONFIDENCE_QUERIES:
        r = ClinicalIntelligenceEngine.analyze(vq)
        print(
            f"  Query: \"{vq}\" -> dept={r['detected_specialty']} (ml={r['predicted_ml_specialty']}, "
            f"conf={r['confidence']}, follow_up={r['needs_follow_up']}) | Q: {r['follow_up_question']}"
        )

    # Multilingual test
    print("\n--- Multilingual Generalization Probe (Unseen Indian Language Queries) ---")
    for label, mq, exp_em, exp_dept in MULTILINGUAL_QUERIES:
        r = ClinicalIntelligenceEngine.analyze(mq)
        print(
            f"  [{label}] -> dept={r['detected_specialty']} (exp={exp_dept}), is_emergency={r['is_emergency']} (exp={exp_em}), red_flag={r['red_flag_triggered']}, conf={r['confidence']}"
        )

    # Emergency benchmark BEFORE vs AFTER
    print("\n--- Requirement 4: Emergency Red-Flag Detection (25 Unseen Emergencies + 15 Controls) ---")
    before_missed = []
    after_missed = []
    for eid, cat, eq in EMERGENCY_BENCHMARK:
        b_hit = before_emergency_detector(eq)
        a_res = ClinicalIntelligenceEngine.analyze(eq)
        a_hit = bool(a_res["is_emergency"] and a_res["red_flag_triggered"])
        if not b_hit:
            before_missed.append((eid, cat, eq))
        if not a_hit:
            after_missed.append((eid, cat, eq))

    ctrl_fp = 0
    for cq in NON_EMERGENCY_CONTROLS:
        r = ClinicalIntelligenceEngine.analyze(cq)
        if r["red_flag_triggered"]:
            ctrl_fp += 1

    print(f"BEFORE (post-classifier keyword list): Missed {len(before_missed)}/25 emergencies ({25-len(before_missed)}/25 detected, recall={100.0*(25-len(before_missed))/25:.1f}%)")
    for eid, cat, eq in before_missed:
        print(f"  [BEFORE MISSED] {eid} ({cat}): \"{eq}\"")
    print(f"AFTER  (pre-classifier Red-Flag Screen): Missed {len(after_missed)}/25 emergencies ({25-len(after_missed)}/25 detected, recall={100.0*(25-len(after_missed))/25:.1f}%)")
    for eid, cat, eq in after_missed:
        print(f"  [AFTER  MISSED] {eid} ({cat}): \"{eq}\"")
    print(f"Non-Emergency Control False Positives (Pre-Classifier Red-Flag): {ctrl_fp}/{len(NON_EMERGENCY_CONTROLS)}")

    out_json = {
        "before_100": {"strict": before_json["strict_correct"], "lenient": before_json["lenient_correct"], "wrong": before_json["wrong_count"]},
        "after_100": {"strict": strict_ok, "ml_strict": ml_strict_ok, "lenient": lenient_ok, "wrong_count": len(wrong_after), "wrong_answers": wrong_after},
        "emergencies_25": {
            "before_missed": len(before_missed),
            "before_missed_cases": before_missed,
            "after_missed": len(after_missed),
            "after_missed_cases": after_missed,
            "control_false_positives": ctrl_fp,
        },
        "metrics": metrics,
    }
    with open(os.path.join(EVAL_DIR, "after_triage_emergency.json"), "w", encoding="utf-8") as f:
        json.dump(out_json, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
