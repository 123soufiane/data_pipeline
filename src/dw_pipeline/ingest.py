from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
import pandas as pd

from dw_pipeline.db import db_transaction
from dw_pipeline.quality import validate_products_df


def _write_rejected_file(
    rejected_df: pd.DataFrame,
    batch_id: str,
    rejected_dir: Path,
    source_name: str,
    digest: str,
) -> Path:
    rejected_dir.mkdir(parents=True, exist_ok=True)
    output_path = rejected_dir / f"{Path(source_name).stem}_{digest[:12]}_rejected.csv"
    rows = [
        {
            "batch_id": batch_id,
            **json.loads(row["raw_json"]),
            "reject_reason": row["reject_reason"],
        }
        for row in rejected_df.to_dict(orient="records")
    ]
    pd.DataFrame(rows).to_csv(output_path, index=False)
    return output_path


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def init_schema(conn: sqlite3.Connection, schema_sql_path: Path) -> None:
    sql_text = schema_sql_path.read_text(encoding="utf-8")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.executescript(f"BEGIN IMMEDIATE;\n{sql_text}\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise


def run_products_batch(
    conn: sqlite3.Connection,
    csv_path: Path,
    batch_id: str,
    rejected_dir: Path | None = None,
) -> dict[str, object]:
    """Idempotent batch ingestion for products CSV files."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Input CSV not found: {csv_path}")

    digest = compute_sha256(csv_path)
    existing = conn.execute(
        "SELECT batch_id, source_name, status FROM etl_batches WHERE file_sha256 = ?;",
        (digest,),
    ).fetchone()
    if existing:
        result: dict[str, object] = {
            "status": "skipped_duplicate_file",
            "existing_batch_id": existing["batch_id"],
            "existing_status": existing["status"],
            "rejected_file": None,
        }
        if rejected_dir is not None:
            rejected_rows = conn.execute(
                """
                SELECT reject_reason, raw_json
                FROM rejected_records
                WHERE batch_id = ?
                ORDER BY reject_id;
                """,
                (existing["batch_id"],),
            ).fetchall()
            if rejected_rows:
                rejected_df = pd.DataFrame([dict(row) for row in rejected_rows])
                output_path = _write_rejected_file(
                    rejected_df,
                    existing["batch_id"],
                    rejected_dir,
                    existing["source_name"],
                    digest,
                )
                result["rejected_file"] = str(output_path)
        return result

    df = pd.read_csv(csv_path)
    rows_total = len(df)

    with db_transaction(conn):
        conn.execute(
            """
            INSERT INTO etl_batches (
                batch_id, source_name, file_sha256,
                rows_total, rows_accepted, rows_rejected, status
            ) VALUES (?, ?, ?, ?, 0, 0, 'running');
            """,
            (batch_id, csv_path.name, digest, rows_total),
        )

    try:
        valid_df, rejected_df = validate_products_df(df)

        with db_transaction(conn):
            if not rejected_df.empty:
                rejected_payload = [
                    (
                        batch_id,
                        r["source_table"],
                        r["record_key"],
                        r["reject_reason"],
                        r["raw_json"],
                    )
                    for _, r in rejected_df.iterrows()
                ]
                conn.executemany(
                    """
                    INSERT INTO rejected_records (
                        batch_id, source_table, record_key, reject_reason, raw_json
                    ) VALUES (?, ?, ?, ?, ?);
                    """,
                    rejected_payload,
                )

            conn.execute("DROP TABLE IF EXISTS temp.stg_products;")
            conn.execute(
                """
                CREATE TEMP TABLE stg_products (
                    product_id INTEGER PRIMARY KEY,
                    sku        TEXT NOT NULL,
                    name       TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    stock_qty  INTEGER NOT NULL
                );
                """
            )

            if not valid_df.empty:
                conn.executemany(
                    """
                    INSERT INTO stg_products (product_id, sku, name, unit_price, stock_qty)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    valid_df.itertuples(index=False, name=None),
                )

                conn.execute(
                    """
                    INSERT INTO products (product_id, sku, name, unit_price, stock_qty)
                    SELECT product_id, sku, name, unit_price, stock_qty
                    FROM stg_products
                    WHERE true
                    ON CONFLICT(product_id) DO UPDATE SET
                        sku        = excluded.sku,
                        name       = excluded.name,
                        unit_price = excluded.unit_price,
                        stock_qty  = excluded.stock_qty;
                    """
                )

            conn.execute(
                """
                UPDATE etl_batches
                SET rows_accepted = ?,
                    rows_rejected = ?,
                    status = 'completed',
                    finished_at = datetime('now')
                WHERE batch_id = ?;
                """,
                (len(valid_df), len(rejected_df), batch_id),
            )

    except Exception:
        with db_transaction(conn):
            conn.execute(
                """
                UPDATE etl_batches
                SET status = 'failed', finished_at = datetime('now')
                WHERE batch_id = ?;
                """,
                (batch_id,),
            )
        raise

    rejected_file = None
    if rejected_dir is not None and not rejected_df.empty:
        rejected_file = _write_rejected_file(
            rejected_df,
            batch_id,
            rejected_dir,
            csv_path.name,
            digest,
        )

    return {
        "status": "completed",
        "batch_id": batch_id,
        "rows_total": rows_total,
        "rows_accepted": len(valid_df),
        "rows_rejected": len(rejected_df),
        "rejected_file": str(rejected_file) if rejected_file else None,
    }