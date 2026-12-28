# -*- coding: utf-8 -*-
"""#194: Unit Tests' ``changelog`` job fails when :file:`CHANGELOG.md` has drifted.

``Changelog drift`` runs ``util/changelog_md.py --check`` as a job of its own, so a
drifted :file:`CHANGELOG.md` shows as its own red check and gates through
``required-checks``:

* :class:`TestTheJob`: it runs once, on ``latest``, on every path but
  ``gate-only``, installs nothing, and ``required-checks`` needs it. Under
  ``gate-only``, ``gate``'s full suite makes the same comparison.
* :class:`TestTheStep`: its check, as ``bash -e`` runs it from a checkout holding
  the script and a changelog, passes while :file:`CHANGELOG.md` is in step, and
  fails, naming the drift and writing nothing, once the file is edited or missing.

"""

from __future__ import annotations

import os
import pathlib
import shlex
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import bash_argv
from tests._util_floors import skip_unless_util_latest
from tests.project import test_changelog_md as changelog_tests
from tests.project.test_python_versions import live_outputs, resolve, setups

if TYPE_CHECKING:
    from typing import Any

WORKFLOW = 'unit-tests.yml'
JOB = 'changelog'
#: The job's one step after setup-python.
STEP = 'Check CHANGELOG.md is in step with its source entry'
#: The annotation the step writes on drift.
ERROR = '::error title=CHANGELOG.md has drifted::'


def job() -> 'dict[str, Any]':
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.job(WORKFLOW, JOB)


class TestTheJob(unittest.TestCase):
    """Where ``changelog`` runs, and what it gates."""

    def setUp(self) -> None:
        self.job = job()

    def test_it_is_named_for_its_check(self) -> None:
        self.assertEqual(self.job['name'], 'Changelog drift')

    def test_it_runs_on_every_path_but_gate_only_and_gates(self) -> None:
        self.assertEqual(self.job['if'], '${{ inputs.gate-only != true }}')
        self.assertNotIn('needs', self.job)
        self.assertIn(JOB, _workflows.job(WORKFLOW, 'required-checks')['needs'])

    def test_it_runs_once_on_latest_and_installs_nothing(self) -> None:
        self.assertNotIn('strategy', self.job)
        (step,) = setups(self.job)
        self.assertEqual(resolve(WORKFLOW, JOB, step['with']['python-version']), live_outputs()['latest'])
        entries = self.job['steps']
        self.assertEqual([entry.get('name') for entry in entries[entries.index(step) + 1:]], [STEP])
        for entry in entries:
            with self.subTest(step=entry.get('name', entry.get('uses'))):
                self.assertNotIn('pip', entry.get('run', ''))

    def test_under_gate_only_the_full_suite_checks_the_same(self) -> None:
        """``gate`` runs :file:`tests/project` too, whose repository test makes the same comparison."""
        run = _workflows.job(WORKFLOW, 'gate')['steps'][-1]['run']
        self.assertEqual(shlex.split(run)[:6], ['python', 'util/cap_file_size.py', 'python', '-m', 'pytest', 'tests'])
        self.assertNotIn('--ignore', run)
        self.assertTrue(callable(getattr(changelog_tests.RepositoryStateTests,
                                         'test_committed_changelog_is_in_step_with_the_newest_entry', None)))


@unittest.skipIf(os.name == 'nt' or shutil.which('bash') is None, 'needs bash and a POSIX shell')
class TestTheStep(unittest.TestCase):
    """The check step, as ``bash -e`` runs it from a checkout, with ``python`` this interpreter."""

    def setUp(self) -> None:
        skip_unless_util_latest('util/changelog_md.py')
        (self.step,) = [entry for entry in job()['steps'] if entry.get('name') == STEP]
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-194-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        (self.root / 'bin').mkdir()
        launcher = self.root / 'bin' / 'python'
        launcher.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n', encoding='utf-8')
        launcher.chmod(0o755)

        # The script, a changelog of one entry, and CHANGELOG.md as the script generates it.
        self.checkout = self.root / 'checkout'
        (self.checkout / 'util').mkdir(parents=True)
        shutil.copy(changelog_tests.SCRIPT, self.checkout / 'util')
        source = self.checkout / 'docs' / 'source'
        (source / 'changelog').mkdir(parents=True)
        (source / 'changelog.rst').write_text(changelog_tests.INDEX, encoding='utf-8')
        (source / 'changelog' / '9.9.9.rst').write_text(changelog_tests.ENTRY, encoding='utf-8')
        subprocess.run([sys.executable, 'util/changelog_md.py'], cwd=self.checkout,  # nosec: B603
                       capture_output=True, check=True, timeout=60)
        self.output = self.checkout / 'CHANGELOG.md'
        self.generated = self.output.read_text(encoding='utf-8')

    def run_step(self) -> 'tuple[int, str]':
        """The step's exit status and output."""
        script = self.root / 'step.sh'
        script.write_text(self.step['run'], encoding='utf-8')
        env = {'PATH': f'{self.root / "bin"}{os.pathsep}{os.environ.get("PATH", "")}', 'LC_ALL': 'C'}
        done = subprocess.run(bash_argv('-e', str(script)),  # nosec: B603 B607
                              cwd=self.checkout, env=env, capture_output=True, text=True, check=False, timeout=60)
        return done.returncode, done.stdout + done.stderr

    def test_an_in_step_file_passes(self) -> None:
        status, output = self.run_step()
        self.assertEqual(status, 0, output)
        self.assertIn('is in step with', output)
        self.assertNotIn('::error', output)

    def test_an_edited_file_fails_with_the_diff_and_is_left_as_it_was(self) -> None:
        drifted = self.generated.replace('JSON escaping', 'JSON escapinG', 1)
        self.assertNotEqual(drifted, self.generated)
        self.output.write_text(drifted, encoding='utf-8')

        status, output = self.run_step()

        self.assertEqual(status, 1, output)
        self.assertIn(ERROR, output)
        self.assertIn('-- **Added** -- JSON escapinG', output)
        self.assertIn('+- **Added** -- JSON escaping', output)
        self.assertEqual(self.output.read_text(encoding='utf-8'), drifted)

    def test_a_missing_file_fails(self) -> None:
        self.output.unlink()

        status, output = self.run_step()

        self.assertEqual(status, 1, output)
        self.assertIn(ERROR, output)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
