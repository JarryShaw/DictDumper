"""#638: Create Release's ``pypi-ktlo`` tests the install of ``pypi``'s wheel on the KTLO tier, and uploads nothing.

Ported from PyPCAPKit's :file:`tests/project/test_ktlo_jobs_gate_nothing_1738.py`,
:file:`test_ktlo_legs_stay_green_1672.py` and :file:`test_release_gates.py` as they
hold its ``pypi-ktlo``, less its uploads, which the owner ruled out on #638. Pinned
here:

* **it gates nothing**: no job needs it, directly or through another; it continues on
  error as a whole and needs ``pypi``, calling no status-check function, so it runs
  once ``pypi`` has, and an empty tier skips it, as Actions rejects a matrix with no
  legs;
* **it uploads nothing**: no step publishes, tags, pushes, uploads or posts, it names
  no environment, reads no secret or token and holds ``contents: read`` alone, and the
  scan finds each of ``pypi``'s publishing steps put in it;
* **its legs are** ``test-ktlo``'s, on that job's runner, and its name ends in
  ``(KTLO)``, which no required context matches;
* **a leg below the checked-out floor skips by name**: the floor step runs right
  before the download, which waits on it, and each later step on the one before it;
* **each step continues on error**, with an ``id`` and a cap, and ``KTLO summary``
  ends the leg;
* **each step that reads** :file:`util/` waits on a checkout that succeeded, as
  :mod:`tests.project.test_ktlo_tier` pins it for the other KTLO legs, so a leg whose
  checkout failed runs none of them (#638);
* **it builds nothing** (#639): it installs the one wheel ``pypi`` uploaded, by
  pattern, the latest attempt's, which
  :mod:`tests.project.test_artifact_attempts` runs, and the check of the install is
  ``conda-test``'s.

"""

from __future__ import annotations

import copy
import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_conda_dry_run import publishes
from tests.project.test_create_release import STATUS_CHECK, closure, jobs
from tests.project.test_ktlo_tier import KTLO_LEGS, READS_UTIL, label, tree_gaps
from tests.project.test_python_versions import FIXTURE, legs, matrix, python_versions

if TYPE_CHECKING:
    from typing import Any

WORKFLOW = 'create-release.yml'
JOB = 'pypi-ktlo'
#: The leg's name in its annotations, which CI Reports' ``nonblocking()`` reads.
LEG = 'Python ${{ matrix.python-version }} (KTLO, non-blocking)'
#: An action or a command that uploads or publishes, an artifact's upload included.
UPLOADS = re.compile(r'upload|publish', re.IGNORECASE)
#: The steps after the install, each with the ``id`` of the step it waits on.
CHAIN = (('pick', 'download'), ('wheel', 'pick'), ('import', 'wheel'))
#: A step that builds a distribution, or installs the tools that do.
BUILDS = re.compile(r'-m build\b|\bsetup\.py\b|\bpip install\b.*\b(?:build|wheel|setuptools)\b(?![/"*])')
#: The line opening a step's script on its interpreter's standard input.
HEREDOC = "<<'EOF'"


def job() -> dict[str, Any]:
    return jobs()[JOB]


def workflow() -> dict[str, Any]:
    """Create Release, parsed, for the caller to change; as :func:`jobs`, it skips the test in the sdist."""
    jobs()
    return _workflows.load(WORKFLOW)


def steps(job_id: str = JOB) -> dict[str, dict[str, Any]]:
    """Job ``job_id``'s steps, by name, or, for an action, its ``id`` or what it uses."""
    return {step.get('name') or step.get('id') or step['uses']: step for step in jobs()[job_id]['steps']}


def offending(spec: dict[str, Any]) -> list[str]:
    """What in :data:`JOB` of ``spec``, a parsed Create Release, could publish: its environment, secrets or scopes, and
    each step that publishes, uploads or reads a secret or the run's token."""
    found = [key for key in ('environment', 'secrets') if key in spec['jobs'][JOB]]
    if spec['jobs'][JOB].get('permissions') != {'contents': 'read'}:
        found.append('permissions')
    if _workflows.job_reads(spec, JOB):
        found.append('reads')
    for step in spec['jobs'][JOB]['steps']:
        if publishes(step) or UPLOADS.search(f"{step.get('uses', '')}\n{step.get('run', '')}"):
            found.append(step.get('name') or step.get('uses'))
    return found


def body(run: str) -> list[str]:
    """The lines of ``run``'s script after its :data:`HEREDOC` line."""
    lines = run.splitlines()
    return lines[next(index for index, line in enumerate(lines) if line.endswith(HEREDOC)) + 1:]


class TestItGatesNothing(unittest.TestCase):

    def test_no_job_needs_it(self) -> None:
        spec = jobs()
        self.assertEqual([job_id for job_id in spec if JOB in closure(spec, job_id)], [])

    def test_it_never_fails_the_run_and_runs_once_pypi_has(self) -> None:
        found = job()
        self.assertIs(found['continue-on-error'], True)
        self.assertEqual(set(found['needs']), {'pypi', 'python-versions', 'version_check'})
        self.assertIsNone(STATUS_CHECK.search(found['if']))

    def test_an_empty_tier_skips_it(self) -> None:
        condition = job()['if']
        held = dict(FIXTURE['versions'], pypy={'pypy3.10': {'tier': 'ktlo'}, **FIXTURE['versions']['pypy']})
        for data, runs in ((FIXTURE, False), (dict(FIXTURE, versions=held), True)):
            found = python_versions.outputs(data)['test-ktlo']
            with self.subTest(matrix=found):
                self.assertIs(_workflows.evaluate_condition(condition, {
                    'needs': {'python-versions': {'outputs': {'test-ktlo': found}}}}), runs)

    def test_its_legs_are_test_ktlos_on_that_jobs_runner(self) -> None:
        found = job()
        ktlo = _workflows.load('unit-tests.yml')['jobs']['test-ktlo']
        self.assertEqual(found['strategy']['matrix'], ktlo['strategy']['matrix'])
        self.assertEqual(legs(matrix(WORKFLOW, JOB)), legs(matrix('unit-tests.yml', 'test-ktlo')))
        self.assertTrue(all(leg['ktlo'] is True for leg in legs(matrix(WORKFLOW, JOB))))
        self.assertEqual(found['runs-on'], ktlo['runs-on'])
        self.assertEqual(found['name'], 'Wheel install on Python ${{ matrix.python-version }} (KTLO)')


class TestItUploadsNothing(unittest.TestCase):

    def test_no_environment_secret_scope_or_upload(self) -> None:
        self.assertEqual(offending(workflow()), [])

    def test_the_scan_finds_each_of_pypis_publishing_steps_put_in_it(self) -> None:
        base, pypi = workflow(), steps('pypi')
        for name in ('Publish to PyPI', 'Publish package to TestPyPI', 'Upload package to GitHub Release',
                     'Upload the wheel for the KTLO legs'):
            with self.subTest(step=name):
                spec = copy.deepcopy(base)
                spec['jobs'][JOB]['steps'].insert(-1, copy.deepcopy(pypi[name]))
                self.assertIn(name, offending(spec))
        for key, value in (('environment', 'pypi'), ('permissions', {'contents': 'read', 'id-token': 'write'}),
                           ('env', {'TOKEN': '${{ secrets.GITHUB_TOKEN }}'}), ('secrets', 'inherit')):
            with self.subTest(key=key):
                spec = copy.deepcopy(base)
                spec['jobs'][JOB][key] = value
                self.assertTrue(offending(spec))


class TestTheFloor(unittest.TestCase):

    def test_the_floor_step_runs_before_the_download_which_waits_on_it(self) -> None:
        ids = [step.get('id') for step in job()['steps']]
        self.assertEqual(ids.index('floor') + 1, ids.index('download'))
        floor, download = steps()["Check the tree's Python floor"], steps()['Download the wheel']
        self.assertEqual((floor['id'], floor['run'], floor['env']),
                         ('floor', 'python util/python_floor.py', {'LEG': LEG}))
        self.assertEqual(download['id'], 'download')
        for python in ('success', 'failure'):
            for below in ('true', 'false', ''):
                context = {'steps': {'python': {'outcome': python},
                                     'floor': {'outputs': {'below': below} if below else {}}}}
                with self.subTest(python=python, below=below):
                    self.assertIs(_workflows.evaluate_condition(floor['if'], context), python == 'success')
                    self.assertIs(_workflows.evaluate_condition(download['if'], context),
                                  python == 'success' and below != 'true')

    def test_each_later_step_waits_on_the_one_before(self) -> None:
        """So a leg whose download the floor skipped skips the rest."""
        found = {step.get('id'): step for step in job()['steps']}
        ids = [step.get('id') for step in job()['steps']]
        for step, before in CHAIN:
            with self.subTest(step=step):
                self.assertEqual(ids.index(before) + 1, ids.index(step))
                for outcome in ('success', 'failure', 'skipped'):
                    self.assertIs(_workflows.evaluate_condition(found[step]['if'], {
                        'steps': {before: {'outcome': outcome}}}), outcome == 'success')


class TestTheSteps(unittest.TestCase):

    def test_each_step_continues_on_error_with_an_id_and_a_cap(self) -> None:
        *found, summary = job()['steps']
        for step in found:
            with self.subTest(step=step.get('name') or step['id']):
                self.assertTrue(step.get('id'), 'KTLO summary reads each step by id')
                self.assertIs(step['continue-on-error'], True)
                self.assertIsInstance(step['timeout-minutes'], int)
        self.assertLess(sum(step['timeout-minutes'] for step in found), job()['timeout-minutes'])
        self.assertEqual(summary, {'name': 'KTLO summary', 'if': "${{ !cancelled() && steps.checkout.outcome == "
                                                                 "'success' }}", 'continue-on-error': True,
                                   'env': {'LEG': LEG, 'STEPS': '${{ toJSON(steps) }}'},
                                   'run': '/usr/bin/python3 util/leg_summary.py ktlo'})

    def test_each_step_reading_util_waits_on_a_checkout_that_succeeded(self) -> None:
        """#638: the checkout continues on error, and a step reading :file:`util/` without it fails."""
        found = job()['steps']
        self.assertEqual([label(step) for step in found if READS_UTIL.search(str(step.get('run', '')))],
                         ["Check the tree's Python floor", 'KTLO summary'])
        self.assertEqual(tree_gaps(found, *KTLO_LEGS), ([], []))
        python = [{key: value for key, value in step.items() if key != 'if'} if step.get('id') == 'python' else step
                  for step in found]
        self.assertEqual(tree_gaps(python, *KTLO_LEGS), (["Check the tree's Python floor"], []))

    def test_it_installs_pypis_wheel_and_builds_nothing(self) -> None:
        """#639: the wheel ``pypi`` uploaded, by its name with ``*`` for the attempt, on the leg's own Python."""
        ours = steps()
        (upload,) = [step for step in jobs()['pypi']['steps']
                     if str(step.get('uses', '')).startswith('actions/upload-artifact@')]
        download = ours['Download the wheel']
        self.assertTrue(_workflows.pinned(download['uses'], 'actions/download-artifact'), download['uses'])
        self.assertEqual(download['with'], {'pattern': upload['with']['name'].replace('${{ github.run_attempt }}', '*'),
                                            'path': '${{ runner.temp }}/wheels'})
        self.assertEqual(upload['with']['path'], 'dist/*.whl')
        self.assertEqual(ours['python']['uses'], next(step['uses'] for step in jobs()['pypi']['steps']
                                                      if str(step.get('uses', '')).startswith('actions/setup-python@')))
        self.assertEqual(ours['python']['with'], {'python-version': '${{ matrix.python-version }}'})
        for name, step in ours.items():
            with self.subTest(step=name):
                self.assertNotRegex(str(step.get('run', '')), BUILDS)
                self.assertNotIn('dist/', str(step.get('run', '')))

    def test_the_build_scan_finds_a_build(self) -> None:
        for run in ('python -m build', 'python -m pip install -U pip build wheel', 'python setup.py bdist_wheel',
                    'python -m pip install build'):
            with self.subTest(run=run):
                self.assertRegex(run, BUILDS)
        for run in (steps()['Install the wheel']['run'], steps()["Pick the latest attempt's wheel"]['run']):
            with self.subTest(run=run):
                self.assertNotRegex(run, BUILDS)

    def test_it_checks_the_install_as_conda_test_does(self) -> None:
        """The wheel's own venv, outside the checkout and under ``-I``, so the checkout's tree cannot answer."""
        wheel, check = steps()['Install the wheel'], steps()['Test the installed wheel']
        conda = steps('conda-test')['Test the conda package']
        self.assertEqual(wheel['run'].splitlines(), ['python -m venv "$RUNNER_TEMP/ktlo"',
                                                     '"$RUNNER_TEMP/ktlo/bin/python" -m pip install '
                                                     '"$RUNNER_TEMP"/wheel/*.whl'])
        self.assertEqual(check['run'].splitlines()[:2], [
            'cd "$RUNNER_TEMP"', '"$RUNNER_TEMP/ktlo/bin/python" -I - "$DICTDUMPER_VERSION" ' + HEREDOC])
        self.assertEqual(body(check['run']), body(conda['run']))
        self.assertEqual(check['env'], conda['env'])


if __name__ == '__main__':
    unittest.main()
