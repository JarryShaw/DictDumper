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
import os
import re
import types
import unittest
import uuid

import dictdumper
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, OWN_TEXT_KEYS, TYPE_MIXIN_MEMBERS, Color, check_golden, make_tempdir,
                            read_text)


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


class TestTreeValues(unittest.TestCase):
    """How each supported type is written."""

    maxDiff = None

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, value: dict) -> str:
        """Dump ``value`` to a fresh file as block ``x`` and return the text."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)(value, name='x')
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

    def test_only_surrogates_escaped(self) -> None:
        """Control and non-BMP characters are written as themselves, and two surrogates as two escapes (#251)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'\U0001F600': '\x00\x1b\x7f\x85\U0001F600\ud83d\ude00'}, name='\U0001F600')
        self.assertEqual(read_text(path), '\U0001F600\n  |-- \U0001F600 -> \x00\x1b\x7f\x85\U0001F600\\ud83d\\ude00\n')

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
