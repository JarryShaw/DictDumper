# -*- coding: utf-8 -*-
"""#161: Dependabot opens the dependency updates, and PyUp opens none.

* :class:`TestTheEcosystems`: :file:`.github/dependabot.yml` watches ``pip`` over
  the root and :file:`docs`, each holding a manifest, and ``github-actions`` from
  the root, each weekly and into ``develop``, and no other ecosystem.
* :class:`TestTheCodeQLGroup`: the ``github-actions`` entry groups the
  ``github/codeql-action`` steps, since a later step refuses a configuration a
  different version wrote, and the group claims no other action.
  :class:`TestTheMatcher` checks the pattern matching it relies on.
* :class:`TestPyUpOpensNoUpdates`: :file:`.pyup.yml` turns PyUp's update pull
  requests off, and lists no requirements file that turns them back on.

"""

from __future__ import annotations

import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_actions_pinned import USES
from tests.project.test_python_versions import checkout

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
DEPENDABOT = ROOT / '.github' / 'dependabot.yml'
PYUP = ROOT / '.pyup.yml'
#: Every ecosystem configured.
ECOSYSTEMS = ['github-actions', 'pip']
#: What the ``pip`` entry watches: :file:`pyproject.toml` and the :file:`Pipfile`,
#: and the docs build's pins.
PIP_DIRECTORIES = ['/', '/docs']
#: The ecosystem whose dependencies are the ``uses:`` references.
ACTIONS = 'github-actions'
#: The group holding the CodeQL Action's steps, under :data:`ACTIONS`.
CODEQL_GROUP = 'codeql-action'
#: The action whose steps that group holds, without the step's sub-path.
CODEQL = 'github/codeql-action'


def updates() -> 'dict[str, dict[str, Any]]':
    """The entries of :file:`.github/dependabot.yml`, by ecosystem."""
    document = _workflows.loads(DEPENDABOT.read_text(encoding='utf-8'))
    return {entry['package-ecosystem']: entry for entry in document['updates']}


def directories(entry: 'dict[str, Any]') -> 'list[str]':
    """What an entry watches, whichever of ``directory`` and ``directories`` it uses."""
    return list(entry['directories']) if 'directories' in entry else [entry['directory']]


def references() -> 'set[str]':
    """Every non-local action a workflow's ``uses:`` names, without its commit.

    These are the names a group's ``patterns`` are matched against, the step's
    sub-path included: ``github/codeql-action/init``.

    """
    found = set()
    for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
        for match in USES.finditer(path.read_text(encoding='utf-8')):
            ref = match['ref'].strip('\'"')
            if not ref.startswith(('./', 'docker://')):
                found.add(ref.partition('@')[0])
    return found


def grouped(name: 'str', patterns: 'list[str]') -> 'list[str]':
    """Which of ``patterns`` claim the dependency ``name``.

    dependabot-core's ``WildcardMatcher`` folds case on both sides and reads
    ``*`` as its only wildcard, every other character literally.

    """
    return [pattern for pattern in patterns
            if re.fullmatch('.*'.join(re.escape(part) for part in pattern.lower().split('*')),
                            name.lower(), re.S)]


class _Config(unittest.TestCase):
    """Loads :file:`.github/dependabot.yml`, or skips outside a checkout."""

    def setUp(self) -> None:
        checkout()
        self.assertTrue(DEPENDABOT.is_file(), f'{DEPENDABOT.name} is missing, so Dependabot opens no update')
        self.updates = updates()


class TestTheEcosystems(_Config):

    def test_it_is_version_2_with_one_entry_per_ecosystem(self) -> None:
        document = _workflows.loads(DEPENDABOT.read_text(encoding='utf-8'))
        self.assertEqual(document['version'], 2)
        self.assertEqual(len(document['updates']), len(self.updates))

    def test_only_pip_and_github_actions_are_watched(self) -> None:
        self.assertEqual(sorted(self.updates), ECOSYSTEMS)

    def test_pip_watches_the_root_and_the_docs(self) -> None:
        self.assertEqual(directories(self.updates['pip']), PIP_DIRECTORIES)

    def test_each_pip_directory_holds_a_manifest(self) -> None:
        for directory in PIP_DIRECTORIES:
            with self.subTest(directory=directory):
                here = ROOT / directory.lstrip('/')
                self.assertTrue(sorted(here.glob('*requirements*.txt'))
                                or (here / 'pyproject.toml').is_file() or (here / 'Pipfile').is_file())

    def test_github_actions_reads_the_workflows_from_the_root(self) -> None:
        self.assertEqual(directories(self.updates[ACTIONS]), ['/'])
        self.assertTrue(sorted(_workflows.WORKFLOWS.glob('*.yml')))

    def test_every_entry_is_weekly_into_develop(self) -> None:
        """``develop`` carries the next release. The schema takes ``directory`` or ``directories``."""
        for ecosystem, entry in self.updates.items():
            with self.subTest(ecosystem=ecosystem):
                self.assertEqual(entry['schedule'], {'interval': 'weekly'})
                self.assertEqual(entry.get('target-branch'), 'develop')
                self.assertEqual(len({'directory', 'directories'} & set(entry)), 1)


class TestTheCodeQLGroup(_Config):

    def setUp(self) -> None:
        super().setUp()
        self.groups = self.updates[ACTIONS].get('groups') or {}
        self.patterns = (self.groups.get(CODEQL_GROUP) or {}).get('patterns') or []

    def test_the_actions_entry_declares_the_group(self) -> None:
        self.assertIn(CODEQL_GROUP, self.groups)
        self.assertTrue(self.patterns)

    def test_no_other_ecosystem_declares_it(self) -> None:
        """``pip`` reads a manifest, never a ``uses:``, so a group there groups nothing."""
        for ecosystem, entry in self.updates.items():
            if ecosystem != ACTIONS:
                with self.subTest(ecosystem=ecosystem):
                    self.assertNotIn(CODEQL_GROUP, entry.get('groups') or {})

    def test_the_patterns_claim_every_step_the_workflows_use(self) -> None:
        steps = sorted(name for name in references() if name.startswith(f'{CODEQL}/'))
        self.assertTrue(steps, f'no workflow uses {CODEQL}, so the group holds nothing')
        for name in steps:
            with self.subTest(action=name):
                self.assertTrue(grouped(name, self.patterns))

    def test_the_patterns_claim_nothing_else(self) -> None:
        """A wider pattern would batch unrelated bumps into the CodeQL pull request."""
        for name in sorted(references()):
            if not name.startswith(f'{CODEQL}/'):
                with self.subTest(action=name):
                    self.assertEqual(grouped(name, self.patterns), [])


class TestTheMatcher(unittest.TestCase):

    def test_it_reads_only_the_star(self) -> None:
        pattern = f'{CODEQL}/*'
        self.assertEqual(grouped('GitHub/CodeQL-Action/init', [pattern]), [pattern])
        self.assertEqual(grouped('actions/checkout', ['*']), ['*'])
        self.assertEqual(grouped(CODEQL, [pattern]), [])
        self.assertEqual(grouped(f'{CODEQL}/init', [f'{CODEQL}/[a-z]*']), [])


class TestPyUpOpensNoUpdates(unittest.TestCase):

    def setUp(self) -> None:
        checkout()
        self.assertTrue(PYUP.is_file(), 'without .pyup.yml, PyUp runs on its defaults')
        self.config = _workflows.loads(PYUP.read_text(encoding='utf-8'))

    def test_the_global_update_is_off(self) -> None:
        self.assertIs(self.config.get('update'), False)

    def test_no_requirements_file_overrides_it(self) -> None:
        """A listed file takes its own ``update``, which defaults to ``all``."""
        for item in self.config.get('requirements') or []:
            with self.subTest(item=item):
                self.assertIsInstance(item, dict)
                (options,) = item.values()
                self.assertIs(options.get('update'), False)


if __name__ == '__main__':
    unittest.main()
