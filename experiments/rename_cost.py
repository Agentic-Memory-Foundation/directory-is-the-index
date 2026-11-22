#!/usr/bin/env python3
"""Cost of a physical rename: moves, rewrites, blame and history, stale references, manifests.

Reads the renamed checkouts built by build_variants.py (one commit on top of the
pinned head) and writes results/rename_cost.json.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
WORK = (BASE / "dirindex-work")
TEXT_EXT = re.compile(r"\.(py|pyi|js|mjs|cjs|ts|tsx|jsx|md|rst|txt|json|toml|ya?ml|cfg|ini|html|css|sh|in)$")
NON_PUBLIC = re.compile(r"(^|/)(tests?|docs?|examples?|bench(marks)?|scripts?|test)(/|$)")
MANIFESTS = ("package.json", "pyproject.toml", "setup.cfg", "setup.py", "MANIFEST.in", "tsconfig.json")


def git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout


def main() -> None:
    variants = json.loads((ROOT / "results" / "variants.json").read_text())
    out = {}
    for repo, v in variants.items():
        ren = WORK / repo / "renamed"
        rc = git(ren, "rev-parse", "HEAD").strip()
        pairs = []
        for l in git(ren, "diff", "--name-status", "-M50%", "HEAD~1", "HEAD").splitlines():
            p = l.split("\t")
            if p[0].startswith("R"):
                pairs.append((p[1], p[2]))
        touched = [l.split("\t")[-1] for l in git(ren, "diff", "--name-only", "HEAD~1", "HEAD").splitlines()]
        # blame: lines in the final tree now attributed to the rename commit
        blamed = 0
        for f in touched:
            if not (ren / f).is_file():
                continue
            por = subprocess.run(["git", "-C", str(ren), "blame", "--line-porcelain", "HEAD", "--", f],
                                 capture_output=True, text=True).stdout
            blamed += sum(1 for l in por.splitlines() if l.startswith(rc))
        total_lines = 0
        files = git(ren, "ls-files").splitlines()
        texts = {}
        for f in files:
            p = ren / f
            if TEXT_EXT.search(f) and p.is_file() and not p.is_symlink() and p.stat().st_size < 1_000_000:
                t = p.read_text(errors="replace")
                texts[f] = t
                total_lines += t.count("\n")
        # history: commits visible for a renamed path with and without --follow
        hist_plain, hist_follow, hist_orig = [], [], []
        for old, new in pairs:
            hist_plain.append(len(git(ren, "log", "--oneline", "--", new).splitlines()))
            hist_follow.append(len(git(ren, "log", "--oneline", "--follow", "--", new).splitlines()))
            hist_orig.append(len(git(ren, "log", "--oneline", "--follow", "HEAD~1", "--", old).splitlines()))
        # stale references: old basenames (with extension) still mentioned in text files
        stale = []
        for old, new in pairs:
            ob = Path(old).name
            if Path(new).name == ob or ob in ("index.md",):
                pass
            if Path(new).name == ob:
                continue
            for f, t in texts.items():
                if f == new:
                    continue
                if re.search(r"(?<![\w.-])" + re.escape(ob) + r"(?![\w])", t):
                    stale.append({"old": old, "file": f})
        # directory renames referenced by manifests
        dir_pairs = [(i["path"], i["proposed_path"]) for i in v["proposals"] if i["kind"] != "file"]
        manifest_hits = []
        for d_old, _ in dir_pairs:
            for m in MANIFESTS:
                p = ren / m
                if p.is_file() and re.search(r"[\"'/ ]" + re.escape(d_old) + r"/?[\"'\s/]", p.read_text()):
                    manifest_hits.append({"dir": d_old, "manifest": m})
        public = [(o, n) for o, n in pairs if not NON_PUBLIC.search(o) and o.endswith((".py", ".js", ".ts", ".mjs", ".cjs"))
                  and not Path(o).name.startswith("_")]
        out[repo] = {
            "paths_moved": len(pairs), "files_touched": len(touched),
            "proposals_files": v["plan_files"], "proposals_dirs": v["plan_dirs"],
            "content_rewritten": v["renames_with_edits"] + v["files_modified_in_place"],
            "lines_changed": v["lines_added"], "tracked_text_lines": total_lines,
            "blame_lines_to_rename_commit": blamed,
            "history_plain_mean": sum(hist_plain) / len(hist_plain) if pairs else 0,
            "history_follow_mean": sum(hist_follow) / len(hist_follow) if pairs else 0,
            "history_orig_mean": sum(hist_orig) / len(hist_orig) if pairs else 0,
            "stale_refs": len(stale), "stale_examples": stale[:5],
            "manifest_dir_refs": manifest_hits,
            "public_module_renames": [f"{o} -> {n}" for o, n in public],
            "multi_symbol_names": [i["path"] + " -> " + i["proposed_path"] for i in v["proposals"]
                                    if re.search(r"among (\d+)", i["reason"]) and int(re.search(r"among (\d+)", i["reason"]).group(1)) >= 5],
        }
        print(repo, {k: val for k, val in out[repo].items() if not isinstance(val, list)}, len(out[repo]["public_module_renames"]), len(out[repo]["multi_symbol_names"]))
    (ROOT / "results" / "rename_cost.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
