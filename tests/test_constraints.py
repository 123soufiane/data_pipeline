import sqlite3
from pathlib import Path

from dw_pipeline.ingest import init_schema


def test_init_schema_creates_tables_and_indexes(tmp_path: Path) -> None:
    conn = sqlite3.connect(tmp_path / "warehouse.db")
    conn.row_factory = sqlite3.Row
    schema_sql_path = Path(__file__).resolve().parents[1] / "sql" / "001_schema.sql"
    try:
        init_schema(conn, schema_sql_path)

        objects = {
            (row["type"], row["name"])
            for row in conn.execute(
                "SELECT type, name FROM sqlite_master WHERE type IN ('table', 'index');"
            )
        }
        assert ("table", "products") in objects
        assert ("table", "etl_batches") in objects
        assert ("index", "idx_products_sku") in objects
        assert ("index", "idx_rejected_batch") in objects
    finally:
        conn.close()