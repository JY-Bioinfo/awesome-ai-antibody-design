#!/usr/bin/env python3
"""Generate the static site from the data layer.

Called by tools/build.py. Writes site/data.json, site/catalogue.html, site/style.css
and site/app.js. The page is a single static file that filters a JSON payload in
the browser: no build step, no dependencies, no tracking, and it works when opened
from disk as well as from GitHub Pages.

Nothing in the output carries a build timestamp. The date shown on the page is the
newest verification date in the data itself, so a rebuild on an unchanged data
layer produces no diff and the CI freshness gate stays meaningful.
"""
from __future__ import annotations

import json
from pathlib import Path

PERMISSIVE = ("MIT", "MIT-0", "BSD-3-Clause", "BSD-2-Clause", "Apache-2.0", "ISC",
              "Unlicense", "CC0-1.0", "CC-BY-4.0")
COPYLEFT = ("GPL-3.0", "GPL-2.0", "LGPL-3.0", "LGPL-2.1", "AGPL-3.0", "MPL-2.0", "CC-BY-SA-4.0")


def licence_class(label: str | None, flagged: bool = False) -> str:
    if flagged:
        return "restricted"
    if not label:
        return "not_stated"
    if label in PERMISSIVE:
        return "permissive"
    if label in COPYLEFT:
        return "copyleft"
    return "other"


def ref(paper: dict) -> tuple[str, str]:
    if paper.get("doi"):
        return f"doi:{paper['doi']}", f"https://doi.org/{paper['doi']}"
    if paper.get("preprint_doi"):
        return f"doi:{paper['preprint_doi']}", f"https://doi.org/{paper['preprint_doi']}"
    if paper.get("arxiv"):
        return f"arXiv:{paper['arxiv']}", f"https://arxiv.org/abs/{paper['arxiv']}"
    if paper.get("biorxiv"):
        return f"bioRxiv:{paper['biorxiv']}", f"https://doi.org/10.1101/{paper['biorxiv']}"
    return "-", ""


def payload(db: dict) -> dict:
    entries = []
    for _, rec in db["methods"]:
        code = rec.get("code", {})
        label, url = ref(rec["paper"])
        entries.append({
            "kind": "method", "id": rec["id"], "name": rec["name"], "routes": [rec["route"]],
            "year": rec["year"], "venue": rec["venue"], "venue_type": rec["venue_type"],
            "title": rec["paper"].get("title", ""), "ref": label, "ref_url": url,
            "code_status": code.get("status", "unknown"), "code_url": code.get("url", ""),
            "license": code.get("license"), "license_url": code.get("license_url", ""),
            "license_class": licence_class(code.get("license"),
                                          bool(code.get("noncommercial_restriction"))),
            "weights": (rec.get("weights") or {}).get("status", ""),
            "lineage_children": rec.get("lineage_children", []),
            "tags": rec["tags"], "keywords": rec["keywords"],
            "verified_on": rec["verified"]["on"],
            "license_source": rec["verified"].get("license_source", ""),
        })
    for _, rec in db["software"]:
        entries.append({
            "kind": "software", "id": rec["id"], "name": rec["name"], "routes": rec["routes"],
            "year": rec.get("year"), "venue": rec["category"], "venue_type": rec["access"],
            "title": ", ".join(rec.get("aliases", [])) or rec["category"],
            "ref": f"doi:{rec['doi']}" if rec.get("doi") else rec["url"],
            "ref_url": f"https://doi.org/{rec['doi']}" if rec.get("doi") else rec["url"],
            "code_status": "open" if rec.get("code_url") else rec["access"],
            "code_url": rec.get("code_url", "") or rec["url"],
            "license": rec.get("license"), "license_url": rec.get("license_url", ""),
            "license_class": licence_class(rec.get("license")),
            "license_quote": rec.get("license_quote", ""),
            "access": rec["access"], "weights": "",
            "tags": rec["tags"], "keywords": rec["keywords"],
            "verified_on": rec["verified"]["on"],
            "license_source": rec["verified"].get("license_source", ""),
        })
    for _, rec in db["databases"]:
        entries.append({
            "kind": "data", "id": rec["id"], "name": rec["name"], "routes": [],
            "year": None, "venue": ", ".join(rec["content_type"]), "venue_type": rec["access"],
            "title": rec.get("scale", ""), "ref": rec["url"], "ref_url": rec["url"],
            "code_status": rec["access"], "code_url": rec["url"],
            "license": rec.get("license"), "license_url": rec.get("license_url", ""),
            "license_class": licence_class(rec.get("license")),
            "license_quote": rec.get("license_quote", ""),
            "access": rec["access"], "weights": "",
            "tags": rec["tags"], "keywords": rec["keywords"],
            "verified_on": rec["verified"]["on"],
            "license_source": rec["verified"].get("license_source", ""),
        })
    for _, rec in db["reading"]:
        ids = rec["identifiers"]
        if ids.get("doi"):
            label, url = f"doi:{ids['doi']}", f"https://doi.org/{ids['doi']}"
        elif ids.get("arxiv"):
            label, url = f"arXiv:{ids['arxiv']}", f"https://arxiv.org/abs/{ids['arxiv']}"
        elif ids.get("isbn13"):
            label = f"ISBN {ids['isbn13']}"
            url = f"https://openlibrary.org/isbn/{ids['isbn13']}"
        else:
            label, url = ids["url"], ids["url"]
        entries.append({
            "kind": "reading", "id": rec["id"], "name": rec["name"], "routes": rec["covers"],
            "year": rec["year"], "venue": rec["publisher"], "venue_type": rec["access"],
            "resource_type": rec["resource_type"],
            "title": " ".join(x for x in (rec.get("series"), rec.get("edition")) if x),
            "ref": label, "ref_url": url,
            "code_status": rec["access"], "code_url": "",
            "license": rec.get("license"), "license_url": rec.get("license_url", ""),
            "license_class": licence_class(rec.get("license")),
            "license_quote": rec.get("license_quote", ""),
            "access": rec["access"], "weights": "",
            "tags": rec["tags"], "keywords": rec["keywords"],
            "verified_on": rec["verified"]["on"],
            "license_source": rec["verified"].get("license_source", ""),
        })
    entries.sort(key=lambda e: (-(e["year"] or 0), e["name"].lower()))
    return {
        "checked_through": max(e["verified_on"] for e in entries),
        "counts": {"methods": len(db["methods"]), "software": len(db["software"]),
                   "data": len(db["databases"]), "reading": len(db["reading"])},
        "routes": [{"id": r["id"], "title": r["title"], "kind": r["kind"], "scope": r["scope"]}
                   for r in db["route_meta"].values()],
        "facets": {f: {"label": spec["label"], "terms": spec["terms"]}
                   for f, spec in db["facets"].items()},
        "entries": entries,
    }


INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Awesome AI Antibody Design</title>
<meta name="description" content="A verified catalogue of AI, physics-based and
experimental methods, software and data resources for antibody engineering.">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header>
  <h1>Awesome AI Antibody Design</h1>
  <p class="lede">A catalogue of methods, software, data resources and reading for
  antibody engineering: protein language models, geometric deep learning, diffusion and
  flow matching, structure prediction, conformational ensembles, force fields and
  molecular dynamics, classical CADD, affinity maturation, developability, humanization
  and library design. Every entry carries a resolvable identifier and the licence that
  was read at its source.</p>
  <p class="meta"><span id="counts"></span> &middot; sources checked through
  <span id="checked"></span> &middot;
  <a href="index.html">roadmap</a> &middot;
  <a href="https://github.com/JY-Bioinfo/awesome-ai-antibody-design">repository</a></p>
</header>

<main>
<section id="controls">
  <input id="q" type="search" placeholder="Search name, title, tag or keyword" autocomplete="off">
  <div id="chips"></div>
  <div id="facets"></div>
  <p class="meta"><span id="shown"></span> <button id="reset" type="button">clear filters</button></p>
</section>
<section id="results"></section>
</main>

<footer>
  <p>Catalogue text and data: CC BY 4.0. Code in <code>tools/</code>: MIT.
  Licences and access terms are recorded as stated by each source on the date shown
  and are not legal advice.</p>
</footer>
<script src="app.js"></script>
</body>
</html>
"""

STYLE_CSS = """:root{
  --ink:#000000; --paper:#FAF9F3; --panel:#ECE9E2; --accent:#0279EE;
  --lime:#75A025; --amber:#FF9400; --yellow:#E9ED4C; --pink:#FD9BED;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
  font:16px/1.6 "Liberation Sans",Arimo,Helvetica,Arial,sans-serif}
header,main,footer{max-width:1180px;margin:0 auto;padding:0 24px}
header{padding-top:48px}
h1{font-size:2.1rem;margin:0 0 8px;letter-spacing:-0.02em}
.lede{max-width:64ch;margin:0 0 10px}
.meta{color:#4a4a4a;font-size:0.85rem}
a{color:var(--accent)}
#controls{margin:28px 0 8px;padding:18px;background:var(--panel);border-radius:10px}
#q{width:100%;padding:11px 13px;font-size:1rem;border:1px solid #b9b6ae;border-radius:7px;
  background:#fff;color:var(--ink)}
#facets{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin-top:14px}
fieldset{border:0;margin:0;padding:0}
legend{font-size:0.72rem;text-transform:uppercase;letter-spacing:0.07em;color:#4a4a4a;
  margin-bottom:5px}
select{width:100%;padding:7px;border:1px solid #b9b6ae;border-radius:6px;background:#fff;
  color:var(--ink);font-size:0.9rem}
#chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:11px}
.chip{border:1px solid var(--ink);background:var(--yellow);border-radius:999px;
  padding:2px 10px;font-size:0.78rem;cursor:pointer}
button{border:1px solid var(--ink);background:#fff;border-radius:6px;padding:2px 9px;
  font-size:0.78rem;cursor:pointer}
.card{border-top:1px solid #ddd9d0;padding:16px 0}
.card:target{background:#fff;box-shadow:-14px 0 0 var(--yellow)}
.card h3{margin:0 0 3px;font-size:1.03rem}
.card h3 a{text-decoration:none}
.sub{color:#3d3d3d;font-size:0.87rem;margin:0 0 7px}
.title{color:#4a4a4a;font-size:0.85rem;margin:0 0 7px;max-width:88ch}
.badges{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.badge{font-size:0.72rem;padding:2px 8px;border-radius:999px;border:1px solid #c8c4ba;
  background:#fff;white-space:nowrap}
.badge.kind-method{background:var(--yellow)}
.badge.kind-software{background:var(--pink)}
.badge.kind-data{background:#cfe3ff}
.badge.kind-reading{background:#E9ED4C;border-color:var(--ink)}
.badge.lic-permissive{background:#e3f2cf}
.badge.lic-copyleft{background:#fff0cf}
.badge.lic-restricted{background:#ffd9d3;border-color:#c0392b}
.badge.lic-not_stated{background:#eceae4}
.tag{font-size:0.72rem;padding:1px 7px;border-radius:4px;background:#fff;border:1px solid #d6d2c8;
  cursor:pointer}
.quote{font-size:0.8rem;color:#3d3d3d;border-left:3px solid var(--lime);padding-left:9px;
  margin:8px 0 0;max-width:92ch}
footer{margin:40px 0 60px;padding-top:16px;border-top:1px solid #ddd9d0;font-size:0.8rem;
  color:#4a4a4a}
@media (prefers-color-scheme:dark){
  body{background:#111;color:#f2f0ea}
  #controls{background:#1c1c1c}
  .card:target{background:#1c1c1c}
  select,#q,button,.badge,.tag{background:#181818;color:#f2f0ea;border-color:#3a3a3a}
  .badge.kind-method,.badge.lic-permissive,.badge.lic-copyleft,.badge.lic-restricted,
  .badge.kind-software,.badge.kind-data,.badge.kind-reading,.badge.lic-not_stated{color:#111}
  .meta,.sub,.title,.quote{color:#b9b6ae}
}
"""

APP_JS = """/* Client-side filtering of site/data.json. No dependencies. */
const state = {q: "", kind: "", route: "", year: "", licence: "", access: "", code: "",
               tags: new Set()};
let DATA = null;

const el = (id) => document.getElementById(id);

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  state.q = h.get("q") || "";
  for (const k of ["kind", "route", "year", "licence", "access", "code"]) state[k] = h.get(k) || "";
  state.tags = new Set((h.get("tags") || "").split(",").filter(Boolean));
}

function writeHash() {
  const h = new URLSearchParams();
  if (state.q) h.set("q", state.q);
  for (const k of ["kind", "route", "year", "licence", "access", "code"]) {
    if (state[k]) h.set(k, state[k]);
  }
  if (state.tags.size) h.set("tags", [...state.tags].join(","));
  const s = h.toString();
  history.replaceState(null, "", s ? "#" + s : location.pathname);
}

function select(id, legend, options, value) {
  const opts = options.map(([v, label]) =>
    `<option value="${v}"${v === value ? " selected" : ""}>${label}</option>`).join("");
  return `<fieldset><legend>${legend}</legend>
    <select id="${id}"><option value="">any</option>${opts}</select></fieldset>`;
}

function renderFacets() {
  const years = [...new Set(DATA.entries.map(e => e.year).filter(Boolean))].sort((a, b) => b - a);
  /* facet terms arrive as {term: definition}; the definition becomes the tooltip. */
  const tagOptions = Object.entries(DATA.facets).map(([f, spec]) =>
    `<optgroup label="${spec.label}">` +
    Object.entries(spec.terms).map(([t, why]) =>
      `<option value="${t}" title="${(why || "").replace(/"/g, "&quot;")}">${t}</option>`)
      .join("") + "</optgroup>").join("");
  el("facets").innerHTML =
    select("f-kind", "collection", [["method", "methods"], ["software", "software"],
                                    ["data", "data resources"],
                                    ["reading", "books, reviews and courses"]], state.kind) +
    select("f-route", "route", DATA.routes.map(r => [r.id, r.title]), state.route) +
    select("f-year", "year", years.map(y => [y, y]), state.year) +
    select("f-licence", "licence", [["permissive", "permissive"], ["copyleft", "copyleft"],
      ["restricted", "non-commercial or academic only"], ["other", "other stated licence"],
      ["not_stated", "no licence stated"]], state.licence) +
    select("f-access", "access", [["open", "open"], ["academic_free", "academic free"],
      ["registration", "registration"], ["request", "on request"],
      ["paywalled", "paywalled"], ["commercial", "commercial"]], state.access) +
    select("f-code", "code", [["open", "open"], ["partial", "partial"], ["none", "none"],
      ["unknown", "unknown"]], state.code) +
    `<fieldset><legend>add tag</legend><select id="f-tag"><option value="">any</option>
      ${tagOptions}</select></fieldset>`;

  el("f-kind").onchange = (e) => { state.kind = e.target.value; apply(); };
  el("f-route").onchange = (e) => { state.route = e.target.value; apply(); };
  el("f-year").onchange = (e) => { state.year = e.target.value; apply(); };
  el("f-licence").onchange = (e) => { state.licence = e.target.value; apply(); };
  el("f-access").onchange = (e) => { state.access = e.target.value; apply(); };
  el("f-code").onchange = (e) => { state.code = e.target.value; apply(); };
  el("f-tag").onchange = (e) => {
    if (e.target.value) state.tags.add(e.target.value);
    e.target.value = "";
    apply();
  };
}

function renderChips() {
  el("chips").innerHTML = [...state.tags]
    .map(t => `<span class="chip" data-tag="${t}">${t} &times;</span>`).join("");
  el("chips").querySelectorAll(".chip").forEach(c =>
    c.onclick = () => { state.tags.delete(c.dataset.tag); apply(); });
}

function matches(e) {
  if (state.kind && e.kind !== state.kind) return false;
  if (state.route && !(e.routes || []).includes(state.route)) return false;
  if (state.year && String(e.year) !== state.year) return false;
  if (state.licence && e.license_class !== state.licence) return false;
  if (state.access && (e.access || e.venue_type) !== state.access) return false;
  if (state.code && e.code_status !== state.code) return false;
  for (const t of state.tags) if (!e.tags.includes(t)) return false;
  if (state.q) {
    const hay = [e.name, e.title, e.venue, e.id, e.ref, ...e.tags, ...e.keywords]
      .join(" ").toLowerCase();
    if (!state.q.toLowerCase().split(/\\s+/).every(w => hay.includes(w))) return false;
  }
  return true;
}

/* Licence class must never be carried by colour alone: a restricted licence is
   also labelled in words, so the badge reads the same without colour vision. */
const LIC_NOTE = {restricted: " \\u00b7 non-commercial"};

function card(e) {
  const lic = (e.license || "no licence stated") + (LIC_NOTE[e.license_class] || "");
  const licTitle = {permissive: "permissive licence", copyleft: "copyleft licence",
                    restricted: "licence withholds commercial use",
                    not_stated: "no licence stated at the source",
                    other: "stated licence, other category"}[e.license_class] || "";
  const licBadge = e.license_url
    ? `<a class="badge lic-${e.license_class}" title="${licTitle}" href="${e.license_url}">${lic}</a>`
    : `<span class="badge lic-${e.license_class}" title="${licTitle}">${lic}</span>`;
  const kindLabel = {method: "method", software: "software", data: "data",
                     reading: "reading"}[e.kind];
  const bits = [`<span class="badge kind-${e.kind}">${kindLabel}</span>`];
  if (e.resource_type) bits.push(`<span class="badge">${e.resource_type}</span>`);
  if (e.year) bits.push(`<span class="badge">${e.year}</span>`);
  if (e.kind === "method") bits.push(`<span class="badge">code: ${e.code_status}</span>`);
  else bits.push(`<span class="badge">access: ${e.access || e.venue_type}</span>`);
  if (e.weights) bits.push(`<span class="badge">weights: ${e.weights}</span>`);
  bits.push(licBadge);
  bits.push(`<span class="badge">checked ${e.verified_on}</span>`);
  const links = [];
  if (e.ref_url) links.push(`<a href="${e.ref_url}">${e.ref}</a>`);
  if (e.code_url && e.code_url !== e.ref_url) links.push(`<a href="${e.code_url}">code</a>`);
  /* An entry outside the protein domain is here because protein work descends from it,
     so the descendants it names are shown as links to their own cards. */
  const kids = (e.lineage_children || []);
  const lineage = kids.length
    ? `<p class="sub">used in this catalogue by ` +
      kids.map(k => `<a href="#${k}">${k}</a>`).join(", ") + `</p>`
    : "";
  return `<article class="card" id="${e.id}">
    <h3><a href="#${e.id}">${e.name}</a></h3>
    <p class="sub">${e.venue || ""}${e.routes.length ? " &middot; " + e.routes.join(", ") : ""}
      ${links.length ? " &middot; " + links.join(" &middot; ") : ""}</p>
    ${e.title ? `<p class="title">${e.title}</p>` : ""}
    ${lineage}
    <div class="badges">${bits.join("")}</div>
    <div class="badges" style="margin-top:6px">
      ${e.tags.map(t => `<span class="tag" data-tag="${t}">${t}</span>`).join("")}</div>
    ${e.license_quote ? `<p class="quote">${e.license_quote}</p>` : ""}
  </article>`;
}

function apply() {
  const hits = DATA.entries.filter(matches);
  el("results").innerHTML = hits.map(card).join("") ||
    "<p class='meta'>No entry matches these filters.</p>";
  el("shown").textContent = `${hits.length} of ${DATA.entries.length} entries shown.`;
  el("results").querySelectorAll(".tag").forEach(t =>
    t.onclick = () => { state.tags.add(t.dataset.tag); apply(); });
  renderChips();
  writeHash();
}

fetch("data.json").then(r => r.json()).then(d => {
  DATA = d;
  el("counts").textContent =
    `${d.counts.methods} methods, ${d.counts.software} software, ${d.counts.data} data resources, `
    + `${d.counts.reading} books, reviews and courses`;
  el("checked").textContent = d.checked_through;
  readHash();
  el("q").value = state.q;
  renderFacets();
  apply();
  el("q").oninput = (e) => { state.q = e.target.value; apply(); };
  el("reset").onclick = () => {
    Object.assign(state, {q: "", kind: "", route: "", year: "", licence: "", access: "",
                          code: "", tags: new Set()});
    el("q").value = "";
    renderFacets();
    apply();
  };
  const anchor = location.hash.replace("#", "");
  if (anchor && !anchor.includes("=")) document.getElementById(anchor)?.scrollIntoView();
});
"""


def build(db: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "data.json").write_text(
        json.dumps(payload(db), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "catalogue.html").write_text(INDEX_HTML, encoding="utf-8")
    (out / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (out / "app.js").write_text(APP_JS, encoding="utf-8")
    import build_roadmap
    build_roadmap.build(db, out)
