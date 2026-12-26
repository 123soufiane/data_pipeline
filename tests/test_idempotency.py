import csv
import sqlite3
from pathlib import Path

from dw_pipeline.generate_data import generate_synthetic_files
from dw_pipeline.ingest import init_schema, run_products_batch


def test_products_pipeline_updates_rejects_and_skips_duplicate(tmp_path: Path) -> None:
    conn = sqlite3.connect(tmp_path / "warehouse.db")
    conn.row_factory = sqlite3.Row
    schema_sql_path = Path(__file__).resolve().parents[1] / "sql" / "001_schema.sql"
    files = generate_synthetic_files(tmp_path / "raw")
    rejected_dir = tmp_path / "rejected"
    try:
        init_schema(conn, schema_sql_path)

        baseline = run_products_batch(
            conn, files["products_base"], "b_base", rejected_dir
        )
        delta = run_products_batch(
            conn, files["products_delta_01"], "b_delta_01", rejected_dir
        )
        rejected_file = Path(delta["rejected_file"])
        with rejected_file.open(newline="", encoding="utf-8") as file:
            rejected_rows = list(csv.DictReader(file))
        assert len(rejected_rows) == 3
        assert {row["reject_reason"] for row in rejected_rows} == {
            "invalid_unit_price",
            "invalid_stock_qty",
            "duplicate_sku_in_batch",
        }
        assert {row["name"] for row in rejected_rows} == {
            "Broken Price Item",
            "Negative Stock Item",
            "Duplicate SKU Item",
        }
        rejected_file.unlink()

        duplicate = run_products_batch(
            conn, files["products_delta_02_dup"], "b_delta_02_dup", rejected_dir
        )

        assert baseline["rows_accepted"] == 3
        assert baseline["rows_rejected"] == 0
        assert delta["rows_accepted"] == 2
        assert delta["rows_rejected"] == 3
        assert duplicate["status"] == "skipped_duplicate_file"
        assert Path(duplicate["rejected_file"]).exists()
        assert conn.execute("SELECT COUNT(*) FROM products;").fetchone()[0] == 4
        assert conn.execute(
            "SELECT name FROM products WHERE product_id = 101;"
        ).fetchone()["name"] == "USB-C Hub Pro"
        assert conn.execute(
            "SELECT COUNT(*) FROM rejected_records WHERE batch_id = 'b_delta_01';"
        ).fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM etl_batches;").fetchone()[0] == 2
    finally:
        conn.close()