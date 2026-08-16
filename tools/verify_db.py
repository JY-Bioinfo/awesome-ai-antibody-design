#!/usr/bin/env python3
"""Verify data-resource seeds against public sources only.

  url         must respond (TLS chain problems are reported, not treated as dead).
  key_papers  every DOI must resolve in Crossref, or in DataCite for arXiv DOIs.
  license     the declared SPDX id must be confirmed at its own source, and the
              stored license_quote is extracted from that source, never typed:
                page      sentence containing the anchor phrase on license_url
                github    sentence from the repository LICENSE file
                zenodo    rights value in the Zenodo record metadata
                crossref  licence URL in the article's Crossref metadata
                none      resource states no licence; license stays null

A resource whose licence cannot be confirmed keeps license null and is reported.
Nothing is inferred from a sibling resource or from the publisher of the paper.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import verify as V  # noqa: E402

DATACITE_PREFIX = ("10.48550/", "10.5281/")
SPDX_BY_ZENODO = {
    "cc-by-4.0": "CC-BY-4.0", "cc-by-sa-4.0": "CC-BY-SA-4.0", "cc-by-nc-4.0": "CC-BY-NC-4.0",
    "cc-zero": "CC0-1.0", "cc0-1.0": "CC0-1.0", "mit-license": "MIT", "mit": "MIT",
    "apache-2.0": "Apache-2.0", "gpl-3.0": "GPL-3.0", "lgpl-3.0": "LGPL-3.0",
}
SPDX_BY_CC_URL = [
    (r"/by-nc-nd/4", "CC-BY-NC-ND-4.0"), (r"/by-nc-sa/4", "CC-BY-NC-SA-4.0"),
    (r"/by-nc/4", "CC-BY-NC-4.0"), (r"/by-sa/4", "CC-BY-SA-4.0"),
    (r"/by/4", "CC-BY-4.0"), (r"/zero/1|/publicdomain/zero", "CC0-1.0"),
]
def sentence_around(text: str, anchor: str) -> str | None:
    return V.sentence_quote(text, anchor=anchor)


BLOCK_END = re.compile(r"(?i)</(li|ul|ol|p|div|h[1-6]|td|tr|section|nav|header|footer|"
                       r"button|option|title|figcaption|blockquote|dt|dd|label)\s*>|<br\s*/?>")


def strip_html(raw: str) -> str:
    """Flatten a page to text while keeping block boundaries as sentence breaks.

    Navigation menus carry no sentence punctuation, so without this a licence
    sentence extracted from a page bleeds several menu items into the quote. Only
    block-level tags become breaks; inline markup inside the licence sentence
    itself (links, emphasis) is removed without splitting it.
    """
    raw = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", raw)
    raw = BLOCK_END.sub(". ", raw)
    flat = V.clean_text(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"(?:\.\s*){2,}", ". ", flat)


def resolve_license(rec: dict, ev: dict) -> tuple[str | None, str | None, str | None, str]:
    """Return (spdx, license_url, quote, license_source) confirmed at the source."""
    declared = rec.get("license")
    channel = ev.get("channel", "none")

    if channel == "none":
        return None, None, None, "none_found"

    if channel == "page":
        url = ev.get("url") or rec.get("license_url") or rec["url"]
        raw = V.get(url, timeout=25)
        if not raw:
            return None, url, None, "unverified"
        if raw.lstrip().startswith("{"):
            # UniProt serves its help pages as JSON with a markdown body.
            try:
                raw = json.loads(raw).get("content") or raw
            except json.JSONDecodeError:
                pass
        quote = sentence_around(strip_html(raw), ev["anchor"])
        if not quote:
            return None, url, None, "unverified"
        return declared, url, quote, "official_page"

    if channel == "github":
        owner_repo = ev["repo"]
        for branch in V.BRANCHES:
            for fname in V.LICENSE_FILES:
                raw = V.get(f"https://raw.githubusercontent.com/{owner_repo}/{branch}/{fname}", timeout=20)
                if raw and len(raw.strip()) > 40:
                    spdx = next((s for s, pat in V.LICENSE_PATTERNS if re.search(pat, raw, re.I)), None)
                    url = f"https://github.com/{owner_repo}/blob/{'main' if branch == 'HEAD' else branch}/{fname}"
                    quote = V.sentence_quote(V.strip_markup(raw),
                                             pattern=dict(V.LICENSE_PATTERNS).get(spdx) or "license")
                    return spdx, url, quote, "repository_license_file"
        return None, None, None, "none_found"

    if channel == "zenodo":
        raw = V.get(f"https://zenodo.org/api/records/{ev['record']}", timeout=25)
        if not raw:
            return None, None, None, "unverified"
        meta = json.loads(raw).get("metadata", {})
        lic = meta.get("license") or {}
        key = (lic.get("id") or "").lower()
        spdx = SPDX_BY_ZENODO.get(key)
        quote = f"Zenodo record {meta.get('doi')} states license id \"{lic.get('id')}\"." if key else None
        return spdx, f"https://doi.org/{meta.get('doi')}", quote, "official_page"

    if channel == "europepmc":
        # Some resources only state their data licence in their own open-access
        # paper, because the web page is a client-side application whose text
        # cannot be captured. Europe PMC serves that paper as fetchable XML.
        raw = V.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
                    f"query=DOI:%22{ev['doi']}%22&resultType=core&format=json", timeout=25)
        if not raw:
            return None, None, None, "unverified"
        hits = json.loads(raw).get("resultList", {}).get("result", [])
        pmcid = hits[0].get("pmcid") if hits else None
        if not pmcid:
            return None, None, None, "unverified"
        xml = V.get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML", timeout=30)
        if not xml:
            return None, None, None, "unverified"
        quote = sentence_around(strip_html(xml), ev["anchor"])
        url = f"https://europepmc.org/article/MED/{hits[0].get('pmid')}" if hits[0].get("pmid") \
            else f"https://doi.org/{ev['doi']}"
        if not quote:
            return None, url, None, "unverified"
        return declared, url, quote, "publisher_page"

    if channel == "crossref":
        raw = V.get(f"https://api.crossref.org/works/{ev['doi']}?mailto={V.MAILTO}", timeout=25)
        if not raw:
            return None, None, None, "unverified"
        urls = [l.get("URL", "") for l in (json.loads(raw)["message"].get("license") or [])]
        for url in urls:
            for pat, spdx in SPDX_BY_CC_URL:
                if re.search(pat, url):
                    return spdx, url, f"Crossref metadata for {ev['doi']} states license URL {url}.", "publisher_page"
        return None, None, None, "none_found"

    raise ValueError(f"unknown licence channel {channel}")


def verify_one(seed: dict, today: str) -> tuple[dict, list[dict]]:
    """Verify one data-resource seed. Returns the record and any problems found."""
    problems: list[dict] = []
    rec = {k: v for k, v in seed.items() if k not in ("license_evidence", "_file", "license", "license_url")}
    rec["_file"] = seed["_file"]
    declared = seed.get("license")

    live, note = V.url_live(seed["url"])
    if not live:
        problems.append({"id": seed["id"], "issue": f"url dead ({note}): {seed['url']}"})
    elif note != "ok":
        problems.append({"id": seed["id"], "issue": f"url live but {note}: {seed['url']}"})

    doi_source = "unverified"
    good_dois = []
    for doi in seed.get("key_papers", []):
        # arXiv (10.48550) and Zenodo (10.5281) register their DOIs with DataCite, not
        # Crossref, so a Crossref miss says nothing about whether the record exists.
        if doi.lower().startswith(DATACITE_PREFIX):
            raw = V.get(f"https://api.datacite.org/dois/{doi.lower()}", timeout=25)
            if raw and json.loads(raw).get("data"):
                good_dois.append(doi)
                doi_source = "datacite"
            else:
                problems.append({"id": seed["id"], "issue": f"datacite did not resolve {doi}"})
            continue
        facts = V.crossref_by_doi(doi)
        if facts and facts.get("doi") and not V.is_junk(facts):
            good_dois.append(doi)
            doi_source = "crossref" if doi_source != "datacite" else doi_source
        else:
            problems.append({"id": seed["id"], "issue": f"crossref did not resolve {doi}"})
    if good_dois:
        rec["key_papers"] = good_dois
    else:
        rec.pop("key_papers", None)
        problems.append({"id": seed["id"], "issue": "no resolvable DOI"})

    spdx, lurl, quote, lic_source = resolve_license({**seed}, seed.get("license_evidence", {"channel": "none"}))
    if declared and spdx != declared:
        problems.append({"id": seed["id"], "issue": f"declared {declared} not confirmed at source (got {spdx})"})
        spdx, quote = None, None
    if spdx and quote:
        rec["license"] = spdx
        rec["license_url"] = lurl
        rec["license_quote"] = quote
        rec["license_verified_on"] = today
        if V.restricts_commercial_use(spdx):
            rec["noncommercial_restriction"] = True
    else:
        rec["license"] = None
        if lurl:
            rec["license_url"] = lurl
    rec["verified"] = {"on": today, "doi_source": doi_source, "license_source": lic_source}
    return rec, problems


def main() -> int:
    today = datetime.date.today().isoformat()
    seeds = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out_path = pathlib.Path(sys.argv[2])
    recs, problems = [], []
    for i, seed in enumerate(seeds, 1):
        rec, probs = verify_one(seed, today)
        problems.extend(probs)
        recs.append(rec)
        print(f"[{i:2d}/{len(seeds)}] {rec['id']:28s} {rec['access']:12s} lic={str(rec['license']):12s} "
              f"src={rec['verified']['license_source']:24s} dois={len(rec.get('key_papers', []))}")

    out_path.write_text(json.dumps({"databases": recs, "problems": problems}, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    print(f"\n{len(recs)} records, {len(problems)} problems -> {out_path}")
    for p in problems:
        print("  PROBLEM", p["id"], p["issue"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
