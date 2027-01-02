"""#160: the :file:`util/release_*.py` scripts, run as Create Release's steps run them.

* :class:`TestReleaseTags` runs each command of ``release_tags.py`` in a clone of
  a scratch bare repository, standing in for ``origin``, ``check`` on a dispatch
  (#614) and a ``workflow_run`` (#620) too.
* :class:`TestReleaseUpload` runs ``release_upload.py`` against a stand-in ``gh``,
  and its ``--jq`` filter with ``jq`` over a release's assets.
* :class:`TestReleaseConda` reads stand-in Anaconda replies, retried through a
  stand-in opener as ``curl --retry 3`` retries, within the ``conda`` job's cap
  (#425), runs ``build`` against a stand-in ``conda``, and ``downloaded`` over a
  scratch download.
* :class:`TestReleaseStatus` runs ``release_status.py`` over the shapes a run can
  end in, a refused dispatch and the release App's tag push included (#614), and
  a ``workflow_run`` whose version is tagged already (#620).

Each repository sets git's automatic maintenance off, as
:mod:`tests.project.test_git_repo_maintenance_off` requires. The workflow's side
of each step is :mod:`tests.project.test_create_release`'s.

"""

from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import threading
import time
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
UTIL = ROOT / 'util'
#: git's automatic maintenance off, in every repository, and receive-pack's in the bare one.
MAINTENANCE = {'maintenance.auto': 'false', 'maintenance.autoDetach': 'false', 'gc.auto': '0',
               'gc.autoDetach': 'false'}
BARE = {**MAINTENANCE, 'receive.autogc': 'false'}


def load(name: str) -> ModuleType:
    """:file:`util/<name>.py`, which is a script and not a package, with :file:`util/` on :data:`sys.path`."""
    spec = importlib.util.spec_from_file_location(name, UTIL / f'{name}.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(UTIL))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(UTIL))
    return module


release_conda = load('release_conda')
release_status = load('release_status')
release_upload = load('release_upload')


def outputs(path: pathlib.Path) -> dict[str, str]:
    """The ``name=value`` and ``name<<EOF`` outputs in the ``$GITHUB_OUTPUT`` file at ``path``."""
    found, lines = {}, iter(path.read_text(encoding='utf-8').splitlines()) if path.exists() else iter(())
    for line in lines:
        name, sep, value = line.partition('=')
        if not sep:
            name, _, delimiter = line.partition('<<')
            value = '\n'.join(iter(lambda: next(lines), delimiter))
        found[name] = value
    return found


class Scratch(unittest.TestCase):
    """A scratch directory, and an environment isolated from the caller's git and ``PATH`` extras."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-160-')
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        home = self.root / 'home'
        home.mkdir()
        self.output = self.root / 'output'
        # Coverage's own variables pass through, so a coverage run follows the scripts.
        self.env = {**{key: value for key, value in os.environ.items() if key.startswith('COVERAGE_')},
                    'PATH': os.pathsep.join((str(self.bin), os.environ.get('PATH', ''))), 'HOME': str(home),
                    'XDG_CONFIG_HOME': str(home / '.config'), 'GIT_CONFIG_NOSYSTEM': '1', 'LC_ALL': 'C',
                    'GITHUB_OUTPUT': str(self.output), 'GITHUB_REPOSITORY': 'JarryShaw/DictDumper'}

    def stub(self, name: str, source: str) -> None:
        """Put a Python program named ``name`` first on ``PATH``."""
        path = self.bin / name
        path.write_text(f'#!{sys.executable}\n{source}', encoding='utf-8')
        path.chmod(0o755)

    def script(self, name: str, *args: str, cwd: pathlib.Path | None = None,
               **env: str) -> subprocess.CompletedProcess[str]:
        """Run ``python util/<name>.py args`` as a step runs it, ``env`` on top of :attr:`env`."""
        return subprocess.run([sys.executable, '-B', str(UTIL / f'{name}.py'), *args], cwd=cwd or self.root,  # nosec
                              env={**self.env, **env}, capture_output=True, text=True, check=False, timeout=120)


#: The variables ``version_check``'s and ``github``'s checks pass on a dispatch on ``main`` (#614).
DISPATCH = {'DICTDUMPER_EVENT_NAME': 'workflow_dispatch', 'DICTDUMPER_REF': 'refs/heads/main'}
#: The variables ``github``'s check passes on a ``workflow_run``, and ``version_check``'s, which outputs whether the
#: version is tagged (#620).
RUN = {'DICTDUMPER_EVENT_NAME': 'workflow_run', 'DICTDUMPER_REF': 'refs/heads/main'}
FIRST = {**RUN, 'DICTDUMPER_SKIP_TAGGED': 'true'}


class TestReleaseTags(Scratch):
    """``check`` and ``conda`` in a clone, against a bare ``origin``."""

    def setUp(self) -> None:
        super().setUp()
        if shutil.which('git') is None:
            raise unittest.SkipTest('git not found on PATH')
        for name, value in (('user.name', 't'), ('user.email', 't@example.com'), *MAINTENANCE.items()):
            self.git('config', '--global', name, value, cwd=self.root)
        self.origin, self.clone = self.root / 'origin.git', self.root / 'clone'
        self.git('init', '-q', '--bare', str(self.origin), cwd=self.root)
        for name, value in BARE.items():
            self.git('config', name, value, cwd=self.origin)
        self.git('clone', '-q', str(self.origin), str(self.clone), cwd=self.root)
        for name, value in MAINTENANCE.items():
            self.git('config', name, value)
        self.git('commit', '-q', '--allow-empty', '-m', 'one')
        self.first = self.git('rev-parse', 'HEAD')
        self.git('commit', '-q', '--allow-empty', '-m', 'two')
        self.run_sha = self.git('rev-parse', 'HEAD')
        self.git('push', '-q', 'origin', 'HEAD:refs/heads/main')

    def git(self, *args: str, cwd: pathlib.Path | None = None) -> str:
        result = subprocess.run(['git', *args], cwd=cwd or self.clone, env=self.env, check=True,  # nosec: B603 B607
                                capture_output=True, text=True, timeout=60)
        return result.stdout.strip()

    def tag_origin(self, tag: str, commit: str) -> None:
        """Tag ``commit`` on ``origin`` alone, as a tag pushed from elsewhere."""
        self.git('tag', '-m', tag, tag, commit, cwd=self.origin)

    def remote_refs(self) -> dict[str, str]:
        lines = self.git('for-each-ref', '--format=%(refname) %(objecttype) %(*objectname)%(objectname)',
                         cwd=self.origin).splitlines()
        return {ref: rest for ref, _, rest in (line.partition(' ') for line in lines)}

    def tags(self, command: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self.script('release_tags', command, cwd=self.clone, DICTDUMPER_RUN_SHA=self.run_sha, **env)

    def test_check_passes_where_every_tag_names_the_run_commit(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        self.tag_origin('conda-1.0.0+0', self.run_sha)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.0 conda-1.0.0+0')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [f'v1.0.0 -> {self.run_sha}', f'conda-1.0.0+0 -> {self.run_sha}'])

    def test_check_refuses_a_tag_elsewhere_or_missing(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        self.tag_origin('v1.0.1', self.first)
        for tags, refused, resolved in (('v1.0.1', 'v1.0.1', self.first), ('v1.0.0 v1.0.2', 'v1.0.2', 'no commit')):
            with self.subTest(tags=tags):
                result = self.tags('check', DICTDUMPER_TAGS=tags)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"::error title={refused} is not this run's commit::{refused} resolves to "
                              f"'{resolved}', not {self.run_sha}", result.stdout)

    def test_check_follows_a_tag_moved_on_origin(self) -> None:
        """A local tag that ``origin`` has since moved is fetched over, as a moved release tag is."""
        self.git('tag', 'v1.0.0', self.run_sha)
        self.tag_origin('v1.0.0', self.first)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.0')
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(f"resolves to '{self.first}'", result.stdout)

    def test_a_dispatch_on_main_passes_a_tag_not_created_yet(self) -> None:
        """#614: ``github`` creates it at the run's commit; one there already passes as on a tag push."""
        self.tag_origin('v1.0.0', self.run_sha)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.0 v1.0.1', **DISPATCH)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            f'v1.0.0 -> {self.run_sha}',
            f'::notice title=v1.0.1 is not tagged yet::v1.0.1 does not exist yet, so github creates it at '
            f'{self.run_sha} once the release is approved.'])
        self.assertNotIn('refs/tags/v1.0.1', self.remote_refs())

    def test_a_dispatch_still_refuses_a_tag_elsewhere(self) -> None:
        self.tag_origin('v1.0.1', self.first)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.1', **DISPATCH)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(f"::error title=v1.0.1 is not this run's commit::v1.0.1 resolves to '{self.first}'",
                      result.stdout)

    def test_a_tag_push_and_a_check_with_no_event_need_the_tag(self) -> None:
        """A tag push, and the checks after ``github``, which pass no event, need the tag."""
        for env in ({}, {'DICTDUMPER_EVENT_NAME': 'push', 'DICTDUMPER_REF': 'refs/tags/v1.0.0'}):
            with self.subTest(env=env):
                result = self.tags('check', DICTDUMPER_TAGS='v1.0.1', **env)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("resolves to 'no commit'", result.stdout)

    def test_a_dispatch_off_main_is_refused_before_any_tag_is_read(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        for ref in ('refs/heads/develop', 'refs/tags/v1.0.0', 'refs/heads/main2'):
            with self.subTest(ref=ref):
                result = self.tags('check', DICTDUMPER_TAGS='v1.0.0', DICTDUMPER_EVENT_NAME='workflow_dispatch',
                                   DICTDUMPER_REF=ref)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(result.stdout.splitlines(), [
                    f'::error title=Create Release dispatched off main::This run was dispatched on {ref}, and a '
                    'dispatch creates its release tag, which Create Release does on refs/heads/main alone, so this '
                    'run releases nothing. Dispatch it on main, or push the v<version> tag.'])

    def test_a_workflow_run_tagged_at_any_commit_releases_nothing(self) -> None:
        """#620: ``version_check``'s check outputs ``DICTDUMPER_TAG_EXISTS=true`` and passes, for a tag here or at
        another commit, annotated or not, as a push after a release that leaves ``__version__`` alone reads the
        released version. On a dispatch or a tag push the flag changes nothing: a tag elsewhere is refused, and no
        output is written."""
        for commit, message in ((self.run_sha, ('-m', 'v1.0.0')), (self.first, ('-m', 'v1.0.0')), (self.first, ())):
            with self.subTest(commit=commit, annotated=bool(message)):
                self.git('tag', '-f', *message, 'v1.0.0', commit, cwd=self.origin)
                self.output.unlink(missing_ok=True)
                result = self.tags('check', DICTDUMPER_TAGS='v1.0.0', **FIRST)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(outputs(self.output), {'DICTDUMPER_TAG_EXISTS': 'true'})
                self.assertEqual(result.stdout.splitlines(), [
                    f'::notice title=v1.0.0 is released already::v1.0.0 already names {commit}, so that release is '
                    'done and this run releases nothing: the gate and every publisher skip.'])
        self.output.unlink()
        for env in (DISPATCH, {'DICTDUMPER_EVENT_NAME': 'push', 'DICTDUMPER_REF': 'refs/tags/v1.0.0'}):
            with self.subTest(env=env):
                result = self.tags('check', DICTDUMPER_TAGS='v1.0.0', DICTDUMPER_SKIP_TAGGED='true', **env)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"v1.0.0 resolves to '{self.first}'", result.stdout)
                self.assertFalse(self.output.exists())

    def test_a_workflow_run_untagged_outputs_false_and_passes(self) -> None:
        """#620: ``github`` creates the tag, as on a dispatch. A tag whose name merely ends in it is another tag."""
        self.tag_origin('x/refs/tags/v1.0.1', self.first)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.1', **FIRST)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(outputs(self.output), {'DICTDUMPER_TAG_EXISTS': 'false'})
        self.assertEqual(result.stdout.splitlines(), [
            f'::notice title=v1.0.1 is not tagged yet::v1.0.1 does not exist yet, so github creates it at '
            f'{self.run_sha} once the release is approved.'])
        self.assertNotIn('refs/tags/v1.0.1', self.remote_refs())

    def test_a_workflow_run_reads_each_tag_it_is_given(self) -> None:
        """#620: a tag there, at any commit, outputs ``DICTDUMPER_TAG_EXISTS=true`` after one that is not."""
        self.tag_origin('v1.0.0', self.first)
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.1 v1.0.0', **FIRST)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(outputs(self.output), {'DICTDUMPER_TAG_EXISTS': 'true'})

    def test_a_workflow_run_that_cannot_read_origin_fails_and_outputs_nothing(self) -> None:
        """#620: a tag it cannot see may exist, so a failed read is never taken for an untagged version, which
        would ask for the approval of a release that is done."""
        self.tag_origin('v1.0.0', self.run_sha)
        self.git('remote', 'set-url', 'origin', str(self.root / 'gone.git'))
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.0', **FIRST)
        self.assertEqual(result.returncode, 128, result.stdout + result.stderr)
        self.assertFalse(self.output.exists())
        self.assertEqual(result.stdout.splitlines(), [
            '::error title=v1.0.0 could not be read::git ls-remote could not read v1.0.0 on origin, status 128, so '
            'whether that version is released already is unknown and this run releases nothing. Re-run it once '
            'origin answers.'])

    def test_githubs_check_on_a_workflow_run_keeps_a_dispatchs_rules(self) -> None:
        """#620: without ``DICTDUMPER_SKIP_TAGGED``, a tag missing passes, one here passes and one elsewhere is
        refused, and no output is written."""
        self.tag_origin('v1.0.0', self.run_sha)
        self.tag_origin('v1.0.2', self.first)
        for tags, status in (('v1.0.0', 0), ('v1.0.1', 0), ('v1.0.2', 1)):
            with self.subTest(tags=tags):
                result = self.tags('check', DICTDUMPER_TAGS=tags, **RUN)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertFalse(self.output.exists())
        self.assertIn(f"::error title=v1.0.2 is not this run's commit::v1.0.2 resolves to '{self.first}'",
                      result.stdout)

    def test_an_unresolvable_run_sha_ends_with_gits_status(self) -> None:
        for command in ('check', 'conda'):
            with self.subTest(command=command):
                result = self.script('release_tags', command, cwd=self.clone, DICTDUMPER_RUN_SHA='f' * 40,
                                     DICTDUMPER_TAGS='v1.0.0', DICTDUMPER_VERSION='1.0.0')
                self.assertEqual(result.returncode, 128, result.stderr)

    def test_a_missing_git_is_status_127(self) -> None:
        result = self.tags('check', DICTDUMPER_TAGS='v1.0.0', PATH=str(self.bin))
        self.assertEqual((result.returncode, result.stderr), (127, 'git: command not found\n'))

    def test_conda_ends_with_a_refused_pushs_status(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        hook = self.origin / 'hooks' / 'pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n', encoding='utf-8')
        hook.chmod(0o755)
        before = self.remote_refs()
        result = self.tags('conda', DICTDUMPER_VERSION='1.0.0')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn('conda-1.0.0+0 ->', result.stdout)
        self.assertEqual(self.remote_refs(), before)

    def test_conda_tags_the_run_commit_and_pushes_no_branch(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        before = self.remote_refs()
        result = self.tags('conda', DICTDUMPER_VERSION='1.0.0')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1], f'conda-1.0.0+0 -> {self.run_sha}')
        after = self.remote_refs()
        self.assertEqual(set(after) - set(before), {'refs/tags/conda-1.0.0+0'})
        self.assertEqual({ref: after[ref] for ref in before}, before)
        self.assertEqual(after['refs/tags/conda-1.0.0+0'].split(' ')[0], 'tag')
        self.assertEqual(self.git('rev-parse', 'conda-1.0.0+0^{commit}', cwd=self.origin), self.run_sha)

    def test_conda_leaves_a_re_runs_tag_alone(self) -> None:
        self.tag_origin('v1.0.0', self.run_sha)
        self.tag_origin('conda-1.0.0+0', self.run_sha)
        before = self.remote_refs()
        result = self.tags('conda', DICTDUMPER_VERSION='1.0.0')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('::notice title=conda-1.0.0+0 already tagged::', result.stdout)
        self.assertEqual(self.remote_refs(), before)

    def test_conda_never_moves_a_tag_or_tags_another_release(self) -> None:
        for tagged in ({'v1.0.0': 'first'}, {'v1.0.0': 'run', 'conda-1.0.0+0': 'first'}):
            with self.subTest(tagged=tagged):
                self.setUp()
                for tag, which in tagged.items():
                    self.tag_origin(tag, self.first if which == 'first' else self.run_sha)
                before = self.remote_refs()
                result = self.tags('conda', DICTDUMPER_VERSION='1.0.0')
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn('::error title=', result.stdout)
                self.assertEqual(self.remote_refs(), before)

    def test_conda_pushes_its_tag_alone_and_unforced(self) -> None:
        """The push adds the tag alone and moves no ref, even a tag the checks before it missed (#222).

        The run commit is ahead of ``origin``'s ``main`` and reaches ``origin`` under its
        ``v*`` tag alone, so any branch refspec moves ``main`` or adds a branch. With
        ``origin`` hiding its ``conda-*`` tag from fetches, as a failed fetch leaves it
        unseen, the script pushes over it, and only ``--force`` moves it.

        """
        for hidden, status in ((False, 0), (True, 1)):
            with self.subTest(hidden=hidden):
                self.setUp()
                self.git('commit', '-q', '--allow-empty', '-m', 'three')
                self.run_sha = self.git('rev-parse', 'HEAD')
                self.git('tag', '-m', 'v1.0.0', 'v1.0.0', self.run_sha)
                self.git('push', '-q', 'origin', 'refs/tags/v1.0.0')
                if hidden:
                    self.tag_origin('conda-1.0.0+0', self.first)
                    self.git('config', 'uploadpack.hideRefs', 'refs/tags/conda-1.0.0+0', cwd=self.origin)
                before = self.remote_refs()
                result = self.tags('conda', DICTDUMPER_VERSION='1.0.0')
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                after = self.remote_refs()
                self.assertEqual({ref: after[ref] for ref in before}, before)
                self.assertEqual(set(after) - set(before), set() if hidden else {'refs/tags/conda-1.0.0+0'})


#: What ``release view`` writes for a release holding the source distribution and a
#: partial upload, as :data:`ASSETS` gives them.
VIEW = 'dictdumper-1.0.0.tar.gz\tuploaded\npartial.whl\tstarter\n'
#: The assets ``gh release view --json assets`` writes for that release, some fields left out.
ASSETS = {'assets': [
    {'apiUrl': 'https://api.github.com/repos/JarryShaw/DictDumper/releases/assets/1', 'contentType': 'application/gzip',
     'downloadCount': 3, 'label': 'Source distribution', 'name': 'dictdumper-1.0.0.tar.gz', 'size': 52034,
     'state': 'uploaded'},
    {'apiUrl': 'https://api.github.com/repos/JarryShaw/DictDumper/releases/assets/2', 'contentType': 'application/zip',
     'downloadCount': 0, 'label': '', 'name': 'partial.whl', 'size': 0, 'state': 'starter'},
]}
#: A ``gh`` that logs its arguments, prints ``$GH_VIEW`` for ``release view``,
#: and exits ``$GH_VIEW_STATUS`` or ``$GH_UPLOAD_STATUS``.
FAKE_GH = '''\
import os, sys
with open(os.environ['GH_LOG'], 'a') as log:
    log.write(' '.join(sys.argv[1:]) + '\\n')
if sys.argv[1:3] == ['release', 'view']:
    sys.stdout.write(os.environ.get('GH_VIEW', ''))
    sys.exit(int(os.environ.get('GH_VIEW_STATUS', '0')))
sys.exit(int(os.environ.get('GH_UPLOAD_STATUS', '0')))
'''


class TestReleaseUpload(Scratch):
    """``release_upload.py`` against a stand-in ``gh``."""

    def setUp(self) -> None:
        super().setUp()
        self.stub('gh', FAKE_GH)
        self.log = self.root / 'gh.log'
        (self.root / 'dist').mkdir()
        for name in ('dictdumper-1.0.0-cp315-none-any.whl', 'dictdumper-1.0.0.tar.gz', 'partial.whl'):
            (self.root / 'dist' / name).write_text(name, encoding='utf-8')

    def upload(self, assets: str, view: str = '', **env: str) -> subprocess.CompletedProcess[str]:
        return self.script('release_upload', DICTDUMPER_RELEASE_TAG='v1.0.0', DICTDUMPER_ASSETS=assets,
                           GH_LOG=str(self.log), GH_VIEW=view, **env)

    def calls(self) -> list[str]:
        return self.log.read_text(encoding='utf-8').splitlines()

    @unittest.skipIf(shutil.which('jq') is None, 'needs jq')
    def test_the_filter_reads_each_assets_name_and_state(self) -> None:
        """:data:`~util.release_upload.ASSETS_JQ`, run with ``jq -r`` as gh runs a ``--jq``, over :data:`ASSETS`."""
        jq = [str(shutil.which('jq')), '-r', release_upload.ASSETS_JQ]
        done = subprocess.run(jq, input=json.dumps(ASSETS), capture_output=True, text=True, check=True,  # nosec: B603
                              timeout=30)
        self.assertEqual(done.stdout, VIEW)
        self.assertEqual(release_upload.states(done.stdout),
                         {'dictdumper-1.0.0.tar.gz': 'uploaded', 'partial.whl': 'starter'})

    def test_a_name_listed_twice_keeps_its_last_state(self) -> None:
        self.assertEqual(release_upload.states('a.whl\tstarter\na.whl\tuploaded\n'), {'a.whl': 'uploaded'})

    def test_each_state_is_handled(self) -> None:
        result = self.upload('dist/*', VIEW)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        repo = '--repo JarryShaw/DictDumper'
        self.assertEqual(self.calls(), [
            f'release view v1.0.0 {repo} --json assets --jq {release_upload.ASSETS_JQ}',
            f'release upload v1.0.0 dist/dictdumper-1.0.0-cp315-none-any.whl {repo}',
            f'release upload v1.0.0 dist/partial.whl {repo} --clobber',
        ])
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith('::')], [
            "::notice title=dictdumper-1.0.0.tar.gz already on v1.0.0::Left as published: this run's rebuild is not "
            'byte-identical to it.',
            "::warning title=partial.whl uploaded again::v1.0.0 holds it in state 'starter', not 'uploaded', so this "
            'file replaces it.'])
        self.assertIn('dictdumper-1.0.0-cp315-none-any.whl -> v1.0.0', result.stdout)

    def test_a_pattern_matching_nothing_is_an_error(self) -> None:
        result = self.upload('dist/*.whl\nnowhere/*.tar.bz2')
        self.assertEqual(result.returncode, 1)
        self.assertIn("::error title=Nothing to upload::'nowhere/*.tar.bz2' matches no file", result.stdout)

    def test_a_failing_gh_ends_with_its_status(self) -> None:
        for env, calls in (({'GH_VIEW_STATUS': '1'}, 1), ({'GH_UPLOAD_STATUS': '4'}, 2)):
            with self.subTest(env=env):
                self.log.unlink(missing_ok=True)
                result = self.upload('dist/*.whl', **env)
                self.assertEqual(result.returncode, int(next(iter(env.values()))))
                self.assertEqual(len(self.calls()), calls)

    def test_no_gh_is_the_shells_127(self) -> None:
        (self.bin / 'gh').unlink()
        result = self.upload('dist/*', PATH=str(self.bin))
        self.assertEqual(result.returncode, 127)
        self.assertIn('gh: command not found', result.stderr)


#: Anaconda's release record, cut to what the check reads: a per-platform build, as
#: 0.8.5's and 1.0.0a1's are, and the noarch one.
REPLY = {'distributions': [{'attrs': {'subdir': 'linux-64', 'build': 'py313_0'}},
                           {'attrs': {'subdir': 'noarch', 'build': 'py_0'}}]}
#: A release record holding the per-platform builds alone.
PER_PLATFORM = {'distributions': REPLY['distributions'][:1]}
#: Seconds :func:`release_conda.fetch` gives a read, on each address in turn.
TIMEOUT = 60
#: ``curl --retry 3``'s waits before its retries, which PyPCAPKit's leg check reads with (#425).
CURL_WAITS = (1, 2, 4)
#: The fewest minutes the ``conda`` job keeps beside the leg check's deadline, for its other steps, which take
#: under one.
CONDA_REST = 5


def opener(*answers: Any) -> mock.MagicMock:
    """A stand-in ``urlopen`` that raises each exception of ``answers`` in turn and replies each status with a body.

    A status is ``(status, body)``: a ``200`` opens a reply whose body is ``body`` as JSON, and any other raises
    :exc:`urllib.error.HTTPError` with it, as ``urlopen`` does.

    """
    def answer(url: str, timeout: float) -> Any:  # pylint: disable=unused-argument
        given = next(queue)
        if isinstance(given, BaseException):
            raise given
        status, body = given
        if status != 200:
            raise release_conda.urllib.error.HTTPError(url, status, 'Refused', {}, None)
        reply = mock.MagicMock(status=status)
        reply.__enter__.return_value = reply
        reply.read.return_value = json.dumps(body).encode()
        return reply

    queue = iter(answers)
    return mock.MagicMock(side_effect=answer)


#: A ``conda`` that writes ``$CONDA_BUILT``, a path under ``--output-folder``, unless it fails with ``$CONDA_STATUS``.
FAKE_CONDA = '''\
import os, sys
with open(os.environ['CONDA_LOG'], 'a') as log:
    log.write(' '.join(sys.argv[1:]) + '\\n')
status = int(os.environ.get('CONDA_STATUS', '0'))
if not status and os.environ.get('CONDA_BUILT'):
    out = sys.argv[sys.argv.index('--output-folder') + 1]
    path = os.path.join(out, os.environ['CONDA_BUILT'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').close()
sys.exit(status)
'''


class TestReleaseConda(Scratch):
    """``leg`` over stand-in replies, ``build`` against a stand-in ``conda``, and ``downloaded``."""

    def test_a_package_is_published_only_for_its_platform_and_build(self) -> None:
        """#384: a noarch build string is ``py_<number>``, so no per-platform build is the noarch package."""
        self.assertEqual((release_conda.PLATFORMS, release_conda.BUILD), ({'ubuntu-latest': 'noarch'}, 'py'))
        for platform, tag, expected in (('noarch', 'py', True), ('linux-64', 'py313', True),
                                        ('linux-64', 'py', False), ('noarch', 'py313', False),
                                        ('osx-arm64', 'py', False)):
            with self.subTest(platform=platform, tag=tag):
                self.assertIs(release_conda.published(REPLY, platform, tag), expected)
        for reply in (None, [], {'distributions': None}, {'distributions': [None, {'attrs': None}, {'attrs': {}}]}):
            with self.subTest(reply=reply):
                self.assertFalse(release_conda.published(reply, 'noarch', 'py'))

    def leg(self, fetched: tuple[int, Any], runner: str = 'ubuntu-latest') -> tuple[int, str]:
        # No DICTDUMPER_PYTHON_VERSION: one package serves every Python (#384).
        env = {'DICTDUMPER_VERSION': '1.0.0', 'DICTDUMPER_CONDA_OS': runner, 'GITHUB_OUTPUT': str(self.output)}
        printed = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(printed):
            with mock.patch.object(release_conda, 'fetch', return_value=fetched) as fetch:
                status = release_conda.main(['leg'])
        fetch.assert_called_once_with('https://api.anaconda.org/release/jarryshaw/dictdumper/1.0.0')
        return status, printed.getvalue()

    def test_leg_outputs_whether_anaconda_has_it(self) -> None:
        for fetched, runner, exists in (((200, REPLY), 'ubuntu-latest', 'true'),
                                        ((200, PER_PLATFORM), 'ubuntu-latest', 'false'),
                                        ((200, REPLY), 'macos-latest', 'false'),
                                        ((203, REPLY), 'ubuntu-latest', 'false'),
                                        ((404, None), 'ubuntu-latest', 'false'),
                                        ((0, None), 'ubuntu-latest', 'false')):
            with self.subTest(fetched=fetched[0], runner=runner):
                self.output.unlink(missing_ok=True)
                status, printed = self.leg(fetched, runner)
                self.assertEqual(status, 0)
                self.assertEqual(outputs(self.output), {'DICTDUMPER_LEG_EXISTS': exists})
                self.assertEqual('::notice title=Conda leg already published::' in printed, exists == 'true')

    def test_a_leg_anaconda_has_is_not_uploaded_again(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        steps = _workflows.steps('create-release.yml', 'conda')
        (check,) = [step for step in steps if step.get('id') == 'check_leg']
        self.assertEqual(check['run'], 'python3 util/release_conda.py leg')
        (upload,) = [step for step in steps if step.get('name') == 'Upload conda packages to Anaconda']
        self.assertEqual(upload['if'], "${{ steps.check_leg.outputs.DICTDUMPER_LEG_EXISTS != 'true' }}")

    def test_fetch_reads_a_reply_and_survives_a_failure(self) -> None:
        reply = self.root / 'reply.json'
        reply.write_text(json.dumps(REPLY), encoding='utf-8')
        # A file reply has no HTTP status, which fetch() retries as unread, so its waits are mocked here too.
        with mock.patch.object(release_conda.time, 'sleep'):
            self.assertEqual(release_conda.fetch(reply.as_uri())[1], REPLY)
        with mock.patch.object(release_conda.time, 'sleep') as sleep:
            self.assertEqual(release_conda.fetch((self.root / 'missing').as_uri()), (0, None))
        self.assertEqual(sleep.call_count, len(release_conda.WAITS))
        refused = release_conda.urllib.error.HTTPError(release_conda.ANACONDA_URL, 404, 'Not Found', {}, None)
        with self.subTest(error='HTTPError'), mock.patch.object(release_conda.time, 'sleep'):
            with mock.patch.object(release_conda.urllib.request, 'urlopen', side_effect=refused):
                self.assertEqual(release_conda.fetch(release_conda.ANACONDA_URL), (404, None))
        # read() answers (0, None) for a thread that raised too, so request() is read directly, over each failure it
        # meets: OSErrors, json.load()'s JSONDecodeError (a ValueError) and HTTPExceptions that are no OSError (#415).

        def reply(**read: Any) -> mock.MagicMock:
            answer = mock.MagicMock(status=200)
            answer.__enter__.return_value = answer
            answer.read.configure_mock(**read)
            return answer
        down = release_conda.urllib.error.URLError(ConnectionRefusedError(111, 'Connection refused'))
        reset = reply(side_effect=ConnectionResetError(104, 'Connection reset by peer'))
        cut = reply(side_effect=http.client.IncompleteRead(b'{"distribut', 89))
        for error, urlopen in (('URLError', {'side_effect': down}), ('ConnectionResetError', {'return_value': reset}),
                               ('JSONDecodeError', {'return_value': reply(return_value=b'<html>')}),
                               ('BadStatusLine', {'side_effect': http.client.BadStatusLine('garbage')}),
                               ('IncompleteRead', {'return_value': cut})):
            with self.subTest(error=error), mock.patch.object(release_conda.urllib.request, 'urlopen', **urlopen):
                self.assertEqual(release_conda.request(release_conda.ANACONDA_URL), (0, None))

    def fetched(self, *answers: Any) -> tuple[tuple[int, Any], int, list[float]]:
        """:func:`release_conda.fetch`'s answer, its reads and its waits, over :func:`opener`'s ``answers``."""
        urlopen = opener(*answers)
        with mock.patch.object(release_conda.urllib.request, 'urlopen', urlopen):
            with mock.patch.object(release_conda.time, 'sleep') as sleep:
                answer = release_conda.fetch(release_conda.ANACONDA_URL)
        return answer, urlopen.call_count, [call.args[0] for call in sleep.call_args_list]

    def test_fetch_retries_a_read_that_fails_as_curl_does(self) -> None:
        """#425: a blip on a re-run would read a published package as unread, and the upload would run again."""
        self.assertEqual(release_conda.WAITS, CURL_WAITS)
        down = release_conda.urllib.error.URLError(ConnectionRefusedError(111, 'Connection refused'))
        for failure in (down, TimeoutError('timed out'), http.client.RemoteDisconnected('closed'),
                        (408, None), (429, None), (500, None), (502, None), (503, None), (504, None)):
            with self.subTest(failure=failure):
                self.assertEqual(self.fetched(failure, failure, (200, REPLY)), ((200, REPLY), 3, [1, 2]))

    def test_fetch_gives_up_after_its_last_retry(self) -> None:
        answers = [(503, None)] * (len(CURL_WAITS) + 2)
        self.assertEqual(self.fetched(*answers), ((503, None), len(CURL_WAITS) + 1, list(CURL_WAITS)))
        self.assertEqual(self.fetched(*[TimeoutError()] * 5), ((0, None), len(CURL_WAITS) + 1, list(CURL_WAITS)))

    def test_fetch_takes_any_other_status_at_once(self) -> None:
        # A 404 is the first run's answer, for a version Anaconda has never had.
        for status in (404, 403, 400, 501):
            with self.subTest(status=status):
                self.assertEqual(self.fetched((status, None), (200, REPLY)), ((status, None), 1, []))
        self.assertEqual(self.fetched((200, REPLY), (503, None)), ((200, REPLY), 1, []))

    def test_fetch_stops_at_its_deadline(self) -> None:
        # Three reads and their waits leave less than the last wait, which is cut short, and no read follows.
        clock = [0.0]
        deadline, cost = release_conda.DEADLINE, 58.5

        def lagging(url: str, seconds: float) -> tuple[int, Any]:  # pylint: disable=unused-argument
            clock[0] += min(cost, seconds)
            return 503, None

        def wait(seconds: float) -> None:
            clock[0] += seconds

        with mock.patch.object(release_conda, 'read', side_effect=lagging) as read:
            with mock.patch.object(release_conda.time, 'monotonic', side_effect=lambda: clock[0]):
                with mock.patch.object(release_conda.time, 'sleep', side_effect=wait) as sleep:
                    self.assertEqual(release_conda.fetch(release_conda.ANACONDA_URL), (503, None))
        self.assertEqual([call.args[1] for call in read.call_args_list],
                         [deadline, deadline - cost - 1, deadline - 2 * cost - 3])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2, deadline - 3 * cost - 3])
        self.assertEqual(clock[0], deadline)

    def test_a_stalled_read_is_given_up_at_the_deadline(self) -> None:
        # The read would find the package, had the check waited for it.
        release = threading.Event()
        self.addCleanup(release.set)

        def stalled(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            release.wait(60)
            return 200, REPLY

        before = set(threading.enumerate())
        with mock.patch.object(release_conda, 'request', side_effect=stalled) as request:
            with mock.patch.object(release_conda, 'DEADLINE', 0.5):
                start = time.monotonic()
                self.assertEqual(release_conda.fetch(release_conda.ANACONDA_URL), (0, None))
                elapsed = time.monotonic() - start
        self.assertEqual(request.call_count, 1)
        self.assertLess(elapsed, 10)
        # The stalled read is left to a daemon thread, which ends with the script.
        left = [thread for thread in threading.enumerate() if thread not in before]
        self.assertTrue(left)
        self.assertTrue(all(thread.daemon for thread in left), left)

    def test_the_deadline_holds_the_waits_and_two_stalled_reads_inside_the_job(self) -> None:
        self.assertGreaterEqual(release_conda.DEADLINE, sum(release_conda.WAITS) + 2 * TIMEOUT)
        if not _workflows.WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        job = _workflows.load('create-release.yml')['jobs']['conda']
        self.assertIn('python3 util/release_conda.py leg', [step.get('run') for step in job['steps']])
        self.assertGreaterEqual(job['timeout-minutes'] * 60 - release_conda.DEADLINE, CONDA_REST * 60)

    def test_fetch_gives_a_read_its_timeout(self) -> None:
        answer = mock.MagicMock(status=200)
        answer.__enter__.return_value = answer
        answer.read.return_value = json.dumps(REPLY).encode()
        with mock.patch.object(release_conda.urllib.request, 'urlopen', return_value=answer) as urlopen:
            self.assertEqual(release_conda.fetch(release_conda.ANACONDA_URL), (200, REPLY))
        self.assertEqual(urlopen.call_args.kwargs, {'timeout': TIMEOUT})

    def build(self, built: str, runner: str = 'ubuntu-latest', **env: str) -> subprocess.CompletedProcess[str]:
        self.stub('conda', FAKE_CONDA)
        return self.script('release_conda', 'build', DICTDUMPER_CONDA_OS=runner, DICTDUMPER_PYTHON_VERSION='3.13',
                           CONDA_LOG=str(self.root / 'conda.log'), CONDA_BUILT=built, TMPDIR=str(self.root), **env)

    def test_build_outputs_the_package_it_built(self) -> None:
        """#384: the recipe names its host Python, so ``conda build`` is given none."""
        result = self.build('noarch/dictdumper-1.0.0-py_0.tar.bz2')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith('noarch package on host Python 3.13\n'), result.stdout)
        package = outputs(self.output)['packages']
        self.assertTrue(package.endswith(os.path.join('noarch', 'dictdumper-1.0.0-py_0.tar.bz2')), package)
        self.assertTrue(os.path.isfile(package))
        out_dir = package.split(os.sep + 'noarch' + os.sep)[0]
        self.assertEqual((self.root / 'conda.log').read_text(encoding='utf-8').split(), [
            'build', os.path.join('conda', 'dictdumper'), '--package-format', '.tar.bz2', '--no-anaconda-upload',
            '--output-folder', out_dir])

    def test_build_reads_the_host_python_before_conda_runs(self) -> None:
        """#384: the recipe reads ``DICTDUMPER_PYTHON_VERSION``, so an unset one fails here, not in conda."""
        self.stub('conda', FAKE_CONDA)
        result = self.script('release_conda', 'build', DICTDUMPER_CONDA_OS='ubuntu-latest',
                             CONDA_LOG=str(self.root / 'conda.log'), CONDA_BUILT='noarch/x.tar.bz2',
                             TMPDIR=str(self.root))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("KeyError: 'DICTDUMPER_PYTHON_VERSION'", result.stderr)
        self.assertFalse((self.root / 'conda.log').exists())

    def test_build_refuses_no_package_or_another_platform(self) -> None:
        for built, runner, title in (('', 'ubuntu-latest', 'No conda package built'),
                                     ('linux-64/dictdumper-1.0.0-py315_0.tar.bz2', 'ubuntu-latest',
                                      'Wrong platform on ubuntu-latest'),
                                     ('noarch/dictdumper-1.0.0-py_0.conda', 'macos-latest',
                                      'Wrong platform on macos-latest')):
            with self.subTest(built=built, runner=runner):
                result = self.build(built, runner)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f'::error title={title}::', result.stdout)
                self.assertEqual(result.stdout.count('::error '), 1, result.stdout)
                self.assertNotIn('packages', outputs(self.output))

    def test_a_failing_or_missing_conda_ends_with_its_status(self) -> None:
        self.assertEqual(self.build('', CONDA_STATUS='3').returncode, 3)
        (self.bin / 'conda').unlink()
        result = self.script('release_conda', 'build', DICTDUMPER_CONDA_OS='ubuntu-latest',
                             DICTDUMPER_PYTHON_VERSION='3.13', PATH=str(self.bin), TMPDIR=str(self.root))
        self.assertEqual(result.returncode, 127)

    def downloaded(self, *names: str) -> subprocess.CompletedProcess[str]:
        directory = self.root / 'conda-package'
        directory.mkdir()
        for name in names:
            (directory / name).touch()
        return self.script('release_conda', 'downloaded', DICTDUMPER_PACKAGE_DIR=str(directory))

    def test_downloaded_outputs_the_package_conda_build_uploaded(self) -> None:
        """#384: ``conda`` publishes the file it downloaded, which ``conda-test`` installed."""
        result = self.downloaded('dictdumper-1.0.0-py_0.tar.bz2', 'notes.txt')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        package = str(self.root / 'conda-package' / 'dictdumper-1.0.0-py_0.tar.bz2')
        self.assertEqual(outputs(self.output), {'packages': package})
        self.assertEqual(result.stdout, package + '\n')

    def test_downloaded_refuses_a_download_with_no_package(self) -> None:
        result = self.downloaded('notes.txt')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('::error title=No conda package downloaded::No conda package was downloaded to ', result.stdout)
        self.assertNotIn('packages', outputs(self.output))


#: A run that released everything, which each case below changes.
COMPLETE = {'DICTDUMPER_VERSION_CHECK': 'success', 'DICTDUMPER_UNIT_TESTS': 'success',
            'DICTDUMPER_GITHUB_JOB': 'success', 'DICTDUMPER_TAG_JOB': 'success', 'DICTDUMPER_PYPI_JOB': 'success',
            'DICTDUMPER_CONDA_BUILD_JOB': 'success', 'DICTDUMPER_CONDA_TEST_JOB': 'success',
            'DICTDUMPER_CONDA_JOB': 'success', 'DICTDUMPER_VERSION': '1.0.0', 'DICTDUMPER_DEV_RELEASE': 'false',
            'DICTDUMPER_EVENT_NAME': 'push', 'DICTDUMPER_REF': 'refs/tags/v1.0.0', 'DICTDUMPER_ACTOR_ID': '1000001',
            'DICTDUMPER_RELEASE_APP_BOT_ID': '2000002', 'DICTDUMPER_TAG_EXISTS': ''}
#: A dispatch on ``main``, and one elsewhere, which ``version_check`` refuses (#614).
ON_MAIN = {'DICTDUMPER_EVENT_NAME': 'workflow_dispatch', 'DICTDUMPER_REF': 'refs/heads/main'}
OFF_MAIN = {'DICTDUMPER_EVENT_NAME': 'workflow_dispatch', 'DICTDUMPER_REF': 'refs/heads/develop'}
#: The release App's push of the tag ``github`` created, which the gate skips (#614).
APP_PUSH = {'DICTDUMPER_ACTOR_ID': '2000002', 'DICTDUMPER_UNIT_TESTS': 'skipped'}
#: A ``workflow_run`` on ``main``, and one whose version is tagged already, which the gate skips (#620).
ON_RUN = {'DICTDUMPER_EVENT_NAME': 'workflow_run', 'DICTDUMPER_REF': 'refs/heads/main',
          'DICTDUMPER_TAG_EXISTS': 'false'}
TAGGED = {**ON_RUN, 'DICTDUMPER_TAG_EXISTS': 'true', 'DICTDUMPER_UNIT_TESTS': 'skipped'}
SKIPPED = {name: 'skipped'
           for name in ('DICTDUMPER_GITHUB_JOB', 'DICTDUMPER_TAG_JOB', 'DICTDUMPER_PYPI_JOB',
                        'DICTDUMPER_CONDA_BUILD_JOB', 'DICTDUMPER_CONDA_TEST_JOB', 'DICTDUMPER_CONDA_JOB')}
#: What a ``tag`` that did not succeed leaves of the conda jobs after it.
CONDA_SKIPPED = {name: 'skipped'
                 for name in ('DICTDUMPER_CONDA_BUILD_JOB', 'DICTDUMPER_CONDA_TEST_JOB', 'DICTDUMPER_CONDA_JOB')}
#: ``(changes to COMPLETE, level, title, status)``, one per outcome the script reports.
STATUS_CASES = (
    ({}, 'notice', 'Release complete', 0),
    ({'DICTDUMPER_VERSION_CHECK': 'failure', 'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED},
     'warning', 'Release blocked before it could start', 0),
    ({'DICTDUMPER_VERSION_CHECK': 'skipped', 'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED},
     'warning', 'Release blocked before it could start', 0),
    ({'DICTDUMPER_DEV_RELEASE': 'true', 'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED},
     'notice', 'Nothing to release', 0),
    ({'DICTDUMPER_UNIT_TESTS': 'failure', **SKIPPED}, 'warning', 'Release blocked by the test gate', 0),
    ({'DICTDUMPER_UNIT_TESTS': 'cancelled', **SKIPPED}, 'warning', 'Release blocked by the test gate', 0),
    ({'DICTDUMPER_UNIT_TESTS': 'abandoned', **SKIPPED}, 'warning', 'Release blocked by the test gate', 0),
    ({**SKIPPED, 'DICTDUMPER_GITHUB_JOB': 'failure'}, 'warning', 'Release did not complete', 0),
    ({'DICTDUMPER_PYPI_JOB': 'failure'}, 'warning', 'Release did not complete', 0),
    ({'DICTDUMPER_TAG_JOB': 'cancelled', **CONDA_SKIPPED}, 'warning', 'Release did not complete', 0),
    # #384: a build or an install leg that failed holds the upload back.
    ({**CONDA_SKIPPED, 'DICTDUMPER_CONDA_BUILD_JOB': 'failure'}, 'warning', 'Release did not complete', 0),
    ({'DICTDUMPER_CONDA_TEST_JOB': 'failure', 'DICTDUMPER_CONDA_JOB': 'skipped'},
     'warning', 'Release did not complete', 0),
    ({'DICTDUMPER_CONDA_JOB': 'skipped'}, 'error', 'Release skipped without a cause', 1),
    ({'DICTDUMPER_CONDA_TEST_JOB': 'skipped', 'DICTDUMPER_CONDA_JOB': 'skipped'},
     'error', 'Release skipped without a cause', 1),
    ({'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED}, 'error', 'Release skipped without a cause', 1),
    # #614: a dispatch, refused off main; on main, as a tag push.
    ({**OFF_MAIN, 'DICTDUMPER_VERSION_CHECK': 'failure', 'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED},
     'warning', 'Dispatch refused', 0),
    ({**ON_MAIN, 'DICTDUMPER_VERSION_CHECK': 'failure', 'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED},
     'warning', 'Release blocked before it could start', 0),
    (ON_MAIN, 'notice', 'Release complete', 0),
    ({**ON_MAIN, 'DICTDUMPER_PYPI_JOB': 'failure'}, 'warning', 'Release did not complete', 0),
    # #614: the release App's push of the tag it created, and no other skip.
    ({**APP_PUSH, **SKIPPED}, 'notice', 'Nothing to release', 0),
    ({**APP_PUSH, **SKIPPED, 'DICTDUMPER_RELEASE_APP_BOT_ID': ''}, 'error', 'Release skipped without a cause', 1),
    ({**APP_PUSH, **SKIPPED, **ON_MAIN}, 'error', 'Release skipped without a cause', 1),
    # #620: a workflow_run tagged already, and no other skip; untagged, as a dispatch.
    ({**TAGGED, **SKIPPED}, 'notice', 'Nothing to release', 0),
    ({**TAGGED, **SKIPPED, 'DICTDUMPER_TAG_EXISTS': ''}, 'error', 'Release skipped without a cause', 1),
    ({**TAGGED, **SKIPPED, 'DICTDUMPER_EVENT_NAME': 'push'}, 'error', 'Release skipped without a cause', 1),
    (ON_RUN, 'notice', 'Release complete', 0),
    ({**ON_RUN, 'DICTDUMPER_GITHUB_JOB': 'failure', **CONDA_SKIPPED}, 'warning', 'Release did not complete', 0),
)


class TestReleaseStatus(Scratch):
    """``release_status.py`` over each outcome, as the step's ``env:`` passes them."""

    def test_each_outcome_is_one_annotation(self) -> None:
        for changes, level, title, status in STATUS_CASES:
            with self.subTest(changes=changes):
                result = self.script('release_status', **{**COMPLETE, **changes})
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
                self.assertTrue(result.stdout.startswith(f'::{level} title={title}::'), result.stdout)

    def test_a_job_no_runner_acquired_did_not_complete(self) -> None:
        """Create Release run 51703280274's ``env:``: a ``conda-test`` leg no runner acquired left it
        ``abandoned``, which GitHub does not document, and ``conda`` skipped after it. Any result but ``success``
        or ``skipped`` reads so, a value GitHub adds later included."""
        for result in ('abandoned', 'a-result-github-adds-later'):
            with self.subTest(result=result):
                proc = self.script('release_status', **{**COMPLETE, 'DICTDUMPER_CONDA_TEST_JOB': result,
                                                        'DICTDUMPER_CONDA_JOB': 'skipped'})
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout.splitlines(), [
                    '::warning title=Release did not complete::github=success tag=success pypi=success '
                    f'conda-build=success conda-test={result} conda=skipped for 1.0.0. A release job did not '
                    'complete: it failed, was cancelled, got no runner or had its approval rejected, so the jobs '
                    "after it skipped; see its log or annotations, then re-run this run's failed jobs."])

    def test_the_complete_notice_names_every_job(self) -> None:
        result = self.script('release_status', **COMPLETE)
        self.assertIn('github=success tag=success pypi=success conda-build=success conda-test=success conda=success',
                      result.stdout)

    def test_the_apps_push_and_a_refused_dispatch_say_why(self) -> None:
        result = self.script('release_status', **{**COMPLETE, **APP_PUSH, **SKIPPED})
        self.assertEqual(result.stdout, '::notice title=Nothing to release::the release App pushed v1.0.0 from the '
                                        'Create Release run that released its commit, so the gate and every publisher '
                                        'skipped on purpose.\n')
        result = self.script('release_status', **{**COMPLETE, **OFF_MAIN, 'DICTDUMPER_VERSION_CHECK': 'failure',
                                                  'DICTDUMPER_UNIT_TESTS': 'skipped', **SKIPPED})
        self.assertEqual(result.stdout, '::warning title=Dispatch refused::this run was dispatched on '
                                        'refs/heads/develop, and Create Release releases a dispatch from '
                                        'refs/heads/main alone, so version_check refused it and nothing was '
                                        'released. Dispatch it on main.\n')

    def test_a_tagged_workflow_run_says_why(self) -> None:
        result = self.script('release_status', **{**COMPLETE, **TAGGED, **SKIPPED})
        self.assertEqual(result.stdout, '::notice title=Nothing to release::v1.0.0 is tagged already, so its release '
                                        'is done and the gate and every publisher skipped on purpose. A version bump '
                                        'on main releases the next.\n')

    def test_an_unset_variable_is_unbound(self) -> None:
        for name in COMPLETE:
            with self.subTest(name=name):
                result = self.script('release_status',
                                     **{key: value for key, value in COMPLETE.items() if key != name})
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stderr, f'{name}: unbound variable\n')

    def test_every_release_job_of_the_workflow_is_read(self) -> None:
        """Each job, by the variable the step's ``env:`` passes its result in, the conda build and install test
        included (#384)."""
        self.assertEqual([job for job, _ in release_status.JOBS],
                         ['github', 'tag', 'pypi', 'conda-build', 'conda-test', 'conda'])
        if not _workflows.WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        env = _workflows.load('create-release.yml')['jobs']['release_status']['steps'][-1]['env']
        self.assertEqual({name: env.get(name) for _, name in release_status.JOBS},
                         {name: f'${{{{ needs.{job}.result }}}}' for job, name in release_status.JOBS})


if __name__ == '__main__':
    unittest.main()
