# -*- coding: utf-8 -*-
"""#428: each ``Compat`` leg compiles the :file:`util/` scripts, the floor's included.

Create Release's ``pypi`` legs run :file:`util/` scripts on each interpreter of the
``pypi`` tier, the floor's included, while their tests run on ``latest`` alone, so
syntax newer than a leg's would first fail mid-release. Python Compatibility's
``compatibility`` job therefore compiles :file:`util/` on every leg, as ``Verify
package`` compiles :mod:`dictdumper`. Ported from PyPCAPKit's
:file:`tests/project/test_compat_util_floor_2206.py` (its #2206), which compiles the
scripts held to its floor on that leg alone. Pinned here, of the step ``Compile the
util scripts``:

* it compiles the whole of :file:`util/`, on every leg once the install succeeded, so
  on no leg of a docs-only or test-only diff, which skips the install;
* it is gated and reported as ``Verify package`` is, and a script that does not
  compile fails it with one ``::error`` naming the first error;
* the tree's scripts compile quietly, run as the step runs them.

"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_project_status import bash_argv
from tests.project.test_python_versions import legs, matrix, workflow
from tests.project.test_sync_develop import evaluate_condition

if TYPE_CHECKING:
    from typing import Any

UTIL = _workflows.ROOT / 'util'
WORKFLOW = 'python-compatibility.yml'
JOB = 'compatibility'
STEP = 'Compile the util scripts'
VERIFY = 'Verify package'
#: The ``compileall`` call in a step's ``run:``, and the arguments it is given.
COMPILEALL = re.compile(r'python -m compileall (?P<args>[^>\n]*?)\s*>')
#: The leg the step's annotations name, as the job's ``LEG`` spells it.
LEG = 'Python 3.11'


def steps() -> 'list[dict[str, Any]]':
    """The steps of the ``compatibility`` job."""
    return workflow(WORKFLOW)['jobs'][JOB]['steps']


def step(name: 'str' = STEP) -> 'dict[str, Any]':
    """The ``compatibility`` job's one step named ``name``."""
    found = [spec for spec in steps() if spec.get('name') == name]
    if len(found) != 1:
        raise AssertionError(f'{WORKFLOW} {JOB} holds {len(found)} steps named {name!r}')
    return found[0]


def run_step(cwd: 'pathlib.Path', tmp: 'pathlib.Path') -> 'subprocess.CompletedProcess[str]':
    """The step's ``run:`` in ``cwd``, as the runner's bash runs it, with this interpreter as ``python``."""
    bindir = tmp / 'bin'
    bindir.mkdir()
    (bindir / 'python').symlink_to(sys.executable)
    env = dict(os.environ, PATH=f'{bindir}{os.pathsep}{os.environ.get("PATH", "")}', RUNNER_TEMP=str(tmp),
               LEG=LEG)
    return subprocess.run(bash_argv('-eo', 'pipefail', '-c', step()['run']),  # nosec: B603 B607
                          cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=120)


class TestEveryLegCompilesUtil(unittest.TestCase):
    """The step compiles all of :file:`util/` wherever ``Verify package`` compiles :mod:`dictdumper`."""

    def test_it_compiles_the_whole_directory(self) -> None:
        calls = [match['args'].split() for match in COMPILEALL.finditer(step()['run'])]
        self.assertEqual(calls, [['-q', 'util']])

    def test_it_runs_on_every_leg_once_the_install_succeeded(self) -> None:
        condition = str(step()['if'])
        versions = [leg['python-version'] for leg in legs(matrix(WORKFLOW, JOB))]
        self.assertIn(LEG.split()[-1], versions, 'the floor is one of the legs')
        for outcome in ('success', 'failure', 'skipped'):
            ran = [version for version in versions
                   if evaluate_condition(condition, {'matrix': {'python-version': version},
                                                     'steps': {'install': {'outcome': outcome}}})]
            with self.subTest(install=outcome):
                self.assertEqual(ran, versions if outcome == 'success' else [])

    def test_it_follows_the_install_it_waits_on(self) -> None:
        names = [spec.get('name') for spec in steps()]
        install = next(index for index, spec in enumerate(steps()) if spec.get('id') == 'install')
        self.assertGreater(names.index(STEP), install)

    def test_it_is_gated_and_reported_as_verify_package_is(self) -> None:
        verify, compile_util = step(VERIFY), step()
        for key in ('if', 'env', 'shell', 'continue-on-error'):
            with self.subTest(key=key):
                self.assertEqual(compile_util.get(key), verify.get(key))
        self.assertIn('python -m compileall -q dictdumper', verify['run'])


class TestAScriptThatDoesNotCompileFailsTheStep(unittest.TestCase):
    """The step's script, run against a copy of :file:`util/`."""

    def setUp(self) -> None:
        if os.name == 'nt' or shutil.which('bash') is None:  # pragma: no cover
            self.skipTest('the step is a bash script')
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-428-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.tree = self.tmp / 'tree'
        shutil.copytree(UTIL, self.tree / 'util', ignore=shutil.ignore_patterns('__pycache__'))

    def test_the_tree_compiles_quietly(self) -> None:
        result = run_step(self.tree, self.tmp)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

    def test_a_syntax_error_fails_with_one_annotation(self) -> None:
        target = self.tree / 'util' / 'release_tags.py'
        lines = target.read_text(encoding='utf-8').count('\n')
        with target.open('a', encoding='utf-8') as file:
            file.write('def (:\n')
        result = run_step(self.tree, self.tmp)
        self.assertEqual(result.returncode, 1)
        annotations = [line for line in result.stdout.splitlines() if line.startswith('::')]
        self.assertEqual(annotations, [
            f'::error title=util/ does not compile on {LEG}::1 scripts fail to compile, '
            f'the first at File "util/release_tags.py", line {lines + 1}; see this step\'s log.',
        ])


if __name__ == '__main__':
    unittest.main()
