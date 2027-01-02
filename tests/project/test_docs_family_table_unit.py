"""#363: the class diagram on :file:`docs/source/dictdumper/index.rst` is the dumper classes as the code defines them.

The page draws :class:`~dictdumper.dumper.Dumper` and each public subclass the package
defines in one Mermaid flowchart, a node per class named by its ``__qualname__``. Its
arrows, links and marks reach the page as raw text, so Sphinx checks none of them.

* :class:`DiagramTests` -- the diagram draws an arrow from a base to a class for each
  base among the class's ``__bases__`` and none other, links each class to the entry an
  ``auto…`` directive under :file:`docs/source/` writes for it, and marks a class
  abstract, by its label and the ``abstract`` class, where :func:`inspect.isabstract`
  holds. The walk finds each built-in dumper.
* :class:`FaultTests` -- the check names each fault on a diagram written for it.

It imports :mod:`dictdumper` to walk the classes. The source distribution ships only
the changelog pages of :file:`docs/`, so there the page check skips.

"""

from __future__ import annotations

import importlib
import inspect
import pathlib
import pkgutil
import posixpath
import re
import tempfile
import unittest
from typing import TYPE_CHECKING, get_origin

import dictdumper
from dictdumper.dumper import Dumper
from dictdumper.formats.json import JSON
from dictdumper.formats.plist import PLIST
from dictdumper.formats.tree import Tree
from dictdumper.formats.xml import XML
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs
from tests.project.test_docs_mermaid_labels_unit import FLOWCHARTS, blocks
from tests.project.test_docs_mermaid_layout_unit import statements
from tests.project.test_docs_mermaid_links_unit import CLICK, LINK, anchors

if TYPE_CHECKING:
    from collections.abc import Mapping

PAGE = SOURCE_DIR / 'dictdumper' / 'index.rst'
#: A node and its label, ``Name["text"]``, capturing both.
NODE = re.compile(r'^(?P<node>\w+)\["(?P<label>[^"]*)"\]$')
#: An arrow from a base to a class subclassing it, capturing both.
ARROW = re.compile(r'^(?P<base>\w+)\s*-->\s*(?P<cls>\w+)$')
#: A chain of invisible links, which only lays its nodes out.
SPACER = re.compile(r'^\w+(?:\s*~~~\s*\w+)+$')
#: A ``class`` statement, capturing the nodes it names and the class it gives them.
CLASS = re.compile(r'^class\s+(?P<nodes>\w+(?:,\w+)*)\s+(?P<name>[\w-]+)$')
#: The class marking a node abstract, and the last line of an abstract node's label.
ABSTRACT, MARK = 'abstract', '(abstract)'


def _name(cls: type) -> str:
    """The full name of ``cls``, which its entry's ``id`` is."""
    return f'{cls.__module__}.{cls.__qualname__}'


def _target(cls: type) -> str:
    """The ``click`` target of the entry of ``cls`` from :data:`PAGE`, for a class defined outside an ``__init__``."""
    module = cls.__module__[len('dictdumper.'):] if cls.__module__.startswith('dictdumper.') else cls.__module__
    return f'{module.replace(".", "/")}.html#{_name(cls)}'


def hierarchy() -> list[type[Dumper]]:
    """:class:`~dictdumper.dumper.Dumper` and each public subclass the package defines, by full name."""
    found: dict[str, type[Dumper]] = {}
    for info in pkgutil.walk_packages(dictdumper.__path__, f'{dictdumper.__name__}.'):
        module = importlib.import_module(info.name)
        for name, value in vars(module).items():
            # NOTE: a subscripted collections.abc alias passes isinstance(..., type) on 3.9 and 3.10 (#639).
            if (isinstance(value, type) and get_origin(value) is None and issubclass(value, Dumper)
                    and not name.startswith('_') and value.__module__ == module.__name__):
                found[_name(value)] = value
    return [found[name] for name in sorted(found)]


def flowcharts(page: pathlib.Path) -> list[list[str]]:
    """The statements of each flowchart on ``page``, its header first, past its front matter and comments."""
    return [[text for _, text in statements(body)] for kind, body in blocks(page) if kind in FLOWCHARTS]


def entries(page: pathlib.Path, root: pathlib.Path) -> dict[str, set[str]]:
    """The ``click`` target on ``page`` of each entry a page under ``root`` writes, by the entry's ``id``."""
    here = posixpath.dirname(page.relative_to(root).as_posix()) or '.'
    found: dict[str, set[str]] = {}
    for source in sorted(root.rglob('*.rst')):
        doc = posixpath.relpath(source.relative_to(root).with_suffix('').as_posix(), here)
        for anchor in anchors(source.read_text(encoding='utf-8')):
            found.setdefault(anchor, set()).add(f'{doc}.html#{anchor}')
    return found


def faults(chart: list[str], classes: list[type], targets: Mapping[str, set[str]]) -> list[str]:
    """Each way the flowchart ``chart`` does not draw ``classes`` as the code defines them.

    ``chart`` is a flowchart's statements, its header first, as :func:`flowcharts` gives
    them, and ``targets`` the ``click`` targets of each entry, as :func:`entries` gives
    them. Past the header, the check reads a node's label (``Name["Name<br/>(abstract)"]``),
    an arrow (``Base --> Name``), invisible links (``A ~~~ B``), a ``classDef``, a ``class``
    statement and a ``click``, and skips ``accTitle`` and ``accDescr``. It names any other
    statement, so that no link or mark goes unread.

    """
    known = {cls.__qualname__: cls for cls in classes}
    found: list[str] = []
    nodes: set[str] = set()
    drawn: set[tuple[str, str]] = set()
    styled: set[str] = set()
    labels: dict[str, list[str]] = {}
    links: dict[str, str] = {}
    defined: bool = False
    for statement in chart[1:]:
        word = statement.split()[0].rstrip(':')
        if word in ('accTitle', 'accDescr'):
            continue
        if word == 'classDef':
            defined = defined or statement.split()[1:2] == [ABSTRACT]
        elif (node := NODE.match(statement)) is not None:
            nodes.add(node['node'])
            labels[node['node']] = node['label'].split('<br/>')
        elif (arrow := ARROW.match(statement)) is not None:
            nodes.update((arrow['base'], arrow['cls']))
            drawn.add((arrow['base'], arrow['cls']))
        elif SPACER.match(statement):
            nodes.update(statement.replace('~', ' ').split())
        elif (marked := CLASS.match(statement)) is not None:
            nodes.update(marked['nodes'].split(','))
            if marked['name'] == ABSTRACT:
                styled.update(marked['nodes'].split(','))
        elif (click := CLICK.match(statement)) is not None:
            nodes.add(click['node'])
            link = LINK.match(click['rest'])
            links[click['node']] = click['rest'] if link is None else link['target']
        else:
            found.append(f'cannot read {statement!r}')
    found += [f'{name} is no dumper class' for name in sorted(nodes - known.keys())]
    found += [f"{name}'s label names {lines[0]}" for name, lines in sorted(labels.items())
              if name in known and lines[0] != name]
    bases = {(base.__qualname__, cls.__qualname__) for cls in classes for base in cls.__bases__ if base in classes}
    found += [f'no arrow from {base} to {name}, which subclasses it directly' for base, name in sorted(bases - drawn)]
    found += [f'an arrow from {base} to {name}, which does not subclass it directly'
              for base, name in sorted(drawn - bases) if base in known and name in known]
    for cls in classes:
        name, pages = cls.__qualname__, targets.get(_name(cls), set())
        if not pages:
            found.append(f'no page writes an entry for {_name(cls)}')
        elif links.get(name) not in pages:
            found.append(f'{name} links to {links.get(name, "nothing")}, not to its entry {" or ".join(sorted(pages))}')
    for cls in classes:
        name, abstract = cls.__qualname__, inspect.isabstract(cls)
        state = 'is abstract' if abstract else 'is not abstract'
        if (labels.get(name, [name])[-1] == MARK) != abstract:
            found.append(f'{name} {state}, but its label {"does not end" if abstract else "ends"} in {MARK}')
        if (name in styled) != abstract:
            found.append(f'{name} {state}, but {"is not" if abstract else "is"} in the {ABSTRACT} class')
    if styled and not defined:
        found.append(f'no classDef styles the {ABSTRACT} class')
    return found


class DiagramTests(unittest.TestCase):
    """The page's diagram is each dumper class, its bases, its entry and whether it is abstract."""

    def test_the_hierarchy_holds_each_dumper(self) -> None:
        """A walk that missed a module would leave the check below passing on a short list."""
        self.assertTrue({'Dumper', 'JSON', 'JSONL', 'PLIST', 'TOML', 'Tree', 'XML', 'YAML'}
                        <= {cls.__qualname__ for cls in hierarchy()})

    def test_the_diagram_is_each_class_as_the_code_defines_it(self) -> None:
        """A class moved to another base, added, dropped, made abstract or documented elsewhere leaves the
        diagram behind the code."""
        docs()
        charts = flowcharts(PAGE)
        where = PAGE.relative_to(SOURCE_DIR).as_posix()
        self.assertEqual(len(charts), 1, f'draw the class hierarchy on {where} as one Mermaid flowchart')
        self.assertEqual(faults(charts[0], hierarchy(), entries(PAGE, SOURCE_DIR)), [])


class FaultTests(unittest.TestCase):
    """The check names each fault on a diagram written for it."""

    #: The classes the diagrams are checked against.
    classes = [Dumper, JSON, PLIST, Tree, XML]
    #: The ``click`` target of each class's entry.
    targets = {_name(cls): {_target(cls)} for cls in classes}
    #: A diagram of :attr:`classes` with no fault, as :func:`flowcharts` gives it.
    good = (
        'flowchart TD',
        'accTitle: Classes',
        'accDescr: Flowchart: the classes.',
        'Dumper["Dumper<br/>(abstract)"]',
        'XML["XML<br/>(abstract)"]',
        'Dumper --> JSON',
        'Dumper --> Tree',
        'Dumper --> XML',
        'XML --> PLIST',
        'JSON ~~~ Tree',
        'classDef abstract stroke-dasharray: 6 3, font-style: italic',
        'class Dumper,XML abstract',
        'click Dumper href "dumper.html#dictdumper.dumper.Dumper"',
        'click JSON "formats/json.html#dictdumper.formats.json.JSON" "JSON" _self',
        'click Tree href "formats/tree.html#dictdumper.formats.tree.Tree"',
        'click XML href "formats/xml.html#dictdumper.formats.xml.XML"',
        'click PLIST href "formats/plist.html#dictdumper.formats.plist.PLIST"',
    )

    def edited(self, replace: Mapping[str, str], *added: str) -> list[str]:
        """:attr:`good` with each statement ``replace`` holds swapped for its value, dropped where that is
        empty, and ``added`` after it."""
        self.assertLessEqual(set(replace), set(self.good), 'replace only a statement the diagram holds')
        return [new for new in (replace.get(old, old) for old in self.good) if new] + list(added)

    def test_the_diagram_of_the_classes_passes(self) -> None:
        """A link with or without ``href``, a tooltip and a target, and invisible links, are read."""
        self.assertEqual(faults(list(self.good), self.classes, self.targets), [])

    def test_a_missing_or_wrong_arrow_is_named(self) -> None:
        chart = self.edited({'Dumper --> Tree': '', 'XML --> PLIST': 'Tree --> PLIST'})
        self.assertEqual(faults(chart, self.classes, self.targets), [
            'no arrow from Dumper to Tree, which subclasses it directly',
            'no arrow from XML to PLIST, which subclasses it directly',
            'an arrow from Tree to PLIST, which does not subclass it directly',
        ])

    def test_a_statement_the_check_cannot_read_is_named(self) -> None:
        """A link of another kind, an arrow to several nodes, an inline class and a subgraph are each named."""
        chart = self.edited({}, 'Tree -.-> PLIST', 'JSON --> Tree & XML', 'XML:::abstract', 'subgraph s [S]', 'end')
        self.assertEqual(faults(chart, self.classes, self.targets), [
            "cannot read 'Tree -.-> PLIST'",
            "cannot read 'JSON --> Tree & XML'",
            "cannot read 'XML:::abstract'",
            "cannot read 'subgraph s [S]'",
            "cannot read 'end'",
        ])

    def test_a_stray_or_mislabelled_node_is_named(self) -> None:
        chart = self.edited({'XML["XML<br/>(abstract)"]': 'XML["PLIST<br/>(abstract)"]'},
                            'Dumper --> YAML', 'click YAML href "yaml.html#yaml.YAML"')
        self.assertEqual(faults(chart, self.classes, self.targets),
                         ['YAML is no dumper class', "XML's label names PLIST"])

    def test_a_wrong_or_missing_link_is_named(self) -> None:
        """A link to another class's entry, a callback, no link, and a class no page documents are each named."""
        json, tree = (_target(cls) for cls in (JSON, Tree))
        clicks = {statement.split()[1]: statement for statement in self.good if statement.startswith('click ')}
        chart = self.edited({clicks['JSON']: f'click JSON href "{tree}"', clicks['Tree']: '',
                             clicks['XML']: 'click XML callback'})
        targets = {name: pages for name, pages in self.targets.items() if name != _name(PLIST)}
        self.assertEqual(faults(chart, self.classes, targets), [
            f'JSON links to {tree}, not to its entry {json}',
            'no page writes an entry for dictdumper.formats.plist.PLIST',
            f'Tree links to nothing, not to its entry {tree}',
            'XML links to callback, not to its entry formats/xml.html#dictdumper.formats.xml.XML',
        ])

    def test_a_wrong_or_dropped_abstract_mark_is_named(self) -> None:
        """Each mark is held to :func:`inspect.isabstract` on its own, and the class needs its ``classDef``."""
        chart = self.edited({'XML["XML<br/>(abstract)"]': 'XML["XML"]',
                             'class Dumper,XML abstract': 'class Dumper,JSON abstract'}, 'JSON["JSON<br/>(abstract)"]')
        self.assertEqual(faults(chart, self.classes, self.targets), [
            'JSON is not abstract, but its label ends in (abstract)',
            'JSON is not abstract, but is in the abstract class',
            'XML is abstract, but its label does not end in (abstract)',
            'XML is abstract, but is not in the abstract class',
        ])
        chart = self.edited({'classDef abstract stroke-dasharray: 6 3, font-style: italic': ''})
        self.assertEqual(faults(chart, self.classes, self.targets), ['no classDef styles the abstract class'])

    def test_each_flowchart_is_read_past_its_preamble(self) -> None:
        """Front matter, a comment and an ``accDescr`` block are left out, a state diagram is no flowchart, and a
        page without one has none."""
        with tempfile.TemporaryDirectory() as scratch:
            page = pathlib.Path(scratch) / 'page.rst'
            page.write_text('.. mermaid::\n\n'
                            '   ---\n   config:\n     flowchart:\n       nodeSpacing: 30\n   ---\n'
                            '   %% a comment\n'
                            '   flowchart TD\n'
                            '       accDescr {\n           A --> B, in prose\n       }\n'
                            '       A --> B\n'
                            '\n'
                            '.. mermaid::\n\n'
                            '   stateDiagram-v2\n'
                            '       direction TB\n', encoding='utf-8')
            self.assertEqual(flowcharts(page), [['flowchart TD', 'A --> B']])
            page.write_text('Class Hierarchy\n---------------\n\n.. list-table::\n', encoding='utf-8')
            self.assertEqual(flowcharts(page), [])

    def test_an_entry_is_linked_from_the_page(self) -> None:
        """An entry's target is relative to the page and listed for each page writing it, and an entry kept out
        of the index has none."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'sub').mkdir()
            (root / 'api.rst').write_text('.. autoclass:: pkg.mod.Cls\n'
                                          '\n'
                                          '.. autoclass:: pkg.mod.Hidden\n'
                                          '   :no-index:\n', encoding='utf-8')
            (root / 'sub' / 'more.rst').write_text('.. autoclass:: pkg.mod.Cls\n', encoding='utf-8')
            (root / 'sub' / 'page.rst').write_text('No entry here.\n', encoding='utf-8')
            self.assertEqual(entries(root / 'sub' / 'page.rst', root),
                             {'pkg.mod.Cls': {'../api.html#pkg.mod.Cls', 'more.html#pkg.mod.Cls'}})


if __name__ == '__main__':
    unittest.main()
