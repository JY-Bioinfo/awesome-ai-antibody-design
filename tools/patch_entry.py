#!/usr/bin/env python3
"""Edit fields of entries that are already in the catalogue.

tools/add_entry.py is for new work. This script is for the other half of
maintenance: a route was split, a tag vocabulary grew, a lineage edge became
visible once a descendant was catalogued, a licence was re-read. Those edits
change a field on an existing record and must not disturb anything else.

A patch never invents a fact that has to come from a public source. Identifier,
year, venue and licence fields are filled by tools/add_entry.py, and the only
supported way to change them is to drop the record with tools/drop_entry.py and
add it again, which re-reads the source and refreshes ``verified``. This script
edits the fields a maintainer owns: tags, keywords, lineage_children, route, name.

Nothing is written unless every patched record still validates.

Usage
    python3 tools/patch_entry.py --json patch.json
    python3 tools/patch_entry.py --json patch.json --dry-run
    python3 tools/patch_entry.py --patch-format

Patch file: a JSON list. Each object names one id and the edits to apply.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

import jsonschema
import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import canonical  # noqa: E402

# Fields a patch may set. Everything else is verified from a public source by
# tools/add_entry.py and would go stale the moment it were hand-edited.
SETTABLE = {
    "method": ["name", "route", "weights", "lineage_children"],
    "software": ["name", "aliases", "routes", "category", "platforms", "interface"],
    "database": ["name", "aliases", "scale", "paired", "update_cadence", "has_api",
                 "bulk_download", "key_papers", "related_methods"],
    "reading": ["name", "covers", "series", "edition"],
}
LIST_EDITS = ["add_tags", "remove_tags", "add_keywords", "remove_keywords"]

PATCH_FORMAT = """# patch file
a JSON list; each object edits one entry that already exists

required: id
optional: set, add_tags, remove_tags, add_keywords, remove_keywords, note
  - set is a mapping of field -> new value; a value of null deletes the field
  - settable fields, by kind:
{settable}
  - add_tags / remove_tags keep the vocabulary of schemas/keywords.yaml
  - add_keywords / remove_keywords edit the free-text index terms
  - note is for the patch author and is never written to the record
  - identifiers, year, venue, licence and verified are not settable: drop the
    record with tools/drop_entry.py and re-add it, which re-reads the source
"""


def load_vocab() -> dict[str, str]:
    doc = yaml.safe_load((ROOT / "schemas/keywords.yaml").read_text(encoding="utf-8"))
    return {t: facet for facet, spec in doc["facets"].items() for t in spec["terms"]}


def route_titles() -> dict[str, str]:
    doc = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))
    return {r["id"]: r["title"] for r in doc["routes"]}


def data_files() -> list[tuple[pathlib.Path, str, str]]:
    """Every data file, with the record kind it holds and its file key."""
    out = []
    for kind, sub in (("method", "methods"), ("software", "software"),
                      ("database", "databases"), ("reading", "reading")):
        for path in sorted((ROOT / "data" / sub).glob("*.yaml")):
            out.append((path, kind, path.stem))
    return out


def apply_one(kind: str, rec: dict, patch: dict, vocab: dict[str, str]) -> list[str]:
    """Mutate rec in place. Returns the problems found, empty when clean."""
    bad = []
    where = f"{rec['id']}"
    for field, value in (patch.get("set") or {}).items():
        if field not in SETTABLE[kind]:
            bad.append(f"{where}: field '{field}' is not patchable for a {kind} "
                       f"(allowed: {', '.join(SETTABLE[kind])})")
            continue
        if value is None:
            rec.pop(field, None)
        else:
            rec[field] = value

    for field, adds, drops in (("tags", "add_tags", "remove_tags"),
                               ("keywords", "add_keywords", "remove_keywords")):
        cur = list(rec.get(field, []))
        for term in patch.get(drops) or []:
            if term not in cur:
                bad.append(f"{where}: {field} does not contain '{term}'")
            cur = [t for t in cur if t != term]
        for term in patch.get(adds) or []:
            if term in cur:
                bad.append(f"{where}: {field} already contains '{term}'")
            else:
                cur.append(term)
        if cur != list(rec.get(field, [])):
            rec[field] = cur

    bad += [f"{where}: tag '{t}' is not in schemas/keywords.yaml" for t in rec.get("tags", [])
            if t not in vocab]
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="patch file: a JSON list of edits")
    ap.add_argument("--dry-run", action="store_true", help="validate, write nothing")
    ap.add_argument("--no-build", action="store_true", help="skip regenerating docs/ and site/")
    ap.add_argument("--patch-format", action="store_true")
    args = ap.parse_args()

    if args.patch_format:
        settable = "\n".join(f"      {k}: {', '.join(v)}" for k, v in SETTABLE.items())
        print(PATCH_FORMAT.format(settable=settable).rstrip())
        return 0
    if not args.json:
        ap.error("--json is required")

    patches = json.loads(pathlib.Path(args.json).read_text(encoding="utf-8"))
    unknown_keys = {k for p in patches for k in p
                    if k not in ("id", "set", "note", *LIST_EDITS)}
    if unknown_keys:
        print(f"patch file uses unknown key(s): {sorted(unknown_keys)}", file=sys.stderr)
        return 1
    wanted = [p["id"] for p in patches]
    if len(set(wanted)) != len(wanted):
        print("patch file names the same id twice", file=sys.stderr)
        return 1

    vocab = load_vocab()
    titles = route_titles()
    schemas = {kind: jsonschema.Draft7Validator(
        json.loads((ROOT / f"schemas/{canonical.schema_name(kind)}").read_text(encoding="utf-8")))
        for kind in canonical.KINDS}

    found: dict[str, tuple[pathlib.Path, str, str]] = {}
    loaded: dict[pathlib.Path, list[dict]] = {}
    for path, kind, key in data_files():
        records = canonical.load(path)
        loaded[path] = records
        for rec in records:
            if rec["id"] in wanted:
                if rec["id"] in found:
                    print(f"id '{rec['id']}' appears in two files", file=sys.stderr)
                    return 1
                found[rec["id"]] = (path, kind, key)

    missing = [i for i in wanted if i not in found]
    if missing:
        print(f"no entry with id: {', '.join(missing)}", file=sys.stderr)
        return 1

    problems: list[str] = []
    touched: dict[pathlib.Path, tuple[str, str]] = {}
    for patch in patches:
        path, kind, key = found[patch["id"]]
        rec = next(r for r in loaded[path] if r["id"] == patch["id"])
        problems += apply_one(kind, rec, patch, vocab)
        problems += [f"{patch['id']}: {'/'.join(map(str, e.path))}: {e.message}"
                     for e in schemas[kind].iter_errors(rec)]
        touched[path] = (kind, key)
        moved = patch.get("set", {}).get("route")
        if kind == "method" and moved and moved != key:
            problems.append(f"{patch['id']}: route '{moved}' does not match its file "
                            f"data/methods/{key}.yaml; move the record by hand")

    for line in problems:
        print(f"  {line}")
    if problems:
        print(f"\n{len(problems)} problem(s). Nothing was written.", file=sys.stderr)
        return 1

    for path, (kind, key) in sorted(touched.items()):
        records = sorted(loaded[path], key=lambda r: r["id"])
        if args.dry_run:
            print(f"[dry-run] would rewrite {path.relative_to(ROOT)} ({len(records)} entries)")
            continue
        canonical.dump(path, records,
                       canonical.file_title(kind, key, len(records), titles), kind)
        print(f"patched {path.relative_to(ROOT)} ({len(records)} entries)")

    ids = ", ".join(wanted)
    if args.dry_run:
        print(f"[dry-run] {len(patches)} entr(y|ies) validate: {ids}")
        return 0
    if not args.no_build:
        rc = subprocess.call([sys.executable, str(HERE / "build.py")])
        if rc:
            return rc
    print(f"\npatched {len(patches)} entr(y|ies): {ids}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
