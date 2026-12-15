# -*- coding: utf-8 -*-
"""#146: the API pages list each module's members in source order.

PyPCAPKit's *Class Member Lists* rule, adopted for 1.0.0 (#126): an ``autoclass``
whose body has section comments lists its members explicitly rather than through
``:members:``, in the order the body defines them, each section's run under a
``.. rubric::`` naming the comment in Title Case without its period, so
``# Data models.`` gives *Data Models*.

* :class:`ClassBlockTests` -- each such block on :file:`docs/source/dictdumper*.rst`
  lists every member its class body defines, as :func:`expected` gives them, and
  only those.
* :class:`ModuleOrderTests` -- each section of a page lists the module members it
  documents in the order the module defines them.

The checks parse the pages and the source, and import nothing they scan. The source
distribution ships no :file:`docs/`, so there these skip.

"""

from __future__ import annotations

import ast
import pathlib
import re
import unittest
from typing import TYPE_CHECKING

from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs
from tests.project.test_member_sections import ROOT, banners

if TYPE_CHECKING:
    from collections.abc import Iterator

#: An autodoc directive at the left margin, capturing its kind and the dotted name.
TOP = re.compile(r'^\.\. auto(?P<kind>class|exception|function|data):: (?P<name>[\w.]+)$')
#: A member directive or a rubric nested one level under a class directive.
NESTED = re.compile(r'^   \.\. (?:(?P<kind>auto(?:property|method|attribute))|rubric):: (?P<name>\S.*)$')
#: A section heading: its title, then an underline of one repeated character.
HEADING = re.compile(r'^\S.*\n(?:={3,}|-{3,}|~{3,}|\^{3,})$', re.MULTILINE)
#: The words Title Case leaves lowercase unless they lead (``documentation.rst``).
SMALL = frozenset({'a', 'an', 'the', 'and', 'or', 'of', 'in', 'for', 'to'})


def title(comment: 'str') -> 'str':
    """A section comment's rubric: Title Case, without its period."""
    words = comment.rstrip('.').split()
    return ' '.join(word if index and word in SMALL else word[:1].upper() + word[1:]
                    for index, word in enumerate(words))


def source(module: 'str') -> 'pathlib.Path':
    """The file defining the dotted ``module``."""
    path = ROOT.joinpath(*module.split('.'))
    return path / '__init__.py' if path.is_dir() else path.with_suffix('.py')


def split(name: 'str') -> 'tuple[str, str]':
    """A dotted name as its module and the member's name, the module the longest prefix with a file."""
    parts = name.split('.')
    for cut in range(len(parts) - 1, 0, -1):
        if source('.'.join(parts[:cut])).is_file():
            return '.'.join(parts[:cut]), '.'.join(parts[cut:])
    raise AssertionError(f'{name} names no module under dictdumper/')


def defined(body: 'list[ast.stmt]') -> 'Iterator[tuple[int, str, str]]':
    """Each member ``body`` binds, as its first line, the directive documenting it and its name."""
    last = ''
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name == last:
                continue
            kind = 'autoclass' if isinstance(stmt, ast.ClassDef) else 'automethod'
            if any(getattr(item, 'id', getattr(item, 'attr', '')) == 'property' for item in stmt.decorator_list):
                kind = 'autoproperty'
            yield min([stmt.lineno] + [item.lineno for item in stmt.decorator_list]), kind, stmt.name
            last = stmt.name
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                if isinstance(target, ast.Name):
                    yield stmt.lineno, 'autoattribute', target.id
                    last = target.id


def expected(name: 'str') -> 'list[tuple[str, str]] | None':
    """The rubrics and member directives a block for the class ``name`` lists, or :obj:`None` without sections."""
    module, qualname = split(name)
    path = source(module)
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    node = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == qualname)
    sections = banners(node, path.read_text(encoding='utf-8').splitlines())
    if not sections:
        return None
    found, current = [], None  # type: list[tuple[str, str]], str | None
    for line, kind, member in defined(node.body):
        section = [comment for number, comment in sections if number < line][-1:]
        if section and section[0] != current:
            current = section[0]
            found.append(('rubric', title(current)))
        found.append((kind, member))
    return found


def pages() -> 'list[pathlib.Path]':
    docs()
    found = sorted(SOURCE_DIR.glob('dictdumper*.rst'))
    if not found:
        raise AssertionError('docs/source/ has no dictdumper*.rst page')
    return found


def class_blocks(text: 'str') -> 'Iterator[tuple[str, list[str], list[tuple[str, str]]]]':
    """Each class directive in ``text``, as its name, its options and its rubrics and member directives."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = TOP.match(line)
        if match is None or match['kind'] not in ('class', 'exception'):
            continue
        body = []  # type: list[str]
        for nested in lines[index + 1:]:
            if nested.strip() and not nested.startswith('   '):
                break
            body.append(nested)
        options = [item.strip().split()[0] for item in body if item.strip().startswith(':')]
        listed = [(found['kind'] or 'rubric', found['name'].strip()) for found in map(NESTED.match, body) if found]
        yield match['name'], options, listed


class ClassBlockTests(unittest.TestCase):
    """A class with section comments lists its own members, in body order, under its rubrics."""

    def test_each_block_lists_its_body(self) -> None:
        checked = []  # type: list[str]
        for page in pages():
            for name, options, listed in class_blocks(page.read_text(encoding='utf-8')):
                want = expected(name)
                if want is None:
                    continue
                checked.append(name)
                with self.subTest(page=page.name, cls=name):
                    self.assertNotIn(':members:', options, 'list the members, which :members: cannot title')
                    self.assertEqual(listed, want)
        self.assertIn('dictdumper.dumper.Dumper', checked)
        self.assertIn('dictdumper.formats.json.JSON', checked)


class ModuleOrderTests(unittest.TestCase):
    """Each page's sections list the module's members in the order the module defines them."""

    def test_each_section_follows_the_module(self) -> None:
        checked = 0
        for page in pages():
            for section in HEADING.split(page.read_text(encoding='utf-8')):
                names = [match['name'] for match in map(TOP.match, section.splitlines()) if match]
                lines = {}  # type: dict[str, int]
                for name in names:
                    module, member = split(name)
                    tree = ast.parse(source(module).read_text(encoding='utf-8'))
                    lines[name] = next(line for line, _, bound in defined(tree.body) if bound == member)
                checked += len(names)
                with self.subTest(page=page.name, section=section.strip().splitlines()[:1]):
                    self.assertEqual(names, sorted(names, key=lines.__getitem__))
        self.assertGreater(checked, 0)


if __name__ == '__main__':
    unittest.main()
