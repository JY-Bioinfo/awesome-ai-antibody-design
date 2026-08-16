#!/usr/bin/env python3
"""List catalogue entries co-authored by a tracked researcher.

docs/scholars.md names the groups this catalogue re-checks. The membership lists on that
page are a checked fact rather than a recollection: an entry belongs to a group when the
tracked author appears in the author list of the paper already recorded for that entry.
This script performs that check against Crossref and arXiv and prints the lists in the
order the page uses.

    python3 tools/scholar_authors.py
    python3 tools/scholar_authors.py deane

Coverage is bounded by the identifier each entry stores: a paper with a Crossref DOI or an
arXiv id is checked, a data resource whose only identifier is a DataCite record is not.
Entries that could not be checked are reported at the end, so the gap stays visible.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import verify as V

ROOT = pathlib.Path(__file__).resolve().parent.parent

# family name, first letter of the given name. The initial is enough to separate the
# tracked author from same-surname authors, and it still matches initialised records
# such as "C. M. Deane".
TRACKED = {
    "deane": ("deane", "c", "Charlotte M. Deane"),
    "hie": ("hie", "b", "Brian Hie"),
    "hou": ("hou", "t", "Tingjun Hou"),
}

ARXIV_BATCH = 25


def entries() -> list[tuple[str, str, str | None, str | None]]:
    """(kind, id, crossref doi, arxiv id) for every catalogue entry."""
    out = []
    for path in sorted((ROOT / "data/methods").glob("*.yaml")):
        for rec in yaml.safe_load(path.read_text(encoding="utf-8")):
            paper = rec["paper"]
            out.append(("method", rec["id"], paper.get("doi") or paper.get("preprint_doi"),
                        paper.get("arxiv")))
    for path in sorted((ROOT / "data/databases").glob("*.yaml")):
        for rec in yaml.safe_load(path.read_text(encoding="utf-8")):
            keys = rec.get("key_papers") or []
            out.append(("database", rec["id"], keys[0] if keys else None, None))
    for path in sorted((ROOT / "data/software").glob("*.yaml")):
        for rec in yaml.safe_load(path.read_text(encoding="utf-8")):
            out.append(("software", rec["id"], rec.get("doi"), None))
    for path in sorted((ROOT / "data/reading").glob("*.yaml")):
        for rec in yaml.safe_load(path.read_text(encoding="utf-8")):
            ident = rec.get("identifiers") or {}
            out.append(("reading", rec["id"], ident.get("doi"), ident.get("arxiv")))
    return out


def crossref_authors(doi: str) -> list[dict[str, str]] | None:
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
    req = urllib.request.Request(url, headers={"User-Agent": V.UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as fh:
            message = json.load(fh)["message"]
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, TimeoutError, ValueError):
        return None
    finally:
        time.sleep(V.SLEEP)
    return [{"family": (a.get("family") or "").lower(), "given": (a.get("given") or "").lower()}
            for a in message.get("author", [])]


def arxiv_authors(ids: list[str]) -> dict[str, list[dict[str, str]]]:
    found: dict[str, list[dict[str, str]]] = {}
    for start in range(0, len(ids), ARXIV_BATCH):
        chunk = ids[start:start + ARXIV_BATCH]
        url = ("http://export.arxiv.org/api/query?id_list=" + ",".join(chunk)
               + f"&max_results={ARXIV_BATCH}")
        req = urllib.request.Request(url, headers={"User-Agent": V.UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as fh:
                body = fh.read().decode("utf-8", "replace")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            continue
        for block in re.findall(r"<entry>(.*?)</entry>", body, re.S):
            aid = re.search(r"<id>https?://arxiv\.org/abs/([0-9.]+)v?\d*</id>", block)
            if not aid:
                continue
            people = []
            for raw in re.findall(r"<name>(.*?)</name>", block):
                parts = re.sub(r"\s+", " ", raw).strip().lower().split()
                if parts:
                    people.append({"family": parts[-1], "given": parts[0]})
            found[aid.group(1)] = people
        time.sleep(3)
    return found


def matches(people: list[dict[str, str]], family: str, initial: str) -> str | None:
    for person in people:
        if person["family"] == family and person["given"][:1] == initial:
            return f"{person['given']} {person['family']}"
    return None


def main(argv: list[str]) -> int:
    wanted = [a.lower() for a in argv[1:]] or sorted(TRACKED)
    unknown = [w for w in wanted if w not in TRACKED]
    if unknown:
        print(f"unknown group(s): {', '.join(unknown)}; known: {', '.join(sorted(TRACKED))}")
        return 2

    rows = entries()
    by_arxiv = {aid: (kind, eid) for kind, eid, doi, aid in rows if aid and not doi}
    arxiv_people = arxiv_authors(sorted(by_arxiv)) if by_arxiv else {}

    hits: dict[str, list[tuple[str, str, str]]] = {g: [] for g in wanted}
    unchecked = []
    for kind, eid, doi, aid in rows:
        people = None
        if doi:
            people = crossref_authors(doi)
        if people is None and aid:
            people = arxiv_people.get(aid)
        if people is None:
            unchecked.append(f"{kind}:{eid}")
            continue
        for group in wanted:
            family, initial, _ = TRACKED[group]
            name = matches(people, family, initial)
            if name:
                hits[group].append((kind, eid, name))

    for group in wanted:
        _, _, label = TRACKED[group]
        print(f"\n## {label}")
        for kind in ("method", "software", "database", "reading"):
            ids = sorted(eid for k, eid, _ in hits[group] if k == kind)
            if ids:
                print(f"{kind}: " + ", ".join(f"`{i}`" for i in ids))
        seen = sorted({name for _, _, name in hits[group]})
        print(f"matched author strings: {seen}")

    print(f"\nnot checked ({len(unchecked)}): {', '.join(unchecked) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
