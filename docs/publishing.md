# Publishing this repository

Everything here is already public information, and the repository contains no private
material. These are the steps to take it from a working copy to a published GitHub
repository.

## 1. Replace the placeholders

The owner, the author and the contact address are facts about you, so the repository ships
with placeholders rather than a stand-in that looks real. One command replaces all of them:

```bash
python3 tools/set_identity.py --check          # what is still unresolved

python3 tools/set_identity.py \
  --owner YOUR-GITHUB-ACCOUNT \
  --given-names GIVEN --family-names FAMILY \
  --email you@your-domain.org \
  --orcid 0000-0002-1825-0097                  # optional
python3 tools/build.py                         # site/ is generated, so rebuild it
```

| Placeholder | Where | Replaced with |
| --- | --- | --- |
| `USER` | README badge and links, issue-template contact links, `tools/build_site.py`, `tools/build_roadmap.py` | `--owner`, your GitHub account or organisation |
| `YOUR-GIVEN-NAME`, `YOUR-FAMILY-NAME` | `CITATION.cff` | `--given-names`, `--family-names`; `--orcid` also uncomments the ORCID line |
| `repository-code` | `CITATION.cff` | built from `--owner` |
| `Awesome AI Antibody Design maintainers` | `tools/LICENSE` | `--copyright`, defaulting to the author name |
| `openaccess@example.org` | `MAILTO` in `tools/verify.py` | `--email`; Crossref asks API callers to identify themselves |

`site/index.html` (the roadmap landing page) and `site/catalogue.html` carry the owner too,
but they are generated: the placeholder lives in `tools/build_roadmap.py` and
`tools/build_site.py` and reaches the site through `tools/build.py`.
`tests/test_data_integrity.py` reads the tables in
`tools/set_identity.py`, so a new file that carries a placeholder fails the suite until it is
registered there, and a half-finished replacement fails it as well.

## 2. Fill the leak-guard deny-list

`.github/leakguard-denylist.txt` ships empty. Add, one per line, any literal string that
must never appear in a published file: an employer name, an internal project code name, an
internal hostname, a private repository name.

```bash
python3 tools/leak_guard.py
```

The structural checks (absolute local paths, private network hosts, credential shapes,
non-English text, private note vocabulary) run whether or not the deny-list has entries.
The deny-list catches the things only you know.

## 3. Run the full gate locally

```bash
pip install pyyaml jsonschema pytest
python3 tools/build.py --check-only
python3 -m pytest tests/ -q
python3 tools/leak_guard.py
python3 tools/build.py
git status --porcelain          # must be empty
```

## 4. Set your commit identity

Commits carry whatever `git config` says. Set it explicitly for this repository so a
work identity is not attached by accident:

```bash
git config user.name  "Your Name"
git config user.email "you@example.com"
```

## 5. First push

```bash
git init -b main
git add -A
git commit -m "awesome-ai-antibody-design 0.3.0"
git remote add origin git@github.com:USER/awesome-ai-antibody-design.git
git push -u origin main
```

## 6. Turn on GitHub Pages

Repository settings, Pages, set Source to **GitHub Actions**. The `pages` workflow rebuilds
`site/` from the data layer on every push to `main` and deploys it. The site is a single
static page with a JSON payload; it needs no server and no build step beyond `tools/build.py`.

## 7. Optional repository settings

- Description: `A verified catalogue of computational methods, software and data for antibody engineering.`
- Topics: `antibody`, `nanobody`, `protein-design`, `machine-learning`, `molecular-dynamics`,
  `computer-aided-drug-design`, `bioinformatics`, `awesome-list`.
- Enable Discussions if you want suggestions that are not yet issue-shaped.
- Branch protection on `main` requiring the `validate` check keeps the generated views in
  sync with the data layer.

## What is not published

`build/` is ignored by git. It holds the bootstrap seeds and the raw verification output used
to create the first version of the data layer. It is not needed to use, validate or extend the
catalogue: `tools/verify.py`, `tools/verify_software.py` and `tools/verify_db.py` are the
published verification path, and `tools/add_entry.py` uses them.
