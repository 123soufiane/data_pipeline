from __future__ import annotations

import argparse
import json
from pathlib import Path

from dw_pipeline.config import Settings
from dw_pipeline.db import get_sqlite_connection
from dw_pipeline.generate_data import generate_synthetic_files
from dw_pipeline.ingest import init_schema, run_products_batch


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dw-pipeline", description="Local DW ETL CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize SQLite schema and constraints")
    sub.add_parser("generate", help="Generate synthetic CSV files in data/raw")

    run_p = sub.add_parser("run-batch", help="Ingest a products CSV batch idempotently")
    run_p.add_argument("--file", required=True, help="Path to CSV file")
    run_p.add_argument("--batch-id", required=True, help="Unique batch identifier")

    audit_p = sub.add_parser("audit", help="Print batch and rejection counts")
    audit_p.add_argument("--limit", type=int, default=10)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = Settings.from_env()
    conn = get_sqlite_connection(settings)

    try:
        if args.command == "init":
            init_schema(conn, settings.schema_sql_path)
            print(json.dumps({"status": "initialized", "db": str(settings.sqlite_path)}))
        elif args.command == "generate":
            files = generate_synthetic_files(settings.raw_dir)
            print(json.dumps({k: str(v) for k, v in files.items()}, indent=2))
        elif args.command == "run-batch":
            csv_path = Path(args.file)
            if not csv_path.is_absolute():
                csv_path = (settings.project_root / csv_path).resolve()
            result = run_products_batch(
                conn,
                csv_path,
                args.batch_id,
                rejected_dir=settings.rejected_dir,
            )
            print(json.dumps(result, indent=2))
        elif args.command == "audit":
            batches = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT batch_id, source_name, rows_total, rows_accepted, rows_rejected, status
                    FROM etl_batches
                    ORDER BY created_at DESC
                    LIMIT ?;
                    """,
                    (args.limit,),
                ).fetchall()
            ]
            rejects = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT batch_id, reject_reason, COUNT(*) AS cnt
                    FROM rejected_records
                    GROUP BY batch_id, reject_reason
                    ORDER BY batch_id DESC, cnt DESC;
                    """
                ).fetchall()
            ]
            print(json.dumps({"batches": batches, "rejections": rejects}, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()