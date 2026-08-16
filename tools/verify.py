#!/usr/bin/env python3
"""Resolve and verify entry facts against public sources only.

For every seed record:
  1. DOI          Crossref. A doi_hint is confirmed by title similarity; without
                  a hint the title is used as a bibliographic query. Crossref's
                  answer, not the seed, becomes the stored title/venue/year.
  2. arXiv        Fallback when Crossref has no match and an arXiv id is given.
  3. Code licence raw.githubusercontent.com LICENSE-family files at HEAD, parsed
                  with the licence regex battery. No GitHub API, so no 60/hour cap.

Nothing is guessed. A record whose identifier cannot be confirmed is written to
the rejected list and never reaches data/.
"""
from __future__ import annotations

import difflib
import html
import json
import pathlib
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "awesome-ai-antibody-design/0.2 (+https://github.com/; catalogue verification)"
CROSSREF = "https://api.crossref.org/works"
MAILTO = "jinyuan.guo.pku@outlook.com"  # replaced by the maintainer before first push
SLEEP = 1.2
TITLE_MATCH = 0.82

LICENSE_FILES = ["LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE.rst",
                 "COPYING", "COPYING.LESSER", "COPYING.LIB", "COPYING.md",
                 "LICENCE", "LICENCE.md", "LICENCE.txt", "LICENCE.rst",
                 "LICENSE-MIT", "LICENSE-APACHE", "license", "license.txt", "license.md"]
BRANCHES = ["HEAD", "main", "master"]

# Ordered specific-first: the first match wins, so CC-BY-NC-ND must precede CC-BY.
LICENSE_PATTERNS: list[tuple[str, str]] = [
    ("CC-BY-NC-ND-4.0", r"attribution[- ]noncommercial[- ]noderiv|cc[\s\-]?by[\s\-]?nc[\s\-]?nd"),
    ("CC-BY-NC-SA-4.0", r"attribution[- ]noncommercial[- ]sharealike|cc[\s\-]?by[\s\-]?nc[\s\-]?sa"),
    ("CC-BY-NC-4.0", r"attribution[- ]noncommercial|cc[\s\-]?by[\s\-]?nc"),
    ("CC-BY-SA-4.0", r"attribution[- ]sharealike|cc[\s\-]?by[\s\-]?sa"),
    ("CC0-1.0", r"cc0 1\.0|creative commons zero|public domain dedication"),
    ("CC-BY-4.0", r"creative commons attribution 4\.0|cc[\s\-]?by[\s\-]?4\.0"),
    # A custom academic licence must be recognised before the OSI patterns, because
    # such texts routinely reuse the BSD redistribution clause while adding a
    # non-commercial restriction on top of it. Treating one as BSD would be wrong in
    # exactly the direction that matters to an industrial reader.
    ("Custom-Academic-NonCommercial",
     r"academic software licen[cs]e|academic (?:use|purposes) only|"
     r"non-?commercial (?:research )?(?:use|purposes) only|solely for non-?commercial|"
     r"for non-?commercial purposes[^.]{0,120}commercial use[^.]{0,120}(?:requires|separate)"),
    ("MIT-0", r"mit no attribution"),
    ("MIT", r"\bmit license\b|permission is hereby granted, free of charge"),
    ("Apache-2.0", r"apache license\s*,?\s*version 2\.0"),
    ("BSD-3-Clause", r"neither the name of.{0,80}nor the names of its contributors"),
    ("BSD-2-Clause", r"redistribution and use in source and binary forms"),
    ("AGPL-3.0", r"affero general public license"),
    ("LGPL-3.0", r"lesser general public license.{0,200}version 3"),
    ("LGPL-2.1", r"lesser general public license.{0,200}version 2\.1"),
    ("GPL-3.0", r"gnu general public license.{0,200}version 3"),
    ("GPL-2.0", r"gnu general public license.{0,200}version 2"),
    ("MPL-2.0", r"mozilla public license version 2\.0"),
    ("Unlicense", r"this is free and unencumbered software released into the public domain"),
    ("ISC", r"\bisc license\b"),
]
NONCOMMERCIAL = {"CC-BY-NC-4.0", "CC-BY-NC-SA-4.0", "CC-BY-NC-ND-4.0",
                 "Custom-Academic-NonCommercial"}
NONCOMMERCIAL_LABEL = re.compile(r"non-?commercial|academic", re.I)


def restricts_commercial_use(label: str | None) -> bool:
    return bool(label) and (label in NONCOMMERCIAL or bool(NONCOMMERCIAL_LABEL.search(label)))

VENUE_TYPE_BY_CR_TYPE = {
    "journal-article": "journal",
    "proceedings-article": "conference",
    "posted-content": "preprint",
    "book-chapter": "journal",
    "dataset": "journal",
}
PREPRINT_PREFIX = ("10.1101/", "10.48550/", "10.21203/", "10.26434/", "10.31219/")


def get(url: str, timeout: int = 30) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as fh:
                return fh.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503):
                time.sleep(3 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def url_live(url: str, timeout: int = 25) -> tuple[bool, str]:
    """Liveness of an official page, separated from content retrieval.

    Returns (live, note). Several academic servers (for example NAMD at
    www.ks.uiuc.edu) serve a valid certificate without shipping the InCommon
    intermediate, so a strict client fails where a browser succeeds through AIA
    fetching. Such a host is live and its canonical https URL is kept, with the
    condition recorded as a note rather than silently accepted. A 403 from a
    vendor site is also not proof of absence and counts as live.
    """
    if get(url, timeout=timeout) is not None:
        return True, "ok"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()) as fh:
            fh.read(2048)
        return True, "tls_chain_incomplete"
    except urllib.error.HTTPError as exc:
        # A vendor or publisher site that blocks scripted clients still exists.
        if exc.code in (401, 403, 405, 406):
            return True, "ok"
        return False, f"http_{exc.code}"
    except Exception as exc:
        return False, type(exc).__name__


# Punctuation Crossref returns as typography, mapped to ASCII so the stored
# catalogue stays greppable. Letters (including Greek) are deliberately kept.
PUNCT_MAP = {
    "\u00a0": " ", "\u2007": " ", "\u2009": " ", "\u200a": " ", "\u202f": " ", "\u2060": "",
    "\u00ad": "", "\u200b": "", "\u200c": "", "\u200d": "", "\ufeff": "",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-",
    "\u2212": "-", "\u2044": "/",
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u2026": "...",
}
_PUNCT_RE = re.compile("|".join(map(re.escape, PUNCT_MAP)))


def clean_text(s: str | None) -> str:
    """Crossref titles carry JATS markup (<sub>, <scp>, <i>), HTML entities,
    embedded newlines and typographic dashes. All of it must be stripped before
    the value is written to a YAML catalogue."""
    if not s:
        return ""
    s = html.unescape(html.unescape(s))
    s = re.sub(r"<[^>]{0,60}>", "", s)
    s = _PUNCT_RE.sub(lambda m: PUNCT_MAP[m.group(0)], s)
    s = re.sub(r"[\x00-\x1f\x7f]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Tag stripping leaves "IMGT ®" and "license ."; close those gaps.
    s = re.sub(r"\s+([\u00ae\u2122])", r"\1", s)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    # Stripping <scp>/<sub> tags can leave "BepiPred -3.0" where the source read
    # "BepiPred-3.0". Only close a gap before a hyphen that starts a version number.
    return re.sub(r"(?<=[A-Za-z])\s+-(?=\d)", "-", s)


def norm_title(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "").lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm_title(a)[:110], norm_title(b)[:110]).ratio()


def name_in_title(name: str, title: str) -> bool:
    """True when the entry's own name survives normalisation inside the resolved title.

    Used as a second acceptance channel for an explicit doi_hint: the DOI must
    resolve in Crossref AND the resolved title must contain the tool/method name.
    This tolerates a mis-remembered subtitle without ever accepting a DOI that
    points at a different work.
    """
    n, t = norm_title(name), norm_title(title)
    return len(n) >= 3 and n in t


# 10.17504 protocols.io, 10.3410 F1000 recommendation stubs, 10.20944 Preprints.org
# mirrors, ".supp." meeting-abstract supplements and ".sNNN" supplementary files all
# reuse the title of the work they point at.
QUOTE_MAX = 400
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


_RST_ANCHOR = re.compile(r"^[ \t]*\.\.[ \t]+_?[^\n:]{1,60}:[ \t]*$", re.M)
_RULE_LINE = re.compile(r"^[ \t]*[=~^\-*+#\"'_]{3,}[ \t]*$", re.M)
_ATX_HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]+", re.M)


def strip_markup(text: str) -> str:
    """Remove reStructuredText and markdown decoration from a licence file.

    A LICENSE.rst or LICENSE.md carries anchors, heading underlines and literal
    markers that are not part of the licence wording. They must not enter a
    quote, because the quote is meant to be the sentence a reader would find in
    the document. Only decoration is removed; no word is altered.
    """
    if not text:
        return ""
    text = _RST_ANCHOR.sub("", text)
    text = _RULE_LINE.sub("", text)
    text = _ATX_HEADING.sub("", text)
    text = text.replace("::", ":").replace("``", "")
    return re.sub(r"`([^`]{1,80})`_?", r"\1", text)


def sentence_quote(text: str, anchor: str | None = None, pattern: str | None = None,
                   maxlen: int = QUOTE_MAX) -> str | None:
    """Verbatim sentence from `text` around the first anchor or regex match.

    The evidence sentence for a licence is always extracted from the document
    that was actually downloaded, never typed by hand, so a later change of terms
    upstream is detectable. Extraction stays inside a window around the match so
    that a page whose navigation carries no sentence punctuation cannot bleed
    into the quote.
    """
    flat = clean_text(text)
    if not flat:
        return None
    if anchor:
        idx = flat.lower().find(anchor.lower())
    elif pattern:
        m = re.search(pattern, flat, re.I)
        idx = m.start() if m else -1
    else:
        idx = 0
    if idx < 0:
        return None
    lo, hi = max(idx - 350, 0), min(idx + 350, len(flat))
    window, rel = flat[lo:hi], idx - max(idx - 350, 0)
    quote, cursor = window, 0
    for part in _SENT_SPLIT.split(window):
        end = cursor + len(part)
        if cursor <= rel < end + 1:
            quote = part
            break
        cursor = end + 1
    # Licence files open with a rule of "=" or "-" characters and markdown pages with
    # "#". Those are layout, not text, so they are trimmed off the front of the quote.
    quote = quote.strip().lstrip("=-*#_|>~ \t").strip()
    if len(quote) < 10:
        quote = window.strip().lstrip("=-*#_|>~ \t").strip()
    return quote[:maxlen - 3].rstrip() + "..." if len(quote) > maxlen else quote


JUNK_DOI = re.compile(r"\.s\d{3}$|/review|\.sup\d*$|\.supp\.|^10\.17504/|^10\.3410/|^10\.20944/", re.I)
JUNK_CR_TYPE = {"component", "peer-review", "grant", "report-component"}
# Protocol repositories and figure hosts mirror real paper titles under their own
# DOIs. They are never the record we want for a method entry.
JUNK_VENUE = re.compile(r"zappylab|protocols\.io|figshare|researchsquare|ssrn", re.I)


def is_junk(facts: dict) -> bool:
    """Crossref returns supplementary-information and peer-review stubs that share
    a title with the real article. They must never become the stored record."""
    if facts.get("cr_type") in JUNK_CR_TYPE:
        return True
    if facts.get("doi") and JUNK_DOI.search(facts["doi"]):
        return True
    if JUNK_VENUE.search(facts.get("venue") or ""):
        return True
    return bool(re.match(r"^(review|decision letter|author response) for ", facts.get("title", ""), re.I))


def cr_item_to_facts(item: dict) -> dict:
    container = (item.get("container-title") or [None])[0]
    if not container:
        container = (item.get("institution") or [{}])[0].get("name") if item.get("institution") else None
    if not container:
        group = item.get("group-title")
        container = group or item.get("publisher")
    date = item.get("published-print") or item.get("published-online") or item.get("issued") or {}
    parts = date.get("date-parts") or [[None]]
    year = parts[0][0]
    doi = (item.get("DOI") or "").lower()
    vtype = VENUE_TYPE_BY_CR_TYPE.get(item.get("type"), "journal")
    if doi.startswith(PREPRINT_PREFIX):
        vtype = "preprint"
    return {
        "doi": doi,
        "title": clean_text((item.get("title") or [""])[0]),
        "venue": clean_text(container),
        "year": year,
        "venue_type": vtype,
        "cr_type": item.get("type"),
    }


def crossref_by_doi(doi: str) -> dict | None:
    raw = get(f"{CROSSREF}/{urllib.parse.quote(doi)}?mailto={MAILTO}")
    time.sleep(SLEEP)
    if not raw:
        return None
    try:
        return cr_item_to_facts(json.loads(raw)["message"])
    except Exception:
        return None


def crossref_by_title(title: str, year: int | None = None) -> list[dict]:
    q = urllib.parse.urlencode({"query.bibliographic": title, "rows": 6, "mailto": MAILTO})
    raw = get(f"{CROSSREF}?{q}")
    time.sleep(SLEEP)
    if not raw:
        return []
    try:
        items = json.loads(raw)["message"]["items"]
    except Exception:
        return []
    return [cr_item_to_facts(i) for i in items]


def arxiv_lookup(arxiv_id: str) -> dict | None:
    raw = get(f"http://export.arxiv.org/api/query?id_list={arxiv_id}&max_results=1")
    time.sleep(SLEEP)
    if not raw:
        return None
    try:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = ET.fromstring(raw).find("a:entry", ns)
        if entry is None:
            return None
        title = " ".join((entry.findtext("a:title", default="", namespaces=ns) or "").split())
        published = entry.findtext("a:published", default="", namespaces=ns) or ""
        return {"title": title, "year": int(published[:4]) if published[:4].isdigit() else None,
                "venue": "arXiv", "venue_type": "preprint", "doi": None, "cr_type": "arxiv"}
    except Exception:
        return None


def detect_license(text: str) -> str | None:
    low = re.sub(r"\s+", " ", text.lower())[:8000]
    for name, pat in LICENSE_PATTERNS:
        if re.search(pat, low):
            return name
    return None


def github_license(code_url: str) -> tuple[bool, str | None, str | None, str]:
    """Return (repo_is_live, spdx_or_None, license_url_or_None, source_label).

    A candidate repository URL that does not resolve must never be published, so
    liveness is reported separately from licence detection.
    """
    m = re.match(r"https?://github\.com/([A-Za-z0-9_.\-]+)/([A-Za-z0-9_.\-]+)", code_url or "")
    if not m:
        return bool(code_url), None, None, "unverified"
    owner, repo = m.group(1), m.group(2).removesuffix(".git")
    live = False
    for branch in BRANCHES:
        for fname in LICENSE_FILES:
            raw = get(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{fname}", timeout=20)
            if raw and len(raw.strip()) > 40:
                spdx = detect_license(raw)
                url = f"https://github.com/{owner}/{repo}/blob/{branch}/{fname}"
                return True, spdx, url, "repository_license_file" if spdx else "none_found"
        # No LICENSE on this branch. A readable tree still proves the repo exists.
        if get(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md", timeout=15):
            live = True
            break
    if not live:
        page = get(f"https://github.com/{owner}/{repo}", timeout=20)
        live = bool(page and "Page not found" not in page[:4000])
    return live, None, None, "none_found"


def verify_record(seed: dict, today: str) -> tuple[dict | None, str]:
    """Return (verified_record, note). record is None when it must be rejected."""
    title_q = seed.get("query") or seed["name"]
    facts = None
    source = "unverified"
    diag = ""

    hint = seed.get("doi_hint")
    if hint:
        cand = crossref_by_doi(hint)
        if cand and not is_junk(cand):
            score = similar(cand["title"], title_q)
            if score >= TITLE_MATCH or (score >= 0.45 and name_in_title(seed["name"], cand["title"])):
                facts, source = cand, "crossref"
            else:
                diag = f" | doi_hint {hint} resolves to '{cand['title'][:90]}' (sim {score:.2f})"

    if facts is None:
        for cand in crossref_by_title(title_q, seed.get("year_hint")):
            if is_junk(cand):
                continue
            if similar(cand["title"], title_q) >= TITLE_MATCH:
                facts, source = cand, "crossref"
                break

    if facts is None and seed.get("biorxiv"):
        # bioRxiv registers a Crossref DOI for every posting, so a claimed journal DOI
        # that cannot be confirmed still leaves the preprint as a verifiable record.
        cand = crossref_by_doi("10.1101/" + seed["biorxiv"])
        if cand and not is_junk(cand) and similar(cand["title"], title_q) >= TITLE_MATCH:
            facts, source = cand, "crossref"

    if facts is None and seed.get("arxiv"):
        cand = arxiv_lookup(seed["arxiv"])
        if cand and similar(cand["title"], title_q) >= TITLE_MATCH:
            facts, source = cand, "arxiv"

    if facts is None:
        return None, f"no source confirmed the title '{title_q[:70]}'{diag}"

    if not (seed.get("year_override") or facts.get("year")):
        return None, f"resolved {facts.get('doi')} but no publication year available"

    rec: dict = {
        "id": seed["id"],
        "name": seed["name"],
        "route": seed["route"],
        "year": seed.get("year_override") or facts["year"],
        "venue": seed.get("venue_override") or facts["venue"] or "arXiv",
        "venue_type": seed.get("venue_type_override") or facts["venue_type"],
        "tags": list(seed["tags"]),
        "keywords": list(seed["keywords"]),
        "paper": {"title": facts["title"]},
    }
    if facts.get("doi"):
        key = "preprint_doi" if facts["doi"].startswith(PREPRINT_PREFIX) and seed.get("journal_doi") else "doi"
        rec["paper"][key] = facts["doi"]
    if seed.get("arxiv"):
        rec["paper"]["arxiv"] = seed["arxiv"]
    if seed.get("biorxiv"):
        rec["paper"]["biorxiv"] = seed["biorxiv"]
    if seed.get("paper_url"):
        rec["paper"]["url"] = seed["paper_url"]
    if seed.get("lineage_children"):
        rec["lineage_children"] = list(seed["lineage_children"])

    # "none" asserts that no public code exists and is only used where the seed
    # says so explicitly (pre-software-era papers, reviews). Otherwise an entry
    # without a checked repository is "unknown", never "none".
    default_status = seed.get("code_status") or ("none" if "no_code" in seed.get("tags", []) else "unknown")
    code: dict = {"status": default_status}
    lic_source = "unverified"
    dropped_url = None
    if seed.get("code_url"):
        live, spdx, lurl, lic_source = github_license(seed["code_url"])
        if not live:
            dropped_url = seed["code_url"]
            code["status"] = "unknown"
            code["license"] = None
            lic_source = "unverified"
        else:
            code["status"] = seed.get("code_status", "open")
            code["url"] = seed["code_url"]
            if seed.get("license_override"):
                spdx, lic_source = seed["license_override"], seed.get("license_source_override", "official_page")
                lurl = seed.get("license_url_override", lurl)
            code["license"] = spdx
            if lurl:
                code["license_url"] = lurl
            if restricts_commercial_use(spdx):
                code["noncommercial_restriction"] = True
    else:
        code["license"] = None
        lic_source = "none_found" if default_status == "none" else "unverified"
    rec["code"] = code
    if dropped_url:
        rec["_dropped_code_url"] = dropped_url

    if seed.get("weights"):
        rec["weights"] = dict(seed["weights"])

    rec["verified"] = {"on": today, "doi_source": source, "license_source": lic_source}
    return rec, "ok"


def main() -> int:
    import datetime
    today = datetime.date.today().isoformat()
    seed_path = pathlib.Path(sys.argv[1])
    out_path = pathlib.Path(sys.argv[2])
    seeds = json.loads(seed_path.read_text(encoding="utf-8"))
    ok, rejected = [], []
    for i, seed in enumerate(seeds, 1):
        rec, note = verify_record(seed, today)
        if rec is None:
            rejected.append({"id": seed["id"], "reason": note})
            print(f"[{i:3d}/{len(seeds)}] REJECT {seed['id']:38s} {note}")
        else:
            ok.append(rec)
            lic = rec["code"].get("license")
            print(f"[{i:3d}/{len(seeds)}] ok     {rec['id']:38s} {str(rec['year']):5s} "
                  f"{(rec['venue'] or '')[:34]:34s} doi={rec['paper'].get('doi', rec['paper'].get('preprint_doi', '-'))[:34]:34s} lic={lic}")
    out_path.write_text(json.dumps({"verified": ok, "rejected": rejected}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nverified {len(ok)}  rejected {len(rejected)}  -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
