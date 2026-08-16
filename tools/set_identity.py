#!/usr/bin/env python3
"""Replace the publishing placeholders in one pass.

The repository ships with placeholders instead of an owner, an author and a contact
address. Those are facts about the person publishing it, so they are never guessed and
never committed with a stand-in value that looks real. This script rewrites every place
that carries one, which keeps the set from being half-replaced.

    python3 tools/set_identity.py --owner OWNER \\
        --given-names GIVEN --family-names FAMILY --email you@example.com \\
        [--copyright "Holder"] [--orcid 0000-0002-1825-0097]

    python3 tools/set_identity.py --check      # report what is still unresolved

Run `python3 tools/build.py` afterwards. `site/index.html` (the roadmap landing page)
and `site/catalogue.html` (the searchable catalogue) are generated, so the owner
placeholder lives in `tools/build_roadmap.py` and `tools/build_site.py` and reaches
the site only through a rebuild.

`docs/publishing.md` documents the placeholders and is left alone on purpose: it has to keep
naming them to stay readable. `tests/test_data_integrity.py` imports the tables below, so a
new file that carries a placeholder fails the test until it is registered here.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = "awesome-ai-antibody-design"  # the published repository name, as in the README badge

# token key -> (pattern, what the real value is)
PLACEHOLDERS: dict[str, tuple[str, str]] = {
    "owner": (r"\bUSER\b", "GitHub account or organisation that owns the repository"),
    "given_names": (r"\bYOUR-GIVEN-NAME\b", "author given names in CITATION.cff"),
    "family_names": (r"\bYOUR-FAMILY-NAME\b", "author family names in CITATION.cff"),
    "email": (r"openaccess@example\.org", "contact address Crossref asks callers to send"),
    "copyright": (r"Awesome AI Antibody Design maintainers", "MIT copyright holder for tools/"),
}

# files rewritten in place, and which placeholders each one may carry
TARGETS: dict[str, tuple[str, ...]] = {
    "README.md": ("owner",),
    "CITATION.cff": ("owner", "given_names", "family_names"),
    "tools/LICENSE": ("copyright",),
    "tools/verify.py": ("email",),
    ".github/ISSUE_TEMPLATE/config.yml": ("owner",),
    "tools/build_site.py": ("owner",),
    "tools/build_roadmap.py": ("owner",),
}

# generated files that inherit a placeholder from their generator
GENERATED: dict[str, str] = {
    "site/index.html": "tools/build_roadmap.py",
    "site/catalogue.html": "tools/build_site.py",
}

# files that have to name the placeholders to do their job: the documentation, and the
# table above
DOC_ONLY: tuple[str, ...] = ("docs/publishing.md", "tools/set_identity.py")

ORCID_LINE = re.compile(r"^(\s*)#\s*orcid:.*$", re.M)

SKIP_DIRS = {".git", "build", "__pycache__", ".pytest_cache", ".venv", "node_modules"}
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".json", ".cff", ".html", ".css", ".js",
                 ".txt", ".toml", ".cfg", ".ini", ".sh"}
TEXT_NAMES = {"LICENSE", ".gitignore", ".gitattributes"}


def text_files(root: pathlib.Path = ROOT):
    """Every published text file, in a stable order. `build/` is not published."""
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.suffix in TEXT_SUFFIXES or path.name in TEXT_NAMES:
            yield path


def scan(root: pathlib.Path = ROOT) -> dict[str, list[str]]:
    """Map every file that still carries a placeholder to the placeholder keys it holds."""
    found: dict[str, list[str]] = {}
    for path in text_files(root):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        keys = [key for key, (pattern, _) in PLACEHOLDERS.items() if re.search(pattern, text)]
        if keys:
            found[path.relative_to(root).as_posix()] = keys
    return found


def unresolved_targets(root: pathlib.Path = ROOT) -> list[str]:
    """Registered target files that still carry at least one of their placeholders."""
    found = scan(root)
    return [rel for rel in TARGETS if rel in found]


def check(root: pathlib.Path = ROOT) -> int:
    found = scan(root)
    stray = sorted(set(found) - set(TARGETS) - set(GENERATED) - set(DOC_ONLY))
    pending = [rel for rel in TARGETS if rel in found]
    for rel in TARGETS:
        state = "placeholder" if rel in found else "set"
        print(f"{state:>12}  {rel}" + (f"  ({', '.join(found[rel])})" if rel in found else ""))
    for rel in sorted(set(GENERATED) & set(found)):
        print(f"{'generated':>12}  {rel}  (rebuilt from {GENERATED[rel]})")
    if stray:
        print("\nplaceholders in files this script does not know about:")
        for rel in stray:
            print(f"  {rel}  ({', '.join(found[rel])})")
        print("register them in TARGETS in tools/set_identity.py")
        return 1
    if pending and len(pending) != len(TARGETS):
        print(f"\npartially replaced: {len(pending)} of {len(TARGETS)} files still carry a "
              "placeholder. Run this script with the full set of values.")
        return 1
    print("\nall placeholders replaced" if not pending else
          "\nnothing replaced yet: run tools/set_identity.py with your details")
    return 0


def apply(values: dict[str, str], orcid: str | None, root: pathlib.Path = ROOT) -> None:
    edits: list[tuple[pathlib.Path, str, int]] = []
    for rel, keys in TARGETS.items():
        path = root / rel
        if not path.exists():
            raise SystemExit(f"missing target file: {rel}")
        text = original = path.read_text(encoding="utf-8")
        count = 0
        for key in keys:
            pattern = PLACEHOLDERS[key][0]
            text, n = re.subn(pattern, values[key].replace("\\", r"\\"), text)
            count += n
        if rel == "CITATION.cff" and orcid:
            text, n = ORCID_LINE.subn(rf'\1orcid: "https://orcid.org/{orcid}"', text, count=1)
            count += n
        if text != original:
            edits.append((path, text, count))

    if not edits:
        raise SystemExit("nothing to replace: the placeholders are already gone")
    for path, text, count in edits:
        path.write_text(text, encoding="utf-8")
        print(f"{count:>3} replacement(s)  {path.relative_to(root).as_posix()}")

    print("\nnext:")
    print("  python3 tools/build.py            # refreshes site/ from the patched generators")
    print("  python3 -m pytest tests -q")
    print(f"  git remote add origin git@github.com:{values['owner']}/{REPO}.git")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--owner", help="GitHub account or organisation, e.g. octocat")
    ap.add_argument("--given-names")
    ap.add_argument("--family-names")
    ap.add_argument("--email", help="contact address written into tools/verify.py")
    ap.add_argument("--copyright", help="MIT copyright holder for tools/ "
                                       "(default: the author name)")
    ap.add_argument("--orcid", help="ORCID iD, digits and hyphens only")
    ap.add_argument("--check", action="store_true", help="report status and change nothing")
    args = ap.parse_args(argv)

    if args.check:
        return check()

    missing = [f"--{n.replace('_', '-')}" for n in ("owner", "given_names", "family_names", "email")
               if not getattr(args, n)]
    if missing:
        ap.error("missing " + ", ".join(missing) + " (or pass --check)")

    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", args.owner):
        ap.error("--owner is not a GitHub account name")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", args.email):
        ap.error("--email is not an address")
    if args.email.endswith("example.org") or args.email.endswith("example.com"):
        ap.error("--email must be an address that reaches you")
    for name in (args.given_names, args.family_names):
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", name):
            ap.error("names must be ASCII letters, spaces, dots, hyphens or apostrophes")
    if args.orcid and not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", args.orcid):
        ap.error("--orcid looks like 0000-0002-1825-0097")

    author = f"{args.given_names} {args.family_names}".strip()
    values = {"owner": args.owner, "given_names": args.given_names,
              "family_names": args.family_names, "email": args.email,
              "copyright": args.copyright or author}
    apply(values, args.orcid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
