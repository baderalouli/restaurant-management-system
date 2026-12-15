"""Milestone 7 (partial): DB migration script, tested SQLite -> SQLite.

The PostgreSQL target path uses the same SQLAlchemy copy + sequence reset
but was not executed here (no PostgreSQL in this environment).
"""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "migrate_db", ROOT / "scripts" / "migrate_db.py")
migrate_db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate_db)


def test_migrate_sqlite_to_sqlite_with_reconciliation(client, tmp_path):
    source_url = os.environ["DATABASE_URL"]
    target = tmp_path / "target.db"
    result = migrate_db.migrate(source_url, f"sqlite:///{target}",
                                log=lambda *a: None)
    assert result["copied"]["users"] >= 7
    assert result["copied"]["products"] >= 9
    assert "orders.total" in result["sums"]
    # Non-empty target is refused without --force.
    with pytest.raises(SystemExit):
        migrate_db.migrate(source_url, f"sqlite:///{target}",
                           log=lambda *a: None)
    # --force truncates and re-copies cleanly.
    again = migrate_db.migrate(source_url, f"sqlite:///{target}",
                               force=True, log=lambda *a: None)
    assert again["copied"] == result["copied"]
