# -*- coding: utf-8 -*-
"""``PLIST`` output, read back with ``plistlib``.

The golden files pin the exact text. Every other case loads the file and
compares values, so it holds for any equivalent layout. No case dumps non-ASCII
text, which is written in the locale encoding.

"""

import datetime
import math
import os
import unittest

import dictdumper
from dictdumper.dumper import DumperError
from tests._support import ROUND_TRIP, check_golden, load_plist, make_tempdir, read_text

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

    def test_forbidden_control_characters_are_data(self) -> None:
        """A string XML cannot carry is ``<data>`` holding its UTF-8 encoding (#138)."""
        for char in XML_FORBIDDEN:
            with self.subTest(char=char):
                self.assertEqual(self.dump(f'a{char}b'), f'a{char}b'.encode())
        self.assertEqual(self.dump(['ok', '\x0b']), ['ok', b'\x0b'])
        self.assertEqual(self.dump({'k': 'tab\t\x00'}), {'k': b'tab\t\x00'})

    def test_xml_legal_strings_stay_strings(self) -> None:
        """Control characters XML allows keep a string a ``<string>``."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({'tab': 'a\tb', 'feed': 'a\nb', 'cr': 'a\rb', 'del': 'a\x7fb'}, name='legal')
        with open(path, 'rb') as file:
            raw = file.read()
        self.assertNotIn(b'<data>', raw)
        for value in (b'a\tb', b'a\nb', b'a\rb', b'a\x7fb'):
            with self.subTest(value=value):
                self.assertIn(b'<string>' + value + b'</string>', raw)
        # an XML reader turns a carriage return into a line feed
        self.assertEqual(load_plist(path)['legal'], {'tab': 'a\tb', 'feed': 'a\nb', 'cr': 'a\nb', 'del': 'a\x7fb'})

    def test_nan_and_infinity(self) -> None:
        """Non-finite floats are ``<real>`` values ``plistlib`` reads back."""
        self.assertTrue(math.isnan(self.dump(float('nan'))))
        self.assertEqual(self.dump(float('inf')), float('inf'))
        self.assertEqual(self.dump(float('-inf')), float('-inf'))
        self.assertEqual(self.dump([float('inf')]), [float('inf')])

    def test_dates(self) -> None:
        """A ``<date>`` holds whole seconds, and a ``date`` is read back at midnight (#122)."""
        path = os.path.join(self.tmpdir, 'out.plist')
        dictdumper.PLIST(path)({
            'stamp': datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
            'day': datetime.date(2020, 1, 31),
        }, name='test_date')
        self.assertEqual(load_plist(path)['test_date'], {
            'stamp': datetime.datetime(2020, 1, 31, 20, 15, 10),
            'day': datetime.datetime(2020, 1, 31, 0, 0),
        })

    def test_unsupported_types(self) -> None:
        """Types PLIST has no element for, ``datetime.time`` among them, raise."""
        for value in (datetime.time(20, 15), 1 + 2j, object()):
            with self.subTest(type=type(value).__name__):
                with self.assertRaises(DumperError) as context:
                    self.dump(value)
                self.assertIn(type(value).__name__, str(context.exception))


if __name__ == '__main__':
    unittest.main()
