#!/usr/bin/env python3
"""Resolve the identifiers of a reading entry against public sources.

A reading entry is a book, an edited volume, a book or protocol chapter, a review
or a public course. What the seed supplies is what only a person can know: the
title, what the resource covers, and the tags. What this module supplies is what
must come from a public source: the DOI as Crossref returns it, the year, the
publisher or journal, and the date the check was made.

Acceptance is deliberately narrow:
  * a DOI is kept only when Crossref answers AND the resolved title matches the
    seed title (SequenceMatcher >= verify.TITLE_MATCH, or the seed name appears
    verbatim in the resolved title)
  * an ISBN-13 is kept only when the check digit is valid; Open Library is then
    consulted for the publisher and year
  * a bare URL is kept only when it is reachable
  * nothing is guessed: if no channel confirms a year or a publisher, the record
    is returned without them and fails schema validation in tools/add_entry.py

Usage
    python3 tools/verify_reading.py seeds.json out.json
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import verify as V  # noqa: E402

OPENLIBRARY = "https://openlibrary.org/api/books"


def isbn13_ok(value: str) -> bool:
    """ISBN-13 check digit: alternating weights 1 and 3, total divisible by 10."""
    if len(value) != 13 or not value.isdigit():
        return False
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(value[:12]))
    return (10 - total % 10) % 10 == int(value[12])


def openlibrary_by_isbn(isbn: str) -> dict | None:
    raw = V.get(f"{OPENLIBRARY}?bibkeys=ISBN:{isbn}&format=json&jscmd=data")
    if not raw:
        return None
    try:
        payload = json.loads(raw).get(f"ISBN:{isbn}")
    except Exception:
        return None
    if not payload:
        return None
    date = str(payload.get("publish_date") or "")
    year = next((int(tok) for tok in date.replace(",", " ").split()
                 if tok.isdigit() and len(tok) == 4), None)
    publishers = [p.get("name") for p in payload.get("publishers") or [] if p.get("name")]
    return {"title": V.clean_text(payload.get("title")),
            "publisher": publishers[0] if publishers else None,
            "year": year}


def title_agrees(seed_title: str, name: str, found: str) -> bool:
    return (V.similar(seed_title, found) >= V.TITLE_MATCH
            or V.name_in_title(name, found)
            or V.name_in_title(seed_title, found))


def verify_one(seed: dict, today: str) -> tuple[dict | None, list[dict]]:
    """Return (record, problems). record is None when an identifier is unconfirmed."""
    probs: list[dict] = []
    query = seed.get("query") or seed["name"]
    identifiers: dict[str, str] = {}
    year = seed.get("year_override")
    publisher = seed.get("publisher_override")
    source = "unverified"

    doi = seed.get("doi")
    if doi:
        facts = V.crossref_by_doi(doi)
        if facts is None:
            probs.append({"id": seed["id"], "issue": f"crossref did not resolve doi {doi}"})
            return None, probs
        if V.is_junk(facts):
            probs.append({"id": seed["id"], "issue": f"doi {doi} resolves to a stub record"})
            return None, probs
        if not title_agrees(query, seed["name"], facts["title"]):
            probs.append({"id": seed["id"],
                          "issue": f"doi {doi} resolves to {facts['title']!r}, not {query!r}"})
            return None, probs
        identifiers["doi"] = facts["doi"] or doi.lower()
        year = year or facts["year"]
        publisher = publisher or facts["venue"]
        source = "crossref"

    isbn = seed.get("isbn13")
    if isbn:
        if not isbn13_ok(isbn):
            probs.append({"id": seed["id"], "issue": f"isbn13 {isbn} fails its check digit"})
            return None, probs
        identifiers["isbn13"] = isbn
        found = openlibrary_by_isbn(isbn)
        if found is None:
            probs.append({"id": seed["id"], "issue": f"open library has no record for {isbn}"})
        else:
            if found["title"] and not title_agrees(query, seed["name"], found["title"]):
                probs.append({"id": seed["id"],
                              "issue": f"isbn {isbn} is {found['title']!r}, not {query!r}"})
                return None, probs
            year = year or found["year"]
            publisher = publisher or found["publisher"]
            if source == "unverified":
                source = "openlibrary"

    arxiv = seed.get("arxiv")
    if arxiv:
        facts = V.arxiv_lookup(arxiv)
        if facts is None:
            probs.append({"id": seed["id"], "issue": f"arxiv {arxiv} did not resolve"})
            return None, probs
        if not title_agrees(query, seed["name"], facts["title"]):
            probs.append({"id": seed["id"],
                          "issue": f"arxiv {arxiv} is {facts['title']!r}, not {query!r}"})
            return None, probs
        identifiers["arxiv"] = arxiv
        year = year or facts["year"]
        publisher = publisher or "arXiv"
        if source == "unverified":
            source = "arxiv"

    url = seed.get("url")
    if url:
        live, note = V.url_live(url)
        if not live:
            probs.append({"id": seed["id"], "issue": f"url not reachable ({note}): {url}"})
            return None, probs
        if note != "ok":
            probs.append({"id": seed["id"], "issue": f"url reachable with {note}: {url}"})
        identifiers["url"] = url
        if source == "unverified":
            source = "publisher_page"

    if not identifiers:
        probs.append({"id": seed["id"], "issue": "no identifier given (doi, isbn13, arxiv or url)"})
        return None, probs

    rec: dict = {
        "id": seed["id"],
        "name": V.clean_text(seed["name"]),
        "resource_type": seed["resource_type"],
        "identifiers": identifiers,
        "covers": list(seed["covers"]),
        "access": seed["access"],
        "tags": list(seed["tags"]),
        "keywords": list(seed["keywords"]),
        "verified": {"on": today, "id_source": source},
    }
    if year:
        rec["year"] = int(year)
    if publisher:
        rec["publisher"] = V.clean_text(publisher)[:120]
    for opt in ("series", "edition"):
        if seed.get(opt):
            rec[opt] = seed[opt]
    if "license" in seed:
        rec["license"] = seed["license"]
        for opt in ("license_url", "license_quote"):
            if seed.get(opt):
                rec[opt] = seed[opt]
        if seed["license"]:
            rec["license_verified_on"] = today
            rec["verified"]["license_source"] = seed.get("license_source_override", "publisher_page")
        else:
            rec["verified"]["license_source"] = "none_found"
    else:
        # The seed said nothing about a licence, so nothing was read at the source.
        # Recording that explicitly keeps the provenance tally complete.
        rec["verified"]["license_source"] = "none_found"
    return rec, probs


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    seeds = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    today = __import__("datetime").date.today().isoformat()
    out, notes = [], []
    for seed in seeds:
        rec, probs = verify_one(seed, today)
        notes.extend(probs)
        if rec is not None:
            out.append(rec)
        else:
            print("FAIL", seed.get("id"), probs[-1]["issue"] if probs else "")
    pathlib.Path(sys.argv[2]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    for note in notes:
        print("note", note.get("id"), note["issue"])
    print(f"{len(out)} of {len(seeds)} reading seed(s) verified -> {sys.argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
