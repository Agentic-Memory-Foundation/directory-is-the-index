#!/usr/bin/env python3
"""Task family B (favorable by construction): docstring-derived feature lookups.

For each pinned repository, collect public functions and classes in source files
(same source-file filter as mine_tasks.py) that carry a docstring (Python) or a
JSDoc block (JS/TS). The query is the first sentence of that documentation; the
target is the file that defines the symbol. Sentences with fewer than four
content tokens, or that contain the target file name, are dropped; duplicate
queries are dropped. Up to MAX_PER_REPO tasks are sampled per repository with a
fixed seed. Because repo-atlas derives names and map rows from the same symbols
and docstrings, this family favors it in the same way the author's fixture does.
"""
from __future__ import annotations

import ast
import json
import random
import re
import subprocess
from pathlib import Path

from mine_tasks import REPOS, is_source
from textutil import tokens

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
MAX_PER_REPO = 30
SEED = 20261122
JSDOC = re.compile(r"/\*\*(.*?)\*/\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\s*\*?\s*([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=|([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{)", re.S)


def first_sentence(doc: str) -> str:
    lines = []
    for l in doc.strip().splitlines():
        l = l.strip().lstrip("*").strip()
        if not l or l.startswith("@") or l.startswith(":"):
            if lines:
                break
            continue
        lines.append(l)
    text = " ".join(lines)
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return (m.group(1) if m else text).strip()


def py_docs(src: str):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
            d = ast.get_docstring(node)
            if d:
                yield node.name, first_sentence(d)


def js_docs(src: str):
    for m in JSDOC.finditer(src):
        name = next((g for g in m.groups()[1:] if g), None)
        if name and not name.startswith("_") and name not in ("if", "for", "while", "switch", "catch", "return"):
            yield name, first_sentence(m.group(1))


def main() -> None:
    meta = json.loads((DATA / "tasks.json").read_text())["repos"]
    tasks = []
    for repo, m in meta.items():
        files = subprocess.run(["git", "-C", str(REPOS / repo), "ls-tree", "-r", "--name-only", m["head"]],
                               capture_output=True, text=True, check=True).stdout.split()
        cands, seen = [], set()
        for f in sorted(files):
            if not is_source(f):
                continue
            src = subprocess.run(["git", "-C", str(REPOS / repo), "show", f"{m['head']}:{f}"],
                                 capture_output=True, text=True).stdout
            gen = py_docs(src) if f.endswith(".py") else js_docs(src)
            for name, sent in gen:
                if len(tokens(sent)) < 4 or Path(f).name.lower() in sent.lower() or sent.lower() in seen:
                    continue
                seen.add(sent.lower())
                cands.append({"repo": repo, "id": f"{repo}-doc-{len(cands)}", "symbol": name, "query": sent, "targets": [f]})
        random.Random(SEED).shuffle(cands)
        pick = cands[:MAX_PER_REPO]
        tasks.extend(pick)
        print(f"{repo:12s} candidates={len(cands):4d} kept={len(pick)}")
    (DATA / "doc_tasks.json").write_text(json.dumps({"procedure": __doc__, "tasks": tasks}, indent=1))


if __name__ == "__main__":
    main()
