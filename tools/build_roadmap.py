#!/usr/bin/env python3
"""Generate the roadmap view: site/roadmap.json, index.html, roadmap.js, roadmap.css.

The roadmap is the landing page (site/index.html); the searchable catalogue lives at
site/catalogue.html.

The roadmap is a swimlane timeline. One lane per route, lanes grouped into the seven
stages declared in schemas/taxonomy.yaml, x axis by publication year, one dot per method
entry, and one curve per `lineage_children` edge so a technique can be followed from the
paper that originated it to the antibody work that inherited it.

Everything here is derived from the data layer. A new entry appears on the roadmap because
its route has a stage; nothing about the layout is hand maintained, and no ordering in the
output expresses preference or quality: lanes follow the taxonomy, dots follow the year.

No build timestamp is written, so an unchanged data layer produces an unchanged file.
"""
from __future__ import annotations

import json
from pathlib import Path

ANTIBODY_TAGS = {"antibody", "nanobody_vhh", "tcr"}
COMPRESSED_BEFORE = 2013  # classical force fields and numbering rules cluster in 1970-2005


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
    methods = [rec for _, rec in db["methods"]]
    by_id = {rec["id"]: rec for rec in methods}
    stage_of = {rid: meta["stage"] for rid, meta in db["route_meta"].items()}

    nodes = []
    for rec in sorted(methods, key=lambda r: (r["year"], r["name"].lower())):
        label, url = ref(rec["paper"])
        code = rec.get("code", {})
        nodes.append({
            "id": rec["id"], "name": rec["name"], "year": rec["year"],
            "route": rec["route"], "stage": stage_of[rec["route"]],
            "antibody_anchored": bool(ANTIBODY_TAGS & set(rec["tags"])),
            "venue": rec["venue"], "venue_type": rec["venue_type"],
            "title": rec["paper"].get("title", ""),
            "ref": label, "ref_url": url,
            "license": code.get("license"), "code_status": code.get("status", "unknown"),
            "tags": rec["tags"],
        })

    edges = [{"from": rec["id"], "to": child}
             for rec in sorted(methods, key=lambda r: r["id"])
             for child in rec.get("lineage_children", []) if child in by_id]

    counts: dict[str, dict[str, int]] = {
        r: {"methods": 0, "software": 0, "data": 0, "reading": 0} for r in db["routes"]}
    for rec in methods:
        counts[rec["route"]]["methods"] += 1
    for _, rec in db["software"]:
        for r in rec["routes"]:
            counts[r]["software"] += 1
    for _, rec in db["databases"]:
        # A data resource has no route of its own; it is counted once for every route it is
        # linked into through `related_methods`.
        routes = {by_id[r]["route"] for r in rec.get("related_methods", []) if r in by_id}
        for route in routes:
            counts[route]["data"] += 1
    for _, rec in db["reading"]:
        for r in rec["covers"]:
            counts[r]["reading"] += 1

    lanes = []
    for rid in db["routes"]:
        years = [n["year"] for n in nodes if n["route"] == rid]
        meta = db["route_meta"][rid]
        lanes.append({"route": rid, "title": meta["title"], "kind": meta["kind"],
                      "stage": meta["stage"], "counts": counts[rid],
                      "year_min": min(years) if years else None,
                      "year_max": max(years) if years else None})

    stages = [{"id": s["id"], "title": s["title"], "order": s["order"],
               "routes": [r for r in db["routes"] if stage_of[r] == s["id"]]}
              for s in sorted(db["stages"], key=lambda s: s["order"])]

    year_min = min(n["year"] for n in nodes)
    year_max = max(n["year"] for n in nodes)
    return {
        "stages": stages,
        "lanes": lanes,
        "axis": {"compressed_before": COMPRESSED_BEFORE, "year_min": year_min,
                 "year_max": year_max,
                 "years": list(range(COMPRESSED_BEFORE, year_max + 1))},
        "nodes": nodes,
        "edges": edges,
    }


ROADMAP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Roadmap - Awesome AI Antibody Design</title>
<meta name="description" content="Swimlane roadmap of AI, physics-based and experimental
antibody engineering methods: one lane per technical route, dots by year, curves showing
which work each technique descends from.">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="roadmap.css">
</head>
<body>
<header>
  <h1>Roadmap</h1>
  <p class="lede">Every method entry placed on its technical route and its publication
  year. Lanes are grouped into the stages a project meets them in, from the
  representations and generative frameworks the field builds on, through structure,
  physics and design, to developability and evaluation. A curve joins a work to the
  entries here that inherit its technique.</p>
  <p class="meta"><span id="rm-counts"></span> &middot;
  <a href="catalogue.html">catalogue and search</a> &middot;
  <a href="https://github.com/JY-Bioinfo/awesome-ai-antibody-design">repository</a></p>
</header>

<main>
<section id="rm-controls">
  <input id="rm-q" type="search" placeholder="Search name, tag or keyword" autocomplete="off">
  <div id="rm-stage-filters"></div>
  <p class="meta rm-row">
    <label><input type="checkbox" id="rm-ab-only"> antibody-anchored entries only</label>
    <label>from <select id="rm-from"></select></label>
    <span id="rm-shown"></span>
    <button id="rm-reset" type="button">clear</button>
  </p>
</section>

<section id="rm-plot-wrap">
  <div id="rm-plot"></div>
  <aside id="rm-detail"><p class="meta">Select a dot to see the entry, its ancestors and
  the entries that inherit from it.</p></aside>
</section>

<section id="rm-legend"></section>

<section id="rm-index">
  <h2>Staged index</h2>
  <div id="rm-index-body"></div>
</section>
</main>

<footer>
  <p>Catalogue text and data: CC BY 4.0. Code in <code>tools/</code>: MIT.
  Lanes and stages come from <code>schemas/taxonomy.yaml</code>; positions come from the
  publication year in the data. Nothing on this page is a ranking.</p>
</footer>
<script src="roadmap.js"></script>
</body>
</html>
"""

ROADMAP_CSS = """/* Roadmap view. Loaded after style.css, which carries the shared shell.
   The plot is drawn as SVG, so its colours come from variables here rather than from the
   markup: that is what lets one dark-mode block re-theme the whole timeline. */
:root{--rm-plot:#ffffff; --rm-band:#faf9f3; --rm-band-alt:#f2efe7; --rm-hollow:#ffffff;
  --rm-ink:#000000; --rm-muted:#4a4a4a; --rm-grid:#ece9e2; --rm-rule:#ded9cf;
  --rm-edge:#8a8a8a; --rm-field:#ffffff; --rm-border:#b9b6ae;
  --rm-compressed:rgba(0,0,0,0.045)}
#rm-controls{margin:24px 0 10px;padding:16px 18px;background:var(--panel);border-radius:10px}
#rm-q{width:100%;padding:10px 12px;font-size:1rem;border:1px solid var(--rm-border);
  border-radius:7px;background:var(--rm-field);color:var(--ink)}
.rm-row{display:flex;flex-wrap:wrap;align-items:center;gap:7px 18px;margin:10px 0 0}
.rm-row label{display:inline-flex;align-items:center;gap:6px}
#rm-from{width:auto;min-width:9em}
#rm-stage-filters{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 6px}
#rm-stage-filters label{display:inline-flex;align-items:center;gap:6px;font-size:0.82rem;
  padding:4px 9px;border:1px solid var(--rm-border);border-radius:999px;
  background:var(--rm-field);color:var(--ink);cursor:pointer}
#rm-stage-filters .sw{width:10px;height:10px;border-radius:50%;display:inline-block}
header,main,footer{max-width:1660px}
#rm-plot-wrap{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:18px;margin-top:8px;
  align-items:start}
#rm-plot{overflow-x:auto;background:var(--rm-plot);border:1px solid var(--rm-rule);
  border-radius:10px}
#rm-plot svg{display:block;margin:0 auto}
#rm-detail{background:var(--panel);border-radius:10px;padding:16px;position:sticky;top:16px;
  max-height:78vh;overflow:auto}
#rm-detail h3{margin:0 0 4px;font-size:1.02rem}
#rm-detail dl{margin:10px 0 0;font-size:0.85rem}
#rm-detail dt{color:#4a4a4a;text-transform:uppercase;font-size:0.68rem;letter-spacing:0.06em;
  margin-top:9px}
#rm-detail dd{margin:2px 0 0}
#rm-detail ul{margin:4px 0 0;padding-left:18px;font-size:0.85rem}
.rm-tag{display:inline-block;font-size:0.72rem;background:#fff;border:1px solid #cfcabf;
  border-radius:999px;padding:1px 8px;margin:2px 3px 0 0}
.lane-band{fill:var(--rm-band)}
.lane-band.alt{fill:var(--rm-band-alt)}
.lane-label{font-size:11.5px;fill:var(--rm-ink)}
.lane-count{font-size:10px;fill:var(--rm-muted)}
.stage-label{font-size:11px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;
  fill:var(--rm-muted)}
.stage-rule{stroke:var(--rm-rule);stroke-width:1}
.axis-line{stroke:var(--rm-border);stroke-width:1}
.axis-tick{font-size:10px;fill:var(--rm-muted)}
.axis-grid{stroke:var(--rm-grid);stroke-width:1}
.compressed-band{fill:var(--rm-compressed)}
.compressed-edge{stroke:var(--rm-rule);stroke-width:1;stroke-dasharray:3 3}
.axis-break{stroke:var(--rm-border);stroke-width:1.2;fill:none}
.axis-break-mask{fill:var(--rm-plot)}
.edge{fill:none;stroke:var(--rm-edge);stroke-width:0.8;opacity:0.26}
.edge.up{stroke:var(--accent);stroke-width:1.6;opacity:0.95}
.edge.down{stroke:var(--amber);stroke-width:1.6;opacity:0.95}
.node{cursor:pointer;stroke-width:1.4}
.node.hollow,.key-hollow{fill:var(--rm-hollow)}
.key-filled{fill:var(--rm-ink);stroke:var(--rm-ink)}
.key-hollow{stroke:var(--rm-ink)}
.node.sel{stroke:var(--rm-ink);stroke-width:2.4}
.dim{opacity:0.12}
#rm-legend{margin-top:14px;font-size:0.82rem;color:#4a4a4a}
#rm-legend .key{display:inline-flex;align-items:center;gap:6px;margin-right:16px}
#rm-index{margin:26px 0 40px}
#rm-index h2{font-size:1.15rem}
#rm-index details{background:var(--panel);border-radius:9px;padding:10px 14px;margin-bottom:8px}
#rm-index summary{cursor:pointer;font-weight:700}
#rm-index h4{margin:12px 0 2px;font-size:0.9rem}
#rm-index ol{margin:0;padding-left:22px;font-size:0.86rem;columns:2;column-gap:26px}
@media (prefers-color-scheme:dark){
  :root{--rm-plot:#151515; --rm-band:#161616; --rm-band-alt:#1e1e1e; --rm-hollow:#151515;
    --rm-ink:#f2f0ea; --rm-muted:#b9b6ae; --rm-grid:#262626; --rm-rule:#333;
    --rm-edge:#9a9a9a; --rm-field:#181818; --rm-border:#3a3a3a;
    --rm-compressed:rgba(255,255,255,0.05)}
  #rm-controls,#rm-detail,#rm-index details{background:#1c1c1c}
  #rm-from,#rm-q,#rm-stage-filters label{background:#181818;color:#f2f0ea;border-color:#3a3a3a}
  .rm-tag{background:#181818;color:#f2f0ea;border-color:#3a3a3a}
  #rm-legend,#rm-detail dt{color:#b9b6ae}
}
@media (max-width:1620px){
  #rm-plot-wrap{grid-template-columns:1fr}
  #rm-detail{position:static;max-height:none}
}
@media (max-width:900px){
  #rm-plot-wrap{grid-template-columns:1fr}
  #rm-detail{position:static;max-height:none}
  #rm-index ol{columns:1}
}
"""

ROADMAP_JS = """/* Swimlane roadmap over site/roadmap.json. No dependencies. */
const STAGE_COLOUR = {
  foundational_representations: "#0279EE",
  sequence_pretraining: "#75A025",
  structure_and_ensembles: "#FF9400",
  physics_and_sampling: "#8C6BB1",
  design_and_interface: "#D81B60",
  developability_and_translation: "#00838F",
  evaluation: "#5D4037",
};
const LANE_H = 36, LABEL_W = 246, PAD_L = 14, PAD_T = 16, COMPRESSED_W = 112,
      YEAR_W = 60, STAGE_H = 24, AXIS_H = 34, DOT_DX = 10.4, DOT_DY = 10.6;

let RM = null, SEL = null;
const state = {q: "", stages: new Set(), abOnly: false, from: null};
const el = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g,
  (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

function laneRows() {
  const rows = [];
  for (const st of RM.stages) {
    rows.push({stage: st});
    for (const r of st.routes) rows.push({lane: RM.lanes.find((l) => l.route === r)});
  }
  return rows;
}

function xOf(year) {
  const a = RM.axis;
  if (year < a.compressed_before) {
    const span = Math.max(1, a.compressed_before - a.year_min);
    return PAD_L + LABEL_W + 22 + ((year - a.year_min) / span) * COMPRESSED_W;
  }
  return PAD_L + LABEL_W + 22 + COMPRESSED_W + (year - a.compressed_before + 0.5) * YEAR_W;
}

function matches(n) {
  if (state.stages.size && !state.stages.has(n.stage)) return false;
  if (state.abOnly && !n.antibody_anchored) return false;
  if (state.from && n.year < state.from) return false;
  const q = state.q.trim().toLowerCase();
  if (!q) return true;
  return (n.name + " " + n.id + " " + n.title + " " + n.tags.join(" ")).toLowerCase()
    .includes(q);
}

function layout() {
  const rows = laneRows();
  const y = {}, bands = [];
  let cur = PAD_T, alt = 0;
  for (const row of rows) {
    if (row.stage) { row._y = cur + STAGE_H - 8; cur += STAGE_H; continue; }
    y[row.lane.route] = cur + LANE_H / 2;
    bands.push({route: row.lane.route, top: cur, alt: alt++ % 2});
    cur += LANE_H;
  }
  return {rows, y, bands, height: cur + AXIS_H};
}

/* Same lane, same year: fan the dots vertically so none is hidden. */
function place(nodes, y) {
  /* A busy lane-year (13 language models landed in 2024) has to stay clickable, so the
     dots are packed on a grid inside the year cell: up to three rows, then columns
     spread symmetrically about the year tick. No dot ever covers another. */
  const total = {};
  for (const n of nodes) {
    const key = n.route + ":" + n.year;
    total[key] = (total[key] || 0) + 1;
  }
  const seen = {}, out = [];
  for (const n of nodes) {
    const key = n.route + ":" + n.year;
    const i = (seen[key] = (seen[key] || 0) + 1) - 1;
    const rows = Math.min(3, total[key]), cols = Math.ceil(total[key] / rows);
    const row = i % rows, col = Math.floor(i / rows);
    out.push({n,
      cx: xOf(n.year) + (col - (cols - 1) / 2) * DOT_DX,
      cy: y[n.route] + (row - (rows - 1) / 2) * DOT_DY});
  }
  return out;
}

function relatives(id) {
  const up = new Set(), down = new Set();
  const walk = (start, key, other, into) => {
    const q = [start];
    while (q.length) {
      const cur = q.pop();
      for (const e of RM.edges) {
        if (e[key] === cur && !into.has(e[other])) { into.add(e[other]); q.push(e[other]); }
      }
    }
  };
  walk(id, "to", "from", up);
  walk(id, "from", "to", down);
  return {up, down};
}

function draw() {
  const {rows, y, bands, height} = layout();
  const width = xOf(RM.axis.year_max) + 44;
  const shown = RM.nodes.filter(matches);
  const pos = place(shown, y);
  const at = {};
  for (const p of pos) at[p.n.id] = p;
  const rel = SEL ? relatives(SEL) : null;

  const parts = [];
  parts.push(`<svg viewBox="0 0 ${Math.round(width)} ${Math.round(height)}"
    width="${Math.round(width)}" height="${Math.round(height)}" role="img"
    aria-label="Roadmap swimlanes">`);

  for (const b of bands) {
    parts.push(`<rect class="lane-band${b.alt ? " alt" : ""}" x="${PAD_L}" y="${b.top}"
      width="${width - PAD_L - 12}" height="${LANE_H}"></rect>`);
  }
  const bx = PAD_L + LABEL_W + 22 + COMPRESSED_W;   // where compressed time ends
  const plx = PAD_L + LABEL_W + 8;                  // left edge of the plot area
  parts.push(`<rect class="compressed-band" x="${plx}" y="${PAD_T}"
    width="${bx - plx}" height="${height - AXIS_H - PAD_T}"></rect>`);
  parts.push(`<line class="compressed-edge" x1="${bx}" y1="${PAD_T}" x2="${bx}"
    y2="${height - AXIS_H}"></line>`);
  for (const yr of RM.axis.years) {
    parts.push(`<line class="axis-grid" x1="${xOf(yr)}" y1="${PAD_T}" x2="${xOf(yr)}"
      y2="${height - AXIS_H}"></line>`);
  }
  for (const row of rows) {
    if (row.stage) {
      parts.push(`<text class="stage-label" x="${PAD_L + 2}" y="${row._y}">${
        esc(row.stage.title)}</text>`);
      parts.push(`<line class="stage-rule" x1="${PAD_L}" y1="${row._y + 5}"
        x2="${width - 12}" y2="${row._y + 5}"></line>`);
      continue;
    }
    const l = row.lane, ly = y[l.route];
    parts.push(`<text class="lane-label" x="${PAD_L + 12}" y="${ly - 1}">${esc(l.title)}</text>`);
    parts.push(`<text class="lane-count" x="${PAD_L + 12}" y="${ly + 11}">${
      l.counts.methods} methods &#183; ${l.counts.software} software &#183; ${
      l.counts.reading} reading</text>`);
  }

  for (const e of RM.edges) {
    const a = at[e.from], b = at[e.to];
    if (!a || !b) continue;
    let cls = "edge";
    if (rel) {
      const onUp = (e.to === SEL || rel.up.has(e.to)) && (e.from === SEL || rel.up.has(e.from));
      const onDown = (e.from === SEL || rel.down.has(e.from)) &&
                     (e.to === SEL || rel.down.has(e.to));
      cls += onUp ? " up" : onDown ? " down" : " dim";
    }
    const dx = Math.max(28, Math.abs(b.cx - a.cx) * 0.45);
    parts.push(`<path class="${cls}" d="M${a.cx.toFixed(1)} ${a.cy.toFixed(1)}
      C${(a.cx + dx).toFixed(1)} ${a.cy.toFixed(1)} ${(b.cx - dx).toFixed(1)}
      ${b.cy.toFixed(1)} ${b.cx.toFixed(1)} ${b.cy.toFixed(1)}"></path>`);
  }

  for (const p of pos) {
    const c = STAGE_COLOUR[p.n.stage] || "#000";
    const near = !rel || p.n.id === SEL || rel.up.has(p.n.id) || rel.down.has(p.n.id);
    parts.push(`<circle class="node${p.n.antibody_anchored ? "" : " hollow"}${
      p.n.id === SEL ? " sel" : ""}${near ? "" : " dim"}"
      data-node="${p.n.id}" cx="${p.cx.toFixed(1)}" cy="${p.cy.toFixed(1)}" r="5"
      fill="${c}" stroke="${c}"><title>${
      esc(p.n.name)} (${p.n.year})</title></circle>`);
  }

  const ay = height - AXIS_H + 12;
  parts.push(`<line class="axis-line" x1="${plx}" y1="${ay - 8}"
    x2="${width - 12}" y2="${ay - 8}"></line>`);
  parts.push(`<rect class="axis-break-mask" x="${bx - 5}" y="${ay - 13}" width="10"
    height="10"></rect>`);
  parts.push(`<path class="axis-break" d="M${bx - 5} ${ay - 4} L${bx - 1} ${ay - 12}
    M${bx + 1} ${ay - 4} L${bx + 5} ${ay - 12}"></path>`);
  parts.push(`<text class="axis-tick" x="${xOf(RM.axis.year_min)}" y="${ay + 6}"
    text-anchor="middle">${RM.axis.year_min}</text>`);
  parts.push(`<text class="axis-tick" x="${xOf(RM.axis.compressed_before - 1)}" y="${ay + 6}"
    text-anchor="middle">${RM.axis.compressed_before - 1}</text>`);
  for (const yr of RM.axis.years) {
    if (yr % 2 && yr !== RM.axis.year_max) continue;
    parts.push(`<text class="axis-tick" x="${xOf(yr)}" y="${ay + 6}"
      text-anchor="middle">${yr}</text>`);
  }
  parts.push("</svg>");
  el("rm-plot").innerHTML = parts.join("");
  el("rm-shown").textContent = `${shown.length} of ${RM.nodes.length} method entries shown`;

  for (const c of el("rm-plot").querySelectorAll("[data-node]")) {
    c.addEventListener("click", () => {
      SEL = SEL === c.dataset.node ? null : c.dataset.node;
      draw();
      detail();
    });
  }
}

function detail() {
  const box = el("rm-detail");
  if (!SEL) {
    box.innerHTML = `<p class="meta">Select a dot to see the entry, its ancestors and
      the entries that inherit from it.</p>`;
    return;
  }
  const n = RM.nodes.find((x) => x.id === SEL);
  const lane = RM.lanes.find((l) => l.route === n.route);
  const stage = RM.stages.find((s) => s.id === n.stage);
  const {up, down} = relatives(SEL);
  const list = (ids) => ids.length
    ? `<ul>${ids.map((i) => {
        const m = RM.nodes.find((x) => x.id === i);
        return `<li>${esc(m ? m.name : i)}${m ? ` (${m.year})` : ""}</li>`;
      }).join("")}</ul>`
    : `<p class="meta">none recorded</p>`;
  box.innerHTML = `
    <h3 data-roadmap-entry="${esc(n.id)}">${esc(n.name)}</h3>
    <p class="meta">${n.year} &#183; ${esc(n.venue)} (${esc(n.venue_type)})</p>
    <dl>
      <dt>route</dt><dd>${esc(lane.title)}</dd>
      <dt>stage</dt><dd>${esc(stage.title)}</dd>
      <dt>title</dt><dd>${esc(n.title)}</dd>
      <dt>identifier</dt><dd>${n.ref_url
        ? `<a href="${esc(n.ref_url)}">${esc(n.ref)}</a>` : esc(n.ref)}</dd>
      <dt>code</dt><dd>${esc(n.code_status)}${n.license ? ` &#183; ${esc(n.license)}` : ""}</dd>
      <dt>tags</dt><dd>${n.tags.map((t) => `<span class="rm-tag">${esc(t)}</span>`).join("")}</dd>
      <dt>descends from</dt><dd>${list([...up])}</dd>
      <dt>inherited by</dt><dd>${list([...down])}</dd>
    </dl>
    <p class="meta"><a href="catalogue.html#q=${encodeURIComponent(n.id)}">open in catalogue</a></p>`;
}

function controls() {
  el("rm-stage-filters").innerHTML = RM.stages.map((s) =>
    `<label><input type="checkbox" data-stage="${s.id}"><span class="sw"
      style="background:${STAGE_COLOUR[s.id] || "#000"}"></span>${esc(s.title)}</label>`).join("");
  for (const box of el("rm-stage-filters").querySelectorAll("[data-stage]")) {
    box.addEventListener("change", () => {
      box.checked ? state.stages.add(box.dataset.stage) : state.stages.delete(box.dataset.stage);
      draw();
    });
  }
  const from = el("rm-from");
  const years = [...new Set(RM.nodes.map((n) => n.year))].sort((a, b) => a - b);
  from.innerHTML = `<option value="">any year</option>` +
    years.map((y) => `<option value="${y}">${y}</option>`).join("");
  from.addEventListener("change", () => {
    state.from = from.value ? Number(from.value) : null;
    draw();
  });
  el("rm-q").addEventListener("input", () => { state.q = el("rm-q").value; draw(); });
  el("rm-ab-only").addEventListener("change", () => {
    state.abOnly = el("rm-ab-only").checked;
    draw();
  });
  el("rm-reset").addEventListener("click", () => {
    state.q = ""; state.stages.clear(); state.abOnly = false; state.from = null; SEL = null;
    el("rm-q").value = ""; el("rm-ab-only").checked = false; from.value = "";
    for (const b of el("rm-stage-filters").querySelectorAll("[data-stage]")) b.checked = false;
    draw();
    detail();
  });
  el("rm-legend").innerHTML =
    `<span class="key"><svg width="14" height="14"><circle class="key-filled" cx="7" cy="7"
      r="5"></circle></svg>antibody, nanobody or TCR data</span>
     <span class="key"><svg width="14" height="14"><circle class="key-hollow" cx="7" cy="7"
      r="5"></circle></svg>general protein or general machine learning</span>
     <span class="key"><svg width="26" height="10"><path d="M1 5 C9 5 17 5 25 5" fill="none"
      stroke="#0279EE" stroke-width="1.6"></path></svg>ancestors of the selected entry</span>
     <span class="key"><svg width="26" height="10"><path d="M1 5 C9 5 17 5 25 5" fill="none"
      stroke="#FF9400" stroke-width="1.6"></path></svg>entries inheriting from it</span>
     <span class="key"><svg width="18" height="12"><path class="axis-break" d="M4 10 L8 2
      M10 10 L14 2"></path></svg>axis break: the shaded band holds every year before ${
      RM.axis.compressed_before} in one column, so spacing left of it is not to scale</span>`;
}

function stagedIndex() {
  el("rm-index-body").innerHTML = RM.stages.map((s) => {
    const lanes = s.routes.map((r) => {
      const lane = RM.lanes.find((l) => l.route === r);
      const items = RM.nodes.filter((n) => n.route === r)
        .sort((a, b) => a.year - b.year || a.name.localeCompare(b.name))
        .map((n) => `<li><a href="catalogue.html#q=${encodeURIComponent(n.id)}">${esc(n.name)}</a>
          <span class="meta">${n.year}</span></li>`).join("");
      return `<h4>${esc(lane.title)}</h4><ol>${items}</ol>`;
    }).join("");
    return `<details><summary>${s.order}. ${esc(s.title)}</summary>${lanes}</details>`;
  }).join("");
}

document.addEventListener("DOMContentLoaded", async () => {
  RM = await (await fetch("roadmap.json")).json();
  const c = RM.lanes.reduce((a, l) => a + l.counts.methods, 0);
  el("rm-counts").textContent =
    `${c} method entries &#183; ${RM.edges.length} lineage edges &#183; ${RM.lanes.length} routes`
      .replace(/&#183;/g, "\\u00b7");
  controls();
  draw();
  detail();
  stagedIndex();
});
"""


def build(db: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "roadmap.json").write_text(
        json.dumps(payload(db), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "index.html").write_text(ROADMAP_HTML, encoding="utf-8")
    (out / "roadmap.css").write_text(ROADMAP_CSS, encoding="utf-8")
    (out / "roadmap.js").write_text(ROADMAP_JS, encoding="utf-8")
