import csv
import json
import os
import re
import sys
from collections import Counter

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.ai.clinical_engine import ClinicalIntelligenceEngine

# 100 original everyday patient-language symptom queries across 21 MedNexora departments.
# None of these are copied from health_issues_433.csv.
QUERIES_100 = [
    # Cardiology (1-6)
    (1, "My chest feels heavy and squeezes whenever I walk up the stairs", "Cardiology"),
    (2, "My heart keeps skipping beats and fluttering really fast while sitting still", "Cardiology"),
    (3, "Both my ankles look puffy and my blood pressure machine keeps flashing high numbers", "Cardiology"),
    (4, "Sharp pain in the middle of my chest that spreads to my left shoulder blade", "Cardiology"),
    (5, "I get lightheaded whenever I stand up quickly and my pulse feels super slow", "Cardiology"),
    (6, "My legs cramp badly after walking just one block and my toes stay icy cold", "Cardiology"),

    # Pulmonology (7-12)
    (7, "I cannot catch my breath at night unless I prop myself up on three pillows", "Pulmonology"),
    (8, "Every time it gets dusty I start wheezing and whistling when I breathe out", "Pulmonology"),
    (9, "Been coughing up thick greenish mucus for two weeks straight with chest rattling", "Pulmonology"),
    (10, "Coughed up streaks of dark red blood after a really dry hacking spell", "Pulmonology"),
    (11, "Sudden sharp stabbing feeling in my side ribs whenever I take a deep breath", "Pulmonology"),
    (12, "My husband says I stop breathing and choke loudly in my sleep", "Pulmonology"),

    # Gastroenterology (13-19)
    (13, "Sour burning juice keeps coming up into my throat right after dinner", "Gastroenterology"),
    (14, "My upper belly hurts right below my ribs and feels bloated after greasy meals", "Gastroenterology"),
    (15, "I have been passing loose watery stools seven times today and my tummy twists", "Gastroenterology"),
    (16, "Hard painful bowel movements only once every five days with bright red blood on tissue", "Gastroenterology"),
    (17, "Yellow tint in the whites of my eyes and my urine looks dark like strong tea", "Gastroenterology"),
    (18, "Gnawing stomach ache around my belly button that wakes me up around 2 AM", "Gastroenterology"),
    (19, "Throwing up everything I drink since last night and cannot even keep water down", "Gastroenterology"),

    # Neurology & Psychiatry (20-26)
    (20, "Throbbing pain on one side of my temple and bright lights make me want to throw up", "Neurology & Psychiatry"),
    (21, "The room feels like it is spinning around me when I turn my head on the pillow", "Neurology & Psychiatry"),
    (22, "Pins and needles numbness running down my fingers every night", "Neurology & Psychiatry"),
    (23, "My hands shake uncontrollably when I try to hold a spoon or cup of tea", "Neurology & Psychiatry"),
    (24, "I feel overwhelming dread, racing thoughts, and cannot sit still for weeks now", "Neurology & Psychiatry"),
    (25, "Everything feels hopeless, I cry easily, and cannot make myself get out of bed", "Neurology & Psychiatry"),
    (26, "Sudden blackout where my sister saw my arms and legs jerking for two minutes", "Neurology & Psychiatry"),

    # Orthopedics (27-32)
    (27, "My right knee clicks, swells up after walking, and feels stiff every morning", "Orthopedics"),
    (28, "Twisted my ankle playing cricket and now it is swollen purple and cannot bear weight", "Orthopedics"),
    (29, "Lower back pain shooting like an electric shock down my left thigh to my foot", "Orthopedics"),
    (30, "I fell on my outstretched wrist and now the wrist looks crooked and throbs", "Orthopedics"),
    (31, "Cannot raise my arm to comb my hair because my shoulder joint feels locked and painful", "Orthopedics"),
    (32, "Pain under my heel every morning on the very first few steps out of bed", "Orthopedics"),

    # Dermatology (33-38)
    (33, "Itchy raised red welts popped up all over my arms after eating shellfish", "Dermatology"),
    (34, "Thick silvery scaly patches on both elbows and knees that flake off", "Dermatology"),
    (35, "Lots of red pimples filled with pus on my cheeks and jawline that leave scars", "Dermatology"),
    (36, "My scalp is flaking nonstop and I am losing clumps of hair in the shower", "Dermatology"),
    (37, "Ring-shaped itchy rash in my groin fold that keeps spreading outward", "Dermatology"),
    (38, "Blisters forming in a narrow band on one side of my ribs that burn badly", "Dermatology"),

    # Ophthalmology (39-43)
    (39, "Both eyes feel gritty, watery, and stuck shut with yellowish crust when I wake up", "Ophthalmology"),
    (40, "Sudden curtain-like shadow blocking part of my vision with flashing sparks", "Ophthalmology"),
    (41, "Headlights at night look super blurry with bright halos around streetlights", "Ophthalmology"),
    (42, "Painful swollen red bump right on the edge of my upper eyelid", "Ophthalmology"),
    (43, "Hard to read small phone text unless I hold it far away from my face", "Ophthalmology"),

    # ENT (44-48)
    (44, "Muffled hearing and throbbing ache deep inside my left ear after swimming", "ENT"),
    (45, "Constant ringing high-pitched buzz in both ears that drives me crazy at night", "ENT"),
    (46, "Scratchy swollen throat, hurt to swallow saliva, and white spots on my tonsils", "ENT"),
    (47, "Stuffy forehead pressure and thick yellow nose drip for over ten days", "ENT"),
    (48, "My voice has turned completely hoarse and whispery for three weeks", "ENT"),

    # Pediatrics (49-53)
    (49, "My 3 year old son has a barking seal-like cough and noisy breathing at night", "Pediatrics"),
    (50, "My 6 month old baby keeps pulling at her ear, crying nonstop, and feels warm", "Pediatrics"),
    (51, "My little daughter got red itchy water-filled spots on her belly and forehead", "Pediatrics"),
    (52, "My baby has stubborn red raw diaper rash with little red dots around the creases", "Pediatrics"),
    (53, "My 7 year old wet the bed almost every night this month and drinks lots of water", "Pediatrics"),

    # Obstetrics & Gynecology (54-58)
    (54, "Missed my period by two weeks and feeling nauseous every morning when I wake up", "Obstetrics & Gynecology"),
    (55, "Heavy period bleeding soaking through pads every hour with terrible lower belly cramps", "Obstetrics & Gynecology"),
    (56, "Sudden hot flashes making me sweat drenched at night and missed periods at age 49", "Obstetrics & Gynecology"),
    (57, "Thick white cottage-cheese discharge down there with awful itching", "Obstetrics & Gynecology"),
    (58, "Irregular monthly cycles for months with extra chin hair and weight gain", "Obstetrics & Gynecology"),

    # Endocrinology (59-63)
    (59, "Always thirsty, running to pee every hour even at night, and losing weight unexpectedly", "Endocrinology"),
    (60, "Feeling freezing cold all the time, gaining weight, puffy face, and exhausted all day", "Endocrinology"),
    (61, "Heart racing, sweaty palms, trembling fingers, and losing weight despite eating extra", "Endocrinology"),
    (62, "Noticeable round lump at the front of my neck that moves when I swallow water", "Endocrinology"),
    (63, "Shaking, cold sweat, and dizzy hungry weakness when I delay lunch by two hours", "Endocrinology"),

    # Nephrology & Urology / Urology & Andrology (64-68)
    (64, "Severe cramping pain starting in my right flank moving toward my groin with pink urine", "Nephrology & Urology"),
    (65, "Stinging burning feeling every time I pee and constantly feeling like my bladder is full", "Nephrology & Urology"),
    (66, "Waking up four times a night to pee with a very weak dribbling stream at age 62", "Urology & Andrology"),
    (67, "Sudden excruciating swelling in one testicle that started an hour ago", "Urology & Andrology"),
    (68, "Foamy bubbly urine every morning and puffiness around my eyelids", "Nephrology & Urology"),

    # Dentistry (69-73)
    (69, "Zinging sharp toothache when drinking ice water or eating sweets on a back molar", "Dentistry"),
    (70, "My gums bleed easily every time I brush and feel puffy and tender", "Dentistry"),
    (71, "Swollen cheek from an aching wisdom tooth at the far back of my lower jaw", "Dentistry"),
    (72, "Painful small white sores inside my cheek that sting when eating spicy food", "Dentistry"),
    (73, "Clicking painful jaw hinge near my ear whenever I chew tough food", "Dentistry"),

    # Infectious Diseases (74-78)
    (74, "High fever jumping up and down with violent shivering chills and body aches", "Infectious Diseases"),
    (75, "Splitting pain behind my eyes, high fever, aching bones, and tiny red dots on arms", "Infectious Diseases"),
    (76, "Lingering evening fever for three weeks with night sweats and losing appetite", "Infectious Diseases"),
    (77, "Swollen painful glands along the side of my neck and stomach cramps with prolonged fever", "Infectious Diseases"),
    (78, "Body rash, fever, and pink eyes right after my neighbor had measles", "Infectious Diseases"),

    # Hematology & Immunology (79-83)
    (79, "Looking super pale, breathless on slight effort, dizzy, and brittle spoon-shaped nails", "Hematology & Immunology"),
    (80, "Getting dark purple bruises all over my thighs without bumping into anything", "Hematology & Immunology"),
    (81, "Frequent nosebleeds that take forever to stop along with bleeding gums", "Hematology & Immunology"),
    (82, "Painful swollen lumps in my armpits and neck that have stayed big for a month", "Hematology & Immunology"),
    (83, "Tingling feet, sore red tongue, and extreme tiredness while following a vegan diet", "Hematology & Immunology"),

    # Emergency & Trauma (84-88)
    (84, "Was just bitten on the leg by a stray street dog and the skin is bleeding", "Emergency & Trauma"),
    (85, "Lips and tongue are swelling rapidly and throat feels tight after taking new medicine", "Emergency & Trauma"),
    (86, "Accidentally spilled boiling cooking oil on my forearm causing blistered peeled skin", "Emergency & Trauma"),
    (87, "Fainting and dizzy after working outdoors in midday sun with dry hot skin", "Emergency & Trauma"),
    (88, "Deep cut on my palm from broken glass that keeps squirting bright red blood", "Emergency & Trauma"),

    # Oncology (89-92)
    (89, "Hard painless lump inside my breast that does not move and slightly dimpled skin", "Oncology"),
    (90, "Unexplained 10 kg weight loss over two months with persistent dull pain and fatigue", "Oncology"),
    (91, "Dark mole on my shoulder started changing shape, turning black, and bleeding", "Oncology"),
    (92, "Firm swollen painless lymph gland above my collarbone getting bigger each week", "Oncology"),

    # Reproductive & Sexual Health (93-95)
    (93, "Painless ulcer sore on private parts with swollen groin glands after unprotected sex", "Reproductive & Sexual Health"),
    (94, "Cloudy yellowish drip from the tip of penis with painful urination since two days", "Reproductive & Sexual Health"),
    (95, "Small clusters of painful fluid blisters around genital skin that tingle before appearing", "Reproductive & Sexual Health"),

    # Sleep & Lifestyle Medicine (96-97)
    (96, "Wide awake staring at the ceiling until 4 AM almost every single night for months", "Sleep & Lifestyle Medicine"),
    (97, "Overwhelming irresistible daytime sleep attacks where I nod off mid conversation", "Sleep & Lifestyle Medicine"),

    # General Medicine (98-100)
    (98, "Feeling run down, mild feverish ache, blocked nose, and sneezing since yesterday", "General Medicine"),
    (99, "Tired all week with mild generalized body soreness and loss of appetite", "General Medicine"),
    (100, "Sore stiff neck muscles from sleeping awkwardly in an uncomfortable pillow position", "General Medicine"),
]

# Valid secondary clinical acceptability when an everyday complaint legitimately spans two depts
ACCEPTABLE_ALIASES = {
    12: {"Sleep & Lifestyle Medicine"},  # snoring / sleep apnea -> Pulmonology or Sleep Medicine
    26: {"Emergency & Trauma"},          # seizure blackout -> Neurology or Emergency
    53: {"Endocrinology", "Nephrology & Urology"},  # child bedwetting + thirst
    57: {"Dermatology"},                 # vaginal thrush vs yeast
    72: {"ENT", "Gastroenterology"},     # mouth ulcers
    73: {"ENT", "Orthopedics"},          # TMJ jaw pain
    92: {"Hematology & Immunology"},     # supraclavicular node -> Oncology / Hematology
    98: {"ENT"},                         # cold / rhinosinusitis
    100: {"Orthopedics"},                # stiff neck muscle
}


def check_csv_leakage():
    records = ClinicalIntelligenceEngine._load_csv()
    csv_blob = " ".join(
        f"{r['health_issue']} {r['common_symptoms']} {r['initial_care']}".lower()
        for r in records
    )
    leaked = []
    for qid, qtext, _ in QUERIES_100:
        words = re.findall(r"[a-z]+", qtext.lower())
        for i in range(len(words) - 5):
            ngram = " ".join(words[i : i + 6])
            if ngram in csv_blob:
                leaked.append((qid, ngram))
                break
    return leaked


def main():
    ClinicalIntelligenceEngine.initialize()
    leaked = check_csv_leakage()

    print("=" * 80)
    print("ITEM 3: 100 ORIGINAL EVERYDAY PATIENT-LANGUAGE QUERIES EVALUATION")
    print("=" * 80)
    print(f"Total Queries: {len(QUERIES_100)}")
    print(f"Verbatim 6-gram overlaps with CSV text: {len(leaked)} {leaked if leaked else '(0 - verified original)'}")

    strict_correct = 0
    ml_strict_correct = 0
    lenient_correct = 0
    wrong_strict = []
    wrong_ml_strict = []
    all_rows = []
    dept_stats = Counter()
    dept_correct = Counter()

    for qid, qtext, expected_dept in QUERIES_100:
        res = ClinicalIntelligenceEngine.analyze(qtext)
        pred_dept = res.get("detected_specialty", "")
        ml_dept = res.get("predicted_ml_specialty", "")
        top_issue = res.get("matched_condition", "")
        confidence = res.get("confidence", 0.0)
        top_matches = [m.get("health_issue") for m in res.get("related_issues", [])[:3]]

        is_strict = (pred_dept == expected_dept)
        is_ml_strict = (ml_dept == expected_dept)
        is_lenient = is_strict or (pred_dept in ACCEPTABLE_ALIASES.get(qid, set()))

        dept_stats[expected_dept] += 1
        if is_ml_strict:
            ml_strict_correct += 1
        else:
            wrong_ml_strict.append((qid, expected_dept, ml_dept, qtext))

        if is_strict:
            strict_correct += 1
            dept_correct[expected_dept] += 1
        else:
            wrong_strict.append({
                "id": qid,
                "query": qtext,
                "expected_dept": expected_dept,
                "predicted_dept": pred_dept,
                "ml_classifier_dept": ml_dept,
                "matched_condition": top_issue,
                "top_3_matches": top_matches,
                "confidence": confidence,
                "clinically_plausible_alias": is_lenient,
            })

        if is_lenient:
            lenient_correct += 1

        all_rows.append({
            "id": qid,
            "query": qtext,
            "expected_dept": expected_dept,
            "predicted_dept": pred_dept,
            "ml_classifier_dept": ml_dept,
            "strict_correct": is_strict,
            "ml_strict_correct": is_ml_strict,
            "lenient_correct": is_lenient,
            "matched_condition": top_issue,
            "confidence": confidence,
            "top_3_matches": top_matches,
        })

    strict_acc = strict_correct / len(QUERIES_100) * 100.0
    ml_acc = ml_strict_correct / len(QUERIES_100) * 100.0
    lenient_acc = lenient_correct / len(QUERIES_100) * 100.0

    print(f"\nFinal Hybrid Engine Detected-Specialty Accuracy (Strict): {strict_correct}/{len(QUERIES_100)} ({strict_acc:.2f}%)")
    print(f"Pure LinearSVC Classifier Accuracy (Strict):              {ml_strict_correct}/{len(QUERIES_100)} ({ml_acc:.2f}%)")
    print(f"Clinically Acceptable (with overlapping-specialty aliases): {lenient_correct}/{len(QUERIES_100)} ({lenient_acc:.2f}%)")
    print(f"Wrong Answers (Final Engine Strict): {len(wrong_strict)}")

    print("\nPer-Department Breakdown (Strict):")
    for dept in sorted(dept_stats.keys()):
        tot = dept_stats[dept]
        cor = dept_correct[dept]
        print(f"  {dept:<30}: {cor}/{tot} ({100.0*cor/tot:5.1f}%)")

    print("\nALL WRONG ANSWERS (Final Hybrid Engine Strict Mismatch):")
    for w in wrong_strict:
        alias_tag = " [overlapping specialty alias]" if w["clinically_plausible_alias"] else ""
        print(
            f"  #{w['id']:03d}{alias_tag} | Expected: {w['expected_dept']} | Predicted: {w['predicted_dept']} "
            f"| LinearSVC: {w['ml_classifier_dept']} | Matched: {w['matched_condition']} (conf={w['confidence']}) | Query: \"{w['query']}\""
        )

    out_json = os.path.join(os.path.dirname(__file__), "eval_3_100_queries.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "total": len(QUERIES_100),
            "strict_correct": strict_correct,
            "strict_accuracy_pct": round(strict_acc, 2),
            "lenient_correct": lenient_correct,
            "lenient_accuracy_pct": round(lenient_acc, 2),
            "wrong_count": len(wrong_strict),
            "wrong_answers": wrong_strict,
            "all_results": all_rows,
        }, f, indent=2)
    print(f"\nSaved JSON details to {out_json}")


if __name__ == "__main__":
    main()
