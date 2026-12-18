# -*- coding: utf-8 -*-
"""#433: every ``# pylint:`` pragma in :mod:`dictdumper` names a real message.

A pragma that misspells its message, as ``import-outside-top-level`` does for
``import-outside-toplevel``, suppresses nothing: pylint reports ``W0012
unknown-option-value`` on it and still reports the message it was meant to silence,
but Lint's pylint step is advisory, so nothing fails. :data:`KNOWN_MESSAGES` pins the
names the package's pragmas use, and every pragma name has to be on it. Ported from
PyPCAPKit's :file:`tests/project/test_pylint_pragma_names_1923_unit.py`, less its
lookup of each name in pylint's message store, since no pytest job installs pylint.

Pragmas are read from comment tokens with :mod:`tokenize`, so a docstring that quotes
one is not a pragma, and the package is read as text, never imported. The fault cases:
:class:`PragmaParserTests` reads a misspelt name as pylint does, and
:class:`PragmaNameTests` finds one in a module written for the purpose.

"""

from __future__ import annotations

import io
import pathlib
import re
import tempfile
import tokenize
import unittest
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Iterable, Iterator

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: The package ``make pylint`` lints, whose pragmas are checked.
PACKAGE = ROOT / 'dictdumper'

#: A pylint pragma in a comment, read up to the next ``;`` or ``#`` as
#: ``pylint.utils.pragma_parser.OPTION_RGX`` reads it. No comment here spells the
#: pragma's word and colon together, or pylint would read it as one.
PRAGMA = re.compile(r'\bpylint:\s*([^;#\n]+)')

#: The pragma keywords that take a list of messages, from
#: ``pylint.utils.pragma_parser.MESSAGE_KEYWORDS``.
ASSIGNMENT = re.compile(r'^\s*(disable-next|disable-msg|enable-msg|disable|enable)\s*=\s*(.*)$')

#: The message names the package's pragmas may use. Add a name only once ``pylint
#: --list-msgs`` lists it, with the plugins ``PYLINT_FLAGS`` in the Makefile loads.
KNOWN_MESSAGES = frozenset({
    'fixme',
    'protected-access',
    'redefined-builtin',
    'unused-argument',
    'unused-import',
    'useless-import-alias',
})


def names(comment: 'str') -> 'Iterator[str]':
    """The message names the ``pylint:`` pragmas in ``comment`` list."""
    for pragma in PRAGMA.finditer(comment):
        assignment = ASSIGNMENT.match(pragma.group(1))
        if assignment is None:
            continue
        for name in assignment.group(2).split(','):
            name = name.strip()
            if name:
                yield name


def pragmas(path: 'pathlib.Path') -> 'Iterator[tuple[int, str]]':
    """The line and message name of each pragma entry in the comments of ``path``."""
    with path.open('rb') as file:
        for token in tokenize.tokenize(file.readline):
            if token.type == tokenize.COMMENT:
                for name in names(token.string):
                    yield token.start[0], name


def package_pragmas(package: 'pathlib.Path' = PACKAGE) -> 'list[tuple[str, int, str]]':
    """Every pragma entry under ``package``, as the file, line and message name."""
    return [(path.relative_to(package.parent).as_posix(), line, name)
            for path in sorted(package.rglob('*.py'))
            for line, name in pragmas(path)]


def unknown(entries: 'Iterable[tuple[str, int, str]]') -> 'list[str]':
    """The entries whose name is not on :data:`KNOWN_MESSAGES`, as ``file:line: name``."""
    return [f'{path}:{line}: {name}' for path, line, name in entries if name not in KNOWN_MESSAGES]


class PragmaParserTests(unittest.TestCase):
    """The scan reads pragma names the way pylint does."""

    def test_reads_every_name_of_a_pragma(self) -> None:
        comment = '# type: ignore[attr-defined]  # pylint: disable=import-outside-top-level,no-member # isort:skip'
        self.assertEqual(list(names(comment)), ['import-outside-top-level', 'no-member'])

    def test_reads_disable_next(self) -> None:
        self.assertEqual(list(names('# pylint: disable-next=unused-import')), ['unused-import'])

    def test_reads_a_pragma_after_a_comment(self) -> None:
        self.assertEqual(list(names('# TODO: Supports more.  # pylint: disable=fixme')), ['fixme'])

    def test_ignores_prose_about_pragmas(self) -> None:
        self.assertEqual(list(names('# ``# pylint: disable`` is *line*-scoped')), [])

    def test_ignores_pragmas_in_strings(self) -> None:
        source = b'x = "# pylint: disable=not-a-message"  # pylint: disable=invalid-name\n'
        tokens = tokenize.tokenize(io.BytesIO(source).readline)
        comments = [token.string for token in tokens if token.type == tokenize.COMMENT]
        self.assertEqual([name for comment in comments for name in names(comment)], ['invalid-name'])

    def test_package_has_pragmas(self) -> None:
        self.assertTrue(package_pragmas(), f'no pylint pragma found under {PACKAGE}; the scan is broken')


class PragmaNameTests(unittest.TestCase):
    """Every pragma in :data:`PACKAGE` names a message on :data:`KNOWN_MESSAGES`."""

    def test_pragma_names_are_known(self) -> None:
        self.assertEqual(unknown(package_pragmas()), [], 'pylint pragma names not in KNOWN_MESSAGES; check the '
                                                         'spelling against `pylint --list-msgs` before adding one')

    def test_a_misspelt_name_is_caught(self) -> None:
        """The fault case: a package written for the purpose, with one real name and one misspelt."""
        with tempfile.TemporaryDirectory(prefix='dictdumper-433-') as tmp:
            package = pathlib.Path(tmp) / 'package'
            package.mkdir()
            (package / 'module.py').write_text(
                '"""# pylint: disable=not-in-a-comment"""\n'
                'import os  # pylint: disable=unused-import\n'
                'import sys  # pylint: disable=unused-imports\n',
                encoding='utf-8',
            )
            self.assertEqual(unknown(package_pragmas(package)), ['package/module.py:3: unused-imports'])


if __name__ == '__main__':
    unittest.main()
