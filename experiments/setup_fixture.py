#!/usr/bin/env python3
"""Copy repo-atlas's own benchmark fixture (messy_shop) into a git repo and convert its tasks.

The fixture and its ten questions were written by the tool's author; we use them
only as a favorable reference point and to check that our evaluator reproduces
the published effect.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
SRC = (BASE / "repo-atlas-src")  # git clone of Agentic-Memory-Foundation/repo-atlas
DEST = (BASE / "dirindex-repos" / "messy_shop")
G = ["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "init.defaultBranch=main"]


def main() -> None:
    if DEST.exists():
        shutil.rmtree(DEST)
    shutil.copytree(SRC / "bench" / "fixtures" / "messy_shop", DEST)
    subprocess.run([*G, "init", "-q"], cwd=DEST, check=True)
    subprocess.run([*G, "add", "-A"], cwd=DEST, check=True)
    subprocess.run([*G, "commit", "-q", "-m", "fixture"], cwd=DEST, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=DEST, capture_output=True, text=True).stdout.strip()
    atlas_rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=SRC, capture_output=True, text=True).stdout.strip()
    src_tasks = json.loads((SRC / "bench" / "tasks.json").read_text())["tasks"]
    tasks = [{"repo": "messy_shop", "id": f"messy_shop-{t['id']}", "query": t["question"], "targets": [t["target"]]}
             for t in src_tasks]
    (DATA / "fixture_tasks.json").write_text(json.dumps(
        {"procedure": __doc__, "repo_atlas_commit": atlas_rev, "head": head, "tasks": tasks}, indent=1))
    print("fixture head", head, "tasks", len(tasks))


if __name__ == "__main__":
    main()
