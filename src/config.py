"""Shared configuration, cost-sheet loader, allow-lists, and SQL parser."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "dataset"
DATA_DIR = ROOT_DIR / "data"
OUT_DIR = ROOT_DIR / "outputs"
REPORT_DIR = ROOT_DIR / "report"
SQL_PATH = ROOT_DIR / "sql" / "12_questions.sql"

CANONICAL_CITIES: tuple[str, ...] = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
ALLOWED_HOUR_BANDS: tuple[str, ...] = (
    "00:00-04:00 (Night)",
    "06:00-12:00 (Morning)",
    "12:00-17:00 (Afternoon)",
    "17:00-22:00 (Evening)",
    "22:00-24:00 (Late Day)",
)
ALLOWED_EXPERIMENT_GROUPS: tuple[str, ...] = ("control", "free_delivery")
ALLOWED_STATUSES: tuple[str, ...] = ("DELIVERED", "CANCELLED", "REFUNDED")

DATA_START_DATE = "2026-08-03"
LAUNCH_TIMESTAMP_IST = "2026-09-28 00:00:00"
LAUNCH_START_DATE = "2026-09-28"
DATA_END_DATE = "2026-11-22"


@dataclass(frozen=True)
class CostConfig:
    gross_margin_on_goods: float
    packaging_cost_per_order: float
    night_store_cost_per_store_per_night_inr: float


def load_cost_config(path: Path | None = None) -> CostConfig:
    """Load financial parameters dynamically from dataset/cost_sheet.json."""
    cfg_path = path or (DATASET_DIR / "cost_sheet.json")
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    return CostConfig(
        gross_margin_on_goods=float(raw["gross_margin_on_goods"]),
        packaging_cost_per_order=float(raw["packaging_cost_per_order"]),
        night_store_cost_per_store_per_night_inr=float(raw["night_store_cost_per_store_per_night_inr"]),
    )


def parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split sql/12_questions.sql into (query_name, sql_statement) pairs."""
    blocks = re.split(r"--\s*name:\s*([a-zA-Z0-9_]+)\s*\n", sql_text)
    queries: list[tuple[str, str]] = []
    for i in range(1, len(blocks), 2):
        name = blocks[i].strip()
        body = blocks[i + 1].strip()
        lines = []
        for ln in body.splitlines():
            if ln.strip().startswith("-- Q"):
                break
            lines.append(ln)
        stmt = "\n".join(lines).strip().rstrip(";") + ";"
        queries.append((name, stmt))
    return queries
