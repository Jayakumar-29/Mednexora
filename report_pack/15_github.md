# 15 – Git Repository Summary (`MedNexora`)

*Inspected directly via git CLI after Part B Freeze (`part_b_freeze_commit.txt`)*

- **Repository URL**: Local git repository only (`git remote -v` returned empty; no remote origin configured).
- **Visibility**: Private local workspace (`c:\Users\JAYA KUMAR\OneDrive\Projects\Mednexora`).
- **Active Branch**: `master`
- **Latest Frozen Commit (Part B)**: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`, `"chore: freeze MedNexora model, red-flag rules, atomic slot engine, and Part A fixes (Part B)"`)
- **Baseline Pre-Part-A Commit**: `bff5e87` (`"chore: baseline before atomic booking, GBR wait predictor, multilingual triage, and emergency screening"`)
- **README Status**: Present at root (`README.md`, `306` lines) — documents initial Patient/Doctor/Admin architecture; predates newer Receptionist Portal & atomic slot modules (`01_overview.md`–`14_limitations.md` provide current documentation).
- **LICENSE File**: Not present (`Test-Path LICENSE -> False`; proprietary/unlicensed academic repository).

## Author Commit Counts (`git shortlog -sn --all`)

| Commits | Author | Commit SHA(s) |
|---|---|---|
| `1` | `Jayakumar-29` | `aa8755f` (2026-12-25) |
| `1` | `MedNexora Developer` | `bff5e87` (2026-12-25) |

## Repository Folder Structure

```text
Mednexora/
├── .gitignore                  # Ignores .venv, .env, .env.local, node_modules, .next, *.db
├── README.md                   # Foundation README
├── multi-portal-server.mjs     # Node.js reverse proxy for ports 3001/3002/3003 -> 3000
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI entry point (179 OpenAPI paths)
│   │   ├── api/                # 13 REST routers across 4 portals & AI/location
│   │   ├── ai/                 # Clinical MiniLM engine, 433 Rx engine, GBR wait models, atomic slot allocator
│   │   ├── core/               # Settings config, RBAC permissions, bcrypt/JWT security
│   │   ├── data/               # 433 health issues & medicine CSV catalogs + 30-row references
│   │   ├── database/           # SQLAlchemy session (Postgres + SQLite fallback), 143-hospital seed, init_db
│   │   ├── llm/                # Structured intent & safety helpers
│   │   ├── models/             # 42-table ORM definitions across 8 files
│   │   ├── schemas/            # Pydantic v2 validation schemas
│   │   └── services/           # Business logic, 29 languages, OSM/Google Places, WinRT OCR, feedback
│   └── tests/                  # 4 unittest suites (34 test cases total)
├── frontend/
│   ├── app/                    # 17 Next.js App Router pages (/patient, /doctor, /admin, /receptionist, /emergency)
│   ├── components/             # UI cards, maps, feedback, NexoraLens, TimeTrix widgets
│   ├── lib/                    # Auth helpers, 29-language registry & UI glossary
│   ├── services/api.ts         # Typed REST client
│   └── types/index.ts          # TypeScript interfaces
├── evaluation_outputs/         # Before/after benchmark scripts & raw logs
└── report_pack/                # Part 0, Part C (01..15.md), raw_logs/, and screenshots/
```
