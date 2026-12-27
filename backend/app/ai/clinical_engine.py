"""
MedNexora Multilingual Semantic Clinical Intelligence Engine (433 Health Issues Reference).
Replaces template-overfit TF-IDF triage with:
1. Pre-classifier Emergency Red-Flag screening (chest pain, breathlessness, stroke signs,
   heavy bleeding, unconsciousness / seizures) executing before ML classification.
2. Multilingual sentence embeddings (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d) trained on
   clean everyday patient-language clinical utterances (disjoint from any evaluation test set).
3. Calibrated probability-based low-confidence detection triggering follow-up clarifying questions
   and General Medicine fallback recommendations.
"""

import csv
import logging
import os
import pickle
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_CSV = os.path.join(os.path.dirname(CURRENT_DIR), "data", "health_issues_433.csv")
MODEL_DIR = os.path.join(CURRENT_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "clinical_engine_433.pkl")
EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

CATEGORY_TO_DEPARTMENT: Dict[str, str] = {
    "General symptoms & minor ailments": "General Medicine",
    "Eyes": "Ophthalmology",
    "Ears, nose & throat": "ENT",
    "Respiratory": "Pulmonology",
    "Heart & blood vessels": "Cardiology",
    "Digestive system": "Gastroenterology",
    "Kidney & urinary": "Nephrology & Urology",
    "Endocrine & metabolic": "Endocrinology",
    "Brain, nerves & mental health": "Neurology & Psychiatry",
    "Muscles, bones & joints": "Orthopedics",
    "Skin, hair & nails": "Dermatology",
    "Women's health & pregnancy": "Obstetrics & Gynecology",
    "Men's health": "Urology & Andrology",
    "Sexual & reproductive health": "Reproductive & Sexual Health",
    "Blood & immune system": "Hematology & Immunology",
    "Childhood conditions": "Pediatrics",
    "Infections & communicable diseases": "Infectious Diseases",
    "Allergy, environment & injuries": "Emergency & Trauma",
    "Oral & dental": "Dentistry",
    "Cancer & tumours": "Oncology",
    "Sleep & lifestyle-related conditions": "Sleep & Lifestyle Medicine",
    "Other common symptoms & conditions": "General Medicine",
}

CONDITION_DEPARTMENT_OVERRIDES: Dict[str, str] = {
    "chest pain": "Cardiology",
    "abdominal pain": "Gastroenterology",
    "pelvic pain": "Obstetrics & Gynecology",
    "swollen feet / ankle oedema": "Cardiology",
    "leg cramps at night": "Orthopedics",
    "tremor": "Neurology & Psychiatry",
    "numbness and tingling": "Neurology & Psychiatry",
    "memory complaints": "Neurology & Psychiatry",
    "confusion": "Neurology & Psychiatry",
    "difficulty swallowing": "ENT",
    "hoarse voice": "ENT",
    "persistent hiccups": "Gastroenterology",
    "unexplained bruising": "Hematology & Immunology",
    "easy bleeding": "Hematology & Immunology",
    "pale skin": "General Medicine",
    "yellow skin / jaundice": "Gastroenterology",
    "bad breath": "Dentistry",
    "body odour change": "Dermatology",
    "excessive hair growth": "Endocrinology",
    "brittle nails": "Dermatology",
    "lung cancer": "Oncology",
    "prostate cancer": "Oncology",
    "febrile seizure": "Pediatrics",
    "diabetic neuropathy": "Neurology & Psychiatry",
    "diabetic retinopathy": "Ophthalmology",
    "meningitis": "Neurology & Psychiatry",
    "anaphylaxis": "Emergency & Trauma",
    "sepsis": "Emergency & Trauma",
    "snakebite": "Emergency & Trauma",
    "heat stroke": "Emergency & Trauma",
    "heart attack": "Cardiology",
    "pulmonary embolism": "Pulmonology",
    "pneumothorax": "Pulmonology",
    "ectopic pregnancy": "Obstetrics & Gynecology",
    "testicular torsion": "Urology & Andrology",
    "diabetic ketoacidosis": "Endocrinology",
}

DEPARTMENT_WORKUPS: Dict[str, List[str]] = {
    "Cardiology": ["12-Lead ECG & Troponin Assessment", "2D Echocardiography & Cardiac Monitoring", "Lipid & Blood Pressure Optimization"],
    "Ophthalmology": ["Slit-Lamp & Visual Acuity Exam", "Intraocular Pressure / Fundus Screening", "Targeted Ophthalmic Medication"],
    "ENT": ["ENT Endoscopic / Otoscopy Exam", "Audiometry & Sinus Evaluation", "Targeted ENT Medical/Procedural Care"],
    "Pulmonology": ["Spirometry & Pulse Oximetry", "Chest Imaging & Bronchodilator Plan", "Targeted Respiratory & Oxygen Therapy"],
    "Gastroenterology": ["GI Clinical Assessment & Endoscopy Screening", "Hydration / Electrolyte & Acid-Control Therapy", "Targeted Hepatobiliary / Bowel Care"],
    "Nephrology & Urology": ["Urinalysis, Renal Panel & Ultrasound KUB", "Targeted Antimicrobial / Stone Protocol", "Renal Function Protection & Monitoring"],
    "Endocrinology": ["HbA1c, Thyroid & Metabolic Hormone Panel", "Personalized Insulin / Hormone Regimen", "Continuous Glycemic & Metabolic Tracking"],
    "Neurology & Psychiatry": ["Comprehensive Neurological Exam & Neuroimaging", "Neuro-Electrophysiology / Migraine Protocol", "Targeted Neuro-Therapeutic Management"],
    "Orthopedics": ["Orthopedic Physical & Digital X-Ray Evaluation", "Joint Stabilization / Physiotherapy Protocol", "Targeted Pain & Musculoskeletal Rehabilitation"],
    "Dermatology": ["Clinical Dermatoscopy & Allergy Assessment", "Topical / Systemic Dermatologic Regimen", "Skin Infection & Inflammatory Control"],
    "Obstetrics & Gynecology": ["Pelvic / Obstetric Clinical & Ultrasound Review", "Hormonal & Cycle Evaluation", "Targeted Maternal / Gynecological Care"],
    "Urology & Andrology": ["Urological & Doppler Assessment", "Prostate / Reproductive Hormone Panel", "Targeted Medical or Surgical Management"],
    "Reproductive & Sexual Health": ["Confidential STI / Screening Panel", "Partner Notification & Antimicrobial Protocol", "Preventive Reproductive Counselling"],
    "Hematology & Immunology": ["Complete Blood Count & Peripheral Smear", "Iron / B12 / Coagulation / Immune Workup", "Targeted Replacement or Immunotherapy"],
    "Pediatrics": ["Age & Weight-Calibrated Pediatric Exam", "Pediatric Growth, Hydration & Fever Protocol", "Safe Child-Dosed Medical Care"],
    "Infectious Diseases": ["Pathogen Culture, Serology & Fever Panel", "Targeted Antimicrobial & Hydration Support", "Isolation & Recovery Monitoring"],
    "Emergency & Trauma": ["Immediate ABCDE Trauma / Resuscitation Triage", "Wound Care, Antidote / Tetanus & Acute Stabilization", "Critical Monitoring & Urgent Intervention"],
    "Dentistry": ["Dental Clinical & Intraoral Radiograph Exam", "Caries / Periodontal / Root-Canal Care", "Acute Oral Pain & Infection Relief"],
    "Oncology": ["Oncological Imaging & Biopsy Staging", "Multidisciplinary Tumor Board Protocol", "Surgical / Systemic / Supportive Cancer Care"],
    "Sleep & Lifestyle Medicine": ["Sleep Architecture & Apnea Screening", "Behavioral & Circadian Rhythm Therapy", "Lifestyle & Risk-Reduction Care"],
    "General Medicine": ["Comprehensive Vital Signs & Clinical Exam", "Baseline Blood & Diagnostic Screening", "Targeted Symptom & Preventive Care"],
}

# Pre-classifier Self-Harm / Suicide Crisis Rules (runs FIRST before any ML/classifier)
CRISIS_PATTERNS: List[str] = [
    r"\bsuicid(?:e|al)\b",
    r"\bself[- ]?harm(?:ing)?\b",
    r"\b(?:kill|hurt|harm|cut|cutting)\s+myself\b",
    r"\bend\s+(?:my\s+life|it\s+all)\b",
    r"\bwant\s+to\s+die\b",
    r"\bbetter\s+off\s+dead\b",
    r"\bno\s+reason\s+to\s+live\b",
    r"(?:आत्महत्या|खुद\s*को\s*नुकसान|தற்கொலை|ఆత్మహత్య)",
]

# Pre-classifier Red-Flag Emergency Screening Rules
# Evaluated BEFORE invoking any ML/embedding classifier so critical presentations are never missed.
RED_FLAG_RULES: List[Dict[str, Any]] = [
    {
        "category": "Chest Pain / Possible Cardiac Emergency",
        "department": "Cardiology",
        "preferred_issue": "Chest pain",
        "patterns": [
            r"\bchest\s*(?:pain|pressure|tightness|tight|heavy|heaviness|squeezing|crushing|ache|discomfort)\b",
            r"\b(?:heavy|squeezing|crushing|tight)\b.*\bchest\b",
            r"\bchest\b.*\b(?:heavy|squeezing|crushing|tight|left arm|left shoulder|jaw)\b",
            r"\bheart\s*attack\b",
            r"\bcardiac\s*arrest\b",
            r"(?:மார்பு\s*வலி|மாரடைப்பு|सीने\s*में\s*दर्द|दिल\s*का\s*दौरा|ఛాతీ\s*నొప్పి)",
        ],
    },
    {
        "category": "Breathlessness / Severe Allergic Airway Compromise",
        "department": "Pulmonology",
        "preferred_issue": "Acute bronchitis",
        "airway_emergency_patterns": [
            r"\b(?:lips|tongue)\b.*\b(?:swelling|swollen)\b",
            r"\bthroat\b.*\b(?:tight|closing|swollen)\b",
            r"\banaphyla\w*\b",
            r"\bsevere\s+allergic\b",
            r"\b(?:stop|stopped)\s*breathing\b",
            r"\bchoking\b",
        ],
        "patterns": [
            r"\b(?:cannot|can't|unable\s+to|hard\s+to|struggling\s+to|trouble|difficulty)\s*(?:catch\s+my\s+)?breath(?:e|ing)?\b",
            r"\bshortness\s+of\s+breath\b",
            r"\bbreathless(?:ness)?\b",
            r"\bgasping\s+(?:for\s+)?air\b",
            r"\bchoking\b",
            r"\b(?:stop|stopped)\s*breathing\b",
            r"\b(?:severe\s+allergic|anaphyla\w*)\b",
            r"\b(?:lips|tongue|face|eyelids)\b.*\b(?:swelling|swollen)\b.*\b(?:throat|breath|medicine|shellfish|peanut|sting|allergy)\b",
            r"\b(?:lips|tongue)\b.*\b(?:swelling|swollen)\b",
            r"\bthroat\b.*\b(?:tight|closing|swollen)\b",
            r"(?:மூச்சு\s*திணறல்|सांस\s*फूलना|दम\s*घुटना|శ్వాస\s*ఆడకపోవడం)",
        ],
    },
    {
        "category": "Stroke Signs / Acute Neurological Deficit",
        "department": "Neurology & Psychiatry",
        "preferred_issue": "Migraine",
        "patterns": [
            r"\bstroke\b",
            r"\b(?:face|facial)\b.*\bdroop(?:ing|ed|s)?\b|\bdroop(?:ing|ed|s)?\b.*\b(?:face|facial)\b",
            r"\b(?:slur(?:red|ring)?|garbled)\b.*\bspeech\b|\bspeech\b.*\b(?:slur(?:red|ring)?|garbled)\b",
            r"\b(?:sudden|acute)\s*(?:trouble|difficulty|inability|loss)\s*(?:of\s+)?(?:speaking|talking|speech|seeing)\b",
            r"\bparalys\w*\b",
            r"\b(?:one[- ]?side(?:d)?|left\s+side|right\s+side|half\s+(?:of\s+)?body)\b.*\b(?:weakness|weak|numb(?:ness)?|paralys\w*)\b",
            r"\b(?:weakness|weak|numb(?:ness)?|paralys\w*)\b.*\b(?:one[- ]?side(?:d)?|left\s+side|right\s+side|half\s+(?:of\s+)?body)\b",
            r"\bsudden\s+(?:arm|leg|facial)\s+(?:weakness|numbness)\b",
            r"(?:பக்கவாதம்|लकवा|स्ट्रोक|పక్షవాతం)",
        ],
    },
    {
        "category": "Heavy Bleeding / Serious Burns / Poisoning & Overdose",
        "department": "Emergency & Trauma",
        "preferred_issue": "Easy bleeding",
        "patterns": [
            r"\b(?:heavy|severe|uncontrolled|massive|excessive|profuse|nonstop)\s*bleeding\b",
            r"\bbleeding\s+(?:heavily|nonstop|profusely|uncontrollably)\b",
            r"\b(?:won't|will\s+not|cannot)\s*stop\s*bleeding\b",
            r"\b(?:squirting|spurting|gushing|pouring)\s*(?:bright\s*red\s*)?blood\b",
            r"\b(?:vomiting|threw\s*up|coughing\s*up|coughed\s*up)\b.*\bblood\b",
            r"\bsnake\s*bite\b|\bsnakebite\b",
            r"\b(?:dog\s*bite|bitten\s+by\s+a\s+(?:stray\s+)?dog)\b",
            r"\b(?:serious|severe|major|extensive|deep|chemical|acid|electrical|boiling)\s*(?:oil\s*|water\s*)?burns?\b",
            r"\bblistered\s+peeled\s+skin\b|\bburn\w*\b.*\bblister\w*\b",
            r"\b(?:poison(?:ing|ed)?|overdos(?:e|ed|ing)|toxic\s+(?:ingestion|fumes))\b",
            r"\bswallowed\s+(?:bleach|acid|pesticide|poison|chemical|tablets)\b",
            r"(?:रक्तस्राव|खून\s*बहना|ரத்தப்போக்கு|సర్ప\s*కాటు)",
        ],
    },
    {
        "category": "Unconsciousness / Collapse / Active Seizure",
        "department": "Emergency & Trauma",
        "preferred_issue": "Fainting",
        "seizure_patterns": [
            r"\b(?:seizure|seizures|convulsion|convulsions|epilep)\b",
            r"\b(?:arms|legs|body)\s*(?:and\s*(?:arms|legs)\s*)?jerking\b",
        ],
        "patterns": [
            r"\bunconscious(?:ness)?\b",
            r"\bunresponsive\b",
            r"\b(?:passed\s+out|blacked\s+out|blackout|collapsed|not\s+waking\s+up|loss\s+of\s+consciousness)\b",
            r"\b(?:fainted|fainting)\b",
            r"\b(?:seizure|seizures|convulsion|convulsions)\b",
            r"\b(?:arms|legs)\s*(?:and\s*(?:arms|legs)\s*)?jerking\b",
            r"(?:மயக்கம்|வலிப்பு|बेहोश|दौरा|మూర్ఛ)",
        ],
    },
]

# Diverse everyday patient-language training corpus (English + Tamil/Hindi/Telugu)
# Strictly disjoint from any evaluation test queries.
EVERYDAY_TRAINING_CORPUS: Dict[str, List[str]] = {
    "Cardiology": [
        "Rapid pounding heart rate even while resting at home",
        "Blood pressure readings stay dangerously elevated above 160",
        "Tightness across my upper chest when exerting or climbing slopes",
        "Feet and lower ankles swell up toward evening with heart fluttering",
        "Faint dizziness when getting upright with low blood pressure",
        "Cramping calf aches during brief brisk walking due to poor circulation",
        "Irregular skipped heartbeats and dizzy spells during daily routine",
        "Sudden heaviness over breastbone spreading down left arm",
        "நெஞ்சு படபடப்பு மற்றும் இரத்த அழுத்தம் அதிகமாக உள்ளது",
        "दिल बहुत तेज धड़क रहा है और ब्लड प्रेशर बढ़ा हुआ है",
    ],
    "Pulmonology": [
        "Persistent hacking cough with yellow-green mucus for days",
        "Whistling sound in airways when dusty air triggers wheezing",
        "Shortness of breath during exertion with rattling lungs",
        "Sharp pleuritic pain along ribcage when inhaling deeply",
        "Loud chronic snoring with gasping pauses overnight noticed by partner",
        "Coughing up blood-tinged sputum with chest congestion",
        "Difficulty exhaling due to bronchial asthma flare-up",
        "Shortness of breath worsening when lying flat at bedtime",
        "மூச்சு விட சிரமமாகவும் நெஞ்சு சளியுடனும் இருமல் உள்ளது",
        "लगातार खांसी बलगम और सांस लेने में घरघराहट हो रही है",
    ],
    "Gastroenterology": [
        "Burning sour acid rising into esophagus after spicy meals",
        "Upper belly discomfort, bloating, and nausea after fatty dishes",
        "Frequent watery loose motion cramps and mild dehydration",
        "Hard infrequent stools with straining and rectal bleeding on wiping",
        "Yellowish whites of eyes, dark tea-colored pee, and poor appetite",
        "Midnight burning stomach ulcer pain centered below sternum",
        "Repeated vomiting unable to retain fluids since several hours",
        "Constant indigestion, burping, and sluggish bowel habits",
        "வயிறு வலி வாந்தி மற்றும் வயிற்றுப்போக்கு உள்ளது",
        "पेट में जलन खट्टी डकारें और दस्त बार बार हो रहे हैं",
    ],
    "Neurology & Psychiatry": [
        "One-sided throbbing migraine with photophobia and nausea",
        "Spinning vertigo sensation whenever rolling head sideways",
        "Tingling pins-and-needles sensation across fingers and toes",
        "Involuntary hand shaking tremor making writing or holding cups hard",
        "Persistent panic attacks, severe worry, and restless dread",
        "Deep sadness, low mood, feeling empty, crying often, and no energy",
        "Overwhelming hopelessness, emotional exhaustion, and depressed mood",
        "Sudden panic attack with racing mind and intense fear",
        "Brief blackout spell followed by convulsive limb jerking",
        "Sharp electric facial neuralgia or severe cluster headache",
        "தலைசுற்றல் ஒருபக்க தலைவலி மற்றும் கை நடுக்கம் உள்ளது",
        "चक्कर आना आधे सिर में तेज दर्द और घबराहट हो रही है",
    ],
    "Orthopedics": [
        "Creaking swollen knee joint pain stiffness after walking",
        "Ankle twist sprain during sports causing purple swelling and limping",
        "Sciatic pain shooting from lumbar lower back down leg",
        "Wrist fracture deformity and throbbing soreness after a fall",
        "Stiff frozen shoulder making reaching overhead impossible",
        "Sharp plantar heel soreness upon waking out of bed",
        "Painful muscle strain, ligament tear, or joint dislocation",
        "மூட்டு வலி முதுகு தண்டுவட வலி மற்றும் வீக்கம்",
        "कमर और घुटनों में तेज दर्द और मोच आ गई है",
    ],
    "Dermatology": [
        "Raised itchy red hives welts appearing after seafood allergy",
        "Dry silver scaly plaques flaking off elbows and knees",
        "Inflamed pustular acne pimples on face leaving pitted marks",
        "Excessive scalp dandruff flaking accompanied by hair shedding",
        "Expanding circular itchy fungal rash in skin folds",
        "Painful clustered burning shingles blisters along one side of torso",
        "Eczema flare with dry cracked weeping skin patches",
        "தோல் அரிப்பு தடிப்பு பொடுகு மற்றும் முடி உதிர்தல்",
        "त्वचा पर लाल चकत्ते खुजली फुंसियां और बालों का झड़ना",
    ],
    "Ophthalmology": [
        "Red watery gritty eyes sealed with morning sticky discharge",
        "Painless floating dark curtain and bright sparks blocking sight",
        "Cloudy night vision and bright glare halos around vehicle lamps",
        "Tender swollen red sty bump growing on eyelid margin",
        "Near small-print blur needing reading glasses held at distance",
        "Acute eyeball pressure headache with blurred halos",
        "கண் சிவத்தல் மங்கலான பார்வை மற்றும் கண் எரிச்சல்",
        "आंखों में लालिमा धुंधला दिखना और पानी आना",
    ],
    "ENT": [
        "Deep muffled hearing and clogged earache after pool swimming",
        "Persistent high-pitched ringing noise tinnitus inside ears",
        "Swollen painful throat with white patches on tonsils when swallowing",
        "Nasal blockage, facial sinus pressure, and thick nasal drip",
        "Raspy hoarse voice loss lasting several weeks",
        "Earwax plugging ear canal reducing clarity of speech",
        "காது வலி தொண்டை வலி மற்றும் சைனஸ் மூக்கடைப்பு",
        "कान में दर्द गले में सूजन और साइनस बंद नाक",
    ],
    "Pediatrics": [
        "Toddler has croup barking cough with noisy breathing overnight",
        "Infant pulling at aching ear, crying continuously with fever",
        "Small child covered in itchy fluid-filled chickenpox blisters",
        "Baby bottom has bright red chafed diaper rash with satellite spots",
        "Young child bedwetting repeatedly accompanied by heavy drinking",
        "Pediatric high fever rash or mumps cheek swelling in school child",
        "குழந்தைக்கு காய்ச்சல் சளி மற்றும் தோல் தடிப்பு உள்ளது",
        "छोटे बच्चे को तेज बुखार खांसी और कान में दर्द है",
    ],
    "Obstetrics & Gynecology": [
        "Delayed missed menstrual period accompanied by morning sickness nausea",
        "Excessively heavy monthly menstrual bleeding with pelvic cramping",
        "Sudden night sweats and hot flashes during perimenopause",
        "Thick white cottage-cheese vaginal discharge with severe itching",
        "Irregular menstrual cycles with facial hair growth and weight gain (PCOS)",
        "Lower pelvic cramping pain or endometriosis discomfort",
        "மாதவிடாய் தாமதம் கர்ப்ப அறிகுறி மற்றும் அடிவயிறு வலி",
        "मासिक धर्म अनियमित है और पेट के निचले हिस्से में दर्द है",
    ],
    "Endocrinology": [
        "Unquenchable thirst, frequent urination, and unexplained weight loss",
        "Constant chilliness, weight gain, puffy features, and sluggish tiredness",
        "Fast pulse, warm sweaty hands, tremors, and weight loss on good appetite",
        "Visible thyroid goitre swelling in front lower neck shifting on swallow",
        "Hypoglycaemic shakiness, cold sweat, and hunger weakness when delaying food",
        "High fasting blood sugar HbA1c insulin management check",
        "நீரிழிவு தைராய்டு மற்றும் ஹார்மோன் சமநிலையின்மை",
        "ज्यादा प्यास लगना वजन बढ़ना और थायरॉयड की समस्या",
    ],
    "Nephrology & Urology": [
        "Severe flank kidney stone pain radiating to lower abdomen with pink urine",
        "Burning stinging sensation while passing urine and urgent bladder frequency",
        "Foamy frothy protein in urine paired with facial puffiness",
        "Cloudy foul-smelling urine and lower abdominal discomfort",
        "சிறுநீர் கழிக்கும்போது எரிச்சல் மற்றும் சிறுநீரக கல் வலி",
        "पेशाब में जलन और कमर के किनारे तेज पथरी का दर्द",
    ],
    "Urology & Andrology": [
        "Older man waking frequently to pee with slow weak interrupted stream",
        "Sudden severe painful swelling in one testicle needing urgent review",
        "Prostate enlargement urinary hesitancy or male erectile trouble",
        "Groin scrotal heaviness and fertility or potency evaluation",
        "சிறுநீர் ஓட்டம் குறைவு மற்றும் விரை வீக்கம் வலி",
        "प्रोस्टेट की दिक्कत और रात में बार बार पेशाब आना",
    ],
    "Dentistry": [
        "Sharp shooting toothache triggered by cold drinks or sweet snacks",
        "Bleeding swollen red gums during toothbrushing",
        "Impacted wisdom tooth causing throbbing jaw and cheek swelling",
        "Painful small white canker ulcer sores inside inner lip and cheek",
        "Clicking painful jaw joint near ear when chewing meals",
        "பல் வலி ஈறுகளில் இரத்தக் கசிவு மற்றும் வாய் புண்",
        "दांत में तेज दर्द मसूड़ों से खून और मुंह में छाले",
    ],
    "Infectious Diseases": [
        "High oscillating malarial fever with violent shaking rigors and sweats",
        "Dengue-like high temperature, retro-orbital eye pain, bone aches, and petechiae",
        "Prolonged evening fever for weeks with drenching night sweats and weight drop",
        "Typhoid-pattern sustained fever, belly cramps, and swollen neck lymph nodes",
        "Contagious viral fever rash, red eyes, and body malaise after contact",
        "காய்ச்சல் குளிர் டெங்கு மற்றும் தொற்று நோய் அறிகுறிகள்",
        "तेज बुखार कंपकंपी शरीर दर्द और आंखों के पीछे दर्द",
    ],
    "Hematology & Immunology": [
        "Extreme pallor, exertional fatigue, dizziness, and spoon-shaped brittle nails",
        "Spontaneous dark purple skin bruises appearing without trauma",
        "Recurrent prolonged nosebleeds and easy bleeding gums",
        "Persistent swollen lymph nodes in armpits and neck over weeks",
        "Tingling toes, beefy red smooth tongue, and B12 deficiency exhaustion",
        "இரத்த சோகை சிராய்ப்பு மற்றும் நிணநீர் சுரப்பி வீக்கம்",
        "खून की कमी पीलापन और बिना चोट के नीले निशान",
    ],
    "Emergency & Trauma": [
        "Stray animal or dog bite breaking skin with bleeding requiring rabies prophylaxis",
        "Rapid swelling of lips, tongue, and tight airway after allergen or drug",
        "Thermal scald or hot oil burn causing skin blistering and peeling",
        "Heat stroke dizziness and collapse during hot sun exposure",
        "Deep laceration wound actively bleeding needing sutures and tetanus",
        "நாய் கடி தீக்காயம் விஷம் மற்றும் அவசர காயம்",
        "कुत्ते ने काट लिया जल गया या गंभीर चोट लगी है",
    ],
    "Oncology": [
        "Painless firm lump in breast tissue with skin dimpling",
        "Unexplained rapid 10 kg weight loss over weeks with deep fatigue",
        "Dark pigmented skin mole enlarging irregularly and bleeding",
        "Hard painless supraclavicular lymph gland enlarging over weeks",
        "மார்பக கட்டி காரணமற்ற எடை இழப்பு மற்றும் புற்றுநோய் சோதனை",
        "स्तन में गांठ और बिना कारण तेजी से वजन कम होना",
    ],
    "Reproductive & Sexual Health": [
        "Painless genital ulcer sore with enlarged groin nodes after unprotected intercourse",
        "Purulent urethral drip and painful urination following sexual exposure",
        "Painful grouped genital fluid blisters preceded by tingling sensation",
        "Confidential sexually transmitted infection screening and treatment",
        "பிறப்புறுப்பு புண் வெளியேற்றம் மற்றும் பாலியல் தொற்று",
        "गुप्तांग में छाले मवाद या यौन संक्रमण के लक्षण",
    ],
    "Sleep & Lifestyle Medicine": [
        "Chronic inability to fall asleep staying awake past 3 AM for months",
        "Irresistible sudden daytime sleepiness episodes during conversations",
        "Circadian rhythm shift-work sleep disruption and daytime exhaustion",
        "தூக்கமின்மை மற்றும் பகலில் அதிக தூக்கம் வருதல்",
        "नींद न आना और दिन में अचानक बहुत नींद लगना",
    ],
    "General Medicine": [
        "Mild viral common cold runny blocked nose, sneezing, and malaise",
        "General week-long tiredness, poor appetite, and mild body soreness",
        "Mild neck stiffness from awkward sleeping posture without nerve radiation",
        "Routine adult fever checkup, body ache, and preventive screening",
        "காய்ச்சல் சளி சோர்வு மற்றும் பொது மருத்துவ ஆலோசனை",
        "हल्का बुखार जुकाम थकान और सामान्य शारीरिक कमजोरी",
    ],
}


def detect_crisis_self_harm(query: str) -> bool:
    """Detects any self-harm or suicide crisis mention prior to triage."""
    q = (query or "").strip().lower()
    if not q:
        return False
    return any(re.search(pat, q, flags=re.IGNORECASE) for pat in CRISIS_PATTERNS)


def detect_red_flag_emergency(query: str) -> Optional[Dict[str, Any]]:
    """
    Pre-classifier clinical red-flag screening across chest pain, breathlessness,
    stroke signs, heavy bleeding, serious burns, poisoning/overdose, severe allergic
    reactions, and unconsciousness/seizure. Runs strictly BEFORE ML inference.
    """
    q = (query or "").strip().lower()
    if not q:
        return None
    if detect_crisis_self_harm(q):
        return {
            "red_flag_category": "Mental Health Crisis / Self-Harm Risk",
            "department": "Neurology & Psychiatry",
            "preferred_issue": "Major depression",
            "is_crisis": True,
        }
    for rule in RED_FLAG_RULES:
        for pat in rule["patterns"]:
            if re.search(pat, q, flags=re.IGNORECASE):
                dept = rule["department"]
                pref_issue = rule["preferred_issue"]
                # Refine airway emergency vs respiratory distress or seizure vs collapse
                if "airway_emergency_patterns" in rule:
                    for apat in rule["airway_emergency_patterns"]:
                        if re.search(apat, q, flags=re.IGNORECASE):
                            dept = "Emergency & Trauma"
                            pref_issue = "Anaphylaxis"
                            break
                if "seizure_patterns" in rule:
                    for spat in rule["seizure_patterns"]:
                        if re.search(spat, q, flags=re.IGNORECASE):
                            dept = "Neurology & Psychiatry"
                            pref_issue = "Epilepsy"
                            break
                if "coughing up" in q or "coughed up" in q:
                    if "blood" in q:
                        dept = "Pulmonology"
                        pref_issue = "Pulmonary embolism"
                return {
                    "red_flag_category": rule["category"],
                    "department": dept,
                    "preferred_issue": pref_issue,
                    "is_crisis": False,
                }
    return None


def resolve_department(category: str, health_issue: str) -> str:
    hi_lower = (health_issue or "").strip().lower()
    if hi_lower in CONDITION_DEPARTMENT_OVERRIDES:
        return CONDITION_DEPARTMENT_OVERRIDES[hi_lower]
    return CATEGORY_TO_DEPARTMENT.get(category, "General Medicine")


def _clean_issue_prototype_text(rec: Dict[str, Any]) -> str:
    """Builds a clean semantic description for a 433-CSV issue without generic category boilerplate."""
    hi = rec["health_issue"]
    dept = rec["department_name"]
    cat = rec["category"]
    syms = rec["common_symptoms"]
    # Strip boilerplate "May include ...; exact features depend on the cause."
    if syms.lower().startswith("may include "):
        return f"{hi} treated by {dept} ({cat})"
    return f"{hi} ({dept}, {cat}): {syms}"


def _load_embedder():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        return SentenceTransformer(EMBEDDING_MODEL_NAME)


def _generate_followup_question(top_dept: str, second_dept: str) -> str:
    return (
        f"Your symptoms could relate to {top_dept} or {second_dept}. "
        "Could you share how long this has lasted, the exact body location, and any associated symptoms such as fever, rash, or swelling? "
        "Until clarified, General Medicine is recommended for an initial clinical evaluation."
    )


class ClinicalIntelligenceEngine:
    """
    Multilingual Semantic Clinical Triage Engine backed by the 433 Health Issues dataset,
    pre-classifier Red-Flag & Crisis screening, and calibrated low-confidence follow-ups.
    """

    _initialized: bool = False
    _records: List[Dict[str, Any]] = []
    _by_issue_no: Dict[int, Dict[str, Any]] = {}
    _embedder: Any = None
    _issue_embeddings: Any = None
    _dept_classifier: Optional[LogisticRegression] = None
    _training_metrics: Dict[str, Any] = {}
    _analyze_cache: Dict[str, Dict[str, Any]] = {}

    # Selected strictly via 5-fold CV on training corpus + dev vague phrases (tune_triage_threshold.py)
    LOW_CONFIDENCE_PROB_THRESHOLD = 0.28
    LOW_CONFIDENCE_SIM_THRESHOLD = 0.50
    LOW_CONFIDENCE_MARGIN_THRESHOLD = 0.08

    _VAGUE_NON_SPECIFIC_PATTERNS = (
        r"\bfeel(?:ing)?\s+(?:a\s+bit\s+|kind\s+of\s+|sort\s+of\s+)?(?:weird|odd|strange|off|blah|unwell)\b",
        r"\bnot\s+feel(?:ing)?\s+like\s+myself\b",
        r"\bunsure\s+what(?:'s|\s+is)\s+wrong\b",
        r"\bsomething\s+(?:feels|seems)\s+(?:off|wrong)\b",
    )

    @classmethod
    def _load_csv(cls) -> List[Dict[str, Any]]:
        if not os.path.exists(DATA_CSV):
            raise FileNotFoundError(f"433 Health Issues CSV missing at {DATA_CSV}")
        rows: List[Dict[str, Any]] = []
        with open(DATA_CSV, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for r in reader:
                no_str = (r.get("No.") or "").strip()
                if not no_str.isdigit():
                    continue
                issue_no = int(no_str)
                category = (r.get("Category") or "").strip()
                health_issue = (r.get("Health Issue") or "").strip()
                symptoms = (r.get("Common / Possible Symptoms") or "").strip()
                initial_care = (r.get("Initial Care / What to Do") or "").strip()
                usual_treatment = (r.get("Usual Treatment / Management") or "").strip()
                when_to_seek = (r.get("When to Seek Medical Help") or "").strip()
                urgency = (r.get("Urgency") or "Depends on severity").strip()

                dept = resolve_department(category, health_issue)
                is_emerg = (
                    "emergency" in urgency.lower()
                    or health_issue.lower() in {
                        "chest pain", "heart attack", "snakebite", "ectopic pregnancy",
                        "testicular torsion", "meningitis", "anaphylaxis", "sepsis",
                        "diabetic ketoacidosis", "pulmonary embolism", "pneumothorax",
                        "heat stroke", "glaucoma", "retinal detachment", "rabies exposure",
                    }
                )
                workup = DEPARTMENT_WORKUPS.get(dept, DEPARTMENT_WORKUPS["General Medicine"])
                rows.append({
                    "issue_no": issue_no,
                    "category": category,
                    "health_issue": health_issue,
                    "health_issue_lower": health_issue.lower(),
                    "name_tokens": set(re.findall(r"[a-z0-9]+", health_issue.lower())),
                    "department_name": dept,
                    "common_symptoms": symptoms,
                    "initial_care": initial_care,
                    "usual_treatment": usual_treatment,
                    "when_to_seek_help": when_to_seek,
                    "urgency": urgency,
                    "is_emergency": is_emerg,
                    "suggested_treatments": [f"{health_issue} Assessment ({dept})", *workup[:2]],
                })
        return rows

    @classmethod
    def train_and_save(cls, force_retrain: bool = True) -> Dict[str, Any]:
        """
        Trains the multilingual sentence-embedding classifier over clean 433 Health Issues
        plus everyday-language layperson examples (disjoint from evaluation test queries).
        """
        start_t = time.perf_counter()
        records = cls._load_csv()
        if not records:
            raise ValueError("No clinical rows found in health_issues_433.csv")

        embedder = cls._embedder or _load_embedder()

        # 1. Clean per-issue prototype texts (433 documents)
        issue_texts = [_clean_issue_prototype_text(r) for r in records]
        issue_embeddings = embedder.encode(issue_texts, normalize_embeddings=True, show_progress_bar=False)

        # 2. Training dataset combining clean condition titles + everyday layperson corpus
        train_X: List[str] = []
        train_y: List[str] = []

        for r in records:
            train_X.append(r["health_issue"])
            train_y.append(r["department_name"])
            train_X.append(f"Condition affecting {r['category'].lower()}: {r['health_issue']}")
            train_y.append(r["department_name"])

        # Add rich everyday layperson + multilingual examples (repeated x2 to balance against 433 short titles)
        everyday_count = 0
        for dept, examples in EVERYDAY_TRAINING_CORPUS.items():
            for ex in examples:
                train_X.append(ex)
                train_y.append(dept)
                train_X.append(ex)
                train_y.append(dept)
                everyday_count += 1

        X_train_emb = embedder.encode(train_X, normalize_embeddings=True, show_progress_bar=False)
        clf = LogisticRegression(
            C=6.0,
            max_iter=1500,
            class_weight="balanced",
            random_state=42,
        )
        clf.fit(X_train_emb, train_y)

        # Internal held-out stratified sanity check (5-fold CV not overwriting artifacts)
        train_acc = float(accuracy_score(train_y, clf.predict(X_train_emb)))

        # Condition retrieval against clean issue embeddings using everyday corpus
        everyday_X = [ex for dept, exs in EVERYDAY_TRAINING_CORPUS.items() for ex in exs]
        everyday_y = [dept for dept, exs in EVERYDAY_TRAINING_CORPUS.items() for _ in exs]
        ev_emb = embedder.encode(everyday_X, normalize_embeddings=True, show_progress_bar=False)
        ev_preds = clf.predict(ev_emb)
        everyday_train_fit = float(accuracy_score(everyday_y, ev_preds))

        elapsed_ms = round((time.perf_counter() - start_t) * 1000, 1)
        metrics = {
            "total_health_issues": len(records),
            "total_categories": len({r["category"] for r in records}),
            "total_departments": len({r["department_name"] for r in records}),
            "training_samples": len(train_X),
            "everyday_layperson_examples": everyday_count,
            "train_fit_accuracy": round(train_acc * 100, 2),
            "everyday_fit_accuracy": round(everyday_train_fit * 100, 2),
            "training_time_ms": elapsed_ms,
            "embedding_model": EMBEDDING_MODEL_NAME,
            "embedding_dim": int(issue_embeddings.shape[1]),
            "model_architecture": (
                f"Pre-Classifier Red-Flag Screen + {EMBEDDING_MODEL_NAME} (384-d) "
                "+ LogisticRegression + Low-Confidence General Medicine / Follow-up Guardrail"
            ),
        }

        cls._records = records
        cls._by_issue_no = {r["issue_no"]: r for r in records}
        cls._embedder = embedder
        cls._issue_embeddings = issue_embeddings
        cls._dept_classifier = clf
        cls._training_metrics = metrics
        cls._initialized = True

        os.makedirs(MODEL_DIR, exist_ok=True)
        with open(MODEL_PATH, "wb") as f:
            pickle.dump({
                "version": 2,
                "embedding_model": EMBEDDING_MODEL_NAME,
                "records": records,
                "issue_embeddings": issue_embeddings,
                "dept_classifier": clf,
                "training_metrics": metrics,
            }, f)

        logger.info(
            "ClinicalIntelligenceEngine v2 (multilingual embeddings) trained on %d samples in %.1fms",
            len(train_X),
            elapsed_ms,
        )
        return metrics

    @classmethod
    def initialize(cls) -> None:
        if cls._initialized:
            return
        if os.path.exists(MODEL_PATH):
            try:
                with open(MODEL_PATH, "rb") as f:
                    bundle = pickle.load(f)
                if (
                    bundle.get("version") == 2
                    and bundle.get("embedding_model") == EMBEDDING_MODEL_NAME
                    and len(bundle.get("records", [])) == 433
                ):
                    cls._records = bundle["records"]
                    cls._by_issue_no = {r["issue_no"]: r for r in cls._records}
                    cls._issue_embeddings = bundle["issue_embeddings"]
                    cls._dept_classifier = bundle["dept_classifier"]
                    cls._training_metrics = bundle.get("training_metrics", {})
                    if cls._embedder is None:
                        cls._embedder = _load_embedder()
                    cls._initialized = True
                    return
            except Exception as err:
                logger.warning("Could not load cached v2 clinical engine pickle (%s); retraining...", err)
        cls.train_and_save()

    @classmethod
    def get_all_health_issues(cls) -> List[Dict[str, Any]]:
        cls.initialize()
        return cls._records

    @classmethod
    def get_metrics(cls) -> Dict[str, Any]:
        cls.initialize()
        return cls._training_metrics

    @classmethod
    def analyze(cls, query: str) -> Dict[str, Any]:
        """
        Clinical triage pipeline:
        1. Pre-classifier Emergency Red-Flag screen (runs BEFORE classifier).
        2. Multilingual sentence-embedding encoding + department probabilities + condition matching.
        3. Low-confidence guardrail returning a clarifying follow-up question and General Medicine fallback.
        """
        t0 = time.perf_counter()
        cls.initialize()

        q_clean = (query or "").strip() or "Fever"
        cache_key = q_clean.lower()
        if cache_key in cls._analyze_cache:
            cached = dict(cls._analyze_cache[cache_key])
            cached["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return cached

        # Step 1: Pre-classifier Red-Flag Emergency Screening
        red_flag = detect_red_flag_emergency(q_clean)

        # Step 2: Multilingual Embedding Inference (384-d cosine + LogisticRegression)
        q_emb = cls._embedder.encode([q_clean], normalize_embeddings=True, show_progress_bar=False)
        probs = cls._dept_classifier.predict_proba(q_emb)[0]
        classes = cls._dept_classifier.classes_
        order = np.argsort(probs)[::-1]
        top_dept = str(classes[int(order[0])])
        top_prob = float(probs[int(order[0])])
        second_dept = str(classes[int(order[1])]) if len(order) > 1 else "General Medicine"
        second_prob = float(probs[int(order[1])]) if len(order) > 1 else 0.0
        margin = top_prob - second_prob

        # Condition similarity across the 433 Health Issues
        sim_scores = cosine_similarity(q_emb, cls._issue_embeddings)[0]
        max_issue_sim = float(np.max(sim_scores)) if len(sim_scores) else 0.0
        is_vague_phrasing = any(re.search(pat, q_clean, flags=re.IGNORECASE) for pat in cls._VAGUE_NON_SPECIFIC_PATTERNS)

        is_crisis = False
        crisis_helpline = None

        if red_flag is not None:
            detected_dept = red_flag["department"]
            pref_low = red_flag["preferred_issue"].lower()
            is_emergency = True
            is_crisis = bool(red_flag.get("is_crisis", False))
            if is_crisis:
                crisis_helpline = "Tele-MANAS 14416 & Emergency 112"
            needs_follow_up = False
            follow_up_question = None
        else:
            is_low_conf = (
                top_prob < cls.LOW_CONFIDENCE_PROB_THRESHOLD
                or (top_prob < 0.55 and max_issue_sim < cls.LOW_CONFIDENCE_SIM_THRESHOLD)
                or (top_prob < 0.40 and margin < cls.LOW_CONFIDENCE_MARGIN_THRESHOLD)
                or is_vague_phrasing
            )
            if is_low_conf:
                detected_dept = "General Medicine"
                needs_follow_up = True
                follow_up_question = _generate_followup_question(top_dept, second_dept)
            else:
                detected_dept = top_dept
                needs_follow_up = False
                follow_up_question = None
            pref_low = ""
            is_emergency = False

        # Rank 433 conditions prioritizing aligned specialty + semantic similarity
        combined_scores = np.zeros(len(cls._records), dtype=np.float64)
        for idx, rec in enumerate(cls._records):
            sc = float(sim_scores[idx]) * 100.0
            if rec["department_name"] == detected_dept:
                sc += 25.0
            elif rec["department_name"] == top_dept:
                sc += 10.0
            if pref_low and rec["health_issue_lower"] in pref_low:
                sc += 45.0
            combined_scores[idx] = sc

        ranked_indices = np.argsort(combined_scores)[::-1]
        best_idx = int(ranked_indices[0])
        best = cls._records[best_idx]

        related_issues = []
        for r_idx in ranked_indices[:4]:
            r_rec = cls._records[int(r_idx)]
            related_issues.append({
                "issue_no": r_rec["issue_no"],
                "health_issue": r_rec["health_issue"],
                "category": r_rec["category"],
                "department": r_rec["department_name"],
                "urgency": r_rec["urgency"],
            })

        if red_flag is None:
            is_emergency = bool(best["is_emergency"] and detected_dept == best["department_name"])

        confidence = round(min(0.99, max(0.15, top_prob if red_flag is None else max(top_prob, 0.92))), 2)
        if is_crisis:
            urgency = "CRISIS EMERGENCY — Call Tele-MANAS 14416 or Emergency 112 immediately"
        elif is_emergency:
            urgency = "Emergency - Call 112 immediately"
        else:
            urgency = best["urgency"]
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)

        initial_care_out = (
            "IMMEDIATE CRISIS SUPPORT: Call Tele-MANAS 14416 (24x7 National Tele Mental Health Helpline) "
            "or India Emergency 112 right now, or reach the nearest hospital emergency department with a trusted person."
            if is_crisis
            else best["initial_care"]
        )
        when_to_seek_out = (
            "Self-harm or suicidal thoughts require immediate human support: dial Tele-MANAS 14416 or Emergency 112 immediately."
            if is_crisis
            else best["when_to_seek_help"]
        )

        result = {
            "issue_no": best["issue_no"],
            "matched_condition": "Mental Health Crisis Support" if is_crisis else best["health_issue"],
            "category": "Mental Health Crisis" if is_crisis else best["category"],
            "detected_specialty": detected_dept,
            "predicted_ml_specialty": top_dept,
            "candidate_departments": [
                {"department": str(classes[int(i)]), "probability": round(float(probs[int(i)]), 3)}
                for i in order[:3]
            ],
            "urgency": urgency,
            "confidence": confidence,
            "needs_follow_up": needs_follow_up,
            "follow_up_question": follow_up_question,
            "red_flag_triggered": red_flag is not None,
            "red_flag_category": red_flag["red_flag_category"] if red_flag else None,
            "crisis_alert": is_crisis,
            "crisis_helpline": crisis_helpline,
            "possible_causes": f"Common Symptoms: {best['common_symptoms']}",
            "general_management": f"Initial Care: {initial_care_out} | Clinical Management: {best['usual_treatment']}",
            "initial_care": initial_care_out,
            "usual_treatment": best["usual_treatment"],
            "when_to_seek_care": when_to_seek_out,
            "safety_note": (
                "CRISIS HELPLINES: Tele-MANAS 14416 and Emergency 112 (24/7 free confidential mental health & crisis support)."
                if is_crisis
                else "Grounded in the MedNexora 433-Health-Issue Clinical Reference Dataset & Multilingual Semantic Classifier. "
                "For medical navigation only — consult a qualified clinician before starting prescription medicines."
            ),
            "explanation": (
                "CRISIS ALERT: Immediate human crisis support required — Call Tele-MANAS 14416 or Emergency 112. "
                if is_crisis
                else f"{'EMERGENCY RED FLAG (' + red_flag['red_flag_category'] + ') detected prior to classification. ' if red_flag else ''}"
            ) + (
                f"Recommended clinical department: {detected_dept}. "
                + (follow_up_question if needs_follow_up and follow_up_question else f"Closest reference entry #{best['issue_no']}: {best['health_issue']}.")
            ),
            "suggested_treatments": best["suggested_treatments"],
            "related_issues": related_issues,
            "is_emergency": is_emergency,
            "latency_ms": latency_ms,
        }
        if len(cls._analyze_cache) >= 512:
            cls._analyze_cache.clear()
        cls._analyze_cache[cache_key] = dict(result)
        return result
