"""#155: Lint runs the linters through the Makefile, and actionlint, which blocks.

* :class:`TestTheWorkflow`: Lint runs on pull requests, weekly and on dispatch, in
  one job named ``Lint``, the context the rulesets require, on ``latest``.
* :class:`TestTheLinters`: bandit, mypy, vermin and pylint are advisory, and
  pycodestyle blocks below them; each runs its Makefile target with ``RUN=``.
  pylint lints for the ``requires-python`` floor, pycodestyle and pylint read one
  line length, and Unit Tests runs no linter of its own.
* :class:`TestActionlint`: one release, pinned by version and checksum, verified
  before it runs: run with a stand-in ``curl`` and ``tar``, a download failing the
  checksum fails the step before it unpacks. It blocks, and no finding skips a
  step after it. Each ``-ignore`` hides one false positive, and only while a
  workflow triggers it.
* :class:`TestTheFindings`: what Lint found on the tree stays fixed. Every
  setup-python is the release the pinned workflows run, and each ``xml.sax``
  import, which bandit's B406 flags, carries a justified ``# nosec``.

"""

from __future__ import annotations

import ast
import hashlib
import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import tempfile
import tomllib
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import bash_argv
from tests.project.test_python_versions import live_outputs, resolve, setups

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
WORKFLOW = 'lint.yml'
JOB = 'lint'
#: The linter steps, in order, and the Makefile target each runs.
ADVISORY = {'bandit': 'bandit', 'mypy': 'mypy', 'vermin': 'vermin-ci', 'pylint': 'pylint'}
BLOCKING = {'pycodestyle': 'pycodestyle'}
#: The step that lints the workflows, which runs no Makefile target.
ACTIONLINT = 'actionlint'
#: Each ``-ignore`` pattern actionlint may pass, with a message it must hide and
#: messages it must not. A pattern is matched against the message alone.
IGNORES = {
    # rhysd/actionlint#657: GitHub documents ``concurrency.queue``, which
    # milestone.yml and project-status.yml set; the pinned actionlint does not
    # know the key.
    r'^unexpected key "queue" for "concurrency" section\.': (
        'unexpected key "queue" for "concurrency" section. expected one of '
        '"cancel-in-progress", "group"',
        (
            'unexpected key "queues" for "concurrency" section. expected one of '
            '"cancel-in-progress", "group"',
            'unexpected key "queue" for "job" section. expected one of "runs-on"',
            'unexpected key "group" for "concurrency" section',
        ),
    ),
    # GitHub documents ``status_changed`` for ``issues``, which project-status.yml
    # listens for (#157); the pinned actionlint does not know the type.
    r'^invalid activity type "status_changed" for "issues" Webhook event\.': (
        'invalid activity type "status_changed" for "issues" Webhook event. available types are '
        '"assigned", "closed"',
        (
            'invalid activity type "status_changed" for "pull_request" Webhook event. available types are '
            '"assigned"',
            'invalid activity type "status_change" for "issues" Webhook event. available types are "assigned"',
            'invalid activity type "opend" for "issues" Webhook event. available types are "assigned"',
        ),
    ),
}
#: The ``if:`` values under which a step still runs after an earlier step failed.
RUNS_AFTER_A_FAILURE = frozenset({'${{ !cancelled() }}', '${{ always() }}'})
#: The guard on the run report's steps, after actionlint: they skip a pull request alone (#193).
REPORTS = "${{ !cancelled() && github.event_name != 'pull_request' }}"
#: An ``-ignore`` argument in the actionlint step's script, quoted either way.
IGNORE = re.compile(r'''-ignore\s+(?P<quote>['"])(?P<pattern>.*?)(?P=quote)''')
#: Stand-ins for what the actionlint step runs, each logging its name and arguments
#: as a line of ``$CALLS``: ``curl`` writes :data:`DOWNLOAD` to its ``-o``, ``tar``
#: puts the ``actionlint`` beside it into its ``-C`` directory, and that one finds
#: nothing.
STAND_INS = {
    'curl': 'while [ $# -gt 1 ]; do [ "$1" != -o ] || out=$2; shift; done\nprintf %s "$DOWNLOAD" > "$out"\n',
    'tar': 'while [ $# -gt 1 ]; do [ "$1" != -C ] || dir=$2; shift; done\ncp "${0%/*}/actionlint" "$dir/actionlint"\n',
    'actionlint': '',
}
#: What the stand-in ``curl`` downloads.
DOWNLOAD = 'a stand-in for the actionlint release archive\n'
#: A ``NAME = value`` variable line of the Makefile.
VARIABLE = re.compile(r'(?m)^(?P<name>[A-Z_]+) = (?P<value>.*)$')
#: A ``# nosec`` naming its bandit tests, then the reason they do not apply in a
#: comment of its own: bandit reads every word up to the next ``#`` as a test.
NOSEC = re.compile(r'#\s*nosec: B\d{3}(?:, B\d{3})* # \S')


def checkout() -> None:
    """Skip the caller where :file:`.github/` is missing, as in the source distribution."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')


def lint() -> dict[str, Any]:
    checkout()
    return _workflows.load(WORKFLOW)


def named(name: str) -> dict[str, Any]:
    """The step ``name`` of Lint's ``lint`` job, which must be the only one so named."""
    found = [entry for entry in lint()['jobs'][JOB]['steps'] if entry.get('name') == name]
    if len(found) != 1:
        raise AssertionError(f'expected one {name!r} step in {WORKFLOW}:{JOB}, found {len(found)}')
    return found[0]


def makefile() -> str:
    """The Makefile's text; the caller skips where it is missing, as in the source distribution."""
    path = ROOT / 'Makefile'
    if not path.is_file():
        raise unittest.SkipTest('Makefile is not shipped in the source distribution')
    return path.read_text(encoding='utf-8')


def variables() -> dict[str, str]:
    """The Makefile's ``NAME = value`` variables."""
    return {match['name']: match['value'] for match in VARIABLE.finditer(makefile())}


def flag(flags: str, name: str) -> str:
    """The value of ``--name=value`` in ``flags``, which must hold it once."""
    found = re.findall(rf'(?:^|\s){re.escape(name)}=(\S+)', flags)
    if len(found) != 1:
        raise AssertionError(f'expected one {name}= in {flags!r}, found {found}')
    return found[0]


class TestTheWorkflow(unittest.TestCase):
    """When Lint runs, and on what."""

    def test_it_runs_on_pull_requests_weekly_and_on_dispatch(self) -> None:
        """No ``push``: the pull request already linted the commit."""
        on = lint()['on']
        self.assertEqual(set(on), {'pull_request', 'schedule', 'workflow_dispatch'})
        self.assertEqual(on['pull_request'], {'branches': ['main', 'develop']})
        (entry,) = on['schedule']
        self.assertRegex(entry['cron'], r'^\d+ \d+ \* \* [0-6]$')

    def test_only_a_pull_requests_runs_are_superseded(self) -> None:
        self.assertEqual(lint()['concurrency'], {
            'group': "lint-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}",
            'cancel-in-progress': "${{ github.event_name == 'pull_request' }}",
        })

    def test_one_job_reports_the_required_context(self) -> None:
        """The rulesets name ``Lint``, so a rename leaves the required check pending."""
        spec = lint()
        self.assertEqual(spec['name'], 'Lint')
        self.assertEqual(set(spec['jobs']), {JOB, 'discussion'})
        self.assertEqual(spec['jobs'][JOB]['name'], 'Lint')
        self.assertNotIn('if', spec['jobs'][JOB])

    def test_it_lints_on_latest(self) -> None:
        (step,) = setups(lint()['jobs'][JOB])
        self.assertEqual(resolve(WORKFLOW, JOB, step['with']['python-version']), live_outputs()['latest'])


class TestTheLinters(unittest.TestCase):
    """Each linter runs its Makefile target, advisory ones first."""

    def test_the_linters_run_advisory_first_then_blocking_then_actionlint(self) -> None:
        steps = [entry.get('name') for entry in lint()['jobs'][JOB]['steps']]
        start = steps.index(next(iter(ADVISORY)))
        self.assertEqual(steps[start:steps.index(ACTIONLINT) + 1], [*ADVISORY, *BLOCKING, ACTIONLINT])

    def test_only_the_advisory_steps_continue_on_error(self) -> None:
        lint()  # skips the test, not each subtest, without .github/
        for name in ADVISORY:
            with self.subTest(step=name):
                self.assertIs(named(name).get('continue-on-error'), True)
        for name in (*BLOCKING, ACTIONLINT):
            with self.subTest(step=name):
                self.assertNotIn('continue-on-error', named(name))

    def test_each_runs_its_makefile_target_and_exits_with_its_status(self) -> None:
        lint()  # skips the test, not each subtest, without .github/
        text = makefile()
        phony = text.partition('.PHONY:')[2].splitlines()[0].split()
        for name, target in {**ADVISORY, **BLOCKING}.items():
            with self.subTest(step=name):
                lines = named(name)['run'].splitlines()
                index = lines.index(f'make {target} RUN= 2>&1 | tee {name}.log')
                self.assertEqual(lines[index + 1], 'status=${PIPESTATUS[0]}')
                self.assertEqual([line for line in lines if line.strip()][-1], 'exit "$status"')
                self.assertIn(target, phony)
                recipe = re.search(rf'(?m)^{re.escape(target)}:\n\t(.*)$', text)
                self.assertIsNotNone(recipe, f'the Makefile has no {target} target')
                self.assertTrue(recipe[1].startswith('$(RUN) '), recipe[1])  # type: ignore[index]

    def test_the_install_step_installs_every_linter(self) -> None:
        run = named('Install package and lint tools')['run']
        self.assertIn('python -m pip install -e .\n', run)
        installed = re.search(r'(?m)^python -m pip install -U (.*)$', run)
        self.assertIsNotNone(installed)
        self.assertEqual(installed[1].split(), sorted({*ADVISORY, *BLOCKING}))  # type: ignore[index]

    def test_pylint_lints_for_the_requires_python_floor(self) -> None:
        """pylint otherwise assumes the Python it runs on, which skips W1514 from 3.15."""
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        floor = re.fullmatch(r'>=(\d+\.\d+)', project['requires-python'])
        self.assertIsNotNone(floor, project['requires-python'])
        self.assertEqual(flag(variables()['PYLINT_FLAGS'], '--py-version'), floor[1])  # type: ignore[index]

    def test_pycodestyle_and_pylint_read_one_line_length(self) -> None:
        found = variables()
        self.assertEqual(flag(found['PYCODESTYLE_FLAGS'], '--max-line-length'), '120')
        self.assertEqual(flag(found['PYLINT_FLAGS'], '--max-line-length'), '120')

    def test_unit_tests_runs_no_linter(self) -> None:
        checkout()
        for job_id, job in _workflows.load('unit-tests.yml')['jobs'].items():
            for entry in job.get('steps') or []:
                with self.subTest(job=job_id, step=entry.get('name')):
                    for tool in (*ADVISORY, *BLOCKING, ACTIONLINT):
                        self.assertNotRegex(str(entry.get('run', '')), rf'\b{tool}\b')


class TestActionlint(unittest.TestCase):
    """actionlint runs a verified release, blocks, and ignores only known false positives."""

    def test_the_version_and_checksum_are_pinned(self) -> None:
        env = named(ACTIONLINT)['env']
        self.assertRegex(str(env['ACTIONLINT_VERSION']), r'^\d+\.\d+\.\d+$')
        self.assertRegex(str(env['ACTIONLINT_SHA256']), r'^[0-9a-f]{64}$')

    def test_it_downloads_verifies_unpacks_then_runs(self) -> None:
        script = named(ACTIONLINT)['run']
        order = [
            ('download', r'curl\b.*releases/download/v\$\{ACTIONLINT_VERSION\}/'),
            ('verify', r'\$ACTIONLINT_SHA256\b.*\|\s*sha256sum -c -'),
            ('unpack', r'tar -xzf\b'),
            ('run', r'"\$RUNNER_TEMP/actionlint" -oneline\b'),
        ]
        positions = []
        for what, pattern in order:
            match = re.search(pattern, script, re.S)
            self.assertIsNotNone(match, f'the step does not {what}: {pattern!r}')
            positions.append(match.start())  # type: ignore[union-attr]
        self.assertEqual(positions, sorted(positions), 'download, verify, unpack and run are out of order')
        # sha256sum ends its pipe, so its status is the line's, and nothing may discard it.
        self.assertNotRegex(script, r'sha256sum -c -(?:[^\n]*\\\n)*[^\n]*\|\|')

    @unittest.skipIf(shutil.which('bash') is None or shutil.which('sha256sum') is None or os.name == 'nt',
                     'needs bash, sha256sum and a POSIX shell')
    def test_a_download_failing_its_checksum_fails_the_step_before_it_unpacks(self) -> None:
        """The step under ``bash -e``, as a step with no ``shell:`` runs, with :data:`STAND_INS` on ``PATH``.

        Given the stand-in download's own checksum, the step runs through; given the pinned one, it stops.
        """
        step = named(ACTIONLINT)
        self.assertNotIn('shell', step)
        tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-155-')))
        (tmp / 'bin').mkdir()
        for name, body in STAND_INS.items():
            (tmp / 'bin' / name).write_text(f'#!/bin/sh\nprintf \'{name} %s\\n\' "$*" >> "$CALLS"\n{body}',
                                            encoding='utf-8')
            (tmp / 'bin' / name).chmod(0o755)
        (tmp / 'runner').mkdir()
        sha256sum = os.path.dirname(shutil.which('sha256sum') or '')
        env = {'PATH': f'{tmp / "bin"}:{sha256sum}:/usr/bin:/bin', 'LC_ALL': 'C', 'RUNNER_TEMP': str(tmp / 'runner'),
               'GITHUB_STEP_SUMMARY': str(tmp / 'summary.md'), 'CALLS': str(tmp / 'calls'), 'DOWNLOAD': DOWNLOAD,
               **{name: str(value) for name, value in step['env'].items()}}
        own = hashlib.sha256(DOWNLOAD.encode('utf-8')).hexdigest()
        self.assertNotEqual(own, env['ACTIONLINT_SHA256'])
        for checksum, status, ran in ((own, 0, ['curl', 'tar', 'actionlint', 'actionlint']),
                                      (env['ACTIONLINT_SHA256'], 1, ['curl'])):
            with self.subTest(checksum=checksum):
                (tmp / 'calls').write_text('', encoding='utf-8')
                argv = bash_argv('-e', '-c', step['run'], executable=str(shutil.which('bash')))
                done = subprocess.run(argv, cwd=tmp, env={**env, 'ACTIONLINT_SHA256': checksum},  # nosec: B603
                                      capture_output=True, text=True, check=False, timeout=60)
                self.assertEqual(done.returncode, status, done.stdout + done.stderr)
                calls = (tmp / 'calls').read_text(encoding='utf-8').splitlines()
                self.assertEqual([call.split()[0] for call in calls], ran)

    def test_it_bounds_its_time(self) -> None:
        minutes = named(ACTIONLINT).get('timeout-minutes')
        self.assertIsInstance(minutes, int)
        self.assertLess(minutes, lint()['jobs'][JOB]['timeout-minutes'])

    def test_it_exits_with_actionlints_status(self) -> None:
        script = named(ACTIONLINT)['run']
        # The command with its continuation lines, up to the end of its last line.
        run = re.search(r'"\$RUNNER_TEMP/actionlint" -oneline\b(?:[^\n]*\\\n)*[^\n]*\n', script)
        self.assertIsNotNone(run, 'the step does not run actionlint')
        self.assertNotRegex(run[0], r'\|\|')  # type: ignore[index]
        after = script[run.end():].splitlines()  # type: ignore[union-attr]
        self.assertEqual(after[0].strip(), 'status=${PIPESTATUS[0]}')
        self.assertEqual([line for line in after if line.strip()][-1].strip(), 'exit "$status"')

    def test_it_runs_after_a_failed_setup_and_a_finding_skips_nothing(self) -> None:
        self.assertIn(named(ACTIONLINT).get('if'), RUNS_AFTER_A_FAILURE)
        steps = lint()['jobs'][JOB]['steps']
        index = next(i for i, entry in enumerate(steps) if entry.get('name') == ACTIONLINT)
        skipped = [entry.get('name') or entry.get('uses') for entry in steps[index + 1:]
                   if entry.get('if') not in RUNS_AFTER_A_FAILURE | {REPORTS}]
        self.assertEqual(skipped, [], 'a finding would skip these steps; move actionlint below them')

    def test_every_ignore_is_a_known_one(self) -> None:
        patterns = [match['pattern'] for match in IGNORE.finditer(named(ACTIONLINT)['run'])]
        self.assertEqual(sorted(patterns), sorted(IGNORES))

    def test_each_ignore_hides_only_its_message(self) -> None:
        for pattern, (hidden, shown) in IGNORES.items():
            with self.subTest(pattern=pattern):
                self.assertRegex(hidden, pattern)
                for message in shown:
                    self.assertNotRegex(message, pattern)

    def test_a_workflow_still_sets_concurrency_queue(self) -> None:
        checkout()
        users = []
        for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
            spec = _workflows.load(path)
            blocks = [spec.get('concurrency'), *((job or {}).get('concurrency') for job in spec['jobs'].values())]
            if any(isinstance(block, dict) and 'queue' in block for block in blocks):
                users.append(path.name)
        self.assertTrue(users, 'no workflow sets concurrency.queue; drop its -ignore pattern from Lint')

    def test_a_workflow_still_listens_for_status_changed(self) -> None:
        checkout()
        users = []
        for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
            on = _workflows.load(path)['on']
            issues = on.get('issues') if isinstance(on, dict) else None
            types = issues.get('types') if isinstance(issues, dict) else None
            if 'status_changed' in ([types] if isinstance(types, str) else types or []):
                users.append(path.name)
        self.assertTrue(users, 'no workflow listens for issues status_changed; drop its -ignore pattern from Lint')


class TestTheFindings(unittest.TestCase):
    """What Lint found on the tree stays fixed."""

    def test_every_setup_python_is_one_pinned_release(self) -> None:
        """actionlint fails a setup-python too old to run, and one release lets a bump move every pin."""
        checkout()
        found: dict[str, set[str]] = {}
        for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
            for job in _workflows.load(path)['jobs'].values():
                for step in setups(job):
                    found.setdefault(path.name, set()).add(step['uses'])
        self.assertIn(WORKFLOW, found)
        pins = {(match['sha'], match['version']) for path in found
                for match in _workflows.PINNED.finditer((_workflows.WORKFLOWS / path).read_text(encoding='utf-8'))
                if match['action'] == 'actions/setup-python'}
        self.assertEqual(len(pins), 1, pins)
        ((sha, _),) = pins
        for name, uses in found.items():
            with self.subTest(workflow=name):
                self.assertEqual(uses, {f'actions/setup-python@{sha}'})

    def test_each_xml_sax_import_carries_a_justified_nosec(self) -> None:
        """bandit's B406 flags any ``xml.sax`` import, parser or not, so each says why it is safe."""
        for path in sorted((ROOT / 'dictdumper').rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            lines = text.splitlines()
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or '']
                else:
                    continue
                if any(name == 'xml.sax' or name.startswith('xml.sax.') for name in names):
                    with self.subTest(file=path.relative_to(ROOT).as_posix(), line=node.lineno):
                        self.assertRegex(lines[node.lineno - 1], r'#\s*nosec: B406 # \S')

    def test_every_nosec_names_its_test_and_a_reason(self) -> None:
        for path in sorted((ROOT / 'dictdumper').rglob('*.py')):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
                if re.search(r'#\s*nosec\b', line):
                    with self.subTest(file=path.relative_to(ROOT).as_posix(), line=number):
                        self.assertRegex(line, NOSEC)


if __name__ == '__main__':
    unittest.main()
