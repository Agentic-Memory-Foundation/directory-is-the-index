#!/usr/bin/env python3
"""Clone every benchmark repository (full history) and repo-atlas at their pinned commits.

Pins come from data/tasks.json (repos.*.slug and repos.*.head). Clones go to
$DIRINDEX_BASE/dirindex-repos/<name>; repo-atlas goes to $DIRINDEX_BASE/repo-atlas-src.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = Path(os.environ.get("DIRINDEX_BASE", "/workspace"))
REPO_ATLAS = ("Agentic-Memory-Foundation/repo-atlas", "16be16f")


def clone(slug: str, head: str, dest: Path) -> None:
    if not dest.exists():
        subprocess.run(["git", "clone", "-q", f"https://github.com/{slug}.git", str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", head], check=True)
    print(slug, head[:10], "->", dest)


def main() -> None:
    meta = json.loads((ROOT / "data" / "tasks.json").read_text())["repos"]
    (BASE / "dirindex-repos").mkdir(parents=True, exist_ok=True)
    for name, m in meta.items():
        clone(m["slug"], m["head"], BASE / "dirindex-repos" / name)
    clone(*REPO_ATLAS, BASE / "repo-atlas-src")


if __name__ == "__main__":
    main()
