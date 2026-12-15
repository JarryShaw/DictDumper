.PHONY: bootstrap setup pipenv update dist dist-clean dist-build dist-upload git-tag test coverage docs docs-clean docs-autobuild isort vermin vermin-ci pylint mypy bandit pycodestyle mypy-types

export PIPENV_VENV_IN_PROJECT=1
export PIPENV_CACHE_DIR ?= $(CURDIR)/.pipenv-cache
export PIP_CACHE_DIR ?= $(CURDIR)/.pip-cache
export all_proxy=

# One known shell to write recipes against, taken from PATH since Homebrew,
# Linuxbrew and system installs put it in different places.
SHELL  := $(shell command -v bash 2>/dev/null || echo /bin/bash)
VERSION = $(shell cat dictdumper/__init__.py | grep "^__version__" | sed "s/__version__ = '\(.*\)'/\1/")

# The Sphinx project, the one place its path is spelt.
DOCS = doc

# The command prefix that puts the tools on PATH: pipenv locally, empty in CI
# (`make pylint RUN=`), so CI runs these recipes rather than restating their
# flags and the two cannot drift apart.
RUN ?= pipenv run

bootstrap: pipenv
setup: pipenv

update: pipenv
dist: update isort dist-clean dist-build dist-upload

dist-clean:
	mkdir -p sdist eggs wheels
	[ -d dist ] && find dist -iname '*.egg' -exec mv {} eggs \; || true
	[ -d dist ] && find dist -iname '*.whl' -exec mv {} wheels \; || true
	[ -d dist ] && find dist -iname '*.tar.gz' -exec mv {} sdist \; || true

dist-build:
	$(RUN) python -m build

dist-upload:
	$(RUN) twine check dist/*
	$(RUN) twine upload dist/* -r pypi --skip-existing
	$(RUN) twine upload dist/* -r testpypi --skip-existing

git-tag:
	git tag --sign "v$(VERSION)"
	git push --tags

pipenv:
	pipenv install --skip-lock --dev

test:
	$(RUN) python -m pytest -q

coverage:
	$(RUN) coverage run -m pytest -q
	$(RUN) coverage report

docs:
	$(RUN) $(MAKE) -C $(DOCS) html

docs-clean:
	$(RUN) $(MAKE) -C $(DOCS) clean

# The docs Makefile has no `livehtml` target, so this calls sphinx-autobuild directly.
docs-autobuild:
	$(RUN) sphinx-autobuild --watch dictdumper $(DOCS)/source $(DOCS)/build

isort:
	$(RUN) isort -l100 -pdictdumper --skip-glob '**/__init__.py' dictdumper
	$(RUN) isort -l100 -pdictdumper util/*.py

# Flag sets are variables so that `vermin` and `vermin-ci` share one.
VERMIN_FLAGS = --eval-annotations -vv
# `--py-version` is the `requires-python` floor: pylint otherwise assumes the
# Python it runs on, and skips W1514 (`open` without an encoding) from 3.15,
# whose default is UTF-8 (PEP 686).
PYLINT_FLAGS = --load-plugins=pylint.extensions.check_elif,pylint.extensions.docstyle,pylint.extensions.overlapping_exceptions --disable=all --enable=F,E,W,R,basic,classes,format,imports,refactoring,else_if_used,docstyle,use-implicit-booleaness-not-comparison-to-string,overlapping-except --disable=blacklisted-name,invalid-name,missing-class-docstring,missing-function-docstring,missing-module-docstring,design,too-many-lines,too-many-nested-blocks,broad-except,singleton-comparison,ungrouped-imports --max-line-length=120 --init-import=yes --py-version=3.11
MYPY_FLAGS = --follow-imports=silent --ignore-missing-imports --show-column-numbers --show-error-codes
BANDIT_FLAGS = -r
PYCODESTYLE_FLAGS = --max-line-length=120

vermin:
	mkdir -p temp
	$(RUN) vermin $(VERMIN_FLAGS) dictdumper > temp/vermin.txt
	command -v code >/dev/null && code temp/vermin.txt || cat temp/vermin.txt

# What CI runs: the report goes to stdout and vermin's exit status propagates,
# where `vermin` stops at the redirect with the report unread.
vermin-ci:
	$(RUN) vermin $(VERMIN_FLAGS) dictdumper

pylint:
	$(RUN) pylint $(PYLINT_FLAGS) dictdumper

mypy:
	$(RUN) mypy $(MYPY_FLAGS) dictdumper

bandit:
	$(RUN) bandit $(BANDIT_FLAGS) dictdumper

pycodestyle:
	$(RUN) pycodestyle $(PYCODESTYLE_FLAGS) dictdumper

mypy-types:
	$(RUN) mypy --install-types
