#!/usr/bin/env python3
"""Verify software-collection seeds against public sources only.

  doi/year        Crossref, gated by the same title-similarity rules as methods.
  license         raw.githubusercontent.com LICENSE-family files.
  license_quote   a verbatim span taken from the licence text that was actually
                  downloaded, so the recorded terms stay auditable if upstream
                  changes them. Never hand-written.
  url liveness    official page must respond; a dead link is reported, not shipped.

Software whose terms are stated only on a vendor page keeps license = null and
records access only. Nothing about pricing, quality or suitability is stored.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import verify as V  # noqa: E402  shared HTTP, licence and title machinery


def license_quote(text: str, spdx: str) -> str | None:
    """Verbatim sentence from the downloaded licence file establishing the terms."""
    return V.sentence_quote(V.strip_markup(text),
                            pattern=dict(V.LICENSE_PATTERNS).get(spdx) or spdx)


def verify_one(s: dict, today: str) -> tuple[dict, list[dict]]:
    """Verify one software seed. Returns the record and any problems found."""
    problems: list[dict] = []
    rec: dict = {
        "id": s["id"], "name": s["name"], "routes": list(s["routes"]),
        "category": s["category"], "url": s["url"], "access": s["access"],
    }
    if s.get("aliases"):
        rec["aliases"] = list(s["aliases"])
    if s.get("code_url"):
        rec["code_url"] = s["code_url"]

    doi_source = "unverified"
    if s.get("doi_hint") or s.get("query"):
        facts, diag = None, ""
        # A hint is only accepted when Crossref confirms it resolves to a work
        # whose title matches the seed. Bibliographic search alone returns
        # recommendation stubs, preprint mirrors and meeting abstracts that
        # carry the same title as the paper the maintainers ask you to cite.
        if s.get("doi_hint"):
            cand = V.crossref_by_doi(s["doi_hint"])
            if cand and not V.is_junk(cand):
                ref = s.get("query") or s["name"]
                sim = V.similar(cand["title"], ref)
                if sim >= V.TITLE_MATCH or V.name_in_title(s["name"], cand["title"]):
                    facts = cand
                else:
                    diag = f"hint resolved to '{cand['title'][:60]}' sim={sim:.2f}"
            else:
                diag = "hint did not resolve or is a junk record"
        if facts is None and s.get("query"):
            for cand in V.crossref_by_title(s["query"]):
                if V.is_junk(cand):
                    continue
                if V.similar(cand["title"], s["query"]) >= V.TITLE_MATCH or V.name_in_title(s["name"], cand["title"]):
                    facts = cand
                    break
        if facts and facts.get("doi"):
            rec["doi"] = facts["doi"]
            if facts.get("year"):
                rec["year"] = facts["year"]
            doi_source = "crossref"
        else:
            ref = (s.get("query") or s["name"])[:70]
            problems.append({"id": s["id"], "issue": f"no crossref match for '{ref}' {diag}".strip()})

    lic_source = "unverified"
    if s.get("code_url"):
        live, spdx, lurl, lic_source = V.github_license(s["code_url"])
        if not live:
            problems.append({"id": s["id"], "issue": f"code_url does not resolve: {s['code_url']}"})
            rec.pop("code_url", None)
        elif spdx:
            raw = None
            for branch in V.BRANCHES:
                for fname in V.LICENSE_FILES:
                    m = re.match(r"https?://github\.com/([^/]+)/([^/]+)", s["code_url"])
                    raw = V.get(f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{branch}/{fname}", timeout=20)
                    if raw and len(raw.strip()) > 40:
                        break
                if raw and len(raw.strip()) > 40:
                    break
            rec["license"] = spdx
            if lurl:
                rec["license_url"] = lurl
            q = license_quote(raw or "", spdx)
            if q:
                rec["license_quote"] = q
                rec["license_verified_on"] = today

    # Official page liveness. A 403 from a vendor site is not proof of absence,
    # so only an outright failure is reported.
    live, note = V.url_live(s["url"])
    if not live:
        problems.append({"id": s["id"], "issue": f"official url did not respond ({note}): {s['url']}"})
    elif note != "ok":
        problems.append({"id": s["id"], "issue": f"url live but {note}: {s['url']}"})

    if s.get("platforms"):
        rec["platforms"] = list(s["platforms"])
    if s.get("interface"):
        rec["interface"] = list(s["interface"])
    rec["tags"] = list(s["tags"])
    rec["keywords"] = list(s["keywords"])
    rec["verified"] = {"on": today, "doi_source": doi_source, "license_source": lic_source}
    return rec, problems


def main() -> int:
    today = datetime.date.today().isoformat()
    seeds = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out_path = pathlib.Path(sys.argv[2])
    ok, problems = [], []
    for i, s in enumerate(seeds, 1):
        rec, probs = verify_one(s, today)
        problems.extend(probs)
        ok.append(rec)
        print(f"[{i:3d}/{len(seeds)}] {rec['id']:22s} {rec['access']:14s} "
              f"doi={rec.get('doi', '-'):34s} lic={rec.get('license')}")

    out_path.write_text(json.dumps({"software": ok, "problems": problems}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(ok)} software records, {len(problems)} problems -> {out_path}")
    for p in problems:
        print("  PROBLEM", p["id"], p["issue"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
