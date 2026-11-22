#!/usr/bin/env python3
"""Run each repository's own test suite before and after the repo-atlas rename.

Python repos get one virtualenv each (package installed editable from the variant
under test, plus its declared test dependencies). JS/TS repos get `npm install`
in the original checkout; the renamed checkout reuses that node_modules via a
symlink. The same command is run on both variants and the pass/fail summary is
parsed from the runner output. Results go to results/tests.json.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
import os as _os
BASE = Path(_os.environ.get("DIRINDEX_BASE", "/workspace"))  # where clones, work trees and venvs live

ROOT = Path(__file__).resolve().parent
WORK = (BASE / "dirindex-work")
VENVS = (BASE / "dirindex-venvs")
TIMEOUT = 1500
CLEAR_ADDOPTS = {"arrow"}  # its addopts require pytest-cov; other repos keep their own addopts

PY = {
    "click": (["pytest"], ["tests"]),
    "marshmallow": (["pytest", "simplejson"], ["tests"]),
    "arrow": (["pytest", "pytest-mock", "pytz==2025.2", "simplejson==3.*", "dateparser==1.*"], ["tests"]),
    "rich": (["pytest", "attrs", "typing-extensions"], ["tests"]),
    "werkzeug": (["pytest", "pytest-timeout", "cryptography", "cffi", "ephemeral-port-reserve", "watchdog"], ["tests"]),
    "requests": (["pytest", "pytest-httpbin==2.1.0", "httpbin~=0.10.0", "pytest-mock", "trustme", "PySocks"], ["tests"]),
    "httpx": (None, ["tests"]),  # uses requirements.txt
}
JS = {
    "express": "npx mocha --require test/support/env --reporter dot --check-leaks test/ test/acceptance/",
    "axios": "npx vitest run --project unit",
    "got": "NODE_OPTIONS='--import=tsx/esm' node --test --test-timeout=60000 'test/*.ts'",
}


def sh(cmd, cwd, env=None, timeout=TIMEOUT):
    try:
        r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True, text=True,
                           timeout=timeout, env={**os.environ, **(env or {})})
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        return -9, (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else str(e.stdout)


def parse_pytest(out: str) -> dict:
    # last pytest summary line ("N failed, M passed ... in X.XXs"); exception groups may be printed after it
    lines = [l for l in out.strip().splitlines() if re.search(r"\d+ (passed|failed|errors?)\b.* in [\d.]+s", l)]
    tail = lines[-1].strip("= ") if lines else (out.strip().splitlines()[-1] if out.strip() else "")
    res = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)", tail)}
    if "error" in res:
        res["errors"] = res.pop("error")
    res["summary"] = tail[-200:]
    return res


def parse_js(out: str) -> dict:
    res = {}
    for pat, k in ((r"(\d+) passing", "passed"), (r"(\d+) failing", "failed"), (r"(\d+) pending", "skipped"),
                   (r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", "vitest"), (r"# pass (\d+)", "passed"),
                   (r"# fail (\d+)", "failed"), (r"# skipped (\d+)", "skipped"),
                   (r"\u2139 pass (\d+)", "passed"), (r"\u2139 fail (\d+)", "failed"), (r"\u2139 skipped (\d+)", "skipped")):
        m = re.findall(pat, out)
        if not m:
            continue
        if k == "vitest":
            f, p = m[-1]
            res["passed"], res["failed"] = int(p), int(f or 0)
        else:
            res[k] = int(m[-1])
    res["summary"] = " ".join(out.strip().splitlines()[-3:])[-300:]
    return res


def reparse() -> None:
    """Re-parse saved logs into results/tests.json (keeps rc, refreshes counts and summary)."""
    path = ROOT / "results" / "tests.json"
    results = json.loads(path.read_text())
    for repo, vs in results.items():
        for var, r in vs.items():
            log = ROOT / "results" / "test_logs" / f"{repo}_{var}.log"
            if log.exists():
                parsed = (parse_pytest if repo in PY else parse_js)(log.read_text())
                vs[var] = {"rc": r.get("rc"), **parsed}
    path.write_text(json.dumps(results, indent=1))


def main() -> None:
    if sys.argv[1:] == ["--reparse"]:
        reparse()
        return
    only = set(sys.argv[1:])
    path = ROOT / "results" / "tests.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    for repo, (deps, args) in PY.items():
        if only and repo not in only:
            continue
        venv = VENVS / repo
        if not venv.exists():
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        pip = str(venv / "bin" / "pip")
        if deps is None:
            rc, out = sh([pip, "install", "-q", "-r", "requirements.txt"], cwd=WORK / repo / "orig")
        else:
            rc, out = sh([pip, "install", "-q", *deps], cwd=WORK)
        sh([pip, "install", "-q", "pytest-timeout"], cwd=WORK)
        results[repo] = {"deps_rc": rc}
        for var in ("orig", "renamed"):
            d = WORK / repo / var
            rc, out = sh([pip, "install", "-q", "-e", "."], cwd=d)
            rc, out = sh([str(venv / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", *(["-o", "addopts="] if repo in CLEAR_ADDOPTS else []),
                          "--continue-on-collection-errors", "--timeout=120", *args], cwd=d,
                     env={"PAGER": "cat", "TERM": "dumb", "CI": "1"})
            (ROOT / "results" / "test_logs").mkdir(exist_ok=True)
            (ROOT / "results" / "test_logs" / f"{repo}_{var}.log").write_text(out[-20000:])
            results[repo][var] = {"rc": rc, **parse_pytest(out)}
            print(repo, var, results[repo][var], flush=True)
        path.write_text(json.dumps(results, indent=1))
    for repo, cmd in JS.items():
        if only and repo not in only:
            continue
        o, r = WORK / repo / "orig", WORK / repo / "renamed"
        if not (o / "node_modules").exists():
            sh("npm install --no-audit --no-fund --ignore-scripts", cwd=o)
        if not (r / "node_modules").exists():
            os.symlink(o / "node_modules", r / "node_modules")
        results[repo] = {}
        for var, d in (("orig", o), ("renamed", r)):
            rc, out = sh(cmd, cwd=d)
            (ROOT / "results" / "test_logs").mkdir(exist_ok=True)
            (ROOT / "results" / "test_logs" / f"{repo}_{var}.log").write_text(out[-20000:])
            results[repo][var] = {"rc": rc, **parse_js(out)}
            print(repo, var, results[repo][var], flush=True)
        path.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
