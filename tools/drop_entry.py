#!/usr/bin/env python3
"""Remove one record from its data file so it can be added again from the source.

A verified field -- an identifier, a year, a venue, a licence -- is never edited in place:
tools/patch_entry.py refuses it, because the value has to come back from the source with a
fresh read date. Dropping the record is the first half of that operation, and
tools/add_entry.py is the second.

Usage: python3 tools/drop_entry.py <file-key> <id> [kind]

``file-key`` is the route id for a method, the group stem for a data resource or a
reading entry, and ``software`` for a software record. ``kind`` defaults to ``method``.
"""
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import canonical  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> int:
    key, rid = sys.argv[1], sys.argv[2]
    kind = sys.argv[3] if len(sys.argv) > 3 else "method"
    path = canonical.target_file(ROOT, kind, key)
    records = canonical.load(path)
    kept = [r for r in records if r["id"] != rid]
    if len(kept) == len(records):
        print(f"{rid} not in {path.name}")
        return 1
    titles = {r["id"]: r["title"]
              for r in yaml.safe_load((ROOT / "schemas/taxonomy.yaml").read_text())["routes"]}
    canonical.dump(path, kept, canonical.file_title(kind, key, len(kept), titles), kind)
    print(f"dropped {rid}: {path.name} now holds {len(kept)} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
