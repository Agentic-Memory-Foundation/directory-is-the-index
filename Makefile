.PHONY: paper experiments clone clean all

PDF = directory-is-the-index.pdf
PY ?= python3

# Clones, work trees and test virtualenvs live under $(DIRINDEX_BASE) (default /workspace).
clone:
	cd experiments && $(PY) clone_repos.py

experiments:
	cd experiments && $(PY) mine_tasks.py
	cd experiments && $(PY) mine_doc_tasks.py
	cd experiments && $(PY) setup_fixture.py
	cd experiments && $(PY) build_variants.py
	cd experiments && $(PY) evaluate.py fixture
	cd experiments && $(PY) evaluate.py docs
	cd experiments && $(PY) evaluate.py commits
	cd experiments && $(PY) rename_cost.py
	cd experiments && $(PY) run_tests.py
	cd experiments && $(PY) analyze.py

paper:
	@if command -v latexmk > /dev/null 2>&1; then \
		latexmk -pdf -interaction=nonstopmode paper.tex; \
	elif command -v pdflatex > /dev/null 2>&1; then \
		pdflatex -interaction=nonstopmode paper.tex; \
		bibtex paper; \
		pdflatex -interaction=nonstopmode paper.tex; \
		pdflatex -interaction=nonstopmode paper.tex; \
	else \
		echo "Neither latexmk nor pdflatex found."; \
		exit 1; \
	fi
	@test -f paper.pdf && cp -f paper.pdf $(PDF)

all: clone experiments paper

clean:
	rm -f paper.aux paper.bbl paper.blg paper.log paper.out paper.toc
	rm -f paper.fls paper.fdb_latexmk paper.synctex.gz
