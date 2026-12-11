"""
The OA/OL classification exists twice: in the migration job (reference) and in the backend
image (the migration folder is not part of the backend image). Both must stay identical.
"""
import importlib.util
from pathlib import Path

from quickfs_dj.excel_export import classification as backend

MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "migrations" / "quickfs_database" / "migrate_op_assets_and_liabilities.py"
)


def _load_migration_module():
    spec = importlib.util.spec_from_file_location("migrate_op_assets_and_liabilities", MIGRATION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # safe: the DB update only runs under __main__
    return module


def test_classification_constants_match():
    migration = _load_migration_module()
    assert migration.FINANCIAL_CASH_SHARE == backend.FINANCIAL_CASH_SHARE == 0.7
    assert migration.FINANCIAL_ASSET_FIELDS == backend.FINANCIAL_ASSET_FIELDS
    assert migration.FINANCIAL_LIABILITY_FIELDS == backend.FINANCIAL_LIABILITY_FIELDS
