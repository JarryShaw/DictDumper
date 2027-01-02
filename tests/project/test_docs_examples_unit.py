"""#146, #273: the code on the guide pages and in the README runs, and writes what they show.

:func:`check` runs a page's Python code blocks in order, in one namespace, from
an empty working directory. A block after one, whose ``:caption:`` names a file it
wrote, shows that file, its tabs as four spaces; one captioned ``Output`` shows
what it printed; a comment after code on its line shows a line of a file its block
wrote. :func:`fences` reads the README, the PyPI page, as :func:`blocks` reads a
page: a fence opening on ``$ cat <file>`` shows that file, tabs and all.

* :class:`BlockTests` -- :func:`blocks` reads each spelling Sphinx renders as a
  code block: ``code-block``, ``sourcecode`` or ``code``, its name in any case,
  with any option and indent docutils takes. A ``default`` block runs, as does one
  in each :data:`PYTHON` spelling, and :func:`check` gives what the code printed
  or wrote, whatever the page shows.
* :class:`ExampleTests` -- each page in :data:`PAGES` shows what its code writes,
  and shows something, with no ``RegistryWarning``; a format name its code
  registers ends with the test (#348). :func:`blocks` reads each code block there.
* :class:`ReadmeTests` -- so does the README. Its first example, made on a ``Tree``
  (:data:`TREE`), writes its ``out.txt``; its ``MyJSON`` records a ``UserList``
  registered with ``encode_items`` as it records a ``tuple``; and its encoder,
  silent on ``MyJSON``, works on ``JSON`` itself but warns, pointing to a subclass.

It imports :mod:`dictdumper` to run the code. The source distribution ships the
README but, of :file:`docs/`, only the changelog pages, so there the pages skip.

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
from typing import TYPE_CHECKING
from unittest import mock

from dictdumper.utilities.warnings import RegistryWarning
from tests._support import catch_warnings
from tests.project.test_docs_diagram_sources_unit import README, SOURCE_DIR, docs

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Any

#: The pages whose code runs.
PAGES = ('usage.rst', 'ext.rst')
#: The languages besides ``default`` whose blocks run: those Sphinx's ``PygmentsBridge.get_lexer`` takes as Python
#: before asking Pygments, each in any case, as Pygments matches an alias.
PYTHON = ('py', 'py3', 'python', 'python3')
#: A code block at the left margin, capturing its language and the lines under it: a ``code-block`` or
#: ``sourcecode`` directive, or ``code``, which ``sphinx.directives.patches.Code`` renders as one but without a
#: ``:caption:``. As docutils reads a directive, its name matches in any case, spaces follow the ``..``, and one
#: may precede the ``::``.
BLOCK = re.compile(r'^\.\.[ ]+(?:code-block|sourcecode|code)[ ]?::[ ]+(?P<language>\S+)\n'
                   r'(?P<block>(?:[ ]+\S.*\n|\n)*)', re.IGNORECASE | re.MULTILINE)
#: A code block wherever docutils may run one: indented, past a bullet or a field marker, or naming no language.
HEAD = re.compile(r'(?<![`\w])\.\.[ ]+(?:code-block|sourcecode|code)[ ]?::(?:[ ]|$)', re.IGNORECASE | re.MULTILINE)
#: An option before a code block's body, capturing its name and value; each one ``CodeBlock`` and ``Code`` take
#: is named in letters and hyphens.
OPTION = re.compile(r':(?P<name>[\w-]+):(?: +(?P<value>.*)|$)')
#: A Markdown fence at the left margin, capturing its language.
FENCE = re.compile(r'^(?P<fence>`{3,})(?P<language>[^`\s]*)[^\n]*\n(?P<body>.*?)^(?P=fence)[ \t]*$',
                   re.MULTILINE | re.DOTALL)
#: The command opening a fence that shows a file, capturing the file.
CAT = re.compile(r'\$ cat (?P<file>\S+)\n')
#: :data:`CAT` wherever a fence may open on it: indented, or in a fence of tildes.
CATS = re.compile('^[ ]*' + CAT.pattern, re.MULTILINE)
#: The README shows ``out.txt`` as its first example's calls write it on a ``Tree``,
#: so that example runs again, with this replacement, before the file is shown.
TREE = ("dictdumper.JSON('out.json')", "dictdumper.Tree('out.txt')")


def blocks(text: str) -> list[tuple[str, str, str]]:
    """Each code block in ``text`` (:data:`BLOCK`), as its language, its caption and its body.

    As docutils reads a directive, each line's trailing whitespace is dropped, the lines under it lose their least
    indent, and those before the first blank line are its options, so a block whose options it refuses or which
    holds no body is left out.

    """
    found: list[tuple[str, str, str]] = []
    for match in BLOCK.finditer(''.join(f'{line.rstrip()}\n' for line in text.splitlines())):
        lines = textwrap.dedent(match['block']).split('\n')
        options = [OPTION.match(line) for line in lines[:lines.index('')]]
        code = '\n'.join(lines[lines.index(''):]).strip('\n')
        if code and all(options):
            caption = next((option['value'] for option in options if option['name'] == 'caption'), '')
            found.append((match['language'], caption or '', code))
    return found


def fences(text: str) -> list[tuple[str, str, str]]:
    """Each fence in ``text``, as :func:`blocks` gives a ``code-block``: one opening on
    ``$ cat <file>`` is captioned with the file, and its body is the rest."""
    found: list[tuple[str, str, str]] = []
    for match in FENCE.finditer(text):
        cat = CAT.match(match['body'])
        caption, body = (cat['file'], match['body'][cat.end():]) if cat else ('', match['body'])
        found.append((match['language'], caption, body.strip('\n')))
    return found


def comments(code: str) -> list[str]:
    """Each comment in ``code`` after code on its line, without its ``#``."""
    return [token.string[1:].strip() for token in tokenize.generate_tokens(io.StringIO(code).readline)
            if token.type == tokenize.COMMENT and token.line[:token.start[1]].strip()]


def texts(root: pathlib.Path) -> dict[str, str]:
    """The text of each file in ``root``, by name."""
    return {path.name: path.read_text(encoding='utf-8') for path in root.iterdir() if path.is_file()}


@contextlib.contextmanager
def _chdir(path: pathlib.Path) -> Iterator[None]:
    """Run the block in ``path``, as :func:`contextlib.chdir` does from Python 3.11 (#639)."""
    cwd = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(cwd)


def check(found: list[tuple[str, str, str]], root: pathlib.Path, *, tabsize: int | None = 4,
          namespace: dict[str, Any] | None = None) -> list[tuple[str, str, str]]:
    """Each captioned block after a ``python`` one in ``found``, and each comment after code,
    as its caption, what it shows and what was written.

    ``found`` holds a page's :func:`blocks` or the README's :func:`fences`. A file's
    tabs are compared as ``tabsize`` spaces, or as tabs for :data:`None`. The code runs
    in ``namespace``, a new one by default, compiled without this module's ``__future__``
    imports, so that its annotations are evaluated as in a reader's own module (#639).

    """
    namespace = {'__name__': '__guide__'} if namespace is None else namespace
    printed: str = ''
    shown: list[tuple[str, str, str]] = []
    with _chdir(root):
        for language, caption, body in found:
            if language == 'default' or language.lower() in PYTHON:
                before = texts(root)
                code = compile(body, '<guide>', 'exec', dont_inherit=True)
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    exec(code, namespace)  # pylint: disable=exec-used  # nosec: B102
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

    def test_each_option_is_read(self) -> None:
        """A hyphenated option, such as ``CodeBlock``'s ``:emphasize-lines:`` and ``:lineno-start:`` or ``Code``'s
        ``:number-lines:``, is read, before or after a ``:caption:``."""
        self.assertEqual(blocks('.. code-block:: python\n   :emphasize-lines: 1\n\n   x = 1\n\n'
                                '.. code-block:: text\n   :caption: out.txt\n   :lineno-start: 3\n\n   y\n\n'
                                '.. code:: python\n   :number-lines:\n\n   z = 2\n'),
                         [('python', '', 'x = 1'), ('text', 'out.txt', 'y'), ('python', '', 'z = 2')])

    def test_trailing_whitespace_and_any_indent_are_read(self) -> None:
        """docutils drops a line's trailing whitespace, and takes the options and body under a directive at any
        indent they share."""
        self.assertEqual(blocks('.. code-block:: python  \n\n   x = 1\n\n'
                                '.. code-block:: text\n    :caption: Output \n\n    2\n'),
                         [('python', '', 'x = 1'), ('text', 'Output', '2')])

    def test_a_block_docutils_refuses_is_not_read(self) -> None:
        """A line before the first blank one that is no option, which docutils reads as a second argument, or no
        body makes no code block."""
        self.assertEqual(blocks('.. code-block:: python\n   x = 1\n\n   y = 2\n\n'
                                '.. code-block:: python\n   :linenos:\n'), [])

    def test_default_and_each_python_spelling_runs(self) -> None:
        """Sphinx highlights ``default``, and each :data:`PYTHON` spelling in any case, as Python, so a block in each
        runs."""
        with tempfile.TemporaryDirectory(prefix='dictdumper-146-') as tmp:
            shown = check(blocks('.. code-block:: default\n\n   ran = ["default"]\n\n'
                                 '.. code-block:: py\n\n   ran.append("py")\n\n'
                                 '.. code-block:: Python\n\n   ran.append("Python")\n\n'
                                 '.. code-block:: py3\n\n   ran.append("py3")\n\n'
                                 '.. code-block:: python3\n\n   ran.append("python3")\n   print(*ran)\n\n'
                                 '.. code-block:: text\n   :caption: Output\n\n   default py Python py3 python3\n'),
                          pathlib.Path(tmp))
        self.assertEqual(shown, [('Output', 'default py Python py3 python3', 'default py Python py3 python3')])

    def test_a_block_showing_otherwise_gives_a_mismatch(self) -> None:
        """:func:`check` gives what the code printed or wrote, so an ``Output`` block or a captioned file showing
        anything else, or a comment naming a line its block never wrote, even one an earlier block wrote, differs
        from it."""
        with tempfile.TemporaryDirectory(prefix='dictdumper-146-') as tmp:
            shown = check(blocks('.. code-block:: python\n\n   print(1 + 1)\n'
                                 '   with open("out.txt", "w", encoding="utf-8") as file:\n'
                                 '       file.write("a\\n")  # b\n\n'
                                 '.. code-block:: text\n   :caption: Output\n\n   3\n\n'
                                 '.. code-block:: text\n   :caption: out.txt\n\n   c\n\n'
                                 '.. code-block:: python\n\n'
                                 '   with open("next.txt", "w", encoding="utf-8") as file:\n'
                                 '       file.write("d\\n")  # a\n'), pathlib.Path(tmp))
        self.assertEqual(shown, [('# b', 'b', 'a\n'), ('Output', '3', '2'), ('out.txt', 'c', 'a'),
                                 ('# a', 'a', 'd\n')])

    def test_a_block_it_cannot_read_is_counted(self) -> None:
        """:data:`HEAD` finds a code block :func:`blocks` does not read: in a note, there also with spaces after its
        ``..``, one before its ``::`` or its name in capitals; past a bullet or a field marker; or naming no
        language. It finds none in an inline literal."""
        text = ('.. note::\n\n   .. code-block:: python\n\n      x = 1\n\n'
                '   ..  code-block:: python\n\n      a = 5\n\n   .. code-block :: python\n\n      b = 6\n\n'
                '   .. CODE-BLOCK:: python\n\n      c = 7\n\n* .. code:: python\n\n     y = 2\n\n'
                ':Example: .. sourcecode:: python\n\n             z = 3\n\n.. code-block::\n\n   w = 4\n\n'
                'Write ``.. code-block:: python`` here.\n')
        self.assertEqual((len(HEAD.findall(text)), blocks(text)), (7, []))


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
                with catch_warnings(record=True, action='always') as caught:
                    shown = check(blocks(page.read_text(encoding='utf-8')), pathlib.Path(tmp))
                self.assertEqual([str(warning.message) for warning in caught
                                  if issubclass(warning.category, RegistryWarning)], [])
                self.assertTrue(shown, f'{name} shows no output')
                for caption, body, written in shown:
                    self.assertEqual(body, written, f'{name}: {caption}')

    def test_each_code_block_on_a_page_is_read(self) -> None:
        """A code block :func:`blocks` cannot read would be neither run nor compared, so the page fails instead: put
        it at the left margin, naming its language."""
        docs()
        for name in PAGES:
            with self.subTest(page=name):
                text = (SOURCE_DIR / name).read_text(encoding='utf-8')
                self.assertEqual(len(blocks(text)), len(HEAD.findall(text)), f'{name} has a code block not read')


class ReadmeTests(unittest.TestCase):
    """The README's code, run, writes what the README shows and says."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-273-')
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.text = README.read_text(encoding='utf-8')
        found = fences(self.text)
        first = next(body for language, _, body in found if language == 'python')
        self.assertIn(TREE[0], first, 'the first example makes no dumper for a Tree to replace')
        found.insert([caption for _, caption, _ in found].index('out.txt'), ('python', '', first.replace(*TREE)))
        self.namespace: dict[str, Any] = {'__name__': '__guide__'}
        with catch_warnings(record=True, action='always') as caught:
            self.shown = check(found, self.root, tabsize=None, namespace=self.namespace)
        self.warned = [str(warning.message) for warning in caught if issubclass(warning.category, RegistryWarning)]

    def test_it_shows_what_its_code_writes(self) -> None:
        cats = CATS.findall(self.text)
        self.assertTrue(cats, 'README.md shows no file')
        self.assertEqual([caption for caption, _, _ in self.shown if not caption.startswith('#')], cats)
        for caption, body, written in self.shown:
            with self.subTest(shown=caption):
                self.assertEqual(body, written)

    def test_a_fence_it_cannot_read_is_counted(self) -> None:
        """:data:`CATS` finds a ``$ cat`` fence :func:`fences` does not read, indented or of tildes, so a README
        holding one fails: open it at the left margin, in backticks."""
        text = ('```shell\n$ cat a.txt\na\n```\n\n  ```shell\n  $ cat b.txt\n  b\n  ```\n\n'
                '~~~shell\n$ cat c.txt\nc\n~~~\n')
        self.assertEqual((CATS.findall(text), [caption for _, caption, _ in fences(text)]),
                         (['a.txt', 'b.txt', 'c.txt'], ['a.txt']))

    def test_a_user_list_is_recorded_as_a_tuple_is(self) -> None:
        """Once ``MyJSON`` registers ``dictdumper.toolkit.encode_items`` for it, the files differ in the type alone."""
        my_json = self.namespace['MyJSON']
        my_json.register(collections.UserList, self.namespace['dictdumper'].toolkit.encode_items)
        written: dict[str, str] = {}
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
        written: dict[str, str] = {}
        for dumper in (self.namespace['MyJSON'], shipped):
            path = self.root / f'{dumper.__name__}.json'
            dumper(str(path))({'price': decimal.Decimal('9.99')}, name='order')
            written[dumper.__name__] = path.read_text(encoding='utf-8')
        self.assertEqual(written['JSON'], written['MyJSON'])


if __name__ == '__main__':
    unittest.main()
