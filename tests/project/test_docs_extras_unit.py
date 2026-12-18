# -*- coding: utf-8 -*-
"""#353: the front page's *Extras* table gives each extra :file:`pyproject.toml` defines, and all it installs.

The ``extras`` section of :file:`docs/source/index.rst` gives each extra a row of a
``list-table`` in PyPCAPKit's columns, *Extra*, *Installs* and *For*. :func:`table`
reads its rows, and each *Installs* cell names, as literals, the requirements its
extra lists and nothing else. The README's *Installation* names every extra and
links to the section. The source distribution ships the README and
:file:`pyproject.toml` but, of :file:`docs/`, only the changelog pages, so there the
table's check skips.

The ``docs`` extra admits no Sphinx before 9.0, the first to register the version
directives' aliases, such as ``version-added``, which
:file:`tests/project/test_docs_version_directives_unit.py` reads as directives: a
docstring or page using one builds on every Sphinx the extra installs (#398).
Its Sphinx requirement carries no marker, which would drop the floor wherever it
is false.

"""

from __future__ import annotations

import re
import tomllib
import unittest

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from tests import _workflows
from tests.project.test_docs_diagram_sources_unit import README, SOURCE_DIR, docs

PYPROJECT = _workflows.ROOT / 'pyproject.toml'
INDEX = SOURCE_DIR / 'index.rst'
#: Where the README links the section.
LINK = 'https://jarryshaw.github.io/DictDumper/#extras'
#: The first Sphinx to register the version directives' aliases.
SPHINX = Version('9.0')
#: The operators of a clause bounding a specifier from below; an ``==`` may end in a ``.*`` wildcard.
LOWER = ('>=', '>', '~=', '==')

#: A literal in a cell.
LITERAL = re.compile(r'``([^`]+)``')
#: A ``list-table`` line opening a row, opening a cell, or carrying a cell on.
ROW, CELL, MORE = re.compile(r'^   \* - (.*)$'), re.compile(r'^     - (.*)$'), re.compile(r'^       (\S.*)$')


def extras() -> 'dict[str, list[str]]':
    """Each extra :file:`pyproject.toml` defines, and the requirements it lists."""
    with PYPROJECT.open('rb') as file:
        found = tomllib.load(file)['project']['optional-dependencies']  # type: dict[str, list[str]]
    return found


def table(text: 'str') -> 'list[list[str]]':
    """The rows of the first ``list-table`` after the ``extras`` label in ``text``, each a list of its cells."""
    lines = text.splitlines()
    start = next(index for index in range(lines.index('.. _extras:'), len(lines))
                 if lines[index].startswith('.. list-table::'))
    rows = []  # type: list[list[str]]
    for line in lines[start + 1:]:
        if (match := ROW.match(line)) is not None:
            rows.append([match[1]])
        elif rows and (match := CELL.match(line)) is not None:
            rows[-1].append(match[1])
        elif rows and (match := MORE.match(line)) is not None:
            rows[-1][-1] += f' {match[1]}'
        elif rows and line.strip():
            break
    return rows


def floor(specifier: 'SpecifierSet') -> 'Version':
    """The highest version at which a clause of ``specifier`` bounds it from below, or ``0`` if none does."""
    return max((Version(clause.version.removesuffix('.*')) for clause in specifier if clause.operator in LOWER),
               default=Version('0'))


class ExtrasTests(unittest.TestCase):
    """The table and the README keep up with :file:`pyproject.toml`."""

    def test_the_scan(self) -> None:
        text = ('.. _extras:\n\nExtras\n------\n\n.. list-table::\n   :header-rows: 1\n\n'
                '   * - Extra\n     - Installs\n     - For\n   * - ``a``\n     - ``x>=1`` and\n       ``y``\n     - z\n'
                '\nAfter.\n\n   * - ``b``\n')
        self.assertEqual(table(text), [['Extra', 'Installs', 'For'], ['``a``', '``x>=1`` and ``y``', 'z']])
        self.assertEqual(LITERAL.findall('``x>=1`` and ``y``'), ['x>=1', 'y'])

    def test_the_table_gives_each_extra_and_what_it_installs(self) -> None:
        docs()
        text = INDEX.read_text(encoding='utf-8')
        self.assertIn('\n.. _extras:\n', text, 'the front page has no extras section (#353)')
        header, *rows = table(text)
        self.assertEqual(header, ['Extra', 'Installs', 'For'])
        found = {row[0].strip('`'): row for row in rows}
        self.assertEqual(sorted(found), sorted(extras()))
        for name, requirements in extras().items():
            with self.subTest(extra=name):
                self.assertEqual(len(found[name]), 3, found[name])
                self.assertEqual(sorted(LITERAL.findall(found[name][1])), sorted(requirements))

    def test_the_readme_names_each_extra_and_links_the_section(self) -> None:
        text = README.read_text(encoding='utf-8')
        installation = text[text.index('\n## Installation\n'):text.index('\n## Usage\n')]
        self.assertIn(f']({LINK})', installation)
        for name in extras():
            with self.subTest(extra=name):
                self.assertIn(f'`{name}`', installation)


class SphinxTests(unittest.TestCase):
    """The ``docs`` extra admits no Sphinx before :data:`SPHINX` (#398)."""

    def test_the_floor(self) -> None:
        for text, expected in (('>=7.3', '7.3'), ('>8.2.3', '8.2.3'), ('>=7.3,<8.2.3', '7.3'),
                               ('>=7.3,~=9.2', '9.2'), ('==9.*', '9'), ('!=8.*,<10', '0')):
            with self.subTest(specifier=text):
                self.assertEqual(floor(SpecifierSet(text)), Version(expected))

    def test_the_docs_extra_admits_no_sphinx_without_the_aliases(self) -> None:
        found = [requirement for requirement in map(Requirement, extras()['docs'])
                 if canonicalize_name(requirement.name) == 'sphinx']
        self.assertEqual(len(found), 1, f'the docs extra has {len(found)} Sphinx requirements, not one')
        sphinx = found[0]
        self.assertGreaterEqual(floor(sphinx.specifier), SPHINX, f'the docs extra admits Sphinx{sphinx.specifier}')
        # A marker would drop the floor wherever it is false, as on a Python it leaves out.
        self.assertIsNone(sphinx.marker, f'the docs extra marks its Sphinx requirement: {sphinx.marker}')


if __name__ == '__main__':
    unittest.main()
