# -*- coding: utf-8 -*-
"""#145: the Sphinx project under :file:`docs/`, and the ``docs`` job that builds it.

Pinned here, from the text alone:

* every ``module``, ``currentmodule`` or ``automodule`` directive under
  :file:`docs/source/` names a module of the package, and every module is named by
  one, as the *Resolvable Targets* rule of PyPCAPKit's documentation conventions has
  it;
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
import tomllib
import unittest

from tests import _workflows
from tests.project.test_python_versions import checkout

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'
DOCS = ROOT / 'docs'
SOURCE = DOCS / 'source'
REQUIREMENTS = DOCS / 'requirements.txt'

#: A directive that names a module, capturing the dotted name.
DIRECTIVE = re.compile(r'^\.\. +(?:py:)?(?:module|currentmodule|automodule):: +(\S+)', re.M)
#: A pinned requirement, capturing the distribution name.
PIN = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==\S+$')
#: A requirement's leading distribution name.
NAME = re.compile(r'^\s*([A-Za-z0-9][A-Za-z0-9._-]*)')


def canonical(name: 'str') -> 'str':
    """``name`` normalised as PEP 503 compares distribution names."""
    return re.sub(r'[-_.]+', '-', name).lower()


def modules() -> 'set[str]':
    """Every module of the package, by dotted name."""
    found = set()  # type: set[str]
    for path in PACKAGE.rglob('*.py'):
        rel = path.relative_to(ROOT).with_suffix('')
        found.add('.'.join(rel.parts[:-1] if rel.name == '__init__' else rel.parts))
    return found


def documented() -> 'set[str]':
    """Every dotted name a module directive under :data:`SOURCE` declares."""
    names = set()  # type: set[str]
    for page in SOURCE.rglob('*.rst'):
        names.update(DIRECTIVE.findall(page.read_text(encoding='utf-8')))
    return names


class TestTheModulePages(unittest.TestCase):

    def setUp(self) -> None:
        checkout()
        self.assertTrue(SOURCE.is_dir(), f'{SOURCE.relative_to(ROOT)} is missing')

    def test_every_directive_names_a_module(self) -> None:
        self.assertEqual(sorted(documented() - modules()), [], 'a dangling target: fix the directive')

    def test_every_module_is_documented(self) -> None:
        self.assertEqual(sorted(modules() - documented()), [], 'add a page or a module directive for each')


class TestTheConfiguration(unittest.TestCase):

    def setUp(self) -> None:
        checkout()

    def test_every_inventory_fetch_is_bounded(self) -> None:
        tree = ast.parse((SOURCE / 'conf.py').read_text(encoding='utf-8'))
        (bound,) = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == 'intersphinx_timeout'
                            for target in node.targets)] or [None]
        # NB: ``bool`` is an ``int``, which Sphinx's type check would pass.
        self.assertIn(type(bound), (int, float), 'set intersphinx_timeout, in seconds')
        self.assertTrue(math.isfinite(bound) and bound > 0, f'intersphinx_timeout = {bound!r} bounds nothing')

    def test_the_extra_names_what_the_build_pins(self) -> None:
        pins = set()  # type: set[str]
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
