"""Download the LaDe pickup and delivery CSVs for one or more cities.

Usage:  python scripts/01_download.py --city cq
Files land in data/raw/<city>/. A download is skipped when the local file
already has the size the Hugging Face API reports.
"""
import argparse
import sys

import requests
from tqdm import tqdm

from config import CITIES, DATA_RAW, HF_API_TREE, HF_BASE, raw_files


def remote_sizes() -> dict[str, int]:
    sizes = {}
    for folder in ("pickup", "delivery"):
        resp = requests.get(f"{HF_API_TREE}/{folder}", timeout=60)
        resp.raise_for_status()
        for item in resp.json():
            sizes[item["path"]] = (item.get("lfs") or {}).get("size", item.get("size"))
    return sizes


def download(rel_path: str, dest, expected: int | None) -> None:
    if dest.exists() and expected and dest.stat().st_size == expected:
        print(f"  already have {dest.name} ({expected / 1e6:.1f} MB)")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(f"{HF_BASE}/{rel_path}", stream=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0)) or expected
        with open(tmp, "wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=dest.name) as bar:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                bar.update(len(chunk))
    if expected and tmp.stat().st_size != expected:
        sys.exit(f"Size mismatch for {dest.name}: got {tmp.stat().st_size}, expected {expected}")
    tmp.replace(dest)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", nargs="+", default=["cq"], choices=sorted(CITIES))
    args = ap.parse_args()

    sizes = remote_sizes()
    for city in args.city:
        out_dir = DATA_RAW / city
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"{CITIES[city]}:")
        for kind, rel in raw_files(city).items():
            download(rel, out_dir / f"{kind}.csv", sizes.get(rel))


if __name__ == "__main__":
    main()
