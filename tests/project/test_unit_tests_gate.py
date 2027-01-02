"""#149: ``Required checks passed`` passes exactly when every gating job did.

The ruleset requires the aggregate rather than each matrix leg, so its step is the
gate, and is run here, as ``bash -e`` runs it, on each kind of diff:

* **code** -- every job it ``needs:`` succeeded;
* **docs-only** (``code: false``) -- ``test`` and ``coverage`` may be skipped,
  as their own ``if:`` skips them, and nothing else may;
* **test-only** -- ``test`` runs its ``latest`` leg alone, so nothing may skip.

A ``changes`` that failed, or classified the diff in a way it cannot, lets nothing
skip. The workflow's shape is pinned too: the aggregate ``needs:`` every job but
``python-versions``, ``gate`` and ``platforms``; no job or step sets
``continue-on-error``, which reports a failure as a success, but ``platforms``,
which gates nothing (#434), the steps copying ``coverage``'s job summary, which are
best-effort (#436), and ``python-versions``' first checkout attempt, whose second
fails the job where it fails too (#466) -- not one the aggregate needs, nor the
aggregate, ``required-checks``, which the ruleset requires, nor ``gate``, which a
``gate-only`` caller reads; ``gate`` alone runs under ``gate-only``; and no unit
test outside :file:`tests/project` reads what a docs-only diff changes, so
skipping ``test`` there skips nothing that diff can break.

"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import bash_argv
from tests.project.test_classify_changes import classify_changes

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
#: The jobs the aggregate needs, and the step variable each one's result is read into.
GATING = {'test': 'TEST', 'coverage': 'COVERAGE', 'project-tests': 'PROJECT_TESTS', 'docs': 'DOCS',
          'sdist-tests': 'SDIST_TESTS', 'installed-package': 'INSTALLED_PACKAGE', 'changelog': 'CHANGELOG'}
#: The jobs the aggregate does not need: the one it reads no result of, the one only ``gate-only`` runs,
#: and the non-blocking ``platforms`` (#434).
UNGATED = ('python-versions', 'gate', 'platforms', 'test-ktlo')
#: What continues on error, by job and step name, or id where it has none: ``platforms`` and
#: ``test-ktlo``, which gate nothing (#434, #638), the best-effort steps copying a job summary
#: (#436), and ``python-versions``' first checkout attempt, whose second fails the job where it
#: fails too (#466).
CONTINUING = {('platforms', ''): True, ('test-ktlo', ''): True, ('python-versions', 'checkout'): True,
              **{(job, step): True for job in ('coverage', 'test', 'test-ktlo')
                 for step in ('Name the job summary', 'Upload the job summary')}}
#: And each step of ``test``'s that can fail, on a KTLO leg alone, in ``test-ktlo``, whose steps they are (#638).
CONTINUING.update({(job, step): '${{ matrix.ktlo == true }}' for job in ('test', 'test-ktlo') for step in (
    'checkout', 'python', "Check the tree's Python floor", 'Install package and test dependencies', 'Run unit tests',
    'KTLO summary')})
#: Every job succeeded, on a code diff.
GREEN = {'CHANGES': 'success', 'CODE': 'true', 'TEST_ONLY': 'false', **{name: 'success' for name in GATING.values()}}
#: What a test outside :file:`tests/project` could read that a docs-only diff changes.
DOCS_READ = re.compile(r'''\.md\b|['"]docs/|['"]docs['"]|README''')


def unit_tests() -> dict[str, Any]:
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load('unit-tests.yml')


class TestTheRequiredChecksStep(unittest.TestCase):
    """The ``Check every required job succeeded`` step, run with each set of results."""

    def setUp(self) -> None:
        if shutil.which('bash') is None:  # pragma: no cover
            self.skipTest('bash is not on PATH')
        job = unit_tests()['jobs']['required-checks']
        (self.step,) = job['steps']
        self.script = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-149-'))) / 'step.sh'
        self.script.write_text(self.step['run'], encoding='utf-8')

    def run_step(self, **results: str) -> tuple[int, str]:
        """The step's exit status and output, with :data:`GREEN` overridden by ``results``."""
        env = {'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', **GREEN, **results}
        result = subprocess.run(bash_argv('-e', str(self.script)),  # nosec: B603 B607
                                env=env, capture_output=True, text=True, check=False, timeout=30)
        return result.returncode, result.stdout + result.stderr

    def assertPasses(self, **results: str) -> None:
        status, output = self.run_step(**results)
        self.assertEqual(status, 0, output)
        self.assertNotIn('::error', output)

    def assertFails(self, job: str, **results: str) -> None:
        status, output = self.run_step(**results)
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error title={job}', output)

    def test_its_variables_are_the_needed_jobs_results(self) -> None:
        job = unit_tests()['jobs']['required-checks']
        self.assertEqual(self.step['env'], {
            'CHANGES': '${{ needs.changes.result }}',
            'CODE': '${{ needs.changes.outputs.code }}',
            'TEST_ONLY': '${{ needs.changes.outputs.test-only }}',
            **{variable: '${{ needs.%s.result }}' % name for name, variable in GATING.items()},
        })
        self.assertEqual(job['needs'], ['changes', *GATING])

    def test_a_code_diff_passes_only_when_every_job_succeeded(self) -> None:
        self.assertPasses()
        for name, variable in GATING.items():
            for result in ('failure', 'skipped', 'cancelled', ''):
                with self.subTest(job=name, result=result):
                    self.assertFails(name, **{variable: result})

    def test_a_docs_only_diff_may_skip_test_and_coverage_alone(self) -> None:
        docs = {'CODE': 'false', 'TEST': 'skipped', 'COVERAGE': 'skipped'}
        self.assertPasses(**docs)
        self.assertPasses(**dict(docs, TEST='success', COVERAGE='success'))
        for name, variable in GATING.items():
            with self.subTest(job=name):
                if variable in ('TEST', 'COVERAGE'):
                    self.assertFails(name, **dict(docs, **{variable: 'cancelled'}))
                    self.assertFails(name, **dict(docs, **{variable: 'failure'}))
                else:
                    self.assertFails(name, **dict(docs, **{variable: 'skipped'}))

    def test_a_test_only_diff_skips_nothing(self) -> None:
        self.assertPasses(TEST_ONLY='true')
        for variable in ('TEST', 'COVERAGE'):
            with self.subTest(variable=variable):
                self.assertFails(variable.lower(), TEST_ONLY='true', **{variable: 'skipped'})

    def test_an_unclassified_diff_skips_nothing(self) -> None:
        skipped = {'TEST': 'skipped', 'COVERAGE': 'skipped'}
        for label, changes in (('changes failed', {'CHANGES': 'failure', 'CODE': '', 'TEST_ONLY': ''}),
                               ('changes was cancelled', {'CHANGES': 'cancelled', 'CODE': 'false'}),
                               ('code is garbled', {'CODE': 'maybe'}),
                               ('test-only is garbled', {'CODE': 'false', 'TEST_ONLY': ''}),
                               ('docs-only and test-only', {'CODE': 'false', 'TEST_ONLY': 'true'})):
            with self.subTest(case=label):
                status, output = self.run_step(**changes, **skipped)
                self.assertEqual(status, 1, output)
                self.assertIn('::error title=changes did not classify the diff::', output)
                self.assertIn('::error title=test did not succeed::', output)


class TestTheWorkflowShape(unittest.TestCase):
    """Which job runs on which path."""

    def setUp(self) -> None:
        self.spec = unit_tests()
        self.jobs = self.spec['jobs']

    def test_the_aggregate_needs_every_job_but_the_ungated(self) -> None:
        job = self.jobs['required-checks']
        self.assertEqual(job['name'], 'Required checks passed')
        self.assertEqual(job['if'], '${{ always() && inputs.gate-only != true }}')
        self.assertEqual(set(job['needs']) | set(UNGATED) | {'required-checks'}, set(self.jobs))

    def test_only_what_gates_nothing_continues_on_error(self) -> None:
        """Continuing on error reports a failure as a success, which the aggregate would pass to the ruleset, and
        ``gate`` to a ``gate-only`` caller; ``python-versions`` would hand on an empty version, which setup-python
        takes as the one on ``PATH``. :data:`CONTINUING` gates nothing, or is backed by a step that fails its job."""
        self.assertLessEqual({'required-checks', 'gate', 'python-versions'}, set(self.jobs))
        found: dict[tuple[str, str], object] = {}
        for job_id, job in self.jobs.items():
            if 'continue-on-error' in job:
                found[job_id, ''] = job['continue-on-error']
            for step in job['steps']:
                if 'continue-on-error' in step:
                    found[job_id, step.get('name', step.get('id', step.get('uses')))] = step['continue-on-error']
        self.assertEqual(found, CONTINUING)

    def test_gate_only_runs_the_gate_alone(self) -> None:
        inputs = self.spec['on']['workflow_call']['inputs']
        self.assertEqual(inputs, {'gate-only': {
            'description': inputs['gate-only']['description'], 'type': 'boolean', 'required': False,
            'default': False}})
        self.assertEqual(self.jobs['gate']['if'], '${{ inputs.gate-only == true }}')
        self.assertEqual(self.jobs['gate']['needs'], ['python-versions'])
        self.assertNotIn('if', self.jobs['python-versions'])
        for job_id, job in self.jobs.items():
            if job_id not in UNGATED:
                with self.subTest(job=job_id):
                    state = {'inputs': {'gate-only': True}, 'needs': {}, _workflows.STATUS: {'cancelled': False}}
                    self.assertIs(_workflows.evaluate_condition(job['if'], state), False)

    def test_the_test_legs_skip_on_a_docs_only_diff_alone(self) -> None:
        self.assertEqual(self.jobs['test']['if'],
                         "${{ inputs.gate-only != true && needs.changes.outputs.code != 'false' }}")
        self.assertEqual(self.jobs['coverage']['if'], "${{ !cancelled() && inputs.gate-only != true "
                                                      "&& needs.changes.outputs.code != 'false' }}")
        for job_id in ('project-tests', 'docs'):
            with self.subTest(job=job_id):
                self.assertEqual(self.jobs[job_id]['if'], '${{ inputs.gate-only != true }}')

    def test_project_tests_runs_what_test_leaves_out(self) -> None:
        """Both ask :mod:`tests._pins`, as :file:`tests/project/test_project_pins.py` runs them (#252)."""
        pins = self.jobs['project-tests']['steps'][-1]
        self.assertEqual(self.jobs['project-tests']['needs'], ['changes'])
        self.assertEqual(pins['env'], {'CODE': '${{ needs.changes.outputs.code }}'})
        self.assertEqual(self.jobs['gate']['steps'][-1]['run'],
                         'python util/cap_file_size.py python -m pytest tests -p no:cacheprovider')

    def test_the_changes_job_classifies_this_workflows_own_pull_requests(self) -> None:
        (_, step) = self.jobs['changes']['steps']
        self.assertEqual(step['run'], 'python3 util/classify_changes.py')
        self.assertEqual(step['env'], {
            'OWN_PR': "${{ github.event_name == 'pull_request' && github.workflow == 'Unit Tests' }}"})
        self.assertEqual(self.spec['name'], 'Unit Tests')

    def test_the_compat_legs_report_on_a_light_diff(self) -> None:
        """A required context must report, so its legs run on a light diff and skip their steps."""
        job = _workflows.load('python-compatibility.yml')['jobs']['compatibility']
        self.assertTrue(job['if'].startswith('${{ !cancelled() && '))
        notice, checkout, python, *rest = job['steps']
        self.assertEqual(notice['if'], "${{ needs.changes.outputs.light == 'true' }}")
        self.assertEqual(checkout['if'], "${{ needs.changes.outputs.light != 'true' }}")
        self.assertEqual(python['if'], "${{ steps.checkout.outcome == 'success' }}")
        # #638: the install waits on the floor too, and the KTLO and job summaries run whatever failed, the KTLO
        # one once it has the tree.
        *rest, ktlo, name, upload = rest
        self.assertEqual([step['if'] for step in (ktlo, name, upload)],
                         ["${{ !cancelled() && matrix.ktlo == true && steps.checkout.outcome == 'success' }}",
                          '${{ always() }}', '${{ always() }}'])
        for step in rest:
            with self.subTest(step=step['name']):
                self.assertRegex(step['if'], r"^\$\{\{ steps\.\w+\.outcome == 'success'"
                                             r"(?: && steps\.floor\.outputs\.below != 'true')? \}\}$")

    def test_no_unit_test_reads_what_a_docs_only_diff_changes(self) -> None:
        found = []
        for path in sorted((ROOT / 'tests').rglob('*.py')):
            # NOTE: tests/_pins.py parses the Python under docs/ to classify the
            # pins (#252); its tests are pins, which a docs-only diff runs.
            if (ROOT / 'tests' / 'project') in path.parents or path == ROOT / 'tests' / '_pins.py':
                continue
            if DOCS_READ.search(path.read_text(encoding='utf-8')):
                found.append(str(path.relative_to(ROOT)))
        self.assertEqual(found, [], 'a docs-only diff skips `test`: run these in `project-tests` instead')

    def test_it_looks_for_the_docs_the_classifier_names(self) -> None:
        """A move of the Sphinx sources has to move :data:`DOCS_READ` with ``DOCS_DIR``."""
        for literal in (repr(classify_changes.DOCS_DIR), repr(classify_changes.DOCS_DIR.rstrip('/'))):
            with self.subTest(literal=literal):
                self.assertRegex(literal, DOCS_READ)


if __name__ == '__main__':
    unittest.main()
