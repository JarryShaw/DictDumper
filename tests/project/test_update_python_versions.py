"""#162: :file:`util/update_python_versions.py` and the workflow that runs it weekly.

* :class:`TestTheRules` recomputes the versions from the sources saved under
  :file:`tests/project/python_versions_fixtures/`, taken from the live sources
  and trimmed to what the rules read, in a scratch tree. Nothing is fetched.
* :class:`TestTheImageTableAndTheLabels` reads the runner-images table, the
  labels the workflows install the versions on, and the contexts the rulesets
  require.
* :class:`TestTheVersionFile` rewrites the file line by line.
* :class:`TestTheProse` feeds the prose rewriters text they cannot rewrite, each
  problem said by its exact text.
* :class:`TestTheCommands` runs ``update``, ``body``, ``report`` and
  ``publish`` in a scratch repository whose ``origin`` is a local bare one,
  with a stand-in ``gh`` on ``PATH``.
* :class:`TestTheGitAndGhChecks` refuses git and ``gh`` exiting non-zero, as
  stand-ins on ``PATH``, and a ``$GITHUB_REPOSITORY`` naming no repository, each
  by name.
* :class:`TestTheAppCommitter` builds the release App's noreply email, which
  ``update`` reads by the bot's login, with ``gh`` stood in for.
* :class:`TestFetching` retries a source, with :mod:`requests` stood in for.
* :class:`TestTheWorkflow` pins :file:`.github/workflows/cron-python-versions.yml`.
* :class:`TestTheGuard` walks a run on ``main`` with a change to propose, without the
  release App's client id or its key, through :func:`guard_problems`: either way the
  run says which is missing and mints no token. Its fault rows break each half.

:class:`tests.project.test_sync_develop.TestTheReleaseAppSteps` pins ``pr``'s key
check and mint step too.

"""

from __future__ import annotations

import contextlib
import copy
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
import textwrap
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows
from tests._bash import bash_argv
from tests.project.test_sync_develop import BASH, CHECK_ENV, CHECK_STEP, MINT_STEP, evaluate_condition

try:
    import tomllib
except ImportError:  # below 3.11, where a KTLO leg imports this module (#639)
    import tomli as tomllib

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType
    from typing import Any

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'update_python_versions.py'
FIXTURES = pathlib.Path(__file__).with_name('python_versions_fixtures')
WORKFLOW = 'cron-python-versions.yml'
REPO = 'JarryShaw/DictDumper'

#: The version file the scratch tree starts from, which the fixtures leave as it is.
TIER_TEXT = textwrap.dedent('''\
    # A comment the rewrite keeps.

    latest = "3.15"

    [versions.cpython]
    "3.11" = { tier = "supported" }
    "3.12" = { tier = "supported" } # kept
    "3.13" = { tier = "supported" }
    "3.14" = { tier = "supported" }
    "3.15" = { tier = "supported" }

    [versions.pypy]
    "pypy3.11" = { tier = "ktlo" }
    "pypy3.12" = { tier = "supported" }
''')
#: Every build target the scratch tree's labels mean: the live workflows'
#: ``ubuntu-latest``, and :meth:`_Tree.on_macos`'s ``macos-latest``.
TARGETS = (('linux', '26.04', 'x64'), ('darwin', None, 'arm64'))

#: The stand-in ``gh``: ``pr list``, ``pr create`` and ``pr edit``, answered from
#: ``$FAKE_GH_STATE`` and logged, one JSON line a call, to ``$FAKE_GH_LOG``. A
#: command the state lists as ``refused`` exits 1. User ``$APP_BOT_ID`` is
#: ``$APP_SLUG``'s bot, as GitHub answers ``app_committer()``'s lookup (#627).
FAKE_GH = textwrap.dedent('''\
    import json, os, sys

    state_path, log_path = os.environ['FAKE_GH_STATE'], os.environ['FAKE_GH_LOG']
    with open(state_path, encoding='utf-8') as file:
        state = json.load(file)
    argv = sys.argv[1:]
    with open(log_path, 'a', encoding='utf-8') as file:
        file.write(json.dumps(argv) + '\\n')
    if argv[:2] in state.get('refused', []):
        sys.exit('stand-in gh refuses %s' % ' '.join(argv[:2]))
    if argv == ['api', 'user/' + os.environ.get('APP_BOT_ID', ''), '--jq', '.login']:
        print(os.environ.get('APP_SLUG', '') + '[bot]')
    elif argv[:2] == ['pr', 'list']:
        print('\\n'.join(str(number) for number in state['open']))
    elif argv[:2] == ['pr', 'create']:
        state['open'].append(7)
        with open(state_path, 'w', encoding='utf-8') as file:
            json.dump(state, file)
        print('https://github.com/%s/pull/7' % state['repo'])
    elif argv[:2] != ['pr', 'edit']:
        sys.exit('unexpected arguments: %r' % (argv,))
''')
#: A ``pre-receive`` hook for the scratch ``origin``, given the branch and the stand-in ``gh``'s state: it refuses
#: moving the branch as GitHub refuses a token without the workflows permission, and on a delete closes its pull
#: request, as GitHub does.
REFUSING_HOOK = textwrap.dedent('''\
    import json, sys

    branch, state_path = 'refs/heads/' + sys.argv[1], sys.argv[2]
    for line in sys.stdin:
        old, new, ref = line.split()
        if ref == branch and set(old) != {'0'} and set(new) != {'0'}:
            sys.exit('refusing to allow a GitHub App to create or update workflow '
                     '`.github/workflows/unit-tests.yml` without `workflows` permission')
        if ref == branch and set(new) == {'0'}:
            with open(state_path, encoding='utf-8') as file:
                state = json.load(file)
            with open(state_path, 'w', encoding='utf-8') as file:
                json.dump(dict(state, open=[]), file)
''')
#: A ``pre-receive`` hook for the scratch ``origin`` refusing every push, for a reason other than the workflows
#: permission.
STALE_HOOK = "#!/bin/sh\necho 'rejected: stale info' >&2\nexit 1\n"
#: GitHub's committer on what its web UI writes and on its "Update branch" merge.
GITHUB_COMMITTER = ('-c', 'user.name=GitHub', '-c', 'user.email=noreply@github.com')
#: A maintainer's committer, on a fix amended into the proposal's commit.
MAINTAINER = ('-c', 'user.email=maintainer@example.invalid')
#: The email :class:`TestTheCommands`' release App commits under, and the stand-in ``gh`` call reading its login.
APP_EMAIL = '369197073+dictdumper-release[bot]@users.noreply.github.com'
LOOKUP = ['api', 'user/369197073', '--jq', '.login']
#: The stand-in ``git``: the command ``$FAKE_GIT_FAIL`` names, as ``<command>:<status>``, exits with that status,
#: and any other succeeds, printing nothing.
FAKE_GIT = textwrap.dedent('''\
    import os, sys

    command, status = os.environ['FAKE_GIT_FAIL'].split(':')
    if sys.argv[1:2] == [command]:
        sys.stderr.write('stand-in git refuses %s\\n' % command)
        sys.exit(int(status))
''')
#: What the prose states, for :class:`TestTheProse`: CPython 3.11 to 3.15, and PyPy 3.11 and 3.12.
FACTS = {'latest': '3.15', 'supported': ['3.11', '3.12', '3.13', '3.14', '3.15'], 'pypy': ['pypy3.11', 'pypy3.12']}

#: A client id and a key of the release App.
CLIENT, KEY = 'Iv23example', 'a private key'
#: ``detect``'s step saying why no pull request opens, and its step writing the run report.
WARN, REPORT = 'Say why no pull request opens', 'Write the run report'
#: Each warning of the guard: its title, and the name its message says is missing.
NO_APP = ('No pull request without the release App', 'vars.RELEASE_APP_CLIENT_ID')
NO_KEY = ("No pull request without the release App's key", 'RELEASE_APP_PRIVATE_KEY')
#: A warning a step prints, by its title and its message.
WARNING = re.compile(r'^::warning title=(?P<title>[^:\n]*)::(?P<message>.*)$', re.M)
#: An expression of one context path: ``${{ vars.RELEASE_APP_CLIENT_ID }}``.
CONTEXT_PATH = re.compile(r'\$\{\{\s*(?P<path>[A-Za-z_][\w-]*(?:\.[\w-]+)*)\s*\}\}')


def load_script() -> ModuleType:
    """:file:`util/update_python_versions.py`, which is a script and not a package."""
    spec = importlib.util.spec_from_file_location('update_python_versions', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


upv = load_script()


def checkout() -> None:
    """Skip the caller where :file:`.github/` is missing, as in the source distribution."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')


def named_step(job: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((entry for entry in job.get('steps') or [] if entry.get('name') == name), None)


def step_name(entry: dict[str, Any]) -> str:
    """A step's name, or the action it uses where it has none."""
    return entry.get('name') or str(entry.get('uses')).partition('@')[0]


def env_value(value: Any, context: dict[str, Any]) -> str:
    """An ``env`` entry as the runner sets it, for the forms these steps use.

    One context path gives that property's text, empty where it is missing; any other
    expression is a condition, ``true`` or ``false``; anything else is its own text.

    """
    text = '' if value is None else str(value).strip()
    path = CONTEXT_PATH.fullmatch(text)
    if path is not None:
        node: Any = context
        for part in path['path'].split('.'):
            node = node.get(part) if isinstance(node, dict) else None
        return '' if node is None else str(node)
    if text.startswith('${{') and text.endswith('}}'):
        return str(evaluate_condition(text, context)).lower()
    return text


def shell(run: str, env: dict[str, str]) -> tuple[int, str, dict[str, str]]:
    """``run`` as a step's :program:`bash` runs it, with ``env``: its exit status, what it prints and its outputs.

    Copied from :mod:`tests.project.test_stable_branch`, since importing from it would make
    this module no project pin: :mod:`tests._pins` follows it to a script loaded by a
    computed path.

    """
    with tempfile.TemporaryDirectory() as tmp:
        output = pathlib.Path(tmp, 'output')
        output.write_text('', encoding='utf-8')
        result = subprocess.run(bash_argv('-eo', 'pipefail', '-c', run, executable=BASH),  # nosec: B603
                                env={'PATH': os.environ.get('PATH', ''), **env, 'GITHUB_OUTPUT': str(output)},
                                capture_output=True, text=True, check=False, timeout=30)
        written = output.read_text(encoding='utf-8')
    return result.returncode, result.stdout, dict(line.split('=', 1) for line in written.splitlines() if '=' in line)


def scheduled_run(spec: dict[str, Any], client: str, key: str,
                  publish: str = 'true') -> tuple[list[str], str, str]:
    """The guarded steps a run on ``main`` runs, what they print, and the ``APP`` its report reads.

    ``detect`` has a change to propose where ``publish`` is ``true``, and the App's
    ``client`` id and ``key`` are unset where empty. Of ``detect``'s steps,
    :data:`WARN` runs under :program:`bash` where its ``if:`` holds. Then ``pr``'s run:
    its key check under :program:`bash`, any other step only listed.

    """
    jobs = spec.get('jobs') or {}
    outputs = {'changed': publish, 'publish': publish}
    context: dict[str, Any] = {'github': {'ref': 'refs/heads/main'}, 'vars': {'RELEASE_APP_CLIENT_ID': client},
                               'secrets': {'RELEASE_APP_PRIVATE_KEY': key}, 'needs': {'detect': {'outputs': outputs}},
                               'steps': {'update': {'outputs': outputs}}}
    detect, pr = jobs.get('detect') or {}, jobs.get('pr') or {}
    ran: list[str] = []
    printed: str = ''
    warn = named_step(detect, WARN)
    if warn is not None and evaluate_condition(warn.get('if', 'true'), context):
        code, stdout, _ = shell(warn.get('run', ''), {})
        ran.append(WARN + (' (failed)' if code else ''))
        printed += stdout
    app = env_value(((named_step(detect, REPORT) or {}).get('env') or {}).get('APP'), context)
    if evaluate_condition(pr.get('if', 'true'), context):
        context['steps'] = {}
        for entry in pr.get('steps') or []:
            if not evaluate_condition(entry.get('if', 'true'), context):
                continue
            ran.append(step_name(entry))
            if entry.get('name') != CHECK_STEP:
                continue
            env = {name: env_value(value, context) for name, value in (entry.get('env') or {}).items()}
            code, stdout, written = shell(entry.get('run', ''), env)
            printed += stdout
            context['steps'][entry.get('id', '')] = {'outputs': written}
            if code:
                ran[-1] += ' (failed)'
                break
    return ran, printed, app


def guard_problems(spec: dict[str, Any]) -> list[str]:
    """Every way a run on ``main`` without the release App's client id or its key breaks the rule.

    With a change to propose: without the client id, ``detect`` warns, its report reads
    ``APP`` as ``false`` and ``pr`` skips; with it but no key, the key check warns and
    every step after it skips. Either way no step mints the token. With both, ``pr`` runs
    every step and nothing warns; with nothing to propose, nothing runs or warns. The key
    reaches its check as whether it is set, never itself.

    """
    pr = (spec.get('jobs') or {}).get('pr') or {}
    env = (named_step(pr, CHECK_STEP) or {}).get('env')
    found = [] if env == CHECK_ENV else [f"the key check's env is {env!r}, not whether the key is set"]
    every = [step_name(entry) for entry in pr.get('steps') or []]
    for client, key, publish, steps, warnings in ((CLIENT, KEY, 'true', every, []),
                                                  ('', KEY, 'true', [WARN], [NO_APP]),
                                                  (CLIENT, '', 'true', [CHECK_STEP], [NO_KEY]),
                                                  ('', '', 'true', [WARN], [NO_APP]),
                                                  ('', '', 'false', [], [])):
        missing = ' or '.join(name for (_, name), value in ((NO_APP, client), (NO_KEY, key)) if not value)
        given = f'without {missing}' if missing else 'with both'
        if publish != 'true':
            given += ', with nothing to propose'
        ran, printed, app = scheduled_run(spec, client, key, publish)
        if ran != steps:
            found.append(f'{given}, a run on main runs {ran}, not {steps}')
        said = [(match['title'], match['message']) for match in WARNING.finditer(printed)]
        if [title for title, _ in said] != [title for title, _ in warnings] or \
                any(name not in message for (_, message), (_, name) in zip(said, warnings)):
            found.append(f'{given}, a run on main warns {said}, not {warnings}')
        if app != ('true' if client else 'false'):
            found.append(f'{given}, the run report reads APP as {app!r}')
    return found


class _Tree(unittest.TestCase):
    """A scratch tree: the live workflows and prose, restating :data:`TIER_TEXT`, and the fixtures' sources."""

    def setUp(self) -> None:
        checkout()
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-162-')
        self.addCleanup(scratch.cleanup)
        self.tmp = pathlib.Path(scratch.name)
        self.root = self.tmp / 'tree'
        shutil.copytree(_workflows.WORKFLOWS, self.root / upv.WORKFLOW_DIR)
        (self.root / upv.TIER_FILE).write_text(TIER_TEXT, encoding='utf-8')
        shutil.copyfile(ROOT / upv.TEMPLATE, self.root / upv.TEMPLATE)
        # The live prose, regenerated to restate TIER_TEXT, so the tree agrees with itself.
        facts = upv.make_facts(upv.pv.load(self.root / upv.TIER_FILE))
        for path in upv.TARGETS:
            if path != upv.TIER_FILE:
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                text, problems = upv.regenerate(path, (ROOT / path).read_text(encoding='utf-8'), facts)
                self.assertEqual(problems, [])
                (self.root / path).write_text(text, encoding='utf-8')
        # The fixtures are written for a floor of 3.11, where no end-of-life version joins.
        pyproject = self.root / 'pyproject.toml'
        floor = re.compile(r'^requires-python = "[^"]*"$', re.MULTILINE)
        text, count = floor.subn('requires-python = ">=3.11"', pyproject.read_text(encoding='utf-8'))
        self.assertEqual(count, 1)
        pyproject.write_text(text, encoding='utf-8')
        self.sources = upv.parse_sources(upv.read_sources(FIXTURES))

    def status(self, version: str, status: str) -> None:
        self.sources['release-cycle'][version]['status'] = status

    def on_macos(self) -> None:
        """A job installing a matrix leg on ``macos-latest``, which no live workflow has (#384)."""
        (self.root / upv.WORKFLOW_DIR / 'macos.yml').write_text(textwrap.dedent('''\
            on: push
            jobs:
              test:
                runs-on: macos-latest
                strategy:
                  matrix:
                    python-version: ['3.15']
                steps:
                  - uses: actions/setup-python@v6
                    with:
                      python-version: ${{ matrix.python-version }}
            '''), encoding='utf-8')

    def build(self, version: str, stable: bool = True, targets: tuple[Any, ...] = TARGETS) -> None:
        """A setup-python release of ``version`` for each of ``targets``, newest first."""
        files = [{'platform': platform, 'platform_version': image, 'arch': arch} if image else
                 {'platform': platform, 'arch': arch} for platform, image, arch in targets]
        self.sources['manifest'].insert(0, {'version': version, 'stable': stable, 'files': files})

    def drop_builds(self, minor: str, platform: str) -> None:
        for release in self.sources['manifest']:
            if release['version'].startswith(minor + '.'):
                release['files'] = [file for file in release['files'] if file['platform'] != platform]

    def pypy(self, pypy_version: str, python: str, stable: bool = True) -> None:
        self.sources['pypy'].insert(0, {'pypy_version': pypy_version, 'python_version': python, 'stable': stable,
                                        'files': [{'platform': 'linux', 'arch': 'x64'}]})

    def plan(self) -> tuple[dict[str, Any], dict[str, str]]:
        return upv.compute_plan(self.root, copy.deepcopy(self.sources))

    def notes(self, plan: dict[str, Any], kind: str) -> list[str]:
        return [note['text'] for note in plan['notes'] if note['kind'] == kind]


@unittest.skipUnless(_workflows.HAS_YAML, _workflows.NO_YAML)
class TestTheRules(_Tree):
    """Each source change moves the versions, the prose and the required contexts as the docstring says."""

    def test_the_fixtures_change_nothing(self) -> None:
        plan, texts = self.plan()
        self.assertEqual((plan['changes'], plan['changed_files'], texts), ([], [], {}))
        self.assertEqual(plan['latest'], ['3.15', '3.15'])
        self.assertEqual(plan['required'], {'remove': [], 'add': []})
        self.assertEqual(plan['title'], 'ci(python): regenerate the prose that restates the Python versions (#162)')
        # 3.16 is still a feature branch, with an alpha build.
        self.assertEqual([note['kind'] for note in plan['notes']], ['held'])
        self.assertIn('3.16 (python.org status `feature`) is a pre-release', plan['notes'][0]['text'])

    def test_a_tier_file_without_a_final_newline_is_not_changed(self) -> None:
        """Its last line, unchanged, is kept as it stands, in LF and in CRLF (#319)."""
        for ending in ('\n', '\r\n'):
            with self.subTest(ending=ending):
                text = TIER_TEXT.replace('\n', ending).removesuffix(ending)
                (self.root / upv.TIER_FILE).write_bytes(text.encode('utf-8'))
                plan, texts = self.plan()
                self.assertEqual((plan['changes'], plan['changed_files'], texts), ([], [], {}))

    def test_a_new_bugfix_branch_with_its_builds_joins_and_becomes_latest(self) -> None:
        self.status('3.16', 'bugfix')
        self.build('3.16.0')
        plan, texts = self.plan()
        self.assertEqual([(c['version'], c['before'], c['after']) for c in plan['changes']],
                         [('3.16', None, {'tier': 'supported'})])
        self.assertEqual(plan['latest'], ['3.15', '3.16'])
        self.assertEqual(plan['title'], 'ci(python): 3.16 joins CI, latest moves to 3.16 (#162)')
        self.assertEqual(plan['required'], {'remove': [], 'add': ['Compat Python 3.16']})
        self.assertEqual(plan['changed_files'], sorted(upv.TARGETS))
        self.assertEqual(plan['notes'], [])
        old = TIER_TEXT.splitlines(keepends=True)
        new = texts[upv.TIER_FILE].splitlines(keepends=True)
        self.assertEqual(new, [line.replace('"3.15"', '"3.16"') if line.startswith('latest') else line
                               for line in old[:10]] + ['"3.16" = { tier = "supported" }\n'] + old[10:])
        self.assertIn('CI tests CPython 3.11–3.16 and PyPy 3.12.', texts['README.md'])
        # The front page's sentence breaks across a line; the break and the indent stay.
        self.assertIn('CI tests CPython 3.11–3.16 and\n   PyPy 3.12.', texts['docs/source/index.rst'])
        self.assertIn('CPython 3.11 through 3.16, and PyPy 3.12.', texts['SECURITY.md'])
        self.assertIn('"Programming Language :: Python :: 3.15",\n    "Programming Language :: Python :: 3.16",\n',
                      texts['pyproject.toml'])
        self.assertIn('[e.g. 3.16, 3.14, 3.11]', texts['.github/ISSUE_TEMPLATE/bug_report.md'])
        self.assertTrue(upv.commit_message(plan).endswith(f'\n\n{upv.TRAILER}: {plan["fingerprint"]}\n'))

    def test_a_new_branch_waits_for_a_stable_build_on_every_label(self) -> None:
        self.on_macos()
        self.status('3.16', 'bugfix')
        self.build('3.16.0', targets=TARGETS[:1])
        plan, _ = self.plan()
        self.assertEqual((plan['changes'], plan['changed_files']), ([], []))
        [held] = self.notes(plan, 'held')
        self.assertIn('3.16 (python.org status `bugfix`) is not added until setup-python has a stable build of it '
                      'for darwin arm64', held)

    def test_a_listed_version_without_a_build_stays_and_warns(self) -> None:
        self.on_macos()
        self.drop_builds('3.12', 'darwin')
        plan, _ = self.plan()
        self.assertEqual(plan['changes'], [])
        self.assertEqual(self.notes(plan, 'warning'),
                         ['setup-python has no stable build of supported 3.12 for darwin arm64'])

    def test_an_end_of_life_branch_at_or_above_the_floor_moves_to_ktlo(self) -> None:
        """#638: its Compat leg leaves the required contexts, and the prose names the supported tier alone."""
        self.status('3.11', 'end-of-life')
        plan, texts = self.plan()
        [change] = plan['changes']
        self.assertEqual((change['version'], change['after']), ('3.11', {'tier': 'ktlo'}))
        self.assertEqual(change['reason'], 'end-of-life, at or above requires-python, with a stable setup-python '
                                           'build for each supported label')
        self.assertEqual(plan['title'], 'ci(python): 3.11 moves to KTLO (#162)')
        self.assertEqual(plan['required'], {'remove': ['Compat Python 3.11'], 'add': []})
        self.assertIn('"3.11" = { tier = "ktlo" }\n', texts[upv.TIER_FILE])
        self.assertIn('CI tests CPython 3.12–3.15 and PyPy 3.12.', texts['README.md'])
        self.assertIn('CI tests CPython 3.12–3.15 and\n   PyPy 3.12.', texts['docs/source/index.rst'])
        self.assertIn('[e.g. 3.15, 3.14, 3.12]', texts['.github/ISSUE_TEMPLATE/bug_report.md'])

    def test_the_ktlo_tier_follows_the_floor(self) -> None:
        """#638: each end-of-life version at or above ``requires-python`` with a stable setup-python build, no other."""
        pyproject = self.root / 'pyproject.toml'
        text = pyproject.read_text(encoding='utf-8')
        self.assertIn('requires-python = ">=3.11"', text)
        pyproject.write_text(text.replace('requires-python = ">=3.11"', 'requires-python = ">=3.12"'),
                             encoding='utf-8')
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']],
                         [('pypy3.11', None, 'not in PyPy 8.1.1, and below requires-python `>=3.12`')])
        self.status('3.10', 'end-of-life')
        self.build('3.10.22')
        pyproject.write_text(text.replace('requires-python = ">=3.11"', 'requires-python = ">=3.10"'),
                             encoding='utf-8')
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']], [
            ('3.10', {'tier': 'ktlo'}, 'end-of-life, at or above requires-python, with a stable setup-python '
                                       'build for each supported label')])
        self.assertEqual(plan['title'], 'ci(python): 3.10 joins CI as KTLO (#162)')

    def test_an_end_of_life_version_runs_on_the_newest_image_with_a_build_of_it(self) -> None:
        """#639: where ubuntu-latest may mean an image with no build of it, its ``runner`` names the newest that
        has one, until every image has one; with none, it is not written."""
        pyproject = self.root / 'pyproject.toml'
        pyproject.write_text(pyproject.read_text(encoding='utf-8').replace('">=3.11"', '">=3.9"'), encoding='utf-8')
        ktlo = ('3.10', None, {'tier': 'ktlo'})
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['before'], c['after']) for c in plan['changes']], [ktlo])
        self.build('3.9.25', targets=(('linux', '22.04', 'x64'), ('linux', '24.04', 'x64')))
        plan, texts = self.plan()
        runner = {'tier': 'ktlo', 'runner': 'ubuntu-24.04'}
        self.assertEqual([(c['version'], c['before'], c['after']) for c in plan['changes']],
                         [('3.9', None, runner), ktlo])
        self.assertEqual(plan['changes'][0]['reason'], 'end-of-life, at or above requires-python, with a stable '
                                                       'setup-python build for ubuntu-24.04 but not for linux 26.04 '
                                                       'x64')
        self.assertIn('"3.9" = { tier = "ktlo", runner = "ubuntu-24.04" }\n"3.10" = { tier = "ktlo" }\n',
                      texts[upv.TIER_FILE])
        self.assertEqual(plan['required'], {'remove': [], 'add': []})
        self.assertIn('| `3.9` | -- | KTLO on `ubuntu-24.04` |', upv.describe_plan(plan, ('success', []), ''))
        # Once ubuntu-latest has a build of it, the runner goes.
        (self.root / upv.TIER_FILE).write_text(texts[upv.TIER_FILE], encoding='utf-8')
        self.build('3.9.26', targets=(('linux', '26.04', 'x64'),))
        plan, texts = self.plan()
        self.assertEqual([(c['version'], c['before'], c['after']) for c in plan['changes']],
                         [('3.9', runner, {'tier': 'ktlo'})])
        self.assertEqual(plan['title'], 'ci(python): 3.9 runs on ubuntu-latest (#162)')
        self.assertIn('"3.9" = { tier = "ktlo" }\n', texts[upv.TIER_FILE])
        # With no build on any image, it leaves.
        (self.root / upv.TIER_FILE).write_text(texts[upv.TIER_FILE], encoding='utf-8')
        self.drop_builds('3.9', 'linux')
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']], [
            ('3.9', None, 'end-of-life, and setup-python has no stable build of it for linux 26.04 x64, nor for any '
                          'hosted Ubuntu image')])

    def test_each_checked_in_ktlo_version_runs_where_setup_python_builds_it(self) -> None:
        """#639: a KTLO CPython version the checked-in file names no ``runner`` for has a build recorded for each
        supported label, and one it names a runner for has one on that image, so dropping 3.8's runner fails. The
        manifest fixture starts at 3.10, so 3.8's and 3.9's builds are PyPCAPKit's fixture's of the same source,
        which records neither for 26.04."""
        self.build('3.8.18', targets=(('linux', '20.04', 'x64'), ('linux', '22.04', 'x64'), ('linux', '24.04', 'x64')))
        self.build('3.9.25', targets=(('linux', '22.04', 'x64'), ('linux', '24.04', 'x64')))
        builds = upv.cpython_builds(self.sources['manifest'])
        images = upv.parse_images(self.sources['runner-images'])
        targets = upv.Context(self.sources, images, upv.workflow_labels(upv.load_workflows(ROOT))).targets()
        [arch] = {target.arch for target in targets if target.platform == 'linux'}
        runners = {label: upv.target_of(image) for image, label in upv.runner_images(images, arch)}
        for version, entry in upv.pv.load(ROOT / upv.TIER_FILE)['versions']['cpython'].items():
            runner = entry.get('runner')
            if entry['tier'] == 'ktlo':
                with self.subTest(version=version, runner=runner):
                    where = targets if runner is None else [runners[runner]]
                    self.assertTrue(upv.has(builds, version, where), 'no build of it is recorded where it runs')

    def test_a_gap_is_left_for_a_hand_edit(self) -> None:
        """A span cannot say a version in its middle is gone, so the sentence is not rewritten."""
        self.status('3.13', 'end-of-life')
        plan, texts = self.plan()
        self.assertEqual(sorted(note.split(':')[0] for note in self.notes(plan, 'manual')),
                         ['README.md', 'SECURITY.md', 'docs/source/index.rst'])
        self.assertNotIn('README.md', texts)
        self.assertNotIn('docs/source/index.rst', texts)
        self.assertIn(upv.TIER_FILE, texts)

    def test_a_pre_release_without_a_build_is_not_reported(self) -> None:
        """A ``feature`` branch is reported once setup-python has a build of it for every target, and not before."""
        self.sources['manifest'] = [release for release in self.sources['manifest']
                                    if not release['version'].startswith('3.16.')]
        plan, _ = self.plan()
        self.assertEqual(plan['notes'], [])
        self.on_macos()
        self.build('3.16.0a1', stable=False, targets=TARGETS[:1])
        plan, _ = self.plan()
        self.assertEqual(plan['notes'], [])

    def test_a_prerelease_branch_is_held_as_a_feature_one_is(self) -> None:
        # python.org moves a branch from ``feature`` to ``prerelease`` at its first beta.
        self.status('3.16', 'prerelease')
        plan, _ = self.plan()
        self.assertEqual([note['kind'] for note in plan['notes']], ['held'])
        self.assertIn('3.16 (python.org status `prerelease`) is a pre-release', plan['notes'][0]['text'])
        # The file keeps no pre-release tier, so 3.16 is not written.
        self.assertNotIn('3.16', [change['version'] for change in plan['changes']])

    def test_a_listed_pypy_without_a_stable_build_leaves(self) -> None:
        (self.root / upv.TIER_FILE).write_text(
            TIER_TEXT.replace('"pypy3.11"', '"pypy3.10" = { tier = "supported" }\n"pypy3.11"'), encoding='utf-8')
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']],
                         [('pypy3.10', None, 'PyPy has no stable Linux x64 build of it')])

    def test_pypy_follows_its_newest_stable_release(self) -> None:
        self.pypy('8.2.0', '3.13.1')
        plan, texts = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']], [
            ('pypy3.12', {'tier': 'ktlo'}, 'not in PyPy 8.2.0; its newest stable build is PyPy 8.1.1'),
            ('pypy3.13', {'tier': 'supported'}, 'in PyPy 8.2.0, the newest stable release'),
        ])
        self.assertEqual(plan['required'], {'remove': [], 'add': []})
        self.assertIn('CI tests CPython 3.11–3.15 and PyPy 3.13.', texts['README.md'])
        self.assertIn('CI tests CPython 3.11–3.15 and\n   PyPy 3.13.', texts['docs/source/index.rst'])

    def test_pypy_releases_are_ordered_as_numbers(self) -> None:
        """PyPy 8.10.0 follows 8.9.0, as the newest stable release and as the newest build of its line."""
        # Listed oldest first, so neither is newest by its place.
        self.pypy('8.10.0', '3.13.2')
        self.pypy('8.9.0', '3.13.1')
        plan, _ = self.plan()
        self.assertEqual([(c['version'], c['after'], c['reason']) for c in plan['changes']], [
            ('pypy3.12', {'tier': 'ktlo'}, 'not in PyPy 8.10.0; its newest stable build is PyPy 8.1.1'),
            ('pypy3.13', {'tier': 'supported'}, 'in PyPy 8.10.0, the newest stable release'),
        ])

    def test_a_pypy_pre_release_is_held(self) -> None:
        self.pypy('8.2.0rc1', '3.13.0', stable=False)
        plan, _ = self.plan()
        self.assertEqual(plan['changes'], [])
        self.assertIn('pypy3.13 (only in PyPy 8.2.0rc1, a pre-release) is not written', self.notes(plan, 'held'))

    def test_a_pypy_pre_release_is_held_once_where_numbered_and_alone(self) -> None:
        """Held once per Python version; not for one a stable release has, nor for a build that is not numbered."""
        self.pypy('8.2.0rc1', '3.13.0', stable=False)
        self.pypy('8.2.0rc2', '3.13.0', stable=False)
        self.pypy('8.2.0rc2', '3.12.16', stable=False)
        self.pypy('nightly', '3.14.0', stable=False)
        plan, _ = self.plan()
        self.assertEqual(plan['changes'], [])
        self.assertEqual([note for note in self.notes(plan, 'held') if note.startswith('pypy')],
                         ['pypy3.13 (only in PyPy 8.2.0rc2, a pre-release) is not written'])

    def test_what_the_rules_cannot_read_raises(self) -> None:
        cases = {
            'an unknown status': (lambda: self.status('3.16', 'retired'), "CPython 3.16: unknown status 'retired'"),
            'a listed version python.org does not know': (lambda: self.sources['release-cycle'].pop('3.11'),
                                                          "CPython 3.11 is not in python.org's release cycle"),
            'no stable PyPy': (lambda: self.sources.update(pypy=[]), 'PyPy lists no stable Linux x64 release'),
            'no supported CPython': (lambda: [self.status(f'3.{minor}', 'end-of-life') for minor in range(11, 16)],
                                     'cpython: no version would be supported'),
        }
        for label, (change, reason) in cases.items():
            with self.subTest(case=label):
                self.setUp()
                change()
                with self.assertRaisesRegex(ValueError, f'^{re.escape(reason)}$'):
                    self.plan()

    def test_the_fingerprint_is_the_versions_alone(self) -> None:
        versions = {'cpython': {'3.15': {'tier': 'supported'}}, 'pypy': {'pypy3.12': {'tier': 'supported'}}}
        self.assertEqual(upv.fingerprint('3.15', versions), upv.fingerprint('3.15', copy.deepcopy(versions)))
        self.assertNotEqual(upv.fingerprint('3.15', versions), upv.fingerprint('3.15', dict(versions, pypy={})))

    def test_no_stable_linux_pypy_release_is_refused_by_name(self) -> None:
        """A stable PyPy with no Linux x64 build, beside a Linux pre-release, leaves none to follow."""
        for platform, arch in (('darwin', 'arm64'), ('linux', 'aarch64'), ('win64', 'x64')):
            with self.subTest(platform=platform, arch=arch):
                self.sources['pypy'] = [{'pypy_version': '8.1.1', 'python_version': '3.12.12', 'stable': True,
                                         'files': [{'platform': platform, 'arch': arch}]},
                                        {'pypy_version': '8.2.0rc1', 'python_version': '3.13.0', 'stable': False,
                                         'files': [{'platform': 'linux', 'arch': 'x64'}]}]
                with self.assertRaisesRegex(ValueError, '^PyPy lists no stable Linux x64 release$'):
                    self.plan()

    def test_legs_named_from_no_matrix_the_file_writes_are_refused_by_name(self) -> None:
        """The required contexts are the compatibility legs' names, so a job name with no leg in it, or a matrix
        the file does not write, is refused rather than read as some other list of contexts."""
        path = self.root / upv.WORKFLOW_DIR / upv.REQUIRED_JOB[0]
        text = path.read_text(encoding='utf-8')
        cases = {
            'a name with no leg': ('name: Compat Python ${{ matrix.python-version }}', 'name: Compat Python'),
            'a literal matrix': ('matrix: ${{ fromJSON(needs.python-versions.outputs.compatibility) }}',
                                 "matrix: {python-version: ['3.15']}"),
        }
        for label, (old, new) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(text.count(old), 1)
                path.write_text(text.replace(old, new), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, f'^{re.escape(" ".join(upv.REQUIRED_JOB))} names its legs '
                                                        'from no matrix the file writes$'):
                    self.plan()


class TestTheImageTableAndTheLabels(unittest.TestCase):
    """The runner-images table, and the labels and the required contexts read from the workflows."""

    TABLE = textwrap.dedent('''\
        | Image | Architecture | YAML Label | Included Software |
        | --- | :---: | --- | --- |
        | Ubuntu 26.04<br>badge | x64 | `ubuntu-latest` or `ubuntu-26.04` | [a] |
        | Ubuntu 24.04 | x64 | `ubuntu-24.04` or `odd\\|label` | [b] |
        | Ubuntu Slim | x64 | `ubuntu-slim` | [c] |
        | Ubuntu 28.04 | x64 | `ubuntu-28.04` | [d] |
        | Ubuntu 28.04 Arm64 | arm64 | `ubuntu-28.04-arm` | [g] |
        | macOS 26 Arm64 | arm64 | `macos-latest` | [e] |
        | Windows Server 2025 | x64 | `windows-latest` | [f] |
    ''')

    def test_the_table_reads_as_github_renders_it(self) -> None:
        images = upv.parse_images('# Title\n\nSome prose | with a pipe.\n\n' + self.TABLE)
        self.assertEqual(images[:2], [upv.Image('ubuntu', '26.04', 'x64', ('ubuntu-latest', 'ubuntu-26.04')),
                                      upv.Image('ubuntu', '24.04', 'x64', ('ubuntu-24.04', 'odd|label'))])
        self.assertEqual([image.family for image in images],
                         ['ubuntu', 'ubuntu', 'ubuntu', 'ubuntu', 'macos', 'windows'])
        # A -latest label counts every newer image of its family and architecture.
        self.assertEqual(upv.label_targets('ubuntu-latest', images),
                         [upv.Target('linux', '26.04', 'x64'), upv.Target('linux', '28.04', 'x64')])
        self.assertEqual(upv.label_targets('macos-latest', images), [upv.Target('darwin', None, 'arm64')])
        self.assertEqual(upv.label_targets('odd|label', images), [upv.Target('linux', '24.04', 'x64')])
        self.assertEqual(upv.cells('| a | b\\|'), ['a', 'b|'])
        self.assertEqual((upv.cells('|a|b|'), upv.cells('| a | b')), (['a', 'b'], ['a', 'b']))
        self.assertEqual(upv.markdown_tables('| a line, not a table\n'), [])
        # Two lines are a table only when the second is its delimiter row, which may end it.
        self.assertEqual(upv.markdown_tables('| a | b |\n| c | d |\n'), [])
        self.assertEqual(upv.markdown_tables('| a | b |\n| --- | --- |\n'), [[['a', 'b']]])
        # Every cell of it a delimiter, and each table its own.
        self.assertEqual(upv.markdown_tables('| a | b |\n| --- | d |\n'), [])
        self.assertEqual(upv.markdown_tables('| a |\n| - |\n| 1 |\n\n| b |\n| - |\n| 2 |\n'),
                         [[['a'], ['1']], [['b'], ['2']]])
        with self.assertRaises(ValueError):
            upv.label_targets('ubuntu-20.04', images)

    def test_a_table_it_cannot_read_raises(self) -> None:
        for text, reason in (('no table here\n', 'has no table with a "YAML Label" column'),
                             ('| Image | YAML Label |\n| --- | --- |\n| Ubuntu 26.04 | `x` |\n',
                              "has columns ['Image', 'YAML Label']"),
                             ('| Image | Architecture | YAML Label |\n| --- | --- | --- |\n'
                              '| macOS 26 | arm64 | `m` |\n', 'lists no Ubuntu image')):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, re.escape(reason)):
                upv.parse_images(text)

    def test_a_version_with_no_number_is_refused_by_name(self) -> None:
        self.assertEqual((upv.numeric('24.04'), upv.numeric('7.3.12rc1')), ((24, 4), (7, 3, 12)))
        with self.assertRaisesRegex(ValueError, '^' + re.escape("not a version: 'abc'") + '$'):
            upv.numeric('abc')

    @unittest.skipUnless(_workflows.HAS_YAML, _workflows.NO_YAML)
    def test_the_live_workflows_install_on_ubuntu(self) -> None:
        """Create Release's ``conda-test`` legs install conda-forge's Python, not setup-python's (#384), and
        Unit Tests' ``platforms`` fails no run (#434)."""
        checkout()
        self.assertEqual(upv.workflow_labels(upv.load_workflows(ROOT)),
                         {'supported': ['ubuntu-latest'], 'latest': ['ubuntu-latest']})

    def test_a_runner_it_cannot_read_raises(self) -> None:
        setup = [{'uses': 'actions/setup-python@x', 'with': {'python-version': '${{ matrix.python-version }}'}}]
        axis = 'w.yml j runs on matrix.os, which is not a literal list'
        cases = {
            'an expression': ({'runs-on': '${{ inputs.runner }}', 'steps': setup},
                              "w.yml j runs on '${{ inputs.runner }}', which this cannot read"),
            'an os axis from an input': ({'runs-on': '${{ matrix.os }}', 'steps': setup,
                                          'strategy': {'matrix': {'os': '${{ fromJSON(inputs.os) }}'}}}, axis),
            'an os axis holding an expression': ({'runs-on': '${{ matrix.os }}', 'steps': setup, 'strategy': {
                'matrix': {'os': ['ubuntu-latest', '${{ inputs.os }}']}}}, axis),
            'no job installs from the file': ({'runs-on': 'ubuntu-latest', 'steps': [
                {'uses': 'actions/setup-python@x', 'with': {'python-version': '3.13'}}]},
                'found no job installing a version from the file'),
        }
        for label, (job, reason) in cases.items():
            with self.subTest(case=label), self.assertRaisesRegex(ValueError, f'^{re.escape(reason)}$'):
                upv.workflow_labels({'w.yml': {'jobs': {'j': job}}})

    def test_latest_alone_counts_where_it_alone_is_installed_and_a_job_failing_no_run_nowhere(self) -> None:
        def job(runs_on: str, version: str, **spec: Any) -> dict[str, Any]:
            return {'runs-on': runs_on, **spec, 'steps': [{'id': 'v', 'run': upv.SCRIPT_STEP}, {
                'uses': 'actions/setup-python@x', 'with': {'python-version': version}}]}
        jobs = {'tests': job('ubuntu-latest', '${{ matrix.python-version }}'),
                'latest': job('windows-latest', '${{ steps.v.outputs.latest }}'),
                'advisory': job('macos-latest', '${{ matrix.python-version }}', **{'continue-on-error': True})}
        self.assertEqual(upv.workflow_labels({'w.yml': {'jobs': jobs}}),
                         {'supported': ['ubuntu-latest'], 'latest': ['windows-latest']})

    def test_latest_beside_a_matrix_leg_counts_as_supported(self) -> None:
        """A job installing ``latest`` and a matrix leg holds the leg's versions too, so it is not ``latest`` alone."""
        versions = ('${{ steps.v.outputs.latest }}', '${{ matrix.python-version }}')
        setup = [{'uses': 'actions/setup-python@x', 'with': {'python-version': version}} for version in versions]
        jobs = {'both': {'runs-on': 'ubuntu-latest', 'steps': [{'id': 'v', 'run': upv.SCRIPT_STEP}, *setup]}}
        self.assertEqual(upv.workflow_labels({'w.yml': {'jobs': jobs}}), {'supported': ['ubuntu-latest'], 'latest': []})

    def test_a_runs_on_falling_back_to_a_label_counts_that_label(self) -> None:
        """#639: ``matrix.os`` there is a KTLO version's ``runner``, which Python Versions checks by itself."""
        setup = [{'uses': 'actions/setup-python@x', 'with': {'python-version': '${{ matrix.python-version }}'}}]
        jobs = {'tests': {'runs-on': "${{ matrix.os || 'ubuntu-22.04' }}", 'steps': setup}}
        self.assertEqual(upv.workflow_labels({'w.yml': {'jobs': jobs}}), {'supported': ['ubuntu-22.04'], 'latest': []})

    def test_a_runner_is_the_newest_ubuntu_image_of_the_architecture_with_a_build(self) -> None:
        """#639: by its ``ubuntu-YY.04`` label, which ``ubuntu-slim`` and a ``-latest`` label are not."""
        images = upv.parse_images(self.TABLE)
        self.assertEqual([(image.version, label) for image, label in upv.runner_images(images, 'x64')],
                         [('28.04', 'ubuntu-28.04'), ('26.04', 'ubuntu-26.04'), ('24.04', 'ubuntu-24.04')])
        self.assertEqual([label for _, label in upv.runner_images(images, 'arm64')], [])
        linux = [upv.Target('linux', '26.04', 'x64'), upv.Target('darwin', None, 'arm64')]
        builds = {'3.9': {upv.Target('linux', '24.04', 'x64'): True, upv.Target('linux', '26.04', 'x64'): False}}
        self.assertEqual(upv.newest_runner(builds, '3.9', images, linux), 'ubuntu-24.04')
        self.assertIsNone(upv.newest_runner(builds, '3.8', images, linux))
        with self.assertRaisesRegex(ValueError, re.escape("no one Linux architecture, but ['arm64', 'x64']")):
            upv.newest_runner(builds, '3.9', images, linux + [upv.Target('linux', '26.04', 'arm64')])

    def test_a_runs_on_expression_is_refused_by_name(self) -> None:
        """Beside a job it can read, too: left out, its runner's builds would go unchecked."""
        setup = [{'uses': 'actions/setup-python@x', 'with': {'python-version': '${{ matrix.python-version }}'}}]
        jobs = {'tests': {'runs-on': 'ubuntu-latest', 'steps': setup},
                'other': {'runs-on': '${{ inputs.runner }}', 'steps': setup}}
        with self.assertRaisesRegex(ValueError, '^' + re.escape("w.yml other runs on '${{ inputs.runner }}', "
                                                                'which this cannot read') + '$'):
            upv.workflow_labels({'w.yml': {'jobs': jobs}})

    def test_a_reference_ending_at_no_output_of_the_script_reads_nothing(self) -> None:
        """A job output read through ``fromJSON`` or written as no expression, or a step running another
        command, holds no output of the script: a job installing it installs nothing from the file, and legs
        named from it are refused."""
        name, job_id = upv.REQUIRED_JOB
        read = '${{ steps.read.outputs.compatibility }}'

        def workflows(output: str, run: str, reader: dict[str, Any]) -> dict[str, Any]:
            # ``python-versions`` runs ``run`` as step ``read`` and hands on ``output``, which ``reader`` reads.
            hands_on = {'runs-on': 'ubuntu-latest', 'outputs': {'compatibility': output},
                        'steps': [{'id': 'read', 'run': run}]}
            return {name: {'jobs': {'python-versions': hands_on, job_id: reader}}}

        installs = {'runs-on': 'ubuntu-latest', 'steps': [{'uses': 'actions/setup-python@x', 'with': {
            'python-version': '${{ needs.python-versions.outputs.compatibility }}'}}]}
        legs = {'name': 'Compat Python ${{ matrix.python-version }}',
                'strategy': {'matrix': '${{ fromJSON(needs.python-versions.outputs.compatibility) }}'}}
        data = tomllib.loads(TIER_TEXT)
        self.assertEqual(upv.workflow_labels(workflows(read, upv.SCRIPT_STEP, installs)),
                         {'supported': ['ubuntu-latest'], 'latest': []})
        self.assertEqual(upv.required_contexts(workflows(read, upv.SCRIPT_STEP, legs), data),
                         ['Required checks passed', *(f'Compat Python 3.{minor}' for minor in range(11, 16))])
        cases = {
            'a job output read through fromJSON': ('${{ fromJSON(steps.read.outputs.compatibility) }}',
                                                   upv.SCRIPT_STEP),
            'a job output that is no expression': ('steps.read.outputs.compatibility', upv.SCRIPT_STEP),
            'a step running another command': (read, 'python3 util/python_versions.py'),
        }
        for label, (output, run) in cases.items():
            with self.subTest(case=label):
                with self.assertRaisesRegex(ValueError, '^found no job installing a version from the file$'):
                    upv.workflow_labels(workflows(output, run, installs))
                with self.assertRaisesRegex(ValueError, f'^{re.escape(f"{name} {job_id}")} names its legs from '
                                                        'no matrix the file writes$'):
                    upv.required_contexts(workflows(output, run, legs), data)
        # Nor are legs named from a matrix read without fromJSON.
        bare = dict(legs, strategy={'matrix': '${{ needs.python-versions.outputs.compatibility }}'})
        with self.assertRaisesRegex(ValueError, f'^{re.escape(f"{name} {job_id}")} names its legs from '
                                                'no matrix the file writes$'):
            upv.required_contexts(workflows(read, upv.SCRIPT_STEP, bare), data)

    def test_only_the_version_becoming_latest_waits_for_a_latest_labels_build(self) -> None:
        """3.16 waits for its Windows build, as ``latest`` would be it, and so does each version below it that
        ``latest`` would then be; one already listed stays, warned, and 3.14 lacks one and stays, unwarned."""
        linux, windows = {'platform': 'linux', 'platform_version': '26.04', 'arch': 'x64'}, {
            'platform': 'win32', 'arch': 'x64'}
        manifest = [{'version': '3.16.0', 'stable': True, 'files': [linux]},
                    {'version': '3.15.0', 'stable': True, 'files': [linux, windows]},
                    {'version': '3.14.0', 'stable': True, 'files': [linux]}]
        cycle = dict.fromkeys(('3.16', '3.15', '3.14'), {'status': 'bugfix'})
        images = [upv.Image('ubuntu', '26.04', 'x64', ('ubuntu-latest',)),
                  upv.Image('windows', '2025', 'x64', ('windows-latest',))]
        context = upv.Context({'release-cycle': cycle, 'manifest': manifest}, images,
                              {'supported': ['ubuntu-latest'], 'latest': ['windows-latest']})
        current = dict.fromkeys(('3.14', '3.15'), {'tier': 'supported'})
        result = upv.compute_cpython(current, context)
        self.assertEqual((sorted(result.entries), result.notes), (['3.14', '3.15'], [upv.Note(
            'held', '3.16 (python.org status `bugfix`) is not added until setup-python has a stable build of it '
                    'for win32 x64')]))
        result = upv.compute_cpython(dict(current, **{'3.16': {'tier': 'supported'}}), context)
        self.assertEqual((sorted(result.entries), result.notes), (['3.14', '3.15', '3.16'], [upv.Note(
            'warning', 'setup-python has no stable build of `latest` 3.16 for win32 x64')]))
        manifest[1]['files'].remove(windows)
        result = upv.compute_cpython({'3.14': {'tier': 'supported'}}, context)
        self.assertEqual((sorted(result.entries), [note.text.split(' (')[0] for note in result.notes]), (['3.14'], [
            '3.16', '3.15', 'setup-python has no stable build of `latest` 3.14 for win32 x64']))
        manifest[1]['files'].append(windows)
        manifest[0]['files'].append(windows)
        self.assertEqual(sorted(upv.compute_cpython(current, context).entries), ['3.14', '3.15', '3.16'])

    def test_no_version_left_supported_is_refused(self) -> None:
        """3.16 and 3.15 each wait for their Windows build, as ``latest`` would be each, and 3.14 leaves at its end
        of life: with no CPython version left, the plan is refused by name, not left to fail on an empty list."""
        linux = {'platform': 'linux', 'platform_version': '26.04', 'arch': 'x64'}
        manifest = [{'version': '3.16.0', 'stable': True, 'files': [linux]},
                    {'version': '3.15.0', 'stable': True, 'files': [linux]}]
        cycle = dict(dict.fromkeys(('3.16', '3.15'), {'status': 'bugfix'}), **{'3.14': {'status': 'end-of-life'}})
        images = [upv.Image('ubuntu', '26.04', 'x64', ('ubuntu-latest',)),
                  upv.Image('windows', '2025', 'x64', ('windows-latest',))]
        labels = {'supported': ['ubuntu-latest'], 'latest': ['windows-latest']}
        sources = {'release-cycle': cycle, 'manifest': manifest, 'runner-images': '', 'pypy': [{
            'pypy_version': '8.1.1', 'python_version': '3.12.12', 'stable': True,
            'files': [{'platform': 'linux', 'arch': 'x64'}]}]}
        result = upv.compute_cpython({'3.14': {'tier': 'supported'}}, upv.Context(sources, images, labels))
        self.assertEqual((result.entries, [note.text.split(' (')[0] for note in result.notes]), ({}, ['3.16', '3.15']))
        root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-162-')))
        (root / upv.TIER_FILE).parent.mkdir(parents=True)
        (root / upv.TIER_FILE).write_text('latest = "3.14"\n\n[versions.cpython]\n"3.14" = { tier = "supported" }\n\n'
                                          '[versions.pypy]\n"pypy3.12" = { tier = "supported" }\n', encoding='utf-8')
        # The images and the labels compute_plan reads from the tree, as the context above holds them.
        with mock.patch.object(upv, 'parse_images', return_value=images):
            with mock.patch.object(upv, 'load_workflows', return_value={}):
                with mock.patch.object(upv, 'workflow_labels', return_value=labels):
                    with self.assertRaisesRegex(ValueError, 'no version would be supported'):
                        upv.compute_plan(root, sources)


class TestTheDescription(unittest.TestCase):
    """The pull request body, the commit message and the run report say each part of a plan."""

    INTRO = ('The weekly [Python Versions run](https://example.com/run) recomputed `.github/python-versions.toml` '
             "from python.org's release cycle, PyPy's releases, setup-python's builds and the hosted runner images "
             '(#162), and regenerated the prose that restates it.')
    AUDIT = 'Audit (`test_python_versions`, `test_requires_python_floor`, `test_python_versions_prose`)'
    LEAVES = {'version': '3.11', 'before': {'tier': 'supported'}, 'after': None,
              'reason': 'python.org status `end-of-life`'}
    JOINS = {'version': '3.16', 'before': None, 'after': {'tier': 'supported'}, 'reason': 'python.org status `bugfix`'}

    @staticmethod
    def plan(changes: list[dict[str, Any]], latest: list[str], **parts: Any) -> dict[str, Any]:
        return dict({'title': 'a title', 'changes': changes, 'latest': latest, 'required': {'remove': [], 'add': []},
                     'notes': [], 'changed_files': ['README.md'], 'fingerprint': 'abc'}, **parts)

    def test_with_no_run_url_the_run_is_named_without_a_link(self) -> None:
        body = upv.describe_plan(self.plan([], ['3.15', '3.15']), ('success', []), '')
        intro = self.INTRO.replace('[Python Versions run](https://example.com/run)', 'Python Versions run')
        self.assertTrue(body.startswith(intro + '\n'), body[:200])

    def test_each_part_of_a_plan_is_said(self) -> None:
        plan = self.plan([self.LEAVES, self.JOINS], ['3.15', '3.16'], changed_files=['README.md', 'SECURITY.md'],
                         required={'remove': ['Compat Python 3.11'], 'add': ['Compat Python 3.16']},
                         notes=[{'kind': 'held', 'text': '3.17 waits for a stable build'}])
        self.assertEqual(upv.describe_plan(plan, ('success', []), 'https://example.com/run'), '\n'.join([
            self.INTRO, '', '| Version | Before | After | Why |', '|---|---|---|---|',
            '| `3.11` | supported | -- | python.org status `end-of-life` |',
            '| `3.16` | -- | supported | python.org status `bugfix` |',
            '| `latest` | 3.15 | 3.16 | the newest supported CPython |', '',
            '**Before merging, edit rulesets 26179617 (`main`) and 29530731 (`develop`)** -- the workflow never edits '
            'them:', '- remove `Compat Python 3.11`', '- add `Compat Python 3.16`', '',
            'Not done here:', '- 3.17 waits for a stable build', '', f'{self.AUDIT}: passed on this tree.', '',
            'Regenerated: `README.md`, `SECURITY.md`.']))
        self.assertEqual(upv.commit_message(plan), '\n'.join([
            'a title', '', '- 3.11 leaves CI (python.org status `end-of-life`)',
            '- 3.16 joins CI (python.org status `bugfix`)', '- latest: 3.15 -> 3.16', '',
            'Recomputed by .github/workflows/cron-python-versions.yml.', '', f'{upv.TRAILER}: abc', '']))
        self.assertEqual(upv.render_report(plan, {'UPDATE': 'success', 'CHANGED': 'false'}), ('\n'.join([
            '### Python Versions', '', '- Versions moved:',
            '  - `3.11`: supported -> -- (python.org status `end-of-life`)',
            '  - `3.16`: -- -> supported (python.org status `bugfix`)', '  - `latest`: 3.15 -> 3.16',
            '- Regenerated: `README.md`, `SECURITY.md`',
            '- Rulesets 26179617 (`main`) and 29530731 (`develop`), by hand: remove `Compat Python 3.11`',
            '- Rulesets 26179617 (`main`) and 29530731 (`develop`), by hand: add `Compat Python 3.16`',
            '- held: 3.17 waits for a stable build', '- Audit: not run',
            '- Pull request: none needed, as nothing changed', '']), False))

    def test_only_what_moved_is_said_and_the_audit_names_15_failures(self) -> None:
        for changes, latest, row in (
                ([], ['3.15', '3.16'], '| `latest` | 3.15 | 3.16 | the newest supported CPython |'),
                ([self.JOINS], ['3.15', '3.15'], '| `3.16` | -- | supported | python.org status `bugfix` |')):
            with self.subTest(row=row):
                body = upv.describe_plan(self.plan(changes, latest), ('success', []), 'https://example.com/run')
                self.assertIn(f'\n\n| Version | Before | After | Why |\n|---|---|---|---|\n{row}\n\nRulesets ', body)
        self.assertNotIn('latest', upv.commit_message(self.plan([self.JOINS], ['3.15', '3.15'])))
        removed = self.plan([], ['3.15', '3.15'], required={'remove': ['Compat Python 3.11'], 'add': []})
        self.assertIn('the workflow never edits them:\n- remove `Compat Python 3.11`\n\nAudit ',
                      upv.describe_plan(removed, ('success', []), 'https://example.com/run'))
        failures = [f'tests.t{number}' for number in range(16)]
        for count, rest in ((15, []), (16, ["- and 1 more; see the run's log"])):
            with self.subTest(count=count):
                body = upv.describe_plan(self.plan([], ['3.15', '3.15']), ('failure', failures[:count]),
                                         'https://example.com/run')
                self.assertEqual(body, '\n'.join([
                    self.INTRO, '', 'Rulesets 26179617 (`main`) and 29530731 (`develop`) need no edit: their required '
                    'contexts are unchanged.', '', f'{self.AUDIT}: **failure** on this tree; finish the hand edits on '
                    'this branch -- the next run keeps commits that are not its own.',
                    *(f'- `tests.t{number}`' for number in range(15)), *rest, '', 'Regenerated: `README.md`.']))

    def test_the_description_takes_the_placeholders_line(self) -> None:
        """Under the template's heading, in place of its placeholder line."""
        checkout()
        body = upv.fill_template((ROOT / upv.TEMPLATE).read_text(encoding='utf-8'), 'A description.', 'success')
        self.assertIn('### Description of Your *Pull Request* and Other Information\n\nA description.\n', body)
        self.assertIn('`python -m pytest tests` passes, and a test case covers the change -- not run; the audit '
                      'passed (below)', body)
        self.assertNotIn('Explanation of your *pull request*', body)

    def test_a_template_without_the_placeholder_ends_with_the_description(self) -> None:
        self.assertEqual(upv.fill_template('- [ ] `ci`\n\n', 'A description.', 'success'),
                         '- [x] `ci`\n\nA description.\n')

    def test_a_title_of_up_to_100_characters_is_kept(self) -> None:
        for size, fits in ((100, True), (101, False)):
            latest = 'x' * (size - len('ci(python): latest moves to  (#162)'))
            with self.subTest(size=size):
                self.assertEqual(upv.title_of([], ('3.15', latest)),
                                 f'ci(python): latest moves to {latest} (#162)' if fits else
                                 'ci(python): update the Python versions (#162)')


class TestTheVersionFile(unittest.TestCase):
    """The file is rewritten line by line, and only where an entry changed."""

    VERSIONS = {'cpython': {'3.11': {'tier': 'supported'}, '3.12': {'tier': 'supported'},
                            '3.13': {'tier': 'supported'}, '3.14': {'tier': 'supported'},
                            '3.15': {'tier': 'supported'}},
                'pypy': {'pypy3.11': {'tier': 'ktlo'}, 'pypy3.12': {'tier': 'supported'}}}

    def test_unchanged_is_byte_for_byte(self) -> None:
        """In LF and in CRLF, ending in a line ending or not (#319)."""
        crlf = TIER_TEXT.replace('\n', '\r\n')
        texts = {'LF': TIER_TEXT, 'CRLF': crlf, 'LF, no final newline': TIER_TEXT.removesuffix('\n'),
                 'CRLF, no final newline': crlf.removesuffix('\r\n')}
        for label, text in texts.items():
            with self.subTest(file=label):
                self.assertEqual(upv.render_tier_file(text, '3.15', self.VERSIONS), text)

    def test_a_version_written_after_a_last_line_without_an_ending_gives_it_its_blocks(self) -> None:
        """The last line takes its block's line ending, LF or CRLF, as the new version's line does (#319)."""
        versions = dict(self.VERSIONS, pypy=dict(self.VERSIONS['pypy'], **{'pypy3.13': {'tier': 'supported'}}))
        for ending in ('\n', '\r\n'):
            text = TIER_TEXT.replace('\n', ending)
            with self.subTest(ending=ending):
                self.assertEqual(upv.render_tier_file(text.removesuffix(ending), '3.15', versions),
                                 f'{text}"pypy3.13" = {{ tier = "supported" }}{ending}')

    def test_a_change_keeps_every_other_line_and_the_changed_lines_comment(self) -> None:
        versions = copy.deepcopy(self.VERSIONS)
        del versions['cpython']['3.11']
        versions['cpython']['3.12'] = {'tier': 'gone'}
        rendered = upv.render_tier_file(TIER_TEXT, '3.15', versions)
        self.assertEqual(rendered, TIER_TEXT.replace('"3.11" = { tier = "supported" }\n', '').replace(
            '"3.12" = { tier = "supported" } # kept', '"3.12" = { tier = "gone" } # kept'))

    def test_a_kept_stray_entry_and_a_missing_table_are_refused_by_name(self) -> None:
        """pypy3.12, below a comment, is outside the block rewritten and kept, so the file written would list it
        twice: that is refused as the entry outside its block, naming the file."""
        stray = TIER_TEXT.replace('[versions.pypy]\n', '[versions.pypy]\n# a comment in the block\n')
        outside = f'{upv.TIER_FILE}: a version entry sits outside the line block below its table'
        tables = f"{upv.TIER_FILE} has tables for ['cpython', 'pypy'], not ['cpython', 'graalpy', 'pypy']"
        for text, versions, reason in ((stray, self.VERSIONS, outside),
                                       (TIER_TEXT, dict(self.VERSIONS, graalpy={}), tables)):
            with self.subTest(text=text[-60:]):
                with self.assertRaisesRegex(ValueError, f'^{re.escape(reason)}$') as caught:
                    upv.render_tier_file(text, '3.15', versions)
                if text is stray:
                    self.assertIsInstance(caught.exception.__cause__, tomllib.TOMLDecodeError)

    def test_a_latest_line_it_cannot_rewrite_is_refused_by_name_where_latest_moves(self) -> None:
        """Single quotes, or no spaces round ``=``, are TOML but no line it rewrites: kept while latest stays, and
        refused, naming the line it looks for, once latest moves (#319)."""
        refusal = f'{upv.TIER_FILE} has no line spelt latest = "<version>" to write 3.14 on'
        for spelling in ("latest = '3.15'", 'latest="3.15"'):
            text = TIER_TEXT.replace('latest = "3.15"', spelling)
            with self.subTest(spelling=spelling):
                self.assertEqual(upv.render_tier_file(text, '3.15', self.VERSIONS), text)
                with self.assertRaisesRegex(ValueError, f'^{re.escape(refusal)}$'):
                    upv.render_tier_file(text, '3.14', self.VERSIONS)

    def test_a_moved_latest_keeps_what_follows_it_on_its_line(self) -> None:
        """What follows the version on the ``latest`` line, a comment here, stays when the version is rewritten."""
        text = TIER_TEXT.replace('latest = "3.15"\n', 'latest = "3.15"  # the newest bugfix branch\n')
        self.assertEqual(upv.render_tier_file(text, '3.14', self.VERSIONS),
                         text.replace('latest = "3.15"  #', 'latest = "3.14"  #'))

    def test_an_entry_left_outside_its_block_is_refused_by_name(self) -> None:
        """pypy3.13 replaces pypy3.12, whose line below a comment is outside the block rewritten: the file
        written would list both."""
        stray = TIER_TEXT.replace('[versions.pypy]\n', '[versions.pypy]\n# a comment in the block\n')
        versions = dict(self.VERSIONS, pypy={'pypy3.13': {'tier': 'supported'}})
        with self.assertRaisesRegex(ValueError, f'^{re.escape(upv.TIER_FILE)}: a version entry sits outside the line '
                                                'block below its table$'):
            upv.render_tier_file(stray, '3.15', versions)


class TestTheProse(unittest.TestCase):
    """A sentence or list the rewriters cannot rewrite is a problem, said by its exact text, and the text is
    left as it was: never a silent skip."""

    CLAIM = upv.CLAIMS['README.md'][0]
    SENTENCE = f'CI tests CPython 3.11{chr(0x2013)}3.15 and PyPy 3.11 and 3.12.'
    CLASSIFIERS = '    "Programming Language :: Python :: 3.11",\n    "Programming Language :: Python :: 3.12",\n'
    BUG_LINE = 'Python Version: [e.g. 3.15, 3.13, 3.11]\n'

    def test_a_sentence_it_cannot_rewrite_is_a_problem(self) -> None:
        self.assertEqual(upv.apply_claims(self.SENTENCE, [self.CLAIM], FACTS), (self.SENTENCE, []))
        pattern = f'`{self.CLAIM.pattern}`'
        gap = dict(FACTS, supported=['3.11', '3.13'])
        cases = {
            'reworded': (self.SENTENCE.replace('CI tests', 'CI runs'), FACTS, f'{pattern} matches 0 times'),
            'doubled': (f'{self.SENTENCE}\n{self.SENTENCE}\n', FACTS, f'{pattern} matches 2 times'),
            'the PyPy list wrapped': (self.SENTENCE.replace('3.11 and 3.12.', '3.11 and\n3.12.'), FACTS,
                                      f'{pattern} group 3 spans a line break'),
            'a span with a gap': (self.SENTENCE, gap, f'{pattern} cannot state a list that is empty or has a gap'),
        }
        for label, (text, facts, problem) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(upv.apply_claims(text, [self.CLAIM], facts), (text, [problem]))

    def test_each_claim_is_rewritten_in_place_past_one_it_cannot_rewrite(self) -> None:
        """A value of another length moves no group after it, and a claim it cannot rewrite leaves the next to be."""
        facts = dict(FACTS, supported=['3.9', '3.10'], pypy=['pypy3.10'])
        rewritten = f'CI tests CPython 3.9{chr(0x2013)}3.10 and PyPy 3.10.'
        self.assertEqual(upv.apply_claims(self.SENTENCE, [self.CLAIM], facts), (rewritten, []))
        for claim, problem in ((upv.Claim('nowhere', lambda facts: ()), '`nowhere` matches 0 times'),
                               (upv.Claim('CI', lambda facts: None),
                                '`CI` cannot state a list that is empty or has a gap')):
            with self.subTest(claim=claim.pattern):
                self.assertEqual(upv.apply_claims(self.SENTENCE, [claim, self.CLAIM], facts), (rewritten, [problem]))

    def test_a_list_it_cannot_rewrite_is_a_problem(self) -> None:
        self.assertEqual(upv.rewrite_classifiers(self.CLASSIFIERS, FACTS)[1], [])
        self.assertEqual(upv.rewrite_bug_template(self.BUG_LINE, FACTS), (self.BUG_LINE, []))
        split = self.CLASSIFIERS.replace(',\n', ',\n    "Typing :: Typed",\n', 1)
        classifiers, bug_line = 'the version classifiers are not one run of lines', 'the Python Version line matches'
        for rewrite, text, problem in ((upv.rewrite_classifiers, 'x\n', classifiers),
                                       (upv.rewrite_classifiers, split, classifiers),
                                       (upv.rewrite_classifiers,
                                        split + '    "Programming Language :: Python :: 3.13",\n', classifiers),
                                       (upv.rewrite_bug_template, 'x\n', f'{bug_line} 0 times'),
                                       (upv.rewrite_bug_template, self.BUG_LINE * 2, f'{bug_line} 2 times')):
            with self.subTest(rewrite=rewrite.__name__, text=text):
                self.assertEqual(rewrite(text, FACTS), (text, [problem]))

    def test_each_files_problems_are_reported(self) -> None:
        """:func:`regenerate` returns its claims' problems and each rewriter's."""
        for path, problem in (('README.md', f'`{self.CLAIM.pattern}` matches 0 times'),
                              ('pyproject.toml', 'the version classifiers are not one run of lines'),
                              ('.github/ISSUE_TEMPLATE/bug_report.md', 'the Python Version line matches 0 times')):
            with self.subTest(path=path):
                self.assertEqual(upv.regenerate(path, 'x\n', FACTS), ('x\n', [problem]))


@unittest.skipUnless(_workflows.HAS_YAML, _workflows.NO_YAML)
class TestTheCommands(_Tree):
    """The command line, in a scratch repository with a local ``origin`` and a stand-in ``gh``."""

    def setUp(self) -> None:
        super().setUp()
        if os.name == 'nt':  # pragma: no cover
            self.skipTest('the stand-in gh is a POSIX script')
        self.status('3.16', 'bugfix')
        self.build('3.16.0')
        self.saved = self.tmp / 'sources'
        self.saved.mkdir()
        self.save()
        bin_dir = self.tmp / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'gh.py').write_text(FAKE_GH, encoding='utf-8')
        launcher = bin_dir / 'gh'
        launcher.write_text(f'#!/bin/sh\nexec \'{sys.executable}\' "$(dirname "$0")/gh.py" "$@"\n', encoding='utf-8')
        launcher.chmod(0o755)
        self.state_path, self.log_path = self.tmp / 'gh-state.json', self.tmp / 'gh.log'
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': []}), encoding='utf-8')
        self.output = self.tmp / 'github-output'
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GITHUB_', 'GH_', 'GIT_'))}
        self.env.update(PATH=f'{bin_dir}{os.pathsep}{self.env.get("PATH", "")}', FAKE_GH_STATE=str(self.state_path),
                        FAKE_GH_LOG=str(self.log_path), GITHUB_REPOSITORY=REPO, GITHUB_OUTPUT=str(self.output),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', APP_SLUG='dictdumper-release',
                        APP_BOT_ID='369197073')
        self.origin = self.tmp / 'origin.git'
        self.git(self.tmp, 'init', '--quiet', '--bare', '-b', 'main', str(self.origin))
        self.git(self.root, 'init', '--quiet', '-b', 'main')
        # No automatic maintenance in either, nor receive-pack's after a push to origin: a detached
        # repack can outlive the test and race its cleanup (#192). test_git_repo_maintenance_off pins it.
        for repo in (self.origin, self.root):
            for key, value in (('maintenance.auto', 'false'), ('maintenance.autoDetach', 'false'),
                               ('gc.auto', '0'), ('gc.autoDetach', 'false')):
                self.git(repo, 'config', key, value)
        self.git(self.origin, 'config', 'receive.autogc', 'false')
        self.git(self.root, 'remote', 'add', 'origin', str(self.origin))
        self.git(self.root, 'add', '-A')
        self.git(self.root, 'commit', '--quiet', '-m', 'the tree')
        self.git(self.root, 'push', '--quiet', 'origin', 'main')

    def save(self) -> None:
        """The sources, as ``update --sources`` reads them from :attr:`saved`."""
        for name, source in upv.SOURCES.items():
            value = self.sources[name]
            (self.saved / source.filename).write_text(value if source.kind == 'text' else json.dumps(value),
                                                      encoding='utf-8')

    def versions_move(self) -> None:
        """3.11 reaches its end of life too, in the saved sources, so ``update`` proposes other versions."""
        self.status('3.11', 'end-of-life')
        self.save()

    def git(self, cwd: pathlib.Path, *argv: str) -> str:
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *argv],  # nosec: B603
                              cwd=cwd, env=self.env, capture_output=True, text=True, check=True, timeout=60).stdout

    def main(self, *argv: str, **env: str) -> tuple[int, str]:
        stdout = io.StringIO()
        with mock.patch.dict(os.environ, dict(self.env, **env), clear=True), contextlib.redirect_stdout(stdout):
            status = upv.main(list(argv), root=self.root)
        return status, stdout.getvalue()

    def outputs(self) -> dict[str, str]:
        text = self.output.read_text(encoding='utf-8') if self.output.exists() else ''
        self.output.unlink(missing_ok=True)
        return dict(line.split('=', 1) for line in text.splitlines())

    def gh_calls(self) -> list[list[str]]:
        if not self.log_path.exists():
            return []
        calls = [json.loads(line) for line in self.log_path.read_text(encoding='utf-8').splitlines()]
        self.log_path.unlink()
        return calls

    def update(self) -> tuple[int, str]:
        return self.main('update', '--sources', str(self.saved), '--out', str(self.tmp / 'proposal'),
                         '--proposal-branch', upv.BRANCH, '--github-output')

    def branch(self, message: str) -> None:
        """A commit on :data:`BRANCH` at ``origin``, on top of ``main``."""
        self.git(self.root, 'checkout', '--quiet', '-B', 'side', 'main')
        (self.root / 'side.txt').write_text(message, encoding='utf-8')
        self.git(self.root, 'add', 'side.txt')
        self.git(self.root, 'commit', '--quiet', '-m', message)
        self.git(self.root, 'push', '--quiet', '--force', 'origin', f'side:{upv.BRANCH}')
        self.git(self.root, 'checkout', '--quiet', 'main')

    def refs(self) -> dict[str, str]:
        """``origin``'s refs, by name."""
        return dict(line.split() for line in self.git(self.origin, 'for-each-ref',
                                                      '--format=%(refname) %(objectname)').splitlines())

    def proposal(self) -> str:
        """``update``'s proposal published, opening pull request #7, and ``main`` checked out again; its
        fingerprint."""
        status, printed = self.update()
        self.assertEqual(status, 0, printed)
        fingerprint = self.outputs()['fingerprint']
        status, printed = self.main('publish', str(self.tmp / 'proposal'))
        self.assertEqual(status, 0, printed)
        self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')
        return fingerprint

    def on_the_branch(self, *argv: str) -> str:
        """``git <argv>`` on :data:`BRANCH`'s tip at ``origin``, force-pushed there, and ``main`` checked out again;
        the new tip. ``argv`` may start with ``-c user.*`` settings, the committer."""
        self.git(self.root, 'fetch', '--quiet', 'origin', f'+refs/heads/{upv.BRANCH}:refs/heads/side')
        self.git(self.root, 'checkout', '--quiet', 'side')
        self.git(self.root, *argv)
        self.git(self.root, 'push', '--quiet', '--force', 'origin', f'side:{upv.BRANCH}')
        self.git(self.root, 'checkout', '--quiet', 'main')
        return self.git(self.origin, 'rev-parse', upv.BRANCH).strip()

    def amend(self, *identity: str) -> str:
        """A fix amended into :data:`BRANCH`'s tip, its message and author kept, committed under ``identity``, and
        force-pushed; its sha."""
        (self.root / 'fix.txt').write_text('fixed by hand\n', encoding='utf-8')
        self.git(self.root, 'add', 'fix.txt')
        return self.on_the_branch(*identity, 'commit', '--quiet', '--amend', '--no-edit')

    def move_main(self) -> None:
        """A commit on ``main`` at ``origin``."""
        self.commit('later')
        self.git(self.root, 'push', '--quiet', 'origin', 'main')

    def pre_receive(self, text: str) -> None:
        """``text`` as the scratch ``origin``'s ``pre-receive`` hook."""
        hook = self.origin / 'hooks' / 'pre-receive'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(text, encoding='utf-8')
        hook.chmod(0o755)

    def test_each_note_is_annotated_at_its_kinds_level(self) -> None:
        """A held version is a notice; a warning and a hand edit are warnings."""
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            upv.annotate([{'kind': 'held', 'text': 'a'}, {'kind': 'warning', 'text': 'b'},
                          {'kind': 'manual', 'text': 'c'}])
        self.assertEqual(stdout.getvalue(), '::notice title=Python versions::a\n'
                                            '::warning title=Python versions::b\n'
                                            '::warning title=Python versions::c\n')

    def test_update_annotates_the_plans_notes(self) -> None:
        with mock.patch.object(upv, 'annotate') as annotate:
            status, printed = self.update()
        self.assertEqual(status, 0, printed)
        annotate.assert_called_once_with(
            json.loads((self.tmp / 'proposal' / 'plan.json').read_text(encoding='utf-8'))['notes'])

    def test_update_writes_the_proposal_and_its_outputs(self) -> None:
        status, printed = self.update()
        self.assertEqual(status, 0, printed)
        outputs = self.outputs()
        self.assertEqual((outputs['changed'], outputs['publish']), ('true', 'true'))
        proposal = self.tmp / 'proposal'
        plan = json.loads((proposal / 'plan.json').read_text(encoding='utf-8'))
        self.assertEqual(outputs['fingerprint'], plan['fingerprint'])
        self.assertEqual(sorted(str(path.relative_to(proposal / 'files')) for path in (proposal / 'files').rglob('*')
                                if path.is_file()), sorted(plan['changed_files']))
        self.assertEqual(sorted(path.name for path in (proposal / 'sources').iterdir()),
                         sorted(source.filename for source in upv.SOURCES.values()))
        self.assertIn('3.16: -- -> supported (python.org status `bugfix`)', printed)
        self.assertIn('\nlatest: 3.15 -> 3.16\n', printed)
        self.assertNotIn('\n+++ b/', printed)  # no --diff, so no diff
        self.assertIn('rulesets 26179617 and 29530731: add Compat Python 3.16', printed)
        # No --write, so the tree is as it was.
        self.assertEqual((self.root / upv.TIER_FILE).read_text(encoding='utf-8'), TIER_TEXT)
        status, printed = self.main('update', '--sources', str(self.saved), '--write', '--diff')
        self.assertEqual(status, 0, printed)
        self.assertIn('\n+"3.16" = { tier = "supported" }\n', printed)
        self.assertIn('\n "3.15" = { tier = "supported" }\n', printed)  # a kept line, as context
        self.assertFalse(self.output.exists())  # no --github-output, so no outputs
        self.assertIn('"3.16"', (self.root / upv.TIER_FILE).read_text(encoding='utf-8'))

    def test_an_open_proposal_of_these_versions_is_not_pushed_again(self) -> None:
        self.update()
        fingerprint = self.outputs()['fingerprint']
        self.branch(f'ci(python): an earlier push\n\n{upv.TRAILER}: {fingerprint}')
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [5]}), encoding='utf-8')
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (0, 'false'), printed)
        self.assertIn('::notice title=Already proposed::', printed)
        # Closed, it is proposed afresh.
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': []}), encoding='utf-8')
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (0, 'true'), printed)
        self.assertIn('::notice title=Proposing afresh::', printed)

    def test_a_branch_holding_a_hand_commit_is_refused_while_open(self) -> None:
        self.branch('a hand edit')
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [5]}), encoding='utf-8')
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (1, 'false'), printed)
        self.assertIn(f'::error title=Not overwriting {upv.BRANCH}::', printed)

    def test_a_hand_commit_fails_nothing_when_nothing_changed(self) -> None:
        """With nothing to propose no ``pr`` would start, so a hand edit on the open branch refuses nothing."""
        self.assertEqual(self.main('update', '--sources', str(self.saved), '--write')[0], 0)
        self.branch('a hand edit')
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [5]}), encoding='utf-8')
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['changed']), (0, 'false'), printed)
        self.assertNotIn('latest:', printed)  # latest stays where it is
        self.assertNotIn('::error', printed)

    def test_the_branch_is_read_by_trailer_then_by_the_apps_committer(self) -> None:
        """#627: :func:`app_committer` is looked up, and the branch read again by it, only where the open pull
        request's branch holds one commit, whose trailer proposes something else; the error names what it proposes."""
        self.assertEqual(self.main('update', '--sources', str(self.saved), '--out', str(self.tmp / 'proposal'))[0], 0)
        fingerprint = json.loads((self.tmp / 'proposal' / 'plan.json').read_text(encoding='utf-8'))['fingerprint']
        bare, committed = mock.call(self.root, upv.BRANCH), mock.call(self.root, upv.BRANCH, committer='a@b.invalid')
        other = 'fedcba9876543210'
        for committer, reads, opened, status, publish, calls in (
                ('a@b.invalid', [None], [], 0, 'true', [bare]),
                ('a@b.invalid', [[other]], [], 0, 'true', [bare]),
                ('a@b.invalid', [[fingerprint]], ['7'], 0, 'false', [bare]),
                ('a@b.invalid', [[None, other]], ['7'], 1, 'false', [bare]),
                ('a@b.invalid', [[other], [None]], ['7'], 1, 'false', [bare, committed]),
                ('a@b.invalid', [[other], [other]], ['7'], 0, 'true', [bare, committed]),
                (None, [[other]], ['7'], 0, 'true', [bare])):
            with self.subTest(committer=committer, reads=reads, opened=opened):
                read = mock.Mock(side_effect=reads)
                lookup = mock.Mock(return_value=committer)
                with mock.patch.object(upv, 'app_committer', lookup), mock.patch.object(upv, 'proposed', read):
                    with mock.patch.object(upv, 'open_pull_requests', return_value=opened):
                        found, printed = self.update()
                self.assertEqual(found, status, printed)
                self.assertEqual(self.outputs()['publish'], publish)
                self.assertEqual(read.call_args_list, calls)
                self.assertEqual(lookup.call_count, int(reads[0] == [other] and bool(opened)))
                if status:
                    self.assertIn(f'and proposes {other}, not these versions', printed)

    def test_the_proposals_read_from_the_branch(self) -> None:
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertIsNone(upv.ahead(self.root, upv.BRANCH))
            self.branch(f'one\n\n{upv.TRAILER}: abc')
            tip, held = upv.ahead(self.root, upv.BRANCH)
        self.assertEqual((len(tip), held), (40, ['abc']))
        self.assertFalse(upv.foreign(held))
        self.assertTrue(upv.foreign(['abc', 'def']))
        self.assertTrue(upv.foreign([None]))

    def commit(self, name: str) -> None:
        (self.root / f'{name}.txt').write_text(name, encoding='utf-8')
        self.git(self.root, 'add', f'{name}.txt')
        self.git(self.root, 'commit', '--quiet', '-m', name)

    def test_a_merge_of_base_into_the_branch_is_left_out(self) -> None:
        """GitHub's "Update branch", or ``git merge main``, is neither a proposal nor a hand edit, and the proposal
        under it is kept; a merge of the branch's own commits is a hand edit, and counts."""
        self.branch(f'one\n\n{upv.TRAILER}: abc')
        self.commit('later')
        self.git(self.root, 'push', '--quiet', 'origin', 'main')
        self.git(self.root, 'checkout', '--quiet', 'side')
        self.git(self.root, 'merge', '--quiet', '--no-ff', '--no-edit', 'main')
        self.git(self.root, 'push', '--quiet', 'origin', f'side:{upv.BRANCH}')
        with mock.patch.dict(os.environ, self.env, clear=True):
            _, held = upv.ahead(self.root, upv.BRANCH)
        self.assertEqual(held, ['abc'])
        self.assertFalse(upv.foreign(held))
        self.git(self.root, 'checkout', '--quiet', '-b', 'topic')
        self.commit('topic')
        self.git(self.root, 'checkout', '--quiet', 'side')
        self.commit('own')
        self.git(self.root, 'merge', '--quiet', '--no-ff', '--no-edit', 'topic')
        self.git(self.root, 'push', '--quiet', 'origin', f'side:{upv.BRANCH}')
        self.git(self.root, 'checkout', '--quiet', 'main')
        with mock.patch.dict(os.environ, self.env, clear=True):
            _, held = upv.ahead(self.root, upv.BRANCH)
        self.assertCountEqual(held, ['abc', None, None, None])

    def test_a_commit_another_email_committed_proposes_nothing(self) -> None:
        """#627: by committer, a commit carrying the trailer that another email committed proposes nothing, so the
        branch holds one the workflow did not make."""
        self.branch(f'one\n\n{upv.TRAILER}: abc')
        for committer, held in ((None, ['abc']), ('t@example.com', ['abc']), ('maintainer@example.invalid', [None])):
            with self.subTest(committer=committer), mock.patch.dict(os.environ, self.env, clear=True):
                _, found = upv.ahead(self.root, upv.BRANCH, committer=committer)
                self.assertEqual(found, held)
                self.assertEqual(upv.foreign(found), committer == 'maintainer@example.invalid')

    def rewrite_holds_the_branch(self, rewrite: Callable[[], str]) -> None:
        """The proposal's commit re-committed by ``rewrite`` under another committer, its trailer and author kept:
        with the versions unchanged, ``update`` says it is already proposed, looking nothing up and pushing nothing;
        once they move, ``update`` fails, ``publish`` refuses too, and the branch stays (#627)."""
        fingerprint = self.proposal()
        tip = rewrite()
        self.assertEqual(upv.proposal_of(self.git(self.origin, 'log', '-1', '--format=%B', tip)), fingerprint)
        author, committer = self.git(self.origin, 'log', '-1', '--format=%ae%n%ce', tip).split()
        self.assertEqual(author, APP_EMAIL)
        self.assertNotEqual(committer, APP_EMAIL)
        before = self.refs()
        self.gh_calls()
        status, printed = self.update()
        outputs = self.outputs()
        self.assertEqual((status, outputs['changed'], outputs['publish']), (0, 'true', 'false'), printed)
        self.assertIn(f'::notice title=Already proposed::{upv.BRANCH} already proposes these versions', printed)
        self.assertNotIn('::error', printed)
        self.assertNotIn(LOOKUP, self.gh_calls())
        self.versions_move()
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (1, 'false'), printed)
        self.assertIn(f'::error title=Not overwriting {upv.BRANCH}::it holds commits this workflow did not make and '
                      f'proposes {fingerprint}, not these versions', printed)
        status, printed = self.main('publish', str(self.tmp / 'proposal'))
        self.assertEqual(status, 1, printed)
        self.assertIn(f'::error title=Not overwriting {upv.BRANCH}::', printed)
        self.assertEqual(self.refs(), before)
        self.assertEqual(before[f'refs/heads/{upv.BRANCH}'], tip)

    def test_a_fix_amended_into_its_commit_holds_the_branch(self) -> None:
        self.rewrite_holds_the_branch(lambda: self.amend(*MAINTAINER))

    def test_a_web_ui_amend_holds_the_branch(self) -> None:
        """GitHub commits what its web UI writes as ``GitHub <noreply@github.com>``, which is not the App."""
        self.rewrite_holds_the_branch(lambda: self.amend(*GITHUB_COMMITTER))

    def test_an_update_with_rebase_holds_the_branch(self) -> None:
        """GitHub's "Update with rebase" re-commits the proposal onto a moved ``main`` under whoever clicks it, not
        the App, with no hand edit."""
        def rebase() -> str:
            self.move_main()
            return self.on_the_branch(*MAINTAINER, 'rebase', '--quiet', 'main')
        self.rewrite_holds_the_branch(rebase)

    def test_githubs_update_branch_merge_is_still_left_out(self) -> None:
        """Committed by ``noreply@github.com``, not the App, but a merge of ``main`` is neither a proposal nor a hand
        edit, by its parents, where the branch is read by the App's committer too (#627)."""
        self.proposal()
        self.move_main()
        self.on_the_branch(*GITHUB_COMMITTER, 'merge', '--quiet', '--no-ff', '--no-edit', 'main')
        status, printed = self.update()
        outputs = self.outputs()
        self.assertEqual((status, outputs['changed'], outputs['publish']), (0, 'true', 'false'), printed)
        self.assertIn('::notice title=Already proposed::', printed)
        self.versions_move()
        self.gh_calls()
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (0, 'true'), printed)
        self.assertNotIn('::error', printed)
        self.assertIn(LOOKUP, self.gh_calls())
        status, printed = self.main('publish', str(self.tmp / 'proposal'))
        self.assertEqual(status, 0, printed)
        self.assertIn('::notice title=Updated the proposal::pull request #7\n', printed)

    def test_its_own_commit_is_recognised_by_its_trailer_and_the_apps_committer(self) -> None:
        """``detect`` has no App token, so ``update`` reads the App's committer from the bot's user id (#627)."""
        self.proposal()
        self.assertEqual(self.git(self.origin, 'log', '-1', '--format=%cn <%ce>', upv.BRANCH),
                         f'dictdumper-release[bot] <{APP_EMAIL}>\n')
        self.versions_move()
        self.gh_calls()
        status, printed = self.update()
        outputs = self.outputs()
        self.assertEqual((status, outputs['changed'], outputs['publish']), (0, 'true', 'true'), printed)
        self.assertNotIn('::error', printed)
        self.assertIn(LOOKUP, self.gh_calls())

    def test_a_failed_bot_lookup_fails_update_only_where_a_commit_needs_it(self) -> None:
        """No branch, or one that proposes these versions, needs no committer, so ``gh api`` failing fails nothing
        there; under its one commit proposing something else it fails the run by name (#627)."""
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [], 'refused': [LOOKUP[:2]]}), encoding='utf-8')
        self.proposal()
        self.gh_calls()
        status, printed = self.update()
        self.assertEqual((status, self.outputs()['publish']), (0, 'false'), printed)
        self.assertIn('::notice title=Already proposed::', printed)
        self.assertNotIn(LOOKUP, self.gh_calls())
        self.versions_move()
        status, printed = self.update()
        self.assertEqual(status, 1, printed)
        self.assertIn('::error title=Cannot update the Python versions::RuntimeError: gh api user/369197073 exited 1: '
                      'stand-in gh refuses api user/369197073', printed)

    def test_the_open_pull_requests_are_this_repositorys_into_base(self) -> None:
        """Listed by the repository, the bot's branch, the base and the state, a fork's branch of that name left
        out: no other pull request into ``main`` is the bot's to edit."""
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [5]}), encoding='utf-8')
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(upv.open_pull_requests(upv.BRANCH), ['5'])
        self.assertEqual(self.gh_calls(), [
            ['pr', 'list', '--repo', REPO, '--head', 'bot/python-versions', '--base', 'main', '--state', 'open',
             '--json', 'number,isCrossRepository', '--jq', '.[] | select(.isCrossRepository | not) | .number']])

    def test_publish_pushes_the_branch_and_opens_then_updates_its_pull_request(self) -> None:
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.assertEqual(self.main('body', proposal, '--audit-outcome', 'success',
                                   '--run-url', 'https://example.com/run')[0], 0)
        self.gh_calls()
        status, printed = self.main('publish', proposal)
        self.assertEqual(status, 0, printed)
        calls = self.gh_calls()
        # No branch yet, so nothing to recreate: one list, then the create.
        self.assertEqual([call[:2] for call in calls], [['pr', 'list'], ['pr', 'create']])
        title = json.loads((self.tmp / 'proposal' / 'plan.json').read_text(encoding='utf-8'))['title']
        body = str(self.tmp / 'proposal' / 'pr-body.md')
        self.assertEqual(calls[-1], ['pr', 'create', '--repo', REPO, '--base', upv.BASE, '--head', upv.BRANCH,
                                     '--title', title, '--body-file', body])
        self.assertIn(f'::notice title=Opened the proposal::https://github.com/{REPO}/pull/7\n', printed)
        log = self.git(self.origin, 'log', '-1', '--format=%an <%ae>%n%B', upv.BRANCH)
        self.assertTrue(log.startswith('dictdumper-release[bot] <369197073+dictdumper-release[bot]@users.noreply'
                                       '.github.com>\nci(python): 3.16 joins CI'), log)
        self.assertEqual(upv.proposal_of(log), json.loads((self.tmp / 'proposal' / 'plan.json').read_text(
            encoding='utf-8'))['fingerprint'])
        self.assertEqual(self.git(self.origin, 'rev-parse', 'main'), self.git(self.root, 'rev-parse', 'HEAD~1'))
        # Again, on the same tree with its pull request open: an edit, not a second pull request.
        self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')
        status, printed = self.main('publish', proposal)
        self.assertEqual(status, 0, printed)
        calls = self.gh_calls()
        self.assertEqual([call[:2] for call in calls], [['pr', 'list'], ['pr', 'list'], ['pr', 'edit']])
        self.assertEqual(calls[-1], ['pr', 'edit', '7', '--repo', REPO, '--title', title, '--body-file', body])
        self.assertIn('::notice title=Updated the proposal::pull request #7\n', printed)
        # A checkout already holding the proposal commits nothing.
        status, printed = self.main('publish', proposal)
        self.assertEqual((status, self.gh_calls()), (0, []))
        self.assertIn('::notice title=Nothing to propose::', printed)

    def test_publish_leaves_out_a_bot_id_that_is_no_user_id(self) -> None:
        """Unset, empty as the workflow passes an unset ``RELEASE_APP_BOT_ID``, or not a number."""
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        del self.env['APP_BOT_ID']
        for env in ({}, {'APP_BOT_ID': ''}, {'APP_BOT_ID': 'Iv23example'}):
            with self.subTest(bot_id=env.get('APP_BOT_ID')):
                status, printed = self.main('publish', proposal, **env)
                self.assertEqual(status, 0, printed)
                self.assertEqual(self.git(self.origin, 'rev-parse', upv.BRANCH),
                                 self.git(self.root, 'rev-parse', 'HEAD'), "not this run's commit")
                self.assertEqual(self.git(self.origin, 'log', '-1', '--format=%an <%ae>', upv.BRANCH),
                                 'dictdumper-release[bot] <dictdumper-release[bot]@users.noreply.github.com>\n')
                self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')

    def test_publish_recreates_a_branch_whose_pull_request_closed(self) -> None:
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        self.branch('a hand edit, merged or closed since')
        status, printed = self.main('publish', proposal)
        self.assertEqual(status, 0, printed)
        self.assertIn(f'::notice title=Recreating {upv.BRANCH}::', printed)
        self.assertEqual([call[:2] for call in self.gh_calls()], [['pr', 'list'], ['pr', 'list'], ['pr', 'create']])
        # The hand edit is gone: the branch is one commit on main.
        main = self.git(self.origin, 'rev-parse', 'main')
        self.assertEqual(self.git(self.origin, 'rev-parse', f'{upv.BRANCH}~1'), main)
        self.assertNotIn('side.txt', self.git(self.origin, 'ls-tree', '--name-only', upv.BRANCH))

    def test_publish_recreates_a_branch_a_workflows_refusal_stops_moving(self) -> None:
        """Its pull request open, a push refused for the workflows permission deletes the branch under the lease and
        pushes it afresh, which closes that pull request, so a new one opens."""
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        self.assertEqual(self.main('publish', proposal)[0], 0)
        tip = self.git(self.origin, 'rev-parse', upv.BRANCH).strip()
        self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')
        script = self.tmp / 'pre-receive.py'
        script.write_text(REFUSING_HOOK, encoding='utf-8')
        self.pre_receive(f"#!/bin/sh\nexec '{sys.executable}' '{script}' '{upv.BRANCH}' '{self.state_path}'\n")
        self.gh_calls()
        with mock.patch.object(upv, 'git', wraps=upv.git) as git:
            # Another date, so this run's commit is not the branch's and the push would move it.
            status, printed = self.main('publish', proposal, GIT_COMMITTER_DATE='2001-01-01T00:00:00Z')
        self.assertEqual(status, 0, printed)
        self.assertIn(f'::warning title=Recreating {upv.BRANCH}::', printed)
        lease = f'--force-with-lease=refs/heads/{upv.BRANCH}:'
        self.assertEqual([call.args[1:] for call in git.call_args_list if call.args[1] == 'push'], [
            ('push', lease + tip, 'origin', f'HEAD:refs/heads/{upv.BRANCH}'),
            ('push', lease + tip, 'origin', f':refs/heads/{upv.BRANCH}'),
            ('push', lease, 'origin', f'HEAD:refs/heads/{upv.BRANCH}')])
        self.assertEqual([call[:2] for call in self.gh_calls()], [['pr', 'list'], ['pr', 'list'], ['pr', 'create']])
        self.assertEqual(self.git(self.origin, 'rev-parse', upv.BRANCH), self.git(self.root, 'rev-parse', 'HEAD'))
        self.assertEqual(self.git(self.origin, 'rev-parse', f'{upv.BRANCH}~1'),
                         self.git(self.origin, 'rev-parse', 'main'))

    def test_publish_fails_on_any_other_refused_push(self) -> None:
        """A push refused for anything but the workflows permission fails the run, and no pull request is
        listed, edited or opened."""
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        self.pre_receive(STALE_HOOK)
        self.gh_calls()
        status, printed = self.main('publish', proposal)
        self.assertEqual(status, 1, printed)
        self.assertIn('RuntimeError: git push exited 1', printed)
        self.assertEqual(self.gh_calls(), [])

    def test_publish_fails_on_any_other_refused_push_to_the_open_branch(self) -> None:
        """The branch there with its pull request open, a push refused for anything but the workflows permission
        fails the run too: the branch is not deleted and pushed afresh, which would close that pull request."""
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        self.assertEqual(self.main('publish', proposal)[0], 0)
        tip = self.git(self.origin, 'rev-parse', upv.BRANCH)
        self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')
        self.pre_receive(STALE_HOOK)
        self.gh_calls()
        # Another date, so this run's commit is not the branch's and the push would move it.
        status, printed = self.main('publish', proposal, GIT_COMMITTER_DATE='2001-01-01T00:00:00Z')
        self.assertEqual(status, 1, printed)
        self.assertIn('RuntimeError: git push exited 1', printed)
        self.assertNotIn('Recreating', printed)
        self.assertEqual([call[:2] for call in self.gh_calls()], [['pr', 'list']])
        self.assertEqual(self.git(self.origin, 'rev-parse', upv.BRANCH), tip)
        self.assertEqual(json.loads(self.state_path.read_text(encoding='utf-8'))['open'], [7])

    def test_publish_fails_where_gh_fails(self) -> None:
        """A ``gh pr create`` or ``gh pr edit`` that exits non-zero fails the run, rather than reading as a pull
        request opened at an empty URL, or one updated."""
        self.update()
        proposal = str(self.tmp / 'proposal')
        self.main('body', proposal, '--audit-outcome', 'success')
        for command, state, notice in (('pr create', {'open': []}, 'Opened the proposal'),
                                       ('pr edit', {'open': [7]}, 'Updated the proposal')):
            with self.subTest(command=command):
                self.state_path.write_text(json.dumps(dict(state, repo=REPO, refused=[command.split()])),
                                           encoding='utf-8')
                status, printed = self.main('publish', proposal)
                self.assertEqual(status, 1, printed)
                self.assertIn(f'::error title=Cannot publish the Python versions::RuntimeError: gh {command} exited 1: '
                              f'stand-in gh refuses {command}', printed)
                self.assertNotIn(notice, printed)
                self.assertEqual(self.gh_calls()[-1][:2], command.split())
                self.git(self.root, 'reset', '--quiet', '--hard', 'HEAD~1')

    def test_publish_refuses_a_hand_commit_and_a_file_it_does_not_write(self) -> None:
        self.update()
        proposal = self.tmp / 'proposal'
        self.branch('a hand edit')
        self.state_path.write_text(json.dumps({'repo': REPO, 'open': [5]}), encoding='utf-8')
        status, printed = self.main('publish', str(proposal))
        self.assertEqual(status, 1, printed)
        self.assertIn(f'::error title=Not overwriting {upv.BRANCH}::', printed)
        plan = json.loads((proposal / 'plan.json').read_text(encoding='utf-8'))
        for path in ('.github/workflows/unit-tests.yml', 'setup.py'):
            (proposal / 'plan.json').write_text(json.dumps(dict(plan, changed_files=[path])), encoding='utf-8')
            with self.subTest(path=path):
                status, printed = self.main('publish', str(proposal))
                self.assertEqual(status, 1)
                self.assertIn('::error title=Cannot publish the Python versions::ValueError', printed)
        (proposal / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
        status, printed = self.main('publish', str(proposal), APP_SLUG='not a slug')
        self.assertEqual(status, 1)
        self.assertIn("APP_SLUG 'not a slug' is not an App slug", printed)
        del self.env['APP_SLUG']
        status, printed = self.main('publish', str(proposal))
        self.assertEqual(status, 1)
        self.assertIn("APP_SLUG '' is not an App slug", printed)

    def test_body_needs_the_audit_outcome(self) -> None:
        """The workflow passes the audit step's outcome; a body without one would say an audit passed that never
        ran."""
        self.update()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
            self.main('body', str(self.tmp / 'proposal'), '--run-url', 'https://example.com/run')
        self.assertEqual(raised.exception.code, 2)
        self.assertIn('the following arguments are required: --audit-outcome', stderr.getvalue())
        self.assertFalse((self.tmp / 'proposal' / 'pr-body.md').exists())

    def test_body_with_no_run_url_names_the_run_without_a_link(self) -> None:
        self.update()
        status, printed = self.main('body', str(self.tmp / 'proposal'), '--audit-outcome', 'success')
        self.assertEqual(status, 0, printed)
        body = (self.tmp / 'proposal' / 'pr-body.md').read_text(encoding='utf-8')
        self.assertIn('The weekly Python Versions run recomputed', body)
        self.assertNotIn('[Python Versions run](', body)

    def test_an_audit_log_not_in_utf_8_is_still_read(self) -> None:
        self.update()
        log = self.tmp / 'audit.log'
        log.write_bytes(b'FAIL: test_x (tests.project.test_python_versions.TestY.test_x) caf\xe9\n')
        status, _ = self.main('body', str(self.tmp / 'proposal'), '--audit-outcome', 'failure',
                              '--audit-log', str(log), '--run-url', 'https://example.com/run')
        self.assertEqual(status, 0)
        self.assertIn('- `tests.project.test_python_versions.TestY.test_x`',
                      (self.tmp / 'proposal' / 'pr-body.md').read_text(encoding='utf-8'))

    def test_the_body_fills_the_template(self) -> None:
        self.update()
        log = self.tmp / 'audit.log'
        # A test failing in two subtests is one failure.
        log.write_text('FAIL: test_x (tests.project.test_python_versions.TestY.test_x) (case=1)\n'
                       'FAIL: test_x (tests.project.test_python_versions.TestY.test_x) (case=2)\n'
                       'ERROR: test_z (tests.project.test_requires_python_floor.TestW)\n', encoding='utf-8')
        summary = self.tmp / 'summary.md'
        status, _ = self.main('body', str(self.tmp / 'proposal'), '--audit-outcome', 'failure',
                              '--audit-log', str(log), '--run-url', 'https://example.com/run',
                              GITHUB_STEP_SUMMARY=str(summary))
        self.assertEqual(status, 0)
        body = (self.tmp / 'proposal' / 'pr-body.md').read_text(encoding='utf-8')
        # The run's summary is the title, then the body's description.
        title = json.loads((self.tmp / 'proposal' / 'plan.json').read_text(encoding='utf-8'))['title']
        written = summary.read_text(encoding='utf-8')
        self.assertTrue(written.startswith(f'## {title}\n\nThe weekly [Python Versions run](https://example.com/run) '),
                        written[:200])
        self.assertIn(written.removeprefix(f'## {title}\n\n').rstrip('\n'), body)
        self.assertIn('- [x] `ci`', body)
        self.assertEqual(body.count('- [x]'), 1)
        self.assertIn('`python -m pytest tests` passes, and a test case covers the change -- not run; the audit '
                      'failed (below)', body)
        self.assertNotIn('Explanation of your *pull request*', body)
        self.assertIn('| `3.16` | -- | supported | python.org status `bugfix` |', body)
        self.assertIn('**Before merging, edit rulesets 26179617 (`main`) and 29530731 (`develop`)**', body)
        self.assertIn('- add `Compat Python 3.16`', body)
        self.assertEqual(body.count('- `tests.project.test_python_versions.TestY.test_x`'), 1)
        self.assertIn('- `tests.project.test_requires_python_floor.TestW.test_z`', body)

    def test_the_report_names_what_became_of_the_proposal(self) -> None:
        self.update()
        plan = self.tmp / 'proposal' / 'plan.json'
        base = {'UPDATE': 'success', 'CHANGED': 'true', 'PUBLISH': 'true', 'AUDIT': 'success', 'APP': 'true',
                'ON_MAIN': 'true'}
        cases = (
            ({}, 'success', '- Pull request: the `pr` job opens or updates it'),
            ({'AUDIT': 'failure'}, 'warning', '- Audit: failure'),
            ({'APP': 'false'}, 'warning', '`vars.RELEASE_APP_CLIENT_ID` is unset'),
            ({'ON_MAIN': 'false'}, 'success', 'this run is not on `main`'),
            ({'PUBLISH': 'false'}, 'success', f'`{upv.BRANCH}` already proposes these versions'),
            ({'CHANGED': 'false', 'PUBLISH': 'false'}, 'success', 'none needed, as nothing changed'),
            ({'UPDATE': 'failure'}, 'success', 'as Recompute the Python versions failed'),
        )
        report = self.tmp / 'report' / 'report.md'
        for change, status, needle in cases:
            with self.subTest(change=change):
                self.assertEqual(self.main('report', str(plan), str(report), **dict(base, **change))[0], 0)
                self.assertEqual(self.outputs()['status'], status)
                text = report.read_text(encoding='utf-8')
                self.assertTrue(text.startswith('### Python Versions\n\n- Versions moved:\n  - `3.16`: -- -> '
                                                'supported (python.org status `bugfix`)\n  - `latest`: 3.15 -> 3.16\n'))
                self.assertIn('- Rulesets 26179617 (`main`) and 29530731 (`develop`), by hand: add '
                              '`Compat Python 3.16`', text)
                self.assertIn(needle, text)
        # Run by hand, with no $GITHUB_OUTPUT, it writes the report and no output.
        self.assertEqual(self.main('report', str(plan), str(report), GITHUB_OUTPUT='', **base)[0], 0)
        self.main('report', str(self.tmp / 'missing.json'), str(report), UPDATE='failure')
        self.assertEqual(self.outputs()['status'], 'success')
        self.assertIn('- Versions: not computed, as the job stopped first', report.read_text(encoding='utf-8'))
        manual = {'changes': [], 'latest': ['3.15', '3.15'], 'changed_files': [], 'required': {'add': [], 'remove': []},
                  'notes': [{'kind': 'manual', 'text': 'README.md: a problem'}]}
        text, warned = upv.render_report(manual, dict(base, CHANGED='false'))
        self.assertTrue(warned)
        self.assertIn('- Versions: unchanged\n- manual: README.md: a problem\n', text)

    def test_legs_read_through_no_output_of_the_script_are_one_error(self) -> None:
        """Each way the compatibility legs' matrix ends at no output of the script stops ``update`` by name."""
        path = self.root / upv.WORKFLOW_DIR / upv.REQUIRED_JOB[0]
        text = path.read_text(encoding='utf-8')
        read = 'compatibility: ${{ steps.read.outputs.compatibility }}'
        cases = {
            'a job output read through fromJSON': (read,
                                                   'compatibility: ${{ fromJSON(steps.read.outputs.compatibility) }}'),
            'a job output that is no expression': (read, 'compatibility: steps.read.outputs.compatibility'),
            'a step running another command': (f'run: {upv.SCRIPT_STEP}', 'run: python3 util/python_versions.py'),
        }
        for label, (old, new) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(text.count(old), 1)
                path.write_text(text.replace(old, new), encoding='utf-8')
                status, printed = self.main('update', '--sources', str(self.saved))
                self.assertEqual((status, printed), (1, '::error title=Cannot update the Python versions::ValueError: '
                                                        f'{" ".join(upv.REQUIRED_JOB)} names its legs from no matrix '
                                                        'the file writes\n'))

    def test_a_command_is_required(self) -> None:
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()):
            self.main()
        self.assertEqual(caught.exception.code, 2)

    def test_a_failure_is_one_error_and_exit_1(self) -> None:
        status, printed = self.main('update', '--sources', str(self.tmp / 'nowhere'))
        self.assertEqual(status, 1)
        self.assertRegex(printed, r'^::error title=Cannot update the Python versions::FileNotFoundError: ')
        status, printed = self.main('update', '--sources', str(self.saved), '--github-output', GITHUB_OUTPUT='')
        self.assertEqual(status, 1)
        self.assertIn('--github-output needs $GITHUB_OUTPUT', printed)


class TestTheGitAndGhChecks(unittest.TestCase):
    """git, ``git ls-remote`` and ``gh`` exiting non-zero, and a ``$GITHUB_REPOSITORY`` naming no repository, are
    each refused by name, with stand-ins for git and ``gh`` on ``PATH``. Unchecked, a failed git command would
    pass for done, and a failed ``gh pr create`` for a pull request opened at an empty URL."""

    def setUp(self) -> None:
        if os.name == 'nt':  # pragma: no cover
            self.skipTest('the stand-ins are POSIX scripts')
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-162-')
        self.addCleanup(scratch.cleanup)
        self.tmp = pathlib.Path(scratch.name)
        bin_dir = self.tmp / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'git.py').write_text(FAKE_GIT, encoding='utf-8')
        for name, text in (('git', f'#!/bin/sh\nexec \'{sys.executable}\' "$(dirname "$0")/git.py" "$@"\n'),
                           ('gh', '#!/bin/sh\necho "stand-in gh refuses $1 $2" >&2\nexit 3\n')):
            (bin_dir / name).write_text(text, encoding='utf-8')
            (bin_dir / name).chmod(0o755)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GITHUB_', 'GH_', 'GIT_'))}
        self.env['PATH'] = f'{bin_dir}{os.pathsep}{self.env.get("PATH", "")}'

    def environ(self, **env: str) -> Any:
        return mock.patch.dict(os.environ, dict(self.env, **env), clear=True)

    def test_a_failed_git_command_is_refused_by_name(self) -> None:
        """Where it is checked, as by default; unchecked, its exit status is the caller's to read."""
        with self.environ(FAKE_GIT_FAIL='rev-parse:3'):
            with self.assertRaisesRegex(RuntimeError, '^git rev-parse HEAD exited 3: stand-in git refuses rev-parse$'):
                upv.git(self.tmp, 'rev-parse', 'HEAD')
            self.assertEqual(upv.git(self.tmp, 'rev-parse', 'HEAD', check=False).returncode, 3)

    def test_a_failed_ls_remote_is_refused_by_name(self) -> None:
        """Exit status 2 is no such branch; any other, as 128 where ``origin`` cannot be read, fails the run."""
        with self.environ(FAKE_GIT_FAIL='ls-remote:128'):
            with self.assertRaisesRegex(RuntimeError, '^git ls-remote exited 128: stand-in git refuses ls-remote$'):
                upv.ahead(self.tmp, upv.BRANCH)
        with self.environ(FAKE_GIT_FAIL='ls-remote:2'):
            self.assertIsNone(upv.ahead(self.tmp, upv.BRANCH))

    def test_a_failed_gh_command_is_refused_by_name(self) -> None:
        with self.environ(), self.assertRaisesRegex(RuntimeError, '^gh pr create exited 3: stand-in gh refuses pr '
                                                                  'create$'):
            upv.gh('pr', 'create', '--repo', REPO)

    def test_a_repository_that_names_none_is_refused_by_name(self) -> None:
        for env in ({}, {'GITHUB_REPOSITORY': 'x'}, {'GITHUB_REPOSITORY': 'a/b/c'}):
            repo = env.get('GITHUB_REPOSITORY', '')
            with self.subTest(repo=repo), self.environ(**env):
                with self.assertRaisesRegex(RuntimeError, '^' + re.escape(f'$GITHUB_REPOSITORY {repo!r} names no '
                                                                          'repository') + '$'):
                    upv.repository()
        with self.environ(GITHUB_REPOSITORY=REPO):
            self.assertEqual(upv.repository(), REPO)


class TestTheAppCommitter(unittest.TestCase):
    """#627: the email the release App commits under, which ``publish`` builds from its slug and bot id and
    ``update``, with no App token, from the bot id alone, by ``gh``'s lookup of the bot's login."""

    def test_the_bot_id_names_the_noreply_email_and_its_absence_falls_back(self) -> None:
        self.assertEqual(upv.app_email('dictdumper-release', '42'),
                         '42+dictdumper-release[bot]@users.noreply.github.com')
        for bot_id in ('', 'x42'):
            with self.subTest(bot_id=bot_id):
                self.assertEqual(upv.app_email('dictdumper-release', bot_id),
                                 'dictdumper-release[bot]@users.noreply.github.com')

    def test_update_reads_the_bots_login_by_its_id(self) -> None:
        with mock.patch.dict(os.environ, {'APP_BOT_ID': '42'}):
            with mock.patch.object(upv, 'gh', return_value='dictdumper-release[bot]\n') as gh:
                self.assertEqual(upv.app_committer(), '42+dictdumper-release[bot]@users.noreply.github.com')
        self.assertEqual(gh.call_args_list, [mock.call('api', 'user/42', '--jq', '.login')])

    def test_with_no_bot_id_only_the_trailer_counts(self) -> None:
        """``vars.RELEASE_APP_BOT_ID`` unset reads as empty; nothing is looked up."""
        for bot_id in (None, '', 'abc'):
            with self.subTest(bot_id=bot_id), mock.patch.dict(os.environ), mock.patch.object(upv, 'gh') as gh:
                os.environ.pop('APP_BOT_ID', None)
                if bot_id is not None:
                    os.environ['APP_BOT_ID'] = bot_id
                self.assertIsNone(upv.app_committer())
                self.assertEqual(gh.call_args_list, [])

    def test_a_login_that_is_no_app_bot_is_refused_by_name(self) -> None:
        for login in ('octocat', '[bot]', 'a b[bot]', ''):
            with self.subTest(login=login), mock.patch.dict(os.environ, {'APP_BOT_ID': '42'}):
                with mock.patch.object(upv, 'gh', return_value=login + '\n'):
                    with self.assertRaisesRegex(ValueError,
                                                '^' + re.escape(f'user 42 is {login!r}, not an App bot') + '$'):
                        upv.app_committer()


class TestFetching(unittest.TestCase):
    """:func:`fetch`, with :mod:`requests` stood in for."""

    def test_fetch_retries_then_names_the_source(self) -> None:
        calls = []

        class Response:  # pylint: disable=too-few-public-methods
            content = b'{}'

            @staticmethod
            def raise_for_status() -> None:
                calls.append('status')
                if len(calls) < 2:
                    raise OSError('503')

        requests = mock.Mock(get=mock.Mock(return_value=Response()))
        with mock.patch.dict(sys.modules, requests=requests), mock.patch.object(upv.time, 'sleep'):
            self.assertEqual(upv.fetch('pypy'), '{}')
            calls.clear()
            Response.raise_for_status = staticmethod(mock.Mock(side_effect=OSError('down')))
            with self.assertRaisesRegex(OSError, r'^https://downloads\.python\.org/pypy/versions\.json: down$'):
                upv.fetch('pypy')
        self.assertEqual(requests.get.call_args.kwargs['headers'],
                         {'User-Agent': 'DictDumper cron-python-versions (#162)'})
        self.assertGreater(requests.get.call_args.kwargs['timeout'], 0, 'requests waits forever without one')

    def test_fetch_tries_as_many_times_as_it_is_given(self) -> None:
        requests = mock.Mock(get=mock.Mock(side_effect=OSError('down')))
        with mock.patch.dict(sys.modules, requests=requests), mock.patch.object(upv.time, 'sleep') as sleep:
            with self.assertRaises(OSError):
                upv.fetch('pypy', attempts=2)
        self.assertEqual(requests.get.call_count, 2)
        self.assertEqual(sleep.call_args_list, [mock.call(5)])

    def test_with_no_directory_every_source_is_fetched(self) -> None:
        with mock.patch.object(upv, 'fetch', side_effect=lambda name: f'{name} text'):
            self.assertEqual(upv.read_sources(), {name: f'{name} text' for name in upv.SOURCES})


class TestTheWorkflow(unittest.TestCase):
    """:file:`.github/workflows/cron-python-versions.yml`."""

    def setUp(self) -> None:
        checkout()
        self.spec = _workflows.load(WORKFLOW)
        self.jobs = self.spec['jobs']

    def step(self, job: str, name: str) -> dict[str, Any]:
        return next(step for step in self.jobs[job]['steps'] if step.get('name') == name)

    def test_the_script_reads_and_writes_the_checkout_it_is_in(self) -> None:
        """The workflow runs it by path in the checkout, which ``main`` reads and writes unless told otherwise."""
        self.assertEqual(upv.ROOT, ROOT)

    def test_it_runs_weekly_or_on_dispatch_one_run_at_a_time(self) -> None:
        self.assertEqual(set(self.spec['on']), {'schedule', 'workflow_dispatch'})
        self.assertEqual(self.spec['concurrency'], {'group': 'python-versions', 'cancel-in-progress': False})
        self.assertEqual(set(self.jobs), {'detect', 'pr', 'discussion'})

    def test_detect_reads_with_no_secret_and_a_read_only_token(self) -> None:
        job = self.jobs['detect']
        self.assertEqual(job['permissions'], {'contents': 'read', 'pull-requests': 'read'})
        self.assertNotIn('environment', job)
        self.assertEqual(_workflows.job_reads(self.spec, 'detect'), {'github.token'})
        self.assertEqual(self.step('detect', 'Recompute the Python versions')['run'].split(), [
            'python', 'util/update_python_versions.py', 'update', '--write', '--out', '"$RUNNER_TEMP/proposal"',
            '--proposal-branch', upv.BRANCH, '--github-output'])

    def test_detect_reads_the_apps_committer_by_the_bot_id_pr_commits_under(self) -> None:
        """#627: ``gh`` reads whether the branch's pull request is open, and the bot's login by the id ``pr`` reads
        too, as the App's committer."""
        update = self.step('detect', 'Recompute the Python versions')
        self.assertEqual(update['env'], {'GH_TOKEN': '${{ github.token }}',
                                         'APP_BOT_ID': '${{ vars.RELEASE_APP_BOT_ID }}'})
        self.assertEqual(update['env']['APP_BOT_ID'],
                         self.step('pr', 'Push the proposal and open or update its pull request')['env']['APP_BOT_ID'])

    def test_a_read_outside_a_step_or_not_by_name_is_caught(self) -> None:
        """Each of :data:`tests._workflows.FORMS` in ``detect``, beside a token spent as text, and what it is named."""
        for where, value, name in _workflows.FORMS:
            with self.subTest(where=where, value=value):
                spec = _workflows.load(WORKFLOW)
                job = spec['jobs']['detect']
                run = next(step for step in job['steps'] if step.get('name') == 'Recompute the Python versions')
                run['env']['GH_TOKEN'] = 'token'
                target = {'workflow': spec, 'job': job, 'step': run}[where]
                target.setdefault('env', {})['LEAK'] = value
                self.assertEqual(_workflows.job_reads(spec, 'detect'), {name})

    def test_the_audit_runs_the_scripts_modules_and_never_stops_the_proposal(self) -> None:
        audit = self.step('detect', 'Run the audit tests')
        self.assertIs(audit['continue-on-error'], True)
        self.assertEqual(audit['shell'], 'bash')
        words = audit['run'].split()
        self.assertEqual(words[:4], ['python', '-m', 'unittest', '-v'])
        self.assertEqual(tuple(words[4:4 + len(upv.AUDIT)]), upv.AUDIT)
        for module in upv.AUDIT:
            with self.subTest(module=module):
                self.assertTrue((ROOT / (module.replace('.', '/') + '.py')).is_file())

    def test_the_report_steps_come_last_and_never_fail_the_job(self) -> None:
        steps = self.jobs['detect']['steps']
        self.assertEqual([step.get('name') for step in steps[-2:]], ['Write the run report', 'Upload the run report'])
        for step in steps[-2:]:
            with self.subTest(step=step['name']):
                self.assertIs(step['continue-on-error'], True)
                self.assertEqual(step['if'], '${{ !cancelled() }}')

    def test_detect_proposes_a_change_and_fails_an_unchanged_trees_audit(self) -> None:
        steps = {step.get('name'): step.get('if') for step in self.jobs['detect']['steps']}
        self.assertEqual(steps['Write the pull request body'], "${{ steps.update.outputs.changed == 'true' }}")
        self.assertEqual(steps['Upload the proposal'], "${{ steps.update.outputs.publish == 'true' }}")
        self.assertEqual(steps['Fail on a failing audit of an unchanged tree'],
                         "${{ steps.update.outputs.changed != 'true' && steps.audit.outcome == 'failure' }}")

    def test_detect_hands_on_its_outputs_and_no_others(self) -> None:
        outputs = self.jobs['detect']['outputs']
        # tests.project.test_report_attempt evaluates `report-attempt` (#451).
        self.assertEqual(set(outputs), {'changed', 'publish', 'status', 'report-attempt'})
        self.assertEqual({key: value for key, value in outputs.items() if key != 'report-attempt'},
                         {'changed': '${{ steps.update.outputs.changed }}',
                          'publish': '${{ steps.update.outputs.publish }}',
                          'status': '${{ steps.run-report.outputs.status }}'})

    def test_pr_runs_in_release_app_on_main_only_with_its_own_token(self) -> None:
        job = self.jobs['pr']
        self.assertEqual(job['needs'], 'detect')
        self.assertEqual(job['environment'], 'release-app')
        self.assertEqual(job['permissions'], {'actions': 'read'})
        for clause in ("needs.detect.outputs.publish == 'true'", "vars.RELEASE_APP_CLIENT_ID != ''",
                       "github.ref == 'refs/heads/main'"):
            self.assertIn(clause, job['if'])

    def test_every_step_of_pr_waits_on_the_key_check(self) -> None:
        first, *rest = self.jobs['pr']['steps']
        self.assertEqual((first['name'], first['id']), ("Check for the release App's key", 'key'))
        self.assertEqual(first['env'], {'KEY_SET': "${{ secrets.RELEASE_APP_PRIVATE_KEY != '' }}"})
        for step in rest:
            with self.subTest(step=step.get('name') or step['uses']):
                self.assertEqual(step['if'], "${{ steps.key.outputs.set == 'true' }}")

    def test_the_mint_step_asks_for_contents_and_pull_requests_alone(self) -> None:
        mint = self.step('pr', "Mint the release App's token")
        self.assertTrue(_workflows.pinned(mint['uses'], 'actions/create-github-app-token'))
        self.assertEqual(_workflows.versions(WORKFLOW, 'actions/create-github-app-token'), ['v3.5.0'])
        self.assertEqual(mint['id'], 'app')
        self.assertEqual(mint['with'], {'client-id': '${{ vars.RELEASE_APP_CLIENT_ID }}',
                                        'private-key': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}',
                                        'permission-contents': 'write', 'permission-pull-requests': 'write'})
        self.assertEqual(_workflows.secret_readers(self.spec),
                         ["pr: Check for the release App's key", "pr: Mint the release App's token"])

    def test_the_push_hands_git_the_token_through_gh(self) -> None:
        checkout_step = next(step for step in self.jobs['pr']['steps']
                             if str(step.get('uses', '')).startswith('actions/checkout@'))
        self.assertEqual(checkout_step['with'], {'ref': '${{ github.sha }}', 'fetch-depth': 0,
                                                 'token': '${{ steps.app.outputs.token }}',
                                                 'persist-credentials': False})
        push = self.step('pr', 'Push the proposal and open or update its pull request')
        self.assertEqual(push['run'].split('\n')[:2], [
            'gh auth setup-git', 'python3 util/update_python_versions.py publish "$RUNNER_TEMP/proposal"'])
        self.assertEqual(push['env']['GH_TOKEN'], '${{ steps.app.outputs.token }}')

    def test_the_discussion_waits_on_detect_alone_and_posts_every_run(self) -> None:
        job = self.jobs['discussion']
        self.assertEqual(job['needs'], ['detect'])
        self.assertEqual(job['if'], "${{ always() && needs.detect.result != 'skipped' }}")
        run = self.step('discussion', 'Post the report to Discussions')['run']
        self.assertIn("--title 'cron-python-versions: Python version update report'", run)
        self.assertIn('--mode scheduled', run)
        self.assertEqual(self.spec['env'], {'REPORT_CATEGORY': 'CI reports'})


@unittest.skipIf(not BASH, 'needs bash on PATH')
class TestTheGuard(unittest.TestCase):
    """Without the release App's client id or its key, a run with a change to propose warns and mints no token."""

    def setUp(self) -> None:
        checkout()

    def test_the_guard_holds(self) -> None:
        self.assertEqual(guard_problems(_workflows.load(WORKFLOW)), [])

    def test_each_fault_is_caught(self) -> None:
        def edit(job_id: str, name: str, changes: dict[str, Any]) -> Callable[[dict[str, Any]], None]:
            """Set ``changes`` on step ``name`` of ``job_id``, or on the job if ``name`` is empty; ``None`` drops."""
            def mutate(spec: dict[str, Any]) -> None:
                node = named_step(spec['jobs'][job_id], name) if name else spec['jobs'][job_id]
                assert node is not None, name  # nosec: B101
                for key, value in changes.items():
                    if value is None:
                        node.pop(key, None)
                    else:
                        node[key] = value
            return mutate

        def check_run(old: str, new: str) -> Callable[[dict[str, Any]], None]:
            """Replace ``old``, which the key check's script holds, by ``new``."""
            def mutate(spec: dict[str, Any]) -> None:
                node = named_step(spec['jobs']['pr'], CHECK_STEP)
                assert node is not None and old in node['run'], old  # nosec: B101
                node['run'] = node['run'].replace(old, new)
            return mutate

        def report_app(value: str) -> Callable[[dict[str, Any]], None]:
            def mutate(spec: dict[str, Any]) -> None:
                node = named_step(spec['jobs']['detect'], REPORT)
                assert node is not None, REPORT  # nosec: B101
                node['env']['APP'] = value
            return mutate

        def drop_warning(spec: dict[str, Any]) -> None:
            spec['jobs']['detect']['steps'].remove(named_step(spec['jobs']['detect'], WARN))

        written = 'echo "set=$KEY_SET" >> "$GITHUB_OUTPUT"'
        faults = {
            # The client id's half.
            'pr without the client id': edit('pr', '', {
                'if': "${{ needs.detect.outputs.publish == 'true' && github.ref == 'refs/heads/main' }}"}),
            'no warning without the client id': drop_warning,
            'the warning saying nothing': edit('detect', WARN, {'run': 'true'}),
            'the warning naming no variable': edit('detect', WARN, {
                'run': 'echo "::warning title=No pull request without the release App::Set up the App."'}),
            'the warning with nothing to propose': edit('detect', WARN, {
                'if': "${{ vars.RELEASE_APP_CLIENT_ID == '' }}"}),
            'the report told the App is set': report_app('true'),
            'the report given the client id itself': report_app('${{ vars.RELEASE_APP_CLIENT_ID }}'),
            # The key's half.
            "the key itself in the check's env": edit('pr', CHECK_STEP, {
                'env': {'KEY_SET': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}'}}),
            'the check saying nothing': edit('pr', CHECK_STEP, {'run': written}),
            'the check passing without the key': check_run(written, 'echo "set=true" >> "$GITHUB_OUTPUT"'),
            'the check failing without the key': edit('pr', CHECK_STEP, {'run': f'{written}\n[ "$KEY_SET" = true ]'}),
            'the mint without the key': edit('pr', MINT_STEP, {'if': None}),
        }
        for fault, mutate in sorted(faults.items()):
            with self.subTest(fault=fault):
                spec = _workflows.load(WORKFLOW)
                mutate(spec)
                self.assertTrue(guard_problems(spec), fault)


if __name__ == '__main__':
    unittest.main()
