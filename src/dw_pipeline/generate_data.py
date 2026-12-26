from __future__ import annotations

from pathlib import Path
import pandas as pd


def generate_synthetic_files(raw_dir: Path) -> dict[str, Path]:
    """توليد بيانات تجارية بسيطة + ملفات دلتا تحتوي على أخطاء متعمدة لاختبار DQ."""
    raw_dir.mkdir(parents=True, exist_ok=True)

    customers = pd.DataFrame([
        {"customer_id": 1, "full_name": "Youssef El Amrani", "email": "youssef@example.com", "city": "Casablanca"},
        {"customer_id": 2, "full_name": "Salma Benali", "email": "salma@example.com", "city": "Rabat"},
        {"customer_id": 3, "full_name": "Omar Tazi", "email": "omar@example.com", "city": "Marrakesh"},
    ])

    products_base = pd.DataFrame([
        {"product_id": 101, "sku": "SKU-101", "name": "USB-C Hub", "unit_price": 199.0, "stock_qty": 40},
        {"product_id": 102, "sku": "SKU-102", "name": "Mechanical Keyboard", "unit_price": 549.0, "stock_qty": 18},
        {"product_id": 103, "sku": "SKU-103", "name": "Laptop Stand", "unit_price": 240.0, "stock_qty": 25},
    ])

    # الدفعة الأولى: تحديث سعر + منتج جديد + صفوف مخالفة متعمدة (سعر سالب، مخزون سالب، تكرار SKU)
    products_delta_01 = pd.DataFrame([
        {"product_id": 101, "sku": "SKU-101", "name": "USB-C Hub Pro", "unit_price": 229.0, "stock_qty": 55},
        {"product_id": 104, "sku": "SKU-104", "name": "Wireless Mouse", "unit_price": 150.0, "stock_qty": 30},
        {"product_id": 105, "sku": "SKU-105", "name": "Broken Price Item", "unit_price": -15.0, "stock_qty": 10},
        {"product_id": 106, "sku": "SKU-106", "name": "Negative Stock Item", "unit_price": 80.0, "stock_qty": -2},
        {"product_id": 107, "sku": "SKU-104", "name": "Duplicate SKU Item", "unit_price": 120.0, "stock_qty": 5},
    ])

    # الدفعة الثانية: نسخة مطابقة تماماً لـ delta_01 لاختبار Idempotency عبر SHA-256
    products_delta_02_dup = products_delta_01.copy()

    paths = {
        "customers": raw_dir / "customers.csv",
        "products_base": raw_dir / "products_base.csv",
        "products_delta_01": raw_dir / "products_delta_01.csv",
        "products_delta_02_dup": raw_dir / "products_delta_02_dup.csv",
    }

    customers.to_csv(paths["customers"], index=False)
    products_base.to_csv(paths["products_base"], index=False)
    products_delta_01.to_csv(paths["products_delta_01"], index=False)
    products_delta_02_dup.to_csv(paths["products_delta_02_dup"], index=False)

    return paths