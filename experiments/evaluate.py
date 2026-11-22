#!/usr/bin/env python3
"""Path-only retrieval, map-based localization and a simulated grep/glob agent.

Conditions (all on the same tasks):
  orig          original paths
  renamed       repo-atlas `none` backend renames (targets followed through git renames)
  orig+map      original paths plus the AGENTS.md feature row text (virtual rename)
  renamed+map   renamed paths plus the map generated after renaming
  map-only      feature row descriptions only, original tree (no path tokens)
  content       BM25 over full file contents, original tree (reference, not a path method)
"""
from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from textutil import BM25, keyword_scores, path_text, rank, tokens
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
WORK = (BASE / "dirindex-work")
TEXT_EXT = re.compile(r"\.(py|pyi|js|mjs|cjs|ts|tsx|jsx|md|rst|txt|json|toml|ya?ml|cfg|ini|html|css|sh)$")
MAX_BYTES = 1_000_000
BUDGET = 12  # max tool calls for the simulated agent


def git(cwd: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True).stdout


def load_tree(d: Path) -> dict[str, str]:
    files = {}
    for f in git(d, "ls-files").splitlines():
        if not TEXT_EXT.search(f) or Path(f).name in ("AGENTS.md",):
            continue
        p = d / f
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_BYTES:
            continue
        files[f] = p.read_text(errors="replace")
    return files


def parse_map(text: str) -> dict[str, str]:
    rows, cur = {}, None
    in_features = False
    for line in text.splitlines():
        if line.startswith("### "):
            in_features = line.strip().lower() == "### features"
            cur = None
            continue
        m = re.match(r"^- `([^`]+)`:\s*(.*)$", line)
        if m:
            cur = m.group(1) if in_features and not m.group(1).endswith("/") else None
            if cur:
                rows[cur] = m.group(2)
        elif cur and line.strip():
            rows[cur] += " " + line.strip()
    return rows


def rename_map(ren: Path) -> dict[str, str]:
    mp = {}
    for l in git(ren, "diff", "--name-status", "-M50%", "HEAD~1", "HEAD").splitlines():
        parts = l.split("\t")
        if parts[0].startswith("R"):
            mp[parts[1]] = parts[2]
    return mp


def metrics(ranked: list[str], targets: set[str]) -> dict:
    r = next((i + 1 for i, f in enumerate(ranked) if f in targets), None)
    return {"rank": r, "hit1": int(r == 1), "hit5": int(r is not None and r <= 5), "rr": 1.0 / r if r else 0.0}


class Agent:
    """Deterministic glob/grep agent. Counts tool calls and bytes returned to the model."""

    def __init__(self, files: dict[str, str], docs: dict[str, list[str]], map_text: str | None):
        self.files, self.docs, self.map_text = files, docs, map_text
        self.path_bm25 = BM25(docs)
        self.content_tok = {f: set(tokens(t)) for f, t in files.items()}
        self.content_bm25 = BM25({f: tokens(t) for f, t in files.items()})
        self.lower = {f: f.lower() for f in files}

    def run(self, q: list[str], targets: set[str]) -> dict:
        calls, nbytes, opened = 0, 0, set()

        def open_file(f):
            nonlocal calls, nbytes
            calls += 1
            nbytes += len(self.files[f].encode())
            opened.add(f)
            return f in targets

        def done(how):
            return {"found": int(how is not None), "how": how, "calls": calls, "bytes": nbytes}

        qset = list(dict.fromkeys(q))
        pscore = self.path_bm25.score(qset)
        # 0. map first, if one exists
        if self.map_text is not None:
            calls += 1
            nbytes += len(self.map_text.encode())
            for f in rank(pscore)[:2]:
                if open_file(f):
                    return done("map")
        # 1. globs on path substrings, rarest path keyword first
        idf = self.path_bm25.idf
        kws = sorted({t for t in qset if len(t) >= 3}, key=lambda t: (-idf.get(t, 99.0), t))
        for kw in kws[:3]:
            if calls >= BUDGET:
                return done(None)
            calls += 1
            hits = [f for f in self.files if kw in self.lower[f]]
            nbytes += sum(len(f) + 1 for f in hits)
            if 1 <= len(hits) <= 8:
                cand = [f for f in sorted(hits, key=lambda f: (-pscore.get(f, 0.0), len(f), f)) if f not in opened]
                if cand and calls < BUDGET and open_file(cand[0]):
                    return done("glob")
        # 2. content grep, rarest content keyword first, open best BM25 matches
        cidf = self.content_bm25.idf
        ckws = sorted({t for t in qset if len(t) >= 3 and t in cidf}, key=lambda t: (-cidf[t], t))
        cscore = self.content_bm25.score(qset)
        for kw, n_open in zip(ckws[:2], (3, 2)):
            if calls >= BUDGET:
                return done(None)
            calls += 1
            hits = [f for f in self.files if kw in self.content_tok[f]]
            nbytes += sum(len(f) + 1 for f in hits)
            cand = [f for f in sorted(hits, key=lambda f: (-cscore.get(f, 0.0), len(f), f)) if f not in opened]
            for f in cand[:n_open]:
                if calls >= BUDGET:
                    return done(None)
                if open_file(f):
                    return done("grep")
        return done(None)


def main() -> None:
    import sys
    family = sys.argv[1] if len(sys.argv) > 1 else "commits"
    src = {"commits": "tasks.json", "docs": "doc_tasks.json", "fixture": "fixture_tasks.json"}[family]
    td = json.loads((DATA / src).read_text())
    by_repo = defaultdict(list)
    for t in td["tasks"]:
        by_repo[t["repo"]].append(t)
    rows = []
    repo_info = {}
    for repo, tasks in by_repo.items():
        orig_files = load_tree(WORK / repo / "orig")
        ren_files = load_tree(WORK / repo / "renamed")
        rmap = rename_map(WORK / repo / "renamed")
        map_text_o = (DATA / "maps" / f"{repo}_orig.md").read_text()
        map_text_r = (DATA / "maps" / f"{repo}_renamed.md").read_text()
        mo, mr = parse_map(map_text_o), parse_map(map_text_r)
        conds = {
            "orig": (orig_files, {f: tokens(path_text(f)) for f in orig_files}, None),
            "renamed": (ren_files, {f: tokens(path_text(f)) for f in ren_files}, None),
            "orig+map": (orig_files, {f: tokens(path_text(f)) + tokens(mo.get(f, "")) for f in orig_files}, map_text_o),
            "renamed+map": (ren_files, {f: tokens(path_text(f)) + tokens(mr.get(f, "")) for f in ren_files}, map_text_r),
            "map-only": (orig_files, {f: tokens(mo.get(f, "")) for f in orig_files}, map_text_o),
        }
        content_bm25 = BM25({f: tokens(t) for f, t in orig_files.items()})
        agents = {c: Agent(files, docs, mt) for c, (files, docs, mt) in conds.items() if c != "map-only"}
        bm25s = {c: BM25(docs) for c, (_, docs, _) in conds.items()}
        n_targets_renamed = 0
        for t in tasks:
            q = tokens(t["query"])
            tg_o = set(t["targets"])
            tg_r = {rmap.get(x, x) for x in t["targets"]}
            n_targets_renamed += int(tg_o != tg_r)
            for c, (files, docs, _) in conds.items():
                tg = tg_r if c.startswith("renamed") else tg_o
                assert all(x in files for x in tg), (repo, c, tg)
                kw = metrics(rank(keyword_scores(docs, q)), tg)
                bm = metrics(rank(bm25s[c].score(q)), tg)
                row = {"repo": repo, "task": t["id"], "cond": c, "targets_changed": int(tg_o != tg_r),
                       **{f"kw_{k}": v for k, v in kw.items()}, **{f"bm25_{k}": v for k, v in bm.items()}}
                if c in agents:
                    row.update({f"agent_{k}": v for k, v in agents[c].run(q, tg).items()})
                rows.append(row)
            cm = metrics(rank(content_bm25.score(q)), tg_o)
            rows.append({"repo": repo, "task": t["id"], "cond": "content", "targets_changed": int(tg_o != tg_r),
                         **{f"bm25_{k}": v for k, v in cm.items()}})
        repo_info[repo] = {"n_files": len(orig_files), "n_tasks": len(tasks),
                           "tasks_with_renamed_target": n_targets_renamed,
                           "map_feature_rows": len(mo),
                           "map_bytes": len(map_text_o.encode()),
                           "repo_bytes": sum(len(v.encode()) for v in orig_files.values())}
        print(repo, repo_info[repo], flush=True)
    (ROOT / "results" / f"eval_rows_{family}.json").write_text(json.dumps(rows))
    (ROOT / "results" / f"eval_repos_{family}.json").write_text(json.dumps(repo_info, indent=1))


if __name__ == "__main__":
    main()
