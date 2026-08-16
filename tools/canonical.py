#!/usr/bin/env python3
"""Canonical on-disk form of a catalogue record.

Every entry in data/ is written by this module, whether it arrives from the
bootstrap emitter or from tools/add_entry.py. Keeping one writer means the YAML
stays diffable: same field order, same quoting, same line width, so a one-field
change produces a one-line diff.

Public API
    KINDS                     ("method", "software", "database", "reading")
    ORDER[kind]               top-level field order for that kind
    order_record(kind, rec)   drop diagnostics, order fields, reject unknowns
    schema_name(kind)         schema file name for that kind
    header(title, kind)       comment block placed at the top of each file
    dump(path, records, ...)  write a whole file
    load(path)                read a file, tolerating an empty file
"""
from __future__ import annotations

import pathlib

import yaml

KINDS = ("method", "software", "database", "reading")

METHOD_ORDER = ["id", "name", "route", "year", "venue", "venue_type", "paper", "code",
                "weights", "lineage_children", "tags", "keywords", "verified"]
SOFTWARE_ORDER = ["id", "name", "aliases", "routes", "category", "url", "code_url", "doi",
                  "year", "access", "license", "license_url", "license_quote",
                  "license_verified_on", "platforms", "interface", "tags", "keywords",
                  "verified"]
DATABASE_ORDER = ["id", "name", "aliases", "url", "content_type", "scale", "paired", "access",
                  "license", "license_url", "license_quote", "license_verified_on",
                  "noncommercial_restriction",
                  "update_cadence", "has_api", "bulk_download", "key_papers",
                  "related_methods", "tags", "keywords", "verified"]

READING_ORDER = ["id", "name", "resource_type", "year", "publisher", "series", "edition",
                 "identifiers", "covers", "access", "license", "license_url", "license_quote",
                 "license_verified_on", "tags", "keywords", "verified"]

ORDER = {"method": METHOD_ORDER, "software": SOFTWARE_ORDER, "database": DATABASE_ORDER,
         "reading": READING_ORDER}

NESTED_ORDER = {
    "paper": ["title", "doi", "preprint_doi", "arxiv", "biorxiv", "url"],
    "code": ["status", "url", "license", "license_url", "license_candidates",
             "noncommercial_restriction"],
    "weights": ["status", "url", "license", "license_url"],
    "verified": ["on", "doi_source", "id_source", "license_source"],
    "identifiers": ["doi", "isbn13", "arxiv", "url"],
}

HEADER = """# {title}
#
# HAND-MAINTAINED FILE. Add entries with:
#     python3 tools/add_entry.py --json new_entries.json
# which fills identifiers from public sources, validates against
# schemas/{schema}, and regenerates the generated views.
#
# Field semantics: schemas/{schema}
# Route and tag vocabularies: schemas/taxonomy.yaml, schemas/keywords.yaml
"""


class CanonicalError(ValueError):
    """A record carries a field no schema knows about."""


def schema_name(kind: str) -> str:
    if kind not in ORDER:
        raise CanonicalError(f"unknown record kind {kind!r}")
    return f"{kind}.schema.json"


def _order_map(rec: dict, order: list[str], where: str) -> dict:
    out: dict = {}
    for key in order:
        if key not in rec:
            continue
        val = rec[key]
        if key in NESTED_ORDER and isinstance(val, dict):
            val = _order_map(val, NESTED_ORDER[key], f"{where}.{key}")
        out[key] = val
    unknown = sorted(k for k in rec if k not in order and not str(k).startswith("_"))
    if unknown:
        raise CanonicalError(f"{where} carries unknown field(s) {unknown}")
    return out


def order_record(kind: str, rec: dict) -> dict:
    """Return rec with canonical field order, diagnostics (``_key``) removed."""
    return _order_map(rec, ORDER[kind], f"{kind} {rec.get('id', '?')}")


def is_ordered(kind: str, rec: dict) -> bool:
    """True when rec's keys already follow the canonical order (no reordering needed)."""
    want = [k for k in ORDER[kind] if k in rec]
    if list(rec.keys()) != want:
        return False
    for key, order in NESTED_ORDER.items():
        val = rec.get(key)
        if isinstance(val, dict) and list(val.keys()) != [k for k in order if k in val]:
            return False
    return True


def header(title: str, kind: str) -> str:
    return HEADER.format(title=title, schema=schema_name(kind))


def file_title(kind: str, key: str, n: int, route_titles: dict[str, str] | None = None) -> str:
    """Title line of a data file. ``key`` is the route id, the software file stem or the
    data-resource group stem."""
    if kind == "method":
        label = (route_titles or {}).get(key, key)
        return f"{label} - {n} entries"
    if kind == "software":
        return f"Software and suites - {n} entries"
    if kind == "reading":
        return f"Reading: {key.replace('_', ' ')} - {n} entries"
    return f"Data resources: {key.replace('_', ' ')} - {n} entries"


def target_file(root: pathlib.Path, kind: str, key: str) -> pathlib.Path:
    if kind == "method":
        return root / f"data/methods/{key}.yaml"
    if kind == "software":
        return root / "data/software/software.yaml"
    if kind == "reading":
        return root / f"data/reading/{key}.yaml"
    return root / f"data/databases/{key}.yaml"


def body(records: list[dict], kind: str) -> str:
    ordered = [order_record(kind, r) for r in records]
    return yaml.safe_dump(ordered, sort_keys=False, allow_unicode=False, width=92,
                          default_flow_style=False)


def dump(path: pathlib.Path, records: list[dict], title: str, kind: str) -> None:
    """Write one data file: header comment plus canonically ordered records."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header(title, kind) + body(records, kind), encoding="utf-8")


def load(path: pathlib.Path) -> list[dict]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if doc is None:
        return []
    if not isinstance(doc, list):
        raise CanonicalError(f"{path}: expected a list of records")
    return doc
