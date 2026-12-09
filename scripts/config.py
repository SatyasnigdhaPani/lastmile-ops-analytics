"""Shared paths and settings for the pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
DB_PATH = ROOT / "data" / "lade.duckdb"
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"

HF_BASE = "https://huggingface.co/datasets/Cainiao-AI/LaDe/resolve/main"
HF_API_TREE = "https://huggingface.co/api/datasets/Cainiao-AI/LaDe/tree/main"

CITIES = {
    "cq": "Chongqing",
    "hz": "Hangzhou",
    "sh": "Shanghai",
    "yt": "Yantai",
    "jl": "Jilin",
}

# LaDe timestamps look like "03-18 00:01:04" (no year). The year only matters
# for weekday analysis. Override with --year if the paper/data says otherwise.
DEFAULT_YEAR = 2022

# Pickup and delivery tables for one city.
def raw_files(city: str) -> dict[str, str]:
    return {
        "pickup": f"pickup/pickup_{city}.csv",
        "delivery": f"delivery/delivery_{city}.csv",
    }
