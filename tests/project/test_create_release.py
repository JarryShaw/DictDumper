"""#160: :file:`.github/workflows/create-release.yml` publishes nothing ungated, unapproved or off its commit.

* :class:`TestTheGates`: every publisher needs the release test gate and
  ``github``, whose approval in ``github-release`` is the only one, through jobs
  whose ``if:`` calls no status-check function, so GitHub's implicit
  ``success()`` holds each until both have succeeded. A ``.devN`` version, and
  the release App's push of the tag ``github`` created, skip the gate and
  ``github``, and so everything after them (#614), as does a ``workflow_run``
  whose version is tagged already (#620).
* :class:`TestTheWorkflowRun`: a ``workflow_run`` of Unit Tests goes ahead only for
  a green push run of ``main`` that tested ``github.sha``; any other skips every
  job, ``release_status`` included, and is keyed on its own run id (#620).
* :class:`TestOneCommit`: every checkout takes ``github.sha``, and each publisher
  checks that the tags it publishes under name it before it publishes. On a dispatch
  or a ``workflow_run`` (#614, #620), the checks before ``github`` pass a tag not
  created yet, ``github`` creates it at the run's commit, and checks it after.
* :class:`TestNoBranchPush`: no step pushes a branch, force-pushes or reads a
  personal token; ``tag``'s one push is :mod:`tests.project.test_release_scripts`'s.
* :class:`TestHardening`: commit pins, as
  :mod:`tests.project.test_actions_pinned` holds every workflow to; token
  scopes, caps and no ``run:`` splicing an expression, as
  :mod:`tests.project.test_workflow_hardening` does; and its own concurrency,
  one run per tag or on ``main``, never cancelled, a run that releases nothing in
  a group of its own (#614, #620).
* :class:`TestTheSteps` runs ``Get Version``, ``Select release body``, ``Explain a
  refused release`` (#425), ``Check the distributions`` (#639) and ``Test the conda
  package`` under ``bash`` on scratch trees, and checks that each script step names
  a command its script takes.
* :class:`TestOneBuild`: ``pypi`` builds once, on ``latest``, one ``py3-none-any``
  wheel and the source distribution, with nothing retagging the wheel (#639).
* :class:`TestReleaseNotes`: :file:`.github/release.yml`'s categories.

Every test reads :file:`.github/`, which the source distribution does not ship,
so each skips there.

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
from tests._workflows import evaluate_condition, parse_condition
from tests._util_floors import skip_unless_util_latest

if TYPE_CHECKING:
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = 'create-release.yml'
#: Each publishing job, and the environment holding its credential.
PUBLISHERS = {'github': 'github-release', 'tag': 'conda-tag', 'pypi': 'pypi', 'conda': 'anaconda'}
#: The tags each job's "Check the release tags name this run's commit" step checks.
CHECKED = {
    'version_check': 'v${{ steps.get_version.outputs.DICTDUMPER_VERSION }}',
    'github': 'v${{ needs.version_check.outputs.DICTDUMPER_VERSION }}',
    'pypi': 'v${{ needs.version_check.outputs.DICTDUMPER_VERSION }}',
    'conda-build': 'v${{ needs.version_check.outputs.DICTDUMPER_VERSION }} '
                   'conda-${{ needs.version_check.outputs.DICTDUMPER_VERSION }}+0',
    'conda': 'v${{ needs.version_check.outputs.DICTDUMPER_VERSION }} '
             'conda-${{ needs.version_check.outputs.DICTDUMPER_VERSION }}+0',
}
CHECK_STEP = "Check the release tags name this run's commit"
#: What the checks before ``github`` creates the tag also pass: the event, by which a
#: dispatch's or a ``workflow_run``'s tag need not exist yet, and the ref, by which a dispatch off ``main`` is
#: refused (#614, #620).
UNTAGGED = {'DICTDUMPER_EVENT_NAME': '${{ github.event_name }}', 'DICTDUMPER_REF': '${{ github.ref }}'}
#: What ``version_check``'s check alone also passes, by which a ``workflow_run``'s tag at any commit outputs
#: ``DICTDUMPER_TAG_EXISTS`` (#620).
SKIP_TAGGED = {'DICTDUMPER_SKIP_TAGGED': 'true'}
#: ``github``'s check, after "Create Release", of the tag the release created on a dispatch or a ``workflow_run``.
CREATED_STEP = "Check the created tag names this run's commit"
#: ``github``'s ``target_commitish``: the run's commit on a dispatch or a ``workflow_run``, where the step creates the
#: tag, and ``''``, unset, on a tag push, where it exists.
TARGET = "${{ (github.event_name == 'workflow_dispatch' || github.event_name == 'workflow_run') && github.sha || '' }}"
#: The events that start a run before its tag exists (#614, #620).
UNTAGGED_EVENTS = "${{ github.event_name == 'workflow_dispatch' || github.event_name == 'workflow_run' }}"
#: Each job's ``needs``: what it reads, and for a publisher the gate and the approval.
#: ``conda-build`` and ``conda`` check the ``conda-<version>+0`` that ``tag`` pushes,
#: so each needs ``tag``; ``conda`` publishes the package ``conda-build`` built once
#: every ``conda-test`` leg installed it (#384). ``pypi-ktlo`` installs the wheel ``pypi``
#: built, so it needs ``pypi`` (#639).
NEEDS = {
    'python-versions': set(),
    'version_check': {'python-versions'},
    'unit-tests': {'version_check'},
    'github': {'unit-tests', 'version_check'},
    'tag': {'github', 'unit-tests', 'version_check'},
    'pypi': {'github', 'python-versions', 'unit-tests', 'version_check'},
    'pypi-ktlo': {'pypi', 'python-versions', 'version_check'},
    'conda-build': {'github', 'python-versions', 'tag', 'unit-tests', 'version_check'},
    'conda-test': {'conda-build', 'python-versions', 'version_check'},
    'conda': {'conda-build', 'conda-test', 'github', 'tag', 'unit-tests', 'version_check'},
    'release_status': {'version_check', 'unit-tests', 'github', 'tag', 'pypi', 'conda-build', 'conda-test', 'conda'},
}
#: The jobs ``release_status`` reports on: the gate, the publishers, and the conda
#: build and install test (#384).
REPORTED = ('version_check', 'unit-tests', *PUBLISHERS, 'conda-build', 'conda-test')
#: The ``if:`` that skips a development release, the release App's push of the tag
#: ``github`` created, which the run that created it releases (#614), and a
#: ``workflow_run`` whose version is tagged already (#620).
GATE_IF = ("${{ needs.version_check.outputs.DICTDUMPER_DEV_RELEASE != 'true' && "
           "!(github.event_name == 'push' && github.actor_id == vars.RELEASE_APP_BOT_ID) && "
           "(github.event_name != 'workflow_run' || needs.version_check.outputs.DICTDUMPER_TAG_EXISTS == 'false') }}")
#: The run a ``workflow_run`` goes ahead for: a green push run of ``main`` that tested ``github.sha`` (#620).
GO_AHEAD = ("github.event_name != 'workflow_run' || (github.event.workflow_run.conclusion == 'success' && "
            "github.event.workflow_run.event == 'push' && github.event.workflow_run.head_branch == 'main' && "
            "github.event.workflow_run.head_sha == github.sha)")
#: A Unit Tests run each field of which a ``workflow_run`` that skips changes, and the conclusions it may end with.
VERIFIED = {'conclusion': 'success', 'event': 'push', 'head_branch': 'main', 'head_sha': 'f' * 40}
CONCLUSIONS = ('failure', 'cancelled', 'skipped', 'timed_out', 'neutral', 'action_required', 'stale',
               'startup_failure')
#: The release App's bot, and a person.
BOT_ID, HUMAN_ID = '2000002', '1000001'
#: A status-check function, which overrides the implicit ``success()``.
STATUS_CHECK = re.compile(r'\b(?:always|cancelled|failure|success)\s*\(')
#: What a step that publishes runs or uses.
PUBLISHING = re.compile(r'softprops/action-gh-release@|pypa/gh-action-pypi-publish@|anaconda/actions/upload-package@|'
                        r'util/release_upload\.py|util/release_tags\.py conda')
#: A run of ``wheel``, its ``tags`` command that retagged a wheel per interpreter included (#230, #639).
RETAG = re.compile(r'-m wheel\b|\bwheel tags\b|wheel_rename')
#: What each job reading a secret or the run's token reads, by
#: :func:`tests._workflows.job_reads`: each publisher the secret its environment
#: holds, and each job uploading to the release the token.
READS = {'github': {'secrets.RELEASE_APP_PRIVATE_KEY', 'secrets.GITHUB_TOKEN'},
         'tag': {'secrets.DICTDUMPER_ACTIONS_DEPLOY_KEY'}, 'pypi': {'secrets.GITHUB_TOKEN'},
         'conda': {'secrets.ANACONDA_TOKEN', 'secrets.GITHUB_TOKEN'}}


def jobs() -> dict[str, Any]:
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load(WORKFLOW)['jobs']


def needs(job: dict[str, Any]) -> list[str]:
    value = job.get('needs', [])
    return [value] if isinstance(value, str) else list(value)


def closure(spec: dict[str, Any], name: str) -> set[str]:
    """Every job ``name`` needs, directly or through another."""
    found, todo = set(), needs(spec[name])
    while todo:
        job = todo.pop()
        if job not in found:
            found.add(job)
            todo.extend(needs(spec[job]))
    return found


def context(event_name: str = 'push', ref: str = 'refs/tags/v1.0.0', actor_id: str = HUMAN_ID,
            bot_id: str = BOT_ID, dev: str = 'false', run_id: str = '100', tag_exists: object = '',
            run: dict[str, Any] | None = None, cancelled: bool = False) -> dict[str, Any]:
    """A run's contexts, as :func:`tests._workflows.evaluate_condition` reads them; a ``workflow_run``'s Unit Tests
    run is :data:`VERIFIED` bar the fields ``run`` gives."""
    event = {'workflow_run': {**VERIFIED, **(run or {})}} if event_name == 'workflow_run' else {}
    return {'github': {'event_name': event_name, 'ref': ref, 'actor_id': actor_id, 'run_id': run_id,
                       'sha': 'f' * 40, 'event': event},
            'vars': {'RELEASE_APP_BOT_ID': bot_id},
            'needs': {'version_check': {'outputs': {'DICTDUMPER_DEV_RELEASE': dev,
                                                    'DICTDUMPER_TAG_EXISTS': tag_exists}}},
            _workflows.STATUS: {'cancelled': cancelled}}


def evaluate(expression: str, **contexts: str) -> object:
    """The value of ``expression``, one ``${{ }}`` whole, in :func:`context`."""
    return _workflows._evaluate(parse_condition(expression), context(**contexts))


def text(step: dict[str, Any]) -> str:
    return f"{step.get('uses', '')}\n{step.get('run', '')}"


def read(spec: dict[str, Any]) -> dict[str, set[str]]:
    """What each job of ``spec``, a parsed workflow, reads by :func:`tests._workflows.job_reads`, where it reads any."""
    return {job_id: found for job_id in spec['jobs'] if (found := _workflows.job_reads(spec, job_id))}


class TestTheGates(unittest.TestCase):

    def test_each_publisher_waits_for_the_gate_and_the_approval(self) -> None:
        spec = jobs()
        for name in PUBLISHERS:
            with self.subTest(job=name):
                path = {name} | closure(spec, name)
                self.assertIn('unit-tests', path)
                self.assertIn('version_check', path)
                if name != 'github':
                    self.assertIn('github', path)
                for job in path - {'python-versions'}:
                    self.assertIsNone(STATUS_CHECK.search(str(spec[job].get('if', ''))), job)

    def test_each_job_needs_what_it_reads(self) -> None:
        self.assertEqual({job_id: set(needs(job)) for job_id, job in jobs().items()}, NEEDS)

    def test_only_github_waits_for_a_reviewer(self) -> None:
        spec = jobs()
        named = {job_id: job['environment'] for job_id, job in spec.items() if 'environment' in job}
        self.assertEqual(named, PUBLISHERS)

    def test_a_dev_release_skips_the_gate_and_github(self) -> None:
        spec = jobs()
        for name in ('unit-tests', 'github'):
            with self.subTest(job=name):
                self.assertEqual(spec[name]['if'], GATE_IF)
        for name in ('tag', 'pypi', 'conda-build', 'conda-test', 'conda'):
            with self.subTest(job=name):
                self.assertNotIn('if', spec[name])

    def test_the_apps_tag_push_skips_the_gate_and_github(self) -> None:
        """#614: the App's token, unlike ``GITHUB_TOKEN``, starts a run with the tag ``github`` creates, and that
        run's ``github.actor_id`` is the App's bot. Only that push skips: a person's push, a dispatch, and every
        run while ``vars.RELEASE_APP_BOT_ID`` is unset still release."""
        condition = jobs()['unit-tests']['if']
        for contexts, expected in (
                ({'actor_id': BOT_ID}, False),
                ({}, True),
                ({'actor_id': BOT_ID, 'bot_id': ''}, True),
                ({'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main', 'actor_id': BOT_ID}, True),
                ({'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main'}, True),
                ({'dev': 'true'}, False),
                ({'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main', 'dev': 'true'}, False),
        ):
            with self.subTest(**contexts):
                self.assertIs(evaluate_condition(condition, context(**contexts)), expected)

    def test_a_workflow_run_tagged_already_skips_the_gate_and_github(self) -> None:
        """#620: every push after a release reads the released ``__version__`` on a newer commit, so a tag at any
        commit releases nothing and asks for no approval; an unset output skips too, which ``release_status``
        fails. A tag push and a dispatch never read it."""
        condition = jobs()['unit-tests']['if']
        main = {'event_name': 'workflow_run', 'ref': 'refs/heads/main'}
        for contexts, expected in (
                ({**main, 'tag_exists': 'false'}, True),
                ({**main, 'tag_exists': 'true'}, False),
                ({**main, 'tag_exists': ''}, False),
                ({**main, 'tag_exists': 'false', 'dev': 'true'}, False),
                ({**main, 'tag_exists': 'false', 'actor_id': BOT_ID}, True),
                ({'tag_exists': 'true'}, True),
                ({'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main', 'tag_exists': 'true'}, True),
        ):
            with self.subTest(**contexts):
                self.assertIs(evaluate_condition(condition, context(**contexts)), expected)

    def test_the_gate_runs_the_full_suite(self) -> None:
        gate = jobs()['unit-tests']
        self.assertEqual(gate['uses'], './.github/workflows/unit-tests.yml')
        self.assertEqual(gate['with'], {'gate-only': True})
        self.assertEqual(gate['needs'], ['version_check'])
        self.assertEqual(gate['permissions'], {'contents': 'read'})

    def test_each_secret_is_read_by_one_publisher(self) -> None:
        """By name, by index or whole, in a step, a job's other keys or the workflow's own.

        The run's token, no environment's secret, is read by each job uploading to the release.
        """
        jobs()
        self.assertEqual(read(_workflows.load(WORKFLOW)), READS)

    def test_a_read_outside_a_step_or_not_by_name_is_caught(self) -> None:
        """Each form of read, in a job that reads only the token, and what :func:`read` names it."""
        jobs()
        step = 'Build Package'
        for where, env, name in (
                ('workflow', {'LEAK': '${{ secrets.ANACONDA_TOKEN }}'}, 'secrets.ANACONDA_TOKEN'),
                ('job', {'LEAK': '${{ secrets.ANACONDA_TOKEN }}'}, 'secrets.ANACONDA_TOKEN'),
                ('step', {'LEAK': "${{ secrets['ANACONDA_TOKEN'] }}"}, 'secrets.ANACONDA_TOKEN'),
                ('step', {'LEAK': "${{ github['token'] }}"}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(secrets) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ toJSON(github) }}'}, 'github'),
                ('step', {'LEAK': '${{ SECRETS.ANACONDA_TOKEN }}'}, 'secrets.ANACONDA_TOKEN'),
                ('step', {'LEAK': '${{ secrets.anaconda_token }}'}, 'secrets.ANACONDA_TOKEN'),
                ('step', {'LEAK': '${{ GITHUB.TOKEN }}'}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(SECRETS) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ github[matrix.key] }}'}, 'github'),
                ('step', {'LEAK': "${{ github[format('{0}', 'token')] }}"}, 'github'),
                ('step', {'LEAK': '${{ join(github.*) }}'}, 'github'),
                ('step', {'LEAK': '${{ secrets[matrix.key] }}'}, 'secrets'),
        ):
            with self.subTest(where=where, env=env):
                spec = _workflows.load(WORKFLOW)
                job = spec['jobs']['pypi']
                target = {'workflow': spec, 'job': job,
                          'step': next(found for found in job['steps'] if found.get('name') == step)}[where]
                target.setdefault('env', {}).update(env)
                leaked = spec['jobs'] if where == 'workflow' else ['pypi']
                self.assertEqual(read(spec), {**READS, **{job_id: READS.get(job_id, set()) | {name}
                                                          for job_id in leaked}})
        spec = _workflows.load(WORKFLOW)
        spec['jobs']['unit-tests']['secrets'] = 'inherit'
        self.assertEqual(read(spec), {**READS, 'unit-tests': {'secrets'}})

    def test_the_status_report_reads_every_job(self) -> None:
        report = jobs()['release_status']
        self.assertEqual(report['if'], f'${{{{ !cancelled() && ({GO_AHEAD}) }}}}')
        self.assertEqual(set(report['needs']), set(REPORTED))
        env = report['steps'][-1]['env']
        for job in REPORTED:
            with self.subTest(job=job):
                self.assertIn(f'${{{{ needs.{job}.result }}}}', env.values())

    def test_the_status_report_reads_what_the_gate_and_version_check_compare(self) -> None:
        """#614: the event and ref ``version_check``'s check refuses a dispatch by, and the actor and bot id the
        gate's ``if:`` skips the App's push by."""
        env = jobs()['release_status']['steps'][-1]['env']
        self.assertEqual({name: env.get(name) for name in (*UNTAGGED, 'DICTDUMPER_ACTOR_ID',
                                                           'DICTDUMPER_RELEASE_APP_BOT_ID', 'DICTDUMPER_TAG_EXISTS')},
                         {**UNTAGGED, 'DICTDUMPER_ACTOR_ID': '${{ github.actor_id }}',
                          'DICTDUMPER_RELEASE_APP_BOT_ID': '${{ vars.RELEASE_APP_BOT_ID }}',
                          'DICTDUMPER_TAG_EXISTS': '${{ needs.version_check.outputs.DICTDUMPER_TAG_EXISTS }}'})


class TestTheWorkflowRun(unittest.TestCase):
    """#620: Unit Tests' completion starts Create Release, which goes ahead only for the commit a push of ``main``
    verified, while it is still ``main``'s tip."""

    def test_it_starts_on_unit_tests_completing(self) -> None:
        jobs()
        trigger = _workflows.load(WORKFLOW)['on']['workflow_run']
        self.assertEqual(trigger, {'workflows': [_workflows.load('unit-tests.yml')['name']], 'types': ['completed']})

    def test_only_a_green_push_of_mains_tip_goes_ahead(self) -> None:
        """A pull request's run, ``develop``'s, one that did not pass, and one whose commit ``main`` has moved past
        skip; a tag push and a dispatch always go ahead here."""
        spec = jobs()
        condition = spec['python-versions']['if']
        self.assertEqual(condition, f'${{{{ {GO_AHEAD} }}}}')
        main = {'event_name': 'workflow_run', 'ref': 'refs/heads/main'}
        self.assertTrue(evaluate_condition(condition, context(**main)))
        for run in ({'event': 'pull_request'}, {'head_branch': 'develop'}, {'head_sha': 'e' * 40},
                    *({'conclusion': conclusion} for conclusion in CONCLUSIONS)):
            with self.subTest(**run):
                self.assertFalse(evaluate_condition(condition, context(**main, run=run)))
        for contexts in ({}, {'event_name': 'workflow_dispatch', 'ref': 'refs/heads/develop'}):
            with self.subTest(**contexts):
                self.assertTrue(evaluate_condition(condition, context(**contexts)))

    def test_a_workflow_run_that_skips_skips_every_job(self) -> None:
        """Each job but ``release_status`` needs ``python-versions`` and calls no status-check function, so
        GitHub's implicit ``success()`` skips it; ``release_status`` repeats the filter beside its
        ``!cancelled()``."""
        spec = jobs()
        for job_id in set(spec) - {'python-versions', 'release_status'}:
            with self.subTest(job=job_id):
                self.assertIn('python-versions', closure(spec, job_id))
                self.assertIsNone(STATUS_CHECK.search(str(spec[job_id].get('if', ''))), job_id)
        condition, report = spec['python-versions']['if'], spec['release_status']['if']
        main = {'event_name': 'workflow_run', 'ref': 'refs/heads/main'}
        for contexts in ({}, {'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main'}, main,
                         {**main, 'run': {'event': 'pull_request'}}, {**main, 'run': {'head_sha': 'e' * 40}},
                         {**main, 'run': {'conclusion': 'failure'}}):
            with self.subTest(**contexts):
                self.assertIs(evaluate_condition(report, context(**contexts)),
                              evaluate_condition(condition, context(**contexts)))
                self.assertFalse(evaluate_condition(report, context(**contexts, cancelled=True)))

    def test_version_check_outputs_whether_the_version_is_tagged(self) -> None:
        """The check step's own output, which the gate, ``github`` and ``release_status`` read."""
        job = jobs()['version_check']
        step = next(step for step in job['steps'] if step.get('name') == CHECK_STEP)
        self.assertEqual(step['id'], 'tags')
        self.assertEqual(job['outputs']['DICTDUMPER_TAG_EXISTS'], '${{ steps.tags.outputs.DICTDUMPER_TAG_EXISTS }}')
        for job_id in ('unit-tests', 'github'):
            with self.subTest(job=job_id):
                self.assertIn('needs.version_check.outputs.DICTDUMPER_TAG_EXISTS', jobs()[job_id]['if'])


class TestOneCommit(unittest.TestCase):

    def test_every_checkout_is_the_runs_commit_without_a_token(self) -> None:
        for job_id, job in jobs().items():
            for step in job.get('steps', []):
                if str(step.get('uses', '')).startswith('actions/checkout@'):
                    with self.subTest(job=job_id):
                        self.assertIs(step['with']['persist-credentials'], False)
                        if job_id != 'python-versions':
                            self.assertEqual(step['with']['ref'], '${{ github.sha }}')

    def test_each_publisher_checks_its_tags_before_it_publishes(self) -> None:
        spec = jobs()
        for job_id, tags in CHECKED.items():
            with self.subTest(job=job_id):
                steps = spec[job_id]['steps']
                index = next(index for index, step in enumerate(steps) if step.get('name') == CHECK_STEP)
                self.assertEqual(steps[index]['run'], 'python3 util/release_tags.py check')
                self.assertEqual(steps[index]['env'], {'DICTDUMPER_TAGS': tags,
                                                       'DICTDUMPER_RUN_SHA': '${{ github.sha }}',
                                                       **(UNTAGGED if job_id in ('version_check', 'github') else {}),
                                                       **(SKIP_TAGGED if job_id == 'version_check' else {})})
                self.assertFalse([step for step in steps[:index] if PUBLISHING.search(text(step))])
        for job_id in PUBLISHERS:
            with self.subTest(job=job_id):
                self.assertTrue([step for step in spec[job_id]['steps'] if PUBLISHING.search(text(step))])

    def test_a_dispatch_creates_its_tag_at_the_runs_commit(self) -> None:
        """#614, #620: on a dispatch or a ``workflow_run``, ``action-gh-release`` creates the missing tag at
        ``target_commitish``, whose default is the default branch as it is by the approval; on a tag push the tag
        exists, and GitHub's workflow-file rule checks a given target, so it is unset."""
        steps = jobs()['github']['steps']
        names = [step.get('name') for step in steps]
        release = steps[names.index('Create Release')]
        self.assertEqual(release['with']['target_commitish'], TARGET)
        self.assertEqual(release['with']['tag_name'], 'v${{ needs.version_check.outputs.DICTDUMPER_VERSION }}')
        self.assertEqual(evaluate(TARGET, event_name='workflow_dispatch', ref='refs/heads/main'), 'f' * 40)
        self.assertEqual(evaluate(TARGET, event_name='workflow_run', ref='refs/heads/main'), 'f' * 40)
        self.assertEqual(evaluate(TARGET), '')

    def test_a_dispatchs_created_tag_is_checked_before_any_job_publishes(self) -> None:
        """#614, #620: after "Create Release", on a dispatch or a ``workflow_run`` alone, without :data:`UNTAGGED`, so
        the tag must exist."""
        steps = jobs()['github']['steps']
        names = [step.get('name') for step in steps]
        self.assertEqual(names.index(CREATED_STEP), names.index('Create Release') + 1)
        self.assertEqual(steps[names.index(CREATED_STEP)], {
            'name': CREATED_STEP, 'if': UNTAGGED_EVENTS,
            'env': {'DICTDUMPER_TAGS': CHECKED['github'], 'DICTDUMPER_RUN_SHA': '${{ github.sha }}'},
            'run': 'python3 util/release_tags.py check'})
        for job_id in ('pypi', 'conda-build', 'conda'):
            with self.subTest(job=job_id):
                env = next(step for step in jobs()[job_id]['steps'] if step.get('name') == CHECK_STEP)['env']
                self.assertFalse(set(env) & set(UNTAGGED))

    def test_tag_checks_the_release_tag_itself(self) -> None:
        step = next(step for step in jobs()['tag']['steps'] if step.get('name') == 'Create Tag')
        self.assertEqual(step['run'], 'python3 util/release_tags.py conda')
        self.assertEqual(step['env']['DICTDUMPER_RUN_SHA'], '${{ github.sha }}')


class TestNoBranchPush(unittest.TestCase):

    def test_no_step_pushes_a_branch_or_forces(self) -> None:
        for job_id, job in jobs().items():
            for step in job.get('steps', []):
                with self.subTest(job=job_id, step=step.get('name')):
                    self.assertNotRegex(str(step.get('run', '')), r'git\s+push|--force|\bgit\s+tag\b')
                    self.assertNotIn('github-push-action', str(step.get('uses', '')))
                    self.assertNotIn('generate-release-changelog', str(step.get('uses', '')))
                    self.assertNotRegex(str(step), r'secrets\.DICTDUMPER\b(?!_)')

    def test_the_tag_job_writes_through_the_deploy_key(self) -> None:
        steps = jobs()['tag']['steps']
        self.assertEqual(steps[0]['with'], {'ssh-private-key': '${{ secrets.DICTDUMPER_ACTIONS_DEPLOY_KEY }}'})
        self.assertIn('git remote set-url origin git@github.com:JarryShaw/DictDumper.git', steps[2]['run'])
        self.assertEqual(jobs()['tag']['permissions'], {'contents': 'read'})


class TestHardening(unittest.TestCase):

    def test_every_action_is_pinned_to_a_commit(self) -> None:
        jobs()
        raw = (_workflows.WORKFLOWS / WORKFLOW).read_text(encoding='utf-8')
        lines = [line for line in raw.splitlines() if re.match(r'\s*(?:- )?uses: (?!\./)', line)]
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line.strip()):
                self.assertRegex(line, _workflows.PINNED)

    def test_no_job_holds_more_than_it_declares(self) -> None:
        jobs()
        spec = _workflows.load(WORKFLOW)
        self.assertEqual(spec['permissions'], {})
        writes = {job_id: job['permissions'] for job_id, job in spec['jobs'].items()
                  if set(job['permissions'].values()) - {'read'}}
        self.assertEqual(writes, {'github': {'contents': 'write'}, 'pypi': {'contents': 'write', 'id-token': 'write'},
                                  'conda': {'contents': 'write'}})

    def test_every_job_is_capped_and_no_run_splices_an_expression(self) -> None:
        for job_id, job in jobs().items():
            with self.subTest(job=job_id):
                if 'uses' not in job:
                    self.assertIsInstance(job['timeout-minutes'], int)
                for step in job.get('steps', []):
                    self.assertNotIn('${{', str(step.get('run', '')))

    def test_one_run_per_tag_never_cancelled(self) -> None:
        jobs()
        spec = _workflows.load(WORKFLOW)
        self.assertEqual(spec['on'], {'push': {'tags': ['v*']}, 'workflow_dispatch': None,
                                      'workflow_run': {'workflows': ['Unit Tests'], 'types': ['completed']}})
        self.assertIs(spec['concurrency']['cancel-in-progress'], False)

    def test_a_dispatch_on_main_shares_mains_group_and_one_elsewhere_has_its_own(self) -> None:
        """#614: two dispatches on one tip would both find the tag missing, so they queue; a group holds one
        pending run and cancels it when another joins, so a dispatch off ``main``, which releases nothing, is keyed
        on its run id and cannot displace one pending on ``main`` (PyPCAPKit's #1705)."""
        jobs()
        group = _workflows.load(WORKFLOW)['concurrency']['group']
        prefix, _, body = group.partition('${{')
        self.assertEqual(prefix, 'create-release-')
        expression = '${{' + body

        def key(**contexts: str) -> str:
            return f'{prefix}{evaluate(expression, **contexts)}'

        self.assertEqual(key(), 'create-release-refs/tags/v1.0.0')
        self.assertEqual(key(actor_id=BOT_ID), 'create-release-refs/tags/v1.0.0')
        main = {'event_name': 'workflow_dispatch', 'ref': 'refs/heads/main'}
        self.assertEqual({key(**main, run_id='100'), key(**main, run_id='101')}, {'create-release-refs/heads/main'})
        for ref in ('refs/heads/develop', 'refs/tags/v1.0.0'):
            with self.subTest(ref=ref):
                self.assertEqual(key(event_name='workflow_dispatch', ref=ref, run_id='102'), 'create-release-102')

    def test_a_workflow_run_shares_mains_group_exactly_when_it_goes_ahead(self) -> None:
        """#620: one that goes ahead queues with a dispatch on the same tip, so only one creates the tag; any other
        releases nothing, so it is keyed on its run id and cannot displace a run pending on ``main``."""
        jobs()
        prefix, _, body = _workflows.load(WORKFLOW)['concurrency']['group'].partition('${{')
        expression = parse_condition('${{' + body)

        def key(**contexts: Any) -> str:
            return f'{prefix}{_workflows._evaluate(expression, context(**contexts))}'

        condition = jobs()['python-versions']['if']
        main = {'event_name': 'workflow_run', 'ref': 'refs/heads/main', 'run_id': '103'}
        self.assertEqual(key(**main), key(event_name='workflow_dispatch', ref='refs/heads/main', run_id='101'))
        for run in ({}, {'event': 'pull_request'}, {'head_branch': 'develop'}, {'head_sha': 'e' * 40},
                    *({'conclusion': conclusion} for conclusion in CONCLUSIONS)):
            with self.subTest(**run):
                runs = evaluate_condition(condition, context(**main, run=run))
                expected = 'create-release-refs/heads/main' if runs else 'create-release-103'
                self.assertEqual(key(**main, run=run), expected)


class TestTheSteps(unittest.TestCase):
    """The inline steps, run under ``bash`` as the runner runs them."""

    def setUp(self) -> None:
        jobs()
        if shutil.which('bash') is None:
            raise unittest.SkipTest('bash not found on PATH')
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-160-')
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.output = self.root / 'output'
        # `python` is the interpreter running the tests, as setup-python puts it on PATH:
        # a wrapper, since a symlink out of a venv loses the venv's packages.
        (self.root / 'bin').mkdir()
        shim = self.root / 'bin' / 'python'
        shim.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -B "$@"\n', encoding='utf-8')
        shim.chmod(0o755)

    def run_step(self, job: str, name: str, **env: str) -> subprocess.CompletedProcess[str]:
        step = next(step for step in jobs()[job]['steps'] if step.get('name') == name)
        self.output.write_text('', encoding='utf-8')
        environ = {'PATH': os.pathsep.join((str(self.root / 'bin'), os.environ.get('PATH', ''))),
                   'GITHUB_OUTPUT': str(self.output), **env}
        return subprocess.run(bash_argv('-e', '-o', 'pipefail', '-c', step['run']),  # nosec
                              cwd=self.root, env=environ, capture_output=True, text=True, check=False, timeout=60)

    def outputs(self) -> dict[str, str]:
        return dict(line.split('=', 1) for line in self.output.read_text(encoding='utf-8').splitlines())

    def test_get_version_reads_the_tree_as_text(self) -> None:
        skip_unless_util_latest('util/bump_version.py')
        (self.root / 'util').mkdir()
        for name in ('bump_version.py', '_actions.py'):
            shutil.copy(ROOT / 'util' / name, self.root / 'util' / name)
        (self.root / 'dictdumper').mkdir()
        for version, pre, dev, label in (('1.0.0', 'false', 'false', 'main'), ('1.0.0rc1', 'true', 'false', 'dev'),
                                         ('1.0.0.dev2', 'true', 'true', 'dev'),
                                         ('1.0.0.post1', 'false', 'false', 'main')):
            with self.subTest(version=version):
                # A module that cannot be imported, so only a text read finds the version.
                init = self.root / 'dictdumper' / '__init__.py'
                init.write_text(f"import missing\n__version__ = '{version}'\n", encoding='utf-8')
                result = self.run_step('version_check', 'Get Version')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.outputs(), {'DICTDUMPER_VERSION': version, 'DICTDUMPER_PRERELEASE': pre,
                                                  'DICTDUMPER_DEV_RELEASE': dev, 'DICTDUMPER_CONDA_LABEL': label})

    def test_the_release_body_is_the_entry_for_this_version(self) -> None:
        for heading, path, warning in (('## 1.0.0 -- 2026-12-20', 'CHANGELOG.md', None),
                                       ('## 1.0.0 -- unreleased', 'CHANGELOG.md', 'Changelog entry is undated'),
                                       ('## 0.8.5 -- 2026-10-30', None, 'Release body generated'),
                                       (None, None, 'Release body generated')):
            with self.subTest(heading=heading):
                changelog = self.root / 'CHANGELOG.md'
                if heading is None:
                    changelog.unlink(missing_ok=True)
                else:
                    changelog.write_text(f'{heading}\n\nThe entry.\n', encoding='utf-8')
                result = self.run_step('github', 'Select release body', DICTDUMPER_VERSION='1.0.0')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.outputs(), {'path': path} if path else {})
                self.assertEqual(re.findall(r'::warning title=([^:]+)::', result.stdout),
                                 [warning] if warning else [])

    def explain(self, outcome: str, event: str = 'push') -> str:
        """The one line "Explain a refused release" prints, after the App's token step ended ``outcome``, in a run
        ``event`` started."""
        step = next(step for step in jobs()['github']['steps'] if step.get('name') == 'Explain a refused release')
        env = {'DICTDUMPER_VERSION': '1.0.0', 'DICTDUMPER_APP_TOKEN_OUTCOME': outcome, 'DICTDUMPER_EVENT_NAME': event}
        self.assertEqual(sorted(step['env']), sorted(env))
        self.assertEqual(step['env']['DICTDUMPER_EVENT_NAME'], '${{ github.event_name }}')
        self.assertEqual(step['if'], "${{ failure() && steps.create_release.outcome == 'failure' }}")
        result = self.run_step('github', 'Explain a refused release', **env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.outputs(), result.stderr), ({}, ''))
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith('::error title=Could not create v1.0.0::'), lines[0])
        self.assertIn('Delete any draft v1.0.0 this left, then re-run this job.', lines[0])
        return lines[0]

    def test_a_refused_release_with_github_token_names_the_apps_setup(self) -> None:
        """#425: ``skipped``, as ``vars.RELEASE_APP_CLIENT_ID`` was unset."""
        mint = next(step for step in jobs()['github']['steps'] if step.get('id') == 'app_token')
        self.assertEqual(mint['if'], "${{ vars.RELEASE_APP_CLIENT_ID != '' }}")
        for outcome in ('skipped', 'failure', ''):
            with self.subTest(outcome=outcome):
                message = self.explain(outcome)
                self.assertIn('This spent GITHUB_TOKEN, as vars.RELEASE_APP_CLIENT_ID is unset', message)
                self.assertIn('docs/source/contributing/releasing.rst', message)
                self.assertNotIn("the release App's token", message)

    def test_a_refused_release_with_the_apps_token_names_its_permissions(self) -> None:
        """#425: the App's token was spent, so its permissions or its installation refused the release."""
        message = self.explain('success')
        self.assertIn("This spent the release App's token", message)
        self.assertIn('Contents and Workflows read and write and is installed on this repository', message)
        self.assertNotIn('GITHUB_TOKEN', message)

    def test_a_refused_release_on_a_dispatch_or_a_workflow_run_names_the_tag_ruleset(self) -> None:
        """#614, #620: on a dispatch or a ``workflow_run`` the release creates the tag, which the release tags ruleset
        leaves to its bypass actors."""
        ruleset = ('A dispatch or a workflow_run creates a missing v1.0.0 tag too, so a refusal citing repository '
                   'rules is the release tags ruleset, which needs the release App as a bypass actor.')
        for outcome in ('success', 'skipped'):
            for event in ('workflow_dispatch', 'workflow_run'):
                with self.subTest(outcome=outcome, event=event):
                    self.assertIn(ruleset, self.explain(outcome, event))
            with self.subTest(outcome=outcome, event='push'):
                self.assertNotIn('ruleset', self.explain(outcome))

    def test_the_install_test_checks_the_version_it_installed(self) -> None:
        """#384: ``conda-test`` fails a leg whose installed package is not the version being released."""
        # A conda whose activate does nothing, or fails, and a package found through PYTHONPATH.
        conda = self.root / 'bin' / 'conda'
        conda.write_text('#!/bin/sh\nexit "${CONDA_STATUS:-0}"\n', encoding='utf-8')
        conda.chmod(0o755)
        package = self.root / 'site' / 'dictdumper'
        package.mkdir(parents=True)
        (package / '__init__.py').write_text("__version__ = '1.0.0'\n", encoding='utf-8')
        env = {'PYTHONPATH': str(self.root / 'site'), 'RUNNER_TEMP': str(self.root)}
        result = self.run_step('conda-test', 'Test the conda package', DICTDUMPER_VERSION='1.0.0', **env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"dictdumper 1.0.0 from {package / '__init__.py'}", result.stdout)
        result = self.run_step('conda-test', 'Test the conda package', DICTDUMPER_VERSION='1.0.1', **env)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stderr, 'dictdumper 1.0.0 is installed, not 1.0.1\n')
        # An environment that does not activate fails the step before any Python is asked.
        result = self.run_step('conda-test', 'Test the conda package', DICTDUMPER_VERSION='1.0.0', CONDA_STATUS='3',
                               **env)
        self.assertEqual((result.returncode, result.stdout), (3, ''))

    def test_the_distributions_are_one_py3_wheel_and_the_sdist(self) -> None:
        """#639: the two files the release ships, checked before any upload; any other set fails the job."""
        names = [step.get('name') for step in jobs()['pypi']['steps']]
        self.assertEqual(names.index('Check the distributions'), names.index('Build Package') + 1)
        self.assertFalse([step for step in jobs()['pypi']['steps'][:names.index('Check the distributions')]
                          if PUBLISHING.search(text(step))])
        wheel, sdist = 'dictdumper-1.2.0-py3-none-any.whl', 'dictdumper-1.2.0.tar.gz'
        for files, passes in (((wheel, sdist), True), (('dictdumper-1.2.0-cp315-none-any.whl', sdist), False),
                              ((wheel, 'dictdumper-1.2.0-cp38-none-any.whl', sdist), False),
                              ((wheel, 'dictdumper-1.2.0-cp311-none-any.whl'), False),
                              (('dictdumper-1.2.0-py2.py3-none-any.whl', sdist), False),
                              ((wheel, sdist, 'dictdumper-1.2.0.zip'), False), ((wheel,), False), ((sdist,), False),
                              ((), False)):
            with self.subTest(files=files):
                dist = self.root / 'dist'
                shutil.rmtree(dist, ignore_errors=True)
                dist.mkdir()
                for name in files:
                    (dist / name).write_bytes(name.encode())
                result = self.run_step('pypi', 'Check the distributions')
                self.assertEqual(result.returncode, 0 if passes else 1, result.stdout + result.stderr)
                errors = re.findall(r'^::error title=([^:]+)::', result.stdout, re.MULTILINE)
                self.assertEqual(errors, [] if passes else ['Unexpected distributions'])
                if passes:
                    self.assertEqual(result.stdout.splitlines(), [f'dist/{wheel}', f'dist/{sdist}'])

    def test_each_script_step_names_a_command_its_script_takes(self) -> None:
        found = set()
        for job in jobs().values():
            for step in job.get('steps', []):
                match = re.fullmatch(r'python3? (?:\.\./\.\./)?util/(release_\w+)\.py ?(\w*)', str(step.get('run', '')))
                if match:
                    found.add(match.groups())
        self.assertEqual(found, {('release_tags', 'check'), ('release_tags', 'conda'), ('release_conda', 'leg'),
                                 ('release_conda', 'build'), ('release_conda', 'downloaded'), ('release_upload', ''),
                                 ('release_status', '')})
        for script, command in sorted(found):
            with self.subTest(script=script, command=command):
                result = subprocess.run([sys.executable, '-B', str(ROOT / 'util' / f'{script}.py'), '--help'],  # nosec
                                        capture_output=True, text=True, check=True, timeout=60)
                self.assertIn(command, result.stdout)


class TestOneBuild(unittest.TestCase):
    """#639: one ``py3-none-any`` wheel and the source distribution, built once on ``latest``."""

    def setUp(self) -> None:
        self.job = jobs()['pypi']
        self.steps = {step.get('name'): step for step in self.job['steps']}

    def test_it_builds_once_on_latest(self) -> None:
        self.assertNotIn('strategy', self.job)
        self.assertEqual(self.job['name'], 'PyPI distribution')
        (setup,) = [step for step in self.job['steps'] if str(step.get('uses', '')).startswith('actions/setup-python@')]
        self.assertEqual(setup['with'], {'python-version': '${{ needs.python-versions.outputs.latest }}'})
        self.assertNotIn('pypi', jobs()['python-versions']['outputs'])

    def test_it_builds_both_files_and_retags_neither(self) -> None:
        """``python -m build`` with no ``--sdist`` or ``--wheel`` builds both, and setuptools tags a pure wheel
        ``py3-none-any``; no step runs ``wheel``, and none in ``pypi`` removes a file."""
        self.assertEqual(self.steps['Install and Setup']['run'], 'python -m pip install -U pip build')
        self.assertEqual(self.steps['Build Package']['run'], 'python -m build')
        for job_id, job in jobs().items():
            for step in job.get('steps', []):
                with self.subTest(job=job_id, step=step.get('name') or step.get('uses')):
                    run = str(step.get('run', ''))
                    self.assertNotRegex(run, RETAG)
                    if job_id == 'pypi':
                        self.assertNotRegex(run, r'\brm\b')

    def test_it_hands_pypi_ktlo_the_wheel_it_uploaded(self) -> None:
        """Last, as the one artifact ``pypi-ktlo`` reads, named by attempt (#443), after every publish."""
        *_, upload = self.job['steps']
        self.assertEqual(upload['name'], 'Upload the wheel for the KTLO legs')
        self.assertTrue(_workflows.pinned(upload['uses'], 'actions/upload-artifact'), upload['uses'])
        self.assertEqual(upload['with'], {'name': 'pypi-wheel-${{ github.run_attempt }}', 'path': 'dist/*.whl',
                                          'if-no-files-found': 'error'})
        (download,) = [step for step in jobs()['pypi-ktlo']['steps']
                       if str(step.get('uses', '')).startswith('actions/download-artifact@')]
        self.assertEqual(download['with']['pattern'], 'pypi-wheel-*')


class TestReleaseNotes(unittest.TestCase):

    def test_every_type_label_has_its_category_and_none_keys_on_review(self) -> None:
        jobs()
        spec = _workflows.loads((ROOT / '.github' / 'release.yml').read_text(encoding='utf-8'))
        labels = [category['labels'] for category in spec['changelog']['categories']]
        self.assertTrue(all(len(entry) == 1 for entry in labels))
        order = [entry[0] for entry in labels]
        self.assertEqual(order[:2], ['breaking', 'release'])
        self.assertEqual(order[-2:], ['dependencies', '*'])
        self.assertEqual(set(order), {'breaking', 'release', 'feat', 'fix', 'refactor', 'ci', 'perf', 'docs', 'chore',
                                      'test', 'dependencies', '*'})
        self.assertNotIn('exclude', str(spec))
        create = next(step for step in jobs()['github']['steps'] if step.get('name') == 'Create Release')
        self.assertIs(create['with']['generate_release_notes'], True)


if __name__ == '__main__':
    unittest.main()
