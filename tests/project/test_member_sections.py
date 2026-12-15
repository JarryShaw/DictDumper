# -*- coding: utf-8 -*-
"""#148: every class under :file:`dictdumper/` keeps the section comments' meanings.

:file:`docs/source/contributing/conventions/member-sections.rst` gives four section
comments a meaning -- every ``@property`` under ``# Properties.``, public methods
under ``# Methods.``, every dunder under ``# Data models.``, every other private
method under ``# Utilities.`` -- in that order, and puts no member above a class's
first section comment. A member under any other comment, a topic section such as
``# Functions.``, keeps its place. Ported from PyPCAPKit's section-meanings pin.

:func:`audit` reads a class from source, importing nothing it scans: a section
comment is a ``# Title.`` line between two lines of ``#``, and a member is a
``def``, its decorators included, consecutive ones of one name -- a property and
its setter -- being one member. The source distribution ships :file:`dictdumper/`
but no :file:`docs/`, so there only the check of the page skips.

"""

from __future__ import annotations

import ast
import pathlib
import re
import tempfile
import textwrap
import unittest
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = ROOT / 'docs' / 'source' / 'contributing' / 'conventions' / 'member-sections.rst'

#: The comments with a meaning, in the order they run.
MEANINGS = ('Properties.', 'Methods.', 'Data models.', 'Utilities.')
#: Decorators that make a member a property.
PROPERTY_DECORATORS = frozenset({'property', 'cached_property', 'getter', 'setter', 'deleter'})
#: A section comment's title line, between two rule lines.
TITLE = re.compile(r'^\s*# (?P<title>[A-Z][^#]*\.)\s*$')
RULE = re.compile(r'^\s*#{3,}\s*$')


def classes(path: 'pathlib.Path') -> 'Iterator[tuple[str, ast.ClassDef]]':
    """Every class defined in ``path``, by qualified name, nested ones included."""
    module = '.'.join(path.relative_to(ROOT).with_suffix('').parts) if path.is_relative_to(ROOT) else path.stem
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))

    def visit(node: 'ast.AST', prefix: 'str') -> 'Iterator[tuple[str, ast.ClassDef]]':
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                yield f'{prefix}.{child.name}', child
                yield from visit(child, f'{prefix}.{child.name}')
            else:
                yield from visit(child, prefix)

    yield from visit(tree, module)


def banners(node: 'ast.ClassDef', lines: 'list[str]') -> 'list[tuple[int, str]]':
    """The section comments in ``node``'s body, as ``(line number, title)``."""
    found = []
    for number in range(node.lineno + 1, node.end_lineno or node.body[-1].lineno):
        match = TITLE.match(lines[number - 1])
        if match and RULE.match(lines[number - 2]) and RULE.match(lines[number]):
            found.append((number, match.group('title')))
    return found


def kind(node: 'ast.FunctionDef | ast.AsyncFunctionDef') -> 'str':
    """The comment a member's kind names."""
    for decorator in node.decorator_list:
        name = decorator.attr if isinstance(decorator, ast.Attribute) else getattr(decorator, 'id', '')
        if name in PROPERTY_DECORATORS:
            return 'Properties.'
    if node.name.startswith('__') and node.name.endswith('__'):
        return 'Data models.'
    return 'Utilities.' if node.name.startswith('_') else 'Methods.'


def members(node: 'ast.ClassDef') -> 'list[tuple[str, int, str]]':
    """The ``def`` members of ``node`` in body order, as ``(name, first line, kind)``."""
    found = []  # type: list[tuple[str, int, str]]
    for stmt in node.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if found and found[-1][0] == stmt.name:
                continue
            first = min([stmt.lineno] + [decorator.lineno for decorator in stmt.decorator_list])
            found.append((stmt.name, first, kind(stmt)))
    return found


def audit(node: 'ast.ClassDef', lines: 'list[str]') -> 'dict[str, list[str]]':
    """What ``node`` breaks: ``misfiled`` members, ``unfiled`` ones and ``order``, each a list of findings."""
    sections = banners(node, lines)
    found = {'misfiled': [], 'unfiled': [], 'order': []}  # type: dict[str, list[str]]
    if not sections:
        return found
    for name, first, belongs in members(node):
        above = [title for number, title in sections if number < first]
        if not above:
            found['unfiled'].append(name)
        elif above[-1] in MEANINGS and above[-1] != belongs:
            found['misfiled'].append(f'{name} is under # {above[-1]} but belongs under # {belongs}')
    seen = [title for _, title in sections if title in MEANINGS]
    if seen != sorted(set(seen), key=MEANINGS.index):
        found['order'].append(' < '.join(seen))
    return found


def audit_tree() -> 'dict[str, dict[str, list[str]]]':
    """Every class under :file:`dictdumper/` with section comments, mapped to its :func:`audit`."""
    found = {}
    for path in sorted((ROOT / 'dictdumper').rglob('*.py')):
        lines = path.read_text(encoding='utf-8').splitlines()
        for name, node in classes(path):
            if banners(node, lines):
                found[name] = audit(node, lines)
    return found


def banner(title: 'str') -> 'str':
    return f'    ##########\n    # {title}\n    ##########\n'


#: ``Sound`` files each kind under its comment, with a topic section; ``Misfiled``
#: files each kind under another's comment, out of order; ``Unfiled`` has members
#: above its first comment; ``Plain`` has no section comments.
FIXTURE = textwrap.dedent('''\
    class Sound:
    {properties}
        @property
        def name(self): ...

        @name.setter
        def name(self, value): ...

    {topic}
        __type__ = ()

    {methods}
        @staticmethod
        def make(): ...

    {models}
        def __init__(self): ...

    {utilities}
        def _helper(self): ...

    {functions}
        def _append_str(self): ...


    class Misfiled:
    {methods}
        @property
        def name(self): ...

        def _helper(self): ...

    {properties}
        def read(self): ...

    {utilities}
        def __call__(self): ...

    {models}
        def _other(self): ...


    class Unfiled:
        """A docstring is no member."""

        lead = None

        def __init__(self): ...

    {methods}
        def read(self): ...


    class Plain:
        def read(self): ...
''').format(properties=banner('Properties.'), topic=banner('Type registry.'), methods=banner('Methods.'),
            models=banner('Data models.'), utilities=banner('Utilities.'), functions=banner('Functions.'))


class TestAudit(unittest.TestCase):
    """The audit finds each misfiled kind, each member above the first comment and an order out of place."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory(prefix='dictdumper-member-sections-') as tmp:
            path = pathlib.Path(tmp, 'fixture.py')
            path.write_text(FIXTURE, encoding='utf-8')
            lines = FIXTURE.splitlines()
            cls.found = {name.rsplit('.', 1)[-1]: audit(node, lines) for name, node in classes(path)}

    def test_a_sound_class_has_no_finding(self) -> None:
        self.assertEqual(self.found['Sound'], {'misfiled': [], 'unfiled': [], 'order': []})

    def test_each_kind_misfiled_is_found(self) -> None:
        self.assertEqual(self.found['Misfiled']['misfiled'], [
            'name is under # Methods. but belongs under # Properties.',
            '_helper is under # Methods. but belongs under # Utilities.',
            'read is under # Properties. but belongs under # Methods.',
            '__call__ is under # Utilities. but belongs under # Data models.',
            '_other is under # Data models. but belongs under # Utilities.',
        ])

    def test_an_order_out_of_place_is_found(self) -> None:
        self.assertEqual(self.found['Misfiled']['order'], ['Methods. < Properties. < Utilities. < Data models.'])

    def test_a_member_above_the_first_comment_is_found(self) -> None:
        self.assertEqual(self.found['Unfiled']['unfiled'], ['__init__'])

    def test_a_class_without_comments_is_not_audited(self) -> None:
        self.assertEqual(self.found['Plain'], {'misfiled': [], 'unfiled': [], 'order': []})


class TestMemberSections(unittest.TestCase):
    """Every class under :file:`dictdumper/` with section comments keeps the meanings and their order."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = audit_tree()

    def findings(self, key: 'str') -> 'list[str]':
        return [f'{name}: {finding}' for name, found in sorted(self.found.items()) for finding in found[key]]

    def test_every_member_is_under_its_kind(self) -> None:
        self.assertEqual(self.findings('misfiled'), [], 'move each member under the comment its kind names '
                                                        '(member-sections.rst)')

    def test_no_member_is_above_the_first_comment(self) -> None:
        self.assertEqual(self.findings('unfiled'), [], 'move each member under a section comment '
                                                       '(member-sections.rst)')

    def test_the_meanings_run_in_order(self) -> None:
        self.assertEqual(self.findings('order'), [], ' < '.join(MEANINGS))

    def test_the_scan_reaches_every_dumper(self) -> None:
        for name in ('dictdumper.dumper.Dumper', 'dictdumper.formats.json.JSON', 'dictdumper.formats.plist.PLIST',
                     'dictdumper.formats.tree.Tree', 'dictdumper.formats.xml.XML'):
            with self.subTest(name=name):
                self.assertIn(name, self.found)

    def test_the_page_lists_the_meanings_in_order(self) -> None:
        """The page's table names each comment this audit holds a class to, in the order it holds."""
        if not (ROOT / 'docs').is_dir():
            self.skipTest('docs/ is not shipped in the source distribution')
        self.assertTrue(PAGE.is_file(), f'{PAGE.relative_to(ROOT)} is missing')
        text = PAGE.read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^   \* - ``# ([A-Z][a-z ]+\.)``$', text, re.MULTILINE), list(MEANINGS))
        self.assertIn(f':file:`{pathlib.Path(__file__).relative_to(ROOT).as_posix()}`', text)


if __name__ == '__main__':
    unittest.main()
