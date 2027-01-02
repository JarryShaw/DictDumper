"""#146: the API pages list each module's members in source order.

PyPCAPKit's *Class Member Lists* rule, adopted for 1.0.0 (#126): an ``autoclass``
whose body has section comments lists its members explicitly rather than through
``:members:``, in the order the body defines them, each section's run under a
``.. rubric::`` naming the comment in Title Case without its period, so
``# Data models.`` gives *Data Models*.

* :class:`ClassBlockTests` -- each such block on a page under
  :file:`docs/source/dictdumper/` lists every member its class body defines, as
  :func:`expected` gives them, and only those. A private class attribute is listed
  only if a public docstring or a user page links to it (#352), and a rubric left
  with no member goes.
* :class:`LinkScanTests` -- :func:`linked` finds those links, and no other.
* :class:`ModuleOrderTests` -- each section of a page lists the module members it
  documents in the order the module defines them.

The checks parse the pages and the source, and import nothing they scan. The source
distribution ships only the changelog pages of :file:`docs/`, so there the page
checks skip.

"""

from __future__ import annotations

import ast
import functools
import pathlib
import re
import unittest
from typing import TYPE_CHECKING

from tests._support import make_tempdir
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
#: An ``:attr:`` role, capturing its target: bare, after ``~``, or after a title as ``title <target>``.
ATTR = re.compile(r':attr:`(?:[^`<]*<(?P<titled>[^`<>]+)>|~?(?P<bare>[^`<>]+))`')
#: A page directive setting the module its targets resolve in.
MODULE = re.compile(r'^\.\. (?:py:)?(?:current)?module:: (?P<name>\S+)[ \t]*$', re.MULTILINE)
#: A private name: one leading underscore, so no dunder.
PRIVATE = re.compile(r'_[^_]\w*')


def title(comment: str) -> str:
    """A section comment's rubric: Title Case, without its period."""
    words = comment.rstrip('.').split()
    return ' '.join(word if index and word in SMALL else word[:1].upper() + word[1:]
                    for index, word in enumerate(words))


def source(module: str) -> pathlib.Path:
    """The file defining the dotted ``module``."""
    path = ROOT.joinpath(*module.split('.'))
    return path / '__init__.py' if path.is_dir() else path.with_suffix('.py')


def split(name: str) -> tuple[str, str]:
    """A dotted name as its module and the member's name, the module the longest prefix with a file."""
    parts = name.split('.')
    for cut in range(len(parts) - 1, 0, -1):
        if source('.'.join(parts[:cut])).is_file():
            return '.'.join(parts[:cut]), '.'.join(parts[cut:])
    raise AssertionError(f'{name} names no module under dictdumper/')


def public(name: str) -> bool:
    """Whether ``name`` is public: no leading underscore, or a dunder."""
    return not name.startswith('_') or (name.startswith('__') and name.endswith('__'))


def docstrings(node: ast.Module | ast.ClassDef, module: str,
               cls: str = '') -> Iterator[tuple[str, str, str]]:
    """Each docstring of ``node`` and of its public classes and functions, as its module, its class and its text."""
    text = ast.get_docstring(node, clean=False)
    if text:
        yield module, cls, text
    for item in node.body:
        if isinstance(item, ast.ClassDef) and public(item.name):
            yield from docstrings(item, module, f'{cls}.{item.name}' if cls else item.name)
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and public(item.name):
            text = ast.get_docstring(item, clean=False)
            if text:
                yield module, cls, text


def targets(text: str, module: str, cls: str) -> Iterator[str]:
    """The dotted names each ``:attr:`` role in ``text`` may link, as Sphinx tries a relative target."""
    for match in ATTR.finditer(text):
        target = re.sub(r'\s+', '', match['titled'] or match['bare'])
        if target.startswith('!'):  # no link
            continue
        target = target.lstrip('~')
        yield target
        if cls:
            yield f'{cls}.{target}'
        if module:
            yield f'{module}.{target}'
            if cls:
                yield f'{module}.{cls}.{target}'


def linked(package: pathlib.Path, pages: pathlib.Path) -> frozenset[str]:
    """What an ``:attr:`` role links from a public docstring under ``package`` or a user page under ``pages``.

    A module is public when no part of its dotted name is private, and a user page is
    any page outside :file:`contributing/` (#352).

    """
    found: set[str] = set()
    for path in sorted(package.rglob('*.py')):
        parts = path.relative_to(package.parent).with_suffix('').parts
        parts = parts[:-1] if parts[-1] == '__init__' else parts
        if all(public(part) for part in parts):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for module, cls, text in docstrings(tree, '.'.join(parts)):
                found.update(targets(text, module, cls))
    for path in sorted(pages.rglob('*.rst')):
        if path.relative_to(pages).parts[0] == 'contributing':
            continue
        text = path.read_text(encoding='utf-8')
        modules = [(match.start(), match['name']) for match in MODULE.finditer(text)]
        for match in ATTR.finditer(text):
            module = ([name for start, name in modules if start < match.start()] or [''])[-1]
            found.update(targets(match[0], module, ''))
    return frozenset(found)


@functools.lru_cache(maxsize=None)
def links() -> frozenset[str]:
    """What :func:`linked` finds in :file:`dictdumper/` and :file:`docs/source/`."""
    return linked(ROOT / 'dictdumper', SOURCE_DIR)


def defined(body: list[ast.stmt]) -> Iterator[tuple[int, str, str]]:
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


def expected(name: str) -> list[tuple[str, str]] | None:
    """The rubrics and member directives a block for the class ``name`` lists, or :obj:`None` without sections.

    A private class attribute nothing links is left out, and a rubric with it if no
    member is left under it.

    """
    module, qualname = split(name)
    path = source(module)
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    node = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == qualname)
    sections = banners(node, path.read_text(encoding='utf-8').splitlines())
    if not sections:
        return None
    found: list[tuple[str, str]] = []
    current: str | None = None
    for line, kind, member in defined(node.body):
        if kind == 'autoattribute' and PRIVATE.fullmatch(member) and f'{name}.{member}' not in links():
            continue
        section = [comment for number, comment in sections if number < line][-1:]
        if section and section[0] != current:
            current = section[0]
            found.append(('rubric', title(current)))
        found.append((kind, member))
    return found


def pages() -> list[pathlib.Path]:
    docs()
    found = sorted((SOURCE_DIR / 'dictdumper').rglob('*.rst'))
    if not found:
        raise AssertionError('docs/source/dictdumper/ has no page')
    return found


def class_blocks(text: str) -> Iterator[tuple[str, list[str], list[tuple[str, str]]]]:
    """Each class directive in ``text``, as its name, its options and its rubrics and member directives."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = TOP.match(line)
        if match is None or match['kind'] not in ('class', 'exception'):
            continue
        body: list[str] = []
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
        checked: list[str] = []
        for page in pages():
            where = page.relative_to(SOURCE_DIR).as_posix()
            for name, options, listed in class_blocks(page.read_text(encoding='utf-8')):
                want = expected(name)
                if want is None:
                    continue
                checked.append(name)
                with self.subTest(page=where, cls=name):
                    self.assertNotIn(':members:', options, 'list the members, which :members: cannot title')
                    self.assertEqual(listed, want)
        self.assertIn('dictdumper.dumper.Dumper', checked)
        self.assertIn('dictdumper.formats.json.JSON', checked)


class LinkScanTests(unittest.TestCase):
    """:func:`linked` counts a public docstring and a user page, and nothing else (#352)."""

    def test_the_scan(self) -> None:
        root = pathlib.Path(make_tempdir(self))
        package, pages = root / 'pkg', root / 'source'
        (pages / 'contributing').mkdir(parents=True)
        (pages / 'pkg').mkdir()
        package.mkdir()
        (package / '__init__.py').write_text('"""Uses :attr:`pkg.mod.Box._module`."""\n', encoding='utf-8')
        (package / '_hidden.py').write_text('"""Uses :attr:`pkg.mod.Box._private_module`."""\n', encoding='utf-8')
        (package / 'mod.py').write_text(
            'class Box:\n'
            '    """Uses :attr:`_class` and :attr:`title\n    <pkg.mod.Box._titled>`."""\n'
            '    def run(self):\n'
            '        """Uses :attr:`~pkg.mod.Box._method`."""\n'
            '    def _run(self):\n'
            '        """Uses :attr:`pkg.mod.Box._private_method`."""\n'
            '\n'
            'class _Base:\n'
            '    """Uses :attr:`pkg.mod.Box._private_class`."""\n', encoding='utf-8')
        (pages / 'page.rst').write_text('.. module:: pkg.mod\n\n:attr:`Box._page`, :attr:`!Box._unlinked`\n',
                                        encoding='utf-8')
        (pages / 'pkg' / 'mod.rst').write_text(':attr:`pkg.mod.Box._nested`\n', encoding='utf-8')
        (pages / 'contributing' / 'rules.rst').write_text(':attr:`pkg.mod.Box._contributing`\n', encoding='utf-8')
        found = linked(package, pages)
        for name in ('_module', '_class', '_titled', '_method', '_page', '_nested'):
            with self.subTest(name=name):
                self.assertIn(f'pkg.mod.Box.{name}', found)
        for name in ('_private_module', '_private_method', '_private_class', '_unlinked', '_contributing'):
            with self.subTest(name=name):
                self.assertNotIn(f'pkg.mod.Box.{name}', found)


class ModuleOrderTests(unittest.TestCase):
    """Each page's sections list the module's members in the order the module defines them."""

    def test_each_section_follows_the_module(self) -> None:
        checked = 0
        for page in pages():
            where = page.relative_to(SOURCE_DIR).as_posix()
            for section in HEADING.split(page.read_text(encoding='utf-8')):
                names = [match['name'] for match in map(TOP.match, section.splitlines()) if match]
                lines: dict[str, int] = {}
                for name in names:
                    module, member = split(name)
                    tree = ast.parse(source(module).read_text(encoding='utf-8'))
                    lines[name] = next(line for line, _, bound in defined(tree.body) if bound == member)
                checked += len(names)
                with self.subTest(page=where, section=section.strip().splitlines()[:1]):
                    self.assertEqual(names, sorted(names, key=lines.__getitem__))
        self.assertGreater(checked, 0)


if __name__ == '__main__':
    unittest.main()
