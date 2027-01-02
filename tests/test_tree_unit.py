"""``Tree`` output, compared as text, and ``indent``, which holds a branch's indentation while Tree writes it.

Non-ASCII output, UTF-8 under any locale, is checked by
``tests.test_dumper_unit.TestEncoding``.

"""

from __future__ import annotations

import array
import collections
import datetime
import decimal
import enum
import fractions
import io
import itertools
import json
import os
import pickle
import re
import sys
import types
import unicodedata
import unittest
import uuid
from collections.abc import Iterator
from typing import SupportsIndex, TextIO
from unittest import mock

import dictdumper
from dictdumper.formats.tree import _continues, _Wrapper
from dictdumper.utilities.exceptions import DumperError
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.textwrap import TEMP_BRANCH, TEMP_SPACES, indent
from tests._support import (ATOMS, DICT_SHAPES, EXACT_STR, FROZENDICT, NO_EXACT_STR, NO_FROZENDICT, NO_SENTINEL,
                            OWN_TEXT_KEYS, READS_BUFFER, SENTINEL, TYPE_MIXIN_MEMBERS, Amount, Color, Self, StrEnum,
                            check_golden, dict_entry_replaced, make_tempdir, read_text, written_alike)

#: Characters ``str.isprintable()`` rejects, which Tree escapes but a line feed in a value the string or date writer
#: writes (#354, #362, #370), of each class: the C0 controls, DEL and the C1 controls, format characters, the bidi
#: controls among them, the space separators but U+0020, the line and paragraph separators, and private-use and
#: unassigned code points, each of one category in Unicode 14.0 and 17.0. ``test_every_non_printable_character_escaped``
#: tries every code point.
ESCAPED = [chr(code) for code in (
    *range(0x20), *range(0x7F, 0xA0), 0x00AD, 0x0600, 0x180E, 0x200B, 0x200D, 0x2060, 0xFEFF, 0xFFF9, 0x110BD, 0x1D173,
    0xE0001, 0xE0041, 0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x00A0, 0x1680, 0x2000,
    0x200A, 0x202F, 0x205F, 0x3000, 0x2028, 0x2029, 0xE000, 0xF8FF, 0xF0000, 0x10FFFD, 0x0378, 0xFDD0, 0xFDD1, 0xFFFE,
    0xFFFF, 0xE0080, 0x10FFFF)]

#: An escape ``repr`` writes that Tree does not: of a backslash or a quote, which Tree writes raw, and ``\\xXX``, which
#: Tree spells with ``ESCAPE_DCT``'s short escape where it has one, else ``\\u00XX``, as :func:`json.dumps` does.
REPR_ONLY = re.compile(r"\\(?:[\\']|x[0-9a-f]{2})")


def written(text: str) -> str:
    """``text`` as Tree writes it, from its ``repr``, which escapes each character ``str.isprintable()`` rejects and
    spells one past U+FFFF ``\\U`` and eight hex digits, as Tree does (#370)."""
    def escape(match: re.Match[str]) -> str:
        return match[0][1] if len(match[0]) == 2 else json.dumps(chr(int(match[0][2:], 16)))[1:-1]

    return REPR_ONLY.sub(escape, repr(text)[1:-1])


def read_raw(path: str) -> str:
    """Read ``path`` as text, keeping a carriage return, which :func:`read_text` reads as a newline."""
    with open(path, encoding='utf-8', newline='') as file:
        return file.read()


#: What the ``isoformat()`` of ``dated``'s subclasses returns, each holding a character a string's writer escapes, or a
#: line feed, or nothing (#444).
DATE_TEXTS = {
    'quote': 'at "noon"',
    'backslash': 'a\\nb',
    'line_feed': 'line1\nline2',
    'long_line': 'line1\n' + 'z' * 45,
    'carriage_return': 'line1\rline2',
    'escape': '\x1b[31mred',
    'c1_control': 'a\x85b',
    'bidi_control': 'a\u202eb',
    'tab': 'a\tb',
    'all': 'at "noon"\\\n\r\x1b[31m\x85\u202e\t',
    'empty': '',
}


def dated(text: str) -> tuple[datetime.date, datetime.datetime, datetime.time]:
    """A date, a datetime and a time, each of a subclass whose ``isoformat()`` and ``str()`` return ``text`` (#444).

    CPython's date and time spell ``str()`` by the instance's ``isoformat()``, but the pure-Python ``datetime``
    PyPy runs binds ``date.__str__`` and ``time.__str__`` to the base one, so ``Day`` and ``Clock`` bind their
    own; a datetime's ``str()`` calls ``isoformat()`` on both.
    """
    class Day(datetime.date):
        def isoformat(self) -> str:
            return text

        __str__ = isoformat

    class Stamp(datetime.datetime):
        def isoformat(self, sep: str = 'T', timespec: str = 'auto') -> str:
            return text

    class Clock(datetime.time):
        def isoformat(self, timespec: str = 'auto') -> str:
            return text

        __str__ = isoformat

    return Day(2020, 1, 31), Stamp(2020, 1, 31, 20, 15, 10), Clock(20, 15)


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
                             (-1, ValueError), (enum.IntEnum('Width', {'ZERO': 0}).ZERO, ValueError)):
            with self.subTest(width=width):
                wanted = 'takes its width as an int' if error is TypeError else 'takes a width of at least 1'
                with self.assertRaisesRegex(error, f'^Tree {wanted}, not {re.escape(repr(width))}$'):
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

        members = (Text.B, StrEnum('Name', {'B': 'b'}).B, Number.A, enum.IntEnum('Code', {'A': 1}).A,
                   Flags.A | Flags.B, Real.A, Real.NAN, Pair.A)
        for member in members:
            with self.subTest(member=repr(member)):
                self.assertEqual(self.dump({'v': member}), self.dump({'v': member.value}))
        self.assertEqual(self.dump({'m': Text.B}), 'x\n  |-- m -> b\n')

    def test_enum_mixin_keys_and_names(self) -> None:
        """A mixin member as a key at any depth or a block name is written as its value, and a bool key is spelt
        ``True`` or ``False`` (#242)."""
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

    @unittest.skipIf(not EXACT_STR, NO_EXACT_STR)
    def test_str_subclass_values_by_their_characters(self) -> None:
        """A ``str`` subclass value is written by its characters, whatever methods it overrides: its own ``len()``,
        ``in`` and ``split()`` decide neither where it goes nor what its rows hold (#474)."""
        class Empty(str):
            def __len__(self) -> int:
                return 0

        class Long(str):
            def __len__(self) -> int:
                return 100

        class Lined(str):
            def __contains__(self, key: object) -> bool:
                return True

        class Split(str):
            def split(self, sep: str | None = None, maxsplit: SupportsIndex = -1) -> list[str]:
                return ['other']

        for value in (Empty('abc'), Long('abc'), Lined('abc'), Split('word ' * 12), Split('ab\ncd')):
            text = str.__str__(value)
            with self.subTest(type=type(value).__name__, text=text):
                self.assertEqual(self.dump({'v': value, 'items': [value]}), self.dump({'v': text, 'items': [text]}))
        self.assertFalse(dictdumper.Tree.check_newline(Long('abc')))
        self.assertFalse(dictdumper.Tree.check_newline(Lined('abc')))

    def test_long_str_mixin_member_by_its_characters(self) -> None:
        """A str-mixin enum member past the width goes on rows of its own by its characters, not its own ``str()``, so
        its key's row ends at the key (#474)."""
        class Long(str, enum.Enum):
            TEXT = 'x' * 50

        self.assertEqual(self.dump({'k': Long.TEXT}), self.dump({'k': 'x' * 50}))
        self.assertTrue(dictdumper.Tree.check_newline(Long.TEXT))

    def test_number_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the number writer is written by its ``str()``, whatever its ``__format__``
        gives (#523)."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return 'formatted'

        class Decimals(dictdumper.Tree):
            __type__ = {decimal.Decimal: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Decimals(path)({'d': decimal.Decimal('1.5'), 'f': Formatted('2.5')}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 1.5\n  |-- f -> 2.5\n')

    def test_string_writer_takes_other_types(self) -> None:
        """A value of a type a subclass registers to the string writer is written as ``spell()`` spells it, on its key's
        row and in a list, whatever its ``__format__`` gives: a ``Decimal`` here by its ``str()``, and a member of an
        enum mixing ``Decimal`` in by ``Decimal``'s ``__str__`` (#474, #523)."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return 'formatted'

        class Decimals(dictdumper.Tree):
            __type__ = {decimal.Decimal: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Decimals(path)({'d': decimal.Decimal('1.5'), 'f': Formatted('2.5'), 'm': Amount.A,
                        'l': [Formatted('3.5'), Amount.A]}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 1.5\n  |-- f -> 2.5\n  |-- m -> 1.50\n  |-- l\n'
                                          '        |--> 3.5\n        |--> 1.50\n')

    def test_string_writer_takes_other_types_as_a_str(self) -> None:
        """A value of a type a subclass registers to the string writer is written as a ``str`` of its text, on a key's
        row and in a list: a line feed starts a row, the width cuts it and an empty one is ``NIL``, whatever its own
        ``len()``, truth and ``__format__`` (#479, #523)."""
        class Note:
            def __init__(self, text: str) -> None:
                self.text = text

            def __str__(self) -> str:
                return self.text

            def __format__(self, spec: str) -> str:
                return 'FORMATTED'

        class Empty(Note):
            def __len__(self) -> int:
                return 0

        class Notes(dictdumper.Tree):
            __type__ = {Note: '_append_string', decimal.Decimal: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.txt')
        for value in (Note('ab\ncd'), Note('x' * 50), Note(''), Empty('ab'), decimal.Decimal('0')):
            text = str(value)
            for width in (40, 10):
                with self.subTest(type=type(value).__name__, text=text, width=width):
                    Notes(path, width=width)({'k': value, 'items': [value]}, name='x')
                    self.assertEqual(read_text(path), self.dump({'k': text, 'items': [text]}, width=width))

    def test_key_str_by_its_characters(self) -> None:
        """A key and a block name whose ``str()`` is a ``str`` subclass are written by its characters, whatever
        methods it overrides, its own iteration and ``isprintable()`` included (#477)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

            def isprintable(self) -> bool:
                return False

        class Key:
            def __str__(self) -> str:
                return Iterating('key')

        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({Key(): 'v'}, name=Key())
        self.assertEqual(read_text(path), 'key\n  |-- key -> v\n')

    def test_mixin_str_by_its_characters(self) -> None:
        """A key and a block name that are a member of an enum mixing in a type whose ``__str__`` returns a ``str``
        subclass are written by its characters, whatever methods it overrides, and spelt as a plain ``str`` (#477)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

            def isprintable(self) -> bool:
                return False

        class Data:
            text: str

            def __new__(cls, text: str) -> Self:
                data = object.__new__(cls)
                data.text = text
                return data

            def __str__(self) -> str:
                return Iterating(self.text)

        class Mixed(Data, enum.Enum):
            KEY = 'key'

        self.assertIs(type(spell(Mixed.KEY)), str)
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({Mixed.KEY: 'v'}, name=Mixed.KEY)
        self.assertEqual(read_text(path), 'key\n  |-- key -> v\n')

    def test_mixin_str_by_its_characters_not_its_str(self) -> None:
        """A key and a block name that are a member of an enum mixing in a type whose ``__str__`` returns a ``str``
        subclass with a ``str()`` of other text are written by its characters, and spelt as a plain ``str`` (#486)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Data:
            text: str

            def __new__(cls, text: str) -> Self:
                data = object.__new__(cls)
                data.text = text
                return data

            def __str__(self) -> str:
                return Renamed(self.text)

        class Mixed(Data, enum.Enum):
            KEY = 'key'

        self.assertIs(type(spell(Mixed.KEY)), str)
        self.assertEqual(spell(Mixed.KEY), 'key')
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({Mixed.KEY: 'v'}, name=Mixed.KEY)
        self.assertEqual(read_text(path), 'key\n  |-- key -> v\n')

    def test_date_isoformat_by_its_characters(self) -> None:
        """A date whose ``isoformat()`` is a ``str`` subclass is written by its characters, whatever methods it
        overrides: its own ``len()`` and ``in`` decide neither where it goes nor what it holds, so one past the width
        stays whole on its key's row (#444, #477)."""
        class Measuring(str):
            def __len__(self) -> int:
                return 999

            def __contains__(self, key: object) -> bool:
                return True

        class Day(datetime.date):
            def isoformat(self) -> str:
                return Measuring('2020-01-02')

        class Stamp(datetime.date):
            def isoformat(self) -> str:
                return Measuring('2020-01-02' * 5)

        self.assertEqual(self.dump({'d': Day(2020, 1, 2)}), 'x\n  |-- d -> 2020-01-02\n')
        self.assertFalse(dictdumper.Tree.check_newline(Day(2020, 1, 2)))
        self.assertEqual(self.dump({'d': Stamp(2020, 1, 2)}), f'x\n  |-- d -> {"2020-01-02" * 5}\n')

    def test_date_isoformat_by_its_characters_not_its_str(self) -> None:
        """A date whose ``isoformat()`` is a ``str`` subclass with a ``str()`` of other text is written by its
        characters on its key's row and in a list, and one whose ``str()`` holds a line feed its characters do not
        stays there, as ``check_newline`` tells (#486)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Broken(str):
            def __str__(self) -> str:
                return 'a\nb'

        class Day(datetime.date):
            def isoformat(self) -> str:
                return Renamed('2020-01-02')

        class Split(datetime.date):
            def isoformat(self) -> str:
                return Broken('2020-01-02')

        for kind in (Day, Split):
            with self.subTest(type=kind.__name__):
                self.assertFalse(dictdumper.Tree.check_newline(kind(2020, 1, 2)))
                self.assertEqual(self.dump({'d': kind(2020, 1, 2), 'items': [kind(2020, 1, 2)]}),
                                 'x\n  |-- d -> 2020-01-02\n  |-- items\n        |--> 2020-01-02\n')

    def test_date_isoformat_not_a_str_by_its_str(self) -> None:
        """A date or a time whose ``isoformat()`` is no ``str``, such as an ``int`` or ``bytes``, is written by its
        ``str()``, whatever its ``__format__`` gives, on its key's row and in a list, and ``check_newline`` answers by
        that text, so one whose ``str()`` holds a line feed goes on rows of its own, as a ``str`` of that text does; a
        ``str`` subclass keeps its characters (#444, #477, #518)."""
        class Lined:
            def __str__(self) -> str:
                return '2020-12-31\nT'

        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Formatted:
            def __str__(self) -> str:
                return '2020-12-31'

            def __format__(self, spec: str) -> str:
                return 'FORMATTED'

        def made(result: object) -> tuple[datetime.date, datetime.time]:
            class Day(datetime.date):
                def isoformat(self) -> object:  # type: ignore[override]
                    return result

            class Clock(datetime.time):
                def isoformat(self, timespec: str = 'auto') -> object:  # type: ignore[override]
                    return result

            return Day(2020, 12, 31), Clock(20, 15)

        for result, text in ((20201231, '20201231'), (b'2020-12-31', "b'2020-12-31'"),
                             (Renamed('2020-12-31'), '2020-12-31'), (Formatted(), '2020-12-31')):
            for value in made(result):
                with self.subTest(result=result, type=type(value).__mro__[1].__name__):
                    self.assertFalse(dictdumper.Tree.check_newline(value))
                    self.assertEqual(self.dump({'d': value, 'items': [value]}),
                                     f'x\n  |-- d -> {text}\n  |-- items\n        |--> {text}\n')
        for value, like in zip(made(Lined()), dated('2020-12-31\nT')[::2]):
            with self.subTest(result='a str() holding a line feed', type=type(value).__mro__[1].__name__):
                self.assertTrue(dictdumper.Tree.check_newline(value))
                self.assertEqual(self.dump({'d': value, 'items': [value]}), self.dump({'d': like, 'items': [like]}))

    def test_registered_str_by_its_characters(self) -> None:
        """A value of a type a subclass registers to the string writer, whose ``str()`` is a ``str`` subclass, is
        written by its characters, whatever methods it overrides (#477)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

            def isprintable(self) -> bool:
                return False

        class Spelt(decimal.Decimal):
            def __str__(self) -> str:
                return Iterating('1.5')

        class Decimals(dictdumper.Tree):
            __type__ = {Spelt: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Decimals(path)({'d': Spelt('1.5')}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 1.5\n')

    def test_key_str_by_its_characters_not_its_str(self) -> None:
        """A key and a block name whose ``str()`` is a ``str`` subclass with a ``str()`` of other text are written by
        its characters (#477)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Key:
            def __str__(self) -> str:
                return Renamed('key')

        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({Key(): 'v'}, name=Key())
        self.assertEqual(read_text(path), 'key\n  |-- key -> v\n')

    def layouts(self, writer: str, cases: list[tuple[object, ...]]) -> None:
        """Each registered value, written by a subclass registering its type to ``writer``, against the value of the
        type that writer is named for, on a key's row, under an empty key, nested and in a list, at either width, and
        against the text a case pins after the two, if it pins one."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for value, like, *pinned in cases:
            registered = type('Registered', (dictdumper.Tree,), {'__type__': {type(value): writer}})
            for options in ({}, {'width': 10}):
                with self.subTest(value=value, **options):
                    registered(path, **options)({'k': value, '': value, 'n': {'k': value}, 'items': [value]}, name='x')
                    text = read_text(path)
                    self.assertEqual(text,
                                     self.dump({'k': like, '': like, 'n': {'k': like}, 'items': [like]}, **options))
                    for rows in pinned:
                        self.assertEqual(text, rows)

    #: A false value with items, as the array and branch writers write it.
    FALSE_ROWS = 'x\n  |-- k -> NIL\n  |--  -> NIL\n  |-- n\n  |     |-- k -> NIL\n  |-- items\n        |--> NIL\n'
    #: A true value with no items, as the array and branch writers write it.
    TRUE_ROWS = 'x\n  |-- k\n  |--\n  |-- n\n  |     |-- k\n  |-- items\n        |--> --\n'

    def test_registered_to_the_array_writer_laid_out_as_a_list(self) -> None:
        """A type a subclass registers to the array writer is laid out as a ``list`` is: below its key if it is true,
        its key's row ending at the key and a list opening it with ``|--> --``, else ``NIL`` on that row, by its truth
        and not its length, as a ``list`` subclass of the same truth is (#501)."""
        class Falsy(collections.UserList):
            def __bool__(self) -> bool:
                return False

        class Truthy(collections.UserList):
            def __bool__(self) -> bool:
                return True

        class FalsyList(list):
            def __bool__(self) -> bool:
                return False

        class TruthyList(list):
            def __bool__(self) -> bool:
                return True

        self.layouts('_append_array', [(collections.UserList([1, 2]), [1, 2]), ((1, 2), [1, 2]),
                                       (collections.deque([1, 2]), [1, 2]), (collections.UserList(), []),
                                       (Falsy([1, 2]), FalsyList([1, 2]), self.FALSE_ROWS),
                                       (Truthy(), TruthyList(), self.TRUE_ROWS)])

    def test_registered_to_the_branch_writer_laid_out_as_a_dict(self) -> None:
        """A type a subclass registers to the branch writer is laid out as a ``dict`` is: below its key if it is true,
        its key's row ending at the key and a list opening it with ``|--> --``, else ``NIL`` on that row, by its truth
        and not its length, as a ``dict`` subclass of the same truth is (#501)."""
        class Falsy(collections.UserDict):
            def __bool__(self) -> bool:
                return False

        class Truthy(collections.UserDict):
            def __bool__(self) -> bool:
                return True

        class FalsyDict(dict):
            def __bool__(self) -> bool:
                return False

        class TruthyDict(dict):
            def __bool__(self) -> bool:
                return True

        self.layouts('_append_branch', [(collections.UserDict(a=1), {'a': 1}),
                                        (collections.ChainMap({'a': 1}), {'a': 1}),
                                        (types.MappingProxyType({'a': 1}), {'a': 1}), (collections.UserDict(), {}),
                                        (Falsy(a=1), FalsyDict(a=1), self.FALSE_ROWS),
                                        (Truthy(), TruthyDict(), self.TRUE_ROWS)])

    def test_block_laid_out_as_its_branch_writer_reads_it(self) -> None:
        """A block's own value, which the branch writer writes, ends its name's row at the name if it is true and holds
        ``NIL`` there if it is false, by its truth and not its type or length, as 0.8.5 wrote each (#504)."""
        class FalsyDict(dict):
            def __bool__(self) -> bool:
                return False

        class TruthyDict(dict):
            def __bool__(self) -> bool:
                return True

        class Falsy(collections.UserDict):
            def __bool__(self) -> bool:
                return False

        class Truthy(collections.UserDict):
            def __bool__(self) -> bool:
                return True

        filled, empty = 'x\n  |-- a -> 1\n', 'x -> NIL\n'
        for block, rows in (({'a': 1}, filled), ({}, empty), (collections.OrderedDict(a=1), filled),
                            (collections.OrderedDict(), empty), (collections.UserDict(a=1), filled),
                            (collections.UserDict(), empty), (types.MappingProxyType({'a': 1}), filled),
                            (types.MappingProxyType({}), empty), (collections.ChainMap({'a': 1}), filled),
                            (collections.ChainMap(), empty), (FalsyDict(a=1), empty), (TruthyDict(), 'x\n'),
                            (Falsy(a=1), empty), (Truthy(), 'x\n')):
            for options in ({}, {'width': 10}):
                with self.subTest(block=block, **options):
                    self.assertEqual(self.dump(block, **options), rows)

    def test_check_newline_tells_a_dict_or_list_by_its_truth(self) -> None:
        """``check_newline`` puts a ``dict`` or a ``list`` on lines of its own if it is true, not if it holds items, as
        the branch and array writers tell ``NIL`` from rows (#501, #504)."""
        class FalsyDict(dict):
            def __bool__(self) -> bool:
                return False

        class TruthyDict(dict):
            def __bool__(self) -> bool:
                return True

        class FalsyList(list):
            def __bool__(self) -> bool:
                return False

        class TruthyList(list):
            def __bool__(self) -> bool:
                return True

        for value, needed in (({'a': 1}, True), ({}, False), ([1], True), ([], False), (FalsyDict(a=1), False),
                              (TruthyDict(), True), (FalsyList([1]), False), (TruthyList(), True)):
            with self.subTest(value=value):
                self.assertIs(dictdumper.Tree.check_newline(value), needed)

    def test_check_newline_answers_false_for_any_other_value(self) -> None:
        """A value of no type its notes name stays on its key's row, as ``False`` rather than another false."""
        for value in (None, 0, 1.5, True, (1, 2), {1}):
            with self.subTest(value=value):
                self.assertIs(dictdumper.Tree.check_newline(value, width=0), False)

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth, in a list and as a block, and
        ``check_newline`` answers for it as for that dict, so a writer of a subclass's own lays the two out alike
        (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                self.assertEqual(*written_alike(dictdumper.Tree, self.tmpdir, value))

        class Counting(dictdumper.Tree):
            __type__ = {dict: '_append_count', FROZENDICT: '_append_count'}

            def _append_count(self, value: dict, file: TextIO) -> None:
                self._append_string(f'{len(value)} items', file)

        for value in ({'a': 1}, {}):
            with self.subTest(value=value):
                self.assertIs(dictdumper.Tree.check_newline(FROZENDICT(value)), dictdumper.Tree.check_newline(value))
                self.assertEqual(*written_alike(Counting, self.tmpdir, {'k': value}))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``Tree`` writes the same dict, which the subclass writes its own way (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.Tree, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)

    @unittest.skipIf(SENTINEL is None, NO_SENTINEL)
    def test_sentinel_by_its_repr(self) -> None:
        """A sentinel is written by its ``repr``, as a string, its name unless it was given a repr (#584)."""
        self.assertEqual(self.dump({'s': ATOMS['sentinel'], 'r': [ATOMS['sentinel_of_its_own_repr']]}),
                         'x\n  |-- s -> MISSING\n  |-- r\n        |--> <unset>\n')

    def test_registered_to_the_date_writer_laid_out_by_its_isoformat(self) -> None:
        """A type a subclass registers to the date writer goes below its key where its ``isoformat()`` holds a line
        feed, as a date does, and stays whole on its key's row where it does not, whatever the width (#501)."""
        class Stamp:
            def __init__(self, text: str) -> None:
                self.text = text

            def isoformat(self) -> str:
                return self.text

        class Day(datetime.date):
            text: str

            def isoformat(self) -> str:
                return self.text

        def day(text: str) -> Day:
            value = Day(2020, 1, 2)
            value.text = text
            return value

        self.layouts('_append_date', [(Stamp(text), day(text)) for text in ('2020-01-02\nT', '2020-01-02' * 2)])

    def test_registered_to_the_date_writer_by_the_str_of_its_isoformat(self) -> None:
        """A type a subclass registers to the date writer whose ``isoformat()`` is no ``str`` is written by its
        ``str()``, as such a date is, and goes below its key where that text holds a line feed (#501, #518)."""
        class Lined:
            def __str__(self) -> str:
                return '2020-12-31\nT'

        class Stamp:
            def __init__(self, result: object) -> None:
                self.result = result

            def isoformat(self) -> object:
                return self.result

        class Day(datetime.date):
            result: object

            def isoformat(self) -> object:  # type: ignore[override]
                return self.result

        def day(result: object) -> Day:
            value = Day(2020, 12, 31)
            value.result = result
            return value

        rows = ('x\n  |-- k -> 20201231\n  |--  -> 20201231\n  |-- n\n  |     |-- k -> 20201231\n'
                '  |-- items\n        |--> 20201231\n')
        self.layouts('_append_date', [(Stamp(20201231), day(20201231), rows),
                                      (Stamp(b'2020-12-31'), day(b'2020-12-31')), (Stamp(Lined()), day(Lined()))])

    def test_registered_to_the_bool_writer_on_one_row(self) -> None:
        """A type a subclass registers to the bool writer is written on one row with ``-> ``, as a ``bool`` is, though
        its own type would go on rows of its own, such as a ``str`` past the width or a non-empty ``dict`` (#501)."""
        class Digits(str):
            pass

        class Flags(collections.OrderedDict):
            pass

        self.layouts('_append_bool', [(Digits('1' * 45), True), (Flags(a=1), True), (Digits(''), False)])

    def test_registered_to_the_number_writer_on_one_row(self) -> None:
        """A type a subclass registers to the number writer is written on one row with ``-> ``, as an ``int`` of its
        digits is, though its own type would go on rows of its own, such as a ``str`` past the width (#501)."""
        class Digits(str):
            pass

        self.layouts('_append_number', [(Digits('1' * 45), int('1' * 45))])

    def test_registered_to_the_none_writer_on_one_row(self) -> None:
        """A type a subclass registers to the none writer is written ``-> NIL`` on one row, as ``None`` is, though its
        own type would go on rows of its own, such as a ``bytes`` past 32 hex digits or a non-empty ``list`` (#501)."""
        class Blob(bytes):
            pass

        class Items(list):
            pass

        self.layouts('_append_none', [(Blob(b'\x01' * 17), None), (Items([1]), None)])

    def test_registered_to_a_writer_tree_does_not_ship_keeps_check_newline(self) -> None:
        """A type a subclass registers to a writer of its own keeps ``check_newline`` on the value (#501): a ``str``
        past the width goes below its key and an ``int`` stays on its key's row, here by a writer handing the string
        writer its upper-cased text."""
        class Shouting(dictdumper.Tree):
            __type__ = {str: '_append_shout', int: '_append_shout'}

            def _append_shout(self, value: object, file: TextIO) -> None:
                self._append_string(str(value).upper(), file)

        path = os.path.join(self.tmpdir, 'out.txt')
        for options in ({}, {'width': 10}):
            with self.subTest(**options):
                Shouting(path, **options)({'k': 'a' * 45, '': 5, 'n': {'k': 5}, 'items': ['a' * 45, 5]}, name='x')
                written = read_text(path)
                for row in ('\n  |-- k\n', '\n  |--  -> 5\n', '\n  |     |-- k -> 5\n',
                            '\n  |-- items\n        |--> --\n', '\n        |--> 5\n'):
                    self.assertIn(row, written)
                self.assertEqual(written, self.dump({'k': 'A' * 45, '': '5', 'n': {'k': '5'},
                                                     'items': ['A' * 45, '5']}, **options))

    def test_check_newline_override_asked_with_the_width(self) -> None:
        """Tree asks a subclass's ``check_newline`` with ``width=`` and only of a string its string writer writes, a
        ``bytes`` its bytes writer writes or a value of a writer it does not ship, its text empty here, under a key
        and in a list, never of a ``dict``, a ``list`` or a value of the date, bool, number or none writer (#355, #501,
        #510)."""
        asked: list[tuple[type, dict[str, int]]] = []

        class Own:
            def __str__(self) -> str:
                return ''

        class Asking(dictdumper.Tree):
            __type__ = {Own: '_append_own'}

            @staticmethod
            def check_newline(value: object, **options: int) -> bool:
                asked.append((type(value), options))
                return dictdumper.Tree.check_newline(value, **options)

            def _append_own(self, value: Own, file: TextIO) -> None:  # pylint: disable=unused-argument
                file.write('-> own')

        values = {'s': 'x', 'b': b'x', 'o': Own(), 'd': {'a': 1}, 'l': [1], 'i': 1, 'f': 1.5, 't': True, 'n': None,
                  'day': datetime.date(2020, 1, 2)}
        Asking(os.path.join(self.tmpdir, 'out.txt'), width=10)({**values, 'items': list(values.values())}, name='x')
        self.assertEqual({type_ for type_, _ in asked}, {str, bytes, Own})
        self.assertEqual([options for _, options in asked], [{'width': 10}] * len(asked))

    def test_check_newline_override_without_width_raises(self) -> None:
        """A subclass overriding ``check_newline`` with 0.8.5's signature, ``check_newline(value)``, raises
        :exc:`TypeError` on the first value Tree asks it of, as Tree passes ``width=`` (#510)."""
        class Old(dictdumper.Tree):
            @staticmethod
            def check_newline(value: object) -> bool:  # pylint: disable=arguments-differ,unused-argument
                return False

        with self.assertRaisesRegex(TypeError, 'width'):
            Old(os.path.join(self.tmpdir, 'out.txt'))({'s': 'x'}, name='x')

    @staticmethod
    def answering(answer: bool, entries: dict[type, str] | None = None,
                  asked: list[object] | None = None) -> type[dictdumper.Tree]:
        """A subclass registering ``entries`` whose ``check_newline`` returns ``answer`` of any value, adding each value
        it is asked of to ``asked``."""
        class Answering(dictdumper.Tree):
            __type__ = entries or {}

            @staticmethod
            def check_newline(value: object, **options: int) -> bool:  # pylint: disable=unused-argument
                if asked is not None:
                    asked.append(value)
                return answer

        return Answering

    #: What a subclass whose ``check_newline`` returns ``True`` or ``False`` writes for ``{'b': data, 'l': [data]}``, by
    #: that answer and ``data`` (#515).
    ANSWERED_ROWS = {
        (True, b''): 'x\n  |-- b -> NIL\n  |-- l\n        |--> NIL\n',
        (True, b'x'): 'x\n  |-- b\n  |     |--> 78\n  |-- l\n        |--> --\n              |--> 78\n',
        (True, b'ABCDEFGHIJKLMNOPQ'): (
            'x\n'
            '  |-- b\n'
            '  |     |--> 41 42 43 44 45 46 47 48 49 4a 4b 4c 4d 4e 4f 50\n'
            '  |          51\n'
            '  |-- l\n'
            '        |--> --\n'
            '              |--> 41 42 43 44 45 46 47 48 49 4a 4b 4c 4d 4e 4f 50\n'
            '                   51\n'
        ),
        (False, b''): 'x\n  |-- b -> NIL\n  |-- l\n        |--> NIL\n',
        (False, b'x'): 'x\n  |-- b -> 78\n  |-- l\n        |--> 78\n',
        (False, b'ABCDEFGHIJKLMNOPQ'): (
            'x\n'
            '  |-- b -> 41 42 43 44 45 46 47 48 49 4a 4b 4c 4d 4e 4f 50 51\n'
            '  |-- l\n'
            '        |--> 41 42 43 44 45 46 47 48 49 4a 4b 4c 4d 4e 4f 50 51\n'
        ),
    }

    def test_check_newline_override_lays_out_a_bytes(self) -> None:
        """A ``bytes`` goes on rows of its own where a subclass's ``check_newline`` says so, as a string does, its
        key's row ending at the key and a list opening it with ``|--> --``, and is otherwise written whole on its key's
        row, each of its groups, in a dict and in a list; an empty one is ``NIL`` whatever it says (#515)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for (answer, data), rows in self.ANSWERED_ROWS.items():
            with self.subTest(answer=answer, size=len(data)):
                self.answering(answer)(path)({'b': data, 'l': [data]}, name='x')
                self.assertEqual(read_text(path), rows)

    def test_check_newline_override_writes_an_empty_value_nil(self) -> None:
        """An empty string or ``bytes`` is ``NIL`` on its key's row and in a list whatever a subclass's
        ``check_newline`` says, as an empty ``list`` or ``dict`` is, and Tree never asks it of one (#515)."""
        def placed(value: object) -> dict:
            return {'k': value, '': value, 'n': {'k': value}, 'items': [value, [value]]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for answer in (True, False):
            for value in ('', b''):
                asked: list[object] = []
                with self.subTest(answer=answer, value=value):
                    self.answering(answer, asked=asked)(path)(placed(value), name='x')
                    self.assertEqual(read_text(path), self.dump(placed(value)))
                    self.assertEqual(asked, [])

    def test_check_newline_override_lays_out_a_buffer_as_its_bytes(self) -> None:
        """A ``bytearray`` or ``memoryview`` a subclass registers to the bytes writer, and a ``bytes`` subclass, are
        laid out by its ``check_newline`` as an exact ``bytes`` of their contents is, empty, short or past 32 hex
        digits, in a dict and in a list (#481, #515)."""
        class Blob(bytes):
            pass

        path = os.path.join(self.tmpdir, 'out.txt')
        for (answer, data), rows in self.ANSWERED_ROWS.items():
            tree = self.answering(answer, {bytearray: '_append_bytes', memoryview: '_append_bytes'})
            for value in (bytearray(data), memoryview(data), Blob(data)):
                with self.subTest(answer=answer, type=type(value).__name__, size=len(data)):
                    tree(path)({'b': value, 'l': [value]}, name='x')
                    self.assertEqual(read_text(path), rows)

    def test_check_newline_override_keeps_32_for_another_type(self) -> None:
        """A value of another type a subclass registers to the bytes writer goes on rows of its own past 32 hex digits
        whatever its ``check_newline`` says, as Tree lays out a ``bytes`` of those digits (#482, #515)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value, [value]]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for answer in (True, False):
            for digits in ('', 'de' * 16, 'de' * 17):
                with self.subTest(answer=answer, digits=len(digits)):
                    self.answering(answer, {Digest: '_append_bytes'})(path)(placed(Digest(digits)), name='x')
                    self.assertEqual(read_text(path), self.dump(placed(bytes.fromhex(digits))))

    def test_bytes_writer_lays_out_another_type_by_the_digits_it_writes(self) -> None:
        """A value of another type a subclass registers to the bytes writer is laid out by the digits the writer
        writes, never by a ``hex()`` read again, so one whose ``hex()`` answers otherwise after its second read, the
        first for its key's row and the second for its rows, is laid out as those two say, in a dict and in a list
        (#515)."""
        class Fickle:
            reads = 0

            def hex(self) -> str:
                self.reads += 1
                return 'de' * 17 if self.reads <= 2 else 'de'

        class Fickles(dictdumper.Tree):
            __type__ = {Fickle: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Fickles(path)({'k': Fickle(), 'items': [Fickle()]}, name='x')
        long = bytes.fromhex('de' * 17)
        self.assertEqual(read_text(path), self.dump({'k': long, 'items': [long]}))

    @unittest.skipIf(not EXACT_STR, NO_EXACT_STR)
    def test_check_newline_override_reads_emptiness_by_contents(self) -> None:
        """A ``str`` or ``bytes`` subclass is ``NIL`` on its key's row whatever a subclass's ``check_newline`` says if
        it holds no characters or bytes, as Tree writes it, and is otherwise laid out by the override as a ``str`` of
        its characters or a ``bytes`` of its bytes is, whatever its own ``len()``, truth and ``str()`` say (#474, #478,
        #515)."""
        class Hollow(str):
            def __len__(self) -> int:
                return 0

            def __bool__(self) -> bool:
                return False

        class Phantom(str):
            def __len__(self) -> int:
                return 3

            def __bool__(self) -> bool:
                return True

        class Blank(str):
            def __str__(self) -> str:
                return ''

        class Named(str):
            def __str__(self) -> str:
                return 'ab'

        class HollowBytes(bytes):
            def __len__(self) -> int:
                return 0

            def __bool__(self) -> bool:
                return False

        class PhantomBytes(bytes):
            def __len__(self) -> int:
                return 3

            def __bool__(self) -> bool:
                return True

        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for answer in (True, False):
            tree = self.answering(answer)
            for value in (Phantom(''), Named(''), PhantomBytes(b'')):
                with self.subTest(answer=answer, type=type(value).__name__):
                    tree(path)(placed(value), name='x')
                    self.assertEqual(read_text(path), self.dump(placed(value)))
            for value, contents in ((Hollow('ab'), 'ab'), (Blank('ab'), 'ab'), (HollowBytes(b'ab'), b'ab')):
                with self.subTest(answer=answer, type=type(value).__name__):
                    tree(path)(placed(contents), name='x')
                    expected = read_text(path)
                    tree(path)(placed(value), name='x')
                    self.assertEqual(read_text(path), expected)

    def test_check_newline_override_lays_out_a_date_by_its_isoformat(self) -> None:
        """A date whose ``isoformat()`` holds a line feed goes on rows of its own, one whose ``isoformat()`` holds none
        stays whole on its key's row and an empty one is ``NIL``, whatever a subclass's ``check_newline`` says, as Tree
        lays out each (#444, #501, #515)."""
        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for answer in (True, False):
            for text in ('2020-01-02\nT', '2020-01-02', ''):
                for value in dated(text):
                    with self.subTest(answer=answer, text=text, type=type(value).__mro__[1].__name__):
                        self.answering(answer)(path)(placed(value), name='x')
                        self.assertEqual(read_text(path), self.dump(placed(value)))

    def test_check_newline_override_asked_of_the_str_it_is_given(self) -> None:
        """Tree asks a subclass's ``check_newline`` of the ``str`` an entry gives, a ``str`` subclass included, for its
        key's row and for its rows alike, so an override telling the subclass apart lays it out one way (#515)."""
        class Marked(str):
            pass

        class Telling(dictdumper.Tree):
            @staticmethod
            def check_newline(value: object, **options: int) -> bool:  # pylint: disable=unused-argument
                return isinstance(value, Marked)

        path = os.path.join(self.tmpdir, 'out.txt')
        Telling(path)({'m': Marked('ab'), 's': 'ab', 'items': [Marked('ab'), 'ab']}, name='x')
        self.assertEqual(read_text(path), (
            'x\n'
            '  |-- m\n'
            '  |     |--> ab\n'
            '  |-- s -> ab\n'
            '  |-- items\n'
            '        |--> --\n'
            '        |     |--> ab\n'
            '        |--> ab\n'
        ))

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
        """No line ends in a space when no key or value does, an empty key included (#163, #369, #537)."""
        class Blank:
            def __str__(self) -> str:
                return ''

        class Blanks(dictdumper.Tree):
            __type__ = {Blank: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Blanks(path)({'': {'n': 1}, 'a': {'b': {'c': 1}, 'd': [{'e': 'f'}, [3], 2]}, 'g': {}, 'h': ['y' * 45, 'z'],
                      'i': {'': [1]}, 'l': [{'': {'m': 2}}], 's': {'': 'y' * 45}, 'o': Blank(), 'p': {'': Blank()},
                      'q': [Blank()]}, name='x')
        self.assertNotRegex(read_text(path), re.compile(r' $', re.M))

    def test_empty_key_rows(self) -> None:
        """An empty key whose value goes on rows of its own ends its row at ``|--``, at any depth and in a list's dict,
        while a key holding text, a space included, keeps ``|-- <key>``, and an empty key whose value is on its row
        keeps the space before ``->`` (#369)."""
        self.assertEqual(self.dump({'': {'a': 1}, 'k': {'': [1]}, 'l': [{'': {'b': 2}}], 'o': {'': 1},
                                    'w': {' ': {'c': 3}}}), (
            'x\n'
            '  |--\n'
            '  |     |-- a -> 1\n'
            '  |-- k\n'
            '  |     |--\n'
            '  |           |--> 1\n'
            '  |-- l\n'
            '  |     |--> --\n'
            '  |           |--\n'
            '  |                 |-- b -> 2\n'
            '  |-- o\n'
            '  |     |--  -> 1\n'
            '  |-- w\n'
            '        |--  \n'
            '              |-- c -> 3\n'
        ))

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

    def test_undecodable_bytes_like(self) -> None:
        """A bytes-like value keeps its hex digits, and its text gets U+FFFD for what does not decode as UTF-8."""
        self.assertEqual(self.dump({'ba': bytearray(b'\xffok'), 'mv': memoryview(b'\xffok')}), (
            'x\n'
            '  |-- ba\n'
            '  |     |-- type -> bytearray\n'
            '  |     |-- value -> ff 6f 6b\n'
            f'  |     |-- text -> {chr(0xFFFD)}ok\n'
            '  |-- mv\n'
            '        |-- type -> memoryview\n'
            '        |-- value -> ff 6f 6b\n'
            f'        |-- text -> {chr(0xFFFD)}ok\n'
        ))

    def test_bytes_subclass_values_by_their_bytes(self) -> None:
        """A ``bytes`` subclass value is written by its bytes, whatever methods it overrides: its own ``hex()``,
        ``len()``, truth and ``__bytes__`` decide neither where it goes nor what its rows hold (#478)."""
        class Long(bytes):
            def hex(self, *args: object, **kwargs: object) -> str:
                return 'ab' * 20

        class Short(bytes):
            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

        class Empty(bytes):
            def __len__(self) -> int:
                return 0

        class Falsy(bytes):
            def __bool__(self) -> bool:
                return False

        class Converting(bytes):
            def __bytes__(self) -> bytes:
                return b'zz'

        for value in (Long(b'ab'), Short(b'z' * 17), Empty(b'ab'), Falsy(b'ab'), Converting(b'ab')):
            # NOTE: ``bytes.__bytes__`` is from Python 3.11; a buffer, which these classes leave alone, reads the same.
            data = bytes.__bytes__(value) if sys.version_info >= (3, 11) else bytes(memoryview(value))
            with self.subTest(type=type(value).__name__, data=data):
                self.assertEqual(self.dump({'v': value, 'items': [value]}), self.dump({'v': data, 'items': [data]}))
        self.assertFalse(dictdumper.Tree.check_newline(Long(b'ab')))
        self.assertTrue(dictdumper.Tree.check_newline(Short(b'z' * 17)))

    def test_bytearray_subclass_values_by_their_bytes(self) -> None:
        """A ``bytearray`` subclass value's record holds its bytes and their text, whatever methods it overrides, its
        own ``__bytes__``, ``hex()`` and ``decode()`` included (#478)."""
        class Overriding(bytearray):
            def __bytes__(self) -> bytes:
                return b'zz'

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

            def decode(self, encoding: str = 'utf-8', errors: str = 'strict') -> str:
                return 'other'

        self.assertEqual(self.dump({'v': Overriding(b'ab')}), (
            'x\n'
            '  |-- v\n'
            '        |-- type -> Overriding\n'
            '        |-- value -> 61 62\n'
            '        |-- text -> ab\n'
        ))

    def test_buffer_overrides_by_their_bytes(self) -> None:
        """A ``bytes`` or ``bytearray`` subclass value is written by its bytes, never through its own ``__buffer__``,
        which CPython reads from 3.12 (PEP 688): on 3.11 the case pins nothing (#478)."""
        class Buffered(bytes):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class BufferedArray(bytearray):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        self.assertEqual(self.dump({'b': Buffered(b'ab'), 'ba': BufferedArray(b'ab')}), (
            'x\n'
            '  |-- b -> 61 62\n'
            '  |-- ba\n'
            '        |-- type -> BufferedArray\n'
            '        |-- value -> 61 62\n'
            '        |-- text -> ab\n'
        ))

    def test_bytes_writer_takes_buffers_by_their_bytes(self) -> None:
        """A ``bytearray`` or ``memoryview`` a subclass registers to the bytes writer, and a ``bytes`` or ``bytearray``
        subclass value whatever methods it overrides, is written as an exact ``bytes`` of its contents is: empty, short
        or on rows of its own, on a key's row, nested and in a list, at any width (#478, #481)."""
        class Buffers(dictdumper.Tree):
            __type__ = {bytearray: '_append_bytes', memoryview: '_append_bytes'}

        overrides = {
            '__len__': lambda self: 0,
            '__bool__': lambda self: False,
            'hex': lambda self, *args, **kwargs: 'de' * 20,
            '__bytes__': lambda self: b'zz',
            '__buffer__': lambda self, flags: memoryview(b'zz'),
        }
        subclasses = [type(f'{base.__name__}_{name.strip("_")}', (base,), {name: method})
                      for base in (bytes, bytearray) for name, method in overrides.items()]
        kinds = [bytearray, memoryview, *subclasses]

        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value, [value]]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for data in (b'', b'\x01' * 4, b'\x01' * 16, b'\x01' * 17, b'\x01' * 40):
            for kind in kinds:
                for options in ({}, {'width': 10}):
                    with self.subTest(type=kind.__name__, size=len(data), **options):
                        Buffers(path, **options)(placed(kind(data)), name='x')
                        self.assertEqual(read_text(path), self.dump(placed(data), **options))

    def test_bytes_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the bytes writer that is no ``bytes``, ``bytearray`` or ``memoryview`` is
        written by its own ``hex()`` (#478, #481)."""
        class Digest:
            def hex(self) -> str:
                return '6162'

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Digests(path)({'d': Digest(), 'items': [Digest()]}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 61 62\n  |-- items\n        |--> 61 62\n')

    def test_bytes_writer_takes_a_buffer_by_its_bytes(self) -> None:
        """A type a subclass registers to the bytes writer with no ``hex()``, such as an ``array.array`` or a
        ``pickle.PickleBuffer``, is written as a ``bytes`` of its buffer is: empty, short or on rows of its own, on a
        key's row, nested and in a list, at any width, whatever its own ``len()`` and truth, so a true one with an empty
        buffer is ``NIL`` (#482)."""
        class Unsized(array.array):
            def __len__(self) -> int:
                return 0

        entries: dict[type, str] = {array.array: '_append_bytes', pickle.PickleBuffer: '_append_bytes'}

        class Arrays(dictdumper.Tree):
            __type__ = entries

        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value, [value]]}

        values: list[object] = [array.array('B', data) for data in (b'', b'\x01\x02', b'\x01' * 16, b'\x01' * 20)]
        values += [array.array('H', [1, 2]), Unsized('B', b'\x01\x02'), pickle.PickleBuffer(b'')]
        path = os.path.join(self.tmpdir, 'out.txt')
        for value in values:
            data = memoryview(value).tobytes()
            for options in ({}, {'width': 10}):
                with self.subTest(value=value, **options):
                    Arrays(path, **options)(placed(value), name='x')
                    self.assertEqual(read_text(path), self.dump(placed(data), **options))

    def test_bytes_writer_takes_a_hex_before_a_buffer(self) -> None:
        """A type a subclass registers to the bytes writer with both a ``hex()`` and a buffer, such as an
        ``array.array`` subclass, is written by the digits of its ``hex()``, on its key's row and in a list (#482)."""
        class Both(array.array):
            def hex(self) -> str:
                return 'beef'

        class Arrays(dictdumper.Tree):
            __type__ = {Both: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Arrays(path)({'a': Both('B', b'ab'), 'items': [Both('B', b'ab')]}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- a -> be ef\n  |-- items\n        |--> be ef\n')

    def test_bytes_writer_takes_a_buffer_before_its_bytes(self) -> None:
        """A type a subclass registers to the bytes writer with no ``hex()`` is written by its buffer, never by the
        other bytes its own ``__bytes__`` returns, on its key's row and in a list (#482)."""
        class Rich(array.array):
            def __bytes__(self) -> bytes:
                return b'zz'

        class Arrays(dictdumper.Tree):
            __type__ = {Rich: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Arrays(path)({'a': Rich('B', b'ab'), 'items': [Rich('B', b'ab')]}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- a -> 61 62\n  |-- items\n        |--> 61 62\n')

    @unittest.skipIf(not EXACT_STR, NO_EXACT_STR)
    def test_bytes_writer_takes_a_hex_by_its_digits(self) -> None:
        """A type a subclass registers to the bytes writer with a ``hex()`` is written as a ``bytes`` of those digits
        is, read by their characters: ``NIL`` where there are none, whatever its truth, and on rows of its own past 32,
        its key's row ending at the key and a list item opening with ``|--> --`` (#484)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Falsy(Digest):
            def __bool__(self) -> bool:
                return False

        class Measuring(str):
            def __len__(self) -> int:
                return 0

        class Measured(Digest):
            def hex(self) -> str:
                return Measuring(self.digits)

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        def placed(value: object) -> dict:
            return {'k': value, 'n': {'k': value}, 'items': [value, [value]]}

        path = os.path.join(self.tmpdir, 'out.txt')
        for digits in ('', '6162', 'de' * 16, 'de' * 17, 'ab' * 40):
            for kind in (Digest, Falsy, Measured):
                for options in ({}, {'width': 10}):
                    with self.subTest(type=kind.__name__, digits=len(digits), **options):
                        Digests(path, **options)(placed(kind(digits)), name='x')
                        self.assertEqual(read_text(path), self.dump(placed(bytes.fromhex(digits)), **options))

    def test_bytes_writer_takes_a_hex_by_its_characters_not_its_str(self) -> None:
        """A type a subclass registers to the bytes writer whose ``hex()`` is a ``str`` subclass with a ``str()`` of
        other digits is written by its characters, on its key's row and in a list (#486)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'beef'

        class Digest:
            def hex(self) -> str:
                return Renamed('6162')

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Digests(path)({'d': Digest(), 'items': [Digest()]}, name='x')
        self.assertEqual(read_text(path), 'x\n  |-- d -> 61 62\n  |-- items\n        |--> 61 62\n')

    def test_bytes_writer_escapes_a_hex(self) -> None:
        """A character ``str.isprintable()`` rejects in the ``hex()`` of a type a subclass registers to the bytes
        writer is written escaped, as in a string, within the groups of two characters it is cut into: on a key's row,
        nested and in a list, at any width (#489)."""
        class Digest:
            def hex(self) -> str:
                return 'de\x1b[31mad\x07'

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        value = Digest()
        for options in ({}, {'width': 10}):
            with self.subTest(**options):
                Digests(path, **options)({'k': value, 'n': {'k': value}, 'items': [value, [value]]}, name='x')
                self.assertEqual(read_raw(path), (
                    'x\n'
                    '  |-- k -> de \\u001b[ 31 ma d\\u0007\n'
                    '  |-- n\n'
                    '  |     |-- k -> de \\u001b[ 31 ma d\\u0007\n'
                    '  |-- items\n'
                    '        |--> de \\u001b[ 31 ma d\\u0007\n'
                    '        |--> --\n'
                    '              |--> de \\u001b[ 31 ma d\\u0007\n'
                ))

    def test_bytes_writer_escapes_each_character_a_hex_holds(self) -> None:
        """Each character ``str.isprintable()`` rejects in a registered type's ``hex()``, a line feed and a lone
        surrogate among them, is written as Tree escapes it in a string, within its group of two, and a backslash is
        left as it is (#489)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        for char in (*ESCAPED, '\ud800'):
            with self.subTest(char=char):
                Digests(path)({'k': Digest(f'ab{char}cd')}, name='x')
                self.assertEqual(read_raw(path), f'x\n  |-- k -> ab {written(char)}c d\n')
        Digests(path)({'k': Digest('ab\\u001bcd')}, name='x')
        self.assertEqual(read_raw(path), 'x\n  |-- k -> ab \\u 00 1b cd\n')

    def test_bytes_writer_counts_a_hex_by_its_escapes(self) -> None:
        """A registered type's ``hex()`` goes on rows of its own once its escaped text passes 32, and a row holds up to
        32 characters of that text in whole groups, so a row can end after an escaped tab and keeps it (#370, #489)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        Digests(path)({'k': Digest('de' * 14 + '\x1b\x1b'), 'items': [Digest('de' * 14 + 'a\tbc')]}, name='x')
        groups = ' '.join(['de'] * 14)
        self.assertEqual(read_raw(path), (
            'x\n'
            '  |-- k\n'
            f'  |     |--> {groups}\n'
            '  |          \\u001b\\u001b\n'
            '  |-- items\n'
            '        |--> --\n'
            f'              |--> {groups} a\\t\n'
            '                   bc\n'
        ))

    def test_bytes_writer_fills_32_escaped_characters(self) -> None:
        """A registered type's ``hex()`` of exactly 32 escaped characters stays on its key's row and on a list item's,
        and on rows of its own a row holds groups up to exactly 32 of them before the next starts a row (#489)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        groups = ' '.join(['de'] * 10)
        path = os.path.join(self.tmpdir, 'out.txt')
        whole = Digest('de' * 10 + '\x1b\x1b')
        Digests(path)({'k': whole, 'items': [whole]}, name='x')
        self.assertEqual(read_raw(path), (
            'x\n'
            f'  |-- k -> {groups} \\u001b\\u001b\n'
            '  |-- items\n'
            f'        |--> {groups} \\u001b\\u001b\n'
        ))
        rows = Digest('de' * 10 + '\x1b\x1b' + 'ab')
        Digests(path)({'k': rows, 'items': [rows]}, name='x')
        self.assertEqual(read_raw(path), (
            'x\n'
            '  |-- k\n'
            f'  |     |--> {groups} \\u001b\\u001b\n'
            '  |          ab\n'
            '  |-- items\n'
            '        |--> --\n'
            f'              |--> {groups} \\u001b\\u001b\n'
            '                   ab\n'
        ))

    def test_bytes_writer_keeps_the_spaces_a_hex_holds(self) -> None:
        """A space in a registered type's ``hex()`` is a character of its group of two, so a run of them is kept and a
        value of spaces alone is written: whole on its key's row and a list item's, and on rows of its own each row
        drops the spaces it ends in, and the value drops the rows of spaces alone it ends in, keeping one empty row if
        it holds only spaces (#346, #494)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        whole = (('ab cd', 'ab  c d'), ('  ab', '   ab'), ('ab  ', 'ab   '), (' ', ' '), (' ' * 32, ' ' * 47))
        for digits, text in whole:
            with self.subTest(digits=digits):
                Digests(path)({'k': Digest(digits), 'items': [Digest(digits)]}, name='x')
                self.assertEqual(read_raw(path), f'x\n  |-- k -> {text}\n  |-- items\n        |--> {text}\n')
        for count in (33, 40, 65):
            with self.subTest(count=count):
                Digests(path)({'k': Digest(' ' * count), 'items': [Digest(' ' * count)]}, name='x')
                self.assertEqual(read_raw(path), (
                    'x\n'
                    '  |-- k\n'
                    '  |     |-->\n'
                    '  |-- items\n'
                    '        |--> --\n'
                    '              |-->\n'
                ))
        groups = ' '.join(['de'] * 16)
        with self.subTest(place='keys'):
            Digests(path)({'k': Digest('de' * 16 + '  '), 'n': Digest('de' * 20 + ' ' * 30)}, name='x')
            self.assertEqual(read_raw(path), (
                'x\n'
                '  |-- k\n'
                f'  |     |--> {groups}\n'
                '  |-- n\n'
                f'        |--> {groups}\n'
                '             de de de de\n'
            ))
        with self.subTest(place='items'):
            Digests(path)({'items': [Digest('de' * 16 + '  '), Digest('de' * 20 + ' ' * 30)]}, name='x')
            self.assertEqual(read_raw(path), (
                'x\n'
                '  |-- items\n'
                '        |--> --\n'
                f'        |     |--> {groups}\n'
                '        |--> --\n'
                f'              |--> {groups}\n'
                '                   de de de de\n'
            ))
        Digests(path)({'k': Digest('de  ad' + ' ' * 30 + 'be'), 'items': [Digest('de' * 16 + '  ab')]}, name='x')
        self.assertEqual(read_raw(path), (
            'x\n'
            '  |-- k\n'
            '  |     |--> de    ad\n'
            f'  |          {" " * 6}be\n'
            '  |-- items\n'
            '        |--> --\n'
            f'              |--> {groups}\n'
            f'                   {" " * 3}ab\n'
        ))

    def test_bytes_writer_groups_a_hyphen_as_any_character(self) -> None:
        """A hyphen in a registered type's ``hex()`` is a character of its group of two as any other, where textwrap
        breaks a word at one, so no group holds a hyphen alone or more than two characters, and a row of its own holds
        16 groups however the hyphens fall (#496)."""
        class Digest:
            def __init__(self, digits: str) -> None:
                self.digits = digits

            def hex(self) -> str:
                return self.digits

        class Digests(dictdumper.Tree):
            __type__ = {Digest: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        for digits, text in (('ab-cd', 'ab -c d'), ('a--bc', 'a- -b c'), ('ab---cd', 'ab -- -c d')):
            with self.subTest(digits=digits):
                Digests(path)({'k': Digest(digits), 'items': [Digest(digits)]}, name='x')
                self.assertEqual(read_raw(path), f'x\n  |-- k -> {text}\n  |-- items\n        |--> {text}\n')
        Digests(path)({'k': Digest('a' * 30 + 'bc-de' + 'f' * 30), 'items': [Digest('1' * 10 + '-' + '2' * 40)]},
                      name='x')
        self.assertEqual(read_raw(path), (
            'x\n'
            '  |-- k\n'
            f'  |     |--> {" ".join(["aa"] * 15)} bc\n'
            f'  |          -d ef {" ".join(["ff"] * 14)}\n'
            '  |          f\n'
            '  |-- items\n'
            '        |--> --\n'
            f'              |--> {" ".join(["11"] * 5)} -2 {" ".join(["22"] * 10)}\n'
            f'                   {" ".join(["22"] * 9)} 2\n'
        ))

    def test_bytes_writer_reads_a_python_buffer(self) -> None:
        """A type a subclass registers to the bytes writer whose buffer comes from a ``__buffer__`` it defines, which
        CPython reads from 3.12 (PEP 688) and PyPy 3.10 reads too, is written by that buffer there. Elsewhere one with
        no other buffer raises ``TypeError``, and PyPy, like CPython 3.11, reads an ``array.array`` subclass by the
        array's own buffer (#482, #639)."""
        class Exporter:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'ab')

        class Exported(array.array):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class Buffers(dictdumper.Tree):
            __type__ = {Exporter: '_append_bytes', array.array: '_append_bytes'}

        path = os.path.join(self.tmpdir, 'out.txt')
        if READS_BUFFER:
            exported = b'ab' if sys.implementation.name == 'pypy' else b'zz'
            Buffers(path)({'e': Exporter(), 'a': Exported('B', b'ab')}, name='x')
            self.assertEqual(read_text(path), self.dump({'e': b'ab', 'a': exported}))
        else:
            with self.assertRaises(TypeError):
                Buffers(path)({'e': Exporter()}, name='x')
            Buffers(path)({'a': Exported('B', b'ab')}, name='x')
            self.assertEqual(read_text(path), self.dump({'a': b'ab'}))

    def test_bytes_writer_reads_a_buffer_that_is_not_contiguous(self) -> None:
        """A type a subclass registers to the bytes writer with no ``hex()`` is written by the bytes of a ``memoryview``
        of it, contiguous or not: a ``pickle.PickleBuffer`` of a strided view, and a type whose ``__buffer__`` returns
        such a view where the interpreter reads one a class defines (PEP 688), else that raises ``TypeError`` (#493,
        #639)."""
        class Strided:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'abcd')[::2]

        entries: dict[type, str] = {Strided: '_append_bytes', pickle.PickleBuffer: '_append_bytes'}

        class Buffers(dictdumper.Tree):
            __type__ = entries

        path = os.path.join(self.tmpdir, 'out.txt')
        expected = 'x\n  |-- k -> 61 63\n  |-- items\n        |--> 61 63\n'
        value = pickle.PickleBuffer(memoryview(b'abcd')[::2])
        Buffers(path)({'k': value, 'items': [value]}, name='x')
        self.assertEqual(read_text(path), expected)
        if READS_BUFFER:
            Buffers(path)({'k': Strided(), 'items': [Strided()]}, name='x')
            self.assertEqual(read_text(path), expected)
        else:
            with self.assertRaises(TypeError):
                Buffers(path)({'k': Strided()}, name='x')

    def test_bytes_writer_reads_buffers_by_their_bytes_through_write(self) -> None:
        """The bytes writer reads a ``bytearray`` or ``memoryview`` by its bytes, whatever methods a subclass
        overrides, when ``write()`` hands it the value as it is, as the branch and list writers hand it a ``bytes``
        (#478, #481)."""
        class Overriding(bytearray):
            def __len__(self) -> int:
                return 0

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

        class Buffers(dictdumper.Tree):
            __type__ = {bytearray: '_append_bytes', memoryview: '_append_bytes'}

        dumper = Buffers(os.path.join(self.tmpdir, 'out.txt'))
        rows = '\n  |--> ' + ' '.join(['01'] * 16) + '\n       01'
        for value, text in ((Overriding(b'ab'), '-> 61 62'), (memoryview(b'ab'), '-> 61 62'),
                            (Overriding(b'\x01' * 17), rows)):
            with self.subTest(value=value):
                file = io.StringIO()
                dumper.write(value, file)
                self.assertEqual(file.getvalue(), text)

    def test_string_writer_takes_other_types_through_write(self) -> None:
        """The string writer lays out a value of a type a subclass registers to it by its text, when ``write()`` hands
        it the value as it is, as the branch and list writers hand it a ``str``: a line feed starts a row, the width
        cuts it and an empty one is ``NIL`` (#479, #515)."""
        class Note:
            def __init__(self, text: str) -> None:
                self.text = text

            def __str__(self) -> str:
                return self.text

        class Notes(dictdumper.Tree):
            __type__ = {Note: '_append_string'}

        dumper = Notes(os.path.join(self.tmpdir, 'out.txt'), width=10)
        for text, expected in (('ab', '-> ab'), ('ab\ncd', '\n  |--> ab\n       cd'),
                               ('x' * 20, '\n  |--> ' + 'x' * 10 + '\n       ' + 'x' * 10), ('', '-> NIL')):
            with self.subTest(text=text):
                file = io.StringIO()
                dumper.write(Note(text), file)
                self.assertEqual(file.getvalue(), expected)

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
        """A long string of spaces is a line of spaces alone, so one empty row, rather than failing (#141, #346)."""
        self.assertEqual(self.dump({'s': ' ' * 50}), 'x\n  |-- s\n        |-->\n')

    def test_newlines_and_whitespace_kept(self) -> None:
        """Each line of a string starts a row, keeping the whitespace inside it, a tab as its escape (#141, #370)."""
        value = {'s': 'line one\nline two ' + 'x' * 40, 't': 'a\tb\n\nc', 'l': ['d\ne', 'f']}
        self.assertEqual(self.dump(value), (
            'x\n'
            '  |-- s\n'
            '  |     |--> line one\n'
            '  |          line two\n'
            f'  |          {"x" * 40}\n'
            '  |-- t\n'
            '  |     |--> a\\tb\n'
            '  |\n'
            '  |          c\n'
            '  |-- l\n'
            '        |--> --\n'
            '        |     |--> d\n'
            '        |          e\n'
            '        |--> f\n'
        ))

    def test_trailing_spaces_dropped(self) -> None:
        """No row of a string on rows of its own ends in a space, whether it wraps or holds a line feed, and a row
        keeps a tab it ends in as its escape (#346, #370)."""
        self.assertEqual(self.dump({'s': 'p \nq\t', 'l': 'y' * 45 + '  \t', 'c': 'y' * 38 + ' ' * 5}), (
            'x\n'
            '  |-- s\n'
            '  |     |--> p\n'
            '  |          q\\t\n'
            '  |-- l\n'
            f'  |     |--> {"y" * 40}\n'
            '  |          yyyyy  \\t\n'
            '  |-- c\n'
            f'        |--> {"y" * 38}\n'
        ))

    def test_no_row_ends_in_a_space(self) -> None:
        """#346's input: no row ends in a space, a row keeps a tab or a CRLF line's CR it ends in as its escape, and a
        line of spaces alone is empty (#370)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'s': 'p \nq\t', 'c': 'y' * 38 + ' ' * 5, 'w': 'x\r\ny', 'o': 'x\n   \ny',
                               'b': ' ' * 38 + 'abcdef'}, name='k')
        self.assertEqual(read_raw(path), (
            'k\n'
            '  |-- s\n'
            '  |     |--> p\n'
            '  |          q\\t\n'
            '  |-- c\n'
            f'  |     |--> {"y" * 38}\n'
            '  |-- w\n'
            '  |     |--> x\\r\n'
            '  |          y\n'
            '  |-- o\n'
            '  |     |--> x\n'
            '  |\n'
            '  |          y\n'
            '  |-- b\n'
            '        |--> abcdef\n'
        ))

    def test_whitespace_textwrap_leaves(self) -> None:
        """A row drops the spaces textwrap leaves at its end and keeps the escapes, and a line of no-break spaces is a
        row of their escapes (#346, #370).

        Tree escapes all other whitespace first, so textwrap splits only at spaces: an escaped no-break space is text,
        which can end a row, fill one alone or, at a line's end, move the wrap. On Python 3.11 and 3.12 textwrap keeps
        the whitespace that fills a row before a word longer than the row.
        """
        nbsp = '\\u00a0'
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
            f'  |          y abc{nbsp}\n'
            '  |-- b\n'
            f'  |     |--> {"y" * 40}\n'
            f'  |          abc {nbsp}\n'
            '  |-- a\n'
            f'  |     |--> {"x" * 40}\n'
            f'  |          {nbsp * 5}\n'
            f'  |          {"y" * 40}\n'
            '  |-- e\n'
            f'  |     |--> {"a" * 35}\n'
            f'  |          bbbb{nbsp}\n'
            '  |-- o\n'
            f'        |--> {nbsp * 5}\n'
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
        """A row can end after a hyphen in a word, where textwrap breaks it, a word that fits a row included, so a word
        longer than a row can be cut short of the width, after its last hyphen that fits if a character but a hyphen is
        before it on the row, and no row of a hyphenated word passes the width. A hyphen in a row's last column fits,
        as in textwrap."""
        self.assertEqual(self.dump({'w': 'ab-cde', 'l': 'a-bcde'}, width=4), (
            'x\n'
            '  |-- w\n'
            '  |     |--> ab-\n'
            '  |          cde\n'
            '  |-- l\n'
            '        |--> a-\n'
            '             bcde\n'
        ))
        self.assertEqual(self.dump({'f': 'xxxx abc-def', 'h': '---' + 'x' * 20}, width=9), (
            'x\n'
            '  |-- f\n'
            '  |     |--> xxxx abc-\n'
            '  |          def\n'
            '  |-- h\n'
            '        |--> ---xxxxxx\n'
            f'             {"x" * 9}\n'
            '             xxxxx\n'
        ))
        self.assertEqual(self.dump({'d': '1234-5678'}, width=4), (
            'x\n'
            '  |-- d\n'
            '        |--> 1234\n'
            '             -567\n'
            '             8\n'
        ))
        self.assertEqual(self.dump({'k': '1-2-3456'}, width=4), (
            'x\n'
            '  |-- k\n'
            '        |--> 1-2-\n'
            '             3456\n'
        ))
        self.assertEqual(self.dump({'r': 'aaaaa--' + '@' * 8}, width=5), (
            'x\n'
            '  |-- r\n'
            '        |--> aaaaa\n'
            '             --@@@\n'
            '             @@@@@\n'
        ))
        for word in ('ab-cde', 'a-bcde', '1234-5678', '1-2-3456', '---' + 'x' * 20, 'aaaaa--' + '@' * 8):
            for width in range(1, len(word)):
                with self.subTest(word=word, width=width):
                    rows = [row[13:] for row in self.dump({'k': word}, width=width).split('\n')[2:-1]]
                    self.assertEqual(''.join(rows), word)
                    self.assertLessEqual(max(map(len, rows)), width)

    def test_rows_end_beside_a_dash(self) -> None:
        """A row can end on either side of a run of two or more hyphens that textwrap takes for a dash between words,
        so the run can fill a row alone, and prose can wrap before one."""
        self.assertEqual(self.dump({'d': 'abcd--efgh', 'r': 'abc---def'}, width=5), (
            'x\n'
            '  |-- d\n'
            '  |     |--> abcd\n'
            '  |          --\n'
            '  |          efgh\n'
            '  |-- r\n'
            '        |--> abc\n'
            '             ---\n'
            '             def\n'
        ))
        self.assertEqual(self.dump({'p': 'see the well--known ones'}, width=12), (
            'x\n'
            '  |-- p\n'
            '        |--> see the well\n'
            '             --known ones\n'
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

    def test_cut_keeps_marks_and_pairs_whole(self) -> None:
        """#355's input: a word longer than a row is cut where it keeps a character with its combining marks and a
        flag's regional indicators together, so a row can hold fewer than 40 characters.

        A zero-width-joiner sequence's joiners are escaped, so a row can end between an emoji and the escape after it
        (#370).
        """
        acute, flag = 'e\u0301', '\U0001F1FA\U0001F1F8'
        man, woman, girl = '\U0001F468', '\U0001F469', '\U0001F467'
        family = f'{man}\u200d{woman}\u200d{girl}'
        self.assertEqual(self.dump({'m': 'a' + acute * 30, 'f': 'x' + flag * 30, 's': family,
                                    'j': 'x' * 38 + family + 'y'}), (
            'x\n'
            '  |-- m\n'
            f'  |     |--> a{acute * 19}\n'
            f'  |          {acute * 11}\n'
            '  |-- f\n'
            f'  |     |--> x{flag * 19}\n'
            f'  |          {flag * 11}\n'
            f'  |-- s -> {man}\\u200d{woman}\\u200d{girl}\n'
            '  |-- j\n'
            f'        |--> {"x" * 38}{man}\n'
            f'             \\u200d{woman}\\u200d{girl}y\n'
        ))

    def test_cluster_extenders(self) -> None:
        """A variation selector and an emoji modifier stay with their base, a tag sequence's tags are escaped, so a row
        can end between its flag and them, regional indicators pair from the start of their run, and a cluster longer
        than a row stays whole on a row of its own (#355, #370)."""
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
            f'  |     |--> {"x" * 37}\U0001F3F4\n'
            '  |          \\U000e0067\\U000e0062\\U000e0065\\U000e006e\n'
            '  |          \\U000e0067\\U000e007fy\n'
            '  |-- r\n'
            f'  |     |--> {run[:40]}\n'
            f'  |          {run[40:]}\n'
            '  |-- l\n'
            f'  |     |--> {marks}\n'
            '  |-- w\n'
            '        |--> abc\n'
            f'             {marks}\n'
        ))

    def test_a_lone_regional_indicator_is_cut_from_what_follows(self) -> None:
        """A regional indicator with no pair is cut from the character after it, as any other character is: the
        pairing rule keeps only a flag's two together (#355)."""
        self.assertEqual(self.dump({'u': 'x' * 39 + '\U0001F1FA' + 'yy'}),
                         f'x\n  |-- u\n        |--> {"x" * 39}\U0001F1FA\n             yy\n')

    def test_cut_keeps_marks_without_a_base_whole(self) -> None:
        """A word of combining marks alone, longer than a row, stays whole on a row of its own, at the start of a value
        as after a space (#355)."""
        marks = chr(0x301) * 12
        self.assertEqual(self.dump({'s': marks, 'w': 'ab ' + marks}, width=8), (
            'x\n'
            '  |-- s\n'
            f'  |     |--> {marks}\n'
            '  |-- w\n'
            '        |--> ab\n'
            f'             {marks}\n'
        ))

    def test_cut_keeps_each_kind_of_extender_whole(self) -> None:
        """A cut keeps with its base a spacing and an enclosing mark, as it does a nonspacing one, the lightest and
        darkest emoji modifiers, and the first and last regional indicators on either side of a pair (#355)."""
        for case, cluster in {'Mc': '\u0915\u093f', 'Me': '1\u20e3', 'U+1F3FB': '\U0001F44D\U0001F3FB',
                              'U+1F3FF': '\U0001F44D\U0001F3FF', 'AU': '\U0001F1E6\U0001F1FA',
                              'NZ': '\U0001F1F3\U0001F1FF', 'ZA': '\U0001F1FF\U0001F1E6'}.items():
            with self.subTest(case=case):
                self.assertEqual(self.dump({'k': 'x' * 39 + cluster + 'y'}), (
                    'x\n'
                    '  |-- k\n'
                    f'        |--> {"x" * 39}\n'
                    f'             {cluster}y\n'
                ))

    def test_non_extenders_start_a_row(self) -> None:
        """Of the characters written raw, only a combining mark, an emoji modifier and a pair's second regional
        indicator stay with what is before them, so a cut before any other, such as a modifier letter or symbol, a
        symbol beside the emoji modifiers or one after a lone regional indicator, starts the next row (#355)."""
        for case, before, after in (('Sk', 'x' * 40, '^'), ('Lm', 'x' * 40, '\u02b0'),
                                    ('U+1F3FA', 'x' * 40, '\U0001F3FA'), ('U+1F400', 'x' * 40, '\U0001F400'),
                                    ('U+1F200', 'x' * 39 + '\U0001F1FA', '\U0001F200')):
            with self.subTest(case=case):
                self.assertEqual(self.dump({'k': before + after + 'y'}), (
                    'x\n'
                    '  |-- k\n'
                    f'        |--> {before}\n'
                    f'             {after}y\n'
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
        """A long string is cut into rows from its escaped text, so a lone surrogate's escape counts towards a row's
        width and is not cut (#251, #370)."""
        self.assertEqual(self.dump({'s': 'x' * 38 + '\ud800' + 'y' * 10, 't': 'a\udc80\nb'}), (
            'x\n'
            '  |-- s\n'
            f'  |     |--> {"x" * 38}\n'
            f'  |          \\ud800{"y" * 10}\n'
            '  |-- t\n'
            '        |--> a\\udc80\n'
            '             b\n'
        ))

    def test_printable_non_bmp_kept_and_controls_escaped(self) -> None:
        """A non-BMP character ``str.isprintable()`` accepts, such as U+1F600, is written as itself, a control as its
        escape, and two surrogates as two escapes (#251, #354, #370)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'\U0001F600': '\x00\x1b\x7f\x85\U0001F600\ud83d\ude00'}, name='\U0001F600')
        self.assertEqual(read_text(path),
                         '\U0001F600\n  |-- \U0001F600 -> \\u0000\\u001b\\u007f\\u0085\U0001F600\\ud83d\\ude00\n')

    def test_non_printable_characters_escaped(self) -> None:
        """Each character ``str.isprintable()`` rejects, a tab, a format character, a space separator but U+0020 and a
        private-use or unassigned code point among them, is escaped as ``written`` gives it, in a block name, a key at
        any depth and a value, short or long (#354, #362, #370).

        A value's line feed starts a row instead (#141), so the values leave it out.
        """
        path = os.path.join(self.tmpdir, 'out.txt')
        for char in ESCAPED:
            escape = written(char)
            value = {f'k{char}': {f'i{char}': 1}} if char == '\n' else {f'k{char}': f'v{char}w', 'o': {f'i{char}': [
                f'v{char}w ' + 'y' * 40]}}
            with self.subTest(char=f'U+{ord(char):04X}'):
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

    def test_every_non_printable_character_escaped(self) -> None:
        """Tree escapes a character exactly where ``str.isprintable()`` rejects it, as ``repr`` does, by the running
        Python's Unicode database: every code point in a key, and every one in the BMP but a line feed in a value on
        its key's row (#370)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        key, value = ''.join(map(chr, range(0x110000))), ''.join(map(chr, range(0x10000))).replace('\n', '')
        dictdumper.Tree(path, width=10 ** 6)({key: value}, name='x')
        self.assertEqual(read_raw(path), f'x\n  |-- {written(key)} -> {written(value)}\n')

    def test_astral_escapes(self) -> None:
        """A character past U+FFFF that ``str.isprintable()`` rejects is ``\\U`` and eight hex digits, as Python spells
        it, and two lone surrogates are two ``\\u`` escapes, so U+E0041 and the surrogate pair JSON spells it with are
        written apart (#251, #370)."""
        self.assertEqual(self.dump({'t': '\U000e0041', 'p': '\udb40\udc41', 'o': '\U000f0000\U0010ffff'}), (
            'x\n'
            '  |-- t -> \\U000e0041\n'
            '  |-- p -> \\udb40\\udc41\n'
            '  |-- o -> \\U000f0000\\U0010ffff\n'
        ))

    def test_line_feed_starts_a_row(self) -> None:
        """A value's line feed starts a row, the characters around it escaped, while a key's is escaped (#141, #354,
        #370)."""
        self.assertEqual(self.dump({'k\nl': 'a\tb\nc\u3000d'}), (
            'x\n'
            '  |-- k\\nl\n'
            '        |--> a\\tb\n'
            '             c\\u3000d\n'
        ))

    def test_rows_of_the_tree(self) -> None:
        """#354's input: a key, a block name or a value breaks no row, and no escape sequence, nor any other character
        ``str.isprintable()`` rejects but a line feed, reaches the file (#370)."""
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
        self.assertEqual({char for char in text if not char.isprintable()}, {'\n'})

    def test_rows_keep_their_order(self) -> None:
        """#362's input: a bidi control is escaped, so it reorders no row, and so is a zero-width character, so the two
        keys it tells apart are written apart (#370)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'\u202eab': 'cd', 'admin\u200b': 1, 'admin': 2}, name='blk')
        self.assertEqual(read_raw(path), 'blk\n  |-- \\u202eab -> cd\n  |-- admin\\u200b -> 1\n  |-- admin -> 2\n')

    def test_printable_default_ignorables_kept(self) -> None:
        """Each default-ignorable character ``str.isprintable()`` accepts, such as U+3164 HANGUL FILLER or a variation
        selector, is written as it is in a block name, a key at any depth and a value, short or long, and each other one
        is escaped: #370's, a zero-width character, a joiner, the soft hyphen, an invisible operator, a tag character or
        an unassigned one, as the bidi controls are (#355, #362, #370)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        # NOTE: U+180F is assigned from Unicode 14.0, Python 3.11's, and unassigned, so escaped, before it (#639).
        late = chr(0x180F)
        kept = [chr(code) for code in (0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180D, 0x3164, 0xFE00, 0xFE0F,
                                       0xFFA0, 0xE0100, 0xE01EF)]
        escaped = [chr(code) for code in (0x00AD, 0x061C, 0x180E, *range(0x200B, 0x2010), *range(0x202A, 0x202F),
                                          *range(0x2060, 0x2070), 0xFEFF, 0xFFF0, 0xFFF8, 0x1BCA0, 0x1D173, 0xE0000,
                                          0xE0001, 0xE0041, 0xE007F, 0xE0080, 0xE0FFF)]
        (escaped if unicodedata.category(late) == 'Cn' else kept).append(late)
        for char in kept + escaped:
            spelling = char if char in kept else written(char)
            with self.subTest(char=f'U+{ord(char):04X}'):
                dictdumper.Tree(path)({f'k{char}': f'v{char}w', 'o': {f'i{char}': [f'v{char}w ' + 'y' * 40]}},
                                      name=f'n{char}')
                self.assertEqual(read_raw(path), (
                    f'n{spelling}\n'
                    f'  |-- k{spelling} -> v{spelling}w\n'
                    '  |-- o\n'
                    f'        |-- i{spelling}\n'
                    '              |--> --\n'
                    f'                    |--> v{spelling}w\n'
                    f'                         {"y" * 40}\n'
                ))

    def test_trailing_spaces_kept_where_written_whole(self) -> None:
        """A block name, a key at any depth whose value goes on rows of its own and a string on its key's or item's
        row keep the raw spaces they end in, which end their row, so each is written apart from the same without
        them, though a viewer shows the spaces as nothing: the values ``'admin '`` and ``'admin'``, alone or in a
        list, or the keys ``' '`` and ``''`` over a branch; a string on rows of its own drops the spaces its rows end
        in (#346, #356, #369)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        dictdumper.Tree(path)({'k': 'admin ', 'l': 'admin', 'v': ['admin ', 'admin', 'y' * 40 + ' admin '],
                               ' ': {'a': 1}, '': {'b': 2}, 'o': {'i ': {'c': 3}}}, name='n ')
        self.assertEqual(read_raw(path), (
            'n \n'
            '  |-- k -> admin \n'
            '  |-- l -> admin\n'
            '  |-- v\n'
            '  |     |--> admin \n'
            '  |     |--> admin\n'
            '  |     |--> --\n'
            f'  |           |--> {"y" * 40}\n'
            '  |                admin\n'
            '  |--  \n'
            '  |     |-- a -> 1\n'
            '  |--\n'
            '  |     |-- b -> 2\n'
            '  |-- o\n'
            '        |-- i \n'
            '              |-- c -> 3\n'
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
        """Each case Tree's docstring and the formats page list as written alike writes the same file, but where the
        file holds what a viewer can show as nothing: a printable default-ignorable character, as
        ``test_printable_default_ignorables_kept`` pins, and the raw spaces ending the row of a key, a block name or a
        string on its key's row or in a list, as ``test_trailing_spaces_kept_where_written_whole`` pins (#346, #356,
        #369, #370). A value Tree writes on one row and a string of its text differ past the width, and bytes of more
        than 16 and a string of their text differ either side of the widths 47 to 49. A key and a block name stay
        whole on their row past the width."""
        path = os.path.join(self.tmpdir, 'out.txt')

        def files(width: int, blocks: list[dict], names: tuple[object, ...] = ()) -> list[str]:
            texts = []
            for index, block in enumerate(blocks):
                dictdumper.Tree(path, width=width)(block, name=names[index] if names else 'x')
                texts.append(read_raw(path))
            return texts

        class TruthyList(list):
            def __bool__(self) -> bool:
                return True

        class TruthyDict(dict):
            def __bool__(self) -> bool:
                return True

        record = uuid.UUID('12345678-1234-5678-1234-567812345678')
        lined = 'abcdefgh\nx'
        hex16, hex17 = (' '.join(f'{byte:02x}' for byte in range(count)) for count in (16, 17))
        self.assertEqual(self.dump({'a -> b': 'c'}), 'x\n  |-- a -> b -> c\n')
        for case, width, blocks in (
                ('NIL', 40, [{'v': None}, {'v': ''}, {'v': b''}, {'v': []}, {'v': {}}]),
                ('a true empty container', 40, [{'v': TruthyList()}, {'v': TruthyDict()}]),
                ("a key holding ' -> ' over a true empty container", 40, [{'a -> 1': TruthyDict()}, {'a': 1}]),
                *((f'a true empty container in a list at {width}', width,
                   [{'v': [TruthyList()]}, {'v': [TruthyDict()]}, {'v': ['--']}]) for width in (2, 40)),
                ('a number', 40, [{'v': 1.5}, {'v': '1.5'}]),
                ('a bool', 40, [{'v': True}, {'v': 'True'}]),
                ('a date', 40, [{'v': datetime.date(2020, 1, 31)}, {'v': '2020-01-31'}]),
                *((f'{name} at {width}', width, blocks)
                  for name, blocks in (('two values on one row', [{'v': 64}, {'v': b'\x64'}]),
                                       ('two values on one row in a list', [{'v': [64]}, {'v': [b'\x64']}]))
                  for width in (1, 2, 3, 10, 40, 200)),
                ('a record', 40, [{'v': (1, 2)}, {'v': {'type': 'tuple', 'value': [1, 2]}}]),
                ("' -> '", 40, [{'a -> b': 'c'}, {'a': 'b -> c'}]),
                ("part of ' -> '", 40, [{'a ->': 'b'}, {'a': '-> b'}]),
                ('row markup', 40, [{'k': '--\n |-- b -> c'}, {'k': [{'b': 'c'}]}]),
                ('an escape', 40, [{'a\nb': 1}, {'a\\nb': 1}]),
                ('a row break', 2, [{'v': 'ab\ncd'}, {'v': 'ab cd'}, {'v': 'abcd'}]),
                ('a hyphen', 4, [{'v': 'ab-\ncde'}, {'v': 'ab-cde'}]),
                ('a run of hyphens', 4, [{'v': 'abc\n--d'}, {'v': 'abc--d'}]),
                ('a tab break', 4, [{'v': 'ab\t\ncd'}, {'v': 'ab\tcd'}]),
                ('a trailing space', 40, [{'v': 'a \nb'}, {'v': 'a\nb'}]),
                ('a line of spaces', 40, [{'v': 'a\n \nb'}, {'v': 'a\n\nb'}]),
                ('one row', 2, [{'v': 'ab '}, {'v': ['ab']}]),
                ('a repr', 40, [{'v': record}, {'v': repr(record)}]),
                *((f'a {type(value).__name__} at {width}', width, [{'v': value}, {'v': repr(value)}])
                  for value in (decimal.Decimal('1234567.89'), fractions.Fraction(22, 7),
                                datetime.timedelta(days=1, seconds=5))
                  for width in (1, 200)),
                ('a date with a line feed', 3, [*({'v': value} for value in dated(lined)), {'v': lined}]),
                *((f'bytes of more than 16 at {width}', width, [{'v': bytes(range(17))}, {'v': hex17}])
                  for width in (47, 48, 49)),
                ('a key', 1, [{12345: 'v'}, {'12345': 'v'}])):
            with self.subTest(case=case):
                texts = files(width, blocks)
                self.assertEqual(texts, texts[:1] * len(blocks))
        with self.subTest(case='a block name'):
            self.assertEqual(*files(1, [{'k': 'v'}] * 2, names=(12345, '12345')))
        with self.subTest(case="a block name holding ' -> ' over a true empty dict"):
            self.assertEqual(*files(40, [TruthyDict(), {}], names=('x -> NIL', 'x')))
        with self.subTest(case='a true empty value of a registered type'):
            class TruthyUserList(collections.UserList):
                def __bool__(self) -> bool:
                    return True

            class TruthyUserDict(collections.UserDict):
                def __bool__(self) -> bool:
                    return True

            registered = type('Registered', (dictdumper.Tree,),
                              {'__type__': {TruthyUserList: '_append_array', TruthyUserDict: '_append_branch'}})
            texts = []
            for value in (TruthyUserList(), TruthyUserDict(), TruthyDict()):
                registered(path)({'v': value, 'l': [value]}, name='x')
                texts.append(read_raw(path))
            self.assertEqual(texts, texts[:1] * 3)
        with self.subTest(case='a value of a registered type and the type its writer writes it as'):
            class Digits:
                def __init__(self, data: bytes) -> None:
                    self.data = data

                def hex(self) -> str:
                    return self.data.hex()

            class Lined:
                def isoformat(self) -> str:
                    return lined

            registered = type('Registered', (dictdumper.Tree,), {'__type__': {
                collections.UserList: '_append_array', collections.UserDict: '_append_branch',
                collections.UserString: '_append_string', Digits: '_append_bytes', Lined: '_append_date'}})
            for value, plain in ((collections.UserList([1, 'ab cd', b'\x64', [2, 3]]), [1, 'ab cd', b'\x64', [2, 3]]),
                                 (collections.UserDict({'a': 'b c', 1: [2]}), {'a': 'b c', 1: [2]}),
                                 (collections.UserString('ab cd'), 'ab cd'), (Lined(), lined),
                                 *((Digits(bytes(range(count))), bytes(range(count))) for count in (1, 17))):
                for width in (1, 2, 3, 10, 40, 200):
                    texts = []
                    for item in (value, plain):
                        registered(path, width=width)({'v': item, 'l': [item]}, name='x')
                        texts.append(read_raw(path))
                    self.assertEqual(*texts)
        with self.subTest(case='a frozendict'):
            if FROZENDICT is None:
                self.skipTest(NO_FROZENDICT)
            truthy = type('TruthyFrozendict', (FROZENDICT,), {'__bool__': lambda self: True})
            falsy = type('FalsyFrozendict', (FROZENDICT,), {'__bool__': lambda self: False})
            falsy_dict = type('FalsyDict', (dict,), {'__bool__': lambda self: False})
            for width in (1, 2, 10, 40, 200):
                self.assertEqual(*files(width, [
                    {'v': FROZENDICT({'a': 'b c', 1: [FROZENDICT()]}), 't': truthy(), 'f': falsy({'a': 1}),
                     'l': [truthy(), FROZENDICT({'b': 'c'})]},
                    {'v': {'a': 'b c', 1: [{}]}, 't': TruthyDict(), 'f': falsy_dict({'a': 1}),
                     'l': [TruthyDict(), {'b': 'c'}]}]))
            self.assertEqual(*files(40, [truthy(), {}], names=('x -> NIL', 'x')))
        with self.subTest(case='a string spelling an empty block after it'):
            dictdumper.Tree(path)({'k': 'a\nb\n\nc -> NIL'}, name='x')
            spelt = read_raw(path)
            dumper = dictdumper.Tree(path)
            dumper({'k': 'a\nb'}, name='x')
            dumper({}, name=' ' * 13 + 'c')
            self.assertEqual(read_raw(path), spelt)
        with self.subTest(case='a key and a block name past the width'):
            self.assertEqual(files(1, [{12345: 'v', 'abcde': 'w'}], names=('block',)),
                             ['block\n  |-- 12345 -> v\n  |-- abcde -> w\n'])
        for case, width, blocks in (
                ("the string '--' in a list past the width", 1, [{'v': [TruthyList()]}, {'v': ['--']}]),
                ('a number past the width', 4, [{'v': 12345}, {'v': '12345'}]),
                ('a float past the width', 2, [{'v': 1.5}, {'v': '1.5'}]),
                ('a complex past the width', 5, [{'v': 1 + 2j}, {'v': '(1+2j)'}]),
                ('a bool past the width', 3, [{'v': True}, {'v': 'True'}]),
                ('a date past the width', 9, [{'v': datetime.date(2020, 1, 31)}, {'v': '2020-01-31'}]),
                ('bytes of up to 16 past the width', 46, [{'v': bytes(range(16))}, {'v': hex16}]),
                *((f'bytes of more than 16 at {width}', width, [{'v': bytes(range(17))}, {'v': hex17}])
                  for width in (46, 50))):
            with self.subTest(case=case):
                self.assertNotEqual(*files(width, blocks))

    def test_rows_keep_the_escapes_they_end_in(self) -> None:
        """A row of a string on rows of its own drops the spaces it ends in and keeps the escape of any other
        whitespace character, one of those ``str.rstrip`` strips, at the string's end, where it wraps or where a long
        word is cut, as at a row's start, and a string on its key's row is written whole (#346, #354, #370)."""
        blanks = [chr(code) for code in range(0x110000) if chr(code).isspace() and chr(code) not in ' \n']
        self.assertEqual(''.join(blanks), '\t\x0b\x0c\r\x1c\x1d\x1e\x1f\x85\xa0\u1680' + ''.join(
            map(chr, range(0x2000, 0x200B))) + '\u2028\u2029\u202f\u205f\u3000')
        with self.subTest(case='spaces and a CRLF'):
            self.assertEqual(self.dump({'s': 'a' * 41 + ' ', 'l': 'a \nb', 'c': 'a\r\nb', 'w': 'a '}), (
                'x\n'
                '  |-- s\n'
                f'  |     |--> {"a" * 40}\n'
                '  |          a\n'
                '  |-- l\n'
                '  |     |--> a\n'
                '  |          b\n'
                '  |-- c\n'
                '  |     |--> a\\r\n'
                '  |          b\n'
                '  |-- w -> a \n'
            ))
        for char in blanks:
            escape = written(char)
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(self.dump({'r': 'a' * 41 + char, 'p': 'a' * 30 + char + ' ' + 'b' * 20,
                                            'c': 'a' * (40 - len(escape)) + char + 'b' * 10,
                                            's': 'a' * 39 + char + 'b' * 10, 'k': 'a' + char}), (
                    'x\n'
                    '  |-- r\n'
                    f'  |     |--> {"a" * 40}\n'
                    f'  |          a{escape}\n'
                    '  |-- p\n'
                    f'  |     |--> {"a" * 30}{escape}\n'
                    f'  |          {"b" * 20}\n'
                    '  |-- c\n'
                    f'  |     |--> {"a" * (40 - len(escape))}{escape}\n'
                    f'  |          {"b" * 10}\n'
                    '  |-- s\n'
                    f'  |     |--> {"a" * 39}\n'
                    f'  |          {escape}{"b" * 10}\n'
                    f'  |-- k -> a{escape}\n'
                ))

    def test_rows_end_after_a_break_escape(self) -> None:
        """A row can end after the escape of a tab, vertical tab, form feed or carriage return, which stays on the row,
        as after a hyphen, so tab-separated text wraps between its fields, and where a row ends after one, the space
        after it is dropped, as after a word, an escape filling a row alone included (#370)."""
        fields = '\t'.join(['id', 'name', 'city', 'state', 'zip', 'country', 'phone', 'email'])
        with self.subTest(case='tab-separated'):
            self.assertEqual(self.dump({'t': fields}), (
                'x\n'
                '  |-- t\n'
                '        |--> id\\tname\\tcity\\tstate\\tzip\\tcountry\\t\n'
                '             phone\\temail\n'
            ))
        with self.subTest(case='a tab ending a row'):
            self.assertEqual(self.dump({'t': 'abcdefgh\tijklmnop'}, width=10), (
                'x\n'
                '  |-- t\n'
                '        |--> abcdefgh\\t\n'
                '             ijklmnop\n'
            ))
        with self.subTest(case='a space after an escape filling a row'):
            self.assertEqual(self.dump({'v': '\x0b abcd', 'n': 'xxx\x0b next'}, width=5), (
                'x\n'
                '  |-- v\n'
                '  |     |--> \\u000b\n'
                '  |          abcd\n'
                '  |-- n\n'
                '        |--> xxx\n'
                '             \\u000b\n'
                '             next\n'
            ))
        for char in '\t\x0b\x0c\r':
            with self.subTest(case=f'U+{ord(char):04X}'):
                self.assertEqual(self.dump({'k': 'x' * 30 + char + 'y' * 20}), (
                    'x\n'
                    '  |-- k\n'
                    f'        |--> {"x" * 30}{written(char)}\n'
                    f'             {"y" * 20}\n'
                ))

    def test_no_break_after_other_escapes(self) -> None:
        """An escape of a character but a tab, vertical tab, form feed or carriage return, such as a backspace's, a
        no-break space's or an ideographic space's, is part of its word, which is cut outside it, and a row keeps one
        it ends in (#370)."""
        with self.subTest(case='U+00A0'):
            nbsp = '\\u00a0'
            self.assertEqual(self.dump({'n': 'x' * 20 + '\xa0' + 'y' * 34 + '\xa0'}), (
                'x\n'
                '  |-- n\n'
                f'        |--> {"x" * 20}{nbsp}{"y" * 14}\n'
                f'             {"y" * 20}{nbsp}\n'
            ))
        for char in [char for char in ESCAPED if char not in '\t\n\x0b\x0c\r']:
            escape = written(char)
            with self.subTest(char=f'U+{ord(char):04X}'):
                self.assertEqual(self.dump({'k': 'x' * 20 + char + 'y' * 30}), (
                    'x\n'
                    '  |-- k\n'
                    f'        |--> {"x" * 20}{escape}{"y" * (20 - len(escape))}\n'
                    f'             {"y" * (10 + len(escape))}\n'
                ))

    def test_line_ends_keep_escapes(self) -> None:
        """A line of a string on rows of its own drops only the spaces it ends in, so a long line ending in a tab and a
        line of tabs alone keep their escapes, as a string on its key's row does, while a line of spaces alone is an
        empty row (#141, #346, #370)."""
        with self.subTest(case='a long line ending in a tab'):
            self.assertEqual(self.dump({'e': 'abcdefghijkl\t'}, width=10), (
                'x\n'
                '  |-- e\n'
                '        |--> abcdefghij\n'
                '             kl\\t\n'
            ))
        with self.subTest(case='a line of tabs'):
            self.assertEqual(self.dump({'t': 'x' * 41 + '\n\t\t\ny'}), (
                'x\n'
                '  |-- t\n'
                f'        |--> {"x" * 40}\n'
                '             x\n'
                '             \\t\\t\n'
                '             y\n'
            ))
        with self.subTest(case='a line of spaces'):
            self.assertEqual(self.dump({'s': 'x' * 41 + '\n   \ny', 'k': 'abc\t'}), (
                'x\n'
                '  |-- s\n'
                f'  |     |--> {"x" * 40}\n'
                '  |          x\n'
                '  |\n'
                '  |          y\n'
                '  |-- k -> abc\\t\n'
            ))

    def test_row_width_counts_escapes(self) -> None:
        """A row's width counts the characters written, each escape's included, and ``check_newline`` counts a string
        so, so one whose escaped text passes the width goes on rows of its own (#370)."""
        null = '\\u0000'
        self.assertEqual(self.dump({'k': 'a\x00' + 'b' * 41, '40': '\x00' * 6 + 'abcd', '41': '\x00' * 6 + 'abcde'}), (
            'x\n'
            '  |-- k\n'
            f'  |     |--> a{null}{"b" * 33}\n'
            f'  |          {"b" * 8}\n'
            f'  |-- 40 -> {null * 6}abcd\n'
            '  |-- 41\n'
            f'        |--> {null * 6}abcd\n'
            '             e\n'
        ))
        self.assertFalse(dictdumper.Tree.check_newline('\x00' * 6 + 'abcd'))
        self.assertTrue(dictdumper.Tree.check_newline('\x00' * 6 + 'abcde'))
        self.assertTrue(dictdumper.Tree.check_newline('\t' * 3, width=5))
        self.assertFalse(dictdumper.Tree.check_newline('\U000e0041', width=10))
        self.assertTrue(dictdumper.Tree.check_newline('\U000e0041', width=9))

    def test_escapes_never_cut(self) -> None:
        """At any width a row ends outside an escape, one starting a word included, and passes the width only where it
        is one escape, with the combining marks after it, longer than a row, so a mark after an escape stays with it
        (#355, #370)."""
        value = 'ab\x00c\x08\U000e0041de\u200b\u0301f'
        for case, word, units in (
                ('inside a word', value,
                 ['a', 'b', '\\u0000', 'c', '\\b', '\\U000e0041', 'd', 'e', '\\u200b\u0301', 'f']),
                ('starting a word', '\x1b[1mab\t\x1b[0mcd',
                 ['\\u001b', '[', '1', 'm', 'a', 'b', '\\t', '\\u001b', '[', '0', 'm', 'c', 'd'])):
            ends = set(itertools.accumulate(map(len, units)))
            for width in range(1, 16):
                with self.subTest(case=case, width=width):
                    rows = [row[13:] for row in self.dump({'k': word}, width=width).split('\n')[2:-1]]
                    self.assertEqual(''.join(rows), ''.join(units))
                    self.assertLessEqual(set(itertools.accumulate(map(len, rows))), ends)
                    self.assertEqual([row for row in rows if len(row) > width and row not in units], [])
        self.assertEqual(self.dump({'k': value}, width=6), (
            'x\n'
            '  |-- k\n'
            '        |--> ab\n'
            '             \\u0000\n'
            '             c\\b\n'
            '             \\U000e0041\n'
            '             de\n'
            '             \\u200b\u0301\n'
            '             f\n'
        ))
        self.assertEqual(self.dump({'k': 'x' * 36 + ' \x1b' + 'y' * 40}), (
            'x\n'
            '  |-- k\n'
            f'        |--> {"x" * 36}\n'
            f'             \\u001b{"y" * 34}\n'
            f'             {"y" * 6}\n'
        ))

    def test_long_word_cut_in_linear_time(self) -> None:
        """A word longer than a row is cut without copying the rest of it for each row: what each cut puts on its row
        and leaves for the next comes to about the word's length, where a copy per row would come to its square over
        twice the width (#370)."""
        cut, copied = _Wrapper._handle_long_word, []

        def counted(wrapper: _Wrapper, chunks: list[str], line: list[str], length: int, width: int) -> None:
            held = len(line)
            cut(wrapper, chunks, line, length, width)
            copied.append(sum(map(str.__len__, line[held:])) + (str.__len__(chunks[-1]) if chunks else 0))

        with mock.patch.object(_Wrapper, '_handle_long_word', counted):
            for case, value, size in (('word', 'a' * 20_000, 20_000), ('escapes', '\x1b' * 5_000, 30_000),
                                      ('hyphens', '12-' * 7_000, 21_000)):
                with self.subTest(case=case):
                    copied.clear()
                    self.dump({'k': value})
                    self.assertGreater(len(copied), 100)
                    self.assertLess(sum(copied), 2 * size)

    def test_regional_indicators_scanned_in_linear_time(self) -> None:
        """A cut inside a run of regional indicators reads back no further than the start of the row it cuts, so the
        characters the cuts read come to a few times the word's length, where reading back to the word's start would
        come to its square over twice the width (#370)."""
        reads: list[object] = []

        class Counted(str):
            def __getitem__(self, key: SupportsIndex | slice) -> str:
                reads.append(key)
                return super().__getitem__(key)

        def counted(text: str, index: int, start: int = 0) -> bool:
            return _continues(Counted(text), index, start)

        size = 20_000
        with mock.patch(f'{_Wrapper.__module__}._continues', counted):
            self.dump({'k': '\U0001F1E6' * size})
        self.assertGreater(len(reads), 100)
        self.assertLess(len(reads), 4 * size)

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

    def test_registered_nan_and_infinity_respelt(self) -> None:
        """A value of a type a subclass registers to the number writer that ``math.isnan`` finds NaN or ``math.isinf``
        infinite is spelt ``NaN``, ``Infinity`` or ``-Infinity``, as a ``float`` is, and then escaped, as
        ``'nan\\x1b'`` is written ``NaN\\u001b``, on a key's row and in a list (#508)."""
        class Number:
            def __init__(self, value: float, text: str = '') -> None:
                self.value, self.text = value, text

            def __float__(self) -> float:
                return self.value

            def __str__(self) -> str:
                return self.text or repr(self.value)

        class Numbers(dictdumper.Tree):
            __type__ = {Number: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        nan, inf = float('nan'), float('inf')
        for value, text in ((Number(nan), 'NaN'), (Number(inf), 'Infinity'), (Number(-inf), '-Infinity'),
                            (Number(nan, 'nan\x1b'), 'NaN\\u001b')):
            with self.subTest(text=text):
                Numbers(path)({'k': value, 'items': [value]}, name='x')
                self.assertEqual(read_text(path), f'x\n  |-- k -> {text}\n  |-- items\n        |--> {text}\n')

    def test_registered_number_keeps_its_text(self) -> None:
        """A value of a type a subclass registers to the number writer keeps its text where ``math.isnan`` and
        ``math.isinf`` refuse it, as a ``dict``, ``Decimal('sNaN')`` and a ``Fraction`` too large for a float make them
        raise ``TypeError``, ``ValueError`` and ``OverflowError``, or find it finite, though its text holds ``nan``,
        whatever its ``__format__`` gives (#523); a
        NaN keeps an escape its written text holds, as the ``\\n`` of ``'\\nan'``, since its text is respelt before it
        is escaped; an ``int`` keeps its digits, a ``float`` and a ``complex`` their spelling, and a ``bytearray`` its
        own text, as only the bytes writer takes one as a ``bytes``, on a key's row and in a list (#140, #481, #507,
        #508)."""
        class Mapping(dict):
            pass

        class Nano:
            def __float__(self) -> float:
                return 1.0

            def __str__(self) -> str:
                return 'nano'

            def __format__(self, spec: str) -> str:
                return 'FORMATTED'

        class LineFed:
            def __float__(self) -> float:
                return float('nan')

            def __str__(self) -> str:
                return '\nan'

        class Numbers(dictdumper.Tree):
            __type__ = {Mapping: '_append_number', decimal.Decimal: '_append_number', Nano: '_append_number',
                        fractions.Fraction: '_append_number', LineFed: '_append_number', bytearray: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        nan = float('nan')
        for value, text in ((Mapping(banana=1), "{'banana': 1}"), (decimal.Decimal('sNaN'), 'sNaN'), (Nano(), 'nano'),
                            (fractions.Fraction(10 ** 400), str(10 ** 400)), (LineFed(), '\\nan'),
                            (10 ** 400, str(10 ** 400)), (nan, 'NaN'), (complex(nan, nan), '(NaN+NaNj)'),
                            (bytearray(b'ab'), "bytearray(b'ab')")):
            with self.subTest(type=type(value).__name__):
                Numbers(path)({'k': value, 'items': [value]}, name='x')
                self.assertEqual(read_text(path), f'x\n  |-- k -> {text}\n  |-- items\n        |--> {text}\n')

    def test_registered_empty_number_text_is_nil(self) -> None:
        """A value of a type a subclass registers to the number writer whose text is empty is written ``NIL``, as an
        empty ``str`` is, on its key's row, under an empty key, nested and in a list: one ``math.isnan`` takes, finite,
        NaN or infinite, one it refuses, as a ``str`` subclass, and one whose ``__float__`` raises
        ``ZeroDivisionError``, which ``math.isnan`` passes on, since an empty text is not respelt (#537)."""
        class Digits(str):
            pass

        class Blank:
            def __init__(self, value: float | ZeroDivisionError) -> None:
                self.value = value

            def __float__(self) -> float:
                if isinstance(self.value, ZeroDivisionError):
                    raise self.value
                return self.value

            def __str__(self) -> str:
                return ''

        class Numbers(dictdumper.Tree):
            __type__ = {Digits: '_append_number', Blank: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.txt')
        nan, inf = float('nan'), float('inf')
        for case, value in (('finite', Blank(1.0)), ('NaN', Blank(nan)), ('infinite', Blank(-inf)),
                            ('str subclass', Digits('')), ('__float__ raises', Blank(ZeroDivisionError()))):
            with self.subTest(case=case):
                Numbers(path)({'k': value, '': value, 'n': {'k': value}, 'items': [value]}, name='x')
                self.assertEqual(read_text(path), (
                    'x\n'
                    '  |-- k -> NIL\n'
                    '  |--  -> NIL\n'
                    '  |-- n\n'
                    '  |     |-- k -> NIL\n'
                    '  |-- items\n'
                    '        |--> NIL\n'
                ))

    def test_dates(self) -> None:
        """Dates and times are written as their ISO 8601 text."""
        for value in (datetime.date(2020, 1, 31),
                      datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
                      datetime.time(20, 15)):
            with self.subTest(value=value):
                self.assertEqual(self.dump({'d': value}), f'x\n  |-- d -> {value.isoformat()}\n')

    def test_date_text_written_as_a_string(self) -> None:
        """A date, a datetime and a time whose ``isoformat()`` holds a quote, a backslash or a control character write
        the rows a string of that text does, on its key's row, in a list and in a branch: escaped, and a line feed
        starting a row (#141, #444)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for case, text in DATE_TEXTS.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    files = []
                    for item in (value, text):
                        dictdumper.Tree(path)({'d': item, 'l': [item, item], 'b': {'n': item}}, name='x')
                        files.append(read_raw(path))
                    self.assertEqual(files[0], files[1])
                    self.assertTrue(all(char.isprintable() for char in files[0].replace('\n', '')))

    def test_dates_whole_at_any_width(self) -> None:
        """A date is written whole on its key's row whatever the width, as a number is, since the width puts only a
        string on rows of its own: a date's text goes there only for a line feed, and is then cut as a string's
        (#444)."""
        for value in (datetime.datetime(2020, 1, 31, 20, 15, 10), *dated('at "noon" \x1b[31mred')):
            with self.subTest(value=value):
                self.assertFalse(dictdumper.Tree.check_newline(value, width=1))
                self.assertEqual(self.dump({'d': value}, width=5), f'x\n  |-- d -> {written(value.isoformat())}\n')
        for value in dated('a\nb'):
            with self.subTest(value=value):
                self.assertTrue(dictdumper.Tree.check_newline(value, width=40))

    def test_date_keys_and_names_escaped(self) -> None:
        """Such a date as a key at any depth or a block name is spelt by its ``str()``, its ``isoformat()``, and
        escaped as a string key is, its line feed included (#444)."""
        path = os.path.join(self.tmpdir, 'out.txt')
        for case, text in DATE_TEXTS.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    files = []
                    for item in (value, text):
                        dictdumper.Tree(path)({item: {item: 1}}, name=item)
                        files.append(read_raw(path))
                    self.assertEqual(files[0], files[1])
                    self.assertEqual(files[0].count('\n'), 3)
                    self.assertTrue(all(char.isprintable() for char in files[0].replace('\n', '')))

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


class TestIndent(unittest.TestCase):
    """``indent``, the context a branch's indentation is held in."""

    def test_branch_template_by_default(self) -> None:
        """``indent`` pushes ``TEMP_BRANCH``, or ``TEMP_SPACES`` given ``branch=False``, and pops it on exit."""
        ctx = ['x']
        with indent(ctx):
            self.assertEqual(ctx, ['x', TEMP_BRANCH])
        self.assertEqual(ctx, ['x'])
        with indent(ctx, branch=False):
            self.assertEqual(ctx, ['x', TEMP_SPACES])
        self.assertEqual(ctx, ['x'])

    def test_a_body_that_raises_pops_the_template(self) -> None:
        """A body that raises leaves the context as it was, and its exception propagates (#402)."""
        class _Interrupt(BaseException):
            """Not an ``Exception``, as ``KeyboardInterrupt`` is not."""

        for branch, template in ((True, TEMP_BRANCH), (False, TEMP_SPACES)):
            for kind in (ValueError, _Interrupt):
                with self.subTest(branch=branch, kind=kind.__name__):
                    ctx = ['x', TEMP_BRANCH, TEMP_SPACES]
                    error = kind(branch)
                    with self.assertRaises(kind) as raised:
                        with indent(ctx, branch=branch):
                            self.assertEqual(ctx, ['x', TEMP_BRANCH, TEMP_SPACES, template])
                            raise error
                    self.assertIs(raised.exception, error)
                    self.assertEqual(ctx, ['x', TEMP_BRANCH, TEMP_SPACES])


if __name__ == '__main__':
    unittest.main()
