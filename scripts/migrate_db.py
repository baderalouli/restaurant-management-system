#!/usr/bin/env python3
"""Copy all RMS data from one database to another (SQLite -> PostgreSQL).

Usage (from apps/backend, so `app` is importable):
    python ../../scripts/migrate_db.py \
        --source sqlite:///./rms.db \
        --target postgresql+psycopg://rms_user:***@localhost:5432/rms

Safety rules:
- Refuses a non-empty target unless --force (which truncates first).
- Copies tables in FK dependency order, in one transaction per table.
- Reconciles afterwards: row count per table + Decimal sums of
  orders.total and payments.amount must match exactly, else exit 1.
- Resets PostgreSQL identity sequences to MAX(id) after the copy.
- Take a verified backup of the source first (Milestone 6) and stop the
  API during the migration so nothing writes concurrently.
"""
import argparse
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "backend"))

from sqlalchemy import create_engine, func, inspect, select, text  # noqa: E402

from app.database.base import Base  # noqa: E402
import app.models  # noqa: E402,F401


def _counts(engine):
    insp = inspect(engine)
    counts = {}
    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name in insp.get_table_names():
                counts[table.name] = conn.execute(
                    select(func.count()).select_from(table)).scalar()
    return counts


def _money_sums(engine):
    sums = {}
    with engine.connect() as conn:
        for table_name, column in (("orders", "total"),
                                   ("payments", "amount")):
            table = Base.metadata.tables[table_name]
            value = conn.execute(
                select(func.coalesce(func.sum(table.c[column]), 0))).scalar()
            sums[f"{table_name}.{column}"] = Decimal(str(value))
    return sums


def migrate(source_url, target_url, force=False, log=print):
    source = create_engine(source_url)
    target = create_engine(target_url)
    Base.metadata.create_all(bind=target)

    existing = {k: v for k, v in _counts(target).items() if v}
    if existing and not force:
        raise SystemExit(
            f"Target is not empty ({existing}); refusing without --force")
    tables = [t for t in Base.metadata.sorted_tables
              if t.name != "alembic_version"]
    with target.begin() as conn:
        if force:
            for table in reversed(tables):
                conn.execute(table.delete())
    copied = {}
    with source.connect() as src:
        for table in tables:
            rows = [dict(r) for r in src.execute(select(table)).mappings()]
            if rows:
                with target.begin() as conn:
                    conn.execute(table.insert(), rows)
            copied[table.name] = len(rows)
            log(f"{table.name}: {len(rows)} rows")

    if target.dialect.name == "postgresql":
        with target.begin() as conn:
            for table in tables:
                if "id" in table.c:
                    conn.execute(text(
                        "SELECT setval(pg_get_serial_sequence(:t, 'id'), "
                        "COALESCE((SELECT MAX(id) FROM " + table.name +
                        "), 1))"), {"t": table.name})

    source_counts, target_counts = _counts(source), _counts(target)
    mismatches = {t: (source_counts.get(t), target_counts.get(t))
                  for t in copied
                  if source_counts.get(t) != target_counts.get(t)}
    source_sums, target_sums = _money_sums(source), _money_sums(target)
    if mismatches or source_sums != target_sums:
        raise SystemExit(
            f"RECONCILIATION FAILED counts={mismatches} "
            f"sums source={source_sums} target={target_sums}")
    log(f"Reconciliation OK: {sum(copied.values())} rows, sums {target_sums}")
    return {"copied": copied, "sums": {k: str(v) for k, v in target_sums.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--force", action="store_true",
                        help="truncate a non-empty target first")
    args = parser.parse_args()
    migrate(args.source, args.target, force=args.force)


if __name__ == "__main__":
    main()
