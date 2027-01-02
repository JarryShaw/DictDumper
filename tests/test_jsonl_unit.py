"""``JSONL`` output: a line per block, each read back with ``json.loads`` (#219).

A line is laid out as ``json.dumps`` lays out ``{"name": <name>, "value": <block>}``, which ``test_a_block_is_one_line``
pins, and holds each value as ``JSON`` writes it, so the values are checked against what ``json`` reads back from a
``JSON`` file of the same block. ``test_new_file_is_empty`` and ``test_each_call_appends_a_line`` compare bytes, a new
file's and those each call leaves in place, and ``test_non_ascii_is_escaped`` checks that the text is ASCII.
``test_frozendict_written_as_a_dict`` and ``test_frozendict_keeps_the_format_writer`` compare the file a frozendict
gives, on ``JSONL`` and on a subclass replacing the dict entry, against the file ``JSONL`` writes for the same dict
(#584).

"""

from __future__ import annotations

import json
import math
import os
import unittest

import dictdumper
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, CONTAINERS, DICT_SHAPES, FROZENDICT, MIXIN_MEMBERS, NO_FROZENDICT, OWN_TEXT_KEYS,
                            ROUND_TRIP, TYPE_MIXIN_MEMBERS, dict_entry_replaced, golden_blocks, load_json, make_tempdir,
                            read_bytes, read_text, written_alike)
from tests.test_json_unit import JSON_STRINGS


def lines(path: str) -> list[object]:
    """Each line of ``path``, read with ``json.loads``."""
    return [json.loads(line) for line in read_text(path).splitlines()]


class TestJSONLFile(unittest.TestCase):
    """The file a ``JSONL`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.jsonl')

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.JSONL(self.path)
        self.assertEqual((dumper.kind, dumper.filename), ('jsonl', self.path))
        self.assertIs(dictdumper.get_dumper('jsonl'), dictdumper.JSONL)

    def test_new_file_is_empty(self) -> None:
        dictdumper.JSONL(self.path)
        self.assertEqual(read_bytes(self.path), b'')

    def test_a_block_is_one_line(self) -> None:
        """A line is what ``json.dumps`` writes for the name and the block, then a line feed."""
        block = {'a': [1, {'b': [[], {}]}], 'c': {'d': None}, 'e': 'f'}
        dictdumper.JSONL(self.path)(block, name='first')
        self.assertEqual(read_bytes(self.path), json.dumps({'name': 'first', 'value': block}).encode() + b'\n')

    def test_each_call_appends_a_line(self) -> None:
        """A call leaves every byte before it as it was, so the file can be followed as it grows."""
        dumper = dictdumper.JSONL(self.path)
        written, blocks = b'', []
        for name, value in golden_blocks():
            dumper(value, name=name)
            blocks.append(name)
            with self.subTest(name=name):
                text = read_bytes(self.path)
                self.assertTrue(text.startswith(written))
                self.assertEqual(text.count(b'\n'), len(blocks))
                self.assertEqual([line['name'] for line in lines(self.path)], blocks)
                written = text

    def test_values_as_json_writes_them(self) -> None:
        """Each block holds what ``JSON`` writes for it, its records and its keys spelt as text included."""
        corpus = {**ROUND_TRIP, **JSON_STRINGS, **ATOMS, **CONTAINERS, **MIXIN_MEMBERS,
                  'none': None, 'bytes': b'\x00\xff', 'nan': math.nan, 'inf': -math.inf, 'keys': {1: 'a', None: 'b'}}
        corpus.update((case, {key: 0}) for case, (key, _) in {**TYPE_MIXIN_MEMBERS, **OWN_TEXT_KEYS}.items())
        for case, value in corpus.items():
            with self.subTest(case=case):
                plain = os.path.join(self.tmpdir, 'out.json')
                dictdumper.JSON(plain)({'v': value}, name=case)
                dictdumper.JSONL(self.path)({'v': value}, name=case)
                self.assertEqual(lines(self.path), [{'name': case, 'value': load_json(plain)[case]}])

    def test_names_as_json_writes_them(self) -> None:
        """A block name that is no ``str`` is written as the text ``JSON`` gives it, a string."""
        names = [None, 1, 2.5, math.nan, True, *MIXIN_MEMBERS.values(),
                 *(key for key, _ in {**TYPE_MIXIN_MEMBERS, **OWN_TEXT_KEYS}.values())]
        for name in names:
            with self.subTest(name=name):
                plain = os.path.join(self.tmpdir, 'out.json')
                dictdumper.JSON(plain)({}, name=name)
                dictdumper.JSONL(self.path)({}, name=name)
                self.assertEqual(lines(self.path), [{'name': next(iter(load_json(plain))), 'value': {}}])

    def test_non_ascii_is_escaped(self) -> None:
        """Text is escaped to ASCII, as ``JSON`` escapes it, and reads back as written."""
        block = {'café\U0001F600': ['中文', '\u2028', 'a\x00b']}
        dictdumper.JSONL(self.path)(block, name='\u202e')
        self.assertTrue(read_text(self.path).isascii())
        self.assertEqual(lines(self.path), [{'name': '\u202e', 'value': block}])

    def test_a_block_that_raises_leaves_the_file(self) -> None:
        dumper = dictdumper.JSONL(self.path)
        dumper({'a': 1}, name='kept')
        with self.assertRaises(DumperError):
            dumper({'b': object()}, name='dropped')
        dumper({'c': 2}, name='next')
        self.assertEqual([line['name'] for line in lines(self.path)], ['kept', 'next'])

    def test_hooks_and_registry_are_json_s(self) -> None:
        """A subclass registers and hooks as on ``JSON``, and its block keeps to one line."""
        class Hooked(dictdumper.JSONL):
            def object_hook(self, o: object) -> object:
                return str(o) if isinstance(o, int) and not isinstance(o, bool) else o

        @Hooked.register(complex)
        def encode_complex(o: complex) -> list[float]:
            return [o.real, o.imag]

        Hooked(self.path)({'n': 1, 'c': [1j]}, name='h')
        self.assertEqual(lines(self.path), [{'name': 'h', 'value': {'n': '1', 'c': [[0.0, 1.0]]}}])

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth and as a block (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                self.assertEqual(*written_alike(dictdumper.JSONL, self.tmpdir, value))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``JSONL`` writes the same dict, which the subclass writes its own way (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.JSONL, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)


if __name__ == '__main__':
    unittest.main()
