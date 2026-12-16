# -*- coding: utf-8 -*-
"""#324: the class table on :file:`docs/source/dictdumper.rst` is the dumper classes' ``__bases__``.

The page lists each base beside the dumper classes subclassing it directly, in a
``list-table`` of ``:class:`` roles that ``-n`` checks, in place of a class tree on the
README and the front page, as PyPCAPKit's *Protocol Family* page does
(PyPCAPKit#3721).

* :class:`TableTests` -- each row's subclasses have its base among their ``__bases__``,
  each class :func:`hierarchy` finds is in the row of each base it has there, and the
  walk finds each built-in dumper.
* :class:`FaultTests` -- the check names each fault on a page written for it.

It imports :mod:`dictdumper` to walk the classes. The source distribution ships no
:file:`docs/`, so there the page check skips.

"""

from __future__ import annotations

import importlib
import pkgutil
import re
import unittest

import dictdumper
from dictdumper.dumper import Dumper
from dictdumper.formats.json import JSON
from dictdumper.formats.plist import PLIST
from dictdumper.formats.tree import Tree
from dictdumper.formats.xml import XML
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

PAGE = SOURCE_DIR / 'dictdumper.rst'
#: A class the table links, capturing its full name.
ROLE = re.compile(r':class:`~?(?P<name>[\w.]+)`')


def _name(cls: 'type') -> 'str':
    """The full name of ``cls``, which a ``:class:`` role links and its entry's ``id`` is."""
    return f'{cls.__module__}.{cls.__qualname__}'


def hierarchy() -> 'list[type[Dumper]]':
    """:class:`~dictdumper.dumper.Dumper` and each public subclass the package defines, by full name."""
    found = {}  # type: dict[str, type[Dumper]]
    for info in pkgutil.walk_packages(dictdumper.__path__, f'{dictdumper.__name__}.'):
        module = importlib.import_module(info.name)
        for name, value in vars(module).items():
            if (isinstance(value, type) and issubclass(value, Dumper) and not name.startswith('_')
                    and value.__module__ == module.__name__):
                found[_name(value)] = value
    return [found[name] for name in sorted(found)]


def rows(text: 'str') -> 'list[tuple[list[str], list[str]]]':
    """Each body row of the first ``list-table`` in ``text``, up to the next section, as the classes each of
    its two cells links."""
    if '\n.. list-table::\n' not in text:
        return []
    table = re.split(r'\n\S[^\n]*\n-{3,}\n', text.split('\n.. list-table::\n', 1)[1], maxsplit=1)[0]
    found = []
    for row in re.split(r'(?m)^   \* -', table)[2:]:  # past the header row
        base, _, members = row.partition('\n     - ')
        found.append(([match['name'] for match in ROLE.finditer(base)],
                      [match['name'] for match in ROLE.finditer(members)]))
    return found


def faults(text: 'str', classes: 'list[type]') -> 'list[str]':
    """Each way the table in ``text`` is not the ``__bases__`` of ``classes``.

    A row's subclass has its base among its ``__bases__``, a class is in the row of each
    base it has among ``classes``, and each class linked is one of them.

    """
    known = {_name(cls): cls for cls in classes}
    found, listed = [], set()  # type: list[str], set[tuple[type, type]]
    for bases, members in rows(text):
        found += [f'{name} is no dumper class' for name in (*bases, *members) if name not in known]
        if len(bases) != 1 or bases[0] not in known:
            continue
        base = known[bases[0]]
        for cls in (known[name] for name in members if name in known):
            listed.add((base, cls))
            if base not in cls.__bases__:
                found.append(f'{cls.__qualname__} is in the {base.__qualname__} row, but does not subclass it directly')
    found += [f'{cls.__qualname__} is not in the {base.__qualname__} row'
              for cls in classes for base in cls.__bases__ if base in classes and (base, cls) not in listed]
    return found


class TableTests(unittest.TestCase):
    """The page's table is each dumper class beside the base it subclasses."""

    def test_the_hierarchy_holds_each_dumper(self) -> 'None':
        """A walk that missed a module would leave the check below passing on a short list."""
        self.assertTrue({'Dumper', 'JSON', 'PLIST', 'Tree', 'XML'} <= {cls.__qualname__ for cls in hierarchy()})

    def test_the_table_is_each_class_beside_its_base(self) -> 'None':
        """A class moved to another base, added or dropped leaves the table behind the code."""
        docs()
        text = PAGE.read_text(encoding='utf-8')
        self.assertTrue(rows(text), f'{PAGE.name} has no class table, so this guards nothing')
        self.assertEqual(faults(text, hierarchy()), [])


class FaultTests(unittest.TestCase):
    """The check names each fault on a page written for it."""

    #: The classes the pages are checked against.
    classes = [Dumper, JSON, PLIST, Tree, XML]

    def page(self, *body: 'tuple[str, str]') -> 'str':
        """A page whose table has a row for each (base, subclasses) cell pair, and a section after it."""
        lines = ['Class Hierarchy', '---------------', '', '.. list-table::', '   :header-rows: 1', '',
                 '   * - Base', '     - Subclasses']
        for base, members in body:
            lines += [f'   * - {base}', f'     - {members}']
        return '\n'.join(lines) + '\n\nModule Contents\n---------------\n\n:class:`~dictdumper.formats.yaml.YAML`\n'

    def test_the_table_of_the_classes_passes(self) -> 'None':
        """A role with or without its ``~`` and a cell over several lines are read, and the next section is not."""
        self.assertEqual(faults(self.page(
            (':class:`~dictdumper.dumper.Dumper`', ':class:`~dictdumper.formats.json.JSON`,\n'
             '       :class:`dictdumper.formats.tree.Tree`,\n       :class:`~dictdumper.formats.xml.XML`'),
            (':class:`~dictdumper.formats.xml.XML`', ':class:`~dictdumper.formats.plist.PLIST`'),
        ), self.classes), [])

    def test_a_class_missing_or_under_another_base_is_named(self) -> 'None':
        dumper = ':class:`~dictdumper.dumper.Dumper`'
        members = (':class:`~dictdumper.formats.json.JSON`, :class:`~dictdumper.formats.tree.Tree`, '
                   ':class:`~dictdumper.formats.xml.XML`')
        self.assertEqual(faults(self.page((dumper, members)), self.classes), ['PLIST is not in the XML row'])
        plist = f'{members}, :class:`~dictdumper.formats.plist.PLIST`'
        self.assertEqual(faults(self.page((dumper, plist)), self.classes), [
            'PLIST is in the Dumper row, but does not subclass it directly',
            'PLIST is not in the XML row',
        ])

    def test_a_stray_class_or_no_table_is_named(self) -> 'None':
        xml = (':class:`~dictdumper.formats.xml.XML`',
               ':class:`~dictdumper.formats.plist.PLIST`, :class:`~dictdumper.formats.yaml.YAML`')
        missing = ['JSON is not in the Dumper row', 'Tree is not in the Dumper row', 'XML is not in the Dumper row']
        self.assertEqual(faults(self.page(xml), self.classes),
                         ['dictdumper.formats.yaml.YAML is no dumper class', *missing])
        self.assertEqual(faults('No table here.\n', self.classes),
                         [*missing[:1], 'PLIST is not in the XML row', *missing[1:]])


if __name__ == '__main__':
    unittest.main()
