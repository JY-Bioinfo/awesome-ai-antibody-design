/* Client-side filtering of site/data.json. No dependencies. */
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
    if (!state.q.toLowerCase().split(/\s+/).every(w => hay.includes(w))) return false;
  }
  return true;
}

/* Licence class must never be carried by colour alone: a restricted licence is
   also labelled in words, so the badge reads the same without colour vision. */
const LIC_NOTE = {restricted: " \u00b7 non-commercial"};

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
