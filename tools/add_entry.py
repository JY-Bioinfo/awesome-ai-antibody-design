#!/usr/bin/env python3
"""Add entries to the catalogue from a small seed file.

This is the supported way to contribute, by hand or by an automated agent. You supply
what only a human or an agent can know -- the name, the route, the tags and a title or
identifier to look up -- and this script fills in everything that must come from a public
source: the DOI, the year, the venue, the licence and the date it was read.

Nothing is written unless every new record validates.

Usage
    python3 tools/add_entry.py --json new_entries.json
    python3 tools/add_entry.py --json new_entries.json --dry-run
    python3 tools/add_entry.py --list-routes
    python3 tools/add_entry.py --list-tags
    python3 tools/add_entry.py --seed-format method

Seed file: a JSON list. Every object needs
"kind": "method" | "software" | "database" | "reading".
Run --seed-format KIND to print the fields for one kind.
"""
from __future__ import annotations

import argparse
import datetime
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
import verify as V  # noqa: E402
import verify_db  # noqa: E402
import verify_reading  # noqa: E402
import verify_software  # noqa: E402

SEED_FORMAT = {
    "method": {
        "required": ["kind", "id", "name", "route", "tags", "keywords", "query"],
        "optional": ["doi_hint", "arxiv", "biorxiv", "paper_url", "year_hint", "year_override",
                     "venue_override", "venue_type_override", "journal_doi", "code_url",
                     "code_status", "license_override", "license_source_override",
                     "license_url_override", "weights", "lineage_children"],
        "notes": ["query is the exact paper title; it is matched against Crossref",
                  "route must be one of the ids from --list-routes",
                  "code_status is only needed to force 'none'; otherwise it is derived",
                  "add the tag no_code when the work ships no software",
                  "tag general_ml requires lineage_children: the protein-domain ids in this "
                  "catalogue that descend from the work"],
    },
    "software": {
        "required": ["kind", "id", "name", "routes", "category", "url", "access", "tags",
                     "keywords"],
        "optional": ["aliases", "code_url", "doi_hint", "query", "platforms", "interface"],
        "notes": ["routes is a list of 1-4 route ids",
                  "category and access enums are in schemas/software.schema.json",
                  "license and license_quote are read from code_url, never supplied by hand"],
    },
    "database": {
        "required": ["kind", "id", "name", "url", "content_type", "access", "tags", "keywords",
                     "key_papers", "group"],
        "optional": ["aliases", "scale", "paired", "update_cadence", "has_api", "bulk_download",
                     "related_methods", "license", "license_evidence"],
        "notes": ["group is the data/databases/<group>.yaml file the entry belongs in",
                  "key_papers is a list of DOI strings, each of which must resolve",
                  "license, when given, is only kept if the source text confirms it",
                  "license_evidence selects the channel: {'channel': 'page'|'github'|"
                  "'zenodo'|'crossref'|'europepmc', ...}, see tools/verify_db.py"],
    },
    "reading": {
        "required": ["kind", "id", "name", "resource_type", "covers", "access", "tags",
                     "keywords", "group"],
        "optional": ["query", "doi", "isbn13", "arxiv", "url", "year_override",
                     "publisher_override", "series", "edition", "license", "license_url",
                     "license_quote", "license_source_override"],
        "notes": ["group is the data/reading/<group>.yaml file the entry belongs in: "
                  "books, reviews or courses",
                  "covers is a list of route ids the resource treats (see --list-routes)",
                  "give at least one of doi, isbn13, arxiv or url; a doi is checked against "
                  "Crossref, an isbn13 against Open Library, an arxiv id against arXiv",
                  "resource_type enum is in schemas/reading.schema.json",
                  "no abstract, summary or recommendation field exists: coverage only"],
    },
}


def load_vocab() -> dict[str, str]:
    doc = yaml.safe_load((ROOT / "schemas/keywords.yaml").read_text(encoding="utf-8"))
    return {t: facet for facet, spec in doc["facets"].items() for t in spec["terms"]}


def load_routes() -> dict[str, dict]:
    doc = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))
    return {r["id"]: r for r in doc["routes"]}


def load_index() -> dict:
    path = ROOT / "data/index.json"
    if not path.exists():
        return {"entries": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def validate(kind: str, rec: dict, vocab: dict[str, str]) -> list[str]:
    schema = json.loads((ROOT / f"schemas/{canonical.schema_name(kind)}").read_text(encoding="utf-8"))
    bad = [f"{'/'.join(map(str, e.path))}: {e.message}"
           for e in jsonschema.Draft7Validator(schema).iter_errors(rec)]
    bad += [f"tag '{t}' is not in schemas/keywords.yaml (see --list-tags)"
            for t in rec.get("tags", []) if t not in vocab]
    return bad


def insert(kind: str, key: str, rec: dict, route_titles: dict[str, str]) -> pathlib.Path:
    path = canonical.target_file(ROOT, kind, key)
    records = canonical.load(path) if path.exists() else []
    records = [r for r in records if r["id"] != rec["id"]] + [rec]
    records.sort(key=lambda r: r["id"])
    canonical.dump(path, records,
                   canonical.file_title(kind, key, len(records), route_titles), kind)
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="seed file: a JSON list of entries to add")
    ap.add_argument("--dry-run", action="store_true", help="verify and validate, write nothing")
    ap.add_argument("--no-build", action="store_true", help="skip regenerating docs/ and site/")
    ap.add_argument("--list-routes", action="store_true")
    ap.add_argument("--list-tags", action="store_true")
    ap.add_argument("--seed-format", choices=sorted(SEED_FORMAT))
    args = ap.parse_args()

    if args.list_routes:
        for rid, meta in load_routes().items():
            print(f"{rid:28s} {meta['kind']:10s} {meta['scope']}")
        return 0
    if args.list_tags:
        doc = yaml.safe_load((ROOT / "schemas/keywords.yaml").read_text(encoding="utf-8"))
        for facet, spec in doc["facets"].items():
            print(f"\n# {facet} - {spec['label']}")
            print("\n".join(f"  {t}" for t in spec["terms"]))
        return 0
    if args.seed_format:
        spec = SEED_FORMAT[args.seed_format]
        print(f"# {args.seed_format} seed")
        print("required: " + ", ".join(spec["required"]))
        print("optional: " + ", ".join(spec["optional"]))
        for note in spec["notes"]:
            print("  - " + note)
        return 0
    if not args.json:
        ap.error("give --json SEEDFILE, or one of --list-routes / --list-tags / --seed-format")

    seeds = json.loads(pathlib.Path(args.json).read_text(encoding="utf-8"))
    if isinstance(seeds, dict):
        seeds = [seeds]
    vocab, routes, index = load_vocab(), load_routes(), load_index()
    route_titles = {rid: meta["title"] for rid, meta in routes.items()}
    known = set(index.get("entries", {}))
    today = datetime.date.today().isoformat()

    accepted: list[tuple[str, str, dict]] = []
    failed = 0
    for n, seed in enumerate(seeds, 1):
        kind = seed.get("kind")
        sid = seed.get("id", "?")
        if kind not in SEED_FORMAT:
            print(f"[{n}] {sid}: FAIL unknown kind {kind!r}")
            failed += 1
            continue
        missing = [f for f in SEED_FORMAT[kind]["required"] if not seed.get(f)]
        if missing:
            print(f"[{n}] {sid}: FAIL missing seed field(s) {missing} "
                  f"(see --seed-format {kind})")
            failed += 1
            continue
        if sid in known:
            print(f"[{n}] {sid}: FAIL id already in the catalogue as "
                  f"{index['entries'][sid]['kind']} '{index['entries'][sid]['name']}'")
            failed += 1
            continue

        if kind == "method":
            if seed["route"] not in routes:
                print(f"[{n}] {sid}: FAIL unknown route '{seed['route']}' (see --list-routes)")
                failed += 1
                continue
            rec, note = V.verify_record({k: v for k, v in seed.items() if k != "kind"}, today)
            if rec is None:
                print(f"[{n}] {sid}: FAIL could not verify: {note}")
                failed += 1
                continue
            key, probs = seed["route"], []
        elif kind == "software":
            rec, probs = verify_software.verify_one(
                {k: v for k, v in seed.items() if k != "kind"}, today)
            key = "software"
        elif kind == "reading":
            unknown = [c for c in seed["covers"] if c not in routes]
            if unknown:
                print(f"[{n}] {sid}: FAIL covers unknown route(s) {unknown} "
                      f"(see --list-routes)")
                failed += 1
                continue
            rec, probs = verify_reading.verify_one(
                {k: v for k, v in seed.items() if k not in ("kind", "group")}, today)
            key = seed["group"]
        else:
            payload = {k: v for k, v in seed.items() if k not in ("kind", "group")}
            payload["_file"] = seed["group"]
            rec, probs = verify_db.verify_one(payload, today)
            key = seed["group"]

        if rec is None:
            print(f"[{n}] {sid}: FAIL could not verify: "
                  f"{'; '.join(p['issue'] for p in probs) or 'no source confirmed the entry'}")
            failed += 1
            continue

        rec = canonical.order_record(kind, rec)
        bad = validate(kind, rec, vocab)
        for p in probs:
            print(f"[{n}] {sid}: note {p['issue']}")
        if bad:
            for b in bad:
                print(f"[{n}] {sid}: FAIL {b}")
            failed += 1
            continue
        accepted.append((kind, key, rec))
        print(f"[{n}] {sid}: ok {kind} -> {canonical.target_file(ROOT, kind, key).relative_to(ROOT)}")
        known.add(sid)

    if failed:
        print(f"\n{failed} of {len(seeds)} seed(s) failed. Nothing was written.")
        return 1
    if args.dry_run:
        print(f"\ndry run: {len(accepted)} entr(y|ies) would be added.")
        return 0

    touched = sorted({str(insert(kind, key, rec, route_titles).relative_to(ROOT))
                      for kind, key, rec in accepted})
    print(f"\nwrote {len(accepted)} entr(y|ies) to: {', '.join(touched)}")
    if args.no_build:
        print("skipped the build; run 'python3 tools/build.py' before committing.")
        return 0
    return subprocess.call([sys.executable, str(HERE / "build.py")])


if __name__ == "__main__":
    sys.exit(main())
