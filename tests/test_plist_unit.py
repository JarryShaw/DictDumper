"""``PLIST`` output, read back with ``plistlib``.

The golden files pin the exact text. Every other case that reads the file
compares values, so it holds for any equivalent layout, except those whose
point is the written text, which assert it:

* ``test_bool_is_not_a_number``: ``<true/>`` and ``<false/>``, not
  ``<integer>``, since ``True`` and ``False`` compare equal to ``1`` and ``0``;
* ``test_xml_legal_strings_stay_strings``: each ``<string>``, a carriage return
  spelt ``&#13;``, and, as in ``test_carriage_returns_are_kept``, no raw
  carriage return, which reads back as a line feed (#316);
* ``test_dates`` and the cases calling ``dump_date``: the ``<date>`` text
  (#122, #206);
* ``test_frozendict_written_as_a_dict`` and
  ``test_frozendict_keeps_the_format_writer``: the file a frozendict gives, on
  ``PLIST`` and on a subclass replacing the dict entry, against the file
  ``PLIST`` writes for the same dict (#584).

"""

from __future__ import annotations

import array
import collections
import datetime
import decimal
import enum
import fractions
import linecache
import math
import os
import plistlib
import re
import sys
import time
import unittest
import unittest.mock
import warnings
from typing import SupportsIndex

import dictdumper
import dictdumper.utilities.escape
from dictdumper.toolkit.plist import encode_none
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, CONTAINERS, DICT_SHAPES, FROZENDICT, MIXIN_MEMBERS, NO_FROZENDICT, OWN_TEXT_KEYS,
                            READS_BUFFER, ROUND_TRIP, TYPE_MIXIN_MEMBERS, UTC, Amount, Clock, Odd, OddPair, Pair, Part,
                            Place, Real, Self, Span, Whole, catch_warnings, check_golden, dict_entry_replaced,
                            enter_context, keyless_zone, load_plist, make_tempdir, read_text, rebuild, written_alike)

#: Values only PLIST carries natively.
PLIST_VALUES = {
    'data': b'\x00\xff binary',
    'empty_data': b'',
    'data_in_containers': {'a': [b'one', {'b': b'two'}]},
    'datetime': datetime.datetime(2020, 1, 31, 20, 15, 10),
    'datetime_in_list': [datetime.datetime(1999, 12, 31, 23, 59, 59)],
}

#: What ``None`` loads back as: PLIST has no null, so it is a typed record (#138).
NONE_RECORD = {'type': 'NoneType', 'value': 'None'}

#: Control characters XML 1.0 forbids: every C0 control but tab, line feed and carriage return.
XML_FORBIDDEN = [chr(code) for code in range(0x20) if chr(code) not in '\t\n\r']

#: The other code points XML 1.0 forbids, the surrogates by the ends of each half (#172).
XML_FORBIDDEN_NON_CONTROL = ['\ud800', '\udbff', '\udc00', '\udfff', '\ufffe', '\uffff']


def zone(hours: int, minutes: int = 0) -> datetime.timezone:
    """The fixed zone ``hours`` and ``minutes`` from UTC, negative west of it."""
    return datetime.timezone(datetime.timedelta(hours=hours, minutes=minutes))


class NoOffset(datetime.tzinfo):
    """A ``tzinfo`` giving no UTC offset, which leaves a ``datetime`` naive."""

    def utcoffset(self, dt: datetime.datetime | None) -> None:
        return None


class ClaimsOffset(datetime.datetime):
    """A ``datetime`` whose own ``utcoffset()`` gives an offset, whatever its ``tzinfo`` gives."""

    def utcoffset(self) -> datetime.timedelta:
        return datetime.timedelta(hours=5)


class DeniesOffset(datetime.datetime):
    """A ``datetime`` whose own ``utcoffset()`` gives none, whatever its ``tzinfo`` gives."""

    def utcoffset(self) -> None:
        return None


def is_xml_char(code: int) -> bool:
    """Whether the ``Char`` production of XML 1.0, section 2.2, admits code point ``code``."""
    return code in (0x9, 0xA, 0xD) or 0x20 <= code <= 0xD7FF or 0xE000 <= code <= 0xFFFD or 0x10000 <= code <= 0x10FFFF


class TestPLISTFile(unittest.TestCase):
    """The file a ``PLIST`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.plist')

    def test_golden_files(self) -> None:
        """Each call leaves the file equal to its golden file."""
        check_golden(self, 'plist')

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.PLIST(self.path)
        self.assertEqual(dumper.kind, 'plist')
        self.assertEqual(dumper.filename, self.path)

    def test_new_file_is_an_empty_dict(self) -> None:
        dictdumper.PLIST(self.path)
        self.assertEqual(load_plist(self.path), {})

    def test_every_call_keeps_the_file_valid(self) -> None:
        """Each call appends one entry, and the file parses after every call."""
        dumper = dictdumper.PLIST(self.path)
        expected = {}
        for name, value in (('first', {'a': 1}), ('second', {}), ('third', {'b': [1, {'c': b'd'}]})):
            dumper(value, name=name)
            expected[name] = value
            with self.subTest(name=name):
                report = load_plist(self.path)
                self.assertEqual(report, expected)
                self.assertEqual(list(report), list(expected))

    def test_call_returns_the_dumper(self) -> None:
        dumper = dictdumper.PLIST(self.path)
        self.assertIs(dumper({'a': 1}, name='a')({'b': 2}, name='b'), dumper)
        self.assertEqual(load_plist(self.path), {'a': {'a': 1}, 'b': {'b': 2}})

    def test_escape(self) -> None:
        """Mapping keys, block names and string values are escaped (#121)."""
        dumper = dictdumper.PLIST(self.path)
        dumper({
            'quote"key': 'quote"value',
            'back\\slash': 'back\\slash',
            'amp&key': 'lt<gt>value',
            'nested': {'tab\tkey': 'tab\tvalue'},
        }, name='esc&ape')
        dumper({b'\x20\x21\x22\x23': 'client random'}, name='bytes')

        report = load_plist(self.path)
        self.assertEqual(sorted(report), ['bytes', 'esc&ape'])
        self.assertEqual(report['esc&ape'], {
            'quote"key': 'quote"value',
            'back\\slash': 'back\\slash',
            'amp&key': 'lt<gt>value',
            'nested': {'tab\tkey': 'tab\tvalue'},
        })
        # a non-string key is written as its str(), here a bytes repr holding a quote
        self.assertEqual(report['bytes'], {str(b'\x20\x21\x22\x23'): 'client random'})

    def test_non_string_keys(self) -> None:
        dictdumper.PLIST(self.path)({1: 'int', 2.5: 'float'}, name='keys')
        self.assertEqual(load_plist(self.path), {'keys': {'1': 'int', '2.5': 'float'}})

    def test_mixin_keys_and_names(self) -> None:
        """A str- or number-mixin member as a ``<key>`` is written as its value, at any depth (#248)."""
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                text = str(member.value)
                dictdumper.PLIST(self.path)({member: {member: [{member: 0}]}}, name=member)
                self.assertEqual(load_plist(self.path), {text: {text: {text: [{text: 0}]}}})

    def test_number_subclass_keys(self) -> None:
        """A number subclass key, a complex-mixin member's included, is written as its number (#248)."""
        dictdumper.PLIST(self.path)({Whole(7): 'int', Part(2.5): 'float', Pair.A: 'pair', True: 'bool'}, name='keys')
        expected = {'7': 'int', '2.5': 'float', '(1+2j)': 'pair', 'True': 'bool'}
        self.assertEqual(load_plist(self.path), {'keys': expected})

    def test_type_mixin_keys_and_names(self) -> None:
        """A member mixing in a type that is no str or number is a ``<key>`` as its type's ``str()`` (#256)."""
        for case, (member, text) in TYPE_MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                dictdumper.PLIST(self.path)({member: {member: [{member: 0}]}}, name=member)
                self.assertEqual(load_plist(self.path), {text: {text: {text: [{text: 0}]}}})

    def test_own_text_keys_and_names(self) -> None:
        """A plain member, one whose mixin has no ``__str__``, and another subclass keep their ``str()`` (#256)."""
        for case, (key, text) in OWN_TEXT_KEYS.items():
            with self.subTest(case=case):
                dictdumper.PLIST(self.path)({key: 0}, name=key)
                self.assertEqual(load_plist(self.path), {text: {text: 0}})

    def dump_warnings(self, value: dict, name: str) -> list[warnings.WarningMessage]:
        """Dump ``value`` as block ``name`` to a fresh file and return the warnings issued."""
        with catch_warnings(record=True, action='always') as caught:
            dictdumper.PLIST(self.path)(value, name=name)
        return caught

    def test_forbidden_keys_are_escaped(self) -> None:
        """A key or block name XML cannot carry is written with ``\\uXXXX`` escapes, warning for each (#172)."""
        for char in XML_FORBIDDEN + XML_FORBIDDEN_NON_CONTROL:
            escape = f'\\u{ord(char):04x}'
            with self.subTest(char=char):
                caught = self.dump_warnings({f'a{char}b': {'list': [{char: 1}]}}, name=f'block{char}')
                self.assertEqual(load_plist(self.path), {f'block{escape}': {f'a{escape}b': {'list': [{escape: 1}]}}})
                self.assertEqual(len(caught), 3)
                for item, key in zip(caught, (f'block{char}', f'a{char}b', char)):
                    self.assertIs(item.category, UnicodeWarning)
                    self.assertEqual(str(item.message), f'PLIST key {key!r} holds a code point XML 1.0 forbids, '
                                                        f'written as {key.replace(char, escape)!r}')
                    # attributed to the dump call, however deep the key
                    self.assertEqual(item.filename, __file__)
                    self.assertEqual(linecache.getline(item.filename, item.lineno).strip(),
                                     'dictdumper.PLIST(self.path)(value, name=name)')

    def test_legal_keys_do_not_warn(self) -> None:
        """Keys XML can carry are written as given, with no warning."""
        keys = {'tab\t': 1, 'feed\n': 2, 'del\x7f': 3, 'bmp\ufffd': 4, 'astral\U0010ffff': 5}
        self.assertEqual(self.dump_warnings(keys, name='private\ue000'), [])
        self.assertEqual(load_plist(self.path), {'private\ue000': keys})

    def test_carriage_returns_are_kept(self) -> None:
        """A carriage return reads back in a string, a key and a block name, alone or before a line feed (#316)."""
        value = {'cr': 'a\rb', 'crlf': 'a\r\nb', 'c\rd': 1, 'e\r\nf': [{'g\rh': 'i\rj'}]}
        self.assertEqual(self.dump_warnings(value, name='n\rame'), [])
        self.assertEqual(load_plist(self.path), {'n\rame': value})
        with open(self.path, 'rb') as file:
            self.assertNotIn(b'\r', file.read())

    def test_escape_warning_as_error_keeps_the_file(self) -> None:
        """Under an ``error`` filter the escape raises, and the file keeps its earlier blocks."""
        dumper = dictdumper.PLIST(self.path)
        dumper({'a': 1}, name='kept')
        with catch_warnings(action='error', category=UnicodeWarning):
            with self.assertRaises(UnicodeWarning):
                dumper({'b\x00': 2}, name='dropped')
        self.assertEqual(load_plist(self.path), {'kept': {'a': 1}})


class TestEncodeXML(unittest.TestCase):
    """``escape.encode_xml`` on its own."""

    def test_references(self) -> None:
        """``&``, ``<`` and ``>`` are entity references, and a carriage return ``&#13;`` (#316)."""
        self.assertEqual(dictdumper.utilities.escape.encode_xml('&<>\r\n\t'), '&amp;&lt;&gt;&#13;\n\t')


class TestEscapeKey(unittest.TestCase):
    """``escape.escape_key`` on its own, as ``PLIST`` gives it only text."""

    def test_non_string_keys_are_their_str(self) -> None:
        """A key that is no ``str`` is escaped as its ``str()``, with no warning."""
        with catch_warnings(record=True, action='always') as caught:
            self.assertEqual(dictdumper.utilities.escape.escape_key(1), '1')
            self.assertEqual(dictdumper.utilities.escape.escape_key(b'<&>'), "b'&lt;&amp;&gt;'")
        self.assertEqual(caught, [])


class TestPLISTValues(unittest.TestCase):
    """How each supported type is written."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, value: object) -> object:
        """Dump ``{'v': value}`` to a fresh file and return what ``plistlib`` reads back as ``v``."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({'v': value}, name='block')
        return load_plist(path)['block']['v']

    def test_round_trip(self) -> None:
        """Values PLIST carries natively load back equal, with their types and key order."""
        for case, value in dict(ROUND_TRIP, **PLIST_VALUES).items():
            with self.subTest(case=case):
                loaded = self.dump(value)
                self.assertEqual(loaded, value)
                self.assertEqual(repr(loaded), repr(value))

    def test_round_trip_in_one_block(self) -> None:
        corpus = dict(ROUND_TRIP, **PLIST_VALUES)
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)(corpus, name='corpus')
        loaded = load_plist(path)['corpus']
        self.assertEqual(loaded, corpus)
        self.assertEqual(repr(loaded), repr(corpus))

    def test_bool_is_not_a_number(self) -> None:
        """``bool`` is matched before ``int``, its base class."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({'yes': True, 'no': False}, name='flags')
        text = read_text(path)
        self.assertIn('<true/>', text)
        self.assertIn('<false/>', text)
        self.assertNotIn('<integer>', text)
        self.assertIs(load_plist(path)['flags']['yes'], True)

    def test_subclasses_dispatch_as_their_base(self) -> None:
        class Text(str):
            pass

        class Number(int):
            pass

        class Mapping(dict):
            pass

        class Sequence(list):
            pass

        class Data(bytes):
            pass

        self.assertEqual(self.dump(Text('text')), 'text')
        self.assertEqual(self.dump(Number(7)), 7)
        self.assertEqual(self.dump(Mapping(a=1)), {'a': 1})
        self.assertEqual(self.dump(Sequence([1, 2])), [1, 2])
        self.assertEqual(self.dump(Data(b'data')), b'data')

    def test_str_subclass_values_by_their_characters(self) -> None:
        """A ``str`` subclass value is written by its characters, whatever methods it overrides, as its key and the
        block name are: one whose ``replace()`` escapes the text it inserts, as ``markupsafe.Markup``'s does, is
        escaped once, and one written as ``<data>`` holds its UTF-8 encoding (#474)."""
        class Escaping(str):
            def replace(self, old: str, new: str, count: SupportsIndex = -1) -> Self:
                return type(self)(str.replace(self, old, new.replace('&', '&amp;'), count))

            def encode(self, encoding: str = 'utf-8', errors: str = 'strict') -> bytes:
                return b'other'

        text = Escaping('Ann & Bob <b>')
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({'v': text, text: 'key', 'items': [text], 'data': Escaping('a\x00b')}, name=text)
        self.assertEqual(load_plist(path), {'Ann & Bob <b>': {
            'v': 'Ann & Bob <b>', 'Ann & Bob <b>': 'key', 'items': ['Ann & Bob <b>'], 'data': b'a\x00b',
        }})

    def test_string_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the string writer is written as a ``<string>`` of its ``str()``, as JSON's
        and Tree's string writers take it (#475)."""
        class Decimals(dictdumper.PLIST):
            __type__ = {decimal.Decimal: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.plist')
        Decimals(path)({'d': decimal.Decimal('1.5')}, name='x')
        self.assertEqual(load_plist(path), {'x': {'d': '1.5'}})

    def test_registered_str_by_its_characters(self) -> None:
        """A value of a type a subclass registers to the string writer, whose ``str()`` is a ``str`` subclass, is
        written by its characters, whatever methods it overrides: one written as ``<data>`` holds its UTF-8
        encoding (#477)."""
        class Encoding(str):
            def encode(self, encoding: str = 'utf-8', errors: str = 'strict') -> bytes:
                return b'other'

        class Spelt(decimal.Decimal):
            def __str__(self) -> str:
                return Encoding('a\x00b')

        class Decimals(dictdumper.PLIST):
            __type__ = {Spelt: '_append_string'}

        path = os.path.join(self.tmpdir, 'out.plist')
        Decimals(path)({'d': Spelt('1')}, name='x')
        self.assertEqual(load_plist(path), {'x': {'d': b'a\x00b'}})

    def test_key_str_by_its_characters_not_its_str(self) -> None:
        """A key and a block name whose ``str()`` is a ``str`` subclass with a ``str()`` of other text are written by
        its characters (#477)."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Key:
            def __str__(self) -> str:
                return Renamed('key')

        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({Key(): 'v'}, name=Key())
        self.assertEqual(load_plist(path), {'key': {'key': 'v'}})

    def test_empty_values(self) -> None:
        for value in ({}, [], '', b''):
            with self.subTest(value=value):
                self.assertEqual(self.dump(value), value)

    def test_bytes_like(self) -> None:
        """``bytes`` is ``<data>``; other bytes-like values become a record of their type and data."""
        self.assertEqual(self.dump(b'bytes'), b'bytes')
        for value in (bytearray(b'bytes'), memoryview(b'bytes')):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(self.dump(value), {'type': type(value).__name__, 'value': b'bytes'})

    def test_bytes_subclass_values_by_their_bytes(self) -> None:
        """A ``bytes`` subclass value is ``<data>`` of its bytes, and a ``bytearray`` subclass value's record holds
        them, whatever methods it overrides, its own ``__bytes__`` and ``hex()`` included (#478)."""
        class Overriding(bytes):
            def __bytes__(self) -> bytes:
                return b'zz'

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

        class OverridingArray(bytearray):
            def __bytes__(self) -> bytes:
                return b'zz'

            def hex(self, *args: object, **kwargs: object) -> str:
                return 'de'

        self.assertEqual(self.dump(Overriding(b'ab')), b'ab')
        self.assertEqual(self.dump(OverridingArray(b'ab')), {'type': 'OverridingArray', 'value': b'ab'})

    def test_buffer_overrides_by_their_bytes(self) -> None:
        """A ``bytes`` subclass value is ``<data>`` of its bytes, and a ``bytearray`` subclass value's record holds
        them, never those of its own ``__buffer__``, which CPython reads from 3.12 (PEP 688): on 3.11 the case pins
        nothing (#478)."""
        class Buffered(bytes):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class BufferedArray(bytearray):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        self.assertEqual(self.dump(Buffered(b'ab')), b'ab')
        self.assertEqual(self.dump(BufferedArray(b'ab')), {'type': 'BufferedArray', 'value': b'ab'})

    def test_data_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the data writer is written as ``<data>`` of its buffer: only a ``bytes`` or
        ``bytearray`` is read by its bytes (#478, #483)."""
        class Buffers(dictdumper.PLIST):
            __type__ = {bytearray: '_append_data', memoryview: '_append_data'}

        path = os.path.join(self.tmpdir, 'out.plist')
        Buffers(path)({'ba': bytearray(b'ab'), 'mv': memoryview(b'ab')}, name='x')
        self.assertEqual(load_plist(path), {'x': {'ba': b'ab', 'mv': b'ab'}})

    def test_data_writer_takes_a_bytearray_by_its_bytes(self) -> None:
        """A ``bytearray`` subclass a subclass registers to the data writer is ``<data>`` of its bytes, whatever methods
        it overrides, never those of its own ``__buffer__``, which CPython reads from 3.12 (PEP 688), so on 3.11 that
        pins nothing. Another type is read by its buffer: one a ``__buffer__`` it defines gives where the interpreter
        reads that (CPython from 3.12, PyPy 3.10), else one with no other raises ``TypeError``; PyPy, like CPython 3.11,
        reads an ``array.array`` subclass by the array's own buffer (#483, #639)."""
        class Overriding(bytearray):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

            def __bytes__(self) -> bytes:
                return b'zz'

        class Exporter:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'ab')

        class Exported(array.array):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class Buffers(dictdumper.PLIST):
            __type__ = {bytearray: '_append_data', Exporter: '_append_data', array.array: '_append_data'}

        path = os.path.join(self.tmpdir, 'out.plist')
        if READS_BUFFER:
            exported = b'ab' if sys.implementation.name == 'pypy' else b'zz'
            Buffers(path)({'ba': Overriding(b'ab'), 'e': Exporter(), 'a': Exported('B', b'ab')}, name='x')
            self.assertEqual(load_plist(path), {'x': {'ba': b'ab', 'e': b'ab', 'a': exported}})
        else:
            Buffers(path)({'ba': Overriding(b'ab'), 'a': Exported('B', b'ab')}, name='x')
            self.assertEqual(load_plist(path), {'x': {'ba': b'ab', 'a': b'ab'}})
            with self.assertRaises(TypeError):
                Buffers(path)({'e': Exporter()}, name='x')

    def test_data_writer_takes_a_buffer_before_its_bytes(self) -> None:
        """A type a subclass registers to the data writer is ``<data>`` of its buffer, never of the other bytes its own
        ``__bytes__`` returns, under a key and in a list (#483)."""
        class Rich(array.array):
            def __bytes__(self) -> bytes:
                return b'zz'

        class Arrays(dictdumper.PLIST):
            __type__ = {Rich: '_append_data'}

        path = os.path.join(self.tmpdir, 'out.plist')
        Arrays(path)({'a': Rich('B', b'ab'), 'items': [Rich('B', b'ab')]}, name='x')
        self.assertEqual(load_plist(path), {'x': {'a': b'ab', 'items': [b'ab']}})

    def test_data_writer_takes_a_buffer_that_is_not_contiguous(self) -> None:
        """A ``memoryview`` a subclass registers to the data writer is ``<data>`` of its bytes where it is not
        contiguous too, as PLIST's own record of it holds them, and so is a type whose ``__buffer__`` returns such a
        view where the interpreter reads one a class defines (PEP 688), else that raises ``TypeError`` (#490, #639)."""
        class Strided:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'abcd')[::2]

        class Buffers(dictdumper.PLIST):
            __type__ = {memoryview: '_append_data', Strided: '_append_data'}

        views = {'b': memoryview(b'abcd')[::2], 'r': memoryview(b'abcd')[::-1],
                 'h': memoryview(array.array('H', [1, 2, 3, 4]))[::2]}
        path = os.path.join(self.tmpdir, 'out.plist')
        Buffers(path)(views, name='x')
        loaded = load_plist(path)['x']
        self.assertEqual(loaded, {'b': b'ac', 'r': b'dcba', 'h': array.array('H', [1, 3]).tobytes()})
        self.assertEqual(loaded, {case: self.dump(view)['value'] for case, view in views.items()})
        if READS_BUFFER:
            Buffers(path)({'s': Strided()}, name='x')
            self.assertEqual(load_plist(path), {'x': {'s': b'ac'}})
        else:
            with self.assertRaises(TypeError):
                Buffers(path)({'s': Strided()}, name='x')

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

    def test_none(self) -> None:
        """``None`` is a typed record wherever it sits, never dropped (#138)."""
        self.assertEqual(self.dump(None), NONE_RECORD)
        self.assertEqual(self.dump({'a': None, 'b': [1, None, 2]}), {'a': NONE_RECORD, 'b': [1, NONE_RECORD, 2]})
        self.assertEqual(self.dump([None]), [NONE_RECORD])
        self.assertEqual(self.dump((None,)), {'type': 'tuple', 'value': [NONE_RECORD]})

    def test_encode_none_gives_a_make_object_record(self) -> None:
        """``encode_none`` returns an ``OrderedDict``, so a subclass's entry for one takes it."""
        self.assertIs(type(encode_none(None)), collections.OrderedDict)

    def test_forbidden_control_characters_are_data(self) -> None:
        """A string XML cannot carry is ``<data>`` holding its UTF-8 encoding (#138)."""
        for char in XML_FORBIDDEN:
            with self.subTest(char=char):
                self.assertEqual(self.dump(f'a{char}b'), f'a{char}b'.encode())
        self.assertEqual(self.dump(['ok', '\x0b']), ['ok', b'\x0b'])
        self.assertEqual(self.dump({'k': 'tab\t\x00'}), {'k': b'tab\t\x00'})

    def test_forbidden_non_control_code_points_are_data(self) -> None:
        """So is one holding U+FFFE, U+FFFF or a surrogate, encoded with ``surrogatepass`` (#172)."""
        for char in XML_FORBIDDEN_NON_CONTROL:
            with self.subTest(char=char):
                self.assertEqual(self.dump(f'a{char}b'), f'a{char}b'.encode('utf-8', 'surrogatepass'))
        self.assertEqual(self.dump('\x00\ud800'), b'\x00\xed\xa0\x80')
        self.assertEqual(self.dump(['\ud83d\ude00']), [b'\xed\xa0\xbd\xed\xb8\x80'])

    def test_neighbours_of_forbidden_code_points_stay_strings(self) -> None:
        """Code points beside each forbidden range, and other non-ASCII text, load back as strings."""
        for char in ('\x85', '\xe9', '\ud7ff', '\ue000', '\ufffd', '\U00010000', '\U0010ffff'):
            with self.subTest(char=char):
                self.assertEqual(self.dump(f'a{char}b'), f'a{char}b')

    def test_xml_legal_strings_stay_strings(self) -> None:
        """Control characters XML allows keep a string a ``<string>``, a carriage return as ``&#13;`` (#316)."""
        path = os.path.join(self.tmpdir, 'out.plist')
        legal = {'tab': 'a\tb', 'feed': 'a\nb', 'cr': 'a\rb', 'del': 'a\x7fb'}
        dictdumper.PLIST(path)(legal, name='legal')
        with open(path, 'rb') as file:
            raw = file.read()
        self.assertNotIn(b'<data>', raw)
        for value in (b'a\tb', b'a\nb', b'a&#13;b', b'a\x7fb'):
            with self.subTest(value=value):
                self.assertIn(b'<string>' + value + b'</string>', raw)
        # no raw carriage return, which an XML reader would read as a line feed
        self.assertNotIn(b'\r', raw)
        self.assertEqual(load_plist(path)['legal'], legal)

    def test_nan_and_infinity(self) -> None:
        """Non-finite floats are ``<real>`` values ``plistlib`` reads back."""
        self.assertTrue(math.isnan(self.dump(float('nan'))))
        self.assertEqual(self.dump(float('inf')), float('inf'))
        self.assertEqual(self.dump(float('-inf')), float('-inf'))
        self.assertEqual(self.dump([float('inf')]), [float('inf')])

    def test_mixin_values(self) -> None:
        """A str- or number-mixin member is written as its value, which ``plistlib`` reads back (#248)."""
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                self.assertEqual(repr(self.dump(member)), repr(member.value))

    def test_non_finite_mixin_values(self) -> None:
        """A float-mixin member that is NaN or infinite is a ``<real>`` ``plistlib`` reads back (#248)."""
        self.assertTrue(math.isnan(self.dump(Real.NAN)))
        self.assertEqual(self.dump(Real.NEG_INF), float('-inf'))

    def test_number_subclass_values(self) -> None:
        """A number subclass is written as its number, not by its own ``str()`` (#248)."""
        self.assertEqual(repr(self.dump([Whole(7), Part(2.5)])), repr([7, 2.5]))

    def test_huge_ints(self) -> None:
        """An int past the range ``plistlib`` writes, ``-2 ** 63`` to ``2 ** 64 - 1``, an int-mixin member's
        included, is written by its digits, which ``plistlib`` reads back."""
        class Huge(int, enum.Enum):
            BIG = 2 ** 64

        path = os.path.join(self.tmpdir, 'out.plist')
        for case, value in (('unsigned', 2 ** 64), ('signed', -2 ** 63 - 1), ('int', 10 ** 400),
                            ('negative', -10 ** 400), ('subclass', Whole(10 ** 400)), ('int_mixin', Huge.BIG)):
            with self.subTest(case=case):
                dictdumper.PLIST(path)({value: {'v': value, 'a': [value]}}, name=value)
                text = str(int(value))
                self.assertEqual(repr(load_plist(path)), repr({text: {text: {'v': int(value), 'a': [int(value)]}}}))

    def test_type_mixin_records(self) -> None:
        """A member mixing in a recorded type is its type's record, its ``value`` its type's ``str()`` (#256)."""
        self.assertEqual(self.dump(Span.A), {'type': 'Span', 'value': '0:00:01', 'days': 0, 'seconds': 1,
                                             'microseconds': 0})
        self.assertEqual(self.dump(Clock.A), {'type': 'Clock', 'value': '01:02:03'})
        self.assertEqual(self.dump(Amount.A), {'type': 'Amount', 'value': '1.50'})
        self.assertEqual(self.dump(Place.A), {'type': 'Place', 'value': '/a'})
        self.assertEqual(self.dump(Pair.A), {'type': 'Pair', 'value': '(1+2j)', 'real': 1.0, 'imag': 2.0})

    def test_subclass_records_keep_their_str(self) -> None:
        """A recorded subclass that is no member keeps its own ``str()`` as its record's ``value`` (#256)."""
        self.assertEqual(self.dump(Odd('1.5')), {'type': 'Odd', 'value': 'other'})
        self.assertEqual(self.dump(OddPair(1, 2)), {'type': 'OddPair', 'value': 'other', 'real': 1.0, 'imag': 2.0})

    def test_number_writers_take_other_types(self) -> None:
        """A type a subclass registers to a number writer is written by its ``str()``, whatever its ``__format__``
        gives (#523)."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return '0'

        class Whole(Formatted):
            pass

        class Numbers(dictdumper.PLIST):
            __type__ = {fractions.Fraction: '_append_integer', decimal.Decimal: '_append_real',
                        Whole: '_append_integer'}

        path = os.path.join(self.tmpdir, 'out.plist')
        Numbers(path)({'i': fractions.Fraction(7), 'r': decimal.Decimal('1.5'), 'w': Whole(8), 'f': Formatted('2.5')},
                      name='block')
        self.assertEqual(load_plist(path), {'block': {'i': 7, 'r': 1.5, 'w': 8, 'f': 2.5}})

    def test_dates(self) -> None:
        """A ``<date>`` holds whole seconds and a year padded to four digits, without which ``plistlib`` cannot read it,
        and a ``date`` is read back at midnight (#122)."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({
            'stamp': datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
            'day': datetime.date(2020, 1, 31),
            'early_stamp': datetime.datetime(1, 2, 3, 4, 5, 6),
            'early_day': datetime.date(33, 1, 31),
        }, name='test_date')
        self.assertEqual(re.findall(r'<date>(.*)</date>', read_text(path)), [
            '2020-01-31T20:15:10Z', '2020-01-31T00:00:00Z', '0001-02-03T04:05:06Z', '0033-01-31T00:00:00Z',
        ])
        self.assertEqual(load_plist(path)['test_date'], {
            'stamp': datetime.datetime(2020, 1, 31, 20, 15, 10),
            'day': datetime.datetime(2020, 1, 31, 0, 0),
            'early_stamp': datetime.datetime(1, 2, 3, 4, 5, 6),
            'early_day': datetime.datetime(33, 1, 31, 0, 0),
        })

    def dump_date(self, value: datetime.datetime) -> tuple[str, datetime.datetime]:
        """Dump ``value``, returning its ``<date>`` text and the instant ``plistlib`` reads back."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({'v': value}, name='block')
        text = re.findall(r'<date>(.*)</date>', read_text(path))[0]
        if sys.version_info >= (3, 13):  # plistlib's aware_datetime is new in 3.13
            with open(path, 'rb') as file:
                read = plistlib.load(file, aware_datetime=True)['block']['v']
        else:
            read = load_plist(path)['block']['v'].replace(tzinfo=UTC)
        return text, read

    def test_aware_dates_are_written_in_utc(self) -> None:
        """An aware ``datetime`` is converted to UTC before it is written, by the offset its ``tzinfo`` gives, whatever
        a subclass's own ``utcoffset()`` returns (#206, #534)."""
        for text, value in (
            ('2026-12-14T22:13:20Z', datetime.datetime(2026, 12, 15, 6, 13, 20, tzinfo=zone(8))),
            ('2027-01-01T02:15:00Z', datetime.datetime(2026, 12, 31, 22, 45, tzinfo=zone(-3, -30))),
            ('2026-12-15T06:13:20Z', datetime.datetime(2026, 12, 15, 6, 13, 20, tzinfo=UTC)),
            ('2026-12-15T01:13:20Z', DeniesOffset(2026, 12, 15, 6, 13, 20, tzinfo=zone(5))),
        ):
            with self.subTest(value=value):
                # a plain copy, since the pure-Python datetime PyPy runs compares a subclass by its own utcoffset()
                instant = datetime.datetime.combine(value.date(), value.timetz())
                self.assertEqual(self.dump_date(value), (text, instant))

    def test_naive_dates_are_written_as_they_are(self) -> None:
        """A naive ``datetime`` is written as it is, whatever the local zone or a subclass's own ``utcoffset()``, as
        ``plistlib`` reads it as UTC (#206, #534)."""
        if hasattr(time, 'tzset'):  # Unix only: a local zone of UTC+8
            self.addCleanup(time.tzset)
            enter_context(self, unittest.mock.patch.dict(os.environ, TZ='XYZ-8'))
            time.tzset()
        for value in (datetime.datetime(2026, 12, 15, 6, 13, 20),
                      datetime.datetime(2026, 12, 15, 6, 13, 20, tzinfo=NoOffset()),
                      ClaimsOffset(2026, 12, 15, 6, 13, 20)):
            with self.subTest(value=value):
                self.assertEqual(self.dump_date(value), ('2026-12-15T06:13:20Z', value.replace(tzinfo=UTC)))

    def test_aware_dates_outside_the_utc_years_raise(self) -> None:
        """An aware ``datetime`` raises when its UTC year is out of range, rather than being misdated (#206)."""
        for value in (datetime.datetime(1, 1, 1, tzinfo=zone(1)), datetime.datetime(9999, 12, 31, 23, tzinfo=zone(-1))):
            with self.subTest(value=value):
                with self.assertRaises(OverflowError):
                    self.dump(value)

    def test_records_round_trip(self) -> None:
        """A type PLIST has no element for is a record, which rebuilds it, ``datetime.time`` included (#151)."""
        cases = dict(ATOMS, **CONTAINERS)
        cases.update(time=datetime.time(20, 15, 10, 163010, tzinfo=zone(8)),
                     non_finite_complex=complex(float('nan'), float('-inf')))
        for case, value in cases.items():
            with self.subTest(case=case):
                rebuilt = rebuild(self.dump(value))
                self.assertIs(type(rebuilt), type(value))
                self.assertEqual(repr(rebuilt), repr(value))

    def test_records(self) -> None:
        """A record's fields are elements of their own: ``None`` its record, and a float a ``<real>`` (#151)."""
        self.assertEqual(self.dump(datetime.time(20, 15)), {'type': 'time', 'value': '20:15:00'})
        self.assertEqual(self.dump(slice(None, 5)), {'type': 'slice', 'value': 'slice(None, 5, None)',
                                                     'start': NONE_RECORD, 'stop': 5, 'step': NONE_RECORD})
        self.assertEqual(self.dump(collections.deque()), {'type': 'deque', 'value': [], 'maxlen': NONE_RECORD})
        record = self.dump(complex(float('nan'), float('-inf')))
        self.assertTrue(math.isnan(record.pop('real')))
        self.assertEqual(record, {'type': 'complex', 'value': '(nan-infj)', 'imag': float('-inf')})
        self.assertEqual(self.dump(keyless_zone()), {'type': 'ZoneInfo', 'value': NONE_RECORD})

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth and as a block (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                self.assertEqual(*written_alike(dictdumper.PLIST, self.tmpdir, value))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``PLIST`` writes the same dict, which the subclass writes its own way (#584)."""
        # NOTE: PLIST writes None as a record, which is a dict, so the subclass's entry takes it too.
        for case, value in {**DICT_SHAPES, 'nested': {'a': {'b': {}}, 'c': [{'d': 'e'}, 1]}}.items():
            with self.subTest(case=case):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.PLIST, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)

    def test_unsupported_types(self) -> None:
        """A type no entry takes raises, naming it."""
        for value in (object(), collections.ChainMap(), int):
            with self.subTest(type=type(value).__name__):
                with self.assertRaises(DumperError) as context:
                    self.dump(value)
                self.assertIn(type(value).__name__, str(context.exception))


class TestXMLForbidden(unittest.TestCase):
    """``escape.XML_FORBIDDEN``, the code points neither a ``<string>`` nor a ``<key>`` can carry."""

    def test_matches_xml_1_0(self) -> None:
        """It is every code point the ``Char`` production of XML 1.0 excludes, and no other (#172)."""
        every = ''.join(map(chr, range(sys.maxunicode + 1)))
        self.assertEqual([ord(char) for char in dictdumper.utilities.escape.XML_FORBIDDEN.findall(every)],
                         [code for code in range(sys.maxunicode + 1) if not is_xml_char(code)])

    def test_c0_part_matches_plistlib(self) -> None:
        """Among C0 controls it is what ``plistlib.dumps`` rejects on the running interpreter."""
        for char in map(chr, range(0x20)):
            with self.subTest(char=char):
                try:
                    plistlib.dumps({'v': char})
                except ValueError:
                    rejected = True
                else:
                    rejected = False
                self.assertEqual(dictdumper.utilities.escape.XML_FORBIDDEN.search(char) is not None, rejected)


if __name__ == '__main__':
    unittest.main()
