# -*- coding: utf-8 -*-
"""``Tree`` output, compared as text.

Non-ASCII output, UTF-8 under any locale, is checked by
``tests.test_dumper_unit.TestEncoding``.

"""

import array
import collections
import datetime
import decimal
import enum
import json
import os
import re
import types
import unicodedata
import unittest
import uuid

import dictdumper
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, OWN_TEXT_KEYS, TYPE_MIXIN_MEMBERS, Color, check_golden, make_tempdir,
                            read_text)

#: The bidirectional classes of the explicit embeddings, overrides and isolates and of the pops ending them (UAX #9).
EXPLICIT = {'LRE', 'RLE', 'LRO', 'RLO', 'PDF', 'LRI', 'RLI', 'FSI', 'PDI'}
#: Each character Tree escapes but a lone surrogate: those ``str.splitlines()`` breaks at, found by trying every code
#: point, the other C0 controls but tab, DEL and the C1 controls (#354), and the bidi controls, the characters of an
#: ``EXPLICIT`` class and the Arabic letter, left-to-right and right-to-left marks (#362).
ESCAPED = sorted({chr(code) for code in range(0x110000)
                  if len(f'a{chr(code)}b'.splitlines()) > 1 or unicodedata.bidirectional(chr(code)) in EXPLICIT}
                 | {chr(code) for code in (*range(0x09), *range(0x0A, 0x20), *range(0x7F, 0xA0))}
                 | {'\u061c', '\u200e', '\u200f'})


def read_raw(path: str) -> str:
    """Read ``path`` as text, keeping a carriage return, which :func:`read_text` reads as a newline."""
    with open(path, encoding='utf-8', newline='') as file:
        return file.read().replace(os.linesep, '\n')


class TestTreeFile(unittest.TestCase):
    """The file a ``Tree`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.txt')

    def dump_alone(self, value: dict, name: str) -> str:
        """The text a new dumper writes for ``value`` alone."""
        path = os.path.join(self.tmpdir, f'{name}.txt')
        dictdumper.Tree(path)(value, name=name)
        return read_text(path)

    def test_golden_files(self) -> None:
        """Each call leaves the file equal to its golden file."""
        check_golden(self, 'tree')

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.Tree(self.path)
        self.assertEqual(dumper.kind, 'txt')
        self.assertEqual(dumper.filename, self.path)

    def test_new_file_is_empty(self) -> None:
        dictdumper.Tree(self.path)
        self.assertEqual(read_text(self.path), '')

    def test_every_call_appends_a_block(self) -> None:
        """Each call adds its block after a blank line, leaving the earlier ones as they were."""
        blocks = (('first', {'a': 1}), ('second', {'b': {'c': 'd'}}), ('third', {'e': ['f', 'g']}))
        dumper = dictdumper.Tree(self.path)
        texts = []
        for name, value in blocks:
            dumper(value, name=name)
            texts.append(self.dump_alone(value, name))
            with self.subTest(name=name):
                self.assertEqual(read_text(self.path), '\n'.join(texts))

    def test_call_returns_the_dumper(self) -> None:
        dumper = dictdumper.Tree(self.path)
        self.assertIs(dumper({'a': 1}, name='a')({'b': 2}, name='b'), dumper)
        self.assertEqual(read_text(self.path), 'a\n  |-- a -> 1\n\nb\n  |-- b -> 2\n')

    def test_name_omitted(self) -> None:
        """A block without a ``name`` is titled ``None``, as in JSON and PLIST (#139)."""
        dictdumper.Tree(self.path)({'a': 1})
        self.assertEqual(read_text(self.path), 'None\n  |-- a -> 1\n')

    def test_width_defaults_to_40(self) -> None:
        """A dumper given no ``width`` writes as one given 40, as ``check_newline`` decides without one (#355)."""
        value = {'40': 'y' * 40, '41': 'y' * 41, 'p': 'word ' * 20}
        forty = os.path.join(self.tmpdir, 'forty.txt')
        dictdumper.Tree(self.path)(value, name='x')
        dictdumper.Tree(forty, width=40)(value, name='x')
        self.assertEqual(read_text(self.path), read_text(forty))
        self.assertFalse(dictdumper.Tree.check_newline('y' * 40))
        self.assertTrue(dictdumper.Tree.check_newline('y' * 41))

    def test_width_refused(self) -> None:
        """A ``width`` that is no int, a bool included, raises TypeError and one below 1 ValueError, naming the
        value and writing nothing (#355)."""
        for width, error in (('40', TypeError), (40.0, TypeError), (True, TypeError), (0, ValueError),
                             (-1, ValueError)):
            with self.subTest(width=width):
                with self.assertRaisesRegex(error, re.escape(repr(width))):
                    dictdumper.Tree(self.path, width=width)  # type: ignore[arg-type]
                self.assertFalse(os.path.exists(self.path))


class TestTreeValues(unittest.TestCase):
    """How each supported type is written."""

    maxDiff = None

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, value: dict, **options: int) -> str:
        """Dump ``value`` to a fresh file as block ``x``, giving the dumper ``options``, and return the text."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path, **options)(value, name='x')
        return read_text(path)

    def test_scalars(self) -> None:
        """``bool`` is matched before ``int``, its base class, and ``None`` is ``NIL``."""
        self.assertEqual(self.dump({'t': True, 'f': False, 'n': None, 'i': 1, 'r': 2.5, 's': 'text'}), (
            'x\n'
            '  |-- t -> True\n'
            '  |-- f -> False\n'
            '  |-- n -> NIL\n'
            '  |-- i -> 1\n'
            '  |-- r -> 2.5\n'
            '  |-- s -> text\n'
        ))

    def test_subclasses_dispatch_as_their_base(self) -> None:
        class Text(str):
            pass

        class Number(int):
            pass

        class Mapping(dict):
            pass

        self.assertEqual(self.dump({'s': Text('text'), 'i': Number(7), 'm': Mapping(a=1)}), (
            'x\n'
            '  |-- s -> text\n'
            '  |-- i -> 7\n'
            '  |-- m\n'
            '        |-- a -> 1\n'
        ))

    def test_enum_mixins_written_as_their_value(self) -> None:
        """A member of an enum mixing in a str or a number is written as its value, as a StrEnum's is (#242)."""
        class Text(str, enum.Enum):
            B = 'b'

        class Number(int, enum.Enum):
            A = 1

        class Real(float, enum.Enum):
            A = 1.5
            NAN = float('nan')

        class Pair(complex, enum.Enum):
            A = 1 + 2j

        class Flags(enum.IntFlag):
            A = 1
            B = 2

        members = (Text.B, enum.StrEnum('Name', {'B': 'b'}).B, Number.A, enum.IntEnum('Code', {'A': 1}).A,
                   Flags.A | Flags.B, Real.A, Real.NAN, Pair.A)
        for member in members:
            with self.subTest(member=repr(member)):
                self.assertEqual(self.dump({'v': member}), self.dump({'v': member.value}))
        self.assertEqual(self.dump({'m': Text.B}), 'x\n  |-- m -> b\n')

    def test_enum_mixin_keys_and_names(self) -> None:
        """A mixin member as a key at any depth or a block name is written as its value; a bool key as before (#242)."""
        class Text(str, enum.Enum):
            B = 'b'

        class Number(int, enum.Enum):
            A = 1

        class Real(float, enum.Enum):
            A = 1.5

        class Pair(complex, enum.Enum):
            A = 1 + 2j

        path = os.path.join(self.tmpdir, 'out.txt')
        dumper = dictdumper.Tree(path)
        dumper({Number.A: 1, Real.A: 2, Pair.A: 3, False: 4, Text.B: {Number.A: Text.B}}, name=Text.B)
        dumper({'k': 1}, name=Number.A)
        self.assertEqual(read_text(path), (
            'b\n'
            '  |-- 1 -> 1\n'
            '  |-- 1.5 -> 2\n'
            '  |-- (1+2j) -> 3\n'
            '  |-- False -> 4\n'
            '  |-- b\n'
            '        |-- 1 -> b\n'
            '\n'
            '1\n'
            '  |-- k -> 1\n'
        ))

    def test_type_mixin_keys_and_names(self) -> None:
        """A member mixing in a type that is no str or number is a key or block name as its type's ``str()`` (#256)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for case, (member, text) in TYPE_MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                dictdumper.Tree(path)({member: {member: 0}}, name=member)
                self.assertEqual(read_text(path), f'{text}\n  |-- {text}\n        |-- {text} -> 0\n')

    def test_own_text_keys_and_names(self) -> None:
        """A plain member, one whose mixin has no ``__str__``, and another subclass keep their ``str()`` (#256)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for case, (key, text) in OWN_TEXT_KEYS.items():
            with self.subTest(case=case):
                dictdumper.Tree(path)({key: 0}, name=key)
                self.assertEqual(read_text(path), f'{text}\n  |-- {text} -> 0\n')

    def test_subclasses_written_as_their_base(self) -> None:
        """A str or number subclass, as a value or a key, is written as its base type, not by its ``str()`` (#242)."""
        class Text(str):
            def __str__(self) -> str:
                return 'other'

        class Number(int):
            def __str__(self) -> str:
                return 'other'

        self.assertEqual(self.dump({Text('s'): Text('text'), Number(8): Number(7)}), (
            'x\n'
            '  |-- s -> text\n'
            '  |-- 8 -> 7\n'
        ))

    def test_number_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the number writer is written by its ``str()``."""
        class Decimals(dictdumper.Tree):
            __type__ = {decimal.Decimal: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Decimals(path)({'d': decimal.Decimal('1.5')}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 1.5\n')

    def test_nested_dicts(self) -> None:
        self.assertEqual(self.dump({'a': {'b': {'c': 1}, 'd': [2, 3]}, 'e': 4}), (
            'x\n'
            '  |-- a\n'
            '  |     |-- b\n'
            '  |     |     |-- c -> 1\n'
            '  |     |-- d\n'
            '  |           |--> 2\n'
            '  |           |--> 3\n'
            '  |-- e -> 4\n'
        ))

    def test_empty_values(self) -> None:
        """An empty dict, list, string or bytes is written as ``NIL``, one space after its key (#163)."""
        self.assertEqual(self.dump({'dict': {}, 'list': [], 'str': '', 'bytes': b''}), (
            'x\n'
            '  |-- dict -> NIL\n'
            '  |-- list -> NIL\n'
            '  |-- str -> NIL\n'
            '  |-- bytes -> NIL\n'
        ))

    def test_empty_values_in_a_list(self) -> None:
        """An empty item of a list is ``NIL`` on the item's own line, a dict included (#164)."""
        self.assertEqual(self.dump({'k': ['', [], b'', {}]}), (
            'x\n'
            '  |-- k\n'
            '        |--> NIL\n'
            '        |--> NIL\n'
            '        |--> NIL\n'
            '        |--> NIL\n'
        ))

    def test_empty_block(self) -> None:
        self.assertEqual(self.dump({}), 'x -> NIL\n')

    def test_no_trailing_spaces(self) -> None:
        """No line ends in a space when no value does (#163)."""
        text = self.dump({'a': {'b': {'c': 1}, 'd': [{'e': 'f'}, [3], 2]}, 'g': {}, 'h': ['y' * 45, 'z']})
        self.assertNotRegex(text, re.compile(r' $', re.M))

    def test_bytes_like(self) -> None:
        """``bytes`` is its hex digits; other bytes-like values become a branch adding their text."""
        self.assertEqual(self.dump({'b': b'ab', 'ba': bytearray(b'ab'), 'mv': memoryview(b'ab')}), (
            'x\n'
            '  |-- b -> 61 62\n'
            '  |-- ba\n'
            '  |     |-- type -> bytearray\n'
            '  |     |-- value -> 61 62\n'
            '  |     |-- text -> ab\n'
            '  |-- mv\n'
            '        |-- type -> memoryview\n'
            '        |-- value -> 61 62\n'
            '        |-- text -> ab\n'
        ))

    def test_tuple_and_sets(self) -> None:
        """Tuples and sets become a branch of their type and items."""
        for value in ((1, 2), {1, 2}, frozenset({1, 2})):
            with self.subTest(value=value):
                self.assertEqual(self.dump({'v': value}), (
                    'x\n'
                    '  |-- v\n'
                    f'        |-- type -> {type(value).__name__}\n'
                    '        |-- value\n'
                    '              |--> 1\n'
                    '              |--> 2\n'
                ))

    def test_long_values_in_a_list(self) -> None:
        """A list item too long for one line, or a dict, starts on a line of its own."""
        self.assertEqual(self.dump({'l': ['y' * 45, b'z' * 20, {'a': 1}, 'short']}), (
            'x\n'
            '  |-- l\n'
            '        |--> --\n'
            '        |     |--> yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy\n'
            '        |          yyyyy\n'
            '        |--> --\n'
            '        |     |--> 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a\n'
            '        |          7a 7a 7a 7a\n'
            '        |--> --\n'
            '        |     |-- a -> 1\n'
            '        |--> short\n'
        ))

    def test_lists_in_a_list(self) -> None:
        """A non-empty list inside a list starts on a line of its own, as a dict does."""
        self.assertEqual(self.dump({'l': [[1, 2], 3]}), (
            'x\n'
            '  |-- l\n'
            '        |--> --\n'
            '        |     |--> 1\n'
            '        |     |--> 2\n'
            '        |--> 3\n'
        ))

    def test_last_item_of_a_list(self) -> None:
        """What a list's last item holds is indented under it, as under any other item (#173)."""
        text = self.dump({
            'd': [1, {'a': 1, 'b': 2}],
            'l': [1, [2, 3]],
            's': [1, 'word ' * 12 + '\n\nend'],
            'b': [1, b'z' * 20],
        })
        self.assertNotRegex(text, re.compile(r' $', re.M))
        self.assertEqual(text, (
            'x\n'
            '  |-- d\n'
            '  |     |--> 1\n'
            '  |     |--> --\n'
            '  |           |-- a -> 1\n'
            '  |           |-- b -> 2\n'
            '  |-- l\n'
            '  |     |--> 1\n'
            '  |     |--> --\n'
            '  |           |--> 2\n'
            '  |           |--> 3\n'
            '  |-- s\n'
            '  |     |--> 1\n'
            '  |     |--> --\n'
            f'  |           |--> {" ".join(["word"] * 8)}\n'
            f'  |                {" ".join(["word"] * 4)}\n'
            '  |\n'
            '  |                end\n'
            '  |-- b\n'
            '        |--> 1\n'
            '        |--> --\n'
            '              |--> 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a 7a\n'
            '                   7a 7a 7a 7a\n'
        ))

    def test_last_items_nested(self) -> None:
        """Each level of last items indents once more, and the branches above it carry on (#173)."""
        text = self.dump({
            'k': [[1, {'a': 1}], 2],
            'm': [1, [2, [3, {'a': 4, 'b': [5, 'word ' * 12]}]]],
        })
        self.assertNotRegex(text, re.compile(r' $', re.M))
        self.assertEqual(text, (
            'x\n'
            '  |-- k\n'
            '  |     |--> --\n'
            '  |     |     |--> 1\n'
            '  |     |     |--> --\n'
            '  |     |           |-- a -> 1\n'
            '  |     |--> 2\n'
            '  |-- m\n'
            '        |--> 1\n'
            '        |--> --\n'
            '              |--> 2\n'
            '              |--> --\n'
            '                    |--> 3\n'
            '                    |--> --\n'
            '                          |-- a -> 4\n'
            '                          |-- b\n'
            '                                |--> 5\n'
            '                                |--> --\n'
            f'                                      |--> {" ".join(["word"] * 8)}\n'
            f'                                           {" ".join(["word"] * 4)}\n'
        ))

    def test_long_whitespace_string(self) -> None:
        """A long string of spaces is a whitespace-only line, so one empty row, rather than failing (#141, #346)."""
        self.assertEqual(self.dump({'s': ' ' * 50}), 'x\n  |-- s\n        |-->\n')

    def test_newlines_and_whitespace_kept(self) -> None:
        """Each line of a string starts a row, keeping the whitespace inside it (#141)."""
        value = {'s': 'line one\nline two ' + 'x' * 40, 't': 'a\tb\n\nc', 'l': ['d\ne', 'f']}
        self.assertEqual(self.dump(value), (
            'x\n'
            '  |-- s\n'
            '  |     |--> line one\n'
            '  |          line two\n'
            f'  |          {"x" * 40}\n'
            '  |-- t\n'
            '  |     |--> a\tb\n'
            '  |\n'
            '  |          c\n'
            '  |-- l\n'
            '        |--> --\n'
            '        |     |--> d\n'
            '        |          e\n'
            '        |--> f\n'
        ))

    def test_trailing_whitespace_dropped(self) -> None:
        """No row of a string ends in whitespace, wrapped or not, a tab included (#346)."""
        self.assertEqual(self.dump({'s': 'p \nq\t', 'l': 'y' * 45 + '  \t', 'c': 'y' * 38 + ' ' * 5}), (
            'x\n'
            '  |-- s\n'
            '  |     |--> p\n'
            '  |          q\n'
            '  |-- l\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          yyyyy\n'
            '  |-- c\n'
            f'        |--> {"y" * 38}\n'
        ))

    def test_no_row_ends_in_whitespace(self) -> None:
        """#346's input: no row ends in whitespace, a CRLF line's CR included, and a whitespace-only line is empty."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'s': 'p \nq\t', 'c': 'y' * 38 + ' ' * 5, 'w': 'x\r\ny', 'o': 'x\n   \ny',
                               'b': ' ' * 38 + 'abcdef'}, name='k')
        with open(path, encoding='utf-8', newline='') as file:  # keeps a CR, which read_text reads as a newline
            text = file.read().replace(os.linesep, '\n')
        self.assertEqual(text, (
            'k\n'
            '  |-- s\n'
            '  |     |--> p\n'
            '  |          q\n'
            '  |-- c\n'
            f'  |     |--> {"y" * 38}\n'
            '  |-- w\n'
            '  |     |--> x\n'
            '  |          y\n'
            '  |-- o\n'
            '  |     |--> x\n'
            '  |\n'
            '  |          y\n'
            '  |-- b\n'
            '        |--> abcdef\n'
        ))

    def test_whitespace_textwrap_leaves(self) -> None:
        """A row drops the whitespace textwrap leaves at its end, and a line of no-break spaces is empty (#346).

        Textwrap splits only at ASCII whitespace, so a no-break space can end a row, fill one alone or, at a line's
        end, move the wrap, and where textwrap drops one at a row's end it leaves the space before it. On Python
        3.11 and 3.12 it keeps the whitespace that fills a row before a word longer than the row.
        """
        self.assertEqual(self.dump({'r': 'x' * 39 + ' ' + 'y' * 41, 'l': ' ' * 40 + 'y' * 41,
                                    'n': 'y' * 41 + ' abc\xa0', 'b': 'y' * 40 + ' abc \xa0',
                                    'a': 'x' * 40 + ' ' + '\xa0' * 5 + ' ' + 'y' * 40, 'e': 'a' * 35 + ' bbbb\xa0',
                                    'o': '\xa0' * 5 + '\n' + 'y' * 40}), (
            'x\n'
            '  |-- r\n'
            f'  |     |--> {"x" * 39}\n'
            f'  |          {"y" * 40}\n'
            '  |          y\n'
            '  |-- l\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          y\n'
            '  |-- n\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          y abc\n'
            '  |-- b\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          abc\n'
            '  |-- a\n'
            f'  |     |--> {"x" * 40}\n'
            f'  |          {"y" * 40}\n'
            '  |-- e\n'
            f'  |     |--> {"a" * 35} bbbb\n'
            '  |-- o\n'
            '        |-->\n'
            f'             {"y" * 40}\n'
        ))

    def test_leading_whitespace_kept(self) -> None:
        """A line keeps its leading whitespace, save what would fill a row alone (#343, #346)."""
        self.assertEqual(self.dump({'f': ' ' * 4 + 'x' * 50, 'p': ' ' * 45 + 'abc', 'b': ' ' * 38 + 'abcdef',
                                    'n': 'a\n  b'}), (
            'x\n'
            '  |-- f\n'
            f'  |     |-->     {"x" * 36}\n'
            f'  |          {"x" * 14}\n'
            '  |-- p\n'
            '  |     |-->      abc\n'
            '  |-- b\n'
            '  |     |--> abcdef\n'
            '  |-- n\n'
            '        |--> a\n'
            '               b\n'
        ))

    def test_wrapped_prose(self) -> None:
        """A long string wraps between words, and no row ends in a space, its own last one included (#163, #346)."""
        text = self.dump({'k': 'word ' * 20, 'm': 'x' * 30 + ' ' + 'y' * 30})
        self.assertNotRegex(text, re.compile(r' $', re.M))
        self.assertEqual(text, (
            'x\n'
            '  |-- k\n'
            f'  |     |--> {" ".join(["word"] * 8)}\n'
            f'  |          {" ".join(["word"] * 8)}\n'
            f'  |          {" ".join(["word"] * 4)}\n'
            '  |-- m\n'
            f'        |--> {"x" * 30}\n'
            f'             {"y" * 30}\n'
        ))

    def test_rows_end_after_a_hyphen(self) -> None:
        """A row can end after a hyphen in a word, where textwrap breaks it, so a word longer than a row can be cut
        short of the width."""
        self.assertEqual(self.dump({'w': 'ab-cde', 'l': 'a-bcde'}, width=4), (
            'x\n'
            '  |-- w\n'
            '  |     |--> ab-\n'
            '  |          cde\n'
            '  |-- l\n'
            '        |--> a-\n'
            '             bcde\n'
        ))

    def test_strings_wrap_past_40_characters(self) -> None:
        """A string of 40 characters stays on its key's or item's line, and one of 41 wraps onto rows below it."""
        self.assertEqual(self.dump({'40': 'y' * 40, '41': 'y' * 41, 'l': ['y' * 40, 'y' * 41]}), (
            'x\n'
            f'  |-- 40 -> {"y" * 40}\n'
            '  |-- 41\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          y\n'
            '  |-- l\n'
            f'        |--> {"y" * 40}\n'
            '        |--> --\n'
            f'              |--> {"y" * 40}\n'
            '                   y\n'
        ))

    def test_bytes_wrap_past_16(self) -> None:
        """16 bytes, 32 hex digits, stay on their key's or item's line, and 17 wrap onto rows below it."""
        self.assertEqual(self.dump({'16': b'z' * 16, '17': b'z' * 17, 'l': [b'z' * 16, b'z' * 17]}), (
            'x\n'
            f'  |-- 16 -> {" ".join(["7a"] * 16)}\n'
            '  |-- 17\n'
            f'  |     |--> {" ".join(["7a"] * 16)}\n'
            '  |          7a\n'
            '  |-- l\n'
            f'        |--> {" ".join(["7a"] * 16)}\n'
            '        |--> --\n'
            f'              |--> {" ".join(["7a"] * 16)}\n'
            '                   7a\n'
        ))

    def test_width_sets_the_rows(self) -> None:
        """A string of ``width`` characters stays on its key's or item's line, one longer wraps at that width, and
        bytes keep 16 to a row (#355)."""
        self.assertEqual(self.dump({'fit': 'y' * 10, 'over': 'y' * 11, 'p': 'word ' * 4, 'l': ['y' * 10, 'y' * 11],
                                    'b': b'z' * 17}, width=10), (
            'x\n'
            f'  |-- fit -> {"y" * 10}\n'
            '  |-- over\n'
            f'  |     |--> {"y" * 10}\n'
            '  |          y\n'
            '  |-- p\n'
            '  |     |--> word word\n'
            '  |          word word\n'
            '  |-- l\n'
            f'  |     |--> {"y" * 10}\n'
            '  |     |--> --\n'
            f'  |           |--> {"y" * 10}\n'
            '  |                y\n'
            '  |-- b\n'
            f'        |--> {" ".join(["7a"] * 16)}\n'
            '             7a\n'
        ))
        self.assertEqual(self.dump({'fit': 'y' * 72, 'over': 'y' * 73, 'p': 'word ' * 20, 'b': b'z' * 17}, width=72), (
            'x\n'
            f'  |-- fit -> {"y" * 72}\n'
            '  |-- over\n'
            f'  |     |--> {"y" * 72}\n'
            '  |          y\n'
            '  |-- p\n'
            f'  |     |--> {" ".join(["word"] * 14)}\n'
            f'  |          {" ".join(["word"] * 6)}\n'
            '  |-- b\n'
            f'        |--> {" ".join(["7a"] * 16)}\n'
            '             7a\n'
        ))
        self.assertTrue(dictdumper.Tree.check_newline('y' * 11, width=10))
        self.assertFalse(dictdumper.Tree.check_newline('y' * 10, width=10))
        self.assertFalse(dictdumper.Tree.check_newline(b'z' * 16, width=1))

    def test_cut_keeps_marks_sequences_and_pairs_whole(self) -> None:
        """#355's input: a word longer than a row is cut at the start of the cluster the cut would split.

        A combining mark stays with its base, a flag's regional indicators stay paired, and a zero-width-joiner
        sequence stays whole, so a row can hold fewer than 40 characters.
        """
        acute, flag = 'e\u0301', '\U0001F1FA\U0001F1F8'
        family = '\U0001F468\u200d\U0001F469\u200d\U0001F467'
        self.assertEqual(self.dump({'m': 'a' + acute * 30, 'f': 'x' + flag * 30, 'j': 'x' * 38 + family + 'y'}), (
            'x\n'
            '  |-- m\n'
            f'  |     |--> a{acute * 19}\n'
            f'  |          {acute * 11}\n'
            '  |-- f\n'
            f'  |     |--> x{flag * 19}\n'
            f'  |          {flag * 11}\n'
            '  |-- j\n'
            f'        |--> {"x" * 38}\n'
            f'             {family}y\n'
        ))

    def test_cluster_extenders(self) -> None:
        """A variation selector, an emoji modifier and a tag sequence stay with their base, regional indicators pair
        from the start of their run, and a cluster longer than a row stays whole on a row of its own (#355)."""
        heart, thumb = '\u2764\ufe0f', '\U0001F44D\U0001F3FD'
        england = '\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F'
        run, marks = '\U0001F1FA' + '\U0001F1FA\U0001F1F8' * 20, 'e' + '\u0301' * 45
        self.assertEqual(self.dump({'v': 'x' * 39 + heart + 'y', 'e': 'x' * 39 + thumb + 'y',
                                    't': 'x' * 37 + england + 'y', 'r': run, 'l': marks, 'w': 'abc ' + marks}), (
            'x\n'
            '  |-- v\n'
            f'  |     |--> {"x" * 39}\n'
            f'  |          {heart}y\n'
            '  |-- e\n'
            f'  |     |--> {"x" * 39}\n'
            f'  |          {thumb}y\n'
            '  |-- t\n'
            f'  |     |--> {"x" * 37}\n'
            f'  |          {england}y\n'
            '  |-- r\n'
            f'  |     |--> {run[:40]}\n'
            f'  |          {run[40:]}\n'
            '  |-- l\n'
            f'  |     |--> {marks}\n'
            '  |-- w\n'
            '        |--> abc\n'
            f'             {marks}\n'
        ))

    def test_cut_keeps_each_kind_of_extender_whole(self) -> None:
        """A cut keeps with its base a spacing and an enclosing mark, as it does a nonspacing one, the lightest and
        darkest emoji modifiers, the first and last tag characters, and the first and last regional indicators on
        either side of a pair (#355)."""
        for case, cluster in {'Mc': '\u0915\u093f', 'Me': '1\u20e3', 'U+1F3FB': '\U0001F44D\U0001F3FB',
                              'U+1F3FF': '\U0001F44D\U0001F3FF', 'U+E0020': '\U0001F3F4\U000E0020\U000E007F',
                              'U+E007F': '\U0001F3F4\U000E007F', 'AU': '\U0001F1E6\U0001F1FA',
                              'NZ': '\U0001F1F3\U0001F1FF', 'ZA': '\U0001F1FF\U0001F1E6'}.items():
            with self.subTest(case=case):
                self.assertEqual(self.dump({'k': 'x' * 39 + cluster + 'y'}), (
                    'x\n'
                    '  |-- k\n'
                    f'        |--> {"x" * 39}\n'
                    f'             {cluster}y\n'
                ))

    def test_cut_between_clusters_at_any_width(self) -> None:
        """At a small width as at 40, a cut moves back to the start of a cluster, and a cluster longer than a row
        stays whole (#355)."""
        acute, accents, flag = 'e\u0301', 'e\u0301\u0301', '\U0001F1FA\U0001F1F8'
        value = {'k': f'a{acute}{accents}b{flag}c'}
        self.assertEqual(self.dump(value, width=5), (
            'x\n'
            '  |-- k\n'
            f'        |--> a{acute}\n'
            f'             {accents}b\n'
            f'             {flag}c\n'
        ))
        self.assertEqual(self.dump(value, width=1), (
            'x\n'
            '  |-- k\n'
            '        |--> a\n'
            f'             {acute}\n'
            f'             {accents}\n'
            '             b\n'
            f'             {flag}\n'
            '             c\n'
        ))

    def test_lone_surrogates_escaped(self) -> None:
        """A lone surrogate, which UTF-8 cannot encode, is its ``\\uXXXX`` escape as a value, a key or a name (#251)."""
        class Text(str):
            pass

        path = os.path.join(self.tmpdir, 'out.txt')
        for char in ('\ud800', '\udbff', '\udc00', '\udfff'):
            escape = f'\\u{ord(char):04x}'
            for kind in (str, Text):
                with self.subTest(escape=escape, kind=kind.__name__):
                    dictdumper.Tree(path)({kind(f'k{char}'): kind(f'a{char}b'), 'o': {'l': [{kind(char): 1}]}},
                                          name=kind(f'n{char}'))
                    self.assertEqual(read_text(path), (
                        f'n{escape}\n'
                        f'  |-- k{escape} -> a{escape}b\n'
                        '  |-- o\n'
                        '        |-- l\n'
                        '              |--> --\n'
                        f'                    |-- {escape} -> 1\n'
                    ))

    def test_lone_surrogate_in_a_long_string(self) -> None:
        """A long string is cut into rows by its characters before it is spelt, so no escape is cut (#251)."""
        self.assertEqual(self.dump({'s': 'x' * 38 + '\ud800' + 'y' * 10, 't': 'a\udc80\nb'}), (
            'x\n'
            '  |-- s\n'
            f'  |     |--> {"x" * 38}\\ud800y\n'
            f'  |          {"y" * 9}\n'
            '  |-- t\n'
            '        |--> a\\udc80\n'
            '             b\n'
        ))

    def test_non_bmp_kept_and_controls_escaped(self) -> None:
        """A non-BMP character is written as itself, a control as its escape, and two surrogates as two escapes (#251,
        #354)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'\U0001F600': '\x00\x1b\x7f\x85\U0001F600\ud83d\ude00'}, name='\U0001F600')
        self.assertEqual(read_text(path),
                         '\U0001F600\n  |-- \U0001F600 -> \\u0000\\u001b\\u007f\\u0085\U0001F600\\ud83d\\ude00\n')

    def test_line_breaks_and_controls_escaped(self) -> None:
        """Each character ``str.splitlines()`` breaks at, each other C0 control but tab, DEL, each C1 control and each
        bidi control is spelt as JSON spells it, in a block name, a key at any depth and a value, short or long (#354,
        #362).

        A value's line feed starts a row instead (#141), so the values leave it out, and a tab stays as it is.
        """
        path = os.path.join(self.tmpdir, 'out.txt')
        for char in ESCAPED:
            escape = json.dumps(char)[1:-1]
            value = {f'k{char}': {f'i{char}': 1}} if char == '\n' else {f'k{char}': f'v{char}w', 'o': {f'i{char}': [
                f'v{char}w ' + 'y' * 40]}}
            with self.subTest(escape=escape):
                dictdumper.Tree(path)(value, name=f'n{char}')
                self.assertEqual(read_raw(path), (
                    f'n{escape}\n'
                    f'  |-- k{escape}\n'
                    f'        |-- i{escape} -> 1\n'
                ) if char == '\n' else (
                    f'n{escape}\n'
                    f'  |-- k{escape} -> v{escape}w\n'
                    '  |-- o\n'
                    f'        |-- i{escape}\n'
                    '              |--> --\n'
                    f'                    |--> v{escape}w\n'
                    f'                         {"y" * 40}\n'
                ))
        dictdumper.Tree(path)({'k\tx': 'a\tb'}, name='n\tm')
        self.assertEqual(read_raw(path), 'n\tm\n  |-- k\tx -> a\tb\n')

    def test_rows_of_the_tree(self) -> None:
        """#354's input: a key, a block name or a value breaks no row, and no escape sequence reaches the file."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dumper = dictdumper.Tree(path)
        dumper({'a\nb': 1, 'c': 2}, name='blk')
        dumper({'c': 2}, name='first\nsecond')
        dumper({'k': 'abc\rXY', 'z': 1}, name='blk')
        dumper({'k': '\x1b[31mred\x1b[0m'}, name='blk')
        dumper({''.join(ESCAPED): ''.join(ESCAPED) * 2, 'l': [''.join(ESCAPED)]}, name=''.join(ESCAPED))
        text = read_raw(path)
        self.assertEqual(text.split('\n\n')[:4], [
            'blk\n  |-- a\\nb -> 1\n  |-- c -> 2',
            'first\\nsecond\n  |-- c -> 2',
            'blk\n  |-- k -> abc\\rXY\n  |-- z -> 1',
            'blk\n  |-- k -> \\u001b[31mred\\u001b[0m',
        ])
        self.assertEqual(text.splitlines(), text.split('\n')[:-1])
        self.assertEqual(set(text) & set(ESCAPED), {'\n'})

    def test_rows_keep_their_order(self) -> None:
        """#362's input: a bidi control is escaped, so it reorders no row, and a zero-width character is written as it
        is, so two keys it tells apart look alike."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'\u202eab': 'cd', 'admin\u200b': 1, 'admin': 2}, name='blk')
        self.assertEqual(read_raw(path), 'blk\n  |-- \\u202eab -> cd\n  |-- admin\u200b -> 1\n  |-- admin -> 2\n')

    def test_zero_width_characters_selectors_and_tags_kept(self) -> None:
        """A zero-width character, the zero-width joiner, a variation selector and a tag character are written as they
        are in a block name, a key at any depth and a value, short or long (#355, #362)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for char in ('\u200b', '\u2060', '\ufeff', '\u200d', '\ufe0f', '\U000E0041'):
            with self.subTest(char=f'U+{ord(char):04X}'):
                dictdumper.Tree(path)({f'k{char}': f'v{char}w', 'o': {f'i{char}': [f'v{char}w ' + 'y' * 40]}},
                                      name=f'n{char}')
                self.assertEqual(read_raw(path), (
                    f'n{char}\n'
                    f'  |-- k{char} -> v{char}w\n'
                    '  |-- o\n'
                    f'        |-- i{char}\n'
                    '              |--> --\n'
                    f'                    |--> v{char}w\n'
                    f'                         {"y" * 40}\n'
                ))

    def test_backslash_not_escaped(self) -> None:
        """A backslash is written as itself in a block name, a key at any depth and a value, short or long, so a key
        holding a line feed and one holding a backslash and an ``n`` are written alike (#354, #356)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'k\\x': 'v\\w', 'o': {'i\\j': ['v\\w ' + 'y' * 40]}}, name='n\\m')
        self.assertEqual(read_raw(path), (
            'n\\m\n'
            '  |-- k\\x -> v\\w\n'
            '  |-- o\n'
            '        |-- i\\j\n'
            '              |--> --\n'
            '                    |--> v\\w\n'
            f'                         {"y" * 40}\n'
        ))
        dictdumper.Tree(path)({'a\nb': 1, 'a\\nb': 2}, name='alike')
        self.assertEqual(read_raw(path), 'alike\n  |-- a\\nb -> 1\n  |-- a\\nb -> 2\n')

    def test_values_written_alike(self) -> None:
        """Each case Tree's docstring and the formats page list as written alike writes the same file, but a zero-width
        character, which the file holds and a viewer shows as nothing, as ``test_rows_keep_their_order`` and
        ``test_zero_width_characters_selectors_and_tags_kept`` pin (#346, #356)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        self.assertEqual(self.dump({'a -> b': 'c'}), 'x\n  |-- a -> b -> c\n')
        for case, width, blocks in (
                ('NIL', 40, [{'v': None}, {'v': ''}, {'v': b''}, {'v': []}, {'v': {}}]),
                ('a number', 40, [{'v': 1.5}, {'v': '1.5'}]),
                ('a bool', 40, [{'v': True}, {'v': 'True'}]),
                ('a date', 40, [{'v': datetime.date(2020, 1, 31)}, {'v': '2020-01-31'}]),
                ('a record', 40, [{'v': (1, 2)}, {'v': {'type': 'tuple', 'value': [1, 2]}}]),
                ("' -> '", 40, [{'a -> b': 'c'}, {'a': 'b -> c'}]),
                ('an escape', 40, [{'a\nb': 1}, {'a\\nb': 1}]),
                ('a row break', 2, [{'v': 'ab\ncd'}, {'v': 'ab cd'}, {'v': 'abcd'}]),
                ('a hyphen', 4, [{'v': 'ab-\ncde'}, {'v': 'ab-cde'}]),
                ('a CRLF', 40, [{'v': 'a\r\nb'}, {'v': 'a\nb'}]),
                ('a whitespace-only line', 40, [{'v': 'a\n \nb'}, {'v': 'a\n\nb'}]),
                ('one row', 2, [{'v': 'ab '}, {'v': ['ab']}])):
            with self.subTest(case=case):
                texts = []
                for block in blocks:
                    dictdumper.Tree(path, width=width)(block, name='x')
                    texts.append(read_raw(path))
                self.assertEqual(texts, texts[:1] * len(blocks))

    def test_rows_drop_the_line_breaks_they_end_in(self) -> None:
        """A row of a string on rows of its own drops the whitespace it ends in, the characters Tree escapes that
        ``str.rstrip`` counts as whitespace among them, at the string's end or where a long word is cut, and a string
        on its key's row is written whole, with them escaped (#346, #354)."""
        stripped = [char for char in ESCAPED if char.isspace() and char != '\n']
        self.assertEqual(''.join(stripped), '\x0b\x0c\r\x1c\x1d\x1e\x1f\x85\u2028\u2029')
        self.assertEqual(self.dump({'s': 'a' * 41 + ' ', 'l': 'a \nb', 'c': 'a\r\nb', 'w': 'a '}), (
            'x\n'
            '  |-- s\n'
            f'  |     |--> {"a" * 40}\n'
            '  |          a\n'
            '  |-- l\n'
            '  |     |--> a\n'
            '  |          b\n'
            '  |-- c\n'
            '  |     |--> a\n'
            '  |          b\n'
            '  |-- w -> a \n'
        ))
        for char in stripped:
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(self.dump({'r': 'a' * 41 + char, 'c': 'a' * 39 + char + 'b' * 10, 'k': 'a' + char}), (
                    'x\n'
                    '  |-- r\n'
                    f'  |     |--> {"a" * 40}\n'
                    '  |          a\n'
                    '  |-- c\n'
                    f'  |     |--> {"a" * 39}\n'
                    f'  |          {"b" * 10}\n'
                    f'  |-- k -> a{json.dumps(char)[1:-1]}\n'
                ))

    def test_row_width_counts_before_escaping(self) -> None:
        """A row's width counts characters before they are escaped, so a row holding an escape can be written wider
        than the width (#354)."""
        self.assertEqual(self.dump({'k': 'a\x00' + 'b' * 41}), (
            'x\n'
            '  |-- k\n'
            f'        |--> a\\u0000{"b" * 38}\n'
            '             bbb\n'
        ))

    def test_nan_and_infinity(self) -> None:
        self.assertEqual(self.dump({'nan': float('nan'), 'inf': float('inf'), 'ninf': float('-inf')}), (
            'x\n'
            '  |-- nan -> NaN\n'
            '  |-- inf -> Infinity\n'
            '  |-- ninf -> -Infinity\n'
        ))

    def test_complex_and_huge_numbers(self) -> None:
        """A complex is written as its text, NaN and infinity spelt as for a float (#140).

        An int is never converted to a float, so one too large for a float is
        written in full.
        """
        nan, inf = float('nan'), float('inf')
        self.assertEqual(self.dump({'c': 1 + 2j, 'z': complex(nan, -inf), 'i': 10 ** 400}), (
            'x\n'
            '  |-- c -> (1+2j)\n'
            '  |-- z -> (NaN-Infinityj)\n'
            f'  |-- i -> {10 ** 400}\n'
        ))

    def test_dates(self) -> None:
        """Dates and times are written as their ISO 8601 text."""
        for value in (datetime.date(2020, 1, 31),
                      datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
                      datetime.time(20, 15)):
            with self.subTest(value=value):
                self.assertEqual(self.dump({'d': value}), f'x\n  |-- d -> {value.isoformat()}\n')

    def test_reprs(self) -> None:
        """A type Tree has no form for is its ``repr``, written as a string is (#151)."""
        for case, value in ATOMS.items():
            with self.subTest(case=case):
                self.assertEqual(self.dump({'v': value}), self.dump({'v': repr(value)}))
        self.assertEqual(self.dump({'d': decimal.Decimal('1.5'), 'e': ..., 'c': Color.RED, 'u': uuid.UUID(int=1)}), (
            'x\n'
            "  |-- d -> Decimal('1.5')\n"
            '  |-- e -> Ellipsis\n'
            '  |-- c -> <Color.RED: 1>\n'
            '  |-- u\n'
            "        |--> UUID('00000000-0000-0000-0000-\n"
            "             000000000001')\n"
        ))

    def test_records_of_items(self) -> None:
        """A deque, an array and a namespace are a branch of their record, as a tuple is (#151)."""
        value = {'q': collections.deque([1], maxlen=2), 'a': array.array('i', [1]), 'n': types.SimpleNamespace(k=None)}
        self.assertEqual(self.dump(value), (
            'x\n'
            '  |-- q\n'
            '  |     |-- type -> deque\n'
            '  |     |-- value\n'
            '  |     |     |--> 1\n'
            '  |     |-- maxlen -> 2\n'
            '  |-- a\n'
            '  |     |-- type -> array\n'
            '  |     |-- value\n'
            '  |     |     |--> 1\n'
            '  |     |-- typecode -> i\n'
            '  |-- n\n'
            '        |-- type -> SimpleNamespace\n'
            '        |-- value\n'
            '              |-- k -> NIL\n'
        ))

    def test_unsupported_types(self) -> None:
        """A type no entry takes raises, naming it."""
        for value in (object(), collections.ChainMap(), int):
            with self.subTest(type=type(value).__name__):
                with self.assertRaises(DumperError) as context:
                    self.dump({'v': value})
                self.assertIn(type(value).__name__, str(context.exception))


if __name__ == '__main__':
    unittest.main()
