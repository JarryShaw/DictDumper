# -*- coding: utf-8 -*-
"""#162: :file:`util/check_suite_report.py`, and :file:`.github/workflows/ci-reports.yml` that runs it.

* :class:`TestTheAssessment` covers :func:`assess`, :func:`tested`,
  :func:`thread`, :func:`code` and :func:`render` on hand-made jobs.
* :class:`TestTheScript` runs the script as the ``Write the run report`` step
  runs it, against a stand-in ``gh`` on ``PATH`` answering the check-suite query
  from a scratch state file. Nothing reaches GitHub.
* :class:`TestTheRelay` pins :file:`ci-reports.yml`: the workflows it relays,
  the default branch's scripts alone checked out, and the legs each workflow's
  pattern names.

"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import subprocess  # nosec: B404
import sys
import tempfile
import textwrap
import unittest
from typing import TYPE_CHECKING

from tests._workflows import ROOT, WORKFLOWS, load, pinned

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any, Optional

SCRIPT = ROOT / 'util' / 'check_suite_report.py'
RELAY = 'ci-reports.yml'
SHA = 'ab' * 20
RUN_URL = 'https://github.com/JarryShaw/DictDumper/actions/runs/99'
WARNING = '::warning title=CI report not written::'


def load_script() -> 'ModuleType':
    spec = importlib.util.spec_from_file_location('check_suite_report', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


csr = load_script()


def job(name: 'str', conclusion: 'str' = 'SUCCESS', *notes: 'tuple[str, str]') -> 'dict[str, Any]':
    """A check run as :data:`SUITE_QUERY` answers it, with ``(level, title)`` annotations."""
    return {'name': name, 'conclusion': conclusion,
            'annotations': {'nodes': [{'annotationLevel': level, 'title': title, 'message': ''}
                                      for level, title in notes]}}


RETRY = 'Retrying (Retry(total=4, connect=None)) after connection broken by NewConnectionError'


class TestTheAssessment(unittest.TestCase):
    """The status, and what the report lists, from the run's jobs."""

    def test_the_conclusion_sets_the_starting_status(self) -> None:
        for conclusion, status in (('success', 'success'), ('failure', 'failure'), ('timed_out', 'failure'),
                                   ('startup_failure', 'failure'), ('cancelled', 'cancelled'),
                                   ('stale', 'cancelled'), ('skipped', 'skipped'), ('neutral', 'skipped'),
                                   ('', 'failure')):
            with self.subTest(conclusion=conclusion):
                self.assertEqual(csr.assess(None, conclusion, 'push').status, status)
                self.assertEqual(csr.assess([], conclusion, 'scheduled').status, status)

    def test_a_job_that_did_not_pass_is_named_and_a_green_run_warns(self) -> None:
        nodes = [job('Python 3.11'), job('Docs build', 'FAILURE'), job('Lint', 'SKIPPED'), job('X', None)]
        found = csr.assess(nodes, 'success', 'push')
        self.assertEqual(found.status, 'warning')
        self.assertEqual(found.failed, ['`Docs build` (failure)', '`X` (unknown)'])

    def test_on_a_push_a_passing_jobs_annotations_count_for_nothing(self) -> None:
        nodes = [job('Python 3.11', 'SUCCESS', ('WARNING', 'deprecated'))]
        found = csr.assess(nodes, 'success', 'push')
        self.assertEqual((found.status, found.warned, found.dropped), ('success', [], True))
        # Unless the run failed, when they help explain it.
        found = csr.assess(nodes, 'failure', 'push')
        self.assertEqual((found.status, found.warned), ('failure', ['`Python 3.11`: `deprecated`']))

    def test_on_a_schedule_they_count(self) -> None:
        nodes = [job('Compat Python 3.15', 'SUCCESS', ('WARNING', 'a'), ('NOTICE', 'b'), ('FAILURE', 'c'),
                     ('WARNING', 'a'))]
        found = csr.assess(nodes, 'success', 'scheduled')
        self.assertEqual((found.status, found.warned, found.dropped),
                         ('warning', ['`Compat Python 3.15`: `a`; `c`'], False))

    def test_pips_retries_are_noise(self) -> None:
        nodes = [job('Python 3.12', 'SUCCESS', ('WARNING', RETRY))]
        found = csr.assess(nodes, 'success', 'scheduled')
        self.assertEqual((found.status, found.warned, found.dropped), ('success', [], True))
        self.assertTrue(csr.ignored({'title': '', 'message': RETRY}))
        self.assertFalse(csr.ignored({'title': 'Retrying', 'message': None}))

    def test_at_most_five_notes_a_job(self) -> None:
        nodes = [job('Python 3.13', 'SUCCESS', *(('WARNING', str(index)) for index in range(8)))]
        [line] = csr.assess(nodes, 'success', 'scheduled').warned
        self.assertEqual(line, '`Python 3.13`: `0`; `1`; `2`; `3`; `4`')

    def test_code_is_one_inert_line(self) -> None:
        self.assertEqual(csr.code('a `b`\n  c @someone'), "`a 'b' c @someone`")
        self.assertEqual(csr.code('x' * 300), f'`{"x" * 197}...`')

    def test_a_run_whose_legs_all_skipped_tested_nothing(self) -> None:
        legs = csr.WORKFLOWS['Unit Tests'].legs
        ran = [job('Classify changed files'), job('Project tests'), job('Required checks passed')]
        self.assertFalse(csr.tested(ran + [job('Python 3.11', 'SKIPPED'), job('Coverage', 'SKIPPED')], legs))
        self.assertTrue(csr.tested(ran + [job('Python 3.11'), job('Coverage', 'SKIPPED')], legs))
        self.assertTrue(csr.tested(ran + [job('Coverage', 'FAILURE')], legs))
        self.assertTrue(csr.tested(None, legs))

    def test_each_branch_and_mode_has_its_thread(self) -> None:
        self.assertEqual(csr.thread('unit-tests', 'main', 'push'), 'unit-tests: main push runs')
        self.assertEqual(csr.thread('python-compatibility', 'develop', 'scheduled'),
                         'python-compatibility: develop scheduled runs')
        self.assertEqual(csr.thread('unit-tests', 'a b`c', 'push'), 'unit-tests: a-b-c push runs')
        self.assertEqual(csr.thread('unit-tests', '', 'push'), 'unit-tests: unknown push runs')

    def test_the_report(self) -> None:
        found = csr.assess([job('Python 3.11', 'FAILURE')], 'failure', 'push')
        self.assertEqual(csr.render('Unit Tests', 'push', 'failure', SHA, RUN_URL, found, [], False),
                         f'### Unit Tests push run\n\n[Unit Tests run]({RUN_URL}) for `{SHA[:9]}` concluded '
                         '`failure`.\n\n**Did not pass:**\n\n- `Python 3.11` (failure)')
        found = csr.assess([job('Python 3.11', 'FAILURE')], 'success', 'scheduled')
        self.assertIn('**Failed without failing the run:**', csr.render('Unit Tests', 'scheduled', 'success', SHA,
                                                                        RUN_URL, found, [], False))
        clean = csr.assess([], 'success', 'scheduled')
        cases = (
            (('not a url', 'not a sha', clean, [], False), 'The Unit Tests run concluded `success`.\n\n'
                                                           'Every job passed, with no warning.'),
            ((RUN_URL, SHA, clean, None, False), "The run's jobs could not be read, so none is named here."),
            ((RUN_URL, SHA, clean, [], True), 'Only the first 100 jobs were read.'),
            ((RUN_URL, SHA, clean._replace(dropped=True), [], False), 'with no warning that counts.'),
        )
        for (url, sha, assessment, nodes, more), tail in cases:
            with self.subTest(tail=tail):
                text = csr.render('Unit Tests', 'scheduled', 'success', sha, url, assessment, nodes, more)
                self.assertTrue(text.startswith('### Unit Tests scheduled run\n\n'), text)
                self.assertTrue(text.endswith(tail), text)


#: The stand-in ``gh``: ``gh api graphql -f query=... -f id=...`` only, answered
#: from ``$FAKE_GH_STATE``; the id it was asked for goes to ``$FAKE_GH_LOG``.
FAKE_GH = textwrap.dedent('''\
    import json, os, sys

    argv = sys.argv[1:]
    if argv[:3] != ['api', 'graphql', '-f'] or not argv[3].startswith('query=') or argv[4] != '-f':
        sys.exit('unexpected arguments: %r' % (argv,))
    with open(os.environ['FAKE_GH_LOG'], 'a', encoding='utf-8') as file:
        file.write(argv[5] + '\\n')
    with open(os.environ['FAKE_GH_STATE'], encoding='utf-8') as file:
        state = json.load(file)
    if state.get('fail'):
        print('gh: ' + state['fail'], file=sys.stderr)
        sys.exit(1)
    print(json.dumps({'data': {'node': {'checkRuns': {'pageInfo': {'hasNextPage': state.get('more', False)},
                                                      'nodes': state['nodes']}}}}))
''')


class TestTheScript(unittest.TestCase):
    """``python3 util/check_suite_report.py --report FILE``, as the step runs it."""

    def setUp(self) -> None:
        if os.name == 'nt':  # pragma: no cover
            self.skipTest('the stand-in gh is a POSIX script')
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-162-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        bin_dir = self.tmp / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'gh.py').write_text(FAKE_GH, encoding='utf-8')
        launcher = bin_dir / 'gh'
        launcher.write_text(f'#!/bin/sh\nexec \'{sys.executable}\' "$(dirname "$0")/gh.py" "$@"\n', encoding='utf-8')
        launcher.chmod(0o755)
        self.state, self.log = self.tmp / 'state.json', self.tmp / 'gh.log'
        self.output, self.report = self.tmp / 'output', self.tmp / 'report' / 'run-report.md'
        self.base = {key: value for key, value in os.environ.items() if not key.startswith(('GITHUB_', 'GH_'))}
        self.base.update(PATH=f'{bin_dir}{os.pathsep}{self.base.get("PATH", "")}', FAKE_GH_STATE=str(self.state),
                         FAKE_GH_LOG=str(self.log), GITHUB_OUTPUT=str(self.output), GH_TOKEN='token',
                         GITHUB_REPOSITORY='JarryShaw/DictDumper', WORKFLOW='Unit Tests', SUITE='CS_1',
                         RUN_URL=RUN_URL, RUN_EVENT='push', RUN_CONCLUSION='success', HEAD_SHA=SHA,
                         HEAD_BRANCH='main', PYTHONIOENCODING='utf-8')

    def run_script(self, nodes: 'Optional[list[dict[str, Any]]]' = None, fail: 'str' = '',
                   **env: 'str') -> 'tuple[subprocess.CompletedProcess[str], dict[str, str], Optional[str]]':
        """The run, its step outputs, and the report it wrote, if any."""
        self.state.write_text(json.dumps({'nodes': nodes or [], 'fail': fail}), encoding='utf-8')
        for path in (self.output, self.report, self.log):
            path.unlink(missing_ok=True)
        result = subprocess.run([sys.executable, str(SCRIPT), '--report', str(self.report)],  # nosec: B603
                                cwd=self.tmp, env=dict(self.base, **env), capture_output=True, text=True,
                                check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        outputs = dict(line.split('=', 1) for line in self.output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(sorted(outputs), ['mode', 'post', 'status', 'title'])
        report = self.report.read_text(encoding='utf-8') if self.report.exists() else None
        return result, outputs, report

    def test_a_push_run_names_its_thread_and_status(self) -> None:
        nodes = [job('Python 3.11'), job('Coverage'), job('Docs build', 'FAILURE')]
        result, outputs, report = self.run_script(nodes, RUN_CONCLUSION='failure')
        self.assertEqual(outputs, {'post': 'true', 'title': 'unit-tests: main push runs', 'mode': 'push',
                                   'status': 'failure'})
        self.assertEqual(self.log.read_text(encoding='utf-8'), 'id=CS_1\n')
        self.assertIn('- `Docs build` (failure)', report)
        self.assertNotIn('::warning', result.stdout)

    def test_a_scheduled_run(self) -> None:
        _, outputs, report = self.run_script([job('Compat Python 3.15', 'SUCCESS', ('WARNING', 'w'))],
                                             WORKFLOW='Python Compatibility', RUN_EVENT='schedule')
        self.assertEqual(outputs, {'post': 'true', 'title': 'python-compatibility: main scheduled runs',
                                   'mode': 'scheduled', 'status': 'warning'})
        self.assertTrue(report.startswith('### Python Compatibility scheduled run\n'), report)

    def test_a_run_that_tested_nothing_posts_nothing(self) -> None:
        nodes = [job('Classify changed files'), job('Python 3.11', 'SKIPPED'), job('Coverage', 'SKIPPED')]
        result, outputs, report = self.run_script(nodes)
        self.assertEqual((outputs['post'], report), ('false', None))
        self.assertIn('nothing is posted', result.stdout)
        # Unless it failed.
        _, outputs, report = self.run_script(nodes + [job('Docs build', 'FAILURE')], RUN_CONCLUSION='failure')
        self.assertEqual(outputs['post'], 'true')
        self.assertIsNotNone(report)

    def test_a_pull_request_or_unknown_workflow_posts_nothing(self) -> None:
        result, outputs, report = self.run_script(RUN_EVENT='pull_request')
        self.assertEqual((outputs['post'], report, self.log.exists()), ('false', None, False))
        self.assertNotIn('::warning', result.stdout)
        result, outputs, report = self.run_script(WORKFLOW='Create Release')
        self.assertEqual((outputs['post'], report), ('false', None))
        self.assertIn(WARNING, result.stdout)

    def test_jobs_it_cannot_read_still_report_the_conclusion(self) -> None:
        result, outputs, report = self.run_script(fail='HTTP 403', RUN_CONCLUSION='failure')
        self.assertEqual((outputs['post'], outputs['status']), ('true', 'failure'))
        self.assertEqual(sum(line.startswith(WARNING) for line in result.stdout.splitlines()), 1)
        self.assertIn('HTTP 403', result.stdout)
        self.assertIn("The run's jobs could not be read", report)

    def test_a_fault_in_the_script_posts_the_conclusion_alone(self) -> None:
        nodes = [{'name': 'Python 3.11', 'conclusion': 'SUCCESS', 'annotations': 'not a connection'}]
        result, outputs, report = self.run_script(nodes)
        self.assertEqual(outputs['post'], 'true')
        self.assertIn(f'{WARNING}AttributeError: ', result.stdout)
        self.assertEqual(report, '### Unit Tests run, which concluded `success`\n')


class TestTheRelay(unittest.TestCase):
    """:file:`.github/workflows/ci-reports.yml`."""

    def setUp(self) -> None:
        if not WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.spec = load(RELAY)
        self.job = self.spec['jobs']['discussion']

    def test_it_relays_each_reported_workflow_by_its_name(self) -> None:
        relayed = self.spec['on']['workflow_run']
        self.assertEqual(relayed['types'], ['completed'])
        self.assertEqual(sorted(relayed['workflows']), sorted(csr.WORKFLOWS))
        for name, workflow in csr.WORKFLOWS.items():
            with self.subTest(workflow=name):
                self.assertEqual(load(f'{workflow.stem}.yml')['name'], name)

    def test_only_push_and_scheduled_runs_post(self) -> None:
        self.assertEqual(self.job['if'], "${{ github.event.workflow_run.event == 'push' || "
                                         "github.event.workflow_run.event == 'schedule' }}")
        self.assertEqual(set(self.spec['on']), {'workflow_run'})

    def test_each_relayed_run_has_its_own_group(self) -> None:
        self.assertEqual(self.spec['concurrency'], {'group': 'ci-reports-${{ github.event.workflow_run.id }}',
                                                    'cancel-in-progress': False})

    def test_it_checks_out_the_default_branchs_scripts_alone(self) -> None:
        uses = [step for step in self.job['steps'] if 'uses' in step]
        self.assertEqual(len(uses), 1)
        self.assertTrue(pinned(uses[0]['uses'], 'actions/checkout'))
        self.assertEqual(uses[0]['with'], {
            'sparse-checkout': 'util/_actions.py\nutil/check_suite_report.py\nutil/discussion_report.py\n',
            'sparse-checkout-cone-mode': False, 'persist-credentials': False})
        self.assertNotIn('head_sha }}', json.dumps(uses[0]))

    def test_the_report_step_hands_the_script_every_field_it_reads(self) -> None:
        [report] = [step for step in self.job['steps'] if step.get('id') == 'report']
        self.assertIs(report['continue-on-error'], True)
        source = SCRIPT.read_text(encoding='utf-8')
        read = set(re.findall(r"env\.get\('([A-Z_]+)'", source)) | {'GH_TOKEN'}
        self.assertEqual(set(report['env']), read)
        for key, field in (('WORKFLOW', 'name'), ('SUITE', 'check_suite_node_id'), ('RUN_URL', 'html_url'),
                           ('RUN_EVENT', 'event'), ('RUN_CONCLUSION', 'conclusion'), ('HEAD_SHA', 'head_sha'),
                           ('HEAD_BRANCH', 'head_branch')):
            with self.subTest(env=key):
                self.assertEqual(report['env'][key], f'${{{{ github.event.workflow_run.{field} }}}}')

    def test_each_pattern_names_the_legs(self) -> None:
        """Unit Tests' legs are the jobs ``changes``' ``code`` gates; Compatibility's are its ``Compat`` legs."""
        expected = {'Unit Tests': {'test', 'coverage'}, 'Python Compatibility': {'compatibility'}}
        for name, workflow in csr.WORKFLOWS.items():
            jobs = load(f'{workflow.stem}.yml')['jobs']
            named = {job_id for job_id, spec in jobs.items()
                     if workflow.legs.match(re.sub(r'\$\{\{[^}]*\}\}', '3.15', str(spec.get('name', job_id))))}
            with self.subTest(workflow=name):
                self.assertEqual(named, expected[name])
        gated = {job_id for job_id, spec in load('unit-tests.yml')['jobs'].items()
                 if 'needs.changes.outputs.code' in str(spec.get('if', ''))}
        self.assertEqual(gated, expected['Unit Tests'])


if __name__ == '__main__':
    unittest.main()
