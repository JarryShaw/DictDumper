"""#145: the Sphinx project under :file:`docs/`, and the ``docs`` job that builds it.

Pinned here, from the text alone:

* every ``module``, ``currentmodule`` or ``automodule`` directive under
  :file:`docs/source/` names a module of the package, and every module is named by
  one, as the *Resolvable Targets* rule of PyPCAPKit's documentation conventions has
  it;
* each module is declared by a ``module`` directive on its own page, which mirrors the
  package in folders: a package's is its folder's ``index.rst``, and a module's is
  named after it in its package's folder (#632);
* :file:`docs/source/conf.py` bounds every intersphinx inventory fetch, since
  Sphinx's default timeout is none;
* the ``docs`` extra names the distributions :file:`docs/requirements.txt` pins;
* the ``docs`` job of :file:`.github/workflows/unit-tests.yml` installs those pins
  and builds :file:`docs/source` nitpicky, with warnings as errors.

"""

from __future__ import annotations

import ast
import math
import pathlib
import re
import shlex
import unittest

from tests import _workflows
from tests.project.test_python_versions import checkout

try:
    import tomllib
except ImportError:  # below 3.11, where a KTLO leg imports this module (#639)
    import tomli as tomllib

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'
DOCS = ROOT / 'docs'
SOURCE = DOCS / 'source'
REQUIREMENTS = DOCS / 'requirements.txt'

#: A directive that names a module, capturing the dotted name.
DIRECTIVE = re.compile(r'^\.\. +(?:py:)?(?:module|currentmodule|automodule):: +(\S+)', re.M)
#: A directive that declares a module, capturing the dotted name.
MODULE = re.compile(r'^\.\. +(?:py:)?module:: +(\S+)', re.M)
#: A pinned requirement, capturing the distribution name.
PIN = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==\S+$')
#: A requirement's leading distribution name.
NAME = re.compile(r'^\s*([A-Za-z0-9][A-Za-z0-9._-]*)')


def canonical(name: str) -> str:
    """``name`` normalised as PEP 503 compares distribution names."""
    return re.sub(r'[-_.]+', '-', name).lower()


def modules() -> set[str]:
    """Every module of the package, by dotted name."""
    found: set[str] = set()
    for path in PACKAGE.rglob('*.py'):
        rel = path.relative_to(ROOT).with_suffix('')
        found.add('.'.join(rel.parts[:-1] if rel.name == '__init__' else rel.parts))
    return found


def documented() -> set[str]:
    """Every dotted name a ``module``, ``currentmodule`` or ``automodule`` directive under :data:`SOURCE` names."""
    names: set[str] = set()
    for page in SOURCE.rglob('*.rst'):
        names.update(DIRECTIVE.findall(page.read_text(encoding='utf-8')))
    return names


def page(module: str) -> pathlib.Path:
    """The page of ``module`` under :data:`SOURCE`: its folder's ``index.rst`` for a package, and otherwise its
    name in its package's folder."""
    parts = module.split('.')
    if ROOT.joinpath(*parts, '__init__.py').is_file():
        return SOURCE.joinpath(*parts, 'index.rst')
    return SOURCE.joinpath(*parts[:-1], f'{parts[-1]}.rst')


def declared() -> dict[str, list[str]]:
    """The modules each page under :data:`SOURCE` declares with a ``module`` directive, by the page's path."""
    found: dict[str, list[str]] = {}
    for path in sorted(SOURCE.rglob('*.rst')):
        names = MODULE.findall(path.read_text(encoding='utf-8'))
        if names:
            found[path.relative_to(SOURCE).as_posix()] = names
    return found


def sphinx_project(path: pathlib.Path = SOURCE / 'conf.py') -> None:
    """Skip the caller where ``path`` and :file:`.github/` are both missing, as in the source distribution; a
    checkout without ``path`` runs it, and fails."""
    if not path.is_file() and not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest(f'{path.relative_to(ROOT).as_posix()} is not shipped in the source distribution')


class TestTheModulePages(unittest.TestCase):

    def setUp(self) -> None:
        sphinx_project()
        self.assertTrue((SOURCE / 'conf.py').is_file(), 'docs/source/conf.py is missing')

    def test_every_directive_names_a_module(self) -> None:
        self.assertEqual(sorted(documented() - modules()), [], 'a dangling target: fix the directive')

    def test_every_module_is_documented(self) -> None:
        self.assertEqual(sorted(modules() - documented()), [], 'add a page or a module directive for each')

    def test_each_module_is_declared_on_its_own_page(self) -> None:
        """A page elsewhere, or one declaring another module too, breaks the layout a reader finds a page by."""
        want = {page(module).relative_to(SOURCE).as_posix(): [module] for module in sorted(modules())}
        self.assertEqual(declared(), want, 'move the page, or its module directive, to where the package has it')


class TestThePagePath(unittest.TestCase):
    """Reads only :file:`dictdumper/`, so it runs in the source distribution too."""

    def test_a_page_path_mirrors_the_package(self) -> None:
        self.assertEqual([page(module).relative_to(SOURCE).as_posix()
                          for module in ('dictdumper', 'dictdumper.formats', 'dictdumper.formats.json')],
                         ['dictdumper/index.rst', 'dictdumper/formats/index.rst', 'dictdumper/formats/json.rst'])


class TestTheConfiguration(unittest.TestCase):

    def test_every_inventory_fetch_is_bounded(self) -> None:
        sphinx_project()
        tree = ast.parse((SOURCE / 'conf.py').read_text(encoding='utf-8'))
        (bound,) = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == 'intersphinx_timeout'
                            for target in node.targets)] or [None]
        # NB: ``bool`` is an ``int``, which Sphinx's type check would pass.
        self.assertIn(type(bound), (int, float), 'set intersphinx_timeout, in seconds')
        self.assertTrue(math.isfinite(bound) and bound > 0, f'intersphinx_timeout = {bound!r} bounds nothing')

    def test_the_extra_names_what_the_build_pins(self) -> None:
        sphinx_project(REQUIREMENTS)
        pins: set[str] = set()
        for line in REQUIREMENTS.read_text(encoding='utf-8').splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                match = PIN.fullmatch(line.strip())
                self.assertIsNotNone(match, f'{line!r} is not an exact pin')
                pins.add(canonical(match.group(1)))
        with (ROOT / 'pyproject.toml').open('rb') as file:
            extra = tomllib.load(file)['project']['optional-dependencies']['docs']
        self.assertEqual({canonical(NAME.match(spec).group(1)) for spec in extra}, pins)


class TestTheDocsJob(unittest.TestCase):

    def setUp(self) -> None:
        checkout()
        self.runs = [step['run'] for step in _workflows.steps('unit-tests.yml', 'docs') if 'run' in step]

    def test_it_installs_the_pins(self) -> None:
        (install,) = [run for run in self.runs if 'pip install' in run]
        self.assertIn('-r docs/requirements.txt', install)

    def test_it_builds_nitpicky_with_warnings_as_errors(self) -> None:
        (build,) = [shlex.split(run) for run in self.runs if 'sphinx' in run]
        self.assertEqual(build[:3], ['python', '-m', 'sphinx'])
        for flag in ('-W', '-n', 'docs/source'):
            with self.subTest(flag=flag):
                self.assertIn(flag, build)


if __name__ == '__main__':
    unittest.main()
