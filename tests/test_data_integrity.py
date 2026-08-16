"""Integrity gates for the catalogue.

These tests are the editorial policy in executable form. They check three kinds of thing:

  * the data layer is well formed and internally consistent;
  * the generated views (docs/, data/index.json, site/, the README counts block) are in
    sync with the data layer;
  * nothing that must not be published has crept in -- non-English text, references to
    private material, or fields that would turn a record into a judgement.

Run with: python3 -m pytest tests/ -q
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import jsonschema
import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build as B  # noqa: E402
import build_roadmap  # noqa: E402
import build_site  # noqa: E402
import canonical  # noqa: E402
import leak_guard  # noqa: E402

# Fields that would turn a record from a fact into an opinion, plus bookkeeping fields
# that go stale the moment they are written.
FORBIDDEN_FIELDS = {
    "key_point", "takeaway", "caveat", "caveats", "caveat_refs", "description", "summary",
    "notes", "note", "comment", "opinion", "rating", "score", "tier", "rank", "skills",
    "difficulty", "recommendation", "benchmarks", "validation", "task", "input", "compute",
    "added", "updated", "contributor", "terms_note", "publication_note", "licensing_note",
    "digest", "index", "topics",
    # the reading collection is coverage only: no abstract, no advice, no reading order
    "abstract", "summary_zh", "recommended_for", "reading_order", "prerequisites",
    "level", "audience", "why_read",
}

TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".json", ".py", ".txt", ".cff", ".html", ".css", ".js"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "build", "node_modules"}

# Sources that publish over plain http. Recorded as the source serves them rather than
# silently upgraded, so the value still matches what was read.
HTTP_ALLOWED = {
    "http://www.abybank.org/abdb/",
    "http://www.abysis.org/",
    "http://creativecommons.org/licenses/by/4.0/",
}


@pytest.fixture(scope="module")
def db():
    return B.load_all()


COLLECTIONS = (("methods", "method"), ("software", "software"),
               ("databases", "database"), ("reading", "reading"))

DATA_DIRS = {"method": "data/methods", "software": "data/software",
             "database": "data/databases", "reading": "data/reading"}


@pytest.fixture(scope="module")
def records(db):
    """(kind, path, record) for every record in the catalogue."""
    out = []
    for kind, key in COLLECTIONS:
        out.extend((key, path, rec) for path, rec in db[kind])
    return out


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or any(p in SKIP_DIRS for p in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            yield path


# ------------------------------------------------------------------ schemas and vocabulary
def test_schemas_are_valid_json_schema():
    for name in canonical.KINDS:
        schema = json.loads((ROOT / f"schemas/{name}.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft7Validator.check_schema(schema)
        assert schema.get("additionalProperties") is False, f"{name}: must reject extra fields"


def test_every_record_validates_against_its_schema(records):
    validators = {
        kind: jsonschema.Draft7Validator(
            json.loads((ROOT / f"schemas/{kind}.schema.json").read_text(encoding="utf-8")))
        for kind in canonical.KINDS
    }
    bad = [f"{path.name}:{rec.get('id')}: {'/'.join(map(str, e.path))}: {e.message}"
           for kind, path, rec in records for e in validators[kind].iter_errors(rec)]
    assert not bad, "\n".join(bad)


def test_controlled_vocabulary_is_well_formed():
    doc = yaml.safe_load((ROOT / "schemas/keywords.yaml").read_text(encoding="utf-8"))
    seen = {}
    for facet, spec in doc["facets"].items():
        assert spec["label"], f"{facet}: needs a label"
        assert spec["terms"] == sorted(set(spec["terms"])) or len(set(spec["terms"])) == len(spec["terms"]), \
            f"{facet}: duplicate terms"
        for term in spec["terms"]:
            assert re.fullmatch(r"[a-z0-9][a-z0-9_]*", term), f"{facet}: bad term {term!r}"
            assert term not in seen, f"term {term!r} in both {seen[term]} and {facet}"
            seen[term] = facet
    assert len(seen) >= 110, "the vocabulary should not shrink silently"


def test_taxonomy_is_well_formed(db):
    doc = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))
    ids = [r["id"] for r in doc["routes"]]
    assert len(ids) == len(set(ids)), "duplicate route ids"
    for route in doc["routes"]:
        for field in ("id", "title", "kind", "file", "scope"):
            assert route.get(field), f"{route.get('id')}: missing {field}"
        assert route["kind"] in {"algorithm", "physics", "application"}, route["kind"]
        assert route["file"] == f"data/methods/{route['id']}.yaml", route["file"]
    assert set(ids) == set(db["routes"])


def test_every_route_declares_a_known_stage():
    """The roadmap groups routes into stages. Stage is a property of the route, so a new
    entry inherits it; a route without one would silently vanish from the roadmap."""
    doc = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))
    stages = {s["id"] for s in doc["stages"]}
    missing = [r["id"] for r in doc["routes"] if r.get("stage") not in stages]
    assert not missing, f"routes with no known stage: {missing}"


def test_stages_are_ordered_and_all_used():
    doc = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))
    orders = [s["order"] for s in doc["stages"]]
    assert orders == list(range(1, len(orders) + 1)), f"stage order is not 1..n: {orders}"
    for stage in doc["stages"]:
        assert stage["title"], f"{stage['id']}: missing title"
    used = {r["stage"] for r in doc["routes"]}
    unused = [s["id"] for s in doc["stages"] if s["id"] not in used]
    assert not unused, f"stages with no route: {unused}"


def test_every_route_has_a_data_file(db):
    """A declared route must own a file, so a rename cannot leave entries stranded and
    a new route cannot be advertised in the README with nowhere to put an entry."""
    missing = [r for r in db["routes"] if not (ROOT / f"data/methods/{r}.yaml").exists()]
    assert not missing, f"routes without a data file: {missing}"
    orphans = [p.stem for p in sorted((ROOT / "data/methods").glob("*.yaml"))
               if p.stem not in db["routes"]]
    assert not orphans, f"data files without a route in the taxonomy: {orphans}"


def test_tags_are_in_the_controlled_vocabulary(db, records):
    bad = [f"{path.name}:{rec['id']}: tag {tag!r}"
           for _, path, rec in records for tag in rec["tags"] if tag not in db["vocab"]]
    assert not bad, "\n".join(bad)


def test_keywords_are_lowercase_ascii_and_not_sentences(records):
    bad = []
    for _, path, rec in records:
        for word in rec["keywords"]:
            where = f"{path.name}:{rec['id']}: keyword {word!r}"
            if not word.isascii():
                bad.append(where + " is not ascii")
            if word != word.lower():
                bad.append(where + " is not lower case")
            if word.endswith(".") or len(word.split()) > 8:
                bad.append(where + " reads as a sentence")
    assert not bad, "\n".join(bad)


def test_tags_and_keywords_do_not_repeat_each_other(records):
    bad = [f"{path.name}:{rec['id']}: {sorted(set(rec['tags']) & set(rec['keywords']))}"
           for _, path, rec in records if set(rec["tags"]) & set(rec["keywords"])]
    assert not bad, "\n".join(bad)


# --------------------------------------------------------------------- editorial policy
def test_no_forbidden_fields(records):
    bad = []
    for _, path, rec in records:
        for field in sorted(FORBIDDEN_FIELDS & set(rec)):
            bad.append(f"{path.name}:{rec['id']}: field '{field}' is not allowed")
    assert not bad, "\n".join(bad)


def test_no_evaluative_language_in_free_text(records):
    """Names, scale strings and licence quotes are the only free text. Keep them factual."""
    banned = re.compile(r"\b(?:state of the art|state-of-the-art|best|worst|must read|"
                        r"recommended|superior|outperforms|excellent|poor|beware|caution)\b", re.I)
    bad = []
    for _, path, rec in records:
        for field in ("name", "scale"):
            value = rec.get(field)
            if isinstance(value, str) and banned.search(value):
                bad.append(f"{path.name}:{rec['id']}: {field} contains evaluative wording")
    assert not bad, "\n".join(bad)


def test_no_cjk_or_other_non_english_scripts():
    bad = []
    for path in text_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in leak_guard.SELF_EXEMPT:
            continue
        text = path.read_text(encoding="utf-8")
        for label, rx in leak_guard.NON_ASCII_SCRIPTS:
            m = rx.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                bad.append(f"{rel}:{line}: {label} {m.group(0)!r}")
    assert not bad, "\n".join(bad)


def test_no_references_to_private_source_material():
    bad = []
    for path in text_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in leak_guard.SELF_EXEMPT:
            continue
        text = path.read_text(encoding="utf-8")
        for label, rx in leak_guard.PRIVATE_SOURCE:
            m = rx.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                bad.append(f"{rel}:{line}: {label} {m.group(0)!r}")
    assert not bad, "\n".join(bad)


def test_leak_guard_passes_on_the_whole_tree():
    hits = []
    for path in text_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in leak_guard.SELF_EXEMPT:
            continue
        hits += leak_guard.scan_text(rel, path.read_text(encoding="utf-8"))
    assert not hits, "\n".join(hits)


# ------------------------------------------------------------------------ identifiers
def test_every_entry_has_a_public_identifier(records):
    bad = []
    for kind, path, rec in records:
        if kind == "method":
            paper = rec["paper"]
            ok = any(paper.get(k) for k in ("doi", "preprint_doi", "arxiv", "biorxiv"))
        elif kind == "software":
            ok = bool(rec.get("doi") or rec.get("url"))
        elif kind == "reading":
            ok = bool(rec.get("identifiers"))
        else:
            ok = bool(rec.get("key_papers"))
        if not ok:
            bad.append(f"{path.name}:{rec['id']}")
    assert not bad, "\n".join(bad)


def test_ids_are_unique_across_collections(records):
    seen = {}
    bad = []
    for _, path, rec in records:
        if rec["id"] in seen:
            bad.append(f"id '{rec['id']}' in both {seen[rec['id']]} and {path.name}")
        seen[rec["id"]] = path.name
    assert not bad, "\n".join(bad)


def test_paper_identifiers_are_not_duplicated(db):
    seen = {}
    bad = []
    for _, rec in db["methods"]:
        for field in ("doi", "preprint_doi"):
            doi = (rec["paper"].get(field) or "").lower()
            if not doi:
                continue
            if doi in seen:
                bad.append(f"{doi} used by both {seen[doi]} and {rec['id']}")
            seen[doi] = rec["id"]
    assert not bad, "\n".join(bad)


def test_route_matches_the_filename(db):
    bad = [f"{path.name}:{rec['id']}: route '{rec['route']}'"
           for path, rec in db["methods"] if rec["route"] != path.stem]
    assert not bad, "\n".join(bad)


def test_software_routes_exist(db):
    bad = [f"{rec['id']}: unknown route '{r}'"
           for _, rec in db["software"] for r in rec["routes"] if r not in db["routes"]]
    assert not bad, "\n".join(bad)


def test_software_categories_are_all_used(db):
    """The category enum and the collection have to agree in both directions.

    A category nobody uses is a promise the catalogue does not keep, and a category
    outside the enum would slip past the site filters, so neither side may drift.
    """
    schema = json.loads((ROOT / "schemas/software.schema.json").read_text(encoding="utf-8"))
    declared = set(schema["properties"]["category"]["enum"])
    used = {rec["category"] for _, rec in db["software"]}
    assert not used - declared, f"category outside the enum: {sorted(used - declared)}"
    assert not declared - used, f"declared category with no entry: {sorted(declared - used)}"


# ---------------------------------------------------------------------- reading collection
READING_GROUPS = {"books", "reviews", "courses"}


def test_reading_group_files_are_the_declared_ones(db):
    on_disk = {p.stem for p in sorted((ROOT / "data/reading").glob("*.yaml"))}
    assert on_disk == READING_GROUPS, f"unexpected reading group files: {on_disk}"


def test_reading_covers_are_valid_routes(db):
    bad = [f"{path.name}:{rec['id']}: covers unknown route '{c}'"
           for path, rec in db["reading"] for c in rec["covers"] if c not in db["routes"]]
    assert not bad, "\n".join(bad)


def test_reading_has_at_least_one_identifier(db):
    bad = [f"{path.name}:{rec['id']}" for path, rec in db["reading"]
           if not any(rec["identifiers"].get(k) for k in ("doi", "isbn13", "arxiv", "url"))]
    assert not bad, "\n".join(bad)


def test_isbn13_checksum_is_valid(db):
    import verify_reading
    bad = [f"{path.name}:{rec['id']}: isbn13 {rec['identifiers']['isbn13']}"
           for path, rec in db["reading"] if rec["identifiers"].get("isbn13")
           and not verify_reading.isbn13_ok(rec["identifiers"]["isbn13"])]
    assert not bad, "\n".join(bad)


def test_reading_identifier_urls_are_https(db):
    bad = [f"{path.name}:{rec['id']}: {rec['identifiers']['url']}"
           for path, rec in db["reading"] if rec["identifiers"].get("url")
           and not rec["identifiers"]["url"].startswith("https://")
           and rec["identifiers"]["url"] not in HTTP_ALLOWED]
    assert not bad, "\n".join(bad)


# ------------------------------------------------------------------------ lineage rule
def test_general_ml_entries_declare_lineage_children(db):
    """Rule 2 of docs/scope.md: an entry outside the protein domain is in the catalogue
    only because protein work descends from it, so it has to name that descendant."""
    bad = [f"{path.name}:{rec['id']}" for path, rec in db["methods"]
           if "general_ml" in rec["tags"] and not rec.get("lineage_children")]
    assert not bad, "tagged general_ml without lineage_children:\n" + "\n".join(bad)


def test_lineage_children_form_a_directed_acyclic_graph(db):
    """Descent runs one way, so a cycle would mean a work descended from itself."""
    edges = {rec["id"]: list(rec.get("lineage_children", [])) for _, rec in db["methods"]}
    state: dict[str, int] = {}
    cycles: list[str] = []

    def walk(node, trail):
        state[node] = 1
        for child in edges.get(node, []):
            if state.get(child) == 1:
                cycles.append(" -> ".join(trail + [child]))
            elif state.get(child) is None:
                walk(child, trail + [child])
        state[node] = 2

    for node in sorted(edges):
        if state.get(node) is None:
            walk(node, [node])
    assert not cycles, "lineage_children cycle:\n" + "\n".join(sorted(set(cycles)))


def test_lineage_children_are_valid_method_ids(db):
    ids = {rec["id"] for _, rec in db["methods"]}
    bad = [f"{path.name}:{rec['id']}: '{c}'" for path, rec in db["methods"]
           for c in rec.get("lineage_children", []) if c not in ids or c == rec["id"]]
    assert not bad, "\n".join(bad)


def test_general_ml_entries_reach_a_protein_domain_descendant(db):
    """A generic entry may name another generic entry, because that is often how the
    technique actually travelled, but the chain has to end in the protein domain.
    Otherwise a group of generic entries could vouch for each other and the rule would
    stop deciding anything."""
    edges = {rec["id"]: list(rec.get("lineage_children", [])) for _, rec in db["methods"]}
    generic = {rec["id"] for _, rec in db["methods"] if "general_ml" in rec["tags"]}
    reaches: dict[str, bool] = {}

    def walk(node, seen):
        if node in reaches:
            return reaches[node]
        if node in seen:
            return False
        found = any(c not in generic or walk(c, seen | {node}) for c in edges.get(node, []))
        reaches[node] = found
        return found

    bad = [rid for rid in sorted(generic) if not walk(rid, frozenset())]
    assert not bad, ("general_ml with no path to a protein-domain descendant:\n"
                     + "\n".join(bad))


def test_related_methods_is_a_method_foreign_key(db):
    method_ids = {rec["id"] for _, rec in db["methods"]}
    bad = [f"{rec['id']}: related_methods '{m}' is not a method id"
           for _, rec in db["databases"] for m in rec.get("related_methods", [])
           if m not in method_ids]
    assert not bad, "\n".join(bad)


def test_verified_dates_are_iso_and_not_in_the_future(records):
    import datetime
    today = datetime.date.today()
    bad = []
    for _, path, rec in records:
        for field, value in (("verified.on", rec["verified"]["on"]),
                             ("license_verified_on", rec.get("license_verified_on"))):
            if not value:
                continue
            try:
                when = datetime.date.fromisoformat(value)
            except ValueError:
                bad.append(f"{path.name}:{rec['id']}: {field} '{value}' is not an ISO date")
                continue
            if when > today:
                bad.append(f"{path.name}:{rec['id']}: {field} '{value}' is in the future")
    assert not bad, "\n".join(bad)


def test_urls_use_https_unless_the_source_does_not(records):
    bad = []
    for _, path, rec in records:
        candidates = [rec.get(k) for k in ("url", "code_url", "license_url")]
        for sub in ("code", "weights"):
            block = rec.get(sub) or {}
            candidates += [block.get("url"), block.get("license_url")]
        candidates.append((rec.get("paper") or {}).get("url"))
        for url in filter(None, candidates):
            if not url.startswith("https://") and url not in HTTP_ALLOWED:
                bad.append(f"{path.name}:{rec['id']}: {url}")
    assert not bad, "\n".join(bad)


# ----------------------------------------------------------------------- licence rules
def test_code_status_is_consistent_with_the_url(db):
    bad = []
    for path, rec in db["methods"]:
        code = rec["code"]
        if code["status"] == "open" and not code.get("url"):
            bad.append(f"{path.name}:{rec['id']}: open without a url")
        if code["status"] == "none" and code.get("url"):
            bad.append(f"{path.name}:{rec['id']}: none with a url")
    assert not bad, "\n".join(bad)


def test_license_and_candidates_are_mutually_exclusive(records):
    bad = []
    for _, path, rec in records:
        for block in (rec, rec.get("code") or {}, rec.get("weights") or {}):
            if block.get("license") and block.get("license_candidates"):
                bad.append(f"{path.name}:{rec['id']}")
    assert not bad, "\n".join(bad)


def test_a_stated_license_has_a_url(records):
    bad = []
    for _, path, rec in records:
        for label, block in (("", rec), ("code", rec.get("code") or {}),
                             ("weights", rec.get("weights") or {})):
            if block.get("license") and not block.get("license_url"):
                bad.append(f"{path.name}:{rec['id']}: {label or 'entry'} licence without url")
    assert not bad, "\n".join(bad)


def test_software_and_data_licenses_are_backed_by_a_verbatim_quote(db):
    bad = []
    for kind in ("software", "databases"):
        for path, rec in db[kind]:
            if rec.get("license") and not rec.get("license_quote"):
                bad.append(f"{path.name}:{rec['id']}: licence without license_quote")
            if rec.get("license_quote") and not rec.get("license"):
                bad.append(f"{path.name}:{rec['id']}: quote without a licence")
            if rec.get("license") and not rec.get("license_verified_on"):
                bad.append(f"{path.name}:{rec['id']}: licence without license_verified_on")
    assert not bad, "\n".join(bad)


def test_noncommercial_restriction_matches_the_license(records):
    bad = []
    for _, path, rec in records:
        for block in (rec, rec.get("code") or {}):
            lic, flag = block.get("license"), bool(block.get("noncommercial_restriction"))
            if B.restricts_commercial_use(lic) and not flag:
                bad.append(f"{path.name}:{rec['id']}: '{lic}' restricts commercial use, not flagged")
            if flag and not B.restricts_commercial_use(lic):
                bad.append(f"{path.name}:{rec['id']}: flag set for licence '{lic}'")
    assert not bad, "\n".join(bad)


def test_license_source_none_found_means_no_license_is_asserted(records):
    bad = [f"{path.name}:{rec['id']}"
           for _, path, rec in records
           if rec["verified"].get("license_source") in {"none_found", "unverified"}
           and ((rec.get("code") or {}).get("license") or rec.get("license"))]
    assert not bad, "\n".join(bad)


# ---------------------------------------------------------------- canonical file form
def test_records_are_written_in_canonical_field_order(records):
    bad = [f"{path.name}:{rec['id']}" for kind, path, rec in records
           if not canonical.is_ordered(kind, rec)]
    assert not bad, "field order drifted from tools/canonical.py:\n" + "\n".join(bad)


def data_files():
    """Every hand-maintained data file, including one that is currently empty."""
    for kind, rel in DATA_DIRS.items():
        for path in sorted((ROOT / rel).glob("*.yaml")):
            yield kind, path, canonical.load(path)


def test_database_group_files_match_schema_groups(db):
    """A data resource is filed by the name of its file, so the set of files and the closed
    group list in schemas/taxonomy.yaml must agree in both directions. Titles come from the
    taxonomy too, which keeps the group headings out of the generators."""
    for kind, declared in (("databases", "database_groups"), ("reading", "reading_groups")):
        on_disk = {path.stem for path in (ROOT / f"data/{kind}").glob("*.yaml")}
        assert on_disk == set(db[declared]), (
            f"data/{kind}/ holds {sorted(on_disk)}, taxonomy {declared} declares "
            f"{sorted(db[declared])}")
        for gid, title in db[declared].items():
            assert title and title[0].isupper(), f"{declared}:{gid}: title is not a heading"
    doc = (ROOT / "docs/data-resources.md").read_text(encoding="utf-8")
    for gid, title in db["database_groups"].items():
        if any(path.stem == gid for path, _ in db["databases"]):
            assert f"## {title}" in doc, f"docs/data-resources.md: no heading for '{gid}'"


def test_records_are_sorted_by_id_within_a_file():
    bad = [path.name for _, path, recs in data_files()
           if [r["id"] for r in recs] != sorted(r["id"] for r in recs)]
    assert not bad, "\n".join(bad)


def test_data_file_headers_state_the_right_count():
    bad = []
    for _, path, recs in data_files():
        first = path.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# "), f"{path.name}: no header comment"
        if f"- {len(recs)} entries" not in first:
            bad.append(f"{path.name}: header says {first!r}, file holds {len(recs)}")
    assert not bad, "\n".join(bad)


def test_data_files_point_contributors_at_the_supported_tool():
    for kind, path, _ in data_files():
        head = path.read_text(encoding="utf-8")[:600]
        assert "tools/add_entry.py" in head, f"{path.name}: header lost the add_entry pointer"
        assert canonical.schema_name(kind) in head, f"{path.name}: header names the wrong schema"


# ------------------------------------------------------------------- generated views
GENERATED_DOCS = ["docs/catalog.md", "docs/artifacts.md", "docs/data-resources.md",
                  "docs/reading.md", "docs/keyword-index.md", "docs/lineage-roadmap.md"]


def test_generated_docs_declare_themselves_generated():
    for rel in GENERATED_DOCS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert text.startswith(B.GEN_BANNER), f"{rel}: missing the generated banner"


def test_generated_docs_are_in_sync_with_the_data(db, tmp_path):
    for rel, gen in (("docs/catalog.md", B.gen_catalog),
                     ("docs/artifacts.md", B.gen_artifacts),
                     ("docs/data-resources.md", B.gen_data_resources),
                     ("docs/reading.md", B.gen_reading),
                     ("docs/keyword-index.md", B.gen_keyword_index),
                     ("docs/lineage-roadmap.md", B.gen_lineage_roadmap)):
        fresh = tmp_path / pathlib.Path(rel).name
        gen(db, fresh)
        assert fresh.read_text(encoding="utf-8") == (ROOT / rel).read_text(encoding="utf-8"), \
            f"{rel} is stale; run python3 tools/build.py"


def test_index_json_is_in_sync_with_the_data(db):
    on_disk = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
    assert on_disk == json.loads(json.dumps(B.build_index(db))), \
        "data/index.json is stale; run python3 tools/build.py"


def test_index_json_covers_every_entry(db, records):
    index = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
    assert set(index["entries"]) == {rec["id"] for _, _, rec in records}
    assert index["counts"] == {k: len(db[k]) for k, _ in COLLECTIONS}
    assert index["schema_version"] == 3


def test_stats_match_the_data(db):
    on_disk = json.loads((ROOT / "site/stats.json").read_text(encoding="utf-8"))
    assert on_disk == json.loads(json.dumps(B.gen_stats(db))), \
        "site/stats.json is stale; run python3 tools/build.py"


def test_site_data_json_matches_the_yaml(db):
    on_disk = json.loads((ROOT / "site/data.json").read_text(encoding="utf-8"))
    assert on_disk == json.loads(json.dumps(build_site.payload(db))), \
        "site/data.json is stale; run python3 tools/build.py"
    ids = {e["id"] for e in on_disk["entries"]}
    expected = {rec["id"] for kind, _ in COLLECTIONS for _, rec in db[kind]}
    assert ids == expected


def test_site_exposes_every_route_and_collection(db):
    """The browse paths are part of the deliverable: a new route or a new collection that
    the page cannot filter on is invisible, however correct the YAML is."""
    on_disk = json.loads((ROOT / "site/data.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in on_disk["routes"]] == db["routes"]
    assert set(on_disk["counts"]) == {"methods", "software", "data", "reading"}
    app = (ROOT / "site/app.js").read_text(encoding="utf-8")
    for kind in ("method", "software", "data", "reading"):
        assert f'"{kind}"' in app or f"'{kind}'" in app, f"app.js cannot filter kind '{kind}'"
    assert "lineage_children" in app, "app.js does not show the lineage of a generic entry"


@pytest.fixture(scope="module")
def roadmap():
    return json.loads((ROOT / "site/roadmap.json").read_text(encoding="utf-8"))


def test_roadmap_json_matches_the_method_count(db, roadmap):
    """The roadmap is a view of the catalogue, not a second catalogue: every method is a
    node, and a stale file means a new entry silently misses the timeline."""
    assert roadmap == json.loads(json.dumps(build_roadmap.payload(db))), \
        "site/roadmap.json is stale; run python3 tools/build.py"
    ids = {n["id"] for n in roadmap["nodes"]}
    assert ids == {rec["id"] for _, rec in db["methods"]}
    for node in roadmap["nodes"]:
        assert node["route"] in db["routes"]
        assert node["stage"] == db["route_meta"][node["route"]]["stage"]


def test_roadmap_edges_have_existing_endpoints(db, roadmap):
    ids = {n["id"] for n in roadmap["nodes"]}
    declared = {(rec["id"], child)
                for _, rec in db["methods"] for child in rec.get("lineage_children", [])}
    drawn = {(e["from"], e["to"]) for e in roadmap["edges"]}
    assert drawn == declared, "roadmap edges do not match the declared lineage_children"
    for src, dst in drawn:
        assert src in ids and dst in ids


def test_roadmap_lanes_cover_every_route_and_stage(db, roadmap):
    """One lane per route and one band per stage, in taxonomy order, so a new route
    appears on the timeline without touching the page."""
    assert [lane["route"] for lane in roadmap["lanes"]] == db["routes"]
    stages = yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))["stages"]
    assert [s["id"] for s in roadmap["stages"]] == [s["id"] for s in stages]
    assert [s["order"] for s in roadmap["stages"]] == sorted(s["order"] for s in stages)
    lanes_by_stage = {s["id"]: s["routes"] for s in roadmap["stages"]}
    for lane in roadmap["lanes"]:
        assert lane["route"] in lanes_by_stage[lane["stage"]]
    counted = sum(lane["counts"]["methods"] for lane in roadmap["lanes"])
    assert counted == len(roadmap["nodes"])


def test_roadmap_page_loads_the_generated_json(roadmap):
    # The roadmap is the landing page (site/index.html).
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    for asset in ("roadmap.css", "roadmap.js"):
        assert asset in html, f"site/index.html does not load {asset}"
    js = (ROOT / "site/roadmap.js").read_text(encoding="utf-8")
    assert "roadmap.json" in js, "roadmap.js does not fetch the generated payload"
    for key in ("stages", "lanes", "nodes", "edges", "axis"):
        assert key in js, f"roadmap.js never reads payload key '{key}'"
    assert "lineage" in js.lower(), "roadmap.js does not explain what an edge is"


def test_site_pages_link_both_ways():
    """Either page is a plausible entry point, so each has to reach the other.
    The roadmap is the landing page (index.html); the catalogue lives at catalogue.html."""
    roadmap_html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    catalogue = (ROOT / "site/catalogue.html").read_text(encoding="utf-8")
    assert "catalogue.html" in roadmap_html, "index.html does not link to the catalogue"
    assert "index.html" in catalogue, "catalogue.html does not link back to the roadmap"


def test_site_has_no_build_timestamp():
    """A timestamp would make every rebuild dirty and break the freshness gate."""
    for rel in ("site/index.html", "site/catalogue.html", "site/data.json",
                "site/app.js", "site/style.css", "site/roadmap.json",
                "site/roadmap.js", "site/roadmap.css"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text), f"{rel}: has a timestamp"


def test_readme_counts_block_is_in_sync(db, tmp_path):
    original = (ROOT / "README.md").read_text(encoding="utf-8")
    scratch = tmp_path / "README.md"
    scratch.write_text(original, encoding="utf-8")
    B.gen_readme_counts(db, scratch)
    assert scratch.read_text(encoding="utf-8") == original, \
        "the README counts block is stale; run python3 tools/build.py"


def test_prose_statistics_are_in_sync(db, tmp_path):
    """Every number in prose that describes the catalogue is generated, so none of
    them can survive an addition without being updated."""
    for rel, gen in (("docs/provenance.md", B.gen_provenance_stats),
                     ("CITATION.cff", B.gen_citation_counts)):
        original = (ROOT / rel).read_text(encoding="utf-8")
        scratch = tmp_path / pathlib.Path(rel).name
        scratch.write_text(original, encoding="utf-8")
        gen(db, scratch)
        assert scratch.read_text(encoding="utf-8") == original, \
            f"{rel} is stale; run python3 tools/build.py"


def test_no_hand_typed_catalogue_totals_outside_generated_blocks():
    """A count typed into prose rots silently. Catch the three current totals
    appearing anywhere that the build does not regenerate."""
    db_counts = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["counts"]
    # A one- or two-digit total collides with ordinary prose, so only the totals large
    # enough to be unambiguous are policed here.
    totals = {str(n) for n in db_counts.values() if n >= 10}
    generated = {"docs/catalog.md", "docs/artifacts.md", "docs/data-resources.md",
                 "docs/reading.md", "docs/keyword-index.md", "docs/lineage-roadmap.md",
                 "README.md", "docs/provenance.md", "CITATION.cff"}
    offenders = []
    for path in sorted(ROOT.glob("**/*.md")):
        rel = path.relative_to(ROOT).as_posix()
        if rel in generated or rel.startswith(("build/", "site/")):
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for tok in re.findall(r"\b\d+\b", line):
                if tok in totals and "entries" in line.lower():
                    offenders.append(f"{rel}:{i}: hand-typed total '{tok}': {line.strip()[:80]}")
    assert not offenders, "\n".join(offenders)


def test_readme_relative_links_exist():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    missing = [t.strip() for t in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", text)
               if not (ROOT / t.strip()).exists()]
    assert not missing, "\n".join(missing)


def test_documentation_links_resolve():
    bad = []
    for path in sorted(ROOT.glob("docs/*.md")) + [ROOT / "AGENTS.md", ROOT / "CONTRIBUTING.md"]:
        for target in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", path.read_text(encoding="utf-8")):
            if not (path.parent / target.strip()).resolve().exists():
                bad.append(f"{path.name} -> {target.strip()}")
    assert not bad, "\n".join(bad)


def test_agents_contract_stays_short_and_self_contained():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 150, "AGENTS.md is the one file an agent must read; keep it short"
    for needed in ("tools/add_entry.py", "data/index.json", "schemas/keywords.yaml",
                   "docs/scope.md", "--list-tags", "--dry-run"):
        assert needed in text, f"AGENTS.md no longer mentions {needed}"


# Ids carried in the 0.1 seed that stay out of scope. Pinned so that the table in
# docs/scope.md cannot drift from the removal decision. Reinstating an entry is a
# deliberate act: change the table and this set.
REMOVED_IDS = {
    "corn",
    "dlordinal",
    "engine",
    "flowr",
    "mtlcomb",
    "slace",
    "unimodal_distributions_for_ordinal_regression",
}


def test_scope_document_lists_every_removed_id():
    text = (ROOT / "docs/scope.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `([a-z0-9_]+)` \| ([^|]*)\|", text, re.M)
    removed = [rid for rid, _ in rows]
    assert len(removed) == len(set(removed)), "duplicate ids in the removals table"
    assert set(removed) == REMOVED_IDS, (
        "the removals table disagrees with the recorded removal decision: "
        f"only in the table {sorted(set(removed) - REMOVED_IDS)}, "
        f"only in the test {sorted(REMOVED_IDS - set(removed))}")
    for rid, reason in rows:
        assert len(reason.strip()) >= 15, f"{rid}: removal reason is too short to be a reason"
    index = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
    clash = sorted(REMOVED_IDS & set(index["entries"]))
    assert not clash, f"ids listed as removed are present in the catalogue: {clash}"


def test_scholars_watchlist_ids_exist():
    """The watch list is a coverage record, so every id on it has to name a real decision:
    an id under "In the catalogue" must be present with that kind, an id under "Not in the
    catalogue" must be absent, and every group must name an author the tool tracks."""
    import scholar_authors  # tools/ is already on sys.path

    text = (ROOT / "docs/scholars.md").read_text(encoding="utf-8")
    index = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
    kind_of = {"method": "method", "software": "software", "database": "data",
               "reading": "reading"}
    tracked = {label for _, _, label in scholar_authors.TRACKED.values()}

    groups = [s for s in re.split(r"^## ", text, flags=re.M)[1:]
              if re.search(r"^- Tracked author: ", s, re.M)]
    assert len(groups) == len(tracked), (
        f"docs/scholars.md has {len(groups)} group sections but "
        f"tools/scholar_authors.py tracks {len(tracked)} authors")

    listed: set[str] = set()
    wrong_kind, still_present = [], []
    for section in groups:
        title = section.splitlines()[0].strip()
        author = re.search(r"^- Tracked author: (.+)$", section, re.M).group(1).strip()
        assert author in tracked, \
            f"{title}: '{author}' is not in TRACKED in tools/scholar_authors.py"
        assert re.search(r"^- Last reviewed: \d{4}-\d{2}-\d{2}$", section, re.M), \
            f"{title}: no ISO review date, so the sweep cannot be dated"
        catalogued, _, absent = section.partition("### Not in the catalogue")
        for kind, block in re.findall(r"^(method|software|database|reading): (.*?)(?=\n\n|\Z)",
                                     catalogued, re.M | re.S):
            for eid in re.findall(r"`([a-z0-9_]+)`", block):
                listed.add(eid)
                if index["entries"].get(eid, {}).get("kind") != kind_of[kind]:
                    wrong_kind.append(f"{title}: {kind} `{eid}` is not a {kind} here")
        for eid in re.findall(r"^\| `([a-z0-9_]+)` \|", absent, re.M):
            if eid in index["entries"]:
                still_present.append(f"{title}: `{eid}`")
    assert not wrong_kind, "\n".join(wrong_kind)
    assert not still_present, (
        "ids listed as not catalogued are present; delete the row in the same change that "
        "adds the entry: " + ", ".join(still_present))
    assert len(listed) >= 20, "the membership lists look truncated; rerun scholar_authors.py"


def test_licenses_are_present():
    content = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Creative Commons Attribution 4.0 International" in content
    tools = (ROOT / "tools/LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in tools


def test_every_route_is_non_empty(db):
    """A route with no entries is a taxonomy claim the catalogue does not support."""
    routes = {r["id"] for r in
              yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text(encoding="utf-8"))["routes"]}
    used = {rec["route"] for _, rec in db["methods"]}
    assert not routes - used, f"routes with no method entries: {sorted(routes - used)}"


# ------------------------------------------------------------------- publishing readiness
def test_publishing_placeholders_stay_in_the_documented_files():
    """The repository ships with placeholders for the owner, the author and the contact
    address, and `tools/set_identity.py` replaces all of them in one pass. A placeholder in
    a file the script does not know about would survive that pass and reach the published
    repository, so every occurrence has to be registered."""
    import set_identity  # tools/ is already on sys.path

    known = set(set_identity.TARGETS) | set(set_identity.GENERATED) | set(set_identity.DOC_ONLY)
    stray = {rel: keys for rel, keys in set_identity.scan(ROOT).items() if rel not in known}
    assert not stray, (
        "placeholders in files that tools/set_identity.py does not rewrite: "
        + "; ".join(f"{rel} ({', '.join(keys)})" for rel, keys in sorted(stray.items()))
        + " -- register the file in TARGETS")

    for rel in set_identity.TARGETS:
        assert (ROOT / rel).exists(), f"tools/set_identity.py targets a missing file: {rel}"

    pending = set_identity.unresolved_targets(ROOT)
    assert not pending or len(pending) == len(set_identity.TARGETS), (
        "the publishing identity is half replaced, which is how a placeholder gets pushed: "
        f"still carrying one: {sorted(pending)}. Run python3 tools/set_identity.py")


def test_publishing_document_names_every_placeholder():
    """docs/publishing.md is the human half of the same contract."""
    import set_identity  # tools/ is already on sys.path

    text = (ROOT / "docs/publishing.md").read_text(encoding="utf-8")
    assert "tools/set_identity.py" in text, \
        "docs/publishing.md does not point at the script that replaces the placeholders"
    for key, (pattern, _) in set_identity.PLACEHOLDERS.items():
        assert re.search(pattern, text), f"docs/publishing.md does not name the {key} placeholder"


def test_project_roadmap_names_real_routes(db):
    """docs/roadmap.md says which routes are thin. A route id that no longer exists would
    send a contributor at a route that cannot be filled."""
    text = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    named = set(re.findall(r"^- \*\*`([a-z0-9_]+)`\*\*", text, re.M))
    assert named, "docs/roadmap.md lists no routes to deepen"
    unknown = sorted(named - set(db["routes"]))
    assert not unknown, f"docs/roadmap.md names routes that do not exist: {unknown}"
