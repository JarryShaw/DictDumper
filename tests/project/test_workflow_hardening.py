# -*- coding: utf-8 -*-
"""#149: every workflow holds the least token it needs and runs nothing it is handed.

Each test reads every file under :file:`.github/workflows`, as :func:`paths` lists
them, so a workflow added there is held to them all.

* :class:`TestPermissions`: each declares top-level ``permissions:``, so no job
  inherits the repository default. Unit Tests is a reusable workflow whose
  callers grant ``contents: read``, so no job of it asks for more, and Coverage
  Comment, the one that writes, grants nothing at the top and its job only
  ``actions: read`` and ``pull-requests: write``.
* :class:`TestUntrustedInput`: no ``run:`` splices an expression into its shell
  text, which a branch name or an artifact could turn into code; values reach
  scripts through ``env:``. No checkout keeps its token in the repository's git
  config, and none but Milestone and Project Status run on
  ``pull_request_target``, whose own pins are :mod:`tests.project.test_milestone`
  and :mod:`tests.project.test_project_status`. Coverage Comment checks out nothing
  and renders its comment from the artifact's numbers alone.
* :class:`TestConcurrencyAndCaps`: Unit Tests', Python Compatibility's and
  Coverage Comment's runs supersede each other only on a pull request, and
  every job has a ``timeout-minutes`` but a call of a reusable workflow, which
  cannot take one, so it calls a workflow file here, held to the same test.

"""

from __future__ import annotations

import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    import pathlib
    from typing import Any, Iterator

#: Each workflow's top-level ``permissions``.
TOP_LEVEL = {
    'ci-reports.yml': {},
    'codeql-analysis.yml': {},
    'conda-dry-run.yml': {},
    'coverage-comment.yml': {},
    'create-release.yml': {},
    'cron-python-versions.yml': {},
    'deploy-pages.yml': {},
    'lint.yml': {},
    'milestone.yml': {},
    'project-status-on-release.yml': {},
    'project-status.yml': {},
    'python-compatibility.yml': {'contents': 'read'},
    'stable-branch.yml': {},
    'sync-develop.yml': {},
    'unit-tests.yml': {'contents': 'read'},
}
#: The workflows that run on ``pull_request_target``, each pinned by its own tests.
PULL_REQUEST_TARGET = frozenset({'milestone.yml', 'project-status.yml'})
#: How a job-level ``uses:`` names a workflow of this repository.
LOCAL = './.github/workflows/'
#: An expression, ``${{ ... }}``.
EXPRESSION = re.compile(r'\$\{\{')
#: The marker Coverage Comment finds its own comment by.
MARKER = '<!-- dictdumper-coverage-report -->'


def paths() -> 'list[pathlib.Path]':
    """Every workflow file, of either suffix GitHub reads, or the caller skipped where :file:`.github/` is missing."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return sorted([*_workflows.WORKFLOWS.glob('*.yml'), *_workflows.WORKFLOWS.glob('*.yaml')])


def names() -> 'list[str]':
    """The file name of each of :func:`paths`."""
    return [path.name for path in paths()]


def workflow(name: 'str') -> 'dict[str, Any]':
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load(name)


def uncapped(jobs: 'dict[str, Any]') -> 'list[str]':
    """The jobs with no ``timeout-minutes``, bar a call of a reusable workflow (a job-level ``uses:``)."""
    return [job_id for job_id, job in jobs.items()
            if 'uses' not in job and not isinstance(job.get('timeout-minutes'), int)]


def all_steps() -> 'Iterator[tuple[str, str, dict[str, Any]]]':
    """``(workflow, job, step)`` for every step of every workflow, each once."""
    for name in names():
        for job_id, job in workflow(name)['jobs'].items():
            for step in job.get('steps') or []:
                yield name, job_id, step


class TestPermissions(unittest.TestCase):
    """The token each job holds."""

    def setUp(self) -> None:
        workflow('unit-tests.yml')  # skips the test, not each subtest, without .github/

    def test_each_workflow_declares_them_at_the_top(self) -> None:
        self.assertEqual(set(TOP_LEVEL), set(names()))
        for name, expected in TOP_LEVEL.items():
            with self.subTest(workflow=name):
                self.assertEqual(workflow(name)['permissions'], expected)

    def test_no_job_of_the_test_workflows_writes(self) -> None:
        """A called workflow can only narrow its caller's token, so a write scope here breaks every caller."""
        for name in ('unit-tests.yml', 'python-compatibility.yml'):
            for job_id, job in workflow(name)['jobs'].items():
                with self.subTest(workflow=name, job=job_id):
                    scopes = job.get('permissions', workflow(name)['permissions'])
                    self.assertNotIn('write', dict(scopes).values())

    def test_the_coverage_comment_job_writes_pull_requests_alone(self) -> None:
        jobs = workflow('coverage-comment.yml')['jobs']
        self.assertEqual(set(jobs), {'comment'})
        self.assertEqual(jobs['comment']['permissions'], {'actions': 'read', 'pull-requests': 'write'})


class TestUntrustedInput(unittest.TestCase):
    """What a pull request supplies stays data."""

    def setUp(self) -> None:
        workflow('unit-tests.yml')  # skips the test, not each subtest, without .github/

    def test_no_run_splices_an_expression(self) -> None:
        for name, job_id, step in all_steps():
            if 'run' in step:
                with self.subTest(workflow=name, job=job_id, step=step.get('name') or step['run'][:40]):
                    self.assertIsNone(EXPRESSION.search(step['run']))

    def test_no_checkout_persists_its_token(self) -> None:
        found = 0
        for name, job_id, step in all_steps():
            if str(step.get('uses', '')).startswith('actions/checkout@'):
                found += 1
                with self.subTest(workflow=name, job=job_id):
                    self.assertIs(step.get('with', {}).get('persist-credentials'), False)
        self.assertTrue(found)

    def test_only_the_listed_ones_run_on_pull_request_target(self) -> None:
        for name in names():
            with self.subTest(workflow=name):
                self.assertIs('pull_request_target' in workflow(name)['on'], name in PULL_REQUEST_TARGET)

    def test_coverage_comment_runs_after_unit_tests_and_checks_out_nothing(self) -> None:
        spec = workflow('coverage-comment.yml')
        self.assertEqual(spec['on'], {'workflow_run': {'workflows': ['Unit Tests'], 'types': ['completed']}})
        self.assertEqual(workflow('unit-tests.yml')['name'], 'Unit Tests')
        (step,) = spec['jobs']['comment']['steps']
        self.assertNotIn('uses', step)
        self.assertEqual(spec['jobs']['comment']['if'], "${{ github.event.workflow_run.event == 'pull_request' "
                                                        "&& github.event.workflow_run.conclusion != 'cancelled' }}")

    def test_coverage_comment_takes_the_pr_from_the_api_and_edits_its_own_comment(self) -> None:
        (step,) = workflow('coverage-comment.yml')['jobs']['comment']['steps']
        run = step['run']
        self.assertTrue(run.startswith('set -eu\n'))
        self.assertIn('*[!0-9a-f]*|\'\') echo "::error::unexpected head sha"; exit 1 ;;', run)
        self.assertIn('*[!0-9]*|\'\') echo "::notice::No open PR', run)
        self.assertIn('gh run download "$RUN_ID" --repo "$REPO" --pattern \'coverage-summary-*\' --dir "$dir"', run)
        # Once in the rendered body and once in the lookup that finds it again.
        self.assertEqual(run.count(MARKER), 2)
        self.assertIn('select(.user.login == "github-actions[bot]"', run)

    def test_the_artifacts_reach_coverage_comment_by_name(self) -> None:
        steps = workflow('unit-tests.yml')['jobs']['coverage']['steps']
        uploads = {step['with']['name']: step['with']['path'] for step in steps
                   if str(step.get('uses', '')).startswith('actions/upload-artifact@')}
        self.assertEqual(uploads['coverage-summary-${{ github.run_attempt }}'],
                         'coverage-comment/coverage-summary.json')
        self.assertIn('coverage-html', uploads)


class TestConcurrencyAndCaps(unittest.TestCase):
    """Unit Tests', Python Compatibility's and Coverage Comment's runs supersede each other only
    on a pull request, and no job runs uncapped."""

    def test_only_a_pull_requests_runs_are_superseded(self) -> None:
        """GitHub cancels a *pending* run whenever a newer one joins its group, so a push keys on its run."""
        group = workflow('coverage-comment.yml')['concurrency']
        self.assertIs(group['cancel-in-progress'], False)
        self.assertTrue(group['group'].rstrip().endswith('github.event.workflow_run.id }}'))
        for name, prefix in (('unit-tests.yml', 'unit-tests-${{ github.workflow }}-'),
                             ('python-compatibility.yml', 'python-compatibility-')):
            with self.subTest(workflow=name):
                self.assertEqual(workflow(name)['concurrency'], {
                    'group': prefix + "${{ github.event_name == 'pull_request' && github.ref || github.run_id }}",
                    'cancel-in-progress': "${{ github.event_name == 'pull_request' }}",
                })

    def test_every_job_is_capped(self) -> None:
        """A call of a reusable workflow cannot take ``timeout-minutes``, so it calls a file here held to this test."""
        found, calls = names(), 0
        for name in found:
            jobs = workflow(name)['jobs']
            with self.subTest(workflow=name):
                self.assertEqual(uncapped(jobs), [])
            for job_id, job in jobs.items():
                if 'uses' in job:
                    calls += 1
                    with self.subTest(workflow=name, job=job_id):
                        self.assertTrue(job['uses'].startswith(LOCAL), job['uses'])
                        self.assertIn(job['uses'][len(LOCAL):], found, 'the called workflow file does not exist')
        self.assertTrue(calls)

    def test_the_cap_check_exempts_a_call_alone(self) -> None:
        jobs = {
            'call': {'uses': f'{LOCAL}unit-tests.yml', 'with': {'gate-only': True}},
            'capped': {'runs-on': 'ubuntu-latest', 'timeout-minutes': 5, 'steps': [{'run': 'true'}]},
            'uncapped': {'runs-on': 'ubuntu-latest', 'steps': [{'run': 'true'}]},
            'gate': {'runs-on': 'ubuntu-latest', 'steps': [{'run': 'true'}]},
            'quoted-cap': {'runs-on': 'ubuntu-latest', 'timeout-minutes': '5', 'steps': [{'run': 'true'}]},
        }
        self.assertEqual(uncapped(jobs), ['uncapped', 'gate', 'quoted-cap'])


if __name__ == '__main__':
    unittest.main()
