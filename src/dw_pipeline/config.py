from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(env_path: Path) -> None:
    """تحميل بسيط لملف .env دون إجبار المستخدم على حزم إضافية."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    project_root: Path
    db_engine: str
    sqlite_path: Path
    raw_dir: Path
    rejected_dir: Path
    schema_sql_path: Path

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> "Settings":
        root = (project_root or Path(__file__).resolve().parents[2]).resolve()
        _load_dotenv(root / ".env")

        db_engine = os.getenv("DB_ENGINE", "sqlite").strip().lower()
        sqlite_raw = os.getenv("SQLITE_PATH", "data/warehouse/company_dw.db").strip()
        sqlite_path = (root / sqlite_raw).resolve() if not Path(sqlite_raw).is_absolute() else Path(sqlite_raw)

        return cls(
            project_root=root,
            db_engine=db_engine,
            sqlite_path=sqlite_path,
            raw_dir=(root / "data" / "raw").resolve(),
            rejected_dir=(root / "data" / "rejected").resolve(),
            schema_sql_path=(root / "sql" / "001_schema.sql").resolve(),
        )