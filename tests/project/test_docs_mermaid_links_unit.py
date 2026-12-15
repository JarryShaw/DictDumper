# -*- coding: utf-8 -*-
"""#228: each ``click`` link in a Mermaid diagram names an API entry the build emits.

The front page draws the class hierarchy in Mermaid so that each class links to its
API entry. Sphinx's ``-n`` checks a cross-reference role, but a ``click`` target
reaches the page as raw text, so nothing else checks it.

* :class:`ClickTargetTests` -- each ``click`` under :file:`docs/source/` is a link,
  ``href "<page>.html#<anchor>"`` relative to its page, naming a document there, and
  ``<anchor>`` is the full name an ``auto…`` directive on that document is written
  with, which the HTML builder makes the entry's ``id``. A callback is a fault, since
  ``securityLevel: 'strict'`` drops it.
* :class:`HierarchyTests` -- the front page's diagram links
  :class:`~dictdumper.dumper.Dumper` and every public dumper class the package
  defines, each to its own entry, and each arrow points at the class a dumper
  subclasses.

The source distribution ships no :file:`docs/`, so there these skip.

"""

from __future__ import annotations

import importlib
import pathlib
import pkgutil
import posixpath
import re
import tempfile
import unittest

import dictdumper
from dictdumper.dumper import Dumper
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

INDEX = SOURCE_DIR / 'index.rst'

#: A ``mermaid`` directive, capturing its indent.
MERMAID = re.compile(r'^(?P<indent>\s*)\.\. +mermaid::\s*$')
#: An autodoc directive that writes an entry, capturing its indent and the name it is given.
AUTODOC = re.compile(r'^(?P<indent>\s*)\.\. +auto(?:class|exception|function|decorator|data|method|attribute|property)'
                     r':: +(?P<name>\S+)\s*$')
#: The options that keep a directive's entry out of the index, and so without an ``id``.
NO_INDEX = (':no-index:', ':noindex:')
#: A ``click`` statement, capturing its node and the rest.
CLICK = re.compile(r'^click\s+(?P<node>\S+)\s+(?P<rest>.*)$')
#: A ``click`` link, capturing its target; a tooltip and a link target may follow.
LINK = re.compile(r'^(?:href\s+)?"(?P<target>[^"]*)"(?:\s+"[^"]*")?(?:\s+_(?:self|blank|parent|top))?$')
#: An arrow from one node to another, each a bare node name.
ARROW = re.compile(r'^(?P<tail>\w+)\s*-->\s*(?P<head>\w+)$')


def _body(lines: 'list[str]', index: 'int', indent: 'int') -> 'list[str]':
    """The lines after ``lines[index]`` up to the first non-blank one indented no deeper than ``indent``."""
    body = []  # type: list[str]
    for line in lines[index + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return body


def diagrams(text: 'str') -> 'list[list[str]]':
    """The statements of each ``mermaid`` directive in ``text``, stripped, blank lines dropped."""
    lines = text.splitlines()
    return [[line.strip() for line in _body(lines, index, len(match['indent'])) if line.strip()]
            for index, line in enumerate(lines) if (match := MERMAID.match(line)) is not None]


def anchors(text: 'str') -> 'set[str]':
    """The ``id`` of each entry an autodoc directive in ``text`` writes: the name it is given."""
    lines, found = text.splitlines(), set()  # type: list[str], set[str]
    for index, line in enumerate(lines):
        match = AUTODOC.match(line)
        if match is None:
            continue
        options = []  # type: list[str]
        for option in (body.strip() for body in _body(lines, index, len(match['indent']))):
            if not option.startswith(':'):
                break
            options.append(option.split()[0])
        if not any(option in NO_INDEX for option in options):
            found.add(match['name'])
    return found


def links(statements: 'list[str]') -> 'dict[str, str]':
    """The target of each ``click`` link among ``statements``, by node."""
    found = {}  # type: dict[str, str]
    for statement in statements:
        click = CLICK.match(statement)
        if click is not None and (link := LINK.match(click['rest'])) is not None:
            found[click['node']] = link['target']
    return found


def faults(page: 'pathlib.Path', root: 'pathlib.Path') -> 'list[str]':
    """Each ``click`` in a diagram on ``page`` that is no link to an entry a document under ``root`` writes."""
    found = []  # type: list[str]
    docname = page.relative_to(root).with_suffix('').as_posix()
    for statements in diagrams(page.read_text(encoding='utf-8')):
        for statement in statements:
            click = CLICK.match(statement)
            if click is None:
                continue
            where = f'{docname}: click {click["node"]}'
            link = LINK.match(click['rest'])
            if link is None:
                found.append(f"{where}: not a link, and securityLevel 'strict' drops a callback")
                continue
            target = link['target']
            href, _, anchor = target.partition('#')
            if href.startswith('/') or ':' in href or not href.endswith('.html') or not anchor:
                found.append(f'{where}: {target} is not <page>.html#<anchor> relative to its page')
                continue
            doc = posixpath.normpath(posixpath.join(posixpath.dirname(docname), href.removesuffix('.html')))
            source = root / f'{doc}.rst'
            if doc.startswith('..') or not source.is_file():
                found.append(f'{where}: {target} names no document under {root.name}/')
            elif anchor not in anchors(source.read_text(encoding='utf-8')):
                found.append(f'{where}: {target} names no entry {doc}.rst writes')
    return found


def _name(cls: 'type') -> 'str':
    """The full name of ``cls``, which is the ``id`` of its entry."""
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


class ClickTargetTests(unittest.TestCase):
    """Each ``click`` target is an entry the HTML build writes."""

    def setUp(self) -> 'None':
        docs()
        self.pages = sorted(SOURCE_DIR.rglob('*.rst'))

    def test_the_tree_has_a_link(self) -> 'None':
        """A pattern that missed every ``click`` would leave the check below passing vacuously."""
        self.assertTrue([page for page in self.pages for statements in diagrams(page.read_text(encoding='utf-8'))
                         if links(statements)], 'no Mermaid diagram under docs/source has a click link')

    def test_every_link_names_an_entry_the_build_writes(self) -> 'None':
        """A target the build does not write leaves its node a dead link, and ``-n`` does not see it."""
        self.assertEqual([fault for page in self.pages for fault in faults(page, SOURCE_DIR)], [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A callback, an absolute target, a missing document, a missing entry and an unindexed one are each named."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch) / 'source'
            (root / 'sub').mkdir(parents=True)
            (root / 'api.rst').write_text('.. autoclass:: pkg.mod.Cls\n'
                                          '   :members:\n'
                                          '\n'
                                          '   .. autoattribute:: pkg.mod.Cls.attr\n'
                                          '\n'
                                          '.. autoclass:: pkg.mod.Hidden\n'
                                          '   :members:\n'
                                          '   :no-index:\n', encoding='utf-8')
            (root / 'sub' / 'page.rst').write_text('click A href "../api.html#pkg.mod.Cls"\n'
                                                   '\n'
                                                   '.. mermaid::\n'
                                                   '\n'
                                                   '   flowchart TD\n'
                                                   '       click A href "../api.html#pkg.mod.Cls"\n'
                                                   '       click B "../api.html#pkg.mod.Cls.attr" "tooltip" _self\n'
                                                   '       click C callback\n'
                                                   '       click D href "/api.html#pkg.mod.Cls"\n'
                                                   '       click E href "https://example.com/api.html#pkg.mod.Cls"\n'
                                                   '       click F href "../api.html"\n'
                                                   '       click G href "gone.html#pkg.mod.Cls"\n'
                                                   '       click H href "../../api.html#pkg.mod.Cls"\n'
                                                   '       click I href "../api.html#pkg.mod.Gone"\n'
                                                   '       click J href "../api.html#pkg.mod.Hidden"\n'
                                                   '\n'
                                                   'click K href "../api.html#pkg.mod.Gone"\n', encoding='utf-8')
            self.assertEqual(faults(root / 'sub' / 'page.rst', root), [
                "sub/page: click C: not a link, and securityLevel 'strict' drops a callback",
                'sub/page: click D: /api.html#pkg.mod.Cls is not <page>.html#<anchor> relative to its page',
                'sub/page: click E: https://example.com/api.html#pkg.mod.Cls'
                ' is not <page>.html#<anchor> relative to its page',
                'sub/page: click F: ../api.html is not <page>.html#<anchor> relative to its page',
                'sub/page: click G: gone.html#pkg.mod.Cls names no document under source/',
                'sub/page: click H: ../../api.html#pkg.mod.Cls names no document under source/',
                'sub/page: click I: ../api.html#pkg.mod.Gone names no entry api.rst writes',
                'sub/page: click J: ../api.html#pkg.mod.Hidden names no entry api.rst writes',
            ])


class HierarchyTests(unittest.TestCase):
    """The front page draws the dumper classes in Mermaid, each linked to its entry."""

    def setUp(self) -> 'None':
        docs()
        #: The statements of each diagram on the front page that has a link.
        self.found = [statements for statements in diagrams(INDEX.read_text(encoding='utf-8')) if links(statements)]

    def statements(self) -> 'list[str]':
        self.assertEqual(len(self.found), 1,
                         'draw the class hierarchy on the front page as one Mermaid diagram with links')
        return self.found[0]

    def test_every_class_links_to_its_entry(self) -> 'None':
        """A class left out, or linked to another's entry, leaves the diagram behind the code."""
        targets = links(self.statements())
        self.assertEqual(sorted(target.partition('#')[2] for target in targets.values()),
                         [_name(cls) for cls in hierarchy()])
        for target in targets.values():
            name = target.partition('#')[2]
            with self.subTest(target=target):
                self.assertEqual(target, f'{name.rpartition(".")[0]}.html#{name}',
                                 'link each class to its own module page')

    def test_every_arrow_points_at_the_base(self) -> 'None':
        """The text above the diagram says each arrow points at the class a dumper subclasses."""
        statements = self.statements()
        classes = {node: target.partition('#')[2] for node, target in links(statements).items()}
        drawn, unread = set(), []  # type: set[tuple[str | None, str | None]], list[str]
        for statement in statements:
            arrow = ARROW.match(statement)
            if arrow is not None:
                drawn.add((classes.get(arrow['tail']), classes.get(arrow['head'])))
            elif '-->' in statement:
                unread.append(statement)
        self.assertEqual(unread, [], 'write each arrow as <subclass> --> <base> on a line of its own')
        members = hierarchy()
        self.assertEqual(drawn, {(_name(cls), _name(base))
                                 for cls in members for base in cls.__bases__ if base in members})

    def test_the_hierarchy_holds_each_dumper(self) -> 'None':
        """A walk that missed a module would leave the checks above passing on a short list."""
        self.assertTrue({'Dumper', 'JSON', 'PLIST', 'Tree', 'XML'} <= {cls.__qualname__ for cls in hierarchy()})


if __name__ == '__main__':
    unittest.main()
