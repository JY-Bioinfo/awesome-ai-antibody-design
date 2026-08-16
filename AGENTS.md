# AGENTS.md

Contract for adding entries to this catalogue. This is the only file you need to read.
Do not read `data/*.yaml`, `docs/*.md` or `site/*`: they are large, and nothing in them is
required to add an entry correctly.

## The loop

```bash
python3 tools/add_entry.py --list-routes          # 16 route ids, with scope
python3 tools/add_entry.py --list-tags            # the controlled tag vocabulary
python3 tools/add_entry.py --seed-format method   # or software, database, reading
# check an id is new; data/index.json is the only file to grep for this
grep -q '"my_new_id"' data/index.json && echo TAKEN

python3 tools/add_entry.py --json new_entries.json --dry-run   # verify, write nothing
python3 tools/add_entry.py --json new_entries.json             # write, validate, rebuild
git add -A && git commit -m "add my_new_id"
```

`add_entry.py` fetches the DOI, year, venue and licence itself, records the date it read
them, writes the record into the right file in canonical form, validates it, and regenerates
`docs/`, `data/index.json` and `site/`. If anything fails to verify, nothing is written.

## Editing an entry that already exists

```bash
python3 tools/patch_entry.py --patch-format               # the patch fields
python3 tools/patch_entry.py --json patch.json --dry-run  # validate; drop the flag to write
python3 tools/drop_entry.py <route|group|software> <id>   # remove, then add_entry.py again
```

A patch edits only what a maintainer owns: `tags`, `keywords`, `lineage_children`, `route`,
`name`, `weights`. A verified field is always re-read from the source: drop and re-add.

## What you supply, what the tool supplies

You supply only what cannot be looked up: `id`, `name`, the route or routes, the tags, the
keywords, `lineage_children` where the lineage rule applies, and a title or identifier to
resolve. The tool supplies `year`, `venue`, `venue_type`, `paper.doi`, `code.license`,
`license_quote`, publisher and the whole `verified` block.

Never hand-write a licence, a year or a venue. Never invent a DOI. If an identifier cannot
be resolved, the entry does not go in.

## Seed file

A JSON list. Each object needs `"kind": "method" | "software" | "database" | "reading"`.

```json
[
  {
    "kind": "method",
    "id": "example_method",
    "name": "ExampleNet",
    "route": "affinity_maturation",
    "query": "Exact title of the paper as published",
    "doi_hint": "10.1000/xyz123",
    "code_url": "https://github.com/org/example",
    "tags": ["antibody", "supervised_regression", "affinity"],
    "keywords": ["ddg prediction", "antibody antigen complexes", "curated mutation set"]
  }
]
```

Run `--seed-format KIND` for the full field list of each kind. Key points per kind:

- **method** — exactly one `route`. Add the tag `no_code` when the work ships no software.
  Use `arxiv` or `biorxiv` when there is no journal DOI. Use `venue_override` only for a
  conference paper whose sole DOI is its preprint DOI. A non-protein entry admitted for its
  algorithmic lineage takes the modality tag `general_ml` and must list `lineage_children`:
  ids of method entries here that inherit the technique. A chain of `general_ml` entries is
  allowed but has to reach a protein-domain entry, which may list `lineage_children` too.
- **software** — 1 to 5 `routes`, plus `category` and `access` from
  `schemas/software.schema.json`. Licence text is read from `code_url`; commercial tools
  legitimately end up with no licence field.
- **database** — `group` selects the `data/databases/<group>.yaml` file and must already be
  declared in `schemas/taxonomy.yaml`. `key_papers` is a list of DOI strings and every one
  must resolve. `license_evidence` selects the channel the licence sentence is read from.
- **reading** — a book, chapter, review or course. `group` selects
  `data/reading/<group>.yaml` (`books`, `reviews`, `courses`), `covers` lists the route ids
  it spans, and one of `doi`, `isbn13`, `arxiv` or `url` must be supplied. DOIs go to
  Crossref, ISBN-13s to Open Library after a checksum test.

## Rules

1. **Public identifier required.** Every entry resolves to a DOI, an arXiv id or a bioRxiv
   id. No preprint server, no entry.
2. **In scope only.** Include an entry if it is trained or evaluated on antibody, nanobody
   or TCR data; if it originated a technique an entry here inherits (then `lineage_children`
   is mandatory); if it is a force field, CADD, docking, free-energy or descriptor method
   antibody workflows here use; if it is a general-protein design package whose objective
   interface is user-supplied; or if it is a book, review or course covering those routes.
   Otherwise leave it out. `docs/scope.md` has the full rule and the list of ids already
   removed as out of scope: do not re-add those.
3. **Record, do not judge.** No scores, tiers, rankings, recommendations, difficulty labels,
   caveats, criticism or comparisons. No prose summary of a paper. Tags and keywords are the
   description. The fields `key_point`, `takeaway`, `caveat`, `benchmarks`, `validation`,
   `task`, `input`, `compute`, `added`, `updated` and `contributor` do not exist and the test
   suite fails if one appears.
4. **English and ASCII only.** Every file in this repository is English. `tools/leak_guard.py`
   fails the build on CJK, Cyrillic, Hangul or Kana text anywhere.
5. **Tags from the vocabulary.** `tags` must come from `schemas/keywords.yaml`, 2 to 14 of
   them, drawn from the four facets: modality, technique, objective, availability. `keywords`
   are free lower-case ASCII text, 3 to 25 of them, and are where specific detail belongs
   (assay names, dataset names, architecture details, protocol names).
6. **Licences come from the source.** A licence is only recorded when its text was read at
   the source. `license: null` means none was found, which is a fact about the source, not
   permission to use the work.
7. **Never edit generated files.** `docs/catalog.md`, `docs/artifacts.md`,
   `docs/data-resources.md`, `docs/reading.md`, `docs/keyword-index.md`,
   `docs/lineage-roadmap.md`, `data/index.json`, `site/` (including `site/roadmap.json`) and
   the counts block in `README.md` are all written by `tools/build.py`. A new entry reaches
   the roadmap through its route's `stage`, so there is nothing to lay out by hand. Edit
   `data/` and rebuild.
8. **No private material.** Nothing from internal notes, unpublished work, private
   correspondence or any non-public corpus. Only the published record.

## Writing good tags and keywords

Tags are for filtering, keywords for search. A method that predicts ddG for antibody point
mutations with a graph network gets tags `antibody`, `graph_neural_network`,
`ddg_prediction`, `affinity`, `open_source`, and keywords such as `single point mutations`,
`skempi derived training set`, `interface residue features`. Do not repeat a tag as a
keyword. Do not put a sentence in a keyword.

Add a new vocabulary term only when an entry genuinely needs it: append it to the right
facet in `schemas/keywords.yaml` in the same commit as the entry that uses it.

## Before you open a pull request

```bash
python3 tools/build.py            # regenerate everything
python3 -m pytest tests/ -q       # data integrity gates
python3 tools/leak_guard.py       # nothing private, nothing non-English
git status --porcelain            # must be empty after the build
```

CI runs exactly these. Changing `data/` without regenerating `docs/` and `site/` fails CI.

## If verification fails

- `no crossref match` — the title in `query` is not the published title. Fix the title, or
  supply `doi_hint`, `arxiv` or `biorxiv`.
- `hint resolved to '...'` — the DOI points at a different work, often a supplement or a
  peer-review record. Find the DOI of the work itself.
- `code_url does not resolve` — the repository moved or is private. Drop the field.
- `declared X not confirmed at source` — trust the source, not the licence you supplied.

Report anything you cannot resolve as an issue rather than working around it.
