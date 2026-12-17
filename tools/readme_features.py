#!/usr/bin/env python3
"""Rewrite the feature table in README.md from catalog.py, so the docs match the app.

    python3 tools/readme_features.py          update README.md
    python3 tools/readme_features.py --check  exit 1 if README.md is out of date (the tests run this)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import catalog  # noqa: E402

START, END = "<!-- features:start -->", "<!-- features:end -->"


def table():
    rows = ["| Feature | Needs | What it does | Say |", "|---|---|---|---|"]
    for f in catalog.FEATURES:
        say = ", ".join(f'"{s}"' for s in f["say"])
        rows.append(f"| **{f['name']}** | {catalog.NEEDS[f['needs']][0]} | {f['what']} | \"hey, …\" then {say} |")
    return "\n".join(rows)


def updated(readme):
    if START not in readme or END not in readme:
        raise SystemExit(f"README.md needs the {START} and {END} markers")
    head, rest = readme.split(START, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{START}\n{table()}\n{END}{tail}"


if __name__ == "__main__":
    path = ROOT / "README.md"
    text = path.read_text()
    new = updated(text)
    if "--check" in sys.argv:
        sys.exit(0 if new == text else 1)
    path.write_text(new)
    print("README.md feature table updated")
