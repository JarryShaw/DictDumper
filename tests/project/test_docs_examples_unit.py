# -*- coding: utf-8 -*-
"""#146: the code on the guide pages runs, and writes what the pages show.

:func:`check` runs a page's ``python`` code blocks in order, in one namespace, from
an empty working directory. A block after one, whose ``:caption:`` names a file it
wrote, shows that file, its tabs as four spaces; one captioned ``Output`` shows
what it printed.

* :class:`ExampleTests` -- each page in :data:`PAGES` shows what its code writes,
  and shows something.

It imports :mod:`dictdumper` to run the code. The source distribution ships no
:file:`docs/`, so there these skip.

"""

from __future__ import annotations

import contextlib
import io
import os
import pathlib
import re
import tempfile
import textwrap
import unittest

from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

#: The pages whose code runs.
PAGES = ('usage.rst', 'ext.rst')
#: A ``code-block`` directive at the left margin, capturing its language.
BLOCK = re.compile(r'^\.\. code-block:: (?P<language>\S+)\n(?P<options>(?:   :\w+:.*\n)*)\n(?P<body>(?:   .*\n|\n)+)',
                   re.MULTILINE)


def blocks(text: 'str') -> 'list[tuple[str, str, str]]':
    """Each ``code-block`` in ``text``, as its language, its caption and its dedented body."""
    found = []  # type: list[tuple[str, str, str]]
    for match in BLOCK.finditer(text):
        caption = re.search(r':caption: (.+)', match['options'])
        found.append((match['language'], caption.group(1).strip() if caption else '',
                      textwrap.dedent(match['body']).strip('\n')))
    return found


def check(text: 'str', root: 'pathlib.Path') -> 'list[tuple[str, str, str]]':
    """Each captioned block after a ``python`` one in ``text``, as its caption, what it shows and what was written."""
    namespace = {'__name__': '__guide__'}  # type: dict[str, object]
    printed, shown = '', []  # type: str, list[tuple[str, str, str]]
    cwd = os.getcwd()
    os.chdir(root)
    try:
        for language, caption, body in blocks(text):
            if language == 'python':
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    exec(compile(body, '<guide>', 'exec'), namespace)  # pylint: disable=exec-used  # nosec: B102
                printed = stdout.getvalue()
            elif caption == 'Output':
                shown.append((caption, body, printed.strip('\n')))
            elif caption:
                written = (root / caption).read_text(encoding='utf-8')
                shown.append((caption, body, written.expandtabs(4).strip('\n')))
    finally:
        os.chdir(cwd)
    return shown


class ExampleTests(unittest.TestCase):
    """Each page's code, run, writes what the page shows."""

    def test_each_page_shows_what_its_code_writes(self) -> None:
        docs()
        for name in PAGES:
            with self.subTest(page=name), tempfile.TemporaryDirectory(prefix='dictdumper-146-') as tmp:
                page = SOURCE_DIR / name
                self.assertTrue(page.is_file(), f'docs/source/{name} is missing')
                shown = check(page.read_text(encoding='utf-8'), pathlib.Path(tmp))
                self.assertTrue(shown, f'{name} shows no output')
                for caption, body, written in shown:
                    self.assertEqual(body, written, f'{name}: {caption}')


if __name__ == '__main__':
    unittest.main()
