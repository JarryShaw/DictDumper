# -*- coding: utf-8 -*-
"""#434: Unit Tests' ``platforms`` job runs the unit suite on Windows and macOS.

The wheel and the noarch conda package install on both, and the dumpers write in
text mode, so the job is pinned: one leg a system on a literal ``os`` axis;
``latest`` from :file:`.github/python-versions.toml`; LF line endings set before
the checkout, and every ``run:`` in bash, Windows' default being PowerShell;
:file:`tests/` less :file:`tests/project`, on the diffs ``test`` runs on; a cap
on each step that can run long, under the job's, since a job past its cap is
cancelled, which ``continue-on-error`` is not documented to contain; and no
gate: ``required-checks`` does not need it, and the job, not a step, continues on
error, so Python Versions reads none of its labels.

The source distribution does not ship :file:`.github/`, so these skip there, as
they do without PyYAML.

"""

from __future__ import annotations

import importlib.util
import tomllib
import unittest
from typing import TYPE_CHECKING

from tests._workflows import HAS_YAML, NO_YAML, ROOT, WORKFLOWS, load, pinned

if TYPE_CHECKING:
    from typing import Any

WORKFLOW = 'unit-tests.yml'
JOB = 'platforms'
#: The steps that can run long, by name or action, each with a cap of its own.
LONG = ('actions/setup-python', 'Install package and test dependencies', 'Run unit tests')
#: The fewest minutes the job may keep beside the capped steps', for the other steps, as PyPCAPKit's
#: Windows leg keeps.
REST = 5


def update_python_versions() -> 'Any':
    """:file:`util/update_python_versions.py`, loaded by path."""
    spec = importlib.util.spec_from_file_location('update_python_versions', ROOT / 'util' / 'update_python_versions.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestTheJob(unittest.TestCase):
    """The ``platforms`` job of :file:`.github/workflows/unit-tests.yml`."""

    def setUp(self) -> None:
        if not WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        if not HAS_YAML:
            self.skipTest(NO_YAML)
        self.jobs = load(WORKFLOW)['jobs']
        self.job = self.jobs[JOB]
        self.steps = self.job['steps']

    def test_one_leg_a_system_on_latest(self) -> None:
        self.assertEqual(self.job['name'], 'Python ${{ needs.python-versions.outputs.latest }} on ${{ matrix.system }}')
        self.assertEqual(self.job['runs-on'], '${{ matrix.os }}')
        self.assertEqual(self.job['strategy'], {'fail-fast': False, 'matrix': {
            'os': ['windows-latest', 'macos-latest'],
            'include': [{'os': 'windows-latest', 'system': 'Windows'}, {'os': 'macos-latest', 'system': 'macOS'}]}})
        self.assertEqual(self.job['needs'], ['changes', 'python-versions'])
        [setup] = [step for step in self.steps if pinned(step.get('uses'), 'actions/setup-python')]
        self.assertEqual(setup['with'], {'python-version': '${{ needs.python-versions.outputs.latest }}',
                                         'cache': 'pip'})

    def test_python_versions_reads_none_of_its_labels(self) -> None:
        """A failing step there fails no run, so the weekly job holds no version to its builds; without
        ``continue-on-error`` they would hold ``latest`` alone, the version it installs."""
        upv = update_python_versions()
        mine = set(self.job['strategy']['matrix']['os'])
        workflows = upv.load_workflows(ROOT)
        labels = upv.workflow_labels(workflows)
        self.assertEqual(mine & {*labels['supported'], *labels['latest']}, set())
        del workflows[WORKFLOW]['jobs'][JOB]['continue-on-error']
        labels = upv.workflow_labels(workflows)
        self.assertEqual((mine & set(labels['supported']), mine & set(labels['latest'])), (set(), mine))

    def test_lf_line_endings_come_before_the_checkout(self) -> None:
        eol, checkout = self.steps[:2]
        self.assertEqual(eol['name'], 'Keep LF line endings')
        self.assertEqual(eol['run'].splitlines(), ['git config --global core.autocrlf false',
                                                   'git config --global core.eol lf'])
        self.assertTrue(pinned(checkout['uses'], 'actions/checkout'))
        self.assertEqual(checkout['with'], {'persist-credentials': False})

    def test_every_run_is_bash(self) -> None:
        runs = [step for step in self.steps if 'run' in step]
        self.assertEqual(len(runs), 3)
        for step in runs:
            with self.subTest(step=step['name']):
                self.assertEqual(step.get('shell'), 'bash')

    def test_it_runs_the_unit_suite_where_test_does(self) -> None:
        self.assertEqual(self.job['if'], self.jobs['test']['if'])
        install, tests = self.steps[-2:]
        self.assertEqual(install['run'], "python -m pip install -e '.[test]'")
        self.assertEqual(tests['name'], 'Run unit tests')
        self.assertEqual(tests['run'].splitlines()[0], 'set -- tests --ignore=tests/project -p no:cacheprovider')

    def test_a_hang_fails_a_step_before_the_job_is_cancelled(self) -> None:
        """A job past its cap is cancelled, which ``continue-on-error`` is not documented to contain, and a
        step past its own fails, which it does: so each step that can run long has a cap, the caps leave at
        least :data:`REST` of the job's minutes, and the tests' leaves pytest-timeout's timeout half of it."""
        caps = {step.get('name') or step['uses'].partition('@')[0]: step['timeout-minutes']
                for step in self.steps if 'timeout-minutes' in step}
        self.assertEqual(sorted(caps), sorted(LONG))
        for name, cap in caps.items():
            with self.subTest(step=name):
                self.assertIsInstance(cap, int)
                self.assertGreater(cap, 0, 'a cap of 0 caps nothing')
        self.assertLessEqual(sum(caps.values()) + REST, self.job['timeout-minutes'])
        pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        self.assertGreaterEqual(caps['Run unit tests'] * 60, 2 * pyproject['tool']['pytest']['ini_options']['timeout'])

    def test_it_gates_nothing(self) -> None:
        """The job continues on error, so a red leg fails no run, which Pages waits on; no step does, so the
        leg's check run reads red."""
        self.assertNotIn(JOB, self.jobs['required-checks']['needs'])
        self.assertIs(self.job['continue-on-error'], True)
        for step in self.steps:
            with self.subTest(step=step.get('name') or step.get('uses')):
                self.assertNotIn('continue-on-error', step)


if __name__ == '__main__':
    unittest.main()
