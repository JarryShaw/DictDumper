"""#428, #595: each ``Compat`` leg compiles every :file:`util/` script.

The scripts a matrix leg's own Python, a runner image's ``python3`` or conda's base
``python`` runs keep the floor's syntax, so syntax newer than a leg's would first fail
mid-release, as on Create Release's ``pypi`` legs. Every other script runs on
``latest`` alone but keeps to grammar the floor parses (#586), which
``ast.parse(..., feature_version=...)`` checks only best-effort on a newer Python.
Python Compatibility's ``compatibility`` job therefore compiles all of them on every
leg, as ``Verify package`` compiles :mod:`dictdumper`. Ported from PyPCAPKit's
:file:`tests/project/test_compat_util_floor_2206.py` (its #2206, #4280 and
#4309). Pinned here, of the step ``Compile the util scripts``:

* it compiles all of :file:`util/`, with no ``-x`` or path leaving a script out, so
  a script off :data:`~tests._util_floors.UTIL_FLOOR_SCRIPTS` using grammar the floor
  cannot parse fails the floor's leg;
* it runs on every leg once setup-python succeeded, so on a leg below the tree's
  floor, whose install is skipped (#638, PyPCAPKit's #4309), but on no leg of a
  docs-only or test-only diff, which skips setup-python;
* it is reported as ``Verify package`` is, and a script that does not compile, on
  or off the floor set, fails it with one ``::error``, a warning on a KTLO leg,
  counting the failures and naming the first;
* both steps fail on a ``SyntaxWarning`` (#585), which ``PYTHONWARNINGS`` turns into
  the error: an invalid escape from CPython 3.12, a ``return`` in ``finally`` from
  3.14; and ``-f`` compiles a script whose :file:`.pyc` is fresh, which would
  otherwise pass unread;
* the tree's :file:`util/` scripts compile quietly, run as the step runs them.

"""

from __future__ import annotations

import os
import pathlib
import re
import shlex
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import bash_argv
from tests._util_floors import UTIL_FLOOR_SCRIPTS
from tests.project.test_python_versions import legs, matrix, workflow
from tests.project.test_sync_develop import evaluate_condition

if TYPE_CHECKING:
    from typing import Any

UTIL = _workflows.ROOT / 'util'
WORKFLOW = 'python-compatibility.yml'
JOB = 'compatibility'
STEP = 'Compile the util scripts'
VERIFY = 'Verify package'
#: The ``compileall`` call in a step's ``run:``, its lines joined, and the arguments it is given.
COMPILEALL = re.compile(r'python -m compileall (?P<args>[^>\n]*?)\s*>')
#: The leg the step's annotations name, as the job's ``LEG`` spells it.
LEG = 'Python 3.11'
#: What both steps run with, so a ``SyntaxWarning`` fails the compile (#585).
WARNINGS = 'error::SyntaxWarning'
#: Each warning #585 names, as the lines a script gains, the line of those it is
#: reported at, and the first CPython that raises it.
SYNTAX_WARNINGS = {
    'an invalid escape': ("PROBE = '\\d'\n", 1, (3, 12)),
    'a return in finally': ('def probe():\n    try:\n        pass\n    finally:\n        return\n', 5, (3, 14)),
}
#: Grammar the floor cannot parse, which a script off the floor set keeps out of (#586): PEP 701's f-string
#: reusing its quotes, as the lines a script gains, the line of those it is reported at, and the first CPython
#: that parses it.
NEWER_GRAMMAR = ("PROBE = {'k': 1}\nPROBE_TEXT = f\"{PROBE[\"k\"]}\"\n", 2, (3, 12))


def steps() -> list[dict[str, Any]]:
    """The steps of the ``compatibility`` job."""
    return workflow(WORKFLOW)['jobs'][JOB]['steps']


def step(name: str = STEP) -> dict[str, Any]:
    """The ``compatibility`` job's one step named ``name``."""
    found = [spec for spec in steps() if spec.get('name') == name]
    if len(found) != 1:
        raise AssertionError(f'{WORKFLOW} {JOB} holds {len(found)} steps named {name!r}')
    return found[0]


def step_annotation(first: str, line: int, count: int = 1) -> str:
    """The step's one annotation where ``count`` scripts fail to compile, the first at ``line`` of ``first``."""
    return (f'::error title=util/ does not compile on {LEG}::{count} scripts fail to compile, '
            f'the first at File "{first}", line {line}; see this step\'s log.')


def run_step(spec: dict[str, Any], cwd: pathlib.Path, tmp: pathlib.Path,
             warnings: bool = True) -> subprocess.CompletedProcess[str]:
    """Step ``spec``'s ``run:`` in ``cwd``, as the runner's bash runs it with the step's ``env``, and this
    interpreter as ``python``; with ``warnings`` false, less ``PYTHONWARNINGS``."""
    bindir = tmp / 'bin'
    bindir.mkdir(exist_ok=True)
    launcher = bindir / 'python'
    if not launcher.exists():
        # A launcher, not a symlink: through a symlink a venv's interpreter starts as its base Python, without the
        # venv's packages.
        launcher.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -B "$@"\n', encoding='utf-8')
        launcher.chmod(0o755)
    own = dict(spec['env'], LEG=LEG, ANNOTATION_LEVEL='error')
    if not warnings:
        del own['PYTHONWARNINGS']
    env = {key: value for key, value in os.environ.items() if key != 'PYTHONWARNINGS'}
    env.update(own, PATH=f'{bindir}{os.pathsep}{os.environ.get("PATH", "")}', RUNNER_TEMP=str(tmp))
    return subprocess.run(bash_argv('-eo', 'pipefail', '-c', spec['run']),  # nosec: B603 B607
                          cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=120)


class TestEveryLegCompilesEveryScript(unittest.TestCase):
    """The step compiles all of :file:`util/` wherever ``Verify package`` compiles :mod:`dictdumper`."""

    def test_it_compiles_all_of_util(self) -> None:
        """``-q -f util`` alone: an ``-x``, an ``-i`` or a list of paths would leave a script out (#595)."""
        calls = [shlex.split(match['args']) for match in COMPILEALL.finditer(step()['run'].replace('\\\n', ' '))]
        self.assertEqual(calls, [['-q', '-f', 'util']])

    def test_it_runs_on_every_leg_once_setup_python_succeeded(self) -> None:
        condition = str(step()['if'])
        versions = [leg['python-version'] for leg in legs(matrix(WORKFLOW, JOB))]
        self.assertIn(LEG.split()[-1], versions, 'the floor is one of the legs')
        for outcome in ('success', 'failure', 'skipped'):
            ran = [version for version in versions
                   if evaluate_condition(condition, {'matrix': {'python-version': version},
                                                     'steps': {'python': {'outcome': outcome},
                                                               'install': {'outcome': 'skipped'}}})]
            with self.subTest(python=outcome):
                self.assertEqual(ran, versions if outcome == 'success' else [])

    def test_it_follows_the_setup_python_it_waits_on(self) -> None:
        names = [spec.get('name') for spec in steps()]
        python = next(index for index, spec in enumerate(steps()) if spec.get('id') == 'python')
        self.assertGreater(names.index(STEP), python)

    def test_it_is_reported_as_verify_package_is(self) -> None:
        verify, compile_util = step(VERIFY), step()
        for key in ('env', 'shell', 'continue-on-error', 'timeout-minutes'):
            with self.subTest(key=key):
                self.assertEqual(compile_util.get(key), verify.get(key))
        self.assertIn('python -m compileall -q -f dictdumper', verify['run'])

    def test_both_steps_fail_on_a_syntax_warning(self) -> None:
        """#585: ``PYTHONWARNINGS`` in each compile step's own ``env``, and not the job's, which would reach pip."""
        envs = {name: step(name)['env'] for name in (VERIFY, STEP)}
        for name, env in envs.items():
            with self.subTest(step=name):
                self.assertEqual(env.get('PYTHONWARNINGS'), WARNINGS)
        self.assertNotIn('PYTHONWARNINGS', workflow(WORKFLOW)['jobs'][JOB].get('env') or {})


class TestAScriptThatDoesNotCompileFailsTheStep(unittest.TestCase):
    """The step's script, run against a copy of :file:`util/`, and ``Verify package``'s against one of
    :mod:`dictdumper`."""

    def setUp(self) -> None:
        if os.name == 'nt' or shutil.which('bash') is None:  # pragma: no cover
            self.skipTest('the step is a bash script')
        if sys.implementation.name != 'cpython':
            self.skipTest("Python Compatibility's legs are CPython")
        self.step = step()
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-428-')
        self.addCleanup(scratch.cleanup)
        self.tmp = pathlib.Path(scratch.name)
        self.tree = self.tmp / 'tree'
        shutil.copytree(UTIL, self.tree / 'util', ignore=shutil.ignore_patterns('__pycache__'))
        self.target = self.tree / 'util' / 'release_tags.py'
        self.text = self.target.read_text(encoding='utf-8')
        #: Each script off the floor set, as the step names it, sorted as ``compileall`` compiles them, and its text.
        self.others = sorted({f'util/{path.name}' for path in UTIL.glob('*.py')} - set(UTIL_FLOOR_SCRIPTS))
        self.assertTrue(self.others)
        self.texts = {name: (self.tree / name).read_text(encoding='utf-8') for name in self.others}

    def annotation(self, line: int) -> str:
        """The step's one annotation where the first script failing to compile is :attr:`target`, at ``line``."""
        return step_annotation('util/release_tags.py', line)

    def append_to_others(self, source: str) -> int:
        """Write each of :attr:`others` as its own text and ``source``, giving the first one's lines before it."""
        for name, text in self.texts.items():
            (self.tree / name).write_text(text + source, encoding='utf-8')
        return self.texts[self.others[0]].count('\n')

    def test_the_tree_compiles_quietly(self) -> None:
        result = run_step(self.step, self.tree, self.tmp)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

    def test_a_syntax_error_fails_with_one_annotation(self) -> None:
        self.target.write_text(self.text + 'def (:\n', encoding='utf-8')
        result = run_step(self.step, self.tree, self.tmp)
        self.assertEqual(result.returncode, 1)
        annotations = [line for line in result.stdout.splitlines() if line.startswith('::')]
        self.assertEqual(annotations, [self.annotation(self.text.count('\n') + 1)])

    def test_a_syntax_warning_fails_from_the_python_raising_it(self) -> None:
        """#585: without ``PYTHONWARNINGS``, quietly; then with it, from its first CPython with one annotation, and
        before it quietly. The first run leaves each :file:`.pyc` fresh, which ``-f`` compiles again."""
        for warning, (source, line, since) in SYNTAX_WARNINGS.items():
            with self.subTest(warning=warning):
                self.target.write_text(self.text + source, encoding='utf-8')
                result = run_step(self.step, self.tree, self.tmp, warnings=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
                result = run_step(self.step, self.tree, self.tmp)
                if sys.version_info[:2] >= since:
                    annotations = [text for text in result.stdout.splitlines() if text.startswith('::')]
                    self.assertEqual((result.returncode, annotations),
                                     (1, [self.annotation(self.text.count('\n') + line)]))
                else:
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

    def test_verify_package_fails_on_a_syntax_warning_from_the_python_raising_it(self) -> None:
        """#585: as the step above is tested, with :file:`dictdumper/dumper.py` gaining each warning. The import
        prints the version, so stderr alone is quiet."""
        shutil.copytree(_workflows.ROOT / 'dictdumper', self.tree / 'dictdumper',
                        ignore=shutil.ignore_patterns('__pycache__'))
        target = self.tree / 'dictdumper' / 'dumper.py'
        original = target.read_text(encoding='utf-8')
        length, verify = original.count('\n'), step(VERIFY)
        for warning, (source, line, since) in SYNTAX_WARNINGS.items():
            with self.subTest(warning=warning):
                target.write_text(original + source, encoding='utf-8')
                result = run_step(verify, self.tree, self.tmp, warnings=False)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                result = run_step(verify, self.tree, self.tmp)
                if sys.version_info[:2] >= since:
                    annotations = [entry for entry in result.stdout.splitlines() if entry.startswith('::')]
                    self.assertEqual((result.returncode, annotations), (1, [
                        f'::error title=dictdumper does not compile on {LEG}::1 modules fail to compile, the first at '
                        f'File "dictdumper/dumper.py", line {length + line}; see this step\'s log.']))
                else:
                    self.assertEqual((result.returncode, result.stderr), (0, ''))

    def test_each_script_off_the_floor_set_keeps_to_grammar_the_floor_parses(self) -> None:
        """#586, #595: PEP 701's quote reuse in each fails the floor's leg, one annotation counting them all,
        and compiles from 3.12."""
        source, line, since = NEWER_GRAMMAR
        length = self.append_to_others(source)
        result = run_step(self.step, self.tree, self.tmp)
        if sys.version_info[:2] >= since:
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
        else:
            annotations = [text for text in result.stdout.splitlines() if text.startswith('::')]
            self.assertEqual((result.returncode, annotations),
                             (1, [step_annotation(self.others[0], length + line, len(self.others))]))

    def test_each_script_off_the_floor_set_fails_on_a_syntax_warning(self) -> None:
        """#585, #595: from the CPython raising it, one annotation counting them all, and before it quietly."""
        for warning, (source, line, since) in SYNTAX_WARNINGS.items():
            with self.subTest(warning=warning):
                length = self.append_to_others(source)
                result = run_step(self.step, self.tree, self.tmp)
                if sys.version_info[:2] >= since:
                    annotations = [text for text in result.stdout.splitlines() if text.startswith('::')]
                    self.assertEqual((result.returncode, annotations),
                                     (1, [step_annotation(self.others[0], length + line, len(self.others))]))
                else:
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))


if __name__ == '__main__':
    unittest.main()
