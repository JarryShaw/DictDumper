"""#347: the API pages document each ``__type__`` without its value.

A registry's value names private writers and helps no reader (#347), so every
``autoattribute`` of a ``__type__`` under :file:`docs/source/` takes ``:no-value:``,
which keeps the entry's type hint. The source distribution ships only the changelog
pages of :file:`docs/`, so there the check skips.

"""

from __future__ import annotations

import re
import unittest

from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

#: An ``autoattribute`` of a ``__type__``, bare or dotted, with one space or more after ``..`` and ``::``.
DIRECTIVE = re.compile(r'^ *\.\. +autoattribute:: +(?:[\w.]+\.)?__type__\s*$')
#: A directive option, capturing its indentation and its name.
OPTION = re.compile(r'^(?P<indent> +):(?P<name>[\w-]+):')


def options(lines: list[str], index: int) -> list[str]:
    """The names of the options of the directive on ``lines[index]``: the lines indented past it, up to any other."""
    indent = len(lines[index]) - len(lines[index].lstrip(' '))
    found: list[str] = []
    for line in lines[index + 1:]:
        match = OPTION.match(line)
        if match is None or len(match['indent']) <= indent:
            break
        found.append(match['name'])
    return found


class NoValueTests(unittest.TestCase):
    """Every ``__type__`` entry takes ``:no-value:``."""

    def test_the_scan(self) -> None:
        lines = ['   .. autoattribute:: __type__', '      :no-index:', '      :no-value:', '', '      :annotation:']
        self.assertEqual(options(lines, 0), ['no-index', 'no-value'])
        self.assertEqual(options(['   .. autoattribute:: __type__', '   :no-value:'], 0), [])
        self.assertIsNotNone(DIRECTIVE.match('.. autoattribute:: dictdumper.dumper.Dumper.__type__'))
        self.assertIsNotNone(DIRECTIVE.match('..  autoattribute::  __type__'))
        self.assertIsNone(DIRECTIVE.match('   .. autoattribute:: _hsrt'))

    def test_each_registry_takes_no_value(self) -> None:
        docs()
        checked: list[str] = []
        for page in sorted(SOURCE_DIR.rglob('*.rst')):
            lines = page.read_text(encoding='utf-8').splitlines()
            for index, line in enumerate(lines):
                if DIRECTIVE.match(line) is None:
                    continue
                checked.append(page.relative_to(SOURCE_DIR).as_posix())
                with self.subTest(page=checked[-1], line=index + 1):
                    self.assertIn('no-value', options(lines, index), 'add :no-value: to the directive (#347)')
        self.assertIn('dictdumper/dumper.rst', checked)
        self.assertIn('dictdumper/formats/json.rst', checked)


if __name__ == '__main__':
    unittest.main()
