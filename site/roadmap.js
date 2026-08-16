/* Swimlane roadmap over site/roadmap.json. No dependencies. */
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
      .replace(/&#183;/g, "\u00b7");
  controls();
  draw();
  detail();
  stagedIndex();
});
