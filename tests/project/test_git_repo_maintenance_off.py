# -*- coding: utf-8 -*-
"""#192: the tests that build git repositories turn off git's automatic maintenance.

A commit or fetch, and receive-pack after a push, starts ``git maintenance run
--auto``, detached by default, and a detached repack can still be writing into the
repository when the test removes its temporary directory, which fails the cleanup.
So every repository a fixture of :data:`MODULES` builds sets :data:`SETTINGS` in
its own config, and a bare one, which takes the pushes, :data:`BARE_SETTINGS` too,
as PyPCAPKit's ``test_workflow_run_verdict`` does.

Each test class there has its ``setUp`` run with every temporary directory it
makes under one of this test's and every git process it starts traced
(``GIT_TRACE2_EVENT``). Pinned here:

* every repository under that directory holds those settings;
* no git process the ``setUp`` starts runs ``maintenance`` or ``gc``.

"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess  # nosec: B404
import tempfile
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests.project import (test_classify_changes, test_pages_versions,
                           test_release_scripts, test_update_python_versions)

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any, Union

#: The test modules that build git repositories.
MODULES = (test_classify_changes, test_pages_versions, test_release_scripts, test_update_python_versions)

#: What every repository sets. ``maintenance.auto`` is what a commit or fetch
#: consults before starting maintenance, ``gc.auto`` what its ``gc`` reads, and
#: each ``autoDetach`` keeps whatever still runs in the foreground.
SETTINGS: 'dict[str, Union[bool, int]]' = {
    'maintenance.auto': False,
    'maintenance.autoDetach': False,
    'gc.auto': 0,
    'gc.autoDetach': False,
}
#: What a bare repository sets on top: receive-pack's own switch, for the pushes it takes.
BARE_SETTINGS: 'dict[str, Union[bool, int]]' = {'receive.autogc': False}


def fixtures(module: 'ModuleType') -> 'list[type[unittest.TestCase]]':
    """The test classes ``module`` defines that hold tests, by name."""
    loader = unittest.TestLoader()
    return [value for _, value in sorted(vars(module).items())
            if isinstance(value, type) and issubclass(value, unittest.TestCase)
            and value.__module__ == module.__name__ and loader.getTestCaseNames(value)]


def git_dirs(root: 'pathlib.Path') -> 'list[pathlib.Path]':
    """Every git directory under ``root``: a bare repository, or a working tree's :file:`.git`."""
    found = []
    for path, dirs, files in os.walk(root):
        if 'HEAD' in files and {'objects', 'refs'} <= set(dirs):
            found.append(pathlib.Path(path))
            dirs.clear()
    return sorted(found)


def setting(git_dir: 'pathlib.Path', key: 'str', value: 'Union[bool, int]') -> 'str':
    """``key`` in ``git_dir``'s own config, read as the type of ``value``: git's error where it cannot be."""
    kind = 'bool' if isinstance(value, bool) else 'int'
    result = subprocess.run(['git', 'config', '--file', str(git_dir / 'config'), f'--type={kind}',  # nosec: B603 B607
                             '--get', key], capture_output=True, text=True, check=False, timeout=30)
    return result.stdout.strip() or result.stderr.strip()


class TestTheFixtures(unittest.TestCase):
    """Each module's fixtures, by their ``setUp``."""

    def setUp(self) -> None:
        if shutil.which('git') is None:
            self.skipTest('git is not on PATH')

    def build(self, fixture: 'type[unittest.TestCase]') -> 'tuple[pathlib.Path, list[dict[str, Any]]]':
        """Run ``fixture``'s ``setUp``: the directory its temporary directories are under, and the trace's events."""
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-192-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        scratch, trace = pathlib.Path(tmp.name, 'tmp'), pathlib.Path(tmp.name, 'trace2.json')
        scratch.mkdir()
        case = fixture(unittest.TestLoader().getTestCaseNames(fixture)[0])
        self.addCleanup(case.doCleanups)
        run = subprocess.run

        def traced(*args: 'Any', **kwargs: 'Any') -> 'subprocess.CompletedProcess[Any]':
            env = kwargs.get('env')
            kwargs['env'] = dict(os.environ if env is None else env, GIT_TRACE2_EVENT=str(trace))
            return run(*args, **kwargs)

        with mock.patch.object(tempfile, 'tempdir', str(scratch)), mock.patch.object(subprocess, 'run', traced):
            case.setUp()
        lines = trace.read_text(encoding='utf-8').splitlines() if trace.exists() else []
        return scratch, [json.loads(line) for line in lines]

    def check(self, module: 'ModuleType') -> 'tuple[dict[str, bool], list[list[str]]]':
        """Check what ``module``'s fixtures build: whether each repository, by path, is bare, and each git
        process the trace saw start, by its ``argv``."""
        built: 'dict[str, bool]' = {}
        starts: 'list[list[str]]' = []
        skipped: 'list[str]' = []
        for fixture in fixtures(module):
            try:
                scratch, events = self.build(fixture)
            except unittest.SkipTest as error:
                skipped.append(f'{fixture.__name__}: {error}')
                continue
            repositories = git_dirs(scratch)
            for git_dir in repositories:
                # Past the fixture's own temporary directory, whose name is random.
                name = f'{fixture.__name__}: {"/".join(git_dir.relative_to(scratch).parts[1:])}'
                built[name] = setting(git_dir, 'core.bare', True) == 'true'
                for key, value in (SETTINGS | BARE_SETTINGS if built[name] else SETTINGS).items():
                    with self.subTest(repository=name, key=key):
                        self.assertEqual(setting(git_dir, key, value), str(value).lower())
            if not repositories:
                continue
            with self.subTest(fixture=fixture.__name__):
                started = [event['argv'] for event in events if event.get('event') == 'start']
                self.assertTrue(started, 'the trace saw no git process start')
                starts.extend(started)
                maintenance = [event['argv'] for event in events if event.get('event') == 'child_start'
                               and {'maintenance', 'gc'} & set(event.get('argv', ()))]
                self.assertEqual(maintenance, [], 'git started automatic maintenance')
        if not built:
            if skipped:
                self.skipTest('; '.join(skipped))
            self.fail(f'no fixture in {module.__name__} builds a git repository, so this pins nothing')
        return built, starts

    def test_the_classify_changes_fixtures(self) -> None:
        self.check(test_classify_changes)

    def test_the_pages_versions_fixtures(self) -> None:
        """Only :class:`TestTheScript` builds one, and not bare: the script reads its tags by ``ls-remote``."""
        built, _ = self.check(test_pages_versions)
        self.assertEqual(built, {'TestTheScript: repo/.git': False})

    def test_the_release_scripts_fixtures(self) -> None:
        """Only :class:`TestReleaseTags` builds any: a clone and its bare ``origin``, which takes a push."""
        built, starts = self.check(test_release_scripts)
        self.assertEqual(built, {'TestReleaseTags: clone/.git': False, 'TestReleaseTags: origin.git': True})
        self.assertTrue(any('receive-pack' in ' '.join(argv) for argv in starts),
                        'the trace never reached receive-pack')

    def test_the_update_python_versions_fixtures(self) -> None:
        """Its ``origin`` is bare and takes a push, so ``receive.autogc`` is checked and receive-pack traced."""
        built, starts = self.check(test_update_python_versions)
        self.assertIn(True, built.values(), 'no bare repository, so receive.autogc goes unchecked')
        self.assertTrue(any('receive-pack' in ' '.join(argv) for argv in starts),
                        'the trace never reached receive-pack')


if __name__ == '__main__':
    unittest.main()
