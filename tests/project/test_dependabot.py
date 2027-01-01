"""#161: Dependabot opens the dependency updates.

* :class:`TestTheEcosystems`: :file:`.github/dependabot.yml` watches ``pip`` over
  the root and :file:`docs`, each holding a manifest, and ``github-actions`` from
  the root, each weekly and into ``develop``, and no other ecosystem.
* :class:`TestTheCodeQLGroup`: the ``github-actions`` entry groups the
  ``github/codeql-action`` steps, since a later step refuses a configuration a
  different version wrote, and the group claims no other action.
  :class:`TestTheMatcher` checks the pattern matching it relies on.
* :class:`TestDependabotCanBuildTheEditable`: the ``pip`` job's Pipfile installs this
  checkout editable, which builds from :file:`pyproject.toml` alone: no
  :file:`setup.py`, and a static ``readme`` (#433).
* :class:`TestPyUpOpensNoUpdates`: :file:`.pyup.yml` turns PyUp's update pull
  requests off, and lists no requirements file that turns them back on (#604).

"""

from __future__ import annotations

import pathlib
import re
import tempfile
import tomllib
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_actions_pinned import USES
from tests.project.test_python_versions import checkout

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
DEPENDABOT = ROOT / '.github' / 'dependabot.yml'
#: PyUp's configuration.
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
#: The Pipfile entry installing this checkout editable, which the ``pip`` job resolves.
EDITABLE = re.compile(r'(?m)^dictdumper\s*=\s*\{\s*editable\s*=\s*true\s*,\s*path\s*=\s*"\."\s*\}\s*$')


def updates() -> dict[str, dict[str, Any]]:
    """The entries of :file:`.github/dependabot.yml`, by ecosystem."""
    document = _workflows.loads(DEPENDABOT.read_text(encoding='utf-8'))
    return {entry['package-ecosystem']: entry for entry in document['updates']}


def directories(entry: dict[str, Any]) -> list[str]:
    """What an entry watches, whichever of ``directory`` and ``directories`` it uses."""
    return list(entry['directories']) if 'directories' in entry else [entry['directory']]


def references() -> set[str]:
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


def grouped(name: str, patterns: list[str]) -> list[str]:
    """Which of ``patterns`` claim the dependency ``name``.

    dependabot-core's ``WildcardMatcher`` folds case on both sides and reads
    ``*`` as its only wildcard, every other character literally.

    """
    return [pattern for pattern in patterns
            if re.fullmatch('.*'.join(re.escape(part) for part in pattern.lower().split('*')),
                            name.lower(), re.S)]


def editable_build_faults(root: pathlib.Path) -> list[str]:
    """What in ``root`` keeps Dependabot from building the Pipfile's editable package."""
    faults: list[str] = []
    if EDITABLE.search((root / 'Pipfile').read_text(encoding='utf-8')) is None:
        faults.append('the Pipfile does not install the checkout editable, so the rest checks nothing')
    project = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))['project']
    if 'readme' in project.get('dynamic', []):
        faults.append('pyproject.toml reads the readme dynamically')
    if project.get('readme') != 'README.md':
        faults.append(f"pyproject.toml's readme is {project.get('readme')!r}, not 'README.md'")
    if (root / 'setup.py').exists():
        faults.append('setup.py exists, so Dependabot fetches and stubs it rather than pyproject.toml')
    return faults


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
        """``develop`` carries the next minor or major release. The schema takes ``directory`` or
        ``directories``."""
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


class TestDependabotCanBuildTheEditable(unittest.TestCase):
    """The Pipfile's editable ``dictdumper`` reads its readme from :file:`pyproject.toml`.

    As PyPCAPKit's :file:`tests/project/test_actions_pinned_1968.py` has it: with no
    :file:`setup.py`, ``fetch_project_file`` in Dependabot's Python file fetcher fetches
    :file:`pyproject.toml` in its place, and the Pipfile updater writes it unstubbed,
    since ``SetupFileSanitizer`` runs only on a :file:`setup.py`. A static ``readme``
    does not depend on what a stub would supply.
    """

    def test_the_checkout_builds_unstubbed_with_a_static_readme(self) -> None:
        if not (ROOT / 'Pipfile').is_file():
            self.skipTest('Pipfile is not shipped in the source distribution')
        self.assertEqual(editable_build_faults(ROOT), [])

    def test_each_fault_is_caught(self) -> None:
        """The fault case: a tree written for the purpose, with each fault in turn."""
        pipfile = '[dev-packages]\ndictdumper = {editable = true, path = "."}\n'
        pyproject = '[project]\nname = "dictdumper"\ndynamic = ["version"]\nreadme = "README.md"\n'
        cases = [
            ({'Pipfile': '[dev-packages]\ndictdumper = "*"\n'},
             ['the Pipfile does not install the checkout editable, so the rest checks nothing']),
            ({'pyproject.toml': '[project]\nname = "dictdumper"\ndynamic = ["version", "readme"]\n'},
             ['pyproject.toml reads the readme dynamically', "pyproject.toml's readme is None, not 'README.md'"]),
            ({'pyproject.toml': pyproject.replace('"README.md"', '{ file = "README.md" }')},
             ["pyproject.toml's readme is {'file': 'README.md'}, not 'README.md'"]),
            ({'setup.py': 'import setuptools\nsetuptools.setup()\n'},
             ['setup.py exists, so Dependabot fetches and stubs it rather than pyproject.toml']),
        ]
        for files, faults in cases:
            with self.subTest(files=sorted(files)), tempfile.TemporaryDirectory(prefix='dictdumper-433-') as tmp:
                root = pathlib.Path(tmp)
                for name, text in {'Pipfile': pipfile, 'pyproject.toml': pyproject, **files}.items():
                    (root / name).write_text(text, encoding='utf-8')
                self.assertEqual(editable_build_faults(root), faults)


class TestPyUpOpensNoUpdates(unittest.TestCase):
    """PyUp's update pull requests are off, and nothing in its file turns one back on."""

    def setUp(self) -> None:
        if not PYUP.is_file() and not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest(f'{PYUP.name} is not shipped in the source distribution')
        self.assertTrue(PYUP.is_file(), f'{PYUP.name} is missing, so PyUp runs on its defaults')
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
