"""#638: the KTLO legs never block, and a leg below the checked-out floor skips by name.

Ported from PyPCAPKit's :file:`tests/project/test_python_floor_3699.py`,
:file:`test_ktlo_jobs_gate_nothing_1738.py` and :file:`test_ktlo_legs_stay_green_1672.py`,
less their engine, conda and release cases. Pinned here:

* :file:`util/python_floor.py` reads ``requires-python`` as pip does, through the
  ``packaging`` and the ``tomli`` pip vendors too, sets ``below`` and fails open;
* :file:`util/leg_summary.py` warns of each failed step, and of nothing else;
* :file:`util/ktlo_install.py` installs ``[project] dependencies`` and each extra named,
  as written, on the leg's own interpreter, and refuses what it cannot read before pip
  runs (#639);
* no gating job of Unit Tests waits on ``test-ktlo``, whose steps are ``test``'s, by
  YAML alias, with the job-level backstop, and no required context names a KTLO leg;
* an empty tier skips ``test-ktlo``, as Actions rejects a matrix with no legs, while
  Compat's KTLO legs join a supported axis the version file never leaves empty;
* a KTLO leg annotates at ``warning`` and a supported leg at ``error``, and runs on its
  version's ``runner`` where the version file names one, as ``os`` (#639);
* in ``test`` and ``compatibility``, each step that can fail continues on error on a
  KTLO leg, the floor step runs before the install, which waits on it, and the ``KTLO
  summary`` ends the leg, before the job summary's copy;
* a KTLO leg's install runs :file:`util/ktlo_install.py`, ``test``'s with the ``test``
  extra, and builds nothing, while a supported leg installs the checkout (#639);
* each step that reads :file:`util/` waits on a checkout that succeeded, so a leg
  without the tree, on a light diff or after a KTLO checkout that failed, runs none
  of them, while ``KTLO summary`` runs whatever failed once it has the tree.

"""

from __future__ import annotations

import io
import json
import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows
from tests._bash import bash_argv
from tests.project.test_python_versions import FIXTURE, checkout, toml
from util import ktlo_install, python_floor, python_versions
from util import update_python_versions as upv

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Any

ROOT = _workflows.ROOT
FLOOR, SUMMARY = ROOT / 'util' / 'python_floor.py', ROOT / 'util' / 'leg_summary.py'
INSTALL = ROOT / 'util' / 'ktlo_install.py'
LEG = 'Python 3.11 (KTLO, non-blocking)'
KTLO = '${{ matrix.ktlo == true }}'
#: The jobs holding KTLO legs, and the steps that need no ``continue-on-error``: an echo, the coverage
#: leg's alone, and the summaries, which run whatever failed.
JOBS = (('unit-tests.yml', 'test'), ('python-compatibility.yml', 'compatibility'))
EXEMPT = {'Skip on a docs-only or test-only diff', "Record the tests' outcome", 'Upload coverage data', 'KTLO summary',
          'Name the job summary', 'Upload the job summary'}
#: What each job's install step runs, past the interpreter, on a KTLO leg and on a supported one (#639).
INSTALLS = {'test': ('util/ktlo_install.py test', '-m pip install -e .[test]'),
            'compatibility': ('util/ktlo_install.py', '-m pip install -e .')}
#: A stand-in ``python``, first on the step's ``PATH``, which logs each call's arguments as a line of ``$CALLS``.
LOGGING_PYTHON = '#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$CALLS"\n'
#: A :file:`pyproject.toml` holding requirements with markers, in the project table and two extras.
REQUIRING = ('[project]\nname = "x"\ndependencies = ["a>=1", "b; python_version < \'3.9\'"]\n\n'
             '[project.optional-dependencies]\ntest = ["c", "d; sys_platform == \'win32\'"]\ndocs = ["e"]\n')
#: A step reading the tree's :file:`util/`: it runs a script there, or names the directory, as ``compileall`` does
#: (#638); an annotation's text naming it reads nothing.
READS_UTIL = re.compile(r'(?<![\w/.-])util(?:/[\w-]+\.py\b|(?=\s))')
#: A KTLO leg of each job holding them, on each ``light`` a Compat leg can read, and the status functions' answers
#: there: a step continues on error, so the job stays at success.
KTLO_LEGS = tuple({'matrix': {'python-version': '3.8', 'ktlo': True},
                   'needs': {'changes': {'outputs': {'light': light}}},
                   _workflows.STATUS: {'cancelled': False, 'success': True, 'failure': False}}
                  for light in ('true', 'false', ''))


def run(script: pathlib.Path, *argv: str, **env: str) -> tuple[subprocess.CompletedProcess[str], str, str]:
    """``script`` as a step runs it: the process, ``$GITHUB_OUTPUT`` and ``$GITHUB_STEP_SUMMARY``."""
    with tempfile.TemporaryDirectory(prefix='dictdumper-638-') as tmp:
        output, summary = pathlib.Path(tmp, 'output'), pathlib.Path(tmp, 'summary')
        output.touch()
        summary.touch()
        proc = subprocess.run([sys.executable, '-B', str(script), *argv], capture_output=True, text=True,  # nosec
                              check=False, timeout=60, env=dict(os.environ, LEG=LEG, GITHUB_OUTPUT=str(output),
                                                                GITHUB_STEP_SUMMARY=str(summary), **env))
        return proc, output.read_text(encoding='utf-8'), summary.read_text(encoding='utf-8')


def floor_on(text: str | None) -> tuple[subprocess.CompletedProcess[str], str, str]:
    """:data:`FLOOR` on ``text`` as :file:`pyproject.toml`, or on none."""
    with tempfile.TemporaryDirectory(prefix='dictdumper-638-') as tmp:
        path = pathlib.Path(tmp, 'pyproject.toml')
        if text is not None:
            path.write_text(text, encoding='utf-8')
        return run(FLOOR, '--pyproject', str(path))


def label(step: dict[str, Any]) -> str:
    """``step``'s name, or, for an action, its ``id`` or what it uses."""
    return step.get('name') or step.get('id') or step['uses']


def plays(steps: list[dict[str, Any]], context: dict[str, Any]) -> Iterator[list[str]]:
    """Each way ``steps`` can play out in ``context``, a KTLO leg's: each step's ``outcome``, in order, a step that runs
    branching on ``success`` and on ``failure``, as each continues on error there, and one that skips reading
    ``skipped``. An ``if:`` calling no status-check function implies ``success()``, which holds on such a leg."""
    def walk(index: int, played: list[str], state: dict[str, Any]) -> Iterator[list[str]]:
        if index == len(steps):
            yield played
            return
        step = steps[index]
        runs = _workflows.evaluate_condition(str(step.get('if', '${{ success() }}')), dict(context, steps=state))
        for outcome in ('success', 'failure') if runs else ('skipped',):
            after = dict(state, **{step['id']: {'outcome': outcome, 'outputs': {}}}) if 'id' in step else state
            yield from walk(index + 1, [*played, outcome], after)
    return walk(0, [], {})


def tree_gaps(steps: list[dict[str, Any]], *contexts: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The steps of ``steps`` that read :file:`util/`, by label, as :func:`plays` finds them in each of ``contexts``:
    those that run in a play whose checkout did not succeed, then those that skip in one whose checkout did --
    ``KTLO summary`` in any such play, each other one where every step that ran succeeded."""
    checkout = next(index for index, step in enumerate(steps) if step.get('id') == 'checkout')
    readers = [index for index, step in enumerate(steps) if READS_UTIL.search(str(step.get('run', '')))]
    unread: set[int] = set()
    held: set[int] = set()
    for context in contexts:
        for outcomes in plays(steps, context):
            if outcomes[checkout] != 'success':
                unread.update(index for index in readers if outcomes[index] != 'skipped')
                continue
            held.update(index for index in readers if outcomes[index] == 'skipped'
                        and ('failure' not in outcomes or label(steps[index]) == 'KTLO summary'))
    return [label(steps[index]) for index in sorted(unread)], [label(steps[index]) for index in sorted(held)]


class TestTheVerdict(unittest.TestCase):
    """Below, at and above a floor, as pip's ``check_requires_python`` reads one."""

    CASES = (('>=3.11', '3.10.16', True), ('>=3.11', '3.11.0', False), ('>=3.8', '3.7.17', True),
             ('>=3.8,<4', '4.0.0', True), ('>= 3.11', '3.15.0', False), (None, '2.7.18', False),
             ('>=3.15', '3.15.0b2', False), ('>=3.11', '3.10.0rc1', True))

    def test_each_version_against_its_floor(self) -> None:
        for spec, version, below in self.CASES:
            with self.subTest(spec=spec, version=version):
                self.assertIs(python_floor.below_floor(spec, version), below)

    def test_the_copy_pip_vendors_gives_the_same_verdict(self) -> None:
        # An entry of None makes the import raise ImportError, as on a leg with nothing installed.
        with mock.patch.dict(sys.modules, {'packaging': None, 'packaging.specifiers': None, 'packaging.version': None}):
            for spec, version, below in self.CASES:
                with self.subTest(spec=spec, version=version):
                    self.assertIs(python_floor.below_floor(spec, version), below)

    def test_requires_python_reads_the_project_table(self) -> None:
        self.assertEqual(python_floor.requires_python('[project]\nrequires-python = " >=3.11 "\n'), '>=3.11')
        for text in ('[project]\nname = "x"\n', '[tool.x]\nrequires-python = ">=3.11"\n'):
            self.assertIsNone(python_floor.requires_python(text))

    def test_the_tomli_pip_vendors_reads_it_below_3_11(self) -> None:
        """#639: a KTLO leg below 3.11 has no :mod:`tomllib`, and nothing installed but pip."""
        text = '[project]\nrequires-python = ">=3.8"\n'
        with mock.patch.dict(sys.modules, {'tomllib': None}):
            self.assertEqual(python_floor.requires_python(text), '>=3.8')
            with self.assertRaisesRegex(python_floor.Unreadable, 'not TOML'):
                python_floor.requires_python('not = [toml')
            with mock.patch.dict(sys.modules, {'pip': None, 'pip._vendor': None, 'pip._vendor.tomli': None}):
                with self.assertRaisesRegex(python_floor.Unreadable,
                                            '^neither tomllib nor the tomli pip vendors imports$'):
                    python_floor.requires_python(text)


class TestTheScripts(unittest.TestCase):

    def test_below_the_floor_it_notices_and_sets_below(self) -> None:
        proc, output, summary = floor_on('[project]\nrequires-python = ">=99"\n')
        version = python_floor.running_version()
        self.assertEqual((proc.returncode, output), (0, 'below=true\n'), proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            f"::notice title=Python 3.11 (KTLO%2C non-blocking) is below the tree's Python floor::Python {version} "
            'is below requires-python ">=99" in the checked-out pyproject.toml, so the rest of this leg is skipped.'])
        self.assertEqual(summary, f'- {LEG}: skipped, as Python {version} is below requires-python `>=99`.\n')

    def test_at_or_above_the_floor_it_writes_no_command(self) -> None:
        for text in ('[project]\nrequires-python = ">=3"\n', '[project]\nname = "x"\n'):
            with self.subTest(text=text):
                proc, output, summary = floor_on(text)
                self.assertEqual((proc.returncode, output, summary), (0, 'below=false\n', ''), proc.stderr)
                self.assertNotIn('::', proc.stdout)

    def test_a_floor_it_cannot_read_warns_and_installs(self) -> None:
        for text in (None, 'not = [toml', '[project]\nrequires-python = "three"\n'):
            with self.subTest(text=text):
                proc, output, _ = floor_on(text)
                self.assertEqual((proc.returncode, output), (0, 'below=false\n'), proc.stderr)
                self.assertRegex(proc.stdout, r"^::warning title=Python 3\.11 \(KTLO%2C non-blocking\)%3A the tree's "
                                              r"Python floor could not be read::.+; the install runs as if the tree "
                                              r'had no floor\.\n$')

    def test_the_summary_warns_of_each_failed_step_alone(self) -> None:
        steps = {'python': {'outcome': 'success'}, 'install': {'outcome': 'failure'}, 'tests': {'outcome': 'skipped'}}
        proc, _, summary = run(SUMMARY, 'ktlo', STEPS=json.dumps(steps))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, f'::warning title=install failed on {LEG.replace(",", "%2C")}::KTLO legs never '
                                      "block (#638), so this job still succeeds; see the install step's log.\n")
        self.assertEqual(summary, f'- {LEG}: step `install` failed; non-blocking, so this job still succeeds.\n')
        proc, _, summary = run(SUMMARY, 'ktlo', STEPS=json.dumps({'install': {'outcome': 'success'}}))
        self.assertEqual((proc.returncode, proc.stdout, summary), (0, f'{LEG}: no step failed.\n', ''))


class TestTheInstall(unittest.TestCase):
    """#639: :file:`util/ktlo_install.py` installs a KTLO leg's requirements as written, building nothing."""

    DEPENDENCIES = ['a>=1', "b; python_version < '3.9'"]
    TEST = ['c', "d; sys_platform == 'win32'"]

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-639-')
        self.addCleanup(tmp.cleanup)
        self.pyproject = pathlib.Path(tmp.name, 'pyproject.toml')

    def main(self, text: str | None, *argv: str) -> tuple[int, str, str, mock.MagicMock]:
        """:func:`ktlo_install.main` on ``text`` as :file:`pyproject.toml`, or on none, with pip stood in for."""
        if text is not None:
            self.pyproject.write_text(text, encoding='utf-8')
        out, err, done = io.StringIO(), io.StringIO(), subprocess.CompletedProcess([], 3)
        with mock.patch.object(ktlo_install.subprocess, 'run', return_value=done) as run, \
                mock.patch.object(sys, 'stdout', out), mock.patch.object(sys, 'stderr', err):
            status = ktlo_install.main([*argv, '--pyproject', str(self.pyproject)])
        return status, out.getvalue(), err.getvalue(), run

    def test_the_dependencies_then_each_extra_as_written(self) -> None:
        self.assertEqual(ktlo_install.requirements(REQUIRING), self.DEPENDENCIES)
        self.assertEqual(ktlo_install.requirements(REQUIRING, ('test',)), self.DEPENDENCIES + self.TEST)
        self.assertEqual(ktlo_install.requirements(REQUIRING, ('docs', 'test')), [*self.DEPENDENCIES, 'e', *self.TEST])
        self.assertEqual(ktlo_install.requirements('[project]\nname = "x"\n'), [])

    def test_what_it_cannot_read_is_refused(self) -> None:
        cases = {
            'no project table': ('[tool.x]\nname = "x"\n', (), '^pyproject.toml has no \\[project\\] table$'),
            'an extra it does not declare': (REQUIRING, ('cli',), "^pyproject.toml declares no extra 'cli'$"),
            'no extras at all': ('[project]\nname = "x"\n', ('test',), "^pyproject.toml declares no extra 'test'$"),
            'dependencies that are no list': ('[project]\ndependencies = "a"\n', (), r'^pyproject.toml \[project\] '
                                              'dependencies is not a list of requirement strings$'),
            'an extra holding no string': ('[project.optional-dependencies]\ntest = [1]\n', ('test',),
                                           "^pyproject.toml extra 'test' is not a list of requirement strings$"),
            'not TOML': ('not = [toml', (), '^pyproject.toml is not TOML: '),
        }
        for label, (text, extras, message) in cases.items():
            with self.subTest(case=label), self.assertRaisesRegex(ktlo_install.python_floor.Unreadable, message):
                ktlo_install.requirements(text, extras)

    def test_it_runs_pip_on_its_own_interpreter_and_exits_with_its_status(self) -> None:
        status, out, err, run = self.main(REQUIRING, 'test')
        self.assertEqual((status, err), (3, ''))
        run.assert_called_once_with([sys.executable, '-m', 'pip', 'install', *self.DEPENDENCIES, *self.TEST],
                                    check=False)
        self.assertEqual(out.splitlines(), ['Installing, with nothing built:',
                                            *(f'  {item}' for item in self.DEPENDENCIES + self.TEST)])

    def test_what_it_cannot_read_exits_1_before_pip(self) -> None:
        for label, text, argv, message in (
                ('no file', None, (), 'pyproject.toml could not be read: '),
                ('an extra it does not declare', REQUIRING, ('cli',), "pyproject.toml declares no extra 'cli'")):
            with self.subTest(case=label):
                status, out, err, run = self.main(text, *argv)
                self.assertEqual((status, out), (1, ''))
                self.assertTrue(err.startswith(f'ktlo_install.py: {self.pyproject.parent}{os.sep}{message}'), err)
                run.assert_not_called()

    def test_nothing_to_install_runs_no_pip(self) -> None:
        status, out, err, run = self.main('[project]\nname = "x"\n')
        self.assertEqual((status, out, err), (0, 'Nothing to install.\n', ''))
        run.assert_not_called()

    def test_run_as_the_step_runs_it(self) -> None:
        """By path, from the root, where it imports :file:`util/python_floor.py` as a sibling."""
        for text, argv, status, stdout, stderr in (
                ('[project]\nname = "x"\n', (), 0, 'Nothing to install.\n', ''),
                (REQUIRING, ('cli',), 1, '', f"ktlo_install.py: {self.pyproject} declares no extra 'cli'\n")):
            self.pyproject.write_text(text, encoding='utf-8')
            with self.subTest(argv=argv):
                proc = subprocess.run([sys.executable, '-B', str(INSTALL), *argv, '--pyproject', str(self.pyproject)],
                                      cwd=ROOT, capture_output=True, text=True, check=False, timeout=60)  # nosec
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (status, stdout, stderr))


@unittest.skipUnless(_workflows.HAS_YAML, _workflows.NO_YAML)
class TestTheWorkflows(unittest.TestCase):

    def setUp(self) -> None:
        checkout()
        self.documents = {name: _workflows.load(name) for name, _ in JOBS}
        self.jobs = self.documents['unit-tests.yml']['jobs']

    def test_nothing_gating_waits_on_test_ktlo(self) -> None:
        def needs(job_id: str) -> set[str]:
            found = self.jobs[job_id].get('needs') or []
            direct = {found} if isinstance(found, str) else set(found)
            return direct.union(*(needs(other) for other in direct))
        self.assertEqual([job_id for job_id in self.jobs if 'test-ktlo' in needs(job_id)], [])

    def test_test_ktlo_runs_tests_steps_and_never_fails_its_run(self) -> None:
        test, ktlo = self.jobs['test'], self.jobs['test-ktlo']
        self.assertIs(ktlo['steps'], test['steps'], 'one YAML node, by alias')
        self.assertEqual((ktlo['name'], ktlo['continue-on-error']), (test['name'], True))
        self.assertEqual(ktlo['strategy']['matrix'], '${{ fromJSON(needs.python-versions.outputs.test-ktlo) }}')

    def test_a_ktlo_leg_runs_on_its_versions_runner(self) -> None:
        """#639: ``os``, a version's ``runner``, where the version file names one; ``ubuntu-latest`` otherwise."""
        data = python_versions.load()
        runners = {version: entry.get('runner') for impl in ('cpython', 'pypy')
                   for version, entry in data['versions'][impl].items()}
        found = python_versions.outputs(data)
        for name, job_id, impls in (('unit-tests.yml', 'test-ktlo', ('cpython', 'pypy')),
                                    ('python-compatibility.yml', 'compatibility', ('cpython',))):
            with self.subTest(job=job_id):
                self.assertEqual(self.documents[name]['jobs'][job_id]['runs-on'],
                                 "${{ matrix.os || 'ubuntu-latest' }}")
                self.assertEqual([(leg['python-version'], leg.get('os')) for leg in json.loads(found[job_id])['include']
                                  if leg.get('ktlo')],
                                 [(version, runners[version]) for impl in impls
                                  for version in python_versions.tier(data, impl, 'ktlo')])
        self.assertEqual(self.jobs['test']['runs-on'], 'ubuntu-latest')

    def test_an_empty_tier_skips_test_ktlo(self) -> None:
        held = dict(FIXTURE['versions'], pypy={'pypy3.10': {'tier': 'ktlo'}, **FIXTURE['versions']['pypy']})
        for data, runs in ((FIXTURE, False), (dict(FIXTURE, versions=held), True)):
            found = python_versions.outputs(data)
            state = {'inputs': {'gate-only': False}, 'needs': {
                'changes': {'outputs': {'code': 'true', 'test-only': 'false'}},
                'python-versions': {'outputs': {'test-ktlo': found['test-ktlo']}}}}
            with self.subTest(matrix=found['test-ktlo']):
                self.assertIs(_workflows.evaluate_condition(self.jobs['test-ktlo']['if'], state), runs)
                self.assertTrue(json.loads(found['compatibility'])['python-version'])
        # Compat's matrix cannot empty: a version file with no supported CPython does not load.
        versions = dict(FIXTURE['versions'], cpython={version: {'tier': 'ktlo'}
                                                      for version in FIXTURE['versions']['cpython']})
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'python-versions.toml'
            path.write_text(''.join(f'{json.dumps(key)} = {toml(value)}\n'
                                    for key, value in dict(FIXTURE, versions=versions).items()), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'is not a supported CPython version'):
                python_versions.load(path)

    def test_a_ktlo_leg_annotates_as_a_warning(self) -> None:
        for name, job_id in (*JOBS, ('unit-tests.yml', 'test-ktlo')):
            level = self.documents[name]['jobs'][job_id]['env']['ANNOTATION_LEVEL']
            with self.subTest(job=job_id):
                self.assertEqual(level, "${{ matrix.ktlo && 'warning' || 'error' }}")
                for matrix, expected in (({'ktlo': True}, 'warning'), ({'python-version': '3.12'}, 'error')):
                    self.assertEqual(_workflows._evaluate(_workflows.parse_condition(level), {'matrix': matrix}),
                                     expected)

    def test_no_required_context_names_a_ktlo_leg(self) -> None:
        versions = dict(FIXTURE['versions'], cpython={'3.11': {'tier': 'ktlo'}, **FIXTURE['versions']['cpython']})
        workflows = upv.load_workflows(ROOT)
        self.assertEqual(upv.required_contexts(workflows, dict(FIXTURE, versions=versions)),
                         [upv.REQUIRED_AGGREGATE, 'Compat Python 3.12', 'Compat Python 3.13'])

    def test_each_step_that_can_fail_continues_on_error_on_a_ktlo_leg(self) -> None:
        for name, job_id in JOBS:
            for step in self.documents[name]['jobs'][job_id]['steps']:
                label = step.get('name') or step.get('id')
                if label not in EXEMPT:
                    with self.subTest(job=job_id, step=label):
                        self.assertTrue(step.get('id'), 'KTLO summary reads each step by id')
                        self.assertEqual(step.get('continue-on-error'), KTLO)

    def test_the_floor_step_runs_before_the_install_which_waits_on_it(self) -> None:
        for name, job_id in JOBS:
            steps = self.documents[name]['jobs'][job_id]['steps']
            ids = [step.get('id') for step in steps]
            floor, install = steps[ids.index('floor')], steps[ids.index('install')]
            with self.subTest(job=job_id):
                self.assertEqual(ids.index('floor') + 1, ids.index('install'))
                self.assertEqual((floor['name'], floor['run']), ("Check the tree's Python floor",
                                                                 'python util/python_floor.py'))
                self.assertIn('pip install', install['run'])
            for python in ('success', 'failure'):
                for below in ('true', 'false', ''):
                    context = {'steps': {'python': {'outcome': python},
                                         'floor': {'outputs': {'below': below} if below else {}}}}
                    with self.subTest(job=job_id, python=python, below=below):
                        self.assertIs(_workflows.evaluate_condition(floor['if'], context), python == 'success')
                        self.assertIs(_workflows.evaluate_condition(install['if'], context),
                                      python == 'success' and below != 'true')
            for step in steps[ids.index('install') + 1:]:
                if step.get('id') in ('tests', 'verify'):
                    self.assertEqual(step['if'], "${{ steps.install.outcome == 'success' }}")

    @unittest.skipIf(shutil.which('bash') is None or os.name == 'nt', 'needs bash and a POSIX shell')
    def test_a_ktlo_leg_installs_its_requirements_and_builds_nothing(self) -> None:
        """#639: each install step run as on a KTLO leg and on a supported one, with a stand-in ``python`` logging
        each call."""
        for name, job_id in JOBS:
            [install] = [step for step in self.documents[name]['jobs'][job_id]['steps'] if step.get('id') == 'install']
            for matrix, expected in zip(({'python-version': '3.8', 'ktlo': True}, {'python-version': '3.12'}),
                                        INSTALLS[job_id]):
                ktlo = 'true' if _workflows.evaluate_condition(install['env']['KTLO'], {'matrix': matrix}) else 'false'
                with self.subTest(job=job_id, matrix=matrix), tempfile.TemporaryDirectory() as tmp:
                    stand_in, calls = pathlib.Path(tmp, 'python'), pathlib.Path(tmp, 'calls')
                    stand_in.write_text(LOGGING_PYTHON, encoding='utf-8')
                    stand_in.chmod(0o755)
                    proc = subprocess.run(bash_argv('-e', '-o', 'pipefail', '-c', install['run'],  # nosec: B603
                                                    executable=str(shutil.which('bash'))),
                                          cwd=tmp, capture_output=True, text=True, check=False, timeout=60,
                                          env=dict(os.environ, KTLO=ktlo, CALLS=str(calls),
                                                   PATH=os.pathsep.join((tmp, os.environ.get('PATH', '')))))
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(calls.read_text(encoding='utf-8').splitlines(), [expected])

    def test_the_ktlo_summary_ends_each_ktlo_leg(self) -> None:
        for name, job_id in JOBS:
            *_, summary, _, _ = self.documents[name]['jobs'][job_id]['steps']
            with self.subTest(job=job_id):
                self.assertEqual((summary['name'], summary['if'], summary['run']), (
                    'KTLO summary', "${{ !cancelled() && matrix.ktlo == true && steps.checkout.outcome == 'success' }}",
                    '/usr/bin/python3 util/leg_summary.py ktlo'))
                self.assertEqual(summary['env']['STEPS'], '${{ toJSON(steps) }}')

    def test_each_step_reading_util_waits_on_a_checkout_that_succeeded(self) -> None:
        """#638: a KTLO checkout continues on error, and Compat's skips on a light diff; without the tree, ``KTLO
        summary`` finds no :file:`util/leg_summary.py`, and its failure annotates the leg."""
        for name, job_id in JOBS:
            steps = self.documents[name]['jobs'][job_id]['steps']
            with self.subTest(job=job_id):
                self.assertLessEqual({'KTLO summary', "Check the tree's Python floor"},
                                     {label(step) for step in steps if READS_UTIL.search(str(step.get('run', '')))})
                self.assertEqual(tree_gaps(steps, *KTLO_LEGS), ([], []))
                # The check finds a step that runs without the tree, and one the gate holds back from it.
                dropped = [dict(step, **{'if': step['if'].replace(" && steps.checkout.outcome == 'success'", '')})
                           if label(step) == 'KTLO summary' else step for step in steps]
                self.assertEqual(tree_gaps(dropped, *KTLO_LEGS), (['KTLO summary'], []))
                held = [dict(step, **{'if': "${{ steps.checkout.outcome == 'success' && matrix.ktlo != true }}"})
                        if label(step) == 'KTLO summary' else step for step in steps]
                self.assertEqual(tree_gaps(held, *KTLO_LEGS), ([], ['KTLO summary']))


if __name__ == '__main__':
    unittest.main()
