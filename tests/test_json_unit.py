"""``JSON`` output, read back with ``json``.

The golden files pin the exact text. Every other case that reads the file
compares values, so it holds for any equivalent layout, except those whose
point is the written text, which assert it and the ``"key": value`` spelling of
the pair around it:

* ``test_bool_is_not_a_number``: ``true`` and ``false``, which compare equal to
  ``1`` and ``0``, one inside the inline array ``[ true, 1 ]``;
* ``test_astral_text``: surrogate pairs, which read back as the characters they
  spell, one inside an inline array (#137);
* ``test_mixin_values`` and ``test_huge_ints``: a mixin member and a huge int as
  ``json.dumps`` writes them (#248, #255);
* ``test_date_text_escaped``: a date's ``isoformat()`` escaped as a string's,
  which ``json`` reads raw for a C1 or a bidi control (#444);
* ``test_array_of_arrays_is_inline``: the whole file, tabs included;
* ``test_frozendict_written_as_a_dict`` and
  ``test_frozendict_keeps_the_format_writer``: the file a frozendict gives, on
  ``JSON`` and on a subclass replacing the dict entry, against the file
  ``JSON`` writes for the same dict (#584).

"""

from __future__ import annotations

import collections
import datetime
import decimal
import enum
import json
import math
import os
import sys
import unittest
from collections.abc import Iterator

import dictdumper
from dictdumper.utilities.escape import encode_string
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, CONTAINERS, DICT_SHAPES, FROZENDICT, IPV6_ADDRESS, MIXIN_MEMBERS, NO_FROZENDICT,
                            NO_SENTINEL, OWN_TEXT_KEYS, ROUND_TRIP, SENTINEL, TYPE_MIXIN_MEMBERS, Amount, Odd, OddPair,
                            Pair, Part, Place, Real, Span, Whole, check_golden, dict_entry_replaced, keyless_zone,
                            load_json, make_tempdir, read_text, rebuild, written_alike)

#: Strings only JSON carries: control characters, lone surrogates, and non-ASCII text.
JSON_STRINGS = {
    'controls': 'nul\x00 bs\b ff\f cr\r vt\x0b us\x1f del\x7f',
    'separators': 'ls\u2028 ps\u2029',
    'lone_surrogates': 'hi\ud800 hi\udbff lo\udc00 lo\udfff',
    'latin': 'café',
    'cjk': '中文',
    'symbol': '☃',
    'bmp_last': '\uffff',
    'astral': 'first\U00010000 emoji\U0001F600 last\U0010FFFF',
}

#: What the ``isoformat()`` of ``dated``'s subclasses returns, each holding a character a string's writer
#: escapes (#444).
DATE_TEXTS = {
    'quote': 'at "noon"',
    'backslash': 'a\\nb',
    'line_feed': 'line1\nline2',
    'carriage_return': 'line1\rline2',
    'escape': '\x1b[31mred',
    'c1_control': 'a\x85b',
    'bidi_control': 'a\u202eb',
    'tab': 'a\tb',
    'all': 'at "noon"\\\n\r\x1b[31m\x85\u202e\t',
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


class TestJSONFile(unittest.TestCase):
    """The file a ``JSON`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.json')

    def test_golden_files(self) -> None:
        """Each call leaves the file equal to its golden file."""
        check_golden(self, 'json')

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.JSON(self.path)
        self.assertEqual(dumper.kind, 'json')
        self.assertEqual(dumper.filename, self.path)

    def test_new_file_is_an_empty_object(self) -> None:
        dictdumper.JSON(self.path)
        self.assertEqual(load_json(self.path), {})

    def test_every_call_keeps_the_file_valid(self) -> None:
        """Each call appends one member, and the file parses after every call."""
        dumper = dictdumper.JSON(self.path)
        expected = {}
        for name, value in (('first', {'a': 1}), ('second', {}), ('third', {'b': [1, {'c': None}]})):
            dumper(value, name=name)
            expected[name] = value
            with self.subTest(name=name):
                report = load_json(self.path)
                self.assertEqual(report, expected)
                self.assertEqual(list(report), list(expected))

    def test_call_returns_the_dumper(self) -> None:
        dumper = dictdumper.JSON(self.path)
        self.assertIs(dumper({'a': 1}, name='a')({'b': 2}, name='b'), dumper)
        self.assertEqual(load_json(self.path), {'a': {'a': 1}, 'b': {'b': 2}})

    def test_escape(self) -> None:
        """Mapping keys and block names are escaped like string values (#121)."""
        dumper = dictdumper.JSON(self.path)
        dumper({
            'quote"key': 'quote"value',
            'back\\slash': 'back\\slash',
            'amp&key': 'lt<gt>value',
            'nested': {'tab\tkey': 'tab\tvalue'},
        }, name='esc"ape')
        dumper({b'\x20\x21\x22\x23': 'client random'}, name='bytes')

        report = load_json(self.path)
        self.assertEqual(sorted(report), ['bytes', 'esc"ape'])
        self.assertEqual(report['esc"ape'], {
            'quote"key': 'quote"value',
            'back\\slash': 'back\\slash',
            'amp&key': 'lt<gt>value',
            'nested': {'tab\tkey': 'tab\tvalue'},
        })
        # a non-string key is written as its str(), here a bytes repr holding a quote
        self.assertEqual(report['bytes'], {str(b'\x20\x21\x22\x23'): 'client random'})

    def test_non_string_keys(self) -> None:
        dictdumper.JSON(self.path)({1: 'int', 2.5: 'float', None: 'none'}, name='keys')
        self.assertEqual(load_json(self.path), {'keys': {'1': 'int', '2.5': 'float', 'None': 'none'}})

    def test_mixin_keys_and_names(self) -> None:
        """A str- or number-mixin member as a key or a block name is written as ``json.dumps`` writes it (#248)."""
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                (text,) = json.loads(json.dumps({member: 0}))
                dictdumper.JSON(self.path)({member: {member: [{member: 0}]}}, name=member)
                self.assertEqual(load_json(self.path), {text: {text: {text: [{text: 0}]}}})

    def test_number_subclass_keys(self) -> None:
        """A number subclass key, a complex-mixin member's included, is written as its number (#248)."""
        dictdumper.JSON(self.path)({Whole(7): 'int', Part(2.5): 'float', Pair.A: 'pair', True: 'bool'}, name='keys')
        self.assertEqual(load_json(self.path), {'keys': {'7': 'int', '2.5': 'float', '(1+2j)': 'pair', 'True': 'bool'}})

    def test_non_finite_keys_and_names(self) -> None:
        """A NaN or infinite key or block name is spelt ``nan``, ``inf`` or ``-inf``, not as ``json.dumps`` spells it
        (#316)."""
        dictdumper.JSON(self.path)({math.nan: 1, Part('inf'): 2, -math.inf: 3}, name=math.nan)
        self.assertEqual(load_json(self.path), {'nan': {'nan': 1, 'inf': 2, '-inf': 3}})

    def test_type_mixin_keys_and_names(self) -> None:
        """A member mixing in a type that is no str or number is a key or block name as its type's ``str()`` (#256)."""
        for case, (member, text) in TYPE_MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                dictdumper.JSON(self.path)({member: {member: [{member: 0}]}}, name=member)
                self.assertEqual(load_json(self.path), {text: {text: {text: [{text: 0}]}}})

    def test_own_text_keys_and_names(self) -> None:
        """A plain member, one whose mixin has no ``__str__``, and another subclass keep their ``str()`` (#256)."""
        for case, (key, text) in OWN_TEXT_KEYS.items():
            with self.subTest(case=case):
                dictdumper.JSON(self.path)({key: 0}, name=key)
                self.assertEqual(load_json(self.path), {text: {text: 0}})

    def test_astral_text(self) -> None:
        """Keys, values and block names above U+FFFF are written as surrogate pairs (#137)."""
        value = {'\U0001F600': '\U0001F600', 'nested': {'key\U00010000': ['\U0010FFFF']}}
        dictdumper.JSON(self.path)(value, name='name\U0001F600')

        text = read_text(self.path)
        self.assertTrue(text.isascii())
        self.assertIn('"name\\ud83d\\ude00": ', text)
        self.assertIn('"\\ud83d\\ude00": "\\ud83d\\ude00"', text)
        self.assertIn('"key\\ud800\\udc00": [ "\\udbff\\udfff" ]', text)
        self.assertEqual(load_json(self.path), {'name\U0001F600': value})


class TestJSONValues(unittest.TestCase):
    """How each supported type is written."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, value: object) -> object:
        """Dump ``{'v': value}`` to a fresh file and return what ``json`` reads back as ``v``."""
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({'v': value}, name='block')
        return load_json(path)['block']['v']

    def test_round_trip(self) -> None:
        """Values JSON carries natively load back equal, with their types and key order."""
        cases = dict(ROUND_TRIP, none=None, **JSON_STRINGS)
        cases['none_in_containers'] = {'a': None, 'b': [None, 1, None]}
        for case, value in cases.items():
            with self.subTest(case=case):
                loaded = self.dump(value)
                self.assertEqual(loaded, value)
                self.assertEqual(repr(loaded), repr(value))

    def test_round_trip_in_one_block(self) -> None:
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)(ROUND_TRIP, name='corpus')
        loaded = load_json(path)['corpus']
        self.assertEqual(loaded, ROUND_TRIP)
        self.assertEqual(repr(loaded), repr(ROUND_TRIP))

    def test_bool_is_not_a_number(self) -> None:
        """``bool`` is matched before ``int``, its base class."""
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({'yes': True, 'no': False, 'list': [True, 1]}, name='flags')
        text = read_text(path)
        self.assertIn('"yes": true', text)
        self.assertIn('"no": false', text)
        self.assertIn('[ true, 1 ]', text)
        self.assertIs(load_json(path)['flags']['yes'], True)

    def test_array_of_arrays_is_inline(self) -> None:
        """Only an array holding a value written as an object, save a NaN or infinite float, puts each item on a row
        of its own, so one holding arrays alone is inline."""
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({'a': [[1, 2], [3]]}, name='x')
        self.assertEqual(read_text(path), '{\n\t"x": {\n\t\t"a": [ [ 1, 2 ], [ 3 ] ]\n\t}\n}')

    def test_subclasses_dispatch_as_their_base(self) -> None:
        class Text(str):
            pass

        class Number(int):
            pass

        class Mapping(dict):
            pass

        class Sequence(list):
            pass

        self.assertEqual(self.dump(Text('text')), 'text')
        self.assertEqual(self.dump(Number(7)), 7)
        self.assertEqual(self.dump(Mapping(a=1)), {'a': 1})
        self.assertEqual(self.dump(Sequence([1, 2])), [1, 2])

    def test_str_subclass_values_by_their_characters(self) -> None:
        """A ``str`` subclass value is written by its characters, whatever methods it overrides, as its key and the
        block name are (#474)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

        text = Iterating('a"b\n')
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({'v': text, text: 'key', 'items': [text]}, name=text)
        self.assertEqual(load_json(path), {'a"b\n': {'v': 'a"b\n', 'a"b\n': 'key', 'items': ['a"b\n']}})

    def test_empty_values(self) -> None:
        for value, expected in (({}, {}), ([], []), ('', ''),
                                (b'', {'type': 'bytes', 'value': '', 'hex': ''})):
            with self.subTest(value=value):
                self.assertEqual(self.dump(value), expected)

    def test_bytes_like(self) -> None:
        """Bytes-like values become a record of their type, text and hex digits."""
        for value in (b'bytes', bytearray(b'bytes'), memoryview(b'bytes')):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(self.dump(value), {
                    'type': type(value).__name__,
                    'value': 'bytes',
                    'hex': '6279746573',
                })

    def test_undecodable_bytes(self) -> None:
        """Bytes that are not UTF-8 keep their hex digits, and their text gets U+FFFD."""
        self.assertEqual(self.dump(b'\xff\x00'), {'type': 'bytes', 'value': '\ufffd\x00', 'hex': 'ff00'})

    def test_bytes_subclass_values_by_their_bytes(self) -> None:
        """A ``bytes`` or ``bytearray`` subclass value's record holds the text and hex digits of its bytes, whatever
        methods it overrides, its own ``__bytes__``, ``hex()`` and ``decode()`` included (#478)."""
        class Overriding(bytes):
            def __bytes__(self) -> bytes:
                return b'zz'

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

            def decode(self, encoding: str = 'utf-8', errors: str = 'strict') -> str:
                return 'other'

        class OverridingArray(bytearray):
            def __bytes__(self) -> bytes:
                return b'zz'

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

            def decode(self, encoding: str = 'utf-8', errors: str = 'strict') -> str:
                return 'other'

        for value in (Overriding(b'ab'), OverridingArray(b'ab')):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(self.dump(value), {'type': type(value).__name__, 'value': 'ab', 'hex': '6162'})

    def test_buffer_overrides_by_their_bytes(self) -> None:
        """A ``bytes`` or ``bytearray`` subclass value's record holds the text and hex digits of its bytes, never
        those of its own ``__buffer__``, which CPython reads from 3.12 (PEP 688): on 3.11 the case pins nothing
        (#478)."""
        class Buffered(bytes):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class BufferedArray(bytearray):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        for value in (Buffered(b'ab'), BufferedArray(b'ab')):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(self.dump(value), {'type': type(value).__name__, 'value': 'ab', 'hex': '6162'})

    def test_tuple_and_sets(self) -> None:
        """Tuples and sets become a record of their type and items."""
        for value in ((1, 'two'), {3}, frozenset({4}), ()):
            with self.subTest(value=value):
                self.assertEqual(self.dump(value), {'type': type(value).__name__, 'value': list(value)})

    def test_nested_tuple(self) -> None:
        self.assertEqual(self.dump((1, (2,))), {
            'type': 'tuple',
            'value': [1, {'type': 'tuple', 'value': [2]}],
        })

    def test_nan_and_infinity(self) -> None:
        """Non-finite floats, which JSON has no literal for, become a record."""
        for value, number in ((float('nan'), 'NaN'), (float('inf'), 'Infinity'), (float('-inf'), '-Infinity')):
            with self.subTest(number=number):
                record = {'type': 'float', 'value': None, 'number': number}
                self.assertEqual(self.dump(value), record)
                self.assertEqual(self.dump([value]), [record])

    def test_mixin_values(self) -> None:
        """A str- or number-mixin member is written as its value, as ``json.dumps`` writes it (#248)."""
        path = os.path.join(self.tmpdir, 'out.json')
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                dictdumper.JSON(path)({'v': member}, name='block')
                self.assertIn(f'"v": {json.dumps(member)}\n', read_text(path))
                self.assertEqual(repr(load_json(path)['block']['v']), repr(member.value))

    def test_non_finite_mixin_values(self) -> None:
        """A float-mixin member that is NaN or infinite is a float's record, its number spelt as a float's (#248)."""
        for member, number in ((Real.NAN, 'NaN'), (Real.NEG_INF, '-Infinity')):
            with self.subTest(member=member.name):
                self.assertEqual(self.dump(member), {'type': 'Real', 'value': None, 'number': number})

    def test_number_subclass_values(self) -> None:
        """A number subclass is written as its number, not by its own ``str()`` (#248)."""
        self.assertEqual(repr(self.dump([Whole(7), Part(2.5)])), repr([7, 2.5]))

    def test_huge_ints(self) -> None:
        """An int too large for a float, an int-mixin member's included, is written by its digits (#255)."""
        class Huge(int, enum.Enum):
            BIG = 10**400

        path = os.path.join(self.tmpdir, 'out.json')
        for case, value in (('int', 10**400), ('negative', -10**400), ('subclass', Whole(10**400)),
                            ('int_mixin', Huge.BIG)):
            with self.subTest(case=case):
                dictdumper.JSON(path)({value: {'v': value, 'a': [value]}}, name=value)
                self.assertIn(f'"v": {json.dumps(value)},', read_text(path))
                text = str(int(value))
                self.assertEqual(load_json(path), {text: {text: {'v': int(value), 'a': [int(value)]}}})

    def test_type_mixin_records(self) -> None:
        """A member mixing in a recorded type is its type's record, its ``value`` its type's ``str()`` (#256)."""
        self.assertEqual(self.dump(Span.A), {'type': 'Span', 'value': '0:00:01', 'days': 0, 'seconds': 1,
                                             'microseconds': 0})
        self.assertEqual(self.dump(Amount.A), {'type': 'Amount', 'value': '1.50'})
        self.assertEqual(self.dump(Place.A), {'type': 'Place', 'value': '/a'})
        self.assertEqual(self.dump(Pair.A), {'type': 'Pair', 'value': '(1+2j)', 'real': 1.0, 'imag': 2.0})

    def test_subclass_records_keep_their_str(self) -> None:
        """A recorded subclass that is no member keeps its own ``str()`` as its record's ``value`` (#256)."""
        self.assertEqual(self.dump(Odd('1.5')), {'type': 'Odd', 'value': 'other'})
        self.assertEqual(self.dump(OddPair(1, 2)), {'type': 'OddPair', 'value': 'other', 'real': 1.0, 'imag': 2.0})

    def test_number_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the number writer is written by its ``str()``, whatever its ``__format__``
        gives."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return '0'

        class Decimals(dictdumper.JSON):
            __type__ = {decimal.Decimal: '_append_number'}

        path = os.path.join(self.tmpdir, 'out.json')
        Decimals(path)({'d': decimal.Decimal('1.5'), 'f': Formatted('2.5')}, name='block')
        self.assertEqual(load_json(path), {'block': {'d': 1.5, 'f': 2.5}})

    def test_key_str_by_its_characters(self) -> None:
        """A key at any depth and a block name whose ``str()`` is a ``str`` subclass are written by its characters,
        whatever methods it overrides (#477)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

        class Key:
            def __str__(self) -> str:
                return Iterating('k"y')

        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({Key(): 'v', 'items': [{Key(): 'w'}]}, name=Key())
        self.assertEqual(load_json(path), {'k"y': {'k"y': 'v', 'items': [{'k"y': 'w'}]}})

    def test_registered_str_by_its_characters(self) -> None:
        """A value of a type a subclass registers to the string writer, whose ``str()`` is a ``str`` subclass, is
        written by its characters, whatever methods it overrides (#477)."""
        class Iterating(str):
            def __iter__(self) -> Iterator[str]:
                return iter('XY')

        class Spelt(decimal.Decimal):
            def __str__(self) -> str:
                return Iterating('1.5')

        class Decimals(dictdumper.JSON):
            __type__ = {Spelt: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.json')
        Decimals(path)({'d': Spelt('1.5')}, name='block')
        self.assertEqual(load_json(path), {'block': {'d': '1.5'}})

    def test_key_str_by_its_characters_not_its_str(self) -> None:
        """A key at any depth and a block name whose ``str()`` is a ``str`` subclass with a ``str()`` of other text are
        written by its characters (#477)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Key:
            def __str__(self) -> str:
                return Renamed('key')

        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({Key(): 'v', 'items': [{Key(): 'w'}]}, name=Key())
        self.assertEqual(load_json(path), {'key': {'key': 'v', 'items': [{'key': 'w'}]}})

    def test_dates(self) -> None:
        """Dates and times are written as their ISO 8601 text."""
        for value in (datetime.date(2020, 1, 31),
                      datetime.datetime(2020, 1, 31, 20, 15, 10),
                      datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
                      datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=datetime.timezone.utc),
                      datetime.time(20, 15, 10, 163010)):
            with self.subTest(value=value):
                self.assertEqual(self.dump(value), value.isoformat())

    def test_date_text_escaped(self) -> None:
        """A date, a datetime and a time whose ``isoformat()`` holds a quote, a backslash or a control character are
        written as a string of that text is, which ``json`` reads back as the text (#444)."""
        path = os.path.join(self.tmpdir, 'out.json')
        for case, text in DATE_TEXTS.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    dictdumper.JSON(path)({'v': value, 'l': [value]}, name='block')
                    self.assertEqual(load_json(path), {'block': {'v': text, 'l': [text]}})
                    written = read_text(path)
                    dictdumper.JSON(path)({'v': text, 'l': [text]}, name='block')
                    self.assertEqual(written, read_text(path))

    def test_date_keys_and_names_escaped(self) -> None:
        """Such a date as a key at any depth or a block name is spelt by its ``str()``, its ``isoformat()``, and escaped
        as a string key is (#444)."""
        path = os.path.join(self.tmpdir, 'out.json')
        for case, text in DATE_TEXTS.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    dictdumper.JSON(path)({value: {value: 1}}, name=value)
                    self.assertEqual(load_json(path), {text: {text: {text: 1}}})

    def test_date_isoformat_not_a_str_by_its_str(self) -> None:
        """A date or a time whose ``isoformat()`` is no ``str``, such as an ``int`` or ``bytes``, is written as a string
        of its ``str()``, whatever its ``__format__`` gives (#444, #518)."""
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

        path = os.path.join(self.tmpdir, 'out.json')
        for result, text in ((20201231, '20201231'), (b'2020-12-31', "b'2020-12-31'"), (Formatted(), '2020-12-31')):
            for value in made(result):
                with self.subTest(result=result, type=type(value).__mro__[1].__name__):
                    dictdumper.JSON(path)({'v': value, 'l': [value]}, name='block')
                    self.assertEqual(load_json(path), {'block': {'v': text, 'l': [text]}})

    def test_records_round_trip(self) -> None:
        """A type JSON has no form for is a record, which rebuilds it (#151)."""
        for case, value in dict(ATOMS, **CONTAINERS).items():
            with self.subTest(case=case):
                rebuilt = rebuild(self.dump(value))
                self.assertIs(type(rebuilt), type(value))
                self.assertEqual(repr(rebuilt), repr(value))

    def test_records(self) -> None:
        """A record holds the value's type, its text or items, and the fields its text does not carry (#151)."""
        offset = {'type': 'timedelta', 'value': '8:00:00', 'days': 0, 'seconds': 28800, 'microseconds': 0}
        # NOTE: a combined flag has a name from Python 3.11, and ``None`` before it (#639).
        flag = 'READ|WRITE' if sys.version_info >= (3, 11) else None
        for case, record in (
            ('complex', {'type': 'complex', 'value': '(1+2j)', 'real': 1.0, 'imag': 2.0}),
            ('range', {'type': 'range', 'value': 'range(1, 10, 2)', 'start': 1, 'stop': 10, 'step': 2}),
            ('open_slice', {'type': 'slice', 'value': 'slice(None, 5, None)', 'start': None, 'stop': 5, 'step': None}),
            ('ellipsis', {'type': 'ellipsis', 'value': 'Ellipsis'}),
            ('not_implemented', {'type': 'NotImplementedType', 'value': 'NotImplemented'}),
            ('timedelta', {'type': 'timedelta', 'value': '-1 day, 0:00:02.000003',
                           'days': -1, 'seconds': 2, 'microseconds': 3}),
            ('timezone', {'type': 'timezone', 'value': 'UTC+08:00', 'offset': offset}),
            ('zoneinfo', {'type': 'ZoneInfo', 'value': 'UTC'}),
            ('enum', {'type': 'Color', 'value': 1, 'name': 'RED'}),
            ('flag', {'type': 'Perm', 'value': 6, 'name': flag}),
            ('decimal', {'type': 'Decimal', 'value': '1.50'}),
            ('fraction', {'type': 'Fraction', 'value': '-1/3'}),
            ('uuid', {'type': 'UUID', 'value': '00000000-0000-0000-0000-000000000001'}),
            ('pure_windows_path', {'type': 'PureWindowsPath', 'value': 'C:\\a\\b'}),
            ('ipv6_address', {'type': 'IPv6Address', 'value': IPV6_ADDRESS}),
            ('ipv4_interface', {'type': 'IPv4Interface', 'value': '192.0.2.1/24'}),
            ('deque', {'type': 'deque', 'value': [1, 'two'], 'maxlen': 3}),
            ('unbounded_deque', {'type': 'deque', 'value': [], 'maxlen': None}),
            ('namedtuple', {'type': 'Point', 'value': [1, {'type': 'tuple', 'value': [2]}]}),
            ('int_array', {'type': 'array', 'value': [1, -2], 'typecode': 'i'}),
            ('namespace', {'type': 'SimpleNamespace', 'value': {'a': 1, 'b': [None]}}),
        ):
            value = dict(ATOMS, **CONTAINERS)[case]
            with self.subTest(case=case):
                self.assertEqual(self.dump(value), record)

    def test_records_of_non_finite_floats(self) -> None:
        """A field holding NaN or infinity is the float's own record (#151)."""
        value = complex(float('nan'), float('-inf'))
        self.assertEqual(self.dump(value), {
            'type': 'complex', 'value': '(nan-infj)',
            'real': {'type': 'float', 'value': None, 'number': 'NaN'},
            'imag': {'type': 'float', 'value': None, 'number': '-Infinity'},
        })
        self.assertEqual(repr(rebuild(self.dump(value))), repr(value))

    def test_keyless_zone(self) -> None:
        """A zone read from a file has no key to record (#151)."""
        self.assertEqual(self.dump(keyless_zone()), {'type': 'ZoneInfo', 'value': None})

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth, in an array, which puts it on a row
        of its own, and as a block (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                self.assertEqual(*written_alike(dictdumper.JSON, self.tmpdir, value))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``JSON`` writes the same dict, which the subclass writes its own way (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.JSON, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)

    @unittest.skipIf(SENTINEL is None, NO_SENTINEL)
    def test_sentinel_record(self) -> None:
        """A sentinel is a record of its text, its repr, which is its name unless it was given a repr (#584)."""
        self.assertEqual(self.dump(ATOMS['sentinel']), {'type': 'sentinel', 'value': 'MISSING'})
        self.assertEqual(self.dump(ATOMS['sentinel_of_its_own_repr']), {'type': 'sentinel', 'value': '<unset>'})

    def test_unsupported_types(self) -> None:
        """A type no entry takes raises, naming it."""
        for value in (object(), collections.ChainMap(), int):
            with self.subTest(type=type(value).__name__):
                with self.assertRaises(DumperError) as context:
                    self.dump(value)
                self.assertIn(type(value).__name__, str(context.exception))


class TestEncodeString(unittest.TestCase):
    """``encode_string`` against ``json.dumps``, which escapes to ASCII by default."""

    def test_every_code_point(self) -> None:
        """Each plane is escaped exactly as ``json.dumps`` escapes it (#137)."""
        for plane in range(0x11):
            # U+0008 is left out: written as \u0008, where json.dumps writes \b.
            text = ''.join(chr(code) for code in range(plane << 16, (plane + 1) << 16) if code != 0x08)
            with self.subTest(plane=plane):
                self.assertEqual(encode_string(text), json.dumps(text)[1:-1])


if __name__ == '__main__':
    unittest.main()
