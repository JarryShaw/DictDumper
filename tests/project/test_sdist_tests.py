# -*- coding: utf-8 -*-
"""#201: Unit Tests runs :file:`tests` from the extracted sdist.

The sdist leaves out :file:`docs/`, :file:`.github/` and the :file:`Makefile`, and
:file:`MANIFEST.in` says a test reading such a file skips. ``sdist-tests`` holds
every test to that:

* :class:`TestTheJob`: it runs once, on ``latest``, on every path but
  ``gate-only``, and ``required-checks`` needs it.
* :class:`TestTheSteps`: its steps, as ``bash -e`` runs them with a stand-in
  ``python``, build the sdist in the checkout, extract it outside the checkout,
  install it with the ``test`` extra and run ``tests`` from the extracted tree.

"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess  # nosec: B404
import tempfile
import textwrap
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_codeql_report import write_launcher
from tests.project.test_python_versions import live_outputs, resolve, setups

if TYPE_CHECKING:
    from typing import Any

WORKFLOW = 'unit-tests.yml'
JOB = 'sdist-tests'
#: The steps after setup-python, in order.
STEPS = ('Build and extract the sdist', 'Install the sdist and its test dependencies', 'Run the tests from the sdist')
#: A stand-in ``python``: logs its arguments and working directory to
#: ``$FAKE_PYTHON_LOG`` and, unless ``$FAKE_NO_SDIST`` is set, has ``-m build``
#: write an sdist holding ``pyproject.toml`` and ``tests/`` into ``--outdir``.
FAKE_PYTHON = textwrap.dedent('''\
    import io, json, os, sys, tarfile
    args = sys.argv[1:]
    with open(os.environ['FAKE_PYTHON_LOG'], 'a', encoding='utf-8') as file:
        file.write(json.dumps({'args': args, 'cwd': os.getcwd()}) + '\\n')
    if args[:2] == ['-m', 'build'] and not os.environ.get('FAKE_NO_SDIST'):
        outdir = args[args.index('--outdir') + 1]
        os.makedirs(outdir, exist_ok=True)
        with tarfile.open(os.path.join(outdir, 'dictdumper-0.0.0.tar.gz'), 'w:gz') as archive:
            for name in ('pyproject.toml', 'tests/__init__.py'):
                archive.addfile(tarfile.TarInfo(f'dictdumper-0.0.0/{name}'), io.BytesIO())
''')


def job() -> 'dict[str, Any]':
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.job(WORKFLOW, JOB)


class TestTheJob(unittest.TestCase):
    """Where ``sdist-tests`` runs, and what it gates."""

    def setUp(self) -> None:
        self.job = job()

    def test_it_runs_on_every_path_but_gate_only_and_gates(self) -> None:
        self.assertEqual(self.job['if'], '${{ inputs.gate-only != true }}')
        self.assertIn(JOB, _workflows.job(WORKFLOW, 'required-checks')['needs'])

    def test_it_runs_once_on_latest(self) -> None:
        self.assertNotIn('strategy', self.job)
        (step,) = setups(self.job)
        self.assertEqual(resolve(WORKFLOW, JOB, step['with']['python-version']), live_outputs()['latest'])

    def test_its_steps_follow_setup_python(self) -> None:
        entries = self.job['steps']
        (step,) = setups(self.job)
        self.assertEqual(tuple(entry.get('name') for entry in entries[entries.index(step) + 1:]), STEPS)


@unittest.skipIf(os.name == 'nt' or shutil.which('bash') is None or shutil.which('tar') is None,
                 'needs bash, tar and a POSIX shell')
class TestTheSteps(unittest.TestCase):
    """The job's steps, as ``bash -e`` runs them in turn from a checkout, with a stand-in ``python``."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-201-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        # Resolved, as the working directory the stand-in logs is.
        self.root = pathlib.Path(tmp.name).resolve()
        for name in ('bin', 'checkout', 'runner'):
            (self.root / name).mkdir()
        write_launcher(self.root / 'bin', 'python', FAKE_PYTHON)
        self.log = self.root / 'log.jsonl'

    def run_steps(self, **env: 'str') -> 'tuple[str, str]':
        """Each of :data:`STEPS` in turn until one fails: the one that failed, if any, and its output."""
        environ = {'PATH': f'{self.root / "bin"}{os.pathsep}{os.environ.get("PATH", "")}', 'LC_ALL': 'C',
                   'RUNNER_TEMP': str(self.root / 'runner'), 'FAKE_PYTHON_LOG': str(self.log), **env}
        for entry in job()['steps']:
            if entry.get('name') not in STEPS:
                continue
            script = self.root / 'step.sh'
            script.write_text(entry['run'], encoding='utf-8')
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', str(script)],  # nosec: B603 B607
                                  cwd=self.root / 'checkout', env=environ, capture_output=True, text=True,
                                  check=False, timeout=60)
            if done.returncode:
                return entry['name'], done.stdout + done.stderr
        return '', ''

    def calls(self, *prefix: 'str') -> 'list[dict[str, Any]]':
        """Each run of the stand-in whose arguments start with ``prefix``."""
        found = [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()]
        return [call for call in found if call['args'][:len(prefix)] == list(prefix)]

    def test_the_tests_run_from_the_extracted_sdist(self) -> None:
        self.assertEqual(self.run_steps(), ('', ''))
        checkout = self.root / 'checkout'
        [build] = self.calls('-m', 'build')
        self.assertIn('--sdist', build['args'])
        self.assertEqual(build['cwd'], str(checkout))
        [test] = self.calls('-m', 'pytest')
        self.assertEqual(test['args'][2], 'tests')
        tree = pathlib.Path(test['cwd'])
        # The archive's top-level directory, outside the checkout.
        self.assertTrue((tree / 'pyproject.toml').is_file(), tree)
        self.assertTrue((tree / 'tests' / '__init__.py').is_file(), tree)
        self.assertNotIn(checkout, [tree, *tree.parents])
        self.assertIn([f'{tree}[test]'], [call['args'][3:] for call in self.calls('-m', 'pip', 'install')])

    def test_no_sdist_runs_no_tests(self) -> None:
        failed, _ = self.run_steps(FAKE_NO_SDIST='1')
        self.assertEqual(failed, STEPS[0])
        self.assertEqual(self.calls('-m', 'pytest'), [])


if __name__ == '__main__':
    unittest.main()
