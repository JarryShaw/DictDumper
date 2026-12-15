# -*- coding: utf-8 -*-
"""The coverage leg's report: gather its data, combine it, and summarise it (#149).

The coverage leg of :file:`.github/workflows/unit-tests.yml`'s ``test`` job, on
``latest``, runs the suite under ``coverage run --parallel-mode``, writes its tests
step's ``outcome`` to :data:`OUTCOME` beside the data, and uploads both as the
``coverage-data`` artifact. The ``coverage`` job downloads that into a directory
and runs ``python util/coverage_report.py <directory>`` in the checkout:

1. :func:`gather`: the data files moved into the checkout, and the tests' outcome
   read. Data that did not arrive writes **Coverage not reported** to the job
   summary and an ``::error`` annotation, and exits 1.
2. :data:`COMMANDS`: ``coverage combine``, ``report``, ``html`` into
   ``coverage-html/`` and ``json`` into ``coverage.json``, reading
   :file:`pyproject.toml`'s ``[tool.coverage.*]``. The first to fail ends the script
   with its exit status.
3. :func:`summary`: writes ``coverage-comment/coverage-summary.json``, the numbers
   coverage-comment.yml renders as a pull-request comment, and appends the
   per-module table to ``$GITHUB_STEP_SUMMARY``. A total measured over failing tests
   is marked partial; ``PYTHON`` and ``SHA`` name the version and the commit.

"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import shutil
# coverage, with a fixed argument list and no shell.
import subprocess  # nosec B404
import sys
from typing import TYPE_CHECKING

try:  # run as `python util/<script>.py`, with util/ first on sys.path
    import _actions
except ImportError:  # imported as util.<script>, or loaded by path, from the repository root
    from util import _actions

if TYPE_CHECKING:
    from typing import Optional, TextIO

__all__ = ['COMMANDS', 'OUTCOME', 'SUMMARY', 'gather', 'main', 'module', 'summary']

#: The file the coverage leg writes beside its data: its tests step's ``outcome``.
OUTCOME = 'coverage-tests-outcome'
#: What :func:`summary` writes for coverage-comment.yml, relative to the checkout.
SUMMARY = os.path.join('coverage-comment', 'coverage-summary.json')
#: The coverage commands between :func:`gather` and :func:`summary`, each run as ``python -m coverage``.
COMMANDS = (
    ('combine',),
    ('report',),
    ('html', '-d', 'coverage-html'),
    ('json', '-o', 'coverage.json'),
)
#: The per-file counts :func:`summary` adds up by module.
KEYS = ('num_statements', 'missing_lines', 'num_branches', 'num_partial_branches',
        'covered_lines', 'covered_branches')


def _not_reported(why: 'str') -> 'int':
    """Say no total is reported, and why, in the job summary and an error annotation; 1."""
    _actions.summary(f'**Coverage not reported:** {why}.')
    _actions.annotate('error', f'Coverage data is incomplete: {why}.')
    return 1


def gather(part: 'str') -> 'tuple[int, str]':
    """Move the data files the coverage leg uploaded to ``part`` into the checkout; the exit status and the outcome.

    ``part`` holds :data:`OUTCOME` and the ``.coverage.*`` files. Either missing
    fails before anything is moved.

    """
    outcome = os.path.join(part, OUTCOME)
    files = glob.glob(os.path.join(part, '.coverage.*'))
    if not os.path.isfile(outcome) or not files:
        return _not_reported(f'no data in {part}' if os.path.isfile(outcome) else f'no {OUTCOME} in {part}'), ''
    with open(outcome, encoding='utf-8') as file:
        tests = file.read().strip()
    print(f'{part}: {len(files)} data files, tests {tests}')
    for path in files:
        shutil.move(path, os.path.basename(path))
    return 0, tests


def module(path: 'str') -> 'str':
    """The row ``path``, a measured file, counts under: a top-level module, or a subpackage whole."""
    parts = path.replace(os.sep, '/').split('/')
    return '/'.join(parts[:2])


def _percent(counts: 'collections.Counter[str]') -> 'float':
    total = counts['num_statements'] + counts['num_branches']
    return 100.0 * (counts['covered_lines'] + counts['covered_branches']) / total if total else 100.0


def summary(page: 'TextIO', tests: 'str') -> 'int':
    """Write :data:`SUMMARY` from ``coverage.json``, and the table to ``page``; 0.

    ``tests`` is the tests' outcome, which marks a total measured over failing
    tests as partial.

    """
    with open('coverage.json', encoding='utf-8') as file:
        data = json.load(file)
    modules = collections.defaultdict(collections.Counter)  # type: dict[str, collections.Counter[str]]
    for path, info in data['files'].items():
        modules[module(path)].update({name: info['summary'][name] for name in KEYS})
    rows = [[name, counts['num_statements'], counts['missing_lines'], counts['num_branches'],
             counts['num_partial_branches'], round(_percent(counts), 2)] for name, counts in sorted(modules.items())]
    total = round(data['totals']['percent_covered'], 2)
    os.makedirs(os.path.dirname(SUMMARY), exist_ok=True)
    with open(SUMMARY, 'w', encoding='utf-8') as file:
        json.dump({'total': total, 'tests': tests, 'modules': rows, 'python': os.environ['PYTHON']}, file)
    status = '' if tests == 'success' else f' -- **tests {tests}**, so this is partial'
    print(f"**Coverage: {total:.2f}%**{status} (Python {os.environ['PYTHON']}, "
          f"`{os.environ['SHA'][:9]}`)", file=page)
    print(file=page)
    print('| Module | Statements | Missed | Branches | Partial | Cover |', file=page)
    print('|---|--:|--:|--:|--:|--:|', file=page)
    for row in rows:
        print('| `{}` | {} | {} | {} | {} | {:.2f}% |'.format(*row), file=page)
    print(file=page)
    print('Per-file detail: the `coverage-html` artifact of this run.', file=page)
    return 0


def main(argv: 'Optional[list[str]]' = None) -> 'int':
    """Gather ``part``, run :data:`COMMANDS` and write :func:`summary`; the exit status of the first to fail."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('part', help='the directory the coverage leg uploaded')
    args = parser.parse_args(argv)
    status, tests = gather(args.part)
    if status:
        return status
    for command in COMMANDS:
        sys.stdout.flush()
        status = subprocess.run([sys.executable, '-m', 'coverage', *command], check=False).returncode  # nosec B603
        if status:
            return status
    with _actions.open_summary() as page:
        return summary(page, tests)


if __name__ == '__main__':
    sys.exit(main())
