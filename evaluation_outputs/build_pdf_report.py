import html
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = Path(__file__).resolve().parent

def read_ps_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16").replace("\r\n", "\n")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig").replace("\r\n", "\n")
    return raw.decode("utf-8", errors="replace").replace("\x00", "").replace("\r\n", "\n")


eval_1_2_txt = read_ps_text(EVAL_DIR / "eval_1_2_raw.txt")
eval_3_txt = read_ps_text(EVAL_DIR / "eval_3_raw.txt")
eval_3_json = json.loads((EVAL_DIR / "eval_3_100_queries.json").read_text(encoding="utf-8"))
eval_4_pg = read_ps_text(EVAL_DIR / "eval_4_pg_conn.txt")
eval_4_5_txt = read_ps_text(EVAL_DIR / "eval_4_5_raw.txt")
eval_5_txt = read_ps_text(EVAL_DIR / "eval_5_feature_audit.txt")
paper_stats_txt = read_ps_text(EVAL_DIR / "paper_stats_raw.txt")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def parse_paper_sections():
    # Extract clean blocks from eval_1_2_raw.txt for Appendix A & B tables
    lines_12 = eval_1_2_txt.splitlines()

    # Wait-time summary lines
    wait_rows = []
    first10_rows = []
    train10 = []
    val10 = []
    dup_stats = []

    mode = None
    for ln in lines_12:
        if ln.startswith("Model ") and "MAE" in ln:
            mode = "wait_summary"
            continue
        elif ln.startswith("----") and mode == "wait_summary":
            continue
        elif mode == "wait_summary":
            if not ln.strip():
                mode = None
            elif "|" in ln:
                parts = [p.strip() for p in ln.split("|")]
                if len(parts) == 4:
                    wait_rows.append(parts)
        if ln.startswith("First 10 Test Rows Comparison:"):
            mode = "first10"
            continue
        elif mode == "first10":
            if ln.strip().startswith("Row "):
                first10_rows.append(ln.strip())
            else:
                mode = None
        if ln.startswith("10 Training Examples"):
            mode = "train10"
            continue
        elif mode == "train10":
            if ln.strip().startswith("[Train"):
                train10.append(ln.strip())
            else:
                mode = None
        if ln.startswith("10 Validation Examples"):
            mode = "val10"
            continue
        elif mode == "val10":
            if ln.strip().startswith("[Val"):
                val10.append(ln.strip())
            else:
                mode = None
        if ln.startswith("Duplicate & Near-Duplicate Analysis"):
            mode = "dup"
            continue
        elif mode == "dup":
            if ln.strip():
                dup_stats.append(ln.strip())

    # Parse concurrency trace from eval_4_5_raw.txt
    lines_45 = eval_4_5_txt.splitlines()
    test_a_lines = []
    test_b_lines = []
    env_lines = []
    mode45 = None
    for ln in lines_45:
        if ln.startswith("--- Test A:"):
            mode45 = "testA"
            test_a_lines.append(ln)
            continue
        elif ln.startswith("--- Test B:"):
            mode45 = "testB"
            test_b_lines.append(ln)
            continue
        elif ln.startswith("ITEM 5:"):
            mode45 = "env"
            continue
        if mode45 == "testA" and ln.strip():
            test_a_lines.append(ln)
        elif mode45 == "testB" and (ln.strip().startswith("Elapsed:") or ln.strip().startswith("DB ") or ln.strip().startswith("Thread ")):
            test_b_lines.append(ln)
        elif mode45 == "env" and ":" in ln and not ln.startswith("==="):
            env_lines.append(ln.strip())

    return wait_rows, first10_rows, train10, val10, dup_stats, test_a_lines, test_b_lines, env_lines


def build_html() -> str:
    wait_rows, first10_rows, train10, val10, dup_stats, test_a_lines, test_b_lines, env_lines = parse_paper_sections()

    # Department breakdown from eval_3_100_queries.json
    dept_tot = {}
    dept_ok = {}
    for row in eval_3_json["all_results"]:
        ed = row["expected_dept"]
        dept_tot[ed] = dept_tot.get(ed, 0) + 1
        if row["strict_correct"]:
            dept_ok[ed] = dept_ok.get(ed, 0) + 1

    dept_rows_html = ""
    for d in sorted(dept_tot.keys()):
        t = dept_tot[d]
        c = dept_ok.get(d, 0)
        pct = 100.0 * c / t
        badge_cls = "badge-good" if pct >= 60 else ("badge-mid" if pct > 0 else "badge-bad")
        dept_rows_html += (
            f"<tr><td>{esc(d)}</td><td class='num'>{c}</td><td class='num'>{t}</td>"
            f"<td class='num'><span class='badge {badge_cls}'>{pct:.1f}%</span></td></tr>\n"
        )

    wrong_rows_html = ""
    for w in eval_3_json["wrong_answers"]:
        alias = "<span class='badge badge-mid'>Alias</span>" if w.get("clinically_plausible_alias") else ""
        wrong_rows_html += (
            f"<tr>"
            f"<td class='num'>#{w['id']:03d}</td>"
            f"<td>{esc(w['query'])}</td>"
            f"<td>{esc(w['expected_dept'])} {alias}</td>"
            f"<td>{esc(w['predicted_dept'])}</td>"
            f"<td>{esc(w.get('ml_classifier_dept', ''))}</td>"
            f"<td>{esc(w['matched_condition'])} ({w['confidence']})</td>"
            f"</tr>\n"
        )

    correct_rows_html = ""
    for r in eval_3_json["all_results"]:
        if r["strict_correct"]:
            correct_rows_html += (
                f"<tr>"
                f"<td class='num'>#{r['id']:03d}</td>"
                f"<td>{esc(r['query'])}</td>"
                f"<td>{esc(r['expected_dept'])}</td>"
                f"<td>{esc(r.get('ml_classifier_dept', ''))}</td>"
                f"<td>{esc(r['matched_condition'])} ({r['confidence']})</td>"
                f"</tr>\n"
            )

    wait_table_html = ""
    for r in wait_rows:
        highlight = " class='hl'" if "Gradient Boosting" in r[0] or "HybridWaitingTimeEngine" in r[0] or "Baseline" in r[0] else ""
        wait_table_html += (
            f"<tr{highlight}><td>{esc(r[0])}</td><td class='num'>{esc(r[1])}</td>"
            f"<td class='num'>{esc(r[2])}</td><td class='num'>{esc(r[3])}</td></tr>\n"
        )

    train10_html = "".join(f"<li><code>{esc(x)}</code></li>\n" for x in train10)
    val10_html = "".join(f"<li><code>{esc(x)}</code></li>\n" for x in val10)
    dup_html = "".join(f"<li>{esc(x)}</li>\n" for x in dup_stats)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>MedNexora — Research Paper & Empirical System Audit</title>
<style>
  @page {{
    size: A4;
    margin: 15mm 14mm 17mm 14mm;
    @bottom-left {{
      content: "MedNexora Empirical Technical Paper & Evaluation Report";
      font-family: 'Segoe UI', Arial, sans-serif;
      font-size: 8pt;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: 'Segoe UI', Arial, sans-serif;
      font-size: 8pt;
      color: #475569;
      font-weight: 600;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    font-size: 9.6pt;
    line-height: 1.48;
    color: #0f172a;
    margin: 0;
    padding: 0;
  }}
  .hero {{
    background: linear-gradient(135deg, #06283d 0%, #0b4f6c 60%, #0f766e 100%);
    color: #ffffff;
    padding: 20px 24px;
    border-radius: 8px;
    margin-bottom: 16px;
  }}
  .hero .kicker {{
    font-size: 8pt;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #5eead4;
    font-weight: 700;
    margin-bottom: 6px;
  }}
  .hero h1 {{
    font-size: 16.5pt;
    line-height: 1.25;
    margin: 0 0 10px 0;
    font-weight: 700;
    color: #ffffff;
  }}
  .hero .meta {{
    font-size: 8.6pt;
    color: #cbd5e1;
  }}
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin-bottom: 16px;
  }}
  .kpi {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-top: 3px solid #0f766e;
    border-radius: 6px;
    padding: 8px 10px;
  }}
  .kpi .lbl {{ font-size: 7.4pt; text-transform: uppercase; color: #475569; font-weight: 700; }}
  .kpi .val {{ font-size: 12pt; font-weight: 800; color: #0f172a; margin-top: 2px; }}
  .kpi .sub {{ font-size: 7.5pt; color: #64748b; }}

  h2 {{
    font-size: 12pt;
    color: #0b4f6c;
    border-bottom: 1.5px solid #cbd5e1;
    padding-bottom: 3px;
    margin-top: 16px;
    margin-bottom: 8px;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 10.3pt;
    color: #0f766e;
    margin-top: 12px;
    margin-bottom: 5px;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 7px 0; text-align: justify; }}
  ul, ol {{ margin: 4px 0 9px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  .abstract-box {{
    background: #f1f5f9;
    border-left: 4px solid #0b4f6c;
    padding: 10px 14px;
    border-radius: 4px;
    margin-bottom: 10px;
  }}
  .callout {{
    background: #fffbeb;
    border: 1px solid #fcd34d;
    border-left: 4px solid #d97706;
    padding: 9px 12px;
    border-radius: 4px;
    margin: 8px 0 12px 0;
    break-inside: avoid;
  }}
  .callout.info {{
    background: #f0fdfa;
    border-color: #99f6e4;
    border-left-color: #0f766e;
  }}
  .callout.danger {{
    background: #fef2f2;
    border-color: #fecaca;
    border-left-color: #dc2626;
  }}
  .eq {{
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 4px;
    padding: 7px 12px;
    text-align: center;
    font-family: 'Cambria Math', 'Times New Roman', serif;
    font-size: 10.2pt;
    margin: 8px 0;
    break-inside: avoid;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 7px 0 12px 0;
    font-size: 8.3pt;
  }}
  thead {{ display: table-header-group; }}
  tr {{ break-inside: avoid; }}
  th {{
    background: #0b4f6c;
    color: #ffffff;
    text-align: left;
    padding: 5px 7px;
    font-weight: 600;
    border: 1px solid #0b4f6c;
  }}
  td {{
    padding: 4px 7px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background: #f8fafc; }}
  tbody tr.hl {{ background: #ecfeff; font-weight: 600; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  code, pre {{
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 7.8pt;
    background: #f1f5f9;
    border-radius: 3px;
  }}
  code {{ padding: 1px 4px; }}
  pre {{
    padding: 7px 9px;
    border: 1px solid #cbd5e1;
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 7.4pt;
    line-height: 1.28;
    margin: 5px 0 9px 0;
  }}
  .badge {{
    display: inline-block;
    padding: 1px 5px;
    border-radius: 3px;
    font-size: 7.2pt;
    font-weight: 700;
    text-transform: uppercase;
  }}
  .badge-good {{ background: #dcfce7; color: #166534; }}
  .badge-mid {{ background: #fef3c7; color: #92400e; }}
  .badge-bad {{ background: #fee2e2; color: #991b1b; }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="hero">
  <div class="kicker">MedNexora Research Paper &amp; Full Empirical Verification Compendium &bull; 2026-12-25</div>
  <h1>MedNexora: An Empirical Evaluation of a Multi-Portal Outpatient Navigation, Waiting-Time Prediction, and Emergency Coordination Architecture</h1>
  <div class="meta">
    4-Portal Runtime: Patient (:3000) &bull; Doctor (:3001) &bull; Admin (:3002) &bull; Receptionist (:3003) &bull; FastAPI Core (:8000) &bull; All Metrics Directly Executed &amp; Saved
  </div>
</div>

<div class="kpi-strip">
  <div class="kpi">
    <div class="lbl">Best Wait Model (GBR)</div>
    <div class="val">4.9743 min MAE</div>
    <div class="sub">R&sup2; = 0.7509 vs Baseline -0.0610</div>
  </div>
  <div class="kpi">
    <div class="lbl">Deployed Hybrid Engine</div>
    <div class="val">7.6408 min MAE</div>
    <div class="sub">30.6% better than Baseline, R&sup2; = 0.4970</div>
  </div>
  <div class="kpi">
    <div class="lbl">100 Colloquial Queries</div>
    <div class="val">30.00% Strict</div>
    <div class="sub">vs 100.0% leaked CSV template val</div>
  </div>
  <div class="kpi">
    <div class="lbl">20-Thread SQLite Race</div>
    <div class="val">7/20 &amp; 14/20</div>
    <div class="sub">PG refused (10061); SQLite race</div>
  </div>
</div>

<div class="abstract-box">
  <strong>Abstract</strong> &mdash; Outpatient healthcare networks across India face fragmented specialty routing, non-adaptive waiting-time communication, front-desk concurrency conflicts across online and walk-in desks, and linguistic accessibility barriers. This paper presents <strong>MedNexora</strong>, an AI-driven four-portal platform uniting Patient Navigation (Port 3000), Doctor Operations (Port 3001, 12 modules), Admin Governance (Port 3002, 16 modules), and Receptionist Coordination (Port 3003) over a single FastAPI (<code>179</code> paths, <code>192</code> operations) and <code>42</code>-table SQLAlchemy architecture backing <code>143</code> hospitals across <code>7</code> Indian cities and <code>29</code> languages. Rather than reporting idealized metrics alone, we present a rigorous empirical audit spanning every AI and transactional subsystem. On the <code>466</code>-row chronological outpatient waiting-time test set (<code>3,101</code> total synthetic logs: <code>2,170</code> train / <code>465</code> validation / <code>466</code> test), standalone <strong>Gradient Boosting</strong> achieves <strong>4.9743 min</strong> MAE (<code>RMSE = 6.8749</code> min, <code>R&sup2; = 0.7509</code>), outperforming the deterministic <strong>Schedule Baseline</strong> (<code>MAE = 11.0170</code> min, <code>RMSE = 14.1873</code> min, <code>R&sup2; = -0.0610</code>), Linear Regression (<code>7.3262</code> min MAE, <code>R&sup2; = 0.5379</code>), Random Forest (<code>5.1356</code> min MAE, <code>R&sup2; = 0.7191</code>), PyTorch LSTM (<code>8.5334</code> min MAE row-window; <code>8.8026</code> min chronological window), and the deployed <strong>Full Hybrid Ensemble</strong> (<code>0.45 * Base + 0.35 * GBR + 0.20 * LSTM</code> with queue bounds: <code>MAE = 7.6408</code> min, <code>RMSE = 9.7681</code> min, <code>R&sup2; = 0.4970</code>). Auditing the TF-IDF + <code>LinearSVC</code> Clinical Triage Engine (<code>433</code> health issues, <code>1,299</code> train / <code>433</code> validation templates) reveals <code>0</code> exact string duplicates yet <code>100.0%</code> (<code>433/433</code>) source-issue and verbatim <code>90</code>-character symptom-prefix overlap (<code>239/433</code> with <code>SequenceMatcher &ge; 0.80</code>), explaining why internal <code>100.0%</code> template validation drops to <strong>30.00% (30/100)</strong> strict accuracy (<strong>32.00%</strong> clinically plausible) on <code>100</code> newly authored everyday patient queries (<code>0</code> CSV 6-gram overlaps). Finally, because PostgreSQL is unavailable on the evaluation host (<code>Connection refused 10061</code>) and the server runs on its SQLite fallback, a <code>20</code>-thread simultaneous single-slot booking stress test exposes <code>7/20</code> (<code>UnifiedAppointmentEngine</code>) and <code>14/20</code> (<code>AppointmentScheduler</code>) race double-bookings caused by SQLite ignoring <code>SELECT ... FOR UPDATE</code>. We conclude with a complete implementation maturity taxonomy and concrete architectural remedies.
  <br /><br />
  <strong>Keywords</strong> &mdash; Healthcare Information Systems, Waiting-Time Prediction, Gradient Boosting, Recurrent Neural Networks, Clinical NLP Generalization, Concurrency Control, Multilingual Telehealth.
</div>

<h2>I. Introduction</h2>
<p>Outpatient departments (OPDs) in urban multi-hospital networks routinely suffer from compound coordination failures. Patients struggle to match colloquial symptoms to appropriate clinical specialists, experience opaque waiting-room delays when emergency cases or consultation overruns occur, and encounter language barriers in English-centric interfaces. Concurrently, hospital reception desks process counter reservations, walk-in arrivals, urgent requests, and online portal bookings simultaneously&mdash;creating race conditions when database-level row locking is absent.</p>
<p>We present <strong>MedNexora</strong>, an integrated four-portal outpatient assistance platform designed around four engineering pillars:</p>
<ol>
  <li><strong>Unified Four-Portal Relational Core</strong>: Independent web interfaces for Patients (<code>3000</code>), Doctors (<code>3001</code>), Administrators (<code>3002</code>), and Receptionists (<code>3003</code>) orchestrated through a Node.js proxy and a shared <code>192</code>-operation FastAPI REST/SSE backend (<code>42</code> tables).</li>
  <li><strong>Clinical &amp; Prescription NLP Pipelines</strong>: Word- and character-<em>n</em>-gram TF-IDF + <code>LinearSVC</code> classifiers built over <code>health_issues_433.csv</code> (<code>433</code> issues across <code>21</code> departments) and <code>prescription_medicine_433.csv</code> (<code>14</code> medicine categories, <code>9</code> safety rules), paired with GPT-4o-mini / Windows WinRT OCR prescription digitization.</li>
  <li><strong>Emergency-Aware Triad Waiting-Time Suite</strong>: Joint prediction of <em>Waiting Time</em>, <em>Consultation Duration</em>, and <em>Total Hospital Stay</em> over <code>17</code> operational queue/clinician features using deterministic baselines, tree ensembles, and PyTorch sequence models (<code>LSTM</code>/<code>GRU</code>), updated dynamically via Server-Sent Events (SSE).</li>
  <li><strong>Safety-Constrained Multilingual &amp; Emergency Workflow</strong>: UI and guidance support for <code>29</code> Indian languages and a <code>16</code>-category GPS Emergency Assistance system enforcing non-autonomous clinical governance (receptionists cannot triage; national helpline <code>112</code> disclaimers explicitly distinguish hospital coordination from ambulance dispatch).</li>
</ol>
<p>Unlike papers that present only internal validation splits, this study empirically stress-tests <strong>MedNexora</strong> as-deployed&mdash;quantifying ensemble vs. base-model trade-offs, uncovering synthetic template leakage in clinical triage, testing everyday out-of-distribution language robustness, and executing a 20-thread simultaneous slot-booking race test.</p>

<h2>II. Related Work</h2>
<p>Prior medical informatics literature addresses clinical text routing via Support Vector Machines [1], outpatient scheduling under stochastic service times [2], and machine learning for hospital queue waiting-time estimation [3], [5]. Gradient-boosted trees [5] capture non-linear queueing interactions (clinician tardiness, emergency interruptions, queue depth), whereas recurrent architectures such as LSTM [4] and GRU [6] model sequential drift across shifts. Most academic studies evaluate prediction models in isolation rather than auditing their behavior inside a deployed ensemble formula alongside deterministic schedule heuristics, nor do they benchmark clinical NLP classifiers on colloquial patient queries free of dataset template overlap. Our empirical evaluation bridges this gap.</p>

<h2>III. System Architecture &amp; Technology Stack</h2>
<p>MedNexora runs on a decoupled Node.js multi-portal gateway (<code>multi-portal-server.mjs</code>), FastAPI (<code>0.142.2</code>) backend (Port <code>8000</code>), and SQLAlchemy (<code>2.1.3</code>) ORM configured with PostgreSQL primary (<code>localhost:5432</code>) and automatic SQLite fallback (<code>ALLOW_SQLITE_FALLBACK = True</code>, active <code>mednexora_dev.db</code>).</p>

<table>
  <thead><tr><th>System Layer</th><th>Implementation Stack &amp; Observed Versions</th><th>Verified Footprint</th></tr></thead>
  <tbody>
    <tr><td><strong>Frontend Clients</strong></td><td>Next.js (<code>16.3.8</code>, Turbopack), React, TypeScript, Tailwind CSS</td><td><code>97</code> <code>.ts</code>/<code>.tsx</code> files (<code>frontend/</code>)</td></tr>
    <tr><td><strong>Multi-Portal Gateway</strong></td><td><code>multi-portal-server.mjs</code> HTTP + HMR WebSocket Router</td><td>4 isolated ports (<code>3000</code>&ndash;<code>3003</code>)</td></tr>
    <tr><td><strong>Backend API &amp; SSE</strong></td><td>FastAPI <code>0.142.2</code>, PyJWT (<code>HS256</code>), <code>bcrypt</code></td><td><code>77</code> <code>.py</code> files; <code>179</code> paths / <code>192</code> ops</td></tr>
    <tr><td><strong>Persistence Layer</strong></td><td>SQLAlchemy <code>2.1.3</code> (PostgreSQL configured; SQLite active fallback)</td><td><code>42</code> relational tables</td></tr>
    <tr><td><strong>AI / ML / DL</strong></td><td><code>scikit-learn 1.9.1</code>, <code>torch 2.14.1+cpu</code>, <code>pandas 3.0.6</code>, <code>gpt-4o-mini</code>, WinRT OCR</td><td><code>15</code> wait artifacts + <code>2</code> NLP pickles</td></tr>
    <tr><td><strong>Geospatial &amp; Comms</strong></td><td>OpenStreetMap Nominatim/Overpass, Twilio driver (in <code>.env</code>), Haversine</td><td>Live OSM + <code>143</code>-hospital DB fallback</td></tr>
  </tbody>
</table>

<h3>Four-Portal Functional Responsibilities</h3>
<ul>
  <li><strong>Patient Portal (<code>3000</code>)</strong>: Symptom triage, GPS/manual location resolution, OSM hospital discovery, <code>8</code>-minute slot holds, TimeTrix SSE wait tracking, NexoraLens OCR converter, chronological e-Rx view, post-consultation feedback, and <code>16</code>-category Emergency SOS (<code>112</code> warning banner).</li>
  <li><strong>Doctor Portal (<code>3001</code>, 12 Modules)</strong>: Real-time KPIs, authorized EHR timeline, appointment &amp; clinician urgent-approval queue, break/holiday/leave schedule, AI Waiting-Time Suite, Emergency Triage (<code>8</code> canonical states), e-Rx authoring with DDI/allergy alerts, clinical RAG assistant, reports, notifications, profile, and settings.</li>
  <li><strong>Admin Console (<code>3002</code>, 16 Modules)</strong>: Role-based access (<code>6</code> presets, <code>15</code> permissions), hospital &amp; doctor verification, privacy-scoped patient directory (clinical records excluded), cross-hospital appointment administration, read-only AI/ML monitoring, emergency metrics, consultation fee schedules (no payment gateway), announcements, complaints, settings, receptionist provisioning, and <code>AdminAuditLog</code>.</li>
  <li><strong>Receptionist Portal (<code>3003</code>)</strong>: Hospital-isolated counter operations (<code>REC1001</code>&ndash;<code>REC1004</code>), mobile-deduplicated patient onboarding, unified <code>ONLINE</code>/<code>OFFLINE</code>/<code>WALK_IN</code>/<code>URGENT</code> scheduling, live check-in &amp; queue tokens, emergency arrival coordination (no clinical triage authority), fee slips, and reports.</li>
</ul>

<h2>IV. Datasets &amp; Knowledge Engineering</h2>
<ol>
  <li><strong>Multi-Hospital Directory (<code>mednexora_dev.db</code>)</strong>: Contains <strong>143</strong> hospitals spanning <strong>7</strong> Indian cities (<code>Coimbatore</code>, <code>Chennai</code>, <code>Madurai</code>, <code>Bengaluru</code>, <code>Kochi</code>, <code>Nellore</code>, <code>Tirupati</code>) and <strong>4</strong> states (<code>Tamil Nadu</code>, <code>Karnataka</code>, <code>Kerala</code>, <code>Andhra Pradesh</code>), with <strong>2,634</strong> department records, <strong>15,453</strong> treatments, and <strong>38,539</strong> hospital-health-issue links (<code>HospitalHealthIssue</code>).</li>
  <li><strong>Clinical &amp; Medication Knowledge Corpora</strong>: <code>health_issues_433.csv</code> covers <strong>433</strong> conditions across <strong>22</strong> categories mapped to <strong>21</strong> hospital departments (<code>resolve_department</code>). <code>prescription_medicine_433.csv</code> covers all <strong>433</strong> issues across <strong>14</strong> medicine categories alongside <strong>9</strong> safety rules (<code>medicine_safety_guide.json</code>).</li>
  <li><strong>Chronological Outpatient Queue Dataset (<code>3,101</code> Logs)</strong>: Synthesized by <code>SyntheticQueueDataGenerator</code> across 12 specialist profiles and 21 calendar days (<code>is_synthetic = True</code>), partitioned strictly chronologically into <strong>2,170</strong> training (<code>70%</code>), <strong>465</strong> validation (<code>15%</code>), and <strong>466</strong> holdout test (<code>15%</code>, timestamps <code>2026-09-18T10:20:00</code> to <code>2026-09-21T14:00:00</code>; test wait target <code>min = 0.00</code>, <code>mean = 10.75</code>, <code>std = 13.77</code>, <code>max = 57.90</code> min).</li>
  <li><strong>Multilingual Catalog</strong>: Covers <strong>29</strong> languages (<code>indian_languages.py</code>: English, 22 Eighth Schedule languages, and 6 additional regional languages) via Markdown-preserving UI translation over unofficial public Google Translate endpoints with English fallback.</li>
</ol>

<h2>V. Methodology &amp; Formulations</h2>
<h3>A. Clinical Triage &amp; Split Construction Audit</h3>
<p><code>ClinicalIntelligenceEngine</code> pairs a <code>FeatureUnion</code> vectorizer&mdash;word <code>(1,2)</code>-grams (<code>max_features=12000</code>, English stopwords) concatenated with character <code>wb</code> <code>(3,5)</code>-grams (<code>max_features=15000</code>)&mdash;with a <code>LinearSVC(C=1.5)</code> classifier and cosine-similarity ranking boosted by <code>SYMPTOM_SYNONYMS</code> (<code>12.0</code> bonus on classifier department alignment). Critically, inspection of <code>ClinicalIntelligenceEngine.train_and_save()</code> reveals that all <strong>1,299</strong> training texts (<code>3</code> variants &times; <code>433</code> issues) and <strong>433</strong> validation texts (<code>1</code> template &times; <code>433</code> issues) are generated deterministically from the <strong>exact same <code>433</code> CSV rows</strong>:</p>
<ul>
  <li><em>Train Variant 0</em>: <code>"{{hi}}. {{hi}}. {{common_symptoms}}"</code></li>
  <li><em>Train Variant 1</em>: <code>"I have {{hi.lower()}} and {{common_symptoms[:140]}}"</code></li>
  <li><em>Train Variant 2</em>: <code>"Experiencing {{hi.lower()}} symptoms in {{category.lower()}}"</code></li>
  <li><em>Validation Template</em>: <code>"Patient facing {{hi}} with {{common_symptoms[:90]}}"</code></li>
</ul>

<h3>B. Hybrid Triad Waiting-Time Engine (<code>HybridWaitingTimeEngine</code>)</h3>
<p><code>FeatureEngineeringService</code> extracts <code>17</code> non-clinical operational features (<code>patients_ahead</code>, <code>queue_position</code>, <code>doctor_scheduled_minutes_remaining</code>, <code>doctor_delay_minutes</code>, <code>is_doctor_emergency_duty</code>, <code>is_consultation_in_progress</code>, <code>current_consultation_elapsed_minutes</code>, <code>hist_avg_consultation_duration</code>, <code>recent_3_avg_duration</code>, <code>emergency_cases_ahead</code>, <code>completed_today_count</code>, <code>cancelled_or_noshow_today_count</code>, <code>scheduled_appointment_duration</code>, <code>day_of_week</code>, <code>hour_of_day</code>, <code>minute_of_day</code>, <code>doctor_workload_ratio</code>). Three sklearn targets (<code>waiting_time</code>, <code>avg_time</code>, <code>total_time</code>) and two 2-layer PyTorch recurrent networks (<code>QueueLSTMModel</code>, <code>QueueGRUModel</code>, <code>7</code> sequence features, <code>SEQ_LENGTH = 5</code>, <code>StandardScaler</code>) are persisted as static joblibs/checkpoints.</p>
<p>For queued appointments where <code>patients_ahead &gt; 0</code>, <code>is_consultation_in_progress == 1</code>, or <code>emergency_cases_ahead &gt; 0</code>, <code>HybridWaitingTimeEngine.predict()</code> synthesizes:</p>
<div class="eq">
  <em>w&#770;</em><sub>raw</sub>(<em>a</em>) = 0.45 &middot; <em>B</em>(<em>a</em>) + 0.35 &middot; <em>M</em><sub>GBR</sub>(<em>x<sub>a</sub></em>) + 0.20 &middot; <em>D</em><sub>LSTM</sub>(<em>S<sub>a</sub></em>)
  &nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;
  <em>w&#770;</em>(<em>a</em>) = clip(<em>w&#770;</em><sub>raw</sub>(<em>a</em>), <em>w</em><sub>min</sub>, <em>w</em><sub>max</sub>)
</div>
<p>where <em>B</em>(<em>a</em>) is the deterministic <code>BaselineWaitTimeEstimator</code> sum (<code>patients_ahead * type_dur + active_remaining + emergency_cases_ahead * 25.0</code>), <em>w</em><sub>min</sub> = max(0, <code>patients_ahead</code> &middot; max(5.0, 0.45 &middot; <code>hist_avg</code>)), and <em>w</em><sub>max</sub> = max(<em>w</em><sub>min</sub> + 12.0, 1.6 &middot; <em>B</em>(<em>a</em>) + 10.0).</p>

<h2>VI. Empirical Results &amp; Audit Findings</h2>
<h3>A. Same-Split Waiting-Time Comparison (<code>n = 466</code> Chronological Test Set)</h3>
<table>
  <thead>
    <tr><th>Target</th><th>Model / Configuration</th><th class="num">Test <em>n</em></th><th class="num">MAE (min)</th><th class="num">RMSE (min)</th><th class="num">R&sup2;</th><th class="num">Within &plusmn;5m</th><th class="num">Within &plusmn;10m</th></tr>
  </thead>
  <tbody>
    <tr><td><strong>Waiting Time</strong></td><td>Schedule Baseline alone (<code>BaselineWaitTimeEstimator</code>)</td><td class="num">466</td><td class="num">11.0170</td><td class="num">14.1873</td><td class="num">-0.0610</td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
    <tr><td></td><td>Linear Regression (<code>predict_single</code> rounded)</td><td class="num">466</td><td class="num">7.3262</td><td class="num">9.3632</td><td class="num">0.5379</td><td class="num">39.7%</td><td class="num">73.2%</td></tr>
    <tr><td></td><td>Random Forest (<code>predict_single</code> rounded)</td><td class="num">466</td><td class="num">5.1356</td><td class="num">7.2994</td><td class="num">0.7191</td><td class="num">60.1%</td><td class="num"><strong>86.7%</strong></td></tr>
    <tr class="hl"><td></td><td><strong>Gradient Boosting alone (unrounded)</strong></td><td class="num">466</td><td class="num">5.0335</td><td class="num">6.8843</td><td class="num">0.7502</td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
    <tr class="hl"><td></td><td><strong>Gradient Boosting alone (<code>predict_single</code>)</strong></td><td class="num">466</td><td class="num"><strong>4.9743</strong></td><td class="num"><strong>6.8749</strong></td><td class="num"><strong>0.7509</strong></td><td class="num"><strong>62.2%</strong></td><td class="num">86.1%</td></tr>
    <tr><td></td><td>PyTorch LSTM (5-step row window)</td><td class="num">466</td><td class="num">8.5334</td><td class="num">11.6883</td><td class="num">0.2799</td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
    <tr><td></td><td>PyTorch LSTM (chronological sliding window)</td><td class="num">461</td><td class="num">8.8026</td><td class="num">11.8162</td><td class="num">0.2700</td><td class="num">42.5%</td><td class="num">68.1%</td></tr>
    <tr><td></td><td>PyTorch GRU (chronological sliding window)</td><td class="num">461</td><td class="num">8.6990</td><td class="num">11.6107</td><td class="num">0.2952</td><td class="num">43.4%</td><td class="num">65.9%</td></tr>
    <tr class="hl"><td></td><td><strong>Full Hybrid (unbounded <code>0.45B + 0.35GBR + 0.20LSTM</code>)</strong></td><td class="num">466</td><td class="num">7.6364</td><td class="num">9.7664</td><td class="num">0.4972</td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
    <tr class="hl"><td></td><td><strong>Full Hybrid (<code>HybridWaitingTimeEngine</code> w/ bounds)</strong></td><td class="num">466</td><td class="num"><strong>7.6408</strong></td><td class="num"><strong>9.7681</strong></td><td class="num"><strong>0.4970</strong></td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
    <tr><td><strong>Avg Consult</strong></td><td><strong>Linear Regression</strong></td><td class="num">466</td><td class="num"><strong>3.3205</strong></td><td class="num"><strong>4.2051</strong></td><td class="num"><strong>0.7137</strong></td><td class="num"><strong>78.8%</strong></td><td class="num"><strong>98.3%</strong></td></tr>
    <tr><td></td><td>Random Forest</td><td class="num">466</td><td class="num">3.4667</td><td class="num">4.4214</td><td class="num">0.6835</td><td class="num">74.5%</td><td class="num">97.2%</td></tr>
    <tr><td></td><td>Gradient Boosting</td><td class="num">466</td><td class="num">3.4233</td><td class="num">4.3775</td><td class="num">0.6898</td><td class="num">75.5%</td><td class="num">97.6%</td></tr>
    <tr><td><strong>Total Visit</strong></td><td>Linear Regression</td><td class="num">466</td><td class="num">8.0768</td><td class="num">9.9181</td><td class="num">0.6017</td><td class="num">33.0%</td><td class="num">68.5%</td></tr>
    <tr><td></td><td>Random Forest</td><td class="num">466</td><td class="num">5.6564</td><td class="num">7.7690</td><td class="num">0.7556</td><td class="num">57.9%</td><td class="num">83.3%</td></tr>
    <tr><td></td><td><strong>Gradient Boosting</strong></td><td class="num">466</td><td class="num"><strong>5.1520</strong></td><td class="num"><strong>6.9582</strong></td><td class="num"><strong>0.8040</strong></td><td class="num"><strong>61.8%</strong></td><td class="num"><strong>86.7%</strong></td></tr>
  </tbody>
</table>

<div class="callout info">
  <strong>Key Empirical Finding:</strong> The deterministic <strong>Schedule Baseline</strong> fails to explain queue variance (<code>R&sup2; = -0.0610</code>, <code>MAE = 11.0170</code> min) because it omits nonlinear doctor tardiness and consultation duration drift. The deployed <strong>Full Hybrid Ensemble</strong> reduces MAE by <strong>30.6%</strong> over the Schedule Baseline (<code>11.0170 &rarr; 7.6408</code> min, <code>R&sup2; = 0.4970</code>), yet underperforms standalone <strong>Gradient Boosting</strong> (<code>MAE = 4.9743</code> min, <code>R&sup2; = 0.7509</code>) because assigning 45% fixed weight to the linear baseline and 20% to LSTM (<code>R&sup2; = 0.2799</code>) dilutes tree precision in exchange for monotonic queue-length anchoring.
</div>

<h3>Age Subgroup Performance (<code>GradientBoostingRegressor</code>, <code>n = 466</code>)</h3>
<table>
  <thead><tr><th>Age Subgroup</th><th class="num"><em>n</em></th><th class="num">Wait MAE (Mean)</th><th class="num">Consult MAE (Mean)</th><th class="num">Total Stay MAE (Mean)</th></tr></thead>
  <tbody>
    <tr><td>Pediatric (&lt;18)</td><td class="num">40</td><td class="num">3.84 (6.3) min</td><td class="num">2.98 (20.2) min</td><td class="num">3.39 (34.5) min</td></tr>
    <tr><td>Young Adult (18&ndash;35)</td><td class="num">132</td><td class="num">4.03 (8.7) min</td><td class="num">3.43 (17.8) min</td><td class="num">5.01 (34.0) min</td></tr>
    <tr><td>Adult (36&ndash;59)</td><td class="num">198</td><td class="num">5.60 (11.8) min</td><td class="num">3.44 (19.9) min</td><td class="num">5.78 (39.1) min</td></tr>
    <tr><td>Senior (&ge;60)</td><td class="num">96</td><td class="num">5.47 (13.2) min</td><td class="num">3.57 (21.0) min</td><td class="num">4.79 (41.4) min</td></tr>
  </tbody>
</table>

<h3>B. Clinical Split Duplicate Audit (<code>1,299</code> Train vs. <code>433</code> Validation)</h3>
<p>Although exact string duplicates (<code>0/433</code>) and normalized exact duplicates (<code>0/433</code>) are zero between <code>train_X</code> and <code>eval_X</code>, similarity auditing confirms severe template overlap: <strong>433 / 433 (100.0%)</strong> validation items share the exact CSV Health Issue title AND the exact <strong>90-character <code>common_symptoms[:90]</code> prefix verbatim</strong> inside training; <strong>239 / 433 (55.2%)</strong> reach <code>SequenceMatcher &ge; 0.80</code> (<code>69/433 &ge; 0.85</code>; <code>17/433 &ge; 0.90</code>; mean max = <code>0.8090</code>, mean max Jaccard = <code>0.6616</code>). Consequently, the cached <strong>100.0%</strong> specialty accuracy (<code>99.54%</code> Top-1 recall, <code>100.0%</code> Top-3 recall) measures template memorization rather than colloquial generalization. Parallel internal metrics for <code>DigitalPrescriptionEngine</code> (<code>433</code> issues, <code>14</code> categories) similarly reflect same-corpus evaluation (<code>100.0%</code> category accuracy, <code>96.54%</code> Top-1 recall, <code>99.31%</code> Top-3 recall).</p>

<h3>C. Unseen Everyday Patient-Language Query Evaluation (<code>n = 100</code>)</h3>
<p>Evaluated across <strong>100</strong> original colloquial queries covering all <strong>21</strong> departments with <strong>0</strong> verbatim 6-gram overlaps with <code>health_issues_433.csv</code>: Final Hybrid <code>ClinicalIntelligenceEngine.analyze()</code> achieved <strong>30 / 100 (30.00%)</strong> strict accuracy (<code>70</code> mismatches), pure <code>LinearSVC</code> achieved <strong>31 / 100 (31.00%)</strong>, and clinically plausible alias routing achieved <strong>32 / 100 (32.00%)</strong>. Keyword collisions driven by CSV boilerplate caused recurring misclassifications (e.g., <code>"night" &rarr; Leg cramps at night</code>; <code>"heavy" &rarr; Heavy menstrual bleeding</code>; <code>fever &rarr; General Medicine</code>).</p>

<h3>D. PostgreSQL Reachability &amp; 20-Thread Concurrent Booking Race Test</h3>
<p>Direct TCP and <code>psycopg2</code> connections to <code>postgresql://postgres:postgres@localhost:5432/mednexora_db</code> failed (<code>Connection refused 10061</code>), proving PostgreSQL is absent locally and MedNexora runs on its SQLite fallback. Under a 20-thread barrier stress test on an isolated SQLite clone (<code>capacity = 1</code>): <code>UnifiedAppointmentEngine.book_appointment</code> permitted <strong>7 / 20</strong> duplicate bookings (<code>booked_count = 1</code>, <code>13</code> HTTP <code>409</code>) and <code>AppointmentScheduler.confirm_booking</code> permitted <strong>14 / 20</strong> duplicate bookings because SQLite ignores <code>SELECT ... FOR UPDATE</code>.</p>

<h3>E. Implementation Maturity Audit</h3>
<table>
  <thead><tr><th>Subsystem / Feature</th><th>Status</th><th>Verified Empirical Evidence</th></tr></thead>
  <tbody>
    <tr><td>4-Portal Proxy, JWT/bcrypt Auth, RBAC, 42-Table Schema</td><td><span class="badge badge-good">Works</span></td><td>Live across Ports <code>3000</code>&ndash;<code>3003</code>, <code>:8000</code>, <code>179</code> OpenAPI paths</td></tr>
    <tr><td>143 Hospitals &amp; 433-Issue Clinical/Rx Datasets</td><td><span class="badge badge-good">Works</span></td><td>DB verified: <code>2,634</code> depts, <code>15,453</code> treatments, <code>38,539</code> HHI</td></tr>
    <tr><td>Sequential Appointment, e-Rx, Admin &amp; Emergency Flows</td><td><span class="badge badge-good">Works</span></td><td>End-to-end state machines &amp; role restrictions verified</td></tr>
    <tr><td>Concurrent Double-Booking Prevention (20 threads)</td><td><span class="badge badge-mid">Partly Works</span></td><td>PG refused (<code>10061</code>); SQLite allows <code>7/20</code> &amp; <code>14/20</code> races</td></tr>
    <tr><td>Waiting-Time Prediction (<code>HybridWaitingTimeEngine</code>)</td><td><span class="badge badge-mid">Partly Works</span></td><td>Synthetic training; Hybrid <code>7.64m</code> MAE trails GBR <code>4.97m</code></td></tr>
    <tr><td>Clinical Triage (<code>ClinicalIntelligenceEngine</code>)</td><td><span class="badge badge-mid">Partly Works</span></td><td><code>100.0%</code> leaked template val vs <code>30.00%</code> on <code>100</code> colloquial queries</td></tr>
    <tr><td>SMS OTP (<code>OtpService</code>)</td><td><span class="badge badge-mid">Partly Works</span></td><td><code>SMS_PROVIDER=twilio</code> + creds in <code>.env</code>; live SMS unverified</td></tr>
    <tr><td>OpenAI GPT-4o-mini Copilot &amp; NexoraLens OCR</td><td><span class="badge badge-mid">Partly Works</span></td><td>Key set in <code>.env</code>; falls back to rule-based RAG &amp; WinRT OCR</td></tr>
    <tr><td>29-Language Translation &amp; Location Discovery</td><td><span class="badge badge-mid">Partly Works</span></td><td>No Google Maps key; relies on OSM &amp; public Google Translate</td></tr>
    <tr><td>Feedback Sentiment Analysis (<code>FeedbackSentimentService</code>)</td><td><span class="badge badge-mid">Partly Works</span></td><td>Lexicon-weighted heuristic scorer rather than trained ML</td></tr>
    <tr><td>Online Payment Gateway / Billing Checkout</td><td><span class="badge badge-bad">Mock</span></td><td><code>"payment_gateway_integrated": False</code>; fee schedules only</td></tr>
    <tr><td>Live 112 Ambulance CAD Dispatch</td><td><span class="badge badge-bad">Mock</span></td><td>Advisory <code>112</code> banner; in-app hospital coordination only</td></tr>
  </tbody>
</table>

<h2>VII. Limitations &amp; Concrete Engineering Priorities</h2>
<ol>
  <li><strong>Retrain Clinical Triage Without Template Leakage</strong>: Replace CSV cloning with patient-authored paraphrases split strictly by disjoint <code>issue_no</code> groups, or adopt medical embeddings / LLM structured routing.</li>
  <li><strong>Atomic Conditional Slot Updates &amp; Hybrid Weight Rebalancing</strong>: Use atomic <code>UPDATE appointment_slots SET booked_count = booked_count + 1 WHERE id = :id AND booked_count &lt; capacity</code> + PostgreSQL in production, and rebalance ensemble weights toward GBR (<code>4.97</code> min MAE).</li>
  <li><strong>Real Hospital Operational Calibration</strong>: Retrain waiting-time models on de-identified real timestamps logged in <code>waiting_time_actuals</code> instead of <code>3,101</code> synthetic rows.</li>
</ol>

<h2>VIII. Conclusion</h2>
<p><strong>MedNexora</strong> demonstrates a complete four-portal outpatient ecosystem integrating hospital discovery across <code>143</code> facilities, unified appointment pipelines, <code>29</code>-language UI support, digital prescriptions, emergency coordination, and machine-learning waiting-time forecasting within a single <code>42</code>-table relational backend. Equally important, our unvarnished empirical audit exposes critical gaps hidden by standard prototype reporting: a <code>30.6%</code> MAE gain by the Hybrid Wait Engine over a <code>11.02</code> min schedule baseline (<code>7.64</code> min vs. <code>11.02</code> min) nonetheless trails standalone Gradient Boosting (<code>4.97</code> min MAE, <code>R&sup2; = 0.7509</code>); internal <code>100.0%</code> clinical validation suffers from <code>100.0%</code> source-issue and <code>90</code>-character prefix overlap and drops to <code>30.00%</code> (<code>30/100</code>) on genuine everyday patient queries; and SQLite development fallback fails under <code>20</code>-thread slot contention (<code>7/20</code> and <code>14/20</code> duplicate bookings). Addressing these three measurable gaps&mdash;disjoint paraphrased triage training, atomic slot decrements, and real-world queue calibration&mdash;defines a clear, evidence-based roadmap from working multi-portal prototype to clinical production readiness.</p>

<h2>References</h2>
<ol>
  <li>T. Joachims, &ldquo;Text categorization with Support Vector Machines: Learning with many relevant features,&rdquo; in <em>Proc. ECML</em>, pp. 137&ndash;142, 1998.</li>
  <li>T. Cayirli and E. Veral, &ldquo;Outpatient scheduling in health care: A review of literature,&rdquo; <em>Production and Operations Management</em>, vol. 12, no. 4, pp. 519&ndash;549, 2003.</li>
  <li>C. Curtis, C. Liu, T. J. Bollerman, and O. S. Pianykh, &ldquo;Machine learning for predicting patient wait times and appointment delays,&rdquo; <em>J. American College of Radiology</em>, vol. 15, no. 9, pp. 1310&ndash;1316, 2018.</li>
  <li>S. Hochreiter and J. Schmidhuber, &ldquo;Long short-term memory,&rdquo; <em>Neural Computation</em>, vol. 9, no. 8, pp. 1735&ndash;1780, 1997.</li>
  <li>J. H. Friedman, &ldquo;Greedy function approximation: A gradient boosting machine,&rdquo; <em>Annals of Statistics</em>, vol. 29, no. 5, pp. 1189&ndash;1232, 2001.</li>
  <li>K. Cho et al., &ldquo;Learning phrase representations using RNN encoder&ndash;decoder for statistical machine translation,&rdquo; in <em>Proc. EMNLP</em>, 2014.</li>
  <li>MedNexora Empirical Evaluation Logs (<code>2026-12-25</code>): <code>evaluation_outputs/eval_1_2_raw.txt</code>, <code>eval_3_raw.txt</code>, <code>eval_3_100_queries.json</code>, <code>eval_4_pg_conn.txt</code>, <code>eval_4_5_raw.txt</code>, <code>eval_5_feature_audit.txt</code>, and <code>paper_stats_raw.txt</code>.</li>
</ol>

<!-- APPENDICES WITH ALL RAW DATA -->
<div class="page-break"></div>
<h2>Appendix A &mdash; Raw 466-Row Waiting-Time Comparison &amp; Residual Sample</h2>
<table>
  <thead><tr><th>Model Configuration (n = 466 Chronological Holdout)</th><th class="num">MAE</th><th class="num">RMSE</th><th class="num">R&sup2;</th></tr></thead>
  <tbody>
    {wait_table_html}
  </tbody>
</table>
<h3>First 10 Test Rows Predictions (Observed Raw Trace)</h3>
<pre>{esc(chr(10).join(first10_rows))}</pre>

<h2>Appendix B &mdash; Clinical Engine Split Construction, 10+10 Samples &amp; Overlap Stats</h2>
<h3>10 Verbatim Training Examples (<code>train_X[:10]</code> from 1,299)</h3>
<ol>{train10_html}</ol>
<h3>10 Verbatim Validation Examples (<code>eval_X[:10]</code> from 433)</h3>
<ol>{val10_html}</ol>
<h3>Duplicate &amp; Near-Duplicate Statistics</h3>
<ul>{dup_html}</ul>

<div class="page-break"></div>
<h2>Appendix C &mdash; Complete 100 Everyday Colloquial Patient Queries</h2>
<h3>Per-Department Accuracy Breakdown (21 Departments, 100 Queries)</h3>
<table>
  <thead><tr><th>Expected Clinical Department</th><th class="num">Correct</th><th class="num">Total</th><th class="num">Strict Accuracy</th></tr></thead>
  <tbody>{dept_rows_html}</tbody>
</table>

<h3>All 70 Wrong Answers (Strict Primary Department Mismatch)</h3>
<table>
  <thead>
    <tr><th class="num">ID</th><th>Everyday Patient Query</th><th>Expected</th><th>Hybrid Pred</th><th>LinearSVC</th><th>Matched Condition</th></tr>
  </thead>
  <tbody>{wrong_rows_html}</tbody>
</table>

<h3>All 30 Correctly Classified Queries</h3>
<table>
  <thead>
    <tr><th class="num">ID</th><th>Everyday Patient Query</th><th>Matched Department</th><th>LinearSVC</th><th>Matched Condition</th></tr>
  </thead>
  <tbody>{correct_rows_html}</tbody>
</table>

<div class="page-break"></div>
<h2>Appendix D &mdash; PostgreSQL Reachability &amp; 20-Thread SQLite Race Traces</h2>
<div class="callout danger">
  <strong>Host PostgreSQL Check Error (<code>eval_4_pg_conn.txt</code>):</strong>
  <pre style="margin-bottom:0">{esc(eval_4_pg.strip())}</pre>
</div>
<h3>20-Thread Concurrency Traces (Isolated SQLite DB, <code>capacity = 1</code>)</h3>
<pre>{esc(chr(10).join(test_a_lines))}</pre>
<pre>{esc(chr(10).join(test_b_lines))}</pre>

<h2>Appendix E &mdash; Environment Flags &amp; Detailed Feature Audit</h2>
<pre>{esc(eval_5_txt.strip())}</pre>

</body>
</html>
"""


def main():
    out_html = EVAL_DIR / "MedNexora_Full_Paper_And_Audit.html"
    out_html.write_text(build_html(), encoding="utf-8")
    print(f"Wrote HTML report: {out_html} ({out_html.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
