# Contributing

Additions and corrections are welcome. The rules are the same for people and for automated
contributors, and they are all in [`AGENTS.md`](AGENTS.md) — read that first, it is short.

## Setup

```bash
pip install pyyaml jsonschema pytest
```

Python 3.11 or newer. No other dependencies; the build and the verifiers use the standard
library plus those three packages.

## Adding an entry

```bash
python3 tools/add_entry.py --seed-format method     # or software, database, reading
python3 tools/add_entry.py --json new_entries.json
```

The tool resolves identifiers and licences from public sources, writes the record in
canonical form, validates it, and regenerates the generated views. Hand-editing the YAML in
`data/` and running `python3 tools/build.py` works too and is subject to the same checks.

## Correcting an entry

Edit the record in `data/`, then run `python3 tools/build.py`. If you are changing a licence,
a year, a venue or an identifier, say in the pull request where you read it. Re-running the
relevant verifier is the easiest way to get a fresh `verified` block:

```bash
python3 tools/verify.py seeds.json out.json     # see docs/provenance.md
```

## Before opening a pull request

```bash
python3 tools/build.py
python3 -m pytest tests/ -q
python3 tools/leak_guard.py
git status --porcelain          # must be empty
```

CI runs the same four commands. The last one is the freshness gate: it fails if `data/`
changed without the generated views being rebuilt in the same commit.

## What will be declined

- Entries with no resolvable DOI, arXiv id, bioRxiv id, ISBN-13 or durable resource URL.
- Entries outside the inclusion rule in [`docs/scope.md`](docs/scope.md). A non-protein
  method admitted for its algorithmic lineage must name the entries here that inherit from
  it in `lineage_children`; without that link it is declined. To edit a record that already
  exists, use `tools/patch_entry.py` rather than editing the YAML by hand. A verified
  field (identifier, year, venue, licence) is re-read from the source instead of edited:
  `tools/drop_entry.py <file-key> <id> [kind]` removes the record so `tools/add_entry.py`
  can add it again.
- Scores, tiers, rankings, recommendations, prose summaries, criticism or comparisons. The
  catalogue records what exists and what its terms are; judgement is left to the reader.
- Licence or venue values that were not read from the source.
- Any non-English text, and any material that is not public.

## Reporting a problem

Use the issue templates. A dead link, a licence that changed, a wrong identifier or a missing
entry are all worth an issue even if you cannot fix it yourself. For entries added in bulk,
please include the seed JSON in the pull request description so the verification can be
reproduced.

## Licence of contributions

By contributing you agree that catalogue content is published under
[CC BY 4.0](LICENSE) and that changes to `tools/` are published under [MIT](tools/LICENSE).
