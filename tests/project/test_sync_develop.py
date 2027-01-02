"""#158: Sync Develop merges ``main`` into ``develop`` while ``develop`` lags.

:file:`.github/workflows/sync-develop.yml` runs :file:`util/sync_develop.py` on every
push to ``main`` and on dispatch. ``check`` compares the branches with a read-only
token; ``merge`` merges ``main`` into a checkout of ``develop`` and pushes it through
the maintenance deploy key, with no pull request. Only a merge that conflicts reaches
``pr``, in ``release-app``: it force-updates ``sync/main`` to ``main``'s head, unless
``sync/main`` already holds it, as a resolution pushed there does until ``main``
moves, and opens the pull request from it into ``develop`` with the release App's
token, or updates the open one. The head is that mirror rather than ``main`` so that
"Update branch", which merges the base into the head, never writes to ``main``.

* :class:`TestTheWorkflow` pins the triggers, the permissions, the bounds, the
  credential each job spends and the guards on ``merge`` and ``pr``.
* :class:`TestTheReleaseAppSteps` pins the environment, the key check, the mint step
  and its scopes of each job minting the release App's token in ``release-app``, which
  :data:`APP_READERS` lists, and runs the key check's shell under :program:`bash`.
* :class:`TestTheMerge` runs ``--merge`` against scratch repositories: a clean
  merge pushed, a level ``develop`` left alone, a conflict aborted and handed to
  ``pr``, a push refused while ``develop`` moved merged afresh once, and the
  refusals that fail the job.
* :class:`TestTheScript` runs the other modes against a stand-in for :program:`gh`:
  a missing ``develop``, a level one, one behind, the mirror created, moved, kept
  while it holds ``main``'s head or left alone, ``stable`` moved where the mirror is
  kept, an open pull request it updates rather than duplicating, one from ``main``
  itself it closes, a failed read or write, and the body on either branch's template,
  its changelog box answered where it has one.

:func:`evaluate_condition` reads the ``if:`` forms these workflows use.

"""

from __future__ import annotations

import importlib.util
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

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType
    from typing import Any

ROOT = _workflows.ROOT
WORKFLOW = 'sync-develop.yml'
REPO = 'o/r'
SHA = 'a' * 40
#: A resolution pushed to the mirror: a merge of ``develop`` into ``main``'s head.
RESOLVED = 'b' * 40
PROPOSE = 'Mirror main to sync/main and open or update its pull request into develop'
#: The mirror, and the ref path its writes name.
MIRROR = 'sync/main'
MIRROR_REF = f'repos/{REPO}/git/refs/heads/{MIRROR}'
#: The steps of ``merge``, in order; ``None`` is the checkout of ``main``'s script.
KEY_STEP, DEVELOP_STEP = 'Load maintenance deploy key', 'Check out develop'
CONFIGURE, MERGE = 'Configure git for the deploy key', 'Merge main into develop and push it'
WARN = 'Say why no pull request opens'
#: ``Retry the checkout`` is the second attempt of the checkout before it (#466).
RETRY = 'Retry the checkout'
MERGE_STEPS = [KEY_STEP, None, RETRY, DEVELOP_STEP, CONFIGURE, MERGE, WARN]
DEPLOY_KEY = 'DICTDUMPER_ACTIONS_DEPLOY_KEY'
GIT = shutil.which('git')
BASH = shutil.which('bash')
#: git's automatic maintenance off in each repository :class:`TestTheMerge` builds, set in its
#: own config, and receive-pack's in the bare ``origin``, which takes the pushes (#192).
MAINTENANCE = {'maintenance.auto': 'false', 'maintenance.autoDetach': 'false', 'gc.auto': '0',
               'gc.autoDetach': 'false'}
BARE = {**MAINTENANCE, 'receive.autogc': 'false'}

#: The jobs minting the release App's token in ``release-app``: what each warns
#: there is none of without the key, and the scopes, each ``write``, its token holds.
APP_READERS = {('cron-issue-pr-kinds.yml', 'pr'): ('pull request', ('contents', 'pull-requests')),
               ('cron-python-versions.yml', 'pr'): ('pull request', ('contents', 'pull-requests')),
               ('stable-branch.yml', 'mirror'): ('stable mirror', ('contents', 'workflows')),
               ('sync-develop.yml', 'pr'): ('pull request', ('contents', 'pull-requests', 'workflows'))}
CHECK_STEP = "Check for the release App's key"
CHECK_ENV = {'KEY_SET': "${{ secrets.RELEASE_APP_PRIVATE_KEY != '' }}"}
GATED = "${{ steps.key.outputs.set == 'true' }}"
#: The ``if:`` of a gated checkout's second attempt, which also waits on the first (#466).
RETRY_GATED = "${{ steps.key.outputs.set == 'true' && steps.checkout.outcome == 'failure' }}"
MINT_STEP = "Mint the release App's token"
MINT_ACTION = 'actions/create-github-app-token'
MINT_KEY = {'client-id': '${{ vars.RELEASE_APP_CLIENT_ID }}', 'private-key': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}'}


def load_script(name: str) -> ModuleType:
    """:file:`util/<name>.py`, which is a script and not a package."""
    spec = importlib.util.spec_from_file_location(name, ROOT / 'util' / f'{name}.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sync_develop = load_script('sync_develop')
stable_branch = load_script('stable_branch')

#: A token of an ``if:`` expression: a string literal, a number, a context path or keyword, or an operator.
TOKEN = re.compile(r"\s*(?:'(?P<string>(?:[^']|'')*)'|(?P<number>-?\d+(?:\.\d+)?)\b|"
                   r"(?P<word>[A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)*)|(?P<op>==|!=|&&|\|\||!|\(|\)))")


def evaluate_condition(condition: str, context: dict[str, Any]) -> bool:
    """Whether ``condition``, an ``if:`` value, holds in ``context``, as GitHub evaluates it.

    Only the forms these workflows use: literals, context paths, ``==``, ``!=``,
    ``!``, ``&&``, ``||`` and parentheses. A missing property is ``null``, strings
    compare without case, and other types compare as numbers. Anything else, a
    function call included, is :exc:`ValueError` rather than a guess.

    """
    text = condition.strip()
    if text.startswith('${{') and text.endswith('}}'):
        text = text[3:-2]
    tokens: list[tuple[str, Any]] = []
    pos: int = 0
    while text[pos:].strip():
        match = TOKEN.match(text, pos)
        if match is None:
            raise ValueError(f'cannot read {text[pos:]!r}')
        kind = match.lastgroup or ''
        value: Any = match[kind]
        if kind == 'string':
            value = value.replace("''", "'")
        elif kind == 'number':
            value = float(value)
        elif kind == 'word' and value in ('true', 'false', 'null'):
            kind, value = 'literal', {'true': True, 'false': False, 'null': None}[value]
        elif kind == 'word':
            if text[match.end():].lstrip().startswith('('):
                raise ValueError(f'{value}() is not supported')
            node: Any = context
            for part in value.split('.'):
                node = node.get(part) if isinstance(node, dict) else None
            kind, value = 'literal', node
        tokens.append(('op' if kind == 'op' else 'literal', value))
        pos = match.end()

    def number(value: Any) -> float:
        if value is None or value == '':
            return 0.0
        if isinstance(value, (bool, int, float)):
            return float(value)
        try:
            return float(value)
        except (TypeError, ValueError):
            return float('nan')

    def equal(left: Any, right: Any) -> bool:
        if isinstance(left, str) and isinstance(right, str):
            return left.casefold() == right.casefold()
        return number(left) == number(right)

    def truthy(value: Any) -> bool:
        return value not in (None, False, '') and not (isinstance(value, float) and (value == 0 or value != value))

    def parse(index: int, level: int = 0) -> tuple[Any, int]:
        """The value of the expression from ``tokens[index]``, binding ``||``, ``&&``, comparisons by ``level``."""
        if level == 3:
            if index >= len(tokens):
                raise ValueError(f'{condition!r} ends early')
            kind, value = tokens[index]
            if (kind, value) == ('op', '!'):
                value, index = parse(index + 1, 3)
                return not truthy(value), index
            if (kind, value) == ('op', '('):
                value, index = parse(index + 1)
                if tokens[index:index + 1] != [('op', ')')]:
                    raise ValueError('unbalanced parentheses')
                return value, index + 1
            if kind == 'op':
                raise ValueError(f'unexpected {value!r}')
            return value, index + 1
        left, index = parse(index, level + 1)
        ops = {0: ('||',), 1: ('&&',), 2: ('==', '!=')}[level]
        while index < len(tokens) and tokens[index][0] == 'op' and tokens[index][1] in ops:
            op = tokens[index][1]
            right, index = parse(index + 1, level + 1)
            if op == '||':
                left = left if truthy(left) else right
            elif op == '&&':
                left = right if truthy(left) else left
            else:
                left = equal(left, right) is (op == '==')
        return left, index

    value, end = parse(0)
    if end != len(tokens):
        raise ValueError(f'trailing tokens in {condition!r}')
    return truthy(value)


def done(returncode: int = 0, stdout: str = '', stderr: str = '') -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


def step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(entry for entry in job['steps'] if entry.get('name') == name)


def workflow(name: str) -> dict[str, Any]:
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load(name)


def pull_request_template() -> pathlib.Path:
    """The template ``pr`` fills in; the caller skips where it is missing, as in the source distribution."""
    if not sync_develop.TEMPLATE.is_file():
        raise unittest.SkipTest(f'{sync_develop.TEMPLATE.relative_to(ROOT).as_posix()} is not shipped in the '
                                'source distribution')
    return sync_develop.TEMPLATE


class TestTheEvaluator(unittest.TestCase):
    """:func:`evaluate_condition` reads the forms the workflows here use as GitHub does."""

    def test_the_forms_used_here(self) -> None:
        context = {'github': {'ref': 'refs/heads/main'}, 'vars': {'ID': ''},
                   'steps': {'k': {'outputs': {'set': 'true'}}}}
        for condition, expected in (("${{ github.ref == 'refs/heads/main' }}", True),
                                    ("${{ github.ref == 'REFS/HEADS/MAIN' }}", True),
                                    ("${{ github.ref != 'refs/heads/main' }}", False),
                                    ("${{ steps.k.outputs.set == 'true' && vars.ID == '' }}", True),
                                    ("${{ steps.k.outputs.set == 'true' && vars.ID != '' }}", False),
                                    ("${{ vars.ID != '' || github.ref == 'refs/heads/main' }}", True),
                                    ("${{ !(vars.ID == '') }}", False),
                                    ("${{ steps.missing.outputs.set == 'true' }}", False),
                                    ("${{ steps.missing.outputs.set == '' }}", True)):
            with self.subTest(condition=condition):
                self.assertIs(evaluate_condition(condition, context), expected)

    def test_it_refuses_what_it_cannot_read(self) -> None:
        """Each by its own refusal: with one gone, its condition would still fail, on another."""
        cases = {
            "${{ success() && github.ref == 'x' }}": 'success() is not supported',
            "${{ github.ref == }}": "'${{ github.ref == }}' ends early",
            "${{ (github.ref }}": 'unbalanced parentheses',
            "${{ github.ref == 'x' 'y' }}": 'trailing tokens in "${{ github.ref == \'x\' \'y\' }}"',
            '${{ github.ref ~ 1 }}': "cannot read ' ~ 1 '",
            "${{ github.ref == && 'x' }}": "unexpected '&&'",
        }
        for condition, reason in cases.items():
            with self.subTest(condition=condition), self.assertRaisesRegex(ValueError, f'^{re.escape(reason)}$'):
                evaluate_condition(condition, {})


class TestTheWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = workflow(WORKFLOW)
        cls.jobs = cls.spec['jobs']

    def test_it_runs_on_a_push_to_main_and_on_dispatch(self) -> None:
        self.assertEqual(self.spec['on'], {'push': {'branches': ['main']}, 'workflow_dispatch': None})

    def test_its_permissions_and_bounds(self) -> None:
        """No scope by default, one run at a time, a cap on every job, no write scope for ``GITHUB_TOKEN``.

        ``merge`` fetches ``develop``'s whole history, so its cap is the longest.
        ``check``, in no environment, reads the run's token alone.
        """
        self.assertEqual(self.spec['permissions'], {})
        self.assertEqual(self.spec['concurrency'], {'group': 'sync-develop', 'cancel-in-progress': False})
        self.assertEqual(sorted(self.jobs), ['check', 'merge', 'pr'])
        for job_id, job in self.jobs.items():
            with self.subTest(job=job_id):
                self.assertLessEqual(job['timeout-minutes'], 10 if job_id == 'merge' else 5)
                self.assertEqual(job['permissions'], {'contents': 'read'})
        self.assertNotIn('environment', self.jobs['check'])
        self.assertEqual(_workflows.job_reads(self.spec, 'check'), {'github.token'})
        self.assertEqual(self.jobs['merge']['environment'], 'conda-tag')
        self.assertEqual(self.jobs['pr']['environment'], 'release-app')
        self.assertEqual((self.jobs['merge']['needs'], self.jobs['pr']['needs']), ('check', 'merge'))

    def test_develop_is_pushed_through_the_deploy_key(self) -> None:
        """The key and an ssh remote, in a checkout of ``develop`` beside ``main``'s script.

        The deploy key is what ``develop``'s ruleset lets past its pull request
        rule; the release App's token is not. ``merge`` reads no other secret and
        not the run's token, by name, by index or whole, in its keys or the
        workflow's own.
        """
        merge = self.jobs['merge']
        self.assertEqual([entry.get('name') for entry in merge['steps']], MERGE_STEPS)
        key = step(merge, KEY_STEP)
        self.assertTrue(_workflows.pinned(key['uses'], 'webfactory/ssh-agent'), key['uses'])
        self.assertEqual(key['with'], {'ssh-private-key': '${{ secrets.%s }}' % DEPLOY_KEY})
        configure = step(merge, CONFIGURE)
        self.assertEqual(configure['run'].splitlines(), [
            'git remote set-url origin git@github.com:JarryShaw/DictDumper.git',
            'git config --local user.email "github-actions[bot]@users.noreply.github.com"',
            'git config --local user.name "github-actions[bot]"',
        ])
        self.assertEqual(configure['working-directory'], 'develop')
        script = merge['steps'][1]
        self.assertEqual(script['uses'], step(merge, DEVELOP_STEP)['uses'])
        self.assertTrue(script['uses'].startswith('actions/checkout@'), script)
        self.assertEqual(script['with'], self.jobs['check']['steps'][0]['with'], "not main's script alone")
        self.assertEqual(step(merge, DEVELOP_STEP)['with'],
                         {'ref': 'develop', 'path': 'develop', 'fetch-depth': 0, 'persist-credentials': False})
        run = step(merge, MERGE)
        self.assertEqual((run['id'], run['run']),
                         ('merge', 'python3 util/sync_develop.py --merge --work-tree develop --run-url "$RUN_URL"'))
        self.assertEqual(list(run['env']), ['RUN_URL'], 'a token besides the deploy key')
        self.assertEqual(merge['outputs'], {'conflict': '${{ steps.merge.outputs.conflict }}'})
        self.assertEqual(_workflows.job_reads(self.spec, 'merge'), {f'secrets.{DEPLOY_KEY}'})

    def test_a_read_outside_a_step_or_not_by_name_is_caught(self) -> None:
        """Each form of read in ``merge``, and what :func:`tests._workflows.job_reads` names it."""
        for where, env, name in (
                ('workflow', {'LEAK': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}'}, 'secrets.RELEASE_APP_PRIVATE_KEY'),
                ('job', {'LEAK': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}'}, 'secrets.RELEASE_APP_PRIVATE_KEY'),
                ('step', {'LEAK': "${{ secrets['RELEASE_APP_PRIVATE_KEY'] }}"}, 'secrets.RELEASE_APP_PRIVATE_KEY'),
                ('step', {'LEAK': "${{ github['token'] }}"}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(secrets) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ toJSON(github) }}'}, 'github'),
                ('step', {'LEAK': '${{ SECRETS.RELEASE_APP_PRIVATE_KEY }}'}, 'secrets.RELEASE_APP_PRIVATE_KEY'),
                ('step', {'LEAK': '${{ secrets.release_app_private_key }}'}, 'secrets.RELEASE_APP_PRIVATE_KEY'),
                ('step', {'LEAK': '${{ GITHUB.TOKEN }}'}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(SECRETS) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ github[matrix.key] }}'}, 'github'),
                ('step', {'LEAK': "${{ github[format('{0}', 'token')] }}"}, 'github'),
                ('step', {'LEAK': '${{ join(github.*) }}'}, 'github'),
                ('step', {'LEAK': '${{ secrets[matrix.key] }}'}, 'secrets'),
        ):
            with self.subTest(where=where, env=env):
                spec = workflow(WORKFLOW)
                job = spec['jobs']['merge']
                target = {'workflow': spec, 'job': job, 'step': step(job, CONFIGURE)}[where]
                target.setdefault('env', {}).update(env)
                self.assertEqual(_workflows.job_reads(spec, 'merge'), {f'secrets.{DEPLOY_KEY}', name})

    def test_each_checkout_holds_what_its_job_reads_and_no_more(self) -> None:
        """Each sparse list names files, outside cone mode, and ``pr`` reads the template the body fills in."""
        scripts = ['util/_actions.py', 'util/sync_develop.py']
        # Each sparse checkout and its second attempt (#466).
        expected = {'check': [scripts] * 2, 'merge': [scripts, scripts, None],
                    'pr': [scripts + ['.github/PULL_REQUEST_TEMPLATE.md']] * 2}
        for job_id, lists in expected.items():
            with self.subTest(job=job_id):
                checkouts = [entry.get('with') or {} for entry in self.jobs[job_id]['steps']
                             if str(entry.get('uses', '')).startswith('actions/checkout@')]
                self.assertEqual([str(given['sparse-checkout']).split() if 'sparse-checkout' in given else None
                                  for given in checkouts], lists)
                for given in checkouts:
                    if 'sparse-checkout' in given:
                        self.assertIs(given.get('sparse-checkout-cone-mode'), False)
                    else:
                        self.assertNotIn('sparse-checkout-cone-mode', given)
        self.assertEqual(str(sync_develop.TEMPLATE.relative_to(ROOT)), '.github/PULL_REQUEST_TEMPLATE.md')

    def test_merge_runs_when_develop_lags_on_main(self) -> None:
        condition = self.jobs['merge']['if']
        for behind, ref, expected in (('true', 'refs/heads/main', True), ('false', 'refs/heads/main', False),
                                      ('', 'refs/heads/main', False), ('true', 'refs/heads/feat/x', False),
                                      ('true', 'refs/heads/develop', False)):
            context = {'needs': {'check': {'outputs': {'behind': behind}}}, 'vars': {'RELEASE_APP_CLIENT_ID': ''},
                       'github': {'ref': ref}}
            with self.subTest(behind=behind, ref=ref):
                self.assertIs(evaluate_condition(condition, context), expected)

    def test_without_the_app_a_conflict_warns(self) -> None:
        condition = step(self.jobs['merge'], WARN)['if']
        for conflict, client, expected in (('true', '', True), ('true', 'Iv23example', False), ('false', '', False),
                                           ('', '', False)):
            context = {'steps': {'merge': {'outputs': {'conflict': conflict}}},
                       'vars': {'RELEASE_APP_CLIENT_ID': client}}
            with self.subTest(conflict=conflict, client=bool(client)):
                self.assertIs(evaluate_condition(condition, context), expected)
        self.assertIn('::warning title=No pull request without the release App::',
                      step(self.jobs['merge'], WARN)['run'])

    def test_the_pull_request_is_opened_with_the_release_apps_token(self) -> None:
        """:class:`TestTheReleaseAppSteps` pins the mint step."""
        self.assertEqual(step(self.jobs['pr'], PROPOSE)['env']['GH_TOKEN'], '${{ steps.app.outputs.token }}')
        self.assertEqual(step(self.jobs['pr'], PROPOSE)['run'],
                         'python3 util/sync_develop.py --propose --run-url "$RUN_URL"')
        compare = step(self.jobs['check'], 'Check whether develop lacks commits of main')
        self.assertEqual(compare['env'], {'GH_TOKEN': '${{ github.token }}'})
        self.assertEqual(compare['run'], 'python3 util/sync_develop.py --check')

    def test_pr_runs_only_on_a_conflict_on_main_with_the_app_set_up(self) -> None:
        """A clean merge, or a failed one, opens no pull request."""
        condition = self.jobs['pr']['if']
        for conflict, client, ref, expected in (('true', 'Iv23example', 'refs/heads/main', True),
                                                ('false', 'Iv23example', 'refs/heads/main', False),
                                                ('', 'Iv23example', 'refs/heads/main', False),
                                                ('true', '', 'refs/heads/main', False),
                                                ('true', 'Iv23example', 'refs/heads/feat/x', False)):
            context = {'needs': {'merge': {'outputs': {'conflict': conflict}}},
                       'vars': {'RELEASE_APP_CLIENT_ID': client}, 'github': {'ref': ref}}
            with self.subTest(conflict=conflict, client=bool(client), ref=ref):
                self.assertIs(evaluate_condition(condition, context), expected)

    def test_nothing_merges_or_pushes_by_git(self) -> None:
        """No step pushes or merges itself: ``--merge`` does, which :class:`TestTheMerge` pins."""
        text = (_workflows.WORKFLOWS / WORKFLOW).read_text(encoding='utf-8')
        for word in ('git push', 'gh pr merge', 'write-all'):
            with self.subTest(word=word):
                self.assertNotIn(word, text)


class TestTheReleaseAppSteps(unittest.TestCase):
    """Each job minting the release App's token, in ``release-app``, warns and skips without the key."""

    def setUp(self) -> None:
        workflow(WORKFLOW)  # skips the test, not each subtest, without .github/

    @staticmethod
    def readers() -> list[tuple[str, str, dict[str, Any]]]:
        return [(name, job_id, workflow(name)['jobs'][job_id]) for name, job_id in sorted(APP_READERS)]

    def test_every_job_minting_in_release_app_is_listed(self) -> None:
        """Found in the files, so a job :data:`APP_READERS` leaves out is not left unchecked."""
        found: set[tuple[str, str]] = set()
        for path in sorted(_workflows.WORKFLOWS.glob('*.y*ml')):
            for job_id, job in (_workflows.load(path.name).get('jobs') or {}).items():
                given = job.get('environment')
                mints = any(str(entry.get('uses', '')).startswith(MINT_ACTION + '@')
                            for entry in job.get('steps') or [])
                if mints and (given.get('name') if isinstance(given, dict) else given) == 'release-app':
                    found.add((path.name, job_id))
        self.assertEqual(found, set(APP_READERS))

    def test_each_reader_names_release_app(self) -> None:
        """It has no reviewer, so the job never waits for an approval, and deploys from ``main`` alone."""
        for name, job_id, job in self.readers():
            with self.subTest(workflow=name, job=job_id):
                self.assertEqual(job['environment'], 'release-app')

    def test_the_key_check_comes_first_and_gates_every_later_step(self) -> None:
        for name, job_id, job in self.readers():
            with self.subTest(workflow=name, job=job_id):
                first, *rest = job['steps']
                self.assertEqual((first['name'], first['id'], first['env']), (CHECK_STEP, 'key', CHECK_ENV))
                self.assertNotIn('if', first)
                self.assertTrue(rest)
                self.assertEqual([entry.get('if') for entry in rest],
                                 [RETRY_GATED if entry.get('name') == RETRY else GATED for entry in rest])

    def test_the_mint_step_holds_the_apps_inputs_and_that_readers_scopes(self) -> None:
        for name, job_id, job in self.readers():
            _, scopes = APP_READERS[(name, job_id)]
            with self.subTest(workflow=name, job=job_id):
                mints = [entry for entry in job['steps'] if str(entry.get('uses', '')).startswith(MINT_ACTION + '@')]
                self.assertEqual([entry.get('name') for entry in mints], [MINT_STEP])
                (mint,) = mints
                self.assertEqual(mint['id'], 'app')
                self.assertTrue(_workflows.pinned(mint['uses'], MINT_ACTION), mint['uses'])
                self.assertEqual([version.split('.')[0] for version in _workflows.versions(name, MINT_ACTION)],
                                 ['v3'])
                self.assertEqual(mint['with'], {**MINT_KEY, **{f'permission-{scope}': 'write' for scope in scopes}})

    def test_no_other_step_reads_a_secret(self) -> None:
        """Nor a job's other keys or the workflow's own, by name, by index or whole."""
        for name, job_id, _ in self.readers():
            with self.subTest(workflow=name, job=job_id):
                readers = _workflows.secret_readers(workflow(name))
                self.assertEqual([place for place in readers if place == 'workflow' or place == job_id
                                  or place.startswith(f'{job_id}: ')],
                                 [f'{job_id}: {CHECK_STEP}', f'{job_id}: {MINT_STEP}'])

    def test_a_secret_read_outside_a_step_or_not_by_name_is_placed(self) -> None:
        """Each secret of :data:`tests._workflows.FORMS` in Sync Develop's ``pr``, and where it is placed."""
        for where, value, name in _workflows.FORMS:
            if name.partition('.')[0] != 'secrets':
                continue
            with self.subTest(where=where, value=value):
                spec = workflow(WORKFLOW)
                job = spec['jobs']['pr']
                target = {'workflow': spec, 'job': job, 'step': step(job, PROPOSE)}[where]
                target.setdefault('env', {})['LEAK'] = value
                placed = {'workflow': 'workflow', 'job': 'pr', 'step': f'pr: {PROPOSE}'}[where]
                self.assertIn(placed, _workflows.secret_readers(spec))
        spec = workflow(WORKFLOW)
        spec['jobs']['check']['secrets'] = 'inherit'
        self.assertEqual(_workflows.secret_readers(spec)[0], 'check')
        # A step that has no name is placed by the action it uses, and a job that has no steps by its own keys.
        spec = workflow(WORKFLOW)
        spec['jobs']['pr']['steps'].append({'uses': 'actions/cache@v4', 'with': {'key': '${{ secrets.LEAK }}'}})
        spec['jobs']['reuse'] = {'uses': './.github/workflows/other.yml', 'secrets': 'inherit'}
        self.assertEqual(_workflows.secret_readers(spec)[-2:], ['pr: actions/cache@v4', 'reuse'])

    def test_a_literal_key_but_the_token_reads_nothing(self) -> None:
        """``github['sha']``, ``github.sha`` and ``GITHUB.SHA`` read nothing; ``github['token']`` and a key that is
        no literal do."""
        for value, found in (("${{ github['sha'] }}", set()), ('${{ github.sha }}', set()),
                             ('${{ GITHUB.SHA }}', set()), ("${{ github[ 'sha' ] }}", set()),
                             ("${{ github['token'] }}", {'github.token'}), ('${{ github[matrix.key] }}', {'github'})):
            with self.subTest(value=value):
                spec = workflow(WORKFLOW)
                step(spec['jobs']['merge'], CONFIGURE).setdefault('env', {})['LEAK'] = value
                self.assertEqual(_workflows.job_reads(spec, 'merge') - {f'secrets.{DEPLOY_KEY}'}, found)

    @unittest.skipIf(not BASH, 'needs bash on PATH')
    def test_without_the_key_the_check_warns_and_the_rest_skips(self) -> None:
        for name, job_id, job in self.readers():
            what, _ = APP_READERS[(name, job_id)]
            run = job['steps'][0]['run']
            for key_set, warned in (('true', False), ('false', True)):
                with self.subTest(workflow=name, job=job_id, key_set=key_set), tempfile.TemporaryDirectory() as tmp:
                    output = pathlib.Path(tmp, 'output')
                    output.write_text('', encoding='utf-8')
                    env = {'PATH': os.environ.get('PATH', ''), 'KEY_SET': key_set, 'GITHUB_OUTPUT': str(output)}
                    argv = bash_argv('-eo', 'pipefail', '-c', run, executable=BASH)
                    result = subprocess.run(argv, env=env, capture_output=True, text=True,  # nosec: B603
                                            check=False, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_text(encoding='utf-8'), f'set={key_set}\n')
                    self.assertIs(f"::warning title=No {what} without the release App's key::" in result.stdout,
                                  warned, result.stdout)
                    context = {'steps': {'key': {'outputs': {'set': key_set}}}}
                    self.assertIs(evaluate_condition(GATED, context), not warned)


@unittest.skipIf(not GIT, 'needs git on PATH')
class TestTheMerge(unittest.TestCase):
    """``--merge`` in a clone of a bare ``origin``'s ``develop``, as ``merge`` checks it out.

    The clone's ``origin`` is a path rather than the deploy key's ssh URL, which is
    all ``Configure git for the deploy key`` changes. ``develop`` starts with a
    commit ``main`` lacks, and ``main`` with a fix ``develop`` lacks.
    """

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-158-')
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        home = self.root / 'home'
        home.mkdir()
        (home / '.gitconfig').write_text(
            '[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n'
            '[user]\n\tname = Jarry Shaw\n\temail = jarryshaw@icloud.com\n', encoding='utf-8')
        self.env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                    'GIT_CONFIG_NOSYSTEM': '1', 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}
        self.origin, self.seed, self.work = self.root / 'origin.git', self.root / 'seed', self.root / 'develop'
        self.git('init', '-q', '--bare', str(self.origin), cwd=self.root)
        self.configure(self.origin, BARE)
        self.git('clone', '-q', str(self.origin), str(self.seed), cwd=self.root)
        self.configure(self.seed, MAINTENANCE)
        (self.seed / 'shared.txt').write_text('base\n', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.git('push', '-q', 'origin', 'HEAD:refs/heads/main', 'HEAD:refs/heads/develop')
        self.develop = self.commit('develop', 'next.txt', 'next release\n')
        self.main = self.commit('main', 'fix.txt', 'patch fix\n')
        self.git('clone', '-q', '--branch', 'develop', str(self.origin), str(self.work), cwd=self.root)
        self.configure(self.work, MAINTENANCE)
        self.pushes = 0

    def git(self, *args: str, cwd: pathlib.Path | None = None) -> str:
        result = subprocess.run(['git', *args], cwd=cwd or self.seed, env=self.env,  # nosec: B603 B607
                                capture_output=True, text=True, check=False, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def configure(self, repository: pathlib.Path, settings: dict[str, str]) -> None:
        """``settings`` in ``repository``'s own config, before any command there that may start maintenance."""
        for key, value in settings.items():
            self.git('config', key, value, cwd=repository)

    def commit(self, branch: str, path: str, text: str) -> str:
        """Commit ``text`` to ``path`` on ``origin``'s ``branch``, from the seed clone; the new head."""
        self.git('fetch', '-q', 'origin')
        self.git('checkout', '-q', '-B', branch, f'origin/{branch}')
        (self.seed / path).write_text(text, encoding='utf-8')
        self.git('add', path)
        self.git('commit', '-qm', f'{branch}: {path}')
        self.git('push', '-q', 'origin', f'HEAD:refs/heads/{branch}')
        return self.git('rev-parse', 'HEAD')

    def origin_git(self, *args: str) -> str:
        return self.git(f'--git-dir={self.origin}', *args, cwd=self.root)

    def head(self, branch: str) -> str:
        return self.origin_git('rev-parse', f'refs/heads/{branch}')

    def parents(self, sha: str) -> list[str]:
        return self.origin_git('rev-list', '--parents', '-n', '1', sha).split()[1:]

    def run_merge(self, before_push: Callable[[int], Any] | None = None,
                  failing: dict[str, subprocess.CompletedProcess[str]] | None = None
                  ) -> tuple[int, str, str, str]:
        """Exit status, ``$GITHUB_OUTPUT``, the step summary and standard output of ``--merge``.

        ``before_push`` runs ahead of each ``git push`` with its count; what it
        returns, unless :data:`None`, stands in for that push's result. ``failing``
        maps a :program:`git` subcommand to the result that stands in for it.
        """
        real = sync_develop.run

        def run(*argv: str) -> subprocess.CompletedProcess[str]:
            if failing and argv[:2] == ('git', '-C') and argv[3] in failing:
                return failing[argv[3]]
            if argv[:2] == ('git', '-C') and argv[3] == 'push':
                self.pushes += 1
                refused = before_push(self.pushes) if before_push else None
                if refused is not None:
                    return refused
            return real(*argv)

        output, summary = self.root / 'output', self.root / 'summary'
        for file in (output, summary):
            file.write_text('', encoding='utf-8')
        env = dict(self.env, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
        with mock.patch.object(sync_develop, 'run', run), mock.patch.dict(os.environ, env, clear=True):
            with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
                code = sync_develop.main(['--merge', '--work-tree', str(self.work), '--run-url', 'https://run'])
        return (code, output.read_text(encoding='utf-8'), summary.read_text(encoding='utf-8'),
                stdout.getvalue())

    def test_a_clean_merge_is_pushed_to_develop_with_no_pull_request(self) -> None:
        code, output, summary, stdout = self.run_merge()
        self.assertEqual((code, output), (0, 'conflict=false\n'), stdout)
        merged = self.head('develop')
        self.assertEqual(self.parents(merged), [self.develop, self.main], 'not a merge commit of the two')
        self.assertEqual(self.origin_git('log', '-1', '--format=%s', merged), 'chore: merge main into develop')
        self.assertEqual(self.origin_git('log', '-1', '--format=%b', merged),
                         'Pushed by Sync Develop (#158): https://run')
        self.assertEqual(self.origin_git('ls-tree', '--name-only', merged).split(),
                         ['fix.txt', 'next.txt', 'shared.txt'])
        self.assertEqual(self.head('main'), self.main)
        self.assertEqual(self.origin_git('for-each-ref', '--format=%(refname)').split(),
                         ['refs/heads/develop', 'refs/heads/main'], f'{MIRROR} or another ref written')
        self.assertEqual(self.pushes, 1)
        self.assertIn(f'Merged `main` at `{self.main[:9]}` into `develop` and pushed it at `{merged[:9]}`, '
                      'with no pull request.', summary)

    def test_a_develop_behind_main_alone_still_gets_a_merge_commit(self) -> None:
        """No fast-forward: ``develop`` with no commit of its own records the merge too."""
        self.git('push', '-q', '--force', 'origin', f'{self.main}:refs/heads/develop')
        main = self.commit('main', 'fix2.txt', 'another patch fix\n')
        code, output, _, stdout = self.run_merge()
        self.assertEqual((code, output), (0, 'conflict=false\n'), stdout)
        merged = self.head('develop')
        self.assertEqual(self.parents(merged), [self.main, main], 'fast-forwarded rather than merged')
        self.assertEqual(self.origin_git('log', '-1', '--format=%s', merged), 'chore: merge main into develop')

    def test_a_develop_already_holding_main_is_left_alone(self) -> None:
        self.assertEqual(self.run_merge()[0], 0)
        merged = self.head('develop')
        code, output, summary, _ = self.run_merge()
        self.assertEqual((code, output), (0, 'conflict=false\n'))
        self.assertEqual((self.head('develop'), self.pushes), (merged, 1), 'pushed a level develop')
        self.assertIn(f'`develop` already holds `main` at `{self.main[:9]}`; nothing to merge.', summary)

    def test_a_conflict_is_aborted_and_left_to_the_pull_request(self) -> None:
        develop = self.commit('develop', 'shared.txt', "develop's edit\n")
        main = self.commit('main', 'shared.txt', "main's edit\n")
        code, output, summary, stdout = self.run_merge()
        self.assertEqual((code, output), (0, 'conflict=true\n'), stdout)
        self.assertEqual((self.head('develop'), self.pushes), (develop, 0))
        self.assertEqual(self.git('status', '--porcelain', cwd=self.work), '')
        self.assertFalse((self.work / '.git' / 'MERGE_HEAD').exists(), 'the merge is left in progress')
        self.assertIn('Merge conflict in shared.txt', stdout)
        self.assertIn(f'`main` at `{main[:9]}` conflicts with `develop` at `{develop[:9]}`, so the `pr` job opens '
                      f'or updates the pull request from `{MIRROR}` into `develop`.', summary)

    def test_a_push_refused_while_develop_moved_is_merged_afresh_once(self) -> None:
        moved: list[str] = []

        def move(count: int) -> None:
            if count == 1:
                moved.append(self.commit('develop', 'later.txt', 'pushed meanwhile\n'))

        code, output, _, stdout = self.run_merge(move)
        self.assertEqual((code, output), (0, 'conflict=false\n'), stdout)
        self.assertEqual(self.pushes, 2)
        self.assertEqual(self.parents(self.head('develop')), [moved[0], self.main])
        self.assertIn(f'develop moved from {self.develop[:9]} while merging; merging afresh', stdout)

    def test_a_conflict_on_the_retry_is_left_to_the_pull_request(self) -> None:
        self.main = self.commit('main', 'shared.txt', "main's edit\n")
        moved: list[str] = []

        def move(_: int) -> None:
            moved.append(self.commit('develop', 'shared.txt', "develop's edit, pushed meanwhile\n"))

        code, output, _, stdout = self.run_merge(move)
        self.assertEqual((code, output), (0, 'conflict=true\n'), stdout)
        self.assertEqual((self.pushes, self.head('develop')), (1, moved[0]))

    def test_a_push_refused_twice_fails_the_job(self) -> None:
        """The next push to ``main`` runs the merge again."""
        moved: list[str] = []

        def move(count: int) -> None:
            moved.append(self.commit('develop', f'later{count}.txt', 'pushed meanwhile\n'))

        code, output, _, stdout = self.run_merge(move)
        self.assertEqual((code, output), (1, ''))
        self.assertEqual((self.pushes, self.head('develop')), (2, moved[-1]), 'retried more than once')
        self.assertIn('::error title=develop not pushed::git push failed (1)', stdout)
        self.assertIn('refused again after merging afresh, so the next push to main merges it', stdout)

    def test_a_push_refused_while_develop_stayed_put_is_not_retried(self) -> None:
        """A rule refusing the key, say, would refuse a retry too."""
        refusal = done(1, stderr='remote: error: GH013: Repository rule violations found for refs/heads/develop.')
        code, output, _, stdout = self.run_merge(lambda _: refusal)
        self.assertEqual((code, output), (1, ''))
        self.assertEqual((self.pushes, self.head('develop')), (1, self.develop))
        self.assertIn('GH013: Repository rule violations', stdout)
        self.assertIn('develop has not moved, so a retry would be refused too', stdout)

    def test_a_merge_that_fails_without_a_conflict_fails_the_job(self) -> None:
        """Only a conflict, which leaves ``MERGE_HEAD``, goes to ``pr``; nothing is pushed otherwise."""
        fatal = done(128, stderr='fatal: bad object')
        for command in ('merge-base', 'merge'):
            with self.subTest(command=command):
                code, output, _, stdout = self.run_merge(failing={command: fatal})
                self.assertEqual((code, output, self.pushes), (1, '', 0))
                self.assertIn(f'::error title=develop not pushed::git {command} failed (128)', stdout)
                self.assertEqual(self.head('develop'), self.develop)

    def test_a_merge_git_refuses_to_start_fails_the_job_with_its_own_reason(self) -> None:
        """An untracked file the merge would overwrite: git starts no merge, so there is none to abort, and the
        reason given is the merge's."""
        (self.work / 'fix.txt').write_text('untracked\n', encoding='utf-8')
        code, output, _, stdout = self.run_merge()
        self.assertEqual((code, output, self.pushes), (1, '', 0))
        # The script passes git's status on, so any is accepted; the reason is what is pinned.
        self.assertRegex(stdout, r'::error title=develop not pushed::git merge failed \(\d+\): error: The following '
                                 r'untracked working tree files would be overwritten by merge:%0A\tfix\.txt%0A')
        self.assertNotIn('no merge to abort', stdout)
        self.assertEqual(self.head('develop'), self.develop)

    def test_a_failed_fetch_fails_the_job(self) -> None:
        self.git('remote', 'set-url', 'origin', str(self.root / 'missing.git'), cwd=self.work)
        code, output, _, stdout = self.run_merge()
        self.assertEqual((code, output, self.pushes), (1, '', 0))
        self.assertIn('::error title=develop not pushed::git fetch failed (128)', stdout)


class FakeGh:
    """A stand-in for :func:`util.sync_develop.run`: the repository's state, each call recorded.

    ``mirror`` is the commit ``branch``, ``sync/main`` unless given, points at,
    :data:`None` where it does not exist, and ``status`` what the compare API says of
    it against ``main``'s head; ``open_pr`` is the open pull request from it,
    ``legacy`` one from ``main``.
    """

    def __init__(self, develop: bool = True, ahead: int = 3, main: str = SHA,
                 mirror: str | None = None, open_pr: int | None = None,
                 legacy: int | None = None, fail: str = '', status: str = 'diverged',
                 branch: str = MIRROR) -> None:
        self.develop, self.ahead, self.main, self.mirror = develop, ahead, main, mirror
        self.open_pr, self.legacy, self.fail = open_pr, legacy, fail
        self.status, self.branch, self.ref = status, branch, f'repos/{REPO}/git/refs/heads/{branch}'
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *argv: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv)
        if argv[:2] != ('gh', 'api'):
            raise AssertionError(f'not a gh api call: {argv}')
        path = next(arg for arg in argv[2:] if arg.startswith('repos/'))
        method = argv[argv.index('-X') + 1] if '-X' in argv else 'GET'
        if self.fail and self.fail in path:
            return done(1, stderr='gh: Server Error (HTTP 502)')
        if path == f'repos/{REPO}/branches/develop':
            self.expect(argv, '.name')
            return done(stdout='develop\n') if self.develop else done(1, stderr='gh: Branch not found (HTTP 404)')
        if path == f'repos/{REPO}/compare/develop...main':
            self.expect(argv, '.ahead_by')
            return done(stdout=f'{self.ahead}\n')
        if path.startswith(f'repos/{REPO}/git/ref'):
            self.expect(argv, '.object.sha')
        if path == f'repos/{REPO}/git/ref/heads/main':
            return done(stdout=f'{self.main}\n')
        if path == f'repos/{REPO}/git/ref/heads/{self.branch}':
            return done(stdout=f'{self.mirror}\n') if self.mirror else done(1, stderr='gh: Not Found (HTTP 404)')
        if path == f'repos/{REPO}/compare/{self.main}...{self.mirror}':
            self.expect(argv, '.status')
            return done(stdout=f'{self.status}\n')
        if (path, method) in ((f'repos/{REPO}/git/refs', 'POST'), (self.ref, 'PATCH')):
            self.mirror = self.field(argv, 'sha')
            return done(stdout=f'{self.mirror}\n')
        if path.startswith(f'repos/{REPO}/pulls?'):
            self.expect(argv, '.[].number')
        if path == f'repos/{REPO}/pulls?state=open&head=o:{MIRROR}&base=develop':
            return done(stdout=f'{self.open_pr}\n' if self.open_pr else '')
        if path == f'repos/{REPO}/pulls?state=open&head=o:main&base=develop':
            return done(stdout=f'{self.legacy}\n' if self.legacy else '')
        if path == f'repos/{REPO}/pulls' and method == 'POST':
            self.expect(argv, '{number, html_url}')
            return done(stdout=json.dumps({'number': 42, 'html_url': f'https://github.com/{REPO}/pull/42'}))
        if path.startswith(f'repos/{REPO}/pulls/') and method == 'PATCH':
            self.expect(argv, '.number')
            return done(stdout=path.rsplit('/', 1)[1])
        if path.startswith(f'repos/{REPO}/issues/') and path.endswith('/comments') and method == 'POST':
            self.expect(argv, '.id')
            return done(stdout='1\n')
        raise AssertionError(f'unexpected call {argv}')

    @staticmethod
    def expect(argv: tuple[str, ...], jq: str) -> None:
        """Refuse ``argv`` unless its ``--jq`` is ``jq``, so the field each answer stands for is the one read."""
        given = argv[argv.index('--jq') + 1] if '--jq' in argv else None
        if given != jq:
            raise AssertionError(f'--jq {given!r}, not {jq!r}: {argv}')

    def writes(self, method: str, path: str = '') -> list[tuple[str, ...]]:
        """The calls with ``method``, naming ``path`` exactly where it is given."""
        return [call for call in self.calls if '-X' in call and call[call.index('-X') + 1] == method
                and (not path or path in call)]

    def ref_writes(self) -> list[tuple[str, ...]]:
        return self.writes('POST', f'repos/{REPO}/git/refs') + self.writes('PATCH', self.ref)

    def comparisons(self) -> list[tuple[str, ...]]:
        """The reads of the mirror's ancestry, rather than of ``develop``'s."""
        return [call for call in self.calls
                if any(arg.startswith(f'repos/{REPO}/compare/') and 'develop' not in arg for arg in call)]

    @staticmethod
    def field(call: tuple[str, ...], name: str) -> str:
        values = [call[index + 1][len(name) + 1:] for index, arg in enumerate(call)
                  if arg in ('-f', '-F') and call[index + 1].startswith(f'{name}=')]
        assert len(values) == 1, (name, call)  # nosec: B101
        return values[0]


class TestTheScript(unittest.TestCase):

    def run_script(self, *args: str, **state: Any) -> tuple[int, str, str, FakeGh]:
        fake = FakeGh(**state)
        with tempfile.TemporaryDirectory() as tmp:
            output = pathlib.Path(tmp, 'output')
            output.write_text('', encoding='utf-8')
            with mock.patch.object(sync_develop, 'run', fake):
                with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}):
                    with mock.patch('sys.stdout', new_callable=io.StringIO) as stdout:
                        code = sync_develop.main([*args, '--repo', REPO])
            return code, output.read_text(encoding='utf-8'), stdout.getvalue(), fake

    def test_a_mode_is_required(self) -> None:
        """Neither ``--check``, ``--merge`` nor ``--propose`` is a usage error, before anything is read."""
        with self.assertRaises(SystemExit) as caught, mock.patch('sys.stderr', new_callable=io.StringIO):
            self.run_script()
        self.assertEqual(caught.exception.code, 2)

    def test_a_develop_that_does_not_exist_yet_is_a_notice(self) -> None:
        code, output, stdout, fake = self.run_script('--check', develop=False)
        self.assertEqual((code, output), (0, 'behind=false\n'))
        self.assertIn('::notice title=No develop branch::', stdout)
        self.assertEqual(len(fake.calls), 1, 'compared a branch that does not exist')
        code, _, _, fake = self.run_script('--propose', develop=False)
        self.assertEqual(code, 0)
        self.assertEqual((fake.writes('POST'), fake.writes('PATCH')), ([], []))

    def test_the_repository_defaults_to_the_runs(self) -> None:
        """``$GITHUB_REPOSITORY`` where set, else this repository."""
        for env, expected in (({'GITHUB_REPOSITORY': REPO}, REPO), ({'GITHUB_REPOSITORY': ''}, sync_develop.REPO)):
            with self.subTest(**env):
                calls: list[tuple[str, ...]] = []

                def refuse(*argv: str) -> subprocess.CompletedProcess[str]:
                    calls.append(argv)
                    return done(1, stderr='gh: Server Error (HTTP 502)')

                with mock.patch.object(sync_develop, 'run', refuse), mock.patch.dict(os.environ, env):
                    with mock.patch('sys.stdout', new_callable=io.StringIO):
                        self.assertEqual(sync_develop.main(['--propose']), 1)
                self.assertEqual([call[2] for call in calls], [f'repos/{expected}/branches/develop'])

    def test_a_level_develop_needs_nothing(self) -> None:
        """Not even the mirror moves."""
        code, output, _, _ = self.run_script('--check', ahead=0)
        self.assertEqual((code, output), (0, 'behind=false\n'))
        code, _, _, fake = self.run_script('--propose', ahead=0, mirror='b' * 40)
        self.assertEqual(code, 0)
        self.assertEqual((fake.writes('POST'), fake.writes('PATCH')), ([], []))
        self.assertEqual(fake.mirror, 'b' * 40)

    def test_a_develop_that_lacks_commits_of_main_is_behind(self) -> None:
        """One commit is enough."""
        for ahead in (1, 3):
            with self.subTest(ahead=ahead):
                code, output, stdout, _ = self.run_script('--check', ahead=ahead)
                self.assertEqual((code, output), (0, 'behind=true\n'))
                self.assertIn(f'develop lacks {ahead} commit(s) of main', stdout)

    def test_a_failed_comparison_warns_and_proposes_nothing(self) -> None:
        code, output, stdout, _ = self.run_script('--check', fail='compare')
        self.assertEqual((code, output), (0, 'behind=false\n'))
        self.assertIn('::warning title=develop not compared::', stdout)
        code, _, stdout, fake = self.run_script('--check', fail='branches/develop')
        self.assertEqual((code, fake.calls[-1][2]), (0, f'repos/{REPO}/branches/develop'))
        self.assertIn('::warning title=develop not compared::', stdout)
        code, _, stdout, fake = self.run_script('--propose', fail='compare')
        self.assertEqual(code, 1)
        self.assertIn('::error title=No pull request::', stdout)
        self.assertEqual(fake.writes('POST'), [])

    def test_the_mirror_is_created_at_mains_head_before_its_pull_request_opens(self) -> None:
        pull_request_template()
        main = 'c' * 40
        code, _, stdout, fake = self.run_script('--propose', main=main)
        self.assertEqual(code, 0)
        [created] = fake.writes('POST', f'repos/{REPO}/git/refs')
        self.assertEqual((fake.field(created, 'ref'), fake.field(created, 'sha')), (f'refs/heads/{MIRROR}', main))
        self.assertEqual((fake.writes('PATCH', MIRROR_REF), fake.comparisons()), ([], []))
        [opened] = fake.writes('POST', f'repos/{REPO}/pulls')
        self.assertLess(fake.calls.index(created), fake.calls.index(opened))
        self.assertIn(f'`main` at `{main[:9]}`', fake.field(opened, 'body'))
        # With no --run-url, it names no run.
        self.assertIn('Opened by the Sync Develop workflow.', fake.field(opened, 'body'))
        self.assertIn(f'{MIRROR} set to {main[:9]}', stdout)

    def test_a_mirror_main_has_moved_past_or_diverged_from_is_force_updated(self) -> None:
        """Its ancestry is read first: once ``main`` moves under a resolution, the two diverge."""
        pull_request_template()
        for status in ('behind', 'diverged'):
            with self.subTest(status=status):
                code, _, _, fake = self.run_script('--propose', mirror=RESOLVED, open_pr=41, status=status)
                self.assertEqual(code, 0)
                [compared] = fake.comparisons()
                self.assertEqual(compared[2], f'repos/{REPO}/compare/{SHA}...{RESOLVED}')
                [moved] = fake.writes('PATCH', MIRROR_REF)
                self.assertEqual((fake.field(moved, 'sha'), fake.field(moved, 'force')), (SHA, 'true'))
                self.assertEqual(fake.writes('POST', f'repos/{REPO}/git/refs'), [])
                [edited] = fake.writes('PATCH', f'repos/{REPO}/pulls/41')
                self.assertLess(fake.calls.index(compared), fake.calls.index(moved))
                self.assertLess(fake.calls.index(moved), fake.calls.index(edited))
                self.assertEqual(fake.mirror, SHA)

    def test_a_mirror_holding_mains_head_is_kept_until_main_moves(self) -> None:
        """A resolution pushed to it survives a run, which still refreshes the pull request."""
        pull_request_template()
        for status in ('ahead', 'identical'):
            with self.subTest(status=status):
                code, _, stdout, fake = self.run_script('--propose', mirror=RESOLVED, open_pr=41, status=status)
                self.assertEqual(code, 0)
                self.assertEqual((fake.ref_writes(), fake.mirror), ([], RESOLVED))
                [edited] = fake.writes('PATCH', f'repos/{REPO}/pulls/41')
                self.assertEqual(fake.field(edited, 'title'), 'chore: merge main into develop')
                self.assertIn(f'`main` at `{SHA[:9]}`', fake.field(edited, 'body'))
                self.assertIn(f'{MIRROR} at {RESOLVED[:9]} already holds main at {SHA[:9]}; left alone until main '
                              'moves', stdout)

    def test_stable_is_reset_where_the_mirror_is_kept(self) -> None:
        """:func:`util.sync_develop.propose` holds the guard, so ``stable`` stays an exact copy of ``main``."""
        pull_request_template()
        _, _, _, kept = self.run_script('--propose', mirror=RESOLVED, status='ahead')
        self.assertEqual((kept.ref_writes(), kept.mirror), ([], RESOLVED))
        fake = FakeGh(mirror=RESOLVED, status='ahead', branch='stable')
        with mock.patch.object(stable_branch.sync_develop, 'run', fake):
            with mock.patch('sys.stdout', new_callable=io.StringIO):
                self.assertEqual(stable_branch.main(['--repo', REPO]), 0)
        [moved] = fake.ref_writes()
        self.assertIn(f'repos/{REPO}/git/refs/heads/stable', moved)
        self.assertEqual((fake.field(moved, 'sha'), fake.field(moved, 'force'), fake.mirror), (SHA, 'true', SHA))
        self.assertEqual(fake.comparisons(), [], 'stable read its ancestry')

    def test_an_unreadable_comparison_moves_nothing(self) -> None:
        """A failed read, or a status the API does not document, fails rather than reset a resolution."""
        for state in ({'fail': f'compare/{SHA}'}, {'status': ''}, {'status': 'null'}):
            with self.subTest(**state):
                code, _, stdout, fake = self.run_script('--propose', mirror=RESOLVED, open_pr=41, **state)
                self.assertEqual(code, 1)
                self.assertIn('::error title=No pull request::', stdout)
                self.assertEqual((fake.writes('POST'), fake.writes('PATCH'), fake.mirror), ([], [], RESOLVED))

    def test_a_mirror_at_mains_head_is_left_alone(self) -> None:
        pull_request_template()
        code, _, stdout, fake = self.run_script('--propose', mirror=SHA, open_pr=41)
        self.assertEqual(code, 0)
        self.assertEqual((fake.ref_writes(), fake.comparisons()), ([], []))
        self.assertIn(f'{MIRROR} is already at {SHA[:9]}', stdout)

    def test_a_failed_mirror_write_opens_no_pull_request(self) -> None:
        for state in ({}, {'mirror': 'b' * 40}, {'mirror': 'b' * 40, 'open_pr': 41}):
            with self.subTest(**state):
                code, _, stdout, fake = self.run_script('--propose', fail='git/refs', **state)
                self.assertEqual(code, 1)
                self.assertIn('::error title=No pull request::', stdout)
                self.assertEqual([call for call in fake.writes('POST') + fake.writes('PATCH')
                                  if any('/pulls' in arg or '/issues/' in arg for arg in call)], [])

    def test_an_unreadable_main_moves_nothing(self) -> None:
        for state in ({'fail': 'git/ref/heads/main'}, {'main': ''}, {'main': 'not-a-sha'}):
            with self.subTest(**state):
                code, _, stdout, fake = self.run_script('--propose', **state)
                self.assertEqual(code, 1)
                self.assertIn('::error title=No pull request::', stdout)
                self.assertEqual((fake.writes('POST'), fake.writes('PATCH')), ([], []))

    def test_one_pull_request_opens_from_the_mirror_into_develop(self) -> None:
        pull_request_template()
        code, _, stdout, fake = self.run_script('--propose', '--run-url', 'https://run')
        self.assertEqual(code, 0)
        [created] = fake.writes('POST', f'repos/{REPO}/pulls')
        self.assertEqual(fake.writes('PATCH', f'repos/{REPO}/pulls/42'), [])
        self.assertEqual([fake.field(created, name) for name in ('title', 'head', 'base')],
                         ['chore: merge main into develop', MIRROR, 'develop'])
        body = fake.field(created, 'body')
        self.assertIn('this one **conflicts**: resolve it here, then **merge with a merge commit, not a squash**',
                      body)
        self.assertIn(f'"Update branch" only touches `{MIRROR}`, never `main`', body)
        self.assertIn(f'`{MIRROR}`, is a copy of `main`: a resolution pushed to it survives until `main` moves', body)
        self.assertIn('- [x] `chore`', body)
        self.assertIn(f'`main` at `{SHA[:9]}`', body)
        self.assertIn('lacks 3 of its commits', body)
        self.assertIn('(https://run)', body)
        self.assertIn('opened pull request #42', stdout)

    def test_an_open_pull_request_is_updated_and_never_duplicated(self) -> None:
        pull_request_template()
        code, _, stdout, fake = self.run_script('--propose', open_pr=41, mirror=SHA)
        self.assertEqual(code, 0)
        self.assertEqual(fake.writes('POST'), [])
        [edited] = fake.writes('PATCH')
        self.assertIn(f'repos/{REPO}/pulls/41', edited)
        self.assertEqual(fake.field(edited, 'title'), 'chore: merge main into develop')
        self.assertIn('**merge with a merge commit, not a squash**', fake.field(edited, 'body'))
        self.assertIn('updated pull request #41', stdout)
        # The lookup names this repository's own mirror, so a fork's branch of that name is no match.
        listed = [arg for call in fake.calls for arg in call if arg.startswith(f'repos/{REPO}/pulls?')]
        self.assertIn(f'repos/{REPO}/pulls?state=open&head=o:{MIRROR}&base=develop', listed)

    def test_a_pull_request_from_main_itself_is_closed_naming_its_replacement(self) -> None:
        """A pull request's head cannot be changed, so the one from ``main`` is replaced."""
        pull_request_template()
        for state, replacement in (({}, 42), ({'open_pr': 41}, 41)):
            with self.subTest(**state):
                code, _, stdout, fake = self.run_script('--propose', legacy=7, **state)
                self.assertEqual(code, 0)
                [comment] = fake.writes('POST', f'repos/{REPO}/issues/7/comments')
                self.assertIn(f'Replaced by #{replacement}, opened from `{MIRROR}`, a copy of `main` that Sync Develop '
                              'resets when `main` moves', fake.field(comment, 'body'))
                [closed] = fake.writes('PATCH', f'repos/{REPO}/pulls/7')
                self.assertEqual(fake.field(closed, 'state'), 'closed')
                [proposed] = (fake.writes('POST', f'repos/{REPO}/pulls') +
                              fake.writes('PATCH', f'repos/{REPO}/pulls/{replacement}'))
                self.assertLess(fake.calls.index(proposed), fake.calls.index(comment))
                self.assertLess(fake.calls.index(comment), fake.calls.index(closed))
                self.assertIn(f'closed pull request #7, replaced by #{replacement}', stdout)
        _, _, _, fake = self.run_script('--propose')
        self.assertEqual(fake.writes('POST', f'repos/{REPO}/issues/7/comments'), [])

    def test_every_call_is_gh_api_none_merges_and_only_the_mirror_is_written(self) -> None:
        pull_request_template()
        for state in ({}, {'open_pr': 41}, {'mirror': 'b' * 40, 'legacy': 7}):
            with self.subTest(**state):
                _, _, _, fake = self.run_script('--propose', **state)
                for call in fake.calls:
                    self.assertEqual(call[:2], ('gh', 'api'))
                    self.assertFalse(any(arg.endswith('/merge') or '/merges' in arg for arg in call), call)
                    if any('/git/' in arg for arg in call) and '-X' in call:
                        self.assertIn(call, fake.ref_writes())
                for call in fake.writes('POST', f'repos/{REPO}/git/refs'):
                    self.assertEqual(fake.field(call, 'ref'), f'refs/heads/{MIRROR}')
                self.assertEqual(len(fake.ref_writes()), 1)

    def test_the_body_fills_in_either_branchs_template(self) -> None:
        """``pr`` reads ``main``'s template, whose test box may name another command than ``develop``'s."""
        template = pull_request_template().read_text(encoding='utf-8')
        older = template.replace('`python -m pytest tests` passes', '`python tests/test.py` passes')
        with tempfile.TemporaryDirectory() as tmp:
            for label, text in (('develop', template), ('main', older)):
                path = pathlib.Path(tmp, f'{label}.md')
                path.write_text(text, encoding='utf-8')
                with self.subTest(template=label):
                    body = sync_develop.body(3, SHA, '', path)
                    self.assertEqual(re.findall(r'(?m)^- \[x\] (`\w+`)', body), ['`chore`'])
                    self.assertRegex(body, r"(?m)^- \[ \] `[^`]+` passes, and a test case covers the change -- not "
                                           r"run here; this pull request's checks run it$")
                    self.assertNotIn('&emsp; Explanation', body)
                    # The description takes the placeholder's line, under its heading.
                    self.assertIn('### Description of Your *Pull Request* and Other Information\n\nMerges `main` at',
                                  body)
                    self.assertTrue(body.endswith('Opened by the Sync Develop workflow.\n'), body[-80:])
                    self.assertEqual(body.count('Merges `main` at'), 1)

    def test_the_changelog_box_is_answered_where_the_template_has_one(self) -> None:
        """Found by its link, as in PyPCAPKit's script; ``main``'s template has none, and gains no answer (#429)."""
        template = pull_request_template().read_text(encoding='utf-8')
        boxes = re.findall(r'(?m)^- \[ \] .*\[changelog entry\].*$', template)
        self.assertEqual(len(boxes), 1, 'the template has one changelog box')
        without = template.replace(boxes[0] + '\n', '')
        with tempfile.TemporaryDirectory() as tmp:
            for label, text, answered in (('develop', template, [boxes[0] + ': N/A — centralised']),
                                          ('main', without, [])):
                path = pathlib.Path(tmp, f'{label}.md')
                path.write_text(text, encoding='utf-8')
                with self.subTest(template=label):
                    body = sync_develop.body(3, SHA, '', path)
                    self.assertEqual(re.findall(r'(?m)^.*\bN/A\b.*$', body), answered)
                    self.assertNotIn('- [x] Described', body)

    def test_a_template_without_the_placeholder_gets_the_description_appended(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp, 'bare.md')
            path.write_text('- [ ] `chore` — anything else\n', encoding='utf-8')
            body = sync_develop.body(1, SHA, 'https://run', path)
        self.assertTrue(body.startswith('- [x] `chore` — anything else\n\nMerges `main` at'), body)
        self.assertTrue(body.endswith('(https://run).\n'), body)

    def test_run_as_the_step_runs_it(self) -> None:
        """``python3 util/sync_develop.py`` from the root, with util/ first on the path, finds its import."""
        env = {key: value for key, value in os.environ.items() if not key.startswith(('GITHUB_', 'PYTHON'))}
        env['PYTHONDONTWRITEBYTECODE'] = '1'  # argv stays the step's, and util/ gets no bytecode
        result = subprocess.run([sys.executable, 'util/sync_develop.py', '--help'],  # nosec: B603
                                cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Merge main into develop while develop lacks commits of main.', ' '.join(result.stdout.split()))


if __name__ == '__main__':
    unittest.main()
