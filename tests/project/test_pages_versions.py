"""#159: GitHub Pages serves ``main``'s build alone, and sends a version's path to Read the Docs.

* :class:`TestTheVersions` checks :file:`util/pages_versions.py`'s map from each
  version's path segment to its Read the Docs URL, and :class:`TestTheScript` runs
  it as ``Write the version redirects`` does, on a scratch build and a scratch
  remote's tags.
* :class:`TestTheNotFoundPage` runs the ``404.html`` it writes under Node.js, where
  it is installed, for each kind of missing path.
* :class:`TestTheWorkflow` evaluates :file:`.github/workflows/deploy-pages.yml`
  per event: no push triggers it, only a Unit Tests verdict for the commit built
  publishes, only the publish writes, the build reads no secret or token, and it
  cleans the whole site. Its pins and token rules are
  :mod:`tests.project.test_actions_pinned`'s and
  :mod:`tests.project.test_workflow_hardening`'s.
* :class:`TestTheNewerBuildCheck` runs ``Check gh-pages holds no newer build``
  against a stand-in ``gh`` applying the step's ``--jq`` with ``jq``: only a build
  behind the one gh-pages holds skips the publish.
* :class:`TestTheConf` runs the statements of :file:`docs/source/conf.py` that
  follow the host, and checks the sidebar against furo's own where furo is
  installed (#244). :class:`TestTheSwitch` renders the sidebar template with each
  host's context, where Jinja2 is installed (#231, #232).

No test reads Read the Docs itself, whose versions are the project's settings. A
test reading the workflow or :file:`docs/source/conf.py` skips in the source
distribution, which ships neither.

"""

from __future__ import annotations

import ast
import configparser
import functools
import html.parser
import importlib.util
import json
import os
import pathlib
import random
import re
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import types
import unittest
import urllib.parse
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import FAKE_GH, bash_argv
from tests._util_floors import skip_unless_util_latest
from tests.project.test_sync_develop import evaluate_condition

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'pages_versions.py'
CONF = ROOT / 'docs' / 'source' / 'conf.py'
TEMPLATE = ROOT / 'docs' / 'source' / '_templates' / 'sidebar' / 'versions.html'
#: Jinja2, which renders the sidebar templates: Sphinx's dependency, not the test extra's.
HAS_JINJA2 = importlib.util.find_spec('jinja2') is not None
NO_JINJA2 = 'Jinja2, which Sphinx installs, is not installed'
#: furo, whose ``theme.conf`` lists its own sidebar.
HAS_FURO = importlib.util.find_spec('furo') is not None
PAGES = 'deploy-pages.yml'
#: The site root GitHub Pages serves, a project site under ``/DictDumper/``.
SITE = 'https://jarryshaw.github.io/DictDumper/'
#: Where Read the Docs serves every version.
READ_THE_DOCS = 'https://dictdumper.jarryshaw.me/'
#: The events the workflow runs on; a pull request and a manual run build but
#: publish nothing.
EVENTS = ('workflow_run', 'schedule', 'pull_request', 'workflow_dispatch')
#: Release tags in PEP 440 order, each kind of pre- and post-release among them, its
#: pre-releases on a line no real tag is on, so none is in :data:`UNBUILT`.
RELEASES = ('v0.7.0', 'v0.8.4', 'v0.8.4.post2', 'v0.8.4.post10', 'v0.10.0', 'v1.10.0.dev1', 'v1.10.0.dev2',
            'v1.10.0.dev10', 'v1.10.0a1', 'v1.10.0b1', 'v1.10b2', 'v1.10.0rc1', 'v1.10.0', 'v1.10.0.post1.dev1',
            'v1.10.0.post1', 'v1.10.1')
#: Tags that name no docs version.
NOT_RELEASES = ('conda-0.8.5+0', 'conda-v1.0.0', 'v1.0.0+local', 'vfoo', 'v1.0.0-rc1', '1.0.0')
#: The release tags Read the Docs never built, as measured for #424: a GET of each
#: one's URL there, following no redirect, answered 404, and every other release
#: tag's 200. Read the Docs itself is not read here.
UNBUILT = frozenset({'v0.0.1.dev1', 'v1.0.0a1'})
#: The versions built from a branch, in the map's order: ``develop`` as ``latest``,
#: and Stable Branch's mirror of ``main`` as ``stable``.
BRANCHES = ('latest', 'stable')
#: The commit each context checks out, and another.
SHA, OTHER = '1' * 40, '2' * 40
#: Node.js, which runs the ``404.html`` script.
NODE = shutil.which('node')
#: Runs ``404.html``'s script with ``location`` and ``fetch`` stubbed, and prints
#: what it fetched and where it sent the reader.
HARNESS = r'''
const vm = require('vm');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = {fetched: [], replaced: null};
const location = {pathname: input.pathname, search: input.search, hash: input.hash,
                  replace: (url) => { out.replaced = url; }};
const fetch = (url) => {
  out.fetched.push(url);
  if (input.offline) return Promise.reject(new Error('offline'));
  return Promise.resolve({ok: input.ok, json: () => Promise.resolve(input.versions)});
};
vm.runInNewContext(input.script, {location, fetch});
setTimeout(() => process.stdout.write(JSON.stringify(out)), 50);
'''
#: What a scratch repository and its caller's ``$HOME`` set: no signing, and none of
#: git's automatic maintenance, whose detached repack can race the cleanup.
GIT_CONFIG = {'commit.gpgsign': 'false', 'maintenance.auto': 'false', 'maintenance.autoDetach': 'false',
              'gc.auto': '0', 'gc.autoDetach': 'false'}


def shipped(path: pathlib.Path) -> None:
    """Skip the caller where ``path`` is missing, as the source distribution leaves it out."""
    if not path.is_file():
        raise unittest.SkipTest(f'{path.relative_to(ROOT)} is not shipped in the source distribution')


def load_script() -> types.ModuleType:
    skip_unless_util_latest('util/pages_versions.py')
    spec = importlib.util.spec_from_file_location('pages_versions', SCRIPT)
    assert spec is not None and spec.loader is not None  # nosec: B101
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def holds(condition: object, context: dict[str, Any], cancelled: bool = False) -> bool:
    """Whether ``condition`` holds in ``context``, on a run ``cancelled`` or not."""
    text = str(condition).replace('always()', 'true').replace('cancelled()', 'true' if cancelled else 'false')
    return evaluate_condition(text, context)


def github(event: str, run: dict[str, str] | None = None) -> dict[str, Any]:
    """The ``github`` context of ``event``; a ``workflow_run``'s run is a green push to ``main`` at :data:`SHA`,
    bar the fields ``run`` gives."""
    completed = {'conclusion': 'success', 'event': 'push', 'head_branch': 'main', 'head_sha': SHA, **(run or {})}
    return {'event_name': event, 'ref': 'refs/heads/main', 'run_id': '7', 'sha': SHA,
            'event': {'workflow_run': completed} if event == 'workflow_run' else {}}


def needs(gate: str = 'skipped', build: str = 'success') -> dict[str, Any]:
    return {'gate': {'result': gate}, 'deploy-pages': {'result': build}}


@functools.lru_cache(maxsize=1)
def conf_code() -> types.CodeType:
    """The statements of conf.py that bind one of :data:`CONF_NAMES`, or branch on one."""
    body = []
    for node in ast.parse(CONF.read_text(encoding='utf-8')).body:
        targets = {target.id for target in getattr(node, 'targets', []) if isinstance(target, ast.Name)}
        inside = {name.id for name in ast.walk(node) if isinstance(name, ast.Name)}
        if targets & CONF_NAMES or (isinstance(node, ast.If) and inside & CONF_NAMES):
            body.append(node)
    return compile(ast.Module(body=body, type_ignores=[]), str(CONF), 'exec')


def conf_settings(release: str = '0.8.5', **environ: str) -> dict[str, Any]:
    """What those statements set, for ``release`` as ``dictdumper.__version__`` and ``environ`` as the environment."""
    namespace: dict[str, Any] = {'os': types.SimpleNamespace(environ=environ), 're': re, 'release': release}
    exec(conf_code(), namespace)  # nosec: B102 - conf.py's own statements
    return namespace


def read_the_docs(version: str, kind: str, identifier: str) -> dict[str, str]:
    """The variables Read the Docs sets for building ``version`` from a ``kind`` checked out as ``identifier``."""
    return {'READTHEDOCS': 'True', 'READTHEDOCS_VERSION': version, 'READTHEDOCS_VERSION_TYPE': kind,
            'READTHEDOCS_GIT_IDENTIFIER': identifier, 'READTHEDOCS_CANONICAL_URL': f'{READ_THE_DOCS}en/{version}/'}


#: The names conf.py binds from the host.
CONF_NAMES = frozenset({
    'READTHEDOCS', 'DOCS_VERSION', 'DOCS_VERSION_TYPE', 'DOCS_GIT_IDENTIFIER', 'DOCS_TAG', 'AUTOMATED_RELEASE',
    'DOCS_BRANCH', 'REPOSITORY', 'html_theme_options', 'html_sidebars', 'GITHUB_PAGES', 'ogp_site_url',
    'html_baseurl', 'html_css_files', 'READ_THE_DOCS', 'DOCS_RELEASE', 'DOCS_VERSION_LABEL', 'DOCS_SWITCH',
    'DOCS_STABLE', 'html_context',
})
#: The switch's branch versions, by slug and label, on every host (#231).
SWITCH = [('stable', 'stable'), ('latest', 'latest (develop)')]
#: Each host's build, the environment it sets and the release it builds, and the
#: version, label and switch versions conf.py gives it (#231). A pre-release on
#: ``main`` gets no release entry, as Read the Docs' automation rule builds none, and
#: an ``rtd/<tag>`` branch, served under its tag's slug, documents that tag.
HOSTS = (
    ('GitHub Pages', {}, '0.8.5', 'stable', '0.8.5 (stable)', [*SWITCH, ('v0.8.5', 'v0.8.5')]),
    ('GitHub Pages, a post-release', {}, '0.8.4.post6', 'stable', '0.8.4.post6 (stable)',
     [*SWITCH, ('v0.8.4.post6', 'v0.8.4.post6')]),
    ('GitHub Pages, a pre-release', {}, '1.0.0a1', 'stable', '1.0.0a1 (stable)', SWITCH),
    ('Read the Docs stable', read_the_docs('stable', 'branch', 'stable'), '0.8.5', 'stable', '0.8.5 (stable)',
     [*SWITCH, ('v0.8.5', 'v0.8.5')]),
    ('Read the Docs latest', read_the_docs('latest', 'branch', 'develop'), '1.0.0a1', 'latest', 'latest (develop)',
     SWITCH),
    ('Read the Docs rtd/<tag> branch', read_the_docs('v0.8.5', 'branch', 'rtd/v0.8.5'), '0.8.5', 'v0.8.5', '0.8.5',
     [*SWITCH, ('v0.8.5', 'v0.8.5')]),
    ('Read the Docs other branch', read_the_docs('feature-x', 'branch', 'feature/x'), '1.0.0a1', 'feature-x',
     'feature-x', SWITCH),
    ('Read the Docs tag', read_the_docs('v1.0.0', 'tag', 'v1.0.0'), '1.0.0', 'v1.0.0', '1.0.0',
     [*SWITCH, ('v1.0.0', 'v1.0.0')]),
    ('Read the Docs pre-release tag', read_the_docs('v1.0.0a1', 'tag', 'v1.0.0a1'), '1.0.0a1', 'v1.0.0a1', '1.0.0a1',
     [*SWITCH, ('v1.0.0a1', 'v1.0.0a1')]),
    ('Read the Docs pull request', read_the_docs('231', 'external', '231'), '1.0.0a1', '231', 'pull request #231',
     SWITCH),
    ('Read the Docs unknown type', read_the_docs('v0.8.4', 'unknown', 'v0.8.4'), '0.8.4', 'v0.8.4', 'v0.8.4', SWITCH),
)
#: The branch each host's edit button edits, where it is not ``main`` (#232): the
#: build's own, and ``develop`` for a pull request, whose branch Read the Docs does
#: not expose, and for a tag the automation rule does not build.
EDITED = {'Read the Docs latest': 'develop', 'Read the Docs rtd/<tag> branch': 'rtd/v0.8.5',
          'Read the Docs other branch': 'feature/x', 'Read the Docs pre-release tag': 'develop',
          'Read the Docs pull request': 'develop'}


def stable(environ: dict[str, str]) -> str:
    """Where the switch's ``stable`` opens a page from: the other host's ``main`` build."""
    return SITE if environ else f'{READ_THE_DOCS}en/stable/'


class TestTheVersions(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_script()

    def test_the_branches_lead_and_each_release_follows_by_version(self) -> None:
        tags = list(RELEASES + NOT_RELEASES)
        random.Random(159).shuffle(tags)
        mapping = self.module.versions(tags)
        self.assertEqual(list(mapping), [*BRANCHES, *RELEASES])
        for name in (*BRANCHES, *RELEASES):
            with self.subTest(version=name):
                self.assertEqual(mapping[name], f'{READ_THE_DOCS}en/{name}/')

    def test_it_is_deterministic(self) -> None:
        tags = list(RELEASES + NOT_RELEASES)
        expected = json.dumps(self.module.versions(tags))
        for seed in range(5):
            random.Random(seed).shuffle(tags)
            with self.subTest(seed=seed):
                self.assertEqual(json.dumps(self.module.versions(tags + tags[:3])), expected)

    def test_no_branch_alone_is_a_release(self) -> None:
        self.assertEqual(list(self.module.versions(NOT_RELEASES).items()),
                         [(name, f'{READ_THE_DOCS}en/{name}/') for name in BRANCHES])

    def test_a_release_read_the_docs_never_built_is_left_out(self) -> None:
        """Its Pages path would otherwise redirect to Read the Docs' 404 (#424)."""
        tags = list(RELEASES + tuple(UNBUILT))
        random.Random(424).shuffle(tags)
        self.assertEqual(list(self.module.versions(tags)), [*BRANCHES, *RELEASES])
        # Their neighbours stay, v1.0.0 among them: a tag is left out by its whole name.
        self.assertEqual(list(self.module.versions(['v0.0.1.dev1', 'v0.5.0', 'v0.8.5', 'v1.0.0a1', 'v1.0.0'])),
                         [*BRANCHES, 'v0.5.0', 'v0.8.5', 'v1.0.0'])
        self.assertEqual(self.module.UNBUILT, UNBUILT)
        for tag in sorted(UNBUILT):
            with self.subTest(tag=tag):
                self.assertTrue(self.module.RELEASE.fullmatch(tag))

    def test_a_tag_that_is_no_release_is_refused_a_place(self) -> None:
        """:func:`versions` hands :func:`key` release tags alone; a direct call with any other is refused."""
        for tag in NOT_RELEASES:
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, f'^{re.escape(tag)} is no release tag$'):
                self.module.key(tag)


class TestTheScript(unittest.TestCase):
    """``python util/pages_versions.py BUILD --remote REPO``, against a scratch repository's tags."""

    def setUp(self) -> None:
        skip_unless_util_latest('util/pages_versions.py')
        if shutil.which('git') is None:
            raise unittest.SkipTest('git not found on PATH')
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.build = self.root / 'html'
        self.build.mkdir()
        (self.build / 'index.html').write_text('index', encoding='utf-8')
        self.repo = self.root / 'repo'
        # Isolated from the caller's git configuration.
        home = self.root / 'home'
        home.mkdir()
        self.env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                    'GIT_CONFIG_NOSYSTEM': '1', 'LC_ALL': 'C'}
        self.git('config', '--global', 'user.name', 't', cwd=self.root)
        self.git('config', '--global', 'user.email', 't@example.com', cwd=self.root)
        for name, value in GIT_CONFIG.items():
            self.git('config', '--global', name, value, cwd=self.root)
        self.git('init', '-q', str(self.repo), cwd=self.root)
        for name, value in GIT_CONFIG.items():
            self.git('config', name, value)
        self.git('commit', '-q', '--allow-empty', '-m', 'root')

    def git(self, *args: str, cwd: pathlib.Path | None = None) -> None:
        subprocess.run(['git', *args], cwd=cwd or self.repo, env=self.env, check=True,  # nosec: B603 B607
                       capture_output=True, timeout=30)

    def run_script(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, '-B', str(SCRIPT), str(self.build), '--remote', str(self.repo)],  # nosec
                              capture_output=True, text=True, check=False, env=self.env, timeout=60)

    def test_it_writes_both_files_from_the_tags(self) -> None:
        for tag in ('v1.0.0', 'v0.8.4', 'v1.0.0rc1', 'conda-0.8.5+0', 'vfoo'):
            self.git('tag', tag)
        self.git('tag', '-a', 'v1.0.1', '-m', 'annotated')
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # One warning, for `vfoo`: an annotated tag is listed once, not peeled too.
        self.assertEqual(re.findall(r'::warning title=Not a release tag::(\S+)', result.stdout), ['vfoo'])
        text = (self.build / 'versions.json').read_text(encoding='utf-8')
        self.assertTrue(text.endswith('}\n'))
        self.assertEqual(list(json.loads(text).items()), [
            (name, f'{READ_THE_DOCS}en/{name}/') for name in (*BRANCHES, 'v0.8.4', 'v1.0.0rc1', 'v1.0.0', 'v1.0.1')])
        self.assertEqual((self.build / '404.html').read_text(encoding='utf-8'), load_script().page())

    def test_with_no_remote_it_reads_origin(self) -> None:
        """``Write the version redirects`` names no ``--remote``, so the script reads the checkout's ``origin``."""
        self.git('tag', 'v1.0.0')
        clone = self.root / 'clone'
        self.git('clone', '-q', str(self.repo), str(clone), cwd=self.root)
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), str(self.build)], cwd=clone,  # nosec: B603
                                capture_output=True, text=True, check=False, env=self.env, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('v1.0.0', json.loads((self.build / 'versions.json').read_text(encoding='utf-8')))

    def test_it_refuses_to_overwrite_either_file(self) -> None:
        self.git('tag', 'v1.0.0')
        for name in ('versions.json', '404.html'):
            with self.subTest(name=name):
                (self.build / name).write_text('built', encoding='utf-8')
                result = self.run_script()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('already in the build', result.stderr)
                self.assertEqual((self.build / name).read_text(encoding='utf-8'), 'built')
                (self.build / name).unlink()

    def test_it_refuses_a_remote_with_no_release(self) -> None:
        self.git('tag', 'conda-0.8.5+0')
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn('::error title=No release tags::', result.stdout)
        self.assertEqual(sorted(path.name for path in self.build.iterdir()), ['index.html'])

    def test_it_refuses_a_folder_that_is_no_build(self) -> None:
        self.git('tag', 'v1.0.0')
        (self.build / 'index.html').unlink()
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn('::error title=No documentation build::', result.stdout)
        self.assertEqual(list(self.build.iterdir()), [])


class TestTheNotFoundPage(unittest.TestCase):
    """The page against the map the script writes for one release."""

    @classmethod
    def setUpClass(cls) -> None:
        module = load_script()
        cls.page = module.page()
        cls.VERSIONS = module.versions(['v0.8.5'])

    def run_page(self, pathname: str, search: str = '', fragment: str = '',
                 ok: bool = True, offline: bool = False) -> dict[str, Any]:
        # Each caller skips without Node.js before its first subTest, as a skip inside one passes under pytest.
        scripts = re.findall(r'(?s)<script>(.*?)</script>', self.page)
        self.assertEqual(len(scripts), 1)
        stdin = json.dumps({'script': scripts[0], 'pathname': pathname, 'search': search, 'hash': fragment,
                            'versions': self.VERSIONS, 'ok': ok, 'offline': offline})
        result = subprocess.run([NODE, '-e', HARNESS], input=stdin, capture_output=True,  # nosec: B603
                                text=True, check=False, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    @unittest.skipIf(NODE is None, 'Node.js not found on PATH')
    def test_a_version_path_goes_to_its_page_on_read_the_docs(self) -> None:
        rows = (
            ('/DictDumper/latest/dictdumper/formats/json.html', '?q=1', '#dictdumper.formats.json.JSON',
             f'{READ_THE_DOCS}en/latest/dictdumper/formats/json.html?q=1#dictdumper.formats.json.JSON'),
            ('/DictDumper/stable/index.html', '', '#dictdumper', f'{READ_THE_DOCS}en/stable/index.html#dictdumper'),
            ('/DictDumper/stable/', '', '', f'{READ_THE_DOCS}en/stable/'),
            ('/DictDumper/stable', '', '', f'{READ_THE_DOCS}en/stable/'),
            ('/DictDumper/v0.8.5/index.html', '', '#top', f'{READ_THE_DOCS}en/v0.8.5/index.html#top'),
        )
        for pathname, search, fragment, target in rows:
            with self.subTest(pathname=pathname):
                self.assertEqual(self.run_page(pathname, search, fragment),
                                 {'fetched': ['/DictDumper/versions.json'], 'replaced': target})

    @unittest.skipIf(NODE is None, 'Node.js not found on PATH')
    def test_any_other_path_stays_not_found(self) -> None:
        for pathname in ('/DictDumper/dictdumper/missing.html', '/DictDumper/v9.9.9/index.html',
                         '/DictDumper/toString/index.html', '/DictDumper/latest.html', '/DictDumper/dev/'):
            with self.subTest(pathname=pathname):
                self.assertEqual(self.run_page(pathname)['replaced'], None)
        # Nothing to look up: the site root, or a path outside the project site.
        for pathname in ('/DictDumper/', '/latest/index.html', '/dictdumper/latest/index.html'):
            with self.subTest(pathname=pathname):
                self.assertEqual(self.run_page(pathname), {'fetched': [], 'replaced': None})

    @unittest.skipIf(NODE is None, 'Node.js not found on PATH')
    def test_an_unreadable_map_stays_not_found(self) -> None:
        for flags in ({'ok': False}, {'offline': True}):
            with self.subTest(**flags):
                self.assertEqual(self.run_page('/DictDumper/latest/index.html', **flags),
                                 {'fetched': ['/DictDumper/versions.json'], 'replaced': None})

    def test_it_is_self_contained(self) -> None:
        """No resource but ``versions.json``, and one link, to the site root."""
        self.assertNotRegex(self.page, r'<(link|img|iframe|style)\b|\bsrc=')
        self.assertEqual(re.findall(r'href="([^"]*)"', self.page), [SITE])
        self.assertEqual(re.findall(r'fetch\(([^)]*)\)', self.page), ['base + "versions.json"'])
        self.assertIn('<h1>Page not found</h1>', self.page)


class TestTheWorkflow(unittest.TestCase):

    def setUp(self) -> None:
        shipped(_workflows.WORKFLOWS / PAGES)
        self.text = (_workflows.WORKFLOWS / PAGES).read_text(encoding='utf-8')
        self.spec = _workflows.load(PAGES)
        self.jobs = self.spec['jobs']
        self.build = {step.get('name'): step for step in self.jobs['deploy-pages']['steps']}
        self.deploy = next(step for step in self.jobs['publish-pages']['steps']
                           if str(step.get('uses', '')).startswith('JamesIves/github-pages-deploy-action@'))

    def runs(self, job: str, event: str, results: dict[str, Any] | None = None, cancelled: bool = False,
             run: dict[str, str] | None = None) -> bool:
        context = {'github': github(event, run), 'needs': needs() if results is None else results}
        return holds(self.jobs[job]['if'], context, cancelled)

    def test_no_push_triggers_it(self) -> None:
        """``main``'s build chains off Unit Tests, and Read the Docs serves ``develop``'s."""
        self.assertEqual(sorted(self.spec['on']), sorted(EVENTS))
        self.assertEqual(self.spec['on']['workflow_run'], {'workflows': ['Unit Tests'], 'types': ['completed']})
        self.assertEqual(_workflows.load('unit-tests.yml')['name'], 'Unit Tests')

    def test_the_gate_runs_where_no_verdict_is_carried(self) -> None:
        """The schedule and a manual run test the commit they build; a ``workflow_run`` carries its verdict."""
        gate = self.jobs['gate']
        self.assertEqual((gate['uses'], gate['with']), ('./.github/workflows/unit-tests.yml', {'gate-only': True}))
        for event in EVENTS:
            with self.subTest(event=event):
                self.assertIs(self.runs('gate', event), event in ('schedule', 'workflow_dispatch'))
        self.assertEqual(self.jobs['deploy-pages']['needs'], ['gate'])

    def test_a_workflow_run_builds_only_under_a_verdict_for_its_checkout(self) -> None:
        self.assertTrue(self.runs('deploy-pages', 'workflow_run', needs(gate='skipped')))
        for field, value in (('conclusion', 'failure'), ('conclusion', 'cancelled'), ('event', 'pull_request'),
                             ('head_branch', 'develop'), ('head_sha', OTHER)):
            with self.subTest(**{field: value}):
                self.assertFalse(self.runs('deploy-pages', 'workflow_run', needs(gate='skipped'), run={field: value}))

    def test_the_gate_holds_the_build(self) -> None:
        for event in ('schedule', 'workflow_dispatch'):
            with self.subTest(event=event):
                self.assertTrue(self.runs('deploy-pages', event, needs(gate='success')))
                self.assertFalse(self.runs('deploy-pages', event, needs(gate='failure')))
                self.assertFalse(self.runs('deploy-pages', event, needs(gate='success'), cancelled=True))
        self.assertTrue(self.runs('deploy-pages', 'pull_request', needs(gate='skipped')))

    def test_only_a_publishing_event_publishes(self) -> None:
        for event in EVENTS:
            with self.subTest(event=event):
                self.assertIs(self.runs('publish-pages', event), event in ('workflow_run', 'schedule'))
        for result in ('skipped', 'failure', 'cancelled'):
            with self.subTest(build=result):
                self.assertFalse(self.runs('publish-pages', 'schedule', needs(build=result)))

    def test_only_the_publish_writes(self) -> None:
        """``contents: write`` is ``publish-pages``' alone, and ``discussions: write`` ``discussion``'s (#203).

        ``deploy-pages``, which runs a pull request's own code, reads no secret and not the token, by name, by index
        or whole, in its keys or the workflow's own.
        """
        self.assertEqual(self.spec['permissions'], {})
        scopes = {job_id: job.get('permissions', self.spec['permissions']) for job_id, job in self.jobs.items()}
        self.assertEqual(scopes, {'gate': {'contents': 'read'}, 'deploy-pages': {'contents': 'read'},
                                  'publish-pages': {'actions': 'read', 'contents': 'write'},
                                  'discussion': {'contents': 'read', 'discussions': 'write'}})
        self.assertEqual(_workflows.job_reads(self.spec, 'deploy-pages'), set())

    def test_a_read_outside_a_step_or_not_by_name_is_caught(self) -> None:
        """Each form of read in ``deploy-pages``, and what :func:`tests._workflows.job_reads` names it."""
        step = 'Read the Python versions'
        for where, env, name in (
                ('workflow', {'LEAK': '${{ secrets.GITHUB_TOKEN }}'}, 'secrets.GITHUB_TOKEN'),
                ('job', {'LEAK': '${{ secrets.GITHUB_TOKEN }}'}, 'secrets.GITHUB_TOKEN'),
                ('step', {'LEAK': "${{ secrets['GITHUB_TOKEN'] }}"}, 'secrets.GITHUB_TOKEN'),
                ('step', {'LEAK': "${{ github['token'] }}"}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(secrets) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ toJSON(github) }}'}, 'github'),
                ('step', {'LEAK': '${{ SECRETS.GITHUB_TOKEN }}'}, 'secrets.GITHUB_TOKEN'),
                ('step', {'LEAK': '${{ secrets.github_token }}'}, 'secrets.GITHUB_TOKEN'),
                ('step', {'LEAK': '${{ GITHUB.TOKEN }}'}, 'github.token'),
                ('step', {'LEAK': '${{ toJSON(SECRETS) }}'}, 'secrets'),
                ('step', {'LEAK': '${{ github[matrix.key] }}'}, 'github'),
                ('step', {'LEAK': "${{ github[format('{0}', 'token')] }}"}, 'github'),
                ('step', {'LEAK': '${{ join(github.*) }}'}, 'github'),
                ('step', {'LEAK': '${{ secrets[matrix.key] }}'}, 'secrets'),
        ):
            with self.subTest(where=where, env=env):
                spec = _workflows.load(PAGES)
                job = spec['jobs']['deploy-pages']
                target = {'workflow': spec, 'job': job,
                          'step': next(found for found in job['steps'] if found.get('name') == step)}[where]
                target.setdefault('env', {}).update(env)
                self.assertEqual(_workflows.job_reads(spec, 'deploy-pages'), {name})

    def test_every_build_writes_the_redirects(self) -> None:
        redirects = self.build['Write the version redirects']
        names = list(self.build)
        self.assertLess(names.index('Install and Build 🔧'), names.index('Write the version redirects'))
        self.assertLess(names.index('Write the version redirects'), names.index('Upload the built site'))
        self.assertEqual(redirects['run'], 'python util/pages_versions.py docs/build/html')
        self.assertNotIn('if', redirects)

    def test_one_target_publishes_the_build_it_downloads(self) -> None:
        publish = self.jobs['publish-pages']
        self.assertEqual(publish['concurrency'], {'group': 'publish-pages-${{ github.ref }}',
                                                  'cancel-in-progress': False})
        self.assertNotIn('env', publish)
        self.assertEqual(self.deploy['with']['commit-message'], 'Publish the documentation of ${{ github.sha }}')
        self.assertEqual(self.deploy['if'], "steps.fresh.outputs.publish == 'true'")
        self.assertEqual(self.build['Upload the built site']['if'], "${{ github.event_name != 'pull_request' }}")
        self.assertIn("'s/^Publish the documentation of \\([0-9a-f]\\{40\\}\\)$/\\1/p'",
                      next(step['run'] for step in publish['steps'] if step.get('id') == 'fresh'))
        (download,) = [step['run'] for step in publish['steps'] if 'gh run download' in step.get('run', '')]
        # Every attempt's site, the latest moved to the folder published (#443).
        name = self.build['Upload the built site']['with']['name']
        self.assertTrue(name.endswith('-${{ github.run_attempt }}'), name)
        self.assertIn(f"--pattern '{name[:-len('${{ github.run_attempt }}')]}*'", download)
        self.assertTrue(download.endswith(f'mv "$site" {self.deploy["with"]["folder"]}\n'), download)

    def test_the_publish_cleans_the_whole_site(self) -> None:
        """The redirects are in the folder published, so ``clean`` keeps them."""
        options = self.deploy['with']
        self.assertIs(options['clean'], True)
        self.assertEqual(options['folder'], self.build['Write the version redirects']['run'].split()[-1])
        for option in ('target-folder', 'clean-exclude'):
            with self.subTest(option=option):
                self.assertNotIn(option, options)

    def test_no_page_takes_a_redirect_path(self) -> None:
        """A version's segment, or ``404.html``, built by Sphinx would shadow the redirect."""
        shipped(CONF)
        module = load_script()
        tops = {path.stem for path in CONF.parent.iterdir()}
        self.assertFalse(tops & {*module.BRANCHES, '404'})
        self.assertFalse([name for name in tops if module.RELEASE.fullmatch(name)])
        # Nor may the build copy in files of its own at the root.
        tree = ast.parse(CONF.read_text(encoding='utf-8'))
        self.assertNotIn('html_extra_path', {target.id for node in tree.body for target in getattr(node, 'targets', [])
                                             if isinstance(target, ast.Name)})


@unittest.skipIf(shutil.which('jq') is None or shutil.which('bash') is None or os.name == 'nt',
                 'needs jq, bash and a POSIX shell')
class TestTheNewerBuildCheck(unittest.TestCase):
    """The step under ``bash -e``, as a step with no ``shell:`` runs, against :data:`tests._bash.FAKE_GH`."""

    REPOSITORY = 'JarryShaw/DictDumper'
    #: The call reading the build gh-pages holds, and the one comparing it with :data:`SHA`'s.
    HEAD = f'api repos/{REPOSITORY}/commits/gh-pages --jq .commit.message'
    COMPARE = f'api repos/{REPOSITORY}/compare/{OTHER}...{SHA} --jq .status'

    def setUp(self) -> None:
        shipped(_workflows.WORKFLOWS / PAGES)
        (step,) = [step for step in _workflows.steps(PAGES, 'publish-pages') if step.get('id') == 'fresh']
        self.assertEqual(step['name'], 'Check gh-pages holds no newer build')
        self.assertNotIn('shell', step)
        self.script = step['run']
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-159-')
        self.addCleanup(scratch.cleanup)
        self.tmp = pathlib.Path(scratch.name)
        (self.tmp / 'bin').mkdir()
        (self.tmp / 'bin' / 'gh').write_text(FAKE_GH, encoding='utf-8')
        (self.tmp / 'bin' / 'gh').chmod(0o755)
        (self.tmp / 'replies').mkdir()

    def check(self, message: str | None, status: str | None) -> tuple[subprocess.CompletedProcess[str], list[str], str]:
        """The step where gh-pages' head commit says ``message`` and the compare ``status``, ``None`` for a 404.

        Returns:
            The finished step, its ``gh`` calls, and what it wrote to ``$GITHUB_OUTPUT``.

        """
        replies = self.tmp / 'replies'
        for reply in replies.iterdir():
            reply.unlink()
        prefix = f'GET-repos_{self.REPOSITORY.replace("/", "_")}'
        if message is not None:
            (replies / f'{prefix}_commits_gh-pages.json').write_text(
                json.dumps({'sha': '3' * 40, 'commit': {'message': message}}), encoding='utf-8')
        if status is not None:
            (replies / f'{prefix}_compare_{OTHER}...{SHA}.json').write_text(
                json.dumps({'status': status, 'ahead_by': 1, 'behind_by': 1}), encoding='utf-8')
        calls, output = self.tmp / 'calls', self.tmp / 'output'
        calls.write_text('', encoding='utf-8')
        output.write_text('', encoding='utf-8')
        jq = os.path.dirname(shutil.which('jq') or '')
        env = {'PATH': f'{self.tmp / "bin"}:{jq}:/usr/bin:/bin', 'LC_ALL': 'C', 'GH_TOKEN': 'token',
               'GITHUB_REPOSITORY': self.REPOSITORY, 'GITHUB_SHA': SHA, 'GITHUB_OUTPUT': str(output),
               'CALLS': str(calls), 'REPLIES': str(replies)}
        done = subprocess.run(bash_argv('-e', '-c', self.script, executable=str(shutil.which('bash'))),  # nosec: B603
                              env=env, capture_output=True, text=True, check=False, timeout=60)
        return done, calls.read_text(encoding='utf-8').splitlines(), output.read_text(encoding='utf-8')

    def test_only_a_build_behind_the_published_one_is_held(self) -> None:
        """gh-pages' head names the build it holds, and the compare of that commit with this one decides.

        Anything else publishes: a build ahead of it or beside it, a head naming no build or this one, and a failed
        call.
        """
        marker = f'Publish the documentation of {OTHER}'
        for case, message, status, calls, publish in (
                ('behind', marker, 'behind', [self.HEAD, self.COMPARE], 'false'),
                ('ahead', marker, 'ahead', [self.HEAD, self.COMPARE], 'true'),
                ('diverged', marker, 'diverged', [self.HEAD, self.COMPARE], 'true'),
                ('compare fails', marker, None, [self.HEAD, self.COMPARE], 'true'),
                ('no marker line', f'Update the docs\n\n{marker}.', 'behind', [self.HEAD], 'true'),
                ('this build', f'Publish the documentation of {SHA}', 'behind', [self.HEAD], 'true'),
                ('no gh-pages', None, 'behind', [self.HEAD], 'true'),
        ):
            with self.subTest(case=case):
                done, made, output = self.check(message, status)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual((made, output), (calls, f'publish={publish}\n'))
                held = (f'::notice title=Newer documentation already published::gh-pages holds the build of {OTHER}, '
                        f'which {SHA} is behind on main, so this older build is not published\n')
                self.assertEqual(done.stdout, held if publish == 'false' else '')


class TestTheConf(unittest.TestCase):
    """What the host sets, by running the statements of conf.py that read it."""

    def setUp(self) -> None:
        shipped(CONF)

    def test_read_the_docs_names_its_own_url_and_keeps_the_switch(self) -> None:
        """#231: every build shows the switch."""
        pages = conf_settings()['html_sidebars']
        for host, environ, release, *_ in HOSTS:
            if not environ:
                continue
            settings = conf_settings(release, **environ)
            canonical = environ['READTHEDOCS_CANONICAL_URL']
            with self.subTest(host=host):
                self.assertEqual((settings['ogp_site_url'], settings['html_baseurl']), (canonical, canonical))
                self.assertEqual(settings['html_sidebars'], pages)

    def test_every_other_build_is_mains_at_the_pages_root(self) -> None:
        settings = conf_settings()
        self.assertEqual((settings['ogp_site_url'], settings['html_baseurl']), (SITE, SITE))
        self.assertEqual(settings['html_theme_options']['source_branch'], 'main')
        self.assertEqual(settings['html_context']['docs_version'], 'stable')

    def test_each_host_names_its_version_and_the_others(self) -> None:
        """#231: the version, its label, and the switch's versions, per host."""
        for host, environ, release, version, label, switch in HOSTS:
            with self.subTest(host=host):
                self.assertEqual(conf_settings(release, **environ)['html_context'], {
                    'docs_read_the_docs': f'{READ_THE_DOCS}en/', 'docs_version': version,
                    'docs_version_label': label, 'docs_switch': switch, 'docs_stable': stable(environ),
                    'docs_on_read_the_docs': bool(environ)})

    def test_the_edit_button_edits_the_builds_branch(self) -> None:
        """#232: :data:`EDITED`'s branch, and ``main`` for the rest."""
        for host, environ, release, *_ in HOSTS:
            with self.subTest(host=host):
                self.assertEqual(conf_settings(release, **environ)['html_theme_options']['source_branch'],
                                 EDITED.get(host, 'main'))

    def test_the_context_turns_on_no_furo_template(self) -> None:
        """furo's Read the Docs templates render on a ``READTHEDOCS`` or ``versions`` key (#231)."""
        for host, environ, release, *_ in HOSTS:
            context = conf_settings(release, **environ)['html_context']
            with self.subTest(host=host):
                self.assertEqual([key for key in context if not key.startswith('docs_')], [])

    def test_the_redirects_name_the_same_sites(self) -> None:
        module = load_script()
        settings = conf_settings()
        self.assertEqual(module.SITE, settings['ogp_site_url'])
        self.assertEqual(module.READ_THE_DOCS, f'{READ_THE_DOCS}en/')
        self.assertEqual(module.READ_THE_DOCS, settings['READ_THE_DOCS'])
        for host, environ, release, *_ in HOSTS:
            with self.subTest(host=host):
                self.assertEqual(conf_settings(release, **environ)['GITHUB_PAGES'], module.SITE)

    def test_one_literal_names_the_pages_site(self) -> None:
        """conf.py names the Pages root once, as ``GITHUB_PAGES``, and the switch reads it from there."""
        self.assertEqual(CONF.read_text(encoding='utf-8').count(f"'{SITE}'"), 1)

    def test_the_switch_is_under_the_brand(self) -> None:
        for host, environ, release, *_ in HOSTS:
            settings = conf_settings(release, **environ)
            with self.subTest(host=host):
                self.assertEqual(settings['html_sidebars']['**'][:2], ['sidebar/brand.html', 'sidebar/versions.html'])
                self.assertIn('versions.css', settings['html_css_files'])
        self.assertTrue(TEMPLATE.is_file())
        self.assertTrue((CONF.parent / '_static' / 'versions.css').is_file())

    @unittest.skipUnless(HAS_FURO, 'furo is not installed')
    def test_the_rest_is_furos_own_list(self) -> None:
        """#244: under the switch, furo's ``theme.conf`` list, and nothing else."""
        import furo  # pylint: disable=import-outside-toplevel
        path = pathlib.Path(furo.__file__).parent / 'theme' / 'furo' / 'theme.conf'
        theme = configparser.ConfigParser()
        theme.read_string(path.read_text(encoding='utf-8'))
        brand, *rest = (name.strip() for name in theme['theme']['sidebars'].split(','))
        for host, environ, release, *_ in HOSTS:
            with self.subTest(host=host):
                self.assertEqual(conf_settings(release, **environ)['html_sidebars']['**'],
                                 [brand, 'sidebar/versions.html', *rest])


class Switch(html.parser.HTMLParser):
    """The rendered switch: its label, each entry's text, URL and whether it is current, and its note."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.nav: dict[str, str | None] = {}
        self.label = ''
        self.entries: list[tuple[str, str | None, bool]] = []
        self.notes: list[str] = []
        self.stack: list[tuple[str, dict[str, str | None]]] = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == 'nav':
            self.nav = dict(attrs)
        self.stack.append((tag, dict(attrs)))

    def handle_endtag(self, tag: str) -> None:
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        if not data.strip() or not self.stack:
            return
        tag, attrs = self.stack[-1]
        if tag == 'strong':
            self.label += data
        elif tag in ('a', 'span'):
            self.entries.append((data, attrs.get('href'), attrs.get('aria-current') == 'page'))
        elif tag == 'p' and 'sidebar-versions-note' in (attrs.get('class') or ''):
            self.notes.append(data)


@unittest.skipUnless(HAS_JINJA2, NO_JINJA2)
class TestTheSwitch(unittest.TestCase):
    """The sidebar template, rendered with each host's ``html_context`` (#231)."""

    PAGES = ('index', 'contributing/workflows')

    def setUp(self) -> None:
        shipped(CONF)

    def render(self, context: dict[str, Any], pagename: str) -> Switch:
        import jinja2  # pylint: disable=import-outside-toplevel
        template = jinja2.Environment(autoescape=True).from_string(TEMPLATE.read_text(encoding='utf-8'))
        return Switch(template.render(pagename=pagename, file_suffix='.html',
                                      content_root='../' * pagename.count('/') or './', **context))

    def test_each_version_opens_the_same_page(self) -> None:
        """On Read the Docs, bar the build's own, and ``stable`` on the other host."""
        for host, environ, release, version, label, switch in HOSTS:
            context = conf_settings(release, **environ)['html_context']
            for pagename in self.PAGES:
                rendered = self.render(context, pagename)
                page = f'{SITE}{pagename}.html'
                with self.subTest(host=host, pagename=pagename):
                    self.assertEqual(rendered.nav,
                                     {'class': 'sidebar-versions', 'aria-label': 'Documentation versions'})
                    self.assertEqual(rendered.label, label)
                    self.assertEqual(
                        [(text, href and urllib.parse.urljoin(page, href), current)
                         for text, href, current in rendered.entries],
                        [*((name, f'{stable(environ)}{pagename}.html', False) if slug == 'stable' else
                           (name, None, True) if slug == version else
                           (name, f'{READ_THE_DOCS}en/{slug}/{pagename}.html', False) for slug, name in switch),
                         ('all releases', f'{SITE}changelog.html', False)])

    def test_stable_crosses_to_the_other_host(self) -> None:
        """Every Read the Docs build's ``stable`` opens GitHub Pages, and GitHub Pages' opens Read the Docs."""
        pagename = 'contributing/workflows'
        for host, environ, release, *_ in HOSTS:
            rendered = self.render(conf_settings(release, **environ)['html_context'], pagename)
            target = (f'{SITE}{pagename}.html' if environ else
                      f'{READ_THE_DOCS}en/stable/{pagename}.html')
            with self.subTest(host=host):
                self.assertEqual([(href, current) for text, href, current in rendered.entries if text == 'stable'],
                                 [(target, False)])

    def test_only_github_pages_says_where_the_others_are(self) -> None:
        for host, environ, release, *_ in HOSTS:
            rendered = self.render(conf_settings(release, **environ)['html_context'], 'index')
            with self.subTest(host=host):
                self.assertEqual(rendered.notes, [] if environ else ['latest and each release are on Read the Docs'])


if __name__ == '__main__':
    unittest.main()
