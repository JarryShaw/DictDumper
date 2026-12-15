# -*- coding: utf-8 -*-
"""``Tree`` output, compared as text.

Every block is dumped with a ``name`` (#139). No case dumps a complex number
(#140), a long string holding whitespace (#141), non-ASCII text, which is
written in the locale encoding, or a list inside a list.

"""

import datetime
import os
import re
import unittest

import dictdumper
from dictdumper.dumper import DumperError
from tests._support import check_golden, make_tempdir, read_text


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
            '  |-- m \n'
            '        |-- a -> 1\n'
        ))

    def test_nested_dicts(self) -> None:
        self.assertEqual(self.dump({'a': {'b': {'c': 1}, 'd': [2, 3]}, 'e': 4}), (
            'x\n'
            '  |-- a \n'
            '  |     |-- b \n'
            '  |     |     |-- c -> 1\n'
            '  |     |-- d \n'
            '  |           |--> 2\n'
            '  |           |--> 3\n'
            '  |-- e -> 4\n'
        ))

    def test_empty_values(self) -> None:
        """An empty dict, list, string or bytes is written as ``NIL``."""
        text = self.dump({'dict': {}, 'list': [], 'str': '', 'bytes': b''})
        for key in ('dict', 'list', 'str', 'bytes'):
            with self.subTest(key=key):
                self.assertRegex(text, re.compile(rf'^  \|-- {key} +-> NIL$', re.M))

    def test_empty_block(self) -> None:
        self.assertRegex(self.dump({}), r'^x +-> NIL\n$')

    def test_bytes_like(self) -> None:
        """``bytes`` is its hex digits; other bytes-like values become a branch adding their text."""
        self.assertEqual(self.dump({'b': b'ab', 'ba': bytearray(b'ab'), 'mv': memoryview(b'ab')}), (
            'x\n'
            '  |-- b -> 61 62\n'
            '  |-- ba \n'
            '  |     |-- type -> bytearray\n'
            '  |     |-- value -> 61 62\n'
            '  |     |-- text -> ab\n'
            '  |-- mv \n'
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
                    '  |-- v \n'
                    f'        |-- type -> {type(value).__name__}\n'
                    '        |-- value \n'
                    '              |--> 1\n'
                    '              |--> 2\n'
                ))

    def test_long_values_in_a_list(self) -> None:
        """A list item too long for one line, or a dict, starts on a line of its own."""
        self.assertEqual(self.dump({'l': ['y' * 45, b'z' * 20, {'a': 1}, 'short']}), (
            'x\n'
            '  |-- l \n'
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

    def test_nan_and_infinity(self) -> None:
        self.assertEqual(self.dump({'nan': float('nan'), 'inf': float('inf'), 'ninf': float('-inf')}), (
            'x\n'
            '  |-- nan -> NaN\n'
            '  |-- inf -> Infinity\n'
            '  |-- ninf -> -Infinity\n'
        ))

    def test_dates(self) -> None:
        """Dates and times are written as their ISO 8601 text."""
        for value in (datetime.date(2020, 1, 31),
                      datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
                      datetime.time(20, 15)):
            with self.subTest(value=value):
                self.assertEqual(self.dump({'d': value}), f'x\n  |-- d -> {value.isoformat()}\n')

    def test_unsupported_types(self) -> None:
        for value in (object(), datetime.timedelta(seconds=1)):
            with self.subTest(type=type(value).__name__):
                with self.assertRaises(DumperError) as context:
                    self.dump({'v': value})
                self.assertIn(type(value).__name__, str(context.exception))


if __name__ == '__main__':
    unittest.main()
