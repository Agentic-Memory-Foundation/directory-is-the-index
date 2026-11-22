#!/usr/bin/env python3
"""Build the original and repo-atlas-renamed variants of each pinned repository.

For each repo in data/tasks.json:
  orig/     pinned checkout; `repo-atlas map --tools agents` is run on a scratch
            copy to obtain the virtual map (files stay put).
  renamed/  pinned checkout; `repo-atlas propose --backend none`, then
            `repo-atlas apply --write`, committed, then `repo-atlas map`.
Records the plan, the path map and rename cost (files and directories moved,
files whose content was rewritten, changed lines) in results/variants.json.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
WORK = (BASE / "dirindex-work")
REPOS = (BASE / "dirindex-repos")
ENV_GIT = ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "init.defaultBranch=main"]
START, END = "<!-- repo-atlas:start -->", "<!-- repo-atlas:end -->"


def run(cmd, cwd, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{cmd} failed in {cwd}:\n{r.stdout}\n{r.stderr}")
    return r


def fresh_clone(name: str, head: str, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    run(["git", "clone", "-q", str(REPOS / name), str(dest)], cwd=WORK)
    run(["git", "checkout", "-q", "-B", "bench", head], cwd=dest)


def EMPTY_TREE(cwd):
    return run(["git", "hash-object", "-t", "tree", "/dev/null"], cwd=cwd).stdout.strip()


def managed_section(agents_md: Path) -> str:
    text = agents_md.read_text()
    i, j = text.find(START), text.find(END)
    return text[i + len(START):j].strip() if i >= 0 and j > i else ""


def main() -> None:
    meta = json.loads((DATA / "tasks.json").read_text())["repos"]
    fx = json.loads((DATA / "fixture_tasks.json").read_text())
    meta["messy_shop"] = {"head": fx["head"]}
    (DATA / "maps").mkdir(parents=True, exist_ok=True)
    (DATA / "plans").mkdir(parents=True, exist_ok=True)
    out = {}
    for name, m in meta.items():
        base = WORK / name
        base.mkdir(parents=True, exist_ok=True)
        head = m["head"]
        # --- original + virtual map
        orig = base / "orig"
        fresh_clone(name, head, orig)
        scratch = base / "orig_map_scratch"
        fresh_clone(name, head, scratch)
        run(["repo-atlas", "map", "--tools", "agents"], cwd=scratch)
        orig_map = managed_section(scratch / "AGENTS.md")
        (DATA / "maps" / f"{name}_orig.md").write_text(orig_map + "\n")
        shutil.rmtree(scratch)
        # --- renamed
        ren = base / "renamed"
        fresh_clone(name, head, ren)
        plan_path = DATA / "plans" / f"{name}.json"
        run(["repo-atlas", "propose", "--backend", "none", "-o", str(plan_path)], cwd=ren)
        plan = json.loads(plan_path.read_text())
        apply = run(["repo-atlas", "apply", str(plan_path), "--write"], cwd=ren, check=False)
        run(["git", *ENV_GIT, "add", "-A"], cwd=ren)
        run(["git", *ENV_GIT, "commit", "-q", "-m", "repo-atlas apply", "--allow-empty"], cwd=ren)
        ns = run(["git", "diff", "--name-status", "-M50%", "HEAD~1", "HEAD"], cwd=ren).stdout.splitlines()
        num = run(["git", "diff", "--numstat", "-M50%", "HEAD~1", "HEAD"], cwd=ren).stdout.splitlines()
        renamed_files = [l for l in ns if l.startswith("R")]
        renamed_modified = [l for l in renamed_files if not l.startswith("R100")]
        modified = [l for l in ns if l.startswith("M")]
        added = deleted = 0
        for l in num:
            a, d, *_ = l.split("\t")
            if a != "-":
                added += int(a); deleted += int(d)
        total_lines = sum(
            int(l.split("\t")[0]) for l in run(["git", "diff", "--numstat", EMPTY_TREE(ren), "HEAD~1"], cwd=ren).stdout.splitlines()
            if l.split("\t")[0] != "-")
        run(["repo-atlas", "map", "--tools", "agents"], cwd=ren)
        ren_map = managed_section(ren / "AGENTS.md")
        (DATA / "maps" / f"{name}_renamed.md").write_text(ren_map + "\n")
        run(["git", "checkout", "-q", "--", "."], cwd=ren, check=False)
        run(["git", "clean", "-qfd"], cwd=ren, check=False)
        out[name] = {
            "plan_items": len(plan["items"]),
            "plan_files": sum(i["kind"] == "file" for i in plan["items"]),
            "plan_dirs": sum(i["kind"] != "file" for i in plan["items"]),
            "path_map": plan["path_map"],
            "proposals": [{"path": i["path"], "proposed_path": i["proposed_path"], "kind": i["kind"],
                           "confidence": i["confidence"], "reason": i["reason"]} for i in plan["items"]],
            "apply_returncode": apply.returncode,
            "git_renames": len(renamed_files),
            "renames_with_edits": len(renamed_modified),
            "files_modified_in_place": len(modified),
            "lines_added": added, "lines_deleted": deleted,
            "tracked_text_lines": total_lines,
            "map_bytes_orig": len(orig_map.encode()), "map_bytes_renamed": len(ren_map.encode()),
            "map_rows_orig": len(re.findall(r"^- `", orig_map, re.M)),
        }
        print(name, {k: v for k, v in out[name].items() if k not in ("path_map", "proposals")})
    (ROOT / "results" / "variants.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
