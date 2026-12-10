"""Offline checks for the generated Power BI project.

1. Every PBIR / PBIP JSON file is validated against Microsoft's published JSON
   schemas (downloaded once into a cache folder).
2. The TMDL model is parsed and cross-checked: every field a visual uses, every
   column / measure a DAX expression references, every relationship and
   sort-by column must exist.

Usage:  python scripts/06_validate_powerbi.py [--schema-cache .schema-cache]
"""
import argparse
import json
import re
import sys
from pathlib import Path

import requests
from jsonschema import Draft7Validator
from referencing import Registry, Resource

from config import ROOT

DASH = ROOT / "dashboard"
NAME = "LastMileControlTower"


# ---------------------------------------------------------------- schemas --
def load_schema(url: str, cache: Path) -> dict:
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / url.replace("https://", "").replace("/", "_")
    if not path.exists():
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        path.write_bytes(resp.content)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_json(cache: Path) -> int:
    def retrieve(uri: str):
        return Resource.from_contents(load_schema(uri.split("#")[0], cache))

    registry = Registry(retrieve=retrieve)
    errors = 0
    files = [p for p in DASH.rglob("*.json") if "StaticResources" not in p.parts] + list(DASH.glob("*.pbip")) \
        + list(DASH.rglob("definition.pbir")) + list(DASH.rglob("definition.pbism"))
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        url = doc.get("$schema")
        if not url:
            print(f"  NO $schema: {f.relative_to(DASH)}")
            errors += 1
            continue
        validator = Draft7Validator(load_schema(url, cache), registry=registry)
        found = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        for e in found[:5]:
            print(f"  SCHEMA {f.relative_to(DASH)} at {'/'.join(map(str, e.path))}: {e.message[:200]}")
        errors += len(found)
    print(f"JSON schema check: {len(files)} files, {errors} errors")
    return errors


# ------------------------------------------------------------------ model --
def parse_tmdl(definition: Path):
    tables, measures = {}, {}
    for f in (definition / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        tname = re.search(r"^table\s+('([^']+)'|(\S+))", text, re.M)
        tname = tname.group(2) or tname.group(3)
        cols = [m.group(2) or m.group(3) for m in re.finditer(r"^\tcolumn\s+('([^']+)'|(\S+))", text, re.M)]
        tables[tname] = set(cols)
        for m in re.finditer(r"^\tmeasure\s+('([^']+)'|(\S+))\s*=(.*?)(?=^\t\t\w+:)", text, re.M | re.S):
            measures[m.group(2) or m.group(3)] = (tname, m.group(4))
        # indentation sanity: only tabs at line starts
        for i, line in enumerate(text.splitlines(), 1):
            if line.startswith(" "):
                print(f"  INDENT {f.name}:{i} starts with spaces")
    return tables, measures


def check_model() -> int:
    definition = DASH / f"{NAME}.SemanticModel" / "definition"
    tables, measures = parse_tmdl(definition)
    errors = 0

    def has_col(t, c):
        return t in tables and c in tables[t]

    # Power BI Desktop refuses to open a model that uses one of its reserved table names
    for t in tables:
        if t.lower() in {"measures"}:
            print(f"  RESERVED table name: {t}")
            errors += 1

    rel = (definition / "relationships.tmdl").read_text(encoding="utf-8")
    for m in re.finditer(r"(from|to)Column:\s*(\w+)\.(\w+)", rel):
        if not has_col(m.group(2), m.group(3)):
            print(f"  RELATIONSHIP column missing: {m.group(2)}.{m.group(3)}")
            errors += 1
    for f in (definition / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        tname = f.stem
        for m in re.finditer(r"sortByColumn:\s*(\S+)", text):
            if not has_col(tname, m.group(1)):
                print(f"  SORT-BY column missing: {tname}.{m.group(1)}")
                errors += 1
    for name, (tname, dax) in measures.items():
        for ref in re.findall(r"(?<![\w'\]])(\w+|'[^']+')\[([^\]]+)\]", dax):
            t = ref[0].strip("'")
            if not has_col(t, ref[1]):
                print(f"  DAX in [{name}] references missing column {t}[{ref[1]}]")
                errors += 1
        for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax):
            if ref not in measures:
                print(f"  DAX in [{name}] references missing measure [{ref}]")
                errors += 1
        if dax.count("(") != dax.count(")"):
            print(f"  DAX in [{name}] has unbalanced parentheses")
            errors += 1

    # every field a visual uses must exist
    n_fields = 0
    for f in (DASH / f"{NAME}.Report").rglob("visual.json"):
        doc = json.loads(f.read_text(encoding="utf-8"))
        for node in walk(doc):
            for kind in ("Column", "Measure"):
                if kind in node and isinstance(node[kind], dict) and "Property" in node[kind]:
                    ent = node[kind]["Expression"]["SourceRef"]["Entity"]
                    prop = node[kind]["Property"]
                    n_fields += 1
                    ok = (prop in measures and measures[prop][0] == ent) if kind == "Measure" else has_col(ent, prop)
                    if not ok:
                        print(f"  VISUAL {f.parent.name} uses missing {kind.lower()} {ent}.{prop}")
                        errors += 1
    print(f"Model check: {len(tables)} tables, {len(measures)} measures, {n_fields} visual field refs, {errors} errors")
    return errors


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def check_layout() -> int:
    errors = 0
    for page in (DASH / f"{NAME}.Report" / "definition" / "pages").iterdir():
        if not page.is_dir():
            continue
        pj = json.loads((page / "page.json").read_text(encoding="utf-8"))
        boxes = []
        for f in (page / "visuals").rglob("visual.json"):
            p = json.loads(f.read_text(encoding="utf-8"))["position"]
            if p["x"] + p["width"] > pj["width"] or p["y"] + p["height"] > pj["height"]:
                print(f"  LAYOUT {page.name}/{f.parent.name} runs off the page")
                errors += 1
            boxes.append((f.parent.name, p))
        for i, (a, pa) in enumerate(boxes):
            for b, pb in boxes[i + 1:]:
                if (pa["x"] < pb["x"] + pb["width"] and pb["x"] < pa["x"] + pa["width"]
                        and pa["y"] < pb["y"] + pb["height"] and pb["y"] < pa["y"] + pa["height"]):
                    print(f"  OVERLAP {page.name}: {a} / {b}")
                    errors += 1
    print(f"Layout check: {errors} problems")
    return errors


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema-cache", type=Path, default=ROOT / ".schema-cache")
    args = ap.parse_args()
    total = check_json(args.schema_cache) + check_model() + check_layout()
    print("ALL CHECKS PASSED" if total == 0 else f"{total} problems found")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
