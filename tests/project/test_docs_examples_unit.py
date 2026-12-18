# -*- coding: utf-8 -*-
"""#146, #273: the code on the guide pages and in the README runs, and writes what they show.

:func:`check` runs a page's ``python`` code blocks in order, in one namespace, from
an empty working directory. A block after one, whose ``:caption:`` names a file it
wrote, shows that file, its tabs as four spaces; one captioned ``Output`` shows
what it printed; a comment after code on its line shows a line of a file its block
wrote. :func:`fences` reads the README, the PyPI page, as :func:`blocks` reads a
page: a fence opening on ``$ cat <file>`` shows that file, tabs and all.

* :class:`BlockTests` -- :func:`blocks` reads each spelling Sphinx renders as a
  code block: ``code-block``, ``sourcecode`` or ``code``, its name in any case.
* :class:`ExampleTests` -- each page in :data:`PAGES` shows what its code writes,
  and shows something, with no ``RegistryWarning``; a format name its code
  registers ends with the test (#348).
* :class:`ReadmeTests` -- so does the README. Its first example, made on a ``Tree``
  (:data:`TREE`), writes its ``out.txt``; its ``MyJSON`` records a ``UserList``
  registered with ``encode_items`` as it records a ``tuple``; and its encoder,
  silent on ``MyJSON``, works on ``JSON`` itself but warns, pointing to a subclass.

It imports :mod:`dictdumper` to run the code. The source distribution ships the
README but no :file:`docs/`, so there the pages skip.

"""

from __future__ import annotations

import collections
import contextlib
import decimal
import io
import os
import pathlib
import re
import tempfile
import textwrap
import tokenize
import unittest
import warnings
from typing import TYPE_CHECKING
from unittest import mock

from dictdumper.utilities.warnings import RegistryWarning
from tests.project.test_docs_diagram_sources_unit import README, SOURCE_DIR, docs

if TYPE_CHECKING:
    from typing import Any, Optional

#: The pages whose code runs.
PAGES = ('usage.rst', 'ext.rst')
#: A code block at the left margin, capturing its language: a ``code-block`` or ``sourcecode`` directive, or
#: ``code``, which ``sphinx.directives.patches.Code`` renders as one but without a ``:caption:``. As docutils reads
#: a directive, its name matches in any case, spaces follow the ``..``, and one may precede the ``::``.
BLOCK = re.compile(r'^\.\.[ ]+(?:code-block|sourcecode|code)[ ]?::[ ]+(?P<language>\S+)\n'
                   r'(?P<options>(?:   :\w+:.*\n)*)\n(?P<body>(?:   .*\n|\n)+)', re.IGNORECASE | re.MULTILINE)
#: A Markdown fence at the left margin, capturing its language.
FENCE = re.compile(r'^(?P<fence>`{3,})(?P<language>[^`\s]*)[^\n]*\n(?P<body>.*?)^(?P=fence)[ \t]*$',
                   re.MULTILINE | re.DOTALL)
#: The command opening a fence that shows a file, capturing the file.
CAT = re.compile(r'\$ cat (?P<file>\S+)\n')
#: The README shows ``out.txt`` as its first example's calls write it on a ``Tree``,
#: so that example runs again, with this replacement, before the file is shown.
TREE = ("dictdumper.JSON('out.json')", "dictdumper.Tree('out.txt')")


def blocks(text: 'str') -> 'list[tuple[str, str, str]]':
    """Each code block in ``text`` (:data:`BLOCK`), as its language, its caption and its dedented body."""
    found = []  # type: list[tuple[str, str, str]]
    for match in BLOCK.finditer(text):
        caption = re.search(r':caption: (.+)', match['options'])
        found.append((match['language'], caption.group(1).strip() if caption else '',
                      textwrap.dedent(match['body']).strip('\n')))
    return found


def fences(text: 'str') -> 'list[tuple[str, str, str]]':
    """Each fence in ``text``, as :func:`blocks` gives a ``code-block``: one opening on
    ``$ cat <file>`` is captioned with the file, and its body is the rest."""
    found = []  # type: list[tuple[str, str, str]]
    for match in FENCE.finditer(text):
        cat = CAT.match(match['body'])
        caption, body = (cat['file'], match['body'][cat.end():]) if cat else ('', match['body'])
        found.append((match['language'], caption, body.strip('\n')))
    return found


def comments(code: 'str') -> 'list[str]':
    """Each comment in ``code`` after code on its line, without its ``#``."""
    return [token.string[1:].strip() for token in tokenize.generate_tokens(io.StringIO(code).readline)
            if token.type == tokenize.COMMENT and token.line[:token.start[1]].strip()]


def texts(root: 'pathlib.Path') -> 'dict[str, str]':
    """The text of each file in ``root``, by name."""
    return {path.name: path.read_text(encoding='utf-8') for path in root.iterdir() if path.is_file()}


def check(found: 'list[tuple[str, str, str]]', root: 'pathlib.Path', *, tabsize: 'Optional[int]' = 4,
          namespace: 'Optional[dict[str, Any]]' = None) -> 'list[tuple[str, str, str]]':
    """Each captioned block after a ``python`` one in ``found``, and each comment after code,
    as its caption, what it shows and what was written.

    ``found`` holds a page's :func:`blocks` or the README's :func:`fences`. A file's
    tabs are compared as ``tabsize`` spaces, or as tabs for :data:`None`. The code runs
    in ``namespace``, a new one by default.

    """
    namespace = {'__name__': '__guide__'} if namespace is None else namespace
    printed, shown = '', []  # type: str, list[tuple[str, str, str]]
    cwd = os.getcwd()
    os.chdir(root)
    try:
        for language, caption, body in found:
            if language == 'python':
                before = texts(root)
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    exec(compile(body, '<guide>', 'exec'), namespace)  # pylint: disable=exec-used  # nosec: B102
                printed = stdout.getvalue()
                wrote = [text for name, text in texts(root).items() if before.get(name) != text]
                lines = {line.strip() for text in wrote for line in text.splitlines()}
                shown.extend((f'# {comment}', comment, comment if comment in lines else '\n'.join(wrote))
                             for comment in comments(body))
            elif caption == 'Output':
                shown.append((caption, body, printed.strip('\n')))
            elif caption:
                written = (root / caption).read_text(encoding='utf-8')
                shown.append((caption, body, (written if tabsize is None else written.expandtabs(tabsize)).strip('\n')))
    finally:
        os.chdir(cwd)
    return shown


class BlockTests(unittest.TestCase):
    """:func:`blocks` reads each spelling Sphinx renders as a code block."""

    def test_a_name_in_any_case_is_read(self) -> None:
        """docutils matches a directive's name in any case, so a ``Code-Block``'s code runs and the output a
        ``CODE-BLOCK`` shows is compared."""
        with tempfile.TemporaryDirectory(prefix='dictdumper-146-') as tmp:
            shown = check(blocks('.. Code-Block:: python\n\n   print(1 + 1)\n\n'
                                 '.. CODE-BLOCK:: text\n   :caption: Output\n\n   2\n'), pathlib.Path(tmp))
        self.assertEqual(shown, [('Output', '2', '2')])

    def test_sourcecode_code_and_spaced_delimiters_are_read(self) -> None:
        """``sourcecode`` and ``code`` render as code blocks, and so does a directive with more than one space after
        its ``..`` or its ``::``, or with one before the ``::``."""
        self.assertEqual(blocks('.. sourcecode:: python\n\n   x = 1\n\n.. code:: python\n\n   y = 2\n\n'
                                '..  code-block :: text\n   :caption: Output\n\n   3\n\n'
                                '.. code-block::  json\n\n   {}\n'),
                         [('python', '', 'x = 1'), ('python', '', 'y = 2'), ('text', 'Output', '3'),
                          ('json', '', '{}')])


class ExampleTests(unittest.TestCase):
    """Each page's code, run, writes what the page shows."""

    def setUp(self) -> None:
        # NOTE: ext.rst's dumper registers its format name, which would outlast the test.
        patcher = mock.patch.dict('dictdumper.utilities.registry.FORMATS')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_each_page_shows_what_its_code_writes(self) -> None:
        docs()
        for name in PAGES:
            with self.subTest(page=name), tempfile.TemporaryDirectory(prefix='dictdumper-146-') as tmp:
                page = SOURCE_DIR / name
                self.assertTrue(page.is_file(), f'docs/source/{name} is missing')
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    shown = check(blocks(page.read_text(encoding='utf-8')), pathlib.Path(tmp))
                self.assertEqual([str(warning.message) for warning in caught
                                  if issubclass(warning.category, RegistryWarning)], [])
                self.assertTrue(shown, f'{name} shows no output')
                for caption, body, written in shown:
                    self.assertEqual(body, written, f'{name}: {caption}')


class ReadmeTests(unittest.TestCase):
    """The README's code, run, writes what the README shows and says."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-273-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.text = README.read_text(encoding='utf-8')
        found = fences(self.text)
        first = next(body for language, _, body in found if language == 'python')
        self.assertIn(TREE[0], first, 'the first example makes no dumper for a Tree to replace')
        found.insert([caption for _, caption, _ in found].index('out.txt'), ('python', '', first.replace(*TREE)))
        self.namespace = {'__name__': '__guide__'}  # type: dict[str, Any]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            self.shown = check(found, self.root, tabsize=None, namespace=self.namespace)
        self.warned = [str(warning.message) for warning in caught if issubclass(warning.category, RegistryWarning)]

    def test_it_shows_what_its_code_writes(self) -> None:
        cats = re.findall('^' + CAT.pattern, self.text, re.MULTILINE)
        self.assertTrue(cats, 'README.md shows no file')
        self.assertEqual([caption for caption, _, _ in self.shown if not caption.startswith('#')], cats)
        for caption, body, written in self.shown:
            with self.subTest(shown=caption):
                self.assertEqual(body, written)

    def test_a_user_list_is_recorded_as_a_tuple_is(self) -> None:
        """Once ``MyJSON`` registers ``dictdumper.toolkit.encode_items`` for it, the files differ in the type alone."""
        my_json = self.namespace['MyJSON']
        my_json.register(collections.UserList, self.namespace['dictdumper'].toolkit.encode_items)
        written = {}  # type: dict[str, str]
        for value in (collections.UserList([1, 2]), (1, 2)):
            path = self.root / f'{type(value).__name__}.json'
            my_json(str(path))({'items': value}, name='block')
            written[type(value).__name__] = path.read_text(encoding='utf-8')
        self.assertEqual(written['UserList'], written['tuple'].replace('"tuple"', '"UserList"'))

    def test_registering_on_a_shipped_dumper_works_but_warns(self) -> None:
        """``MyJSON``'s encoder, silent there, works on ``JSON`` itself but warns, pointing to a subclass."""
        shipped = self.namespace['dictdumper'].JSON
        self.assertEqual(self.warned, [])
        self.assertNotIn(decimal.Decimal, shipped.__type__)
        self.addCleanup(shipped.__type__.pop, decimal.Decimal, None)
        with self.assertWarnsRegex(RegistryWarning, '^JSON ships with dictdumper: register on a subclass'):
            shipped.register(decimal.Decimal, self.namespace['encode_decimal'])
        written = {}  # type: dict[str, str]
        for dumper in (self.namespace['MyJSON'], shipped):
            path = self.root / f'{dumper.__name__}.json'
            dumper(str(path))({'price': decimal.Decimal('9.99')}, name='order')
            written[dumper.__name__] = path.read_text(encoding='utf-8')
        self.assertEqual(written['JSON'], written['MyJSON'])


if __name__ == '__main__':
    unittest.main()
