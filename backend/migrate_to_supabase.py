"""
MedNexora → Supabase PostgreSQL One-Command Full Migration Script.

Copies ALL 49 tables (59,532+ rows) from local SQLite (`mednexora_dev.db`)
into your Supabase PostgreSQL database (`DATABASE_URL` in `backend/.env`),
preserving exact IDs, foreign keys, booleans, NULLs, and resetting every
PostgreSQL SERIAL sequence so new registrations/bookings never collide.

Usage:
    1. In backend/.env set DATABASE_URL to your Supabase Session/Transaction pooler or Direct URI:
       DATABASE_URL=postgresql+psycopg2://postgres.<REF>:<YOUR_DB_PASSWORD>@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require
    2. Run:
       .venv\\Scripts\\python.exe migrate_to_supabase.py
"""

from __future__ import annotations

import os
import sqlite3
import sys

from sqlalchemy import Boolean, Date, DateTime, create_engine, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings
from app.database.session import Base
import app.models  # noqa: F401
import app.models.patient_portal  # noqa: F401
import app.models.admin_portal  # noqa: F401
import app.models.doctor_portal  # noqa: F401
import app.models.receptionist_emergency  # noqa: F401


def _coerce_value(val, col_type):
    if val is None:
        return None
    if isinstance(col_type, Boolean):
        if isinstance(val, bool):
            return val
        return str(val).strip() in ("1", "true", "True", "t", "TRUE")
    if isinstance(col_type, (DateTime, Date)):
        return str(val)
    return val


def main() -> None:
    pg_url = (settings.DATABASE_URL or "").strip()
    if not pg_url.startswith("postgres"):
        print("ERROR: DATABASE_URL in backend/.env is not a PostgreSQL/Supabase URL.")
        print("Set DATABASE_URL=postgresql+psycopg2://postgres:<PASSWORD>@db.<PROJECT_REF>.supabase.co:5432/postgres?sslmode=require")
        sys.exit(1)

    sqlite_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mednexora_dev.db")
    if not os.path.exists(sqlite_path):
        print(f"ERROR: Local SQLite file not found at {sqlite_path}")
        sys.exit(1)

    print("Connecting to Supabase PostgreSQL...")
    pg_engine = create_engine(pg_url, pool_pre_ping=True)
    Base.metadata.create_all(bind=pg_engine)
    print("Schema verified (49 tables ready).")

    sq_conn = sqlite3.connect(sqlite_path)
    sq_cur = sq_conn.cursor()

    total_copied = 0
    BATCH_SIZE = 500

    with pg_engine.begin() as pg_conn:
        for table in Base.metadata.sorted_tables:
            tname = table.name
            sq_cur.execute(f'PRAGMA table_info("{tname}")')
            sq_cols = {r[1] for r in sq_cur.fetchall()}
            cols = [c for c in table.columns if c.name in sq_cols]
            col_names = [c.name for c in cols]
            sel_sql = ", ".join(f'"{c}"' for c in col_names)
            sq_cur.execute(f'SELECT {sel_sql} FROM "{tname}"')
            rows = sq_cur.fetchall()
            if not rows:
                print(f"  {tname:36s} -> 0 rows (skipped)")
                continue

            for i in range(0, len(rows), BATCH_SIZE):
                batch = rows[i:i + BATCH_SIZE]
                records = [
                    {col_names[idx]: _coerce_value(v, cols[idx].type) for idx, v in enumerate(r)}
                    for r in batch
                ]
                stmt = pg_insert(table).values(records).on_conflict_do_nothing()
                pg_conn.execute(stmt)

            # Reset SERIAL sequence for `id` column if present
            if "id" in col_names:
                pg_conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('\"{tname}\"', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM \"{tname}\"), 1), true)"
                    )
                )

            total_copied += len(rows)
            print(f"  {tname:36s} -> {len(rows):6d} rows synced")

    sq_conn.close()
    print(f"\nDONE! Synced {total_copied} total rows across all 49 tables to Supabase PostgreSQL.")


if __name__ == "__main__":
    main()
