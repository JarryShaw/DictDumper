# -*- coding: utf-8 -*-
"""#148, #323, #336: every class under :file:`dictdumper/` keeps the section comments' meanings and order.

:file:`docs/source/contributing/conventions/member-sections.rst` gives section
comments a meaning -- every ``@property`` under ``# Properties.``, public methods
under ``# Methods.``, every dunder under ``# Data models.``, every other private
method under ``# Utilities.`` -- in that order, and puts no member above a class's
first section comment. A method under any other comment, a topic section such as
``# Functions.``, keeps its place. Ported from PyPCAPKit's section-meanings pin.

The page also places topic sections among the meanings (#148): ``# Type registry.``
between the properties and the methods, ``# Attributes.`` between the methods and
the data models, and ``# Functions.`` last. :data:`ORDER` holds those and the
meanings as one sequence, so a placement binds a class without the section it
names, and a topic section out of place is an ``order`` finding as a meaning out of
order is (#323); any other title is skipped. The page words each place as
:func:`place` derives it from :data:`ORDER`, and its check fails where they differ.

A name the class body binds has the one place the page gives it (#336):
``__type__`` under ``# Type registry.``, and any other name an assignment or
annotation binds under ``# Attributes.``. One anywhere else is misfiled.

:func:`audit` reads a class from source, importing nothing it scans: a section
comment is a ``# Title.`` line between two lines of ``#`` in the class's own body,
not in a method's or a nested class's, and a member is a ``def`` or ``async def``,
its decorators included, consecutive ones of one name -- a property and its setter
-- being one member, or each name an assignment binds, plain, chained, augmented or
annotated, through a tuple, a list or a starred target too (:func:`bound`). The
source distribution ships :file:`dictdumper/` but not the page, so there only the
checks of the page skip.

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
#: The meanings and the topic sections the page places, in the one order they run.
ORDER = ('Properties.', 'Type registry.', 'Methods.', 'Attributes.', 'Data models.', 'Utilities.', 'Functions.')
#: Decorators that make a member a property.
PROPERTY_DECORATORS = frozenset({'property', 'cached_property', 'getter', 'setter', 'deleter'})
#: A section comment's title line, between two rule lines.
TITLE = re.compile(r'^\s*# (?P<title>[A-Z][^#]*\.)\s*$')
RULE = re.compile(r'^\s*#{3,}\s*$')
#: A topic section's place on the page: its title, what it gathers, then ``between`` two titles or ``last``.
PLACE = re.compile(r'``# (?P<title>[A-Z][^`]*\.)``(?:(?!``# )[^;])*?'
                   r'(?P<place>between ``# [A-Z][^`]*\.`` and ``# [A-Z][^`]*\.``|\blast\b)')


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
    """The section comments in ``node``'s own body, as ``(line number, title)``, none inside a statement of it, such
    as a method or a nested class, from its ``def`` or ``class`` line on."""
    inner = {number for stmt in node.body for number in range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1)}
    found = []
    for number in range(node.lineno + 1, node.end_lineno or node.body[-1].lineno):
        match = TITLE.match(lines[number - 1])
        if number not in inner and match and RULE.match(lines[number - 2]) and RULE.match(lines[number]):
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


def bound(target: 'ast.expr') -> 'Iterator[str]':
    """Each name an assignment to ``target`` binds, through a tuple, a list or a starred target."""
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from bound(element)
    elif isinstance(target, ast.Starred):
        yield from bound(target.value)


def members(node: 'ast.ClassDef') -> 'list[tuple[str, int, str]]':
    """The members of ``node`` in body order, as ``(name, first line, the comment it belongs under)``."""
    found = []  # type: list[tuple[str, int, str]]
    for stmt in node.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if found and found[-1][0] == stmt.name:
                continue
            first = min([stmt.lineno] + [decorator.lineno for decorator in stmt.decorator_list])
            found.append((stmt.name, first, kind(stmt)))
        elif isinstance(stmt, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                for name in bound(target):
                    found.append((name, stmt.lineno, 'Type registry.' if name == '__type__' else 'Attributes.'))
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
            continue
        # A topic section keeps the methods it gathers, but a name the body binds has one place.
        held = above[-1] in MEANINGS or belongs not in MEANINGS
        if held and above[-1] != belongs:
            found['misfiled'].append(f'{name} is under # {above[-1]} but belongs under # {belongs}')
    seen = [title for _, title in sections if title in ORDER]
    if seen != sorted(set(seen), key=ORDER.index):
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


def place(title: 'str') -> 'str':
    """Where :data:`ORDER` puts the topic section ``title``, in the page's words."""
    index = ORDER.index(title)
    if index == len(ORDER) - 1:
        return 'last'
    return f'between ``# {ORDER[index - 1]}`` and ``# {ORDER[index + 1]}``'


def banner(title: 'str') -> 'str':
    return f'    ##########\n    # {title}\n    ##########\n'


#: ``Sound`` files each kind under its comment, with a topic section; ``Misfiled``
#: files each kind under another's comment, out of order, a property and its setter
#: being one member; ``Kinds`` files each other property decorator and an async def
#: under ``# Methods.``; ``Swapped`` binds ``__type__`` and an annotation each under
#: the other's section; ``Misplaced`` has the meanings in order and every placed topic
#: section out of place, beside a title :data:`ORDER` skips; ``Unfiled`` has members
#: above its first comment, one by its decorator alone; ``Ruled`` has a title with a
#: rule above it only and one with a rule below it only, which are no section
#: comments; ``Unpacked`` binds names by unpacking and by augmented assignment above
#: its first comment and under ``# Methods.``, where it also chains an assignment and
#: assigns to a subscript and an attribute, which bind none; ``Outer`` holds a section
#: comment in a method and ``Inner``, a nested class with its own; ``Plain`` has no
#: section comments.
FIXTURE = textwrap.dedent('''\
    class Sound:
    {properties}
        @property
        def name(self): ...

        @name.setter
        def name(self, value): ...

    {registry}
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

        @name.setter
        def name(self, value): ...

        def _helper(self): ...

    {properties}
        def read(self): ...

    {utilities}
        def __call__(self): ...

    {models}
        def _other(self): ...


    class Kinds:
    {methods}
        @functools.cached_property
        def size(self): ...

        @Base.mode.getter
        def mode(self): ...

        @Base.data.setter
        def data(self, value): ...

        @Base.flag.deleter
        def flag(self): ...

        async def _fetch(self): ...


    class Swapped:
    {registry}
        size: int

    {attributes}
        __type__ = ()


    class Misplaced:
    {functions}
        def _append_str(self): ...

    {properties}
        @property
        def name(self): ...

    {defaults}
        def _default(self): ...

    {methods}
        def read(self): ...

    {models}
        def __init__(self): ...

    {attributes}
        lead = None

    {registry}
        __type__ = ()


    class Unfiled:
        """A docstring is no member."""

        lead = None

        def __init__(self): ...

        @staticmethod
    {methods}
        def make(): ...

        def read(self): ...


    class Ruled:
    {methods}
        def read(self): ...

        ##########
        # Utilities.
        def _helper(self): ...

        # Data models.
        ##########
        def __init__(self): ...


    class Unpacked:
        lead, (tail, *rest) = None, (None, None)
        count += 1

    {methods}
        def read(self): ...

        [first, second] = None, None
        total += 1
        table[0], holder.name = None, None
        low = high = 0


    class Outer:
    {methods}
        def read(self):
            ##########
            # Utilities.
            ##########
            return None

        class Inner:
            ##########
            # Properties.
            ##########
            def write(self): ...

        def write(self): ...


    class Plain:
        def read(self): ...
''').format(properties=banner('Properties.'), registry=banner('Type registry.'), methods=banner('Methods.'),
            attributes=banner('Attributes.'), models=banner('Data models.'), utilities=banner('Utilities.'),
            functions=banner('Functions.'), defaults=banner('Defaults.'))


class TestAudit(unittest.TestCase):
    """The audit finds each misfiled kind and binding, a member above the first comment and a section out of place."""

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

    def test_each_property_decorator_and_an_async_def_are_found(self) -> None:
        """Each decorator but ``property`` files its def under ``# Properties.``, and an async def is a member."""
        self.assertEqual(self.found['Kinds'], {'misfiled': [
            'size is under # Methods. but belongs under # Properties.',
            'mode is under # Methods. but belongs under # Properties.',
            'data is under # Methods. but belongs under # Properties.',
            'flag is under # Methods. but belongs under # Properties.',
            '_fetch is under # Methods. but belongs under # Utilities.',
        ], 'unfiled': [], 'order': []})

    def test_each_binding_out_of_its_place_is_found(self) -> None:
        self.assertEqual(self.found['Swapped'], {'misfiled': [
            'size is under # Type registry. but belongs under # Attributes.',
            '__type__ is under # Attributes. but belongs under # Type registry.',
        ], 'unfiled': [], 'order': []})

    def test_an_order_out_of_place_is_found(self) -> None:
        self.assertEqual(self.found['Misfiled']['order'], ['Methods. < Properties. < Utilities. < Data models.'])

    def test_a_topic_section_out_of_place_is_found(self) -> None:
        self.assertEqual(self.found['Misplaced'], {'misfiled': [], 'unfiled': [], 'order': [
            'Functions. < Properties. < Methods. < Data models. < Attributes. < Type registry.',
        ]})

    def test_a_member_above_the_first_comment_is_found(self) -> None:
        """A def whose decorator alone is above the first comment is above it too."""
        self.assertEqual(self.found['Unfiled'], {'misfiled': [], 'unfiled': ['lead', '__init__', 'make'], 'order': []})

    def test_a_title_without_both_rules_is_no_section_comment(self) -> None:
        self.assertEqual(self.found['Ruled'], {'misfiled': [
            '_helper is under # Methods. but belongs under # Utilities.',
            '__init__ is under # Methods. but belongs under # Data models.',
        ], 'unfiled': [], 'order': []})

    def test_each_name_an_assignment_binds_is_found(self) -> None:
        """Each name an unpacked target, a chained assignment or an augmented one binds is a member, unfiled or
        misfiled."""
        self.assertEqual(self.found['Unpacked'], {'misfiled': [
            'first is under # Methods. but belongs under # Attributes.',
            'second is under # Methods. but belongs under # Attributes.',
            'total is under # Methods. but belongs under # Attributes.',
            'low is under # Methods. but belongs under # Attributes.',
            'high is under # Methods. but belongs under # Attributes.',
        ], 'unfiled': ['lead', 'tail', 'rest', 'count'], 'order': []})

    def test_a_nested_class_has_its_own_sections(self) -> None:
        """A nested class is audited, by its own section comments, and neither its comments nor a method's are the
        enclosing class's."""
        self.assertEqual(self.found['Outer'], {'misfiled': [], 'unfiled': [], 'order': []})
        self.assertEqual(self.found['Inner'], {'misfiled': [
            'write is under # Properties. but belongs under # Methods.',
        ], 'unfiled': [], 'order': []})

    def test_a_class_without_comments_is_not_audited(self) -> None:
        self.assertEqual(self.found['Plain'], {'misfiled': [], 'unfiled': [], 'order': []})


class TestMemberSections(unittest.TestCase):
    """Every class under :file:`dictdumper/` with section comments keeps the meanings and :data:`ORDER`."""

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

    def test_the_sections_run_in_order(self) -> None:
        self.assertEqual(self.findings('order'), [], ' < '.join(ORDER))

    def test_the_scan_reaches_every_dumper(self) -> None:
        for name in ('dictdumper.dumper.Dumper', 'dictdumper.formats.json.JSON', 'dictdumper.formats.plist.PLIST',
                     'dictdumper.formats.tree.Tree', 'dictdumper.formats.xml.XML'):
            with self.subTest(name=name):
                self.assertIn(name, self.found)

    def test_the_page_lists_the_meanings_in_order(self) -> None:
        """The page's table names each comment with a meaning, in the order this audit holds."""
        if not PAGE.parent.is_dir():
            self.skipTest(f'{PAGE.parent.relative_to(ROOT).as_posix()} is not shipped in the source distribution')
        self.assertTrue(PAGE.is_file(), f'{PAGE.relative_to(ROOT)} is missing')
        text = PAGE.read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^   \* - ``# ([A-Z][a-z ]+\.)``$', text, re.MULTILINE), list(MEANINGS))
        self.assertIn(f':file:`{pathlib.Path(__file__).relative_to(ROOT).as_posix()}`', text)

    def test_the_page_places_each_topic_section(self) -> None:
        """The page places each topic section where :data:`ORDER` puts it, in that order, and no other title."""
        if not PAGE.parent.is_dir():
            self.skipTest(f'{PAGE.parent.relative_to(ROOT).as_posix()} is not shipped in the source distribution')
        found = []  # type: list[tuple[str, str]]
        for paragraph in re.split(r'\n\s*\n', PAGE.read_text(encoding='utf-8')):
            found.extend((match['title'], match['place']) for match in PLACE.finditer(' '.join(paragraph.split())))
        self.assertEqual(found, [(title, place(title)) for title in ORDER if title not in MEANINGS])


if __name__ == '__main__':
    unittest.main()
