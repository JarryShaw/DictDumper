# -*- coding: utf-8 -*-
"""#352: no class docstring under :file:`dictdumper/` has an ``Attributes`` section.

Napoleon renders a class docstring's ``Attributes`` section, Google-style or
NumPy-style, as a *Variables* field list, because :file:`docs/source/conf.py` sets
``napoleon_use_ivar``. On a dumper, such a section lists private attributes, which
their ``#:`` comments document instead and its API page lists only if something
public links to them (#352). :func:`sections` finds the section's header as Napoleon
does, in any case. The check reads :file:`dictdumper/`, which the source
distribution ships, so it runs there too.

"""

from __future__ import annotations

import ast
import re
import unittest

from tests import _workflows

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'

#: A Google-style section header.
GOOGLE = re.compile(r'^\s*attributes\s*:\s*$', re.IGNORECASE)
#: A NumPy-style section title, and the rule under it.
NUMPY, RULE = re.compile(r'^\s*attributes\s*$', re.IGNORECASE), re.compile(r'^\s*-+\s*$')


def sections(docstring: 'str') -> 'list[int]':
    """The line of each ``Attributes`` section's header in ``docstring``, counted from 1."""
    lines = [*docstring.splitlines(), '']
    return [index + 1 for index, line in enumerate(lines[:-1])
            if GOOGLE.match(line) or (NUMPY.match(line) and RULE.match(lines[index + 1]))]


class NoAttributesSectionTests(unittest.TestCase):
    """No class docstring carries an ``Attributes`` section."""

    def test_the_scan(self) -> None:
        self.assertEqual(sections('Dump.\n\nAttributes:\n    _file: output file name\n'), [3])
        self.assertEqual(sections('Dump.\n\n    attributes :\n'), [3])
        self.assertEqual(sections('Dump.\n\nAttributes\n----------\n_file : str\n'), [3])
        self.assertEqual(sections('Dump.\n\nAttributes\nare set in __init__.\n'), [])
        self.assertEqual(sections('Dump.\n\nIts attributes: _file and _sptr.\nAttributes'), [])

    def test_no_class_docstring_has_one(self) -> None:
        checked = []  # type: list[str]
        for path in sorted(PACKAGE.rglob('*.py')):
            module = path.relative_to(ROOT).with_suffix('').as_posix().replace('/', '.').removesuffix('.__init__')
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.ClassDef):
                    checked.append(f'{module}.{node.name}')
                    with self.subTest(cls=checked[-1]):
                        self.assertEqual(sections(ast.get_docstring(node) or ''), [],
                                         'drop the section: each attribute keeps its #: comment (#352)')
        self.assertIn('dictdumper.dumper.Dumper', checked)
        self.assertIn('dictdumper.formats.tree.Tree', checked)


if __name__ == '__main__':
    unittest.main()
