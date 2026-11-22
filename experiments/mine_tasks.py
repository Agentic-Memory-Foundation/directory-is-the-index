#!/usr/bin/env python3
"""Derive file-localization tasks from real bug-fix commits.

For each repository pinned at a commit, walk non-merge history and keep a
commit when:
  * its subject matches a fix keyword (fix, fixes, fixed, bug, correct, resolve,
    regression, crash, handle),
  * it modifies (status M) between 1 and 3 source files, where a source file has
    a .py/.js/.mjs/.cjs/.ts extension and is not a test, doc, example,
    benchmark, script, type declaration (.d.ts) or build file,
  * every such file still exists at the same path in the pinned snapshot.
Subjects that look like maintenance (revert, merge, bump, release,
pre-commit, typo, lint, type-checker names, changelog, docstring, CI, tests,
flaky) are dropped. The query is the commit subject with conventional-commit type and scope,
issue/PR references and fix verbs removed. Queries with fewer than three
content tokens, or that name a target file with its extension, are dropped.
Up to MAX_PER_REPO most recent tasks per repository are kept.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
REPOS = (BASE / "dirindex-repos")
OUT = ROOT.parent / "data" / "tasks.json"
MAX_PER_REPO = 40

SRC_EXT = (".py", ".js", ".mjs", ".cjs", ".ts")
EXCLUDE = re.compile(
    r"(^|/)(tests?|testing|__tests__|spec|docs?|examples?|bench(marks)?|scripts?|tools|"
    r"sandbox|typings|\.github|fixtures?)(/|$)|(^|/)(test_[^/]*|[^/]*_test\.py|[^/]*\.(test|spec)\.[jt]s|"
    r"setup\.py|conftest\.py|noxfile\.py|[^/]*\.d\.ts|[^/]*\.test-d\.ts|[^/]*config\.[jt]s|gulpfile\.js|"
    r"rollup\.config\.[jm]?js|webpack\.config\.js)$"
)
FIX_RE = re.compile(r"\b(fix|fixes|fixed|fixing|bug|bugfix|correct|corrects|resolve|resolves|regression|crash|handle|handles)\b", re.I)
CC_RE = re.compile(r"^\s*[a-zA-Z]+(\([^)]*\))?!?:\s*")
REF_RE = re.compile(r"\(#\d+\)|#\d+|\bgh-\d+\b|\(\s*\)", re.I)
DROP = re.compile(r"\b(fix|fixes|fixed|fixing|bugfix|bug)\b", re.I)
NOISE_RE = re.compile(r"^(revert|merge|bump|release)\b|pre-commit|\btypos?\b|\blint(ing|er)?\b|\b(mypy|pyright|flake8|ruff|eslint|xo)\b|changelog|docstring|\bci\b|\btests?\b|\bflaky\b", re.I)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]+")

REPO_META = {
    "requests": ("psf/requests", "python"),
    "click": ("pallets/click", "python"),
    "httpx": ("encode/httpx", "python"),
    "marshmallow": ("marshmallow-code/marshmallow", "python"),
    "arrow": ("arrow-py/arrow", "python"),
    "rich": ("Textualize/rich", "python"),
    "axios": ("axios/axios", "js"),
    "express": ("expressjs/express", "js"),
    "werkzeug": ("pallets/werkzeug", "python"),
    "got": ("sindresorhus/got", "ts"),
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def is_source(path: str) -> bool:
    return path.endswith(SRC_EXT) and not EXCLUDE.search(path)


def clean_query(subject: str) -> str:
    q = CC_RE.sub("", subject)
    q = REF_RE.sub("", q)
    q = DROP.sub("", q)
    q = re.sub(r"\s+", " ", q).strip(" .:-")
    return q


def main() -> None:
    tasks = []
    meta = {}
    for name, (slug, lang) in REPO_META.items():
        repo = REPOS / name
        head = git(repo, "rev-parse", "HEAD").strip()
        head_files = set(git(repo, "ls-tree", "-r", "--name-only", "HEAD").split("\n"))
        log = git(repo, "log", "--no-merges", "--format=@@@%H%x09%s", "--name-status", "--no-renames", "HEAD")
        kept, seen = [], set()
        for block in log.split("@@@")[1:]:
            lines = [l for l in block.split("\n") if l.strip()]
            sha, subject = lines[0].split("\t", 1)
            if not FIX_RE.search(subject) or NOISE_RE.search(subject):
                continue
            changes = [l.split("\t") for l in lines[1:]]
            src = [c for c in changes if len(c) >= 2 and is_source(c[-1])]
            if not src or len(src) > 3 or any(c[0] != "M" for c in src):
                continue
            targets = sorted({c[1] for c in src})
            if not all(t in head_files for t in targets):
                continue
            q = clean_query(subject)
            if len(TOKEN_RE.findall(q)) < 3 or q.lower() in seen:
                continue
            if any(Path(t).name.lower() in q.lower() for t in targets):
                continue
            seen.add(q.lower())
            kept.append({"repo": name, "id": f"{name}-{sha[:8]}", "commit": sha, "subject": subject,
                         "query": q, "targets": targets})
            if len(kept) >= MAX_PER_REPO:
                break
        tasks.extend(kept)
        meta[name] = {"slug": slug, "lang": lang, "head": head,
                      "head_date": git(repo, "log", "-1", "--format=%cs").strip(),
                      "n_tasks": len(kept),
                      "n_source_files": sum(1 for f in head_files if is_source(f))}
        print(f"{name:14s} {head[:10]} tasks={len(kept):3d} src_files={meta[name]['n_source_files']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"procedure": __doc__, "repos": meta, "tasks": tasks}, indent=1))


if __name__ == "__main__":
    main()
