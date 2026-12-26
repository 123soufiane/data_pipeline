from __future__ import annotations

import json
import pandas as pd

REQUIRED_PRODUCT_COLS = ["product_id", "sku", "name", "unit_price", "stock_qty"]


def validate_products_df(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split incoming product rows into (valid_df, rejected_df) with explicit reasons."""
    missing_cols = set(REQUIRED_PRODUCT_COLS) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Missing required columns: {sorted(missing_cols)}")

    work = df.copy()
    work["unit_price_num"] = pd.to_numeric(work["unit_price"], errors="coerce")
    work["stock_qty_num"] = pd.to_numeric(work["stock_qty"], errors="coerce")

    reasons: list[list[str]] = [[] for _ in range(len(work))]
    seen_skus: set[str] = set()
    seen_ids: set[str] = set()

    for idx, row in work.iterrows():
        pos = work.index.get_loc(idx)
        pid = row["product_id"]
        sku = str(row["sku"]).strip() if pd.notna(row["sku"]) else ""
        name = str(row["name"]).strip() if pd.notna(row["name"]) else ""
        price = row["unit_price_num"]
        stock = row["stock_qty_num"]

        if pd.isna(pid):
            reasons[pos].append("null_product_id")
        if not sku:
            reasons[pos].append("missing_sku")
        if not name:
            reasons[pos].append("missing_name")
        if pd.isna(price) or price < 0:
            reasons[pos].append("invalid_unit_price")
        if pd.isna(stock) or stock < 0 or float(stock) != int(stock):
            reasons[pos].append("invalid_stock_qty")

        pid_key = str(pid) if pd.notna(pid) else ""
        if pid_key and pid_key in seen_ids:
            reasons[pos].append("duplicate_product_id_in_batch")
        if sku and sku in seen_skus:
            reasons[pos].append("duplicate_sku_in_batch")

        if not reasons[pos]:
            if pid_key:
                seen_ids.add(pid_key)
            if sku:
                seen_skus.add(sku)

    reject_mask = pd.Series([len(r) > 0 for r in reasons], index=work.index)

    rejected_rows = []
    for idx, row in work[reject_mask].iterrows():
        pos = work.index.get_loc(idx)
        raw_record = df.loc[idx].to_dict()
        rejected_rows.append({
            "source_table": "products",
            "record_key": str(row["sku"]) if pd.notna(row["sku"]) else str(row["product_id"]),
            "reject_reason": ";".join(reasons[pos]),
            "raw_json": json.dumps(raw_record, ensure_ascii=False, default=str),
        })

    rejected_df = pd.DataFrame(
        rejected_rows,
        columns=["source_table", "record_key", "reject_reason", "raw_json"],
    )

    valid_df = work.loc[~reject_mask, REQUIRED_PRODUCT_COLS].copy()
    valid_df["product_id"] = valid_df["product_id"].astype(int)
    valid_df["sku"] = valid_df["sku"].astype(str).str.strip()
    valid_df["name"] = valid_df["name"].astype(str).str.strip()
    valid_df["unit_price"] = work.loc[~reject_mask, "unit_price_num"].astype(float)
    valid_df["stock_qty"] = work.loc[~reject_mask, "stock_qty_num"].astype(int)

    return valid_df.reset_index(drop=True), rejected_df.reset_index(drop=True)