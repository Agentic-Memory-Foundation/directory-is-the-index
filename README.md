# The Directory Is the Index

Empirical working paper from the [Agentic Memory Foundation](https://github.com/Agentic-Memory-Foundation).

**Paper:** [directory-is-the-index.pdf](directory-is-the-index.pdf) · ACM `manuscript` · 14 pages · November 2026

**Authors:** Parag Paul (RigAi / Agentic Memory Foundation), Saurabh Sarkar (Chicory AI / Agentic Memory Foundation)

## Claim in one line

File and directory names are a retrieval index for coding agents, so they help only queries phrased in the index's vocabulary: on 10 real repositories, physically renaming files with [repo-atlas](https://github.com/Agentic-Memory-Foundation/repo-atlas) barely changed localization of real bug fixes (+0.8 points hit@5), a **virtual rename** (an `AGENTS.md` map, nothing moved) helped more (+4.9 points keyword hit@5), content search beat both (71.7%), and renaming made tests regress in 4 of 10 repositories.

## What we measured (no paid APIs, no LLM calls)

Path-only retrieval hit@5 (percent), simulated grep/glob agent with a 12-call budget:

| Tasks | Condition | BM25 hit@5 | Keyword hit@5 | Agent calls | Agent KB |
| --- | --- | ---: | ---: | ---: | ---: |
| repo-atlas fixture (n=10) | original names | 10.0 | 10.0 | 4.70 | 0.3 |
| | renamed | 100.0 | 100.0 | 2.40 | 0.3 |
| | original + map (virtual) | 100.0 | 100.0 | 2.10 | 1.8 |
| Docstring lookups (n=274) | original names | 30.3 | 27.7 | 5.78 | 47.7 |
| | renamed | 32.1 | 30.3 | 5.81 | 47.9 |
| | original + map (virtual) | 39.8 | 41.2 | 6.80 | 60.7 |
| | content BM25 (reference) | 97.4 | | | |
| Bug-fix commits (n=368) | original names | 22.8 | 23.1 | 7.65 | 119.0 |
| | renamed | 23.6 | 23.9 | 7.63 | 119.0 |
| | original + map (virtual) | 23.9 | 28.0 | 8.79 | 125.7 |
| | renamed + map | 23.9 | 28.3 | 8.77 | 126.2 |
| | content BM25 (reference) | 71.7 | | | |

Paired bootstrap deltas vs original names (95% CI), bug-fix commits: renamed BM25 hit@5 +0.8 [-0.3, +2.2]; original + map keyword hit@5 +4.9 [+1.6, +8.2]; original + map agent calls +1.13 [+0.87, +1.39]. Only 27.2% of bug-fix queries share any token with a target's path, before and after renaming.

Rename cost (repo-atlas `none` backend): 80 paths moved, 227 files edited by import rewriting, at most 0.49% of blamed lines moved to the rename commit, `git log --follow` recovers all history. Test regressions in click (2604 passed before, 1357 failed after: a module renamed `format_filename` collides with the re-exported function of the same name), got (every test file fails: renamed helpers, imports not rewritten), httpx (1 test) and express (1 test). Express's `lib/` became `christopher/` and `npm pack` drops the library code.

The author fixture is favorable by construction; the docstring family is favorable by design. The agent is simulated, not a real LLM agent. See the Limitations section of the paper.

## Repo layout

| Path | Role |
| --- | --- |
| [`paper.tex`](paper.tex) | ACM manuscript source |
| [`directory-is-the-index.pdf`](directory-is-the-index.pdf) | Compiled PDF |
| [`experiments/clone_repos.py`](experiments/clone_repos.py) | Clone the 10 repositories and repo-atlas at pinned commits |
| [`experiments/mine_tasks.py`](experiments/mine_tasks.py) | Mine bug-fix localization tasks from git history (procedure in the docstring and the paper) |
| [`experiments/mine_doc_tasks.py`](experiments/mine_doc_tasks.py) | Docstring lookup tasks (favorable family) |
| [`experiments/setup_fixture.py`](experiments/setup_fixture.py) | repo-atlas `messy_shop` fixture and its tasks |
| [`experiments/build_variants.py`](experiments/build_variants.py) | Original and renamed work trees, rename plans and `AGENTS.md` maps |
| [`experiments/evaluate.py`](experiments/evaluate.py) | Path-only keyword/BM25 retrieval, map-only, content BM25, simulated agent |
| [`experiments/rename_cost.py`](experiments/rename_cost.py) | Files touched, blame, history, stale references, public module renames |
| [`experiments/run_tests.py`](experiments/run_tests.py) | Each repository's test suite before and after renaming |
| [`experiments/analyze.py`](experiments/analyze.py) | Bootstrap CIs, tables, figures and `generated/stats.tex` macros |
| [`data/`](data/) | Tasks, rename plans and maps used in the paper |
| [`experiments/results/`](experiments/results/) | Raw per-task rows, cost, test results and logs |
| [`figures/`](figures/), [`generated/`](generated/) | Generated plots, tables and macros |
| [`references.bib`](references.bib) | Bibliography (every entry verified to exist) |

## Pinned repositories

psf/requests `3c7baaa05a`, pallets/click `08b803cf32`, encode/httpx `7cff5f79bc`, marshmallow-code/marshmallow `f268f0c4d1`, arrow-py/arrow `2224255c4a`, Textualize/rich `3a109ccdff`, axios/axios `9f0f4ddfe7`, expressjs/express `43fca52d28`, pallets/werkzeug `0f43c6ebd4`, sindresorhus/got `c196ad006b`; repo-atlas `16be16f`. Full hashes are in `data/tasks.json`.

## Reproduce

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DIRINDEX_BASE=/path/with/space   # clones, work trees and per-repo test venvs go here (default /workspace)
make clone        # full-history clones at pinned commits
make experiments  # mine tasks, build variants, evaluate, cost, tests (the JS suites need Node.js; we used v24), analyze
make paper        # pdflatex + bibtex
```

Re-mining tasks requires the clones to be at the pinned commits. Test runs need network access for `pip` and `npm` installs.

## Related

- [repo-atlas](https://github.com/Agentic-Memory-Foundation/repo-atlas): the tool under test.
- [Shared Blindness in Agentic AI](https://github.com/Agentic-Memory-Foundation/shared-blindness): why one map read by every agent is a shared component.
