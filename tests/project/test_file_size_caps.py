# -*- coding: utf-8 -*-
"""#435: each step of Unit Tests and Python Compatibility that runs the tests caps the size of what they write.

* :class:`TestTheSteps`: each line of a ``run:`` that runs the tests -- pytest,
  directly or under ``coverage run``, :mod:`unittest`, or
  ``util/coverage_report.py --base``, which runs the base's -- runs them as
  ``python util/cap_file_size.py ...``, but the line under the ``platforms`` job's
  Windows branch, since Windows has no ``RLIMIT_FSIZE``.
* :class:`TestTheScript`: :file:`util/cap_file_size.py` caps the soft and hard
  limits at its ``LIMIT``, keeps a lower hard one, and execs the command, whose
  exit status is the step's, and which ``SIGXFSZ`` kills unless it is Python.

The source distribution does not ship :file:`.github/`, so :class:`TestTheSteps`
skips there, and :class:`TestTheScript` skips where there is no :mod:`resource`.

"""

from __future__ import annotations

import copy
import importlib.util
import os
import re
import shutil
import signal
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests._workflows import ROOT, WORKFLOWS, load

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any

SCRIPT = ROOT / 'util' / 'cap_file_size.py'
#: The workflows whose test steps are capped.
CAPPED_WORKFLOWS = ('unit-tests.yml', 'python-compatibility.yml')
#: A command that runs the tests: pytest, as a module or a command, :mod:`unittest`, or the base's.
TESTS = re.compile(r'-m\s*(?:pytest|unittest)\b|(?:^|[;&|!(]|\bthen|\bdo)\s*(?:[A-Z_]+=\S+\s+)*pytest\b(?!-)'
                   r'|\butil/coverage_report\.py --base\b', re.M)
#: The cap, opening a command: after an optional ``if !`` and the command's variables.
CAPPED = re.compile(r'(?:if ! )?(?:[A-Z_]+=\S+ )*python util/cap_file_size\.py \S')
#: The branch of the job below that runs where the cap cannot.
WINDOWS = 'if [ "$RUNNER_OS" = "Windows" ]; then'
UNCAPPED_JOB = ('unit-tests.yml', 'platforms')
#: A hard limit well under the script's, for a child to write past.
SMALL = 1 << 20


def uncapped(documents: 'dict[str, Any]') -> 'list[str]':
    """Each line of ``documents``' ``run:`` steps that runs the tests without the cap, as ``file job: line``."""
    found = []
    for name, document in sorted(documents.items()):
        for job_id, spec in (document.get('jobs') or {}).items():
            for step in spec.get('steps') or []:
                windows = False
                for line in str(step.get('run', '')).splitlines():
                    line = line.strip()
                    if line == WINDOWS:
                        windows = True
                    elif line in ('else', 'fi'):
                        windows = False
                    if line.startswith('#') or not TESTS.search(line) or CAPPED.match(line):
                        continue
                    if not (windows and (name, job_id) == UNCAPPED_JOB):
                        found.append(f'{name} {job_id}: {line}')
    return found


def running_tests(documents: 'dict[str, Any]') -> 'set[tuple[str, str]]':
    """Each ``(file, job)`` of ``documents`` with a step that runs the tests."""
    return {(name, job_id) for name, document in documents.items()
            for job_id, spec in (document.get('jobs') or {}).items()
            if any(TESTS.search(str(step.get('run', ''))) for step in spec.get('steps') or [])}


class TestTheSteps(unittest.TestCase):
    """Every test step runs under :file:`util/cap_file_size.py`."""

    def setUp(self) -> None:
        if not WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.documents = {name: load(name) for name in CAPPED_WORKFLOWS}

    def test_every_test_step_runs_under_the_cap(self) -> None:
        self.assertEqual(uncapped(self.documents), [])

    def test_the_scan_finds_each_test_step(self) -> None:
        self.assertEqual(running_tests(self.documents), {('unit-tests.yml', job) for job in (
            'test', 'coverage', 'platforms', 'project-tests', 'gate', 'sdist-tests')})

    def test_the_windows_branch_alone_runs_uncapped(self) -> None:
        [step] = [step for step in self.documents['unit-tests.yml']['jobs']['platforms']['steps']
                  if TESTS.search(str(step.get('run', '')))]
        lines = [line.strip() for line in step['run'].splitlines()]
        start = lines.index(WINDOWS)
        self.assertEqual(lines[start:], [WINDOWS, 'python -m pytest "$@"', 'else',
                                         'python util/cap_file_size.py python -m pytest "$@"', 'fi'])

    def test_an_uncapped_step_is_caught(self) -> None:
        documents = copy.deepcopy(self.documents)
        documents['python-compatibility.yml']['jobs']['compatibility']['steps'].extend(
            {'name': 'Run the tests', 'run': run} for run in (
                'python -m pytest tests', 'pytest tests -p no:cacheprovider', 'python -mpytest tests'))
        jobs = documents['unit-tests.yml']['jobs']
        [gate] = [step for step in jobs['gate']['steps'] if TESTS.search(str(step.get('run', '')))]
        gate['run'] = gate['run'].replace('python util/cap_file_size.py ', '')
        [compare] = [step for step in jobs['coverage']['steps'] if step.get('name') == 'Compare with the base']
        compare['run'] = compare['run'].replace('python util/cap_file_size.py ', '')
        [tests] = [step for step in jobs['test']['steps'] if step.get('id') == 'tests']
        jobs['project-tests']['steps'].append({'run': tests['run'].replace(
            'if [ "$COVERAGE" = "true" ]; then', WINDOWS).replace('python util/cap_file_size.py ', '')})
        self.assertEqual(uncapped(documents), [
            'python-compatibility.yml compatibility: python -m pytest tests',
            'python-compatibility.yml compatibility: pytest tests -p no:cacheprovider',
            'python-compatibility.yml compatibility: python -mpytest tests',
            'unit-tests.yml coverage: BASE_SHA="$base" python util/coverage_report.py --base "$RUNNER_TEMP/base"',
            'unit-tests.yml project-tests: python -m coverage run --parallel-mode -m pytest "$@"',
            'unit-tests.yml project-tests: python -m pytest "$@"',
            'unit-tests.yml gate: python -m pytest tests -p no:cacheprovider',
        ])


@unittest.skipIf(importlib.util.find_spec('resource') is None, 'no resource module, as on Windows')
class TestTheScript(unittest.TestCase):
    """``python util/cap_file_size.py COMMAND ...``, as a step runs it."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-435-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    @staticmethod
    def script() -> 'ModuleType':
        spec = importlib.util.spec_from_file_location('cap_file_size', SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def run_capped(self, *command: 'str', hard: 'int' = 0) -> 'subprocess.CompletedProcess[str]':
        """``command`` under the script, its process given the hard limit ``hard`` first where it is set."""
        def lower() -> 'None':  # pragma: no cover - runs in the child
            import resource  # pylint: disable=import-outside-toplevel
            resource.setrlimit(resource.RLIMIT_FSIZE, (hard, hard))

        return subprocess.run([sys.executable, str(SCRIPT), *command], cwd=self.tmp,  # nosec: B603
                              preexec_fn=lower if hard else None, capture_output=True, text=True, check=False,
                              timeout=60)

    def test_it_caps_soft_and_hard_at_the_limit(self) -> None:
        import resource  # pylint: disable=import-outside-toplevel
        limit = self.script().LIMIT
        _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        expected = limit if hard == resource.RLIM_INFINITY else min(limit, hard)
        read = 'import resource; print(*resource.getrlimit(resource.RLIMIT_FSIZE))'
        done = self.run_capped(sys.executable, '-c', read)
        self.assertEqual((done.returncode, done.stdout), (0, f'{expected} {expected}\n'), done.stderr)
        self.assertEqual(limit, 2 * 1024 ** 3)

    def test_a_lower_hard_limit_is_kept_and_a_python_write_past_it_raises(self) -> None:
        write = f'open("big", "wb").write(bytes({2 * SMALL}))'
        done = self.run_capped(sys.executable, '-c', write, hard=SMALL)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn('File too large', done.stderr)
        self.assertEqual(os.path.getsize(os.path.join(self.tmp, 'big')), SMALL)

    def test_the_signal_kills_any_other_program(self) -> None:
        dd = shutil.which('dd')
        if dd is None:
            self.skipTest('no dd to write with')
        done = self.run_capped(dd, 'if=/dev/zero', 'of=big', f'bs={SMALL}', 'count=2', hard=SMALL)
        self.assertEqual(done.returncode, -signal.SIGXFSZ, done.stderr)

    def test_the_exit_status_is_the_commands(self) -> None:
        done = self.run_capped(sys.executable, '-c', 'raise SystemExit(7)')
        self.assertEqual(done.returncode, 7)

    def test_no_command_is_a_usage_error(self) -> None:
        done = self.run_capped()
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr, 'usage: cap_file_size.py COMMAND [ARGUMENT ...]\n')


if __name__ == '__main__':
    unittest.main()
