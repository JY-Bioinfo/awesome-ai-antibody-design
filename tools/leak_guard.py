#!/usr/bin/env python3
"""Refuse to publish anything that looks like it came from a private context.

This is a blunt instrument on purpose. It cannot know what is confidential, so it
checks four things it *can* know:

  1. a maintainer-supplied deny-list of literal terms
     (.github/leakguard-denylist.txt, one term per line, '#' comments allowed);
  2. structural tells that a file was written on someone's private machine --
     absolute local paths, Windows drive paths, private network hosts, and
     credential-shaped strings;
  3. non-ASCII scripts. Every file in this repository is English, so CJK, Cyrillic,
     Hangul or Kana text is by definition imported from somewhere else;
  4. filenames and phrases that belong to private note-taking or reading-digest
     workflows rather than to a public catalogue.

Exit code 1 on any hit. Run it before the first push and let CI run it after.

Usage:
    python3 tools/leak_guard.py [--root .] [--denylist PATH]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Files we scan. Binary and generated build artefacts are skipped.
TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".json", ".py", ".txt", ".cff", ".toml", ".cfg",
                 ".ini", ".html", ".css", ".js", ".csv", ".tsv"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "node_modules", "build"}

# The deny-list file itself contains the forbidden terms, so it cannot be scanned
# for them. Same for this script, which contains the patterns.
SELF_EXEMPT = {"tools/leak_guard.py", ".github/leakguard-denylist.txt"}

# Paths allowed to contain absolute-path examples, because documenting the build
# requires showing paths.
PATH_PATTERN_EXEMPT: set[str] = set()

STRUCTURAL = [
    (
        "absolute local path",
        # /home/x, /Users/x, /mnt/x, /media/x, /root/x, /var/folders/x
        re.compile(r"(?<![A-Za-z0-9./_-])/(?:home|Users|mnt|media|root|var/folders)/[A-Za-z0-9._-]+"),
    ),
    ("windows path", re.compile(r"[A-Za-z]:\\\\?(?:Users|Windows|Program Files)", re.I)),
    ("smb/unc share", re.compile(r"\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9._$-]+")),
    (
        "private network host",
        re.compile(
            r"(?<![\w.])(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            r"|192\.168\.\d{1,3}\.\d{1,3}"
            r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\w.])"
        ),
    ),
    ("internal hostname", re.compile(r"\b[a-z0-9-]+\.(?:internal|intranet|corp|local|lan)\b", re.I)),
    (
        "credential-shaped string",
        re.compile(
            r"(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]",
            re.I,
        ),
    ),
    ("private ssh key", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----")),
    ("aws access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
]

# Every published file is English. Anything in another script came from elsewhere.
# Written as escapes so this file stays pure ASCII and can scan itself.
NON_ASCII_SCRIPTS = [
    ("cjk text", re.compile(r"[\u2e80-\u2fff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
                            r"\uf900-\ufaff\uff00-\uffef]")),
    ("cjk punctuation", re.compile(r"[\u3000-\u303f]")),
    ("hangul text", re.compile(r"[\u1100-\u11ff\uac00-\ud7af]")),
    ("cyrillic text", re.compile(r"[\u0400-\u04ff]")),
]

# Vocabulary of private reading notes and internal digests. A public catalogue of
# published work never needs any of these words.
PRIVATE_SOURCE = [
    ("private digest reference", re.compile(r"\b(?:paper[_ -]?digests?|digest[_ -]?(?:file|dir|"
                                           r"folder|corpus|library|note|notes))\b", re.I)),
    ("private note vocabulary", re.compile(r"\b(?:internal[_ -]note|private[_ -]corpus|"
                                           r"reading[_ -]note|deep[_ -]dive[_ -]note|"
                                           r"full[_ -]text[_ -]interpretation)\b", re.I)),
    # CJK phrases seen in private note filenames, matched as escapes.
    ("cjk note phrase", re.compile(r"\u5168\u6587\u89e3\u8bfb|\u6280\u672f\u6df1\u6f5c|"
                                   r"\u8bba\u6587\u89e3\u8bfb|\u5b66\u4e60\u7b14\u8bb0")),
]


def load_denylist(path: Path) -> list[str]:
    if not path.exists():
        return []
    terms = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            terms.append(line)
    return terms


def iter_files(root: Path):
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        yield p


def scan_text(rel: str, text: str) -> list[str]:
    """Return findings for one file's contents. Used by CI and by the test suite."""
    hits = []
    checks = list(NON_ASCII_SCRIPTS) + list(PRIVATE_SOURCE)
    if rel not in PATH_PATTERN_EXEMPT:
        checks = list(STRUCTURAL) + checks
    for label, rx in checks:
        for m in rx.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            hits.append(f"{rel}:{line_no}: {label} - {m.group(0)[:60]!r}")
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--denylist", default=".github/leakguard-denylist.txt")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    denylist = load_denylist(root / args.denylist)
    lowered = [(t, t.lower()) for t in denylist]

    hits: list[str] = []
    scanned = 0

    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in SELF_EXEMPT:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            hits.append(f"{rel}: not valid UTF-8 - refusing to publish a file we cannot read")
            continue
        scanned += 1
        low = text.lower()

        for term, term_low in lowered:
            if term_low in low:
                for n, line in enumerate(text.splitlines(), 1):
                    if term_low in line.lower():
                        hits.append(f"{rel}:{n}: deny-list term {term!r}")
                        break

        hits.extend(scan_text(rel, text))

        # A filename can leak as easily as file contents.
        for label, rx in PRIVATE_SOURCE + NON_ASCII_SCRIPTS:
            if rx.search(rel):
                hits.append(f"{rel}: filename {label}")

    if not denylist:
        print(
            f"[leak-guard] note: {args.denylist} has no terms yet. "
            "Structural checks ran, but fill the deny-list before the first push "
            "(see docs/publishing.md)."
        )

    print(f"[leak-guard] scanned {scanned} text files, {len(denylist)} deny-list terms")
    if hits:
        print(f"[leak-guard] FAIL - {len(hits)} finding(s):")
        for h in hits:
            print("  " + h)
        return 1
    print("[leak-guard] OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
