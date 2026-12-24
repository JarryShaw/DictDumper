# -*- coding: utf-8 -*-
"""#352: no class docstring under :file:`dictdumper/` has an ``Attributes`` section.

Napoleon renders a class docstring's ``Attributes`` section, Google-style or
NumPy-style, as a *Variables* field list, because :file:`docs/source/conf.py` sets
``napoleon_use_ivar``. On a dumper, such a section lists private attributes, which
their ``#:`` comments document instead and its API page lists only if something
public links to them (#352). :func:`sections` finds the section's header by
Napoleon's own rules, in either style. The check reads :file:`dictdumper/`, which the
source distribution ships, so it runs there too.

"""

from __future__ import annotations

import ast
import re
import unittest

from tests import _workflows

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'

#: A NumPy-style section's underline: Napoleon's ``_numpy_section_regex``.
RULE = re.compile(r'^[=\-`:\'"~^_*+#<>]{2,}\s*$')


def sections(docstring: 'str') -> 'list[int]':
    """The line of each ``Attributes`` section's header in ``docstring``, counted from 1.

    Napoleon reads each line without its trailing whitespace, and a header in any case
    but unindented: a Google-style one is ``Attributes:`` where the next line that is
    not blank is indented, and a NumPy-style one is ``Attributes`` right above an
    underline.

    """
    lines = [line.rstrip() for line in docstring.splitlines()]
    found = []  # type: list[int]
    for index, line in enumerate(lines):
        below = lines[index + 1:]
        body = next((text for text in below if text), '')
        if line.lower() == 'attributes:' and body[:1].isspace() \
                or line.lower() == 'attributes' and below and RULE.match(below[0]):
            found.append(index + 1)
    return found


class NoAttributesSectionTests(unittest.TestCase):
    """No class docstring carries an ``Attributes`` section."""

    def test_the_scan(self) -> None:
        """A header counts where Napoleon parses one, under each underline it takes, and nowhere else."""
        google, numpy = '\n    _file: output file name\n', '\n_file : str\n    output file name\n'
        for rule in '=-`:\'"~^_*+#<>':
            with self.subTest(rule=rule):
                self.assertEqual(sections(f'Dump.\n\nAttributes\n{rule * 10}{numpy}'), [3])
        self.assertEqual(sections(f'Dump.\n\nATTRIBUTES  \n-=-=-=  {numpy}'), [3])
        self.assertEqual(sections(f'Dump.\n\nAttributes:{google}'), [3])
        self.assertEqual(sections(f'Dump.\n\nattributes:  \n{google}'), [3])
        for case, docstring in (('a one-character underline', f'Dump.\n\nAttributes\n-{numpy}'),
                                ('a dotted underline', f'Dump.\n\nAttributes\n..........{numpy}'),
                                ('an indented underline', f'Dump.\n\nAttributes\n  ----------{numpy}'),
                                ('a blank line over the underline', f'Dump.\n\nAttributes\n\n----------{numpy}'),
                                ('an indented title', 'Dump.\n\n  Attributes\n  ----------\n  _file : str\n'),
                                ('a space before the colon', f'Dump.\n\nattributes :{google}'),
                                ('an indented header', 'Dump.\n\n  Attributes:\n      _file: output file name\n'),
                                ('no indented line below', 'Dump.\n\nAttributes:\n_file: output file name\n'),
                                ('nothing below', 'Dump.\n\nAttributes:'),
                                ('prose', 'Dump.\n\nAttributes\nare set in __init__.\n'),
                                ('a colon in prose', 'Dump.\n\nIts attributes: _file and _sptr.\nAttributes')):
            with self.subTest(case=case):
                self.assertEqual(sections(docstring), [])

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
