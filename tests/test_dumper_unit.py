# -*- coding: utf-8 -*-
"""The ``Dumper`` base class, through a subclass defined here and the built-in dumpers.

``Dumper`` is abstract, so only its subclasses are constructed (#135).

"""

import decimal
import os
import subprocess  # nosec: B404
import sys
import unittest

import dictdumper
from dictdumper.dumper import Dumper, DumperError
from tests._support import load_json, load_plist, make_tempdir, read_text


class Lines(Dumper):
    """Writes each block as a ``name: key=value ...`` line between a head and a tail."""

    __type__ = (
        (str, 'text'),
        (bool, 'flag'),
        (int, 'number'),
    )

    _hsrt = 'BEGIN\n'
    _hend = 'END\n'

    @property
    def kind(self) -> str:
        return 'lines'

    def _append_value(self, value: dict, file, name: str) -> None:
        file.seek(self._sptr, os.SEEK_SET)
        file.write(f'{name}:')
        for key, item in value.items():
            file.write(f' {key}=')
            encoded = self._encode_value(item)
            self._encode_func(encoded)(encoded, file)
        file.write('\n')

    def _append_text(self, value: str, file) -> None:
        file.write(repr(value))

    def _append_flag(self, value: bool, file) -> None:
        file.write('yes' if value else 'no')

    def _append_number(self, value: int, file) -> None:
        file.write(str(int(value)))


def to_text(o: object) -> object:
    """An ``object_hook`` writing a ``Decimal`` as its text."""
    if isinstance(o, decimal.Decimal):
        return str(o)
    return o


class TestDumperSubclass(unittest.TestCase):
    """What ``Dumper`` gives a subclass."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.lines')

    def test_kind_and_filename(self) -> None:
        dumper = Lines(self.path)
        self.assertEqual(dumper.kind, 'lines')
        self.assertEqual(dumper.filename, self.path)

    def test_new_file_holds_the_head_and_tail(self) -> None:
        Lines(self.path)
        self.assertEqual(read_text(self.path), 'BEGIN\nEND\n')

    def test_blocks_go_between_head_and_tail(self) -> None:
        dumper = Lines(self.path)
        dumper({'s': 'x', 'n': 1}, name='a')
        self.assertEqual(read_text(self.path), "BEGIN\na: s='x' n=1\nEND\n")
        dumper({'f': False}, name='b')
        self.assertEqual(read_text(self.path), "BEGIN\na: s='x' n=1\nb: f=no\nEND\n")

    def test_call_returns_the_dumper(self) -> None:
        dumper = Lines(self.path)
        self.assertIs(dumper({'n': 1}, name='a')({'n': 2}, name='b'), dumper)
        self.assertEqual(read_text(self.path), 'BEGIN\na: n=1\nb: n=2\nEND\n')

    def test_first_matching_type_code_wins(self) -> None:
        """``__type__`` is searched in order, so a ``bool`` listed after ``int`` is a number."""
        class NumbersFirst(Lines):
            __type__ = (
                (str, 'text'),
                (int, 'number'),
                (bool, 'flag'),
            )

        Lines(self.path)({'v': True}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=yes\nEND\n')
        NumbersFirst(self.path)({'v': True}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=1\nEND\n')

    def test_unknown_type_raises(self) -> None:
        with self.assertRaises(DumperError) as context:
            Lines(self.path)({'v': 2.5}, name='a')
        self.assertIn('float', str(context.exception))

    def test_default_names_a_type_code(self) -> None:
        """``default`` is asked for the code of a type ``__type__`` does not list."""
        class FloatsAsText(Lines):
            def default(self, o: object) -> str:
                if isinstance(o, float):
                    return 'text'
                return super().default(o)

        dumper = FloatsAsText(self.path)
        dumper({'v': 2.5}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=2.5\nEND\n')
        with self.assertRaises(DumperError):
            dumper({'v': b'bytes'}, name='b')

    def test_object_hook_converts_before_dispatch(self) -> None:
        class Hooked(Lines):
            object_hook = staticmethod(to_text)

        Hooked(self.path)({'v': decimal.Decimal('1.5')}, name='a')
        self.assertEqual(read_text(self.path), "BEGIN\na: v='1.5'\nEND\n")


class TestDumperIsAbstract(unittest.TestCase):
    """``Dumper`` cannot be constructed until ``kind`` and ``_append_value`` are defined (#135)."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.lines')

    def test_abstract_methods(self) -> None:
        self.assertEqual(Dumper.__abstractmethods__, frozenset({'kind', '_append_value'}))

    def test_dumper_raises_and_writes_nothing(self) -> None:
        with self.assertRaisesRegex(TypeError, "abstract class Dumper"):
            Dumper(self.path)  # type: ignore[abstract]
        self.assertFalse(os.path.exists(self.path))

    def test_each_abstract_method_is_required(self) -> None:
        for missing in ('kind', '_append_value'):
            with self.subTest(missing=missing):
                partial = type('Partial', (Dumper,), {
                    name: getattr(Lines, name) for name in ('kind', '_append_value') if name != missing
                })
                with self.assertRaisesRegex(TypeError, missing):
                    partial(self.path)
                self.assertFalse(os.path.exists(self.path))

    def test_built_in_dumpers_are_concrete(self) -> None:
        for dumper_cls in (dictdumper.JSON, dictdumper.PLIST, dictdumper.Tree, Lines):
            with self.subTest(dumper=dumper_cls.__name__):
                self.assertEqual(dumper_cls.__abstractmethods__, frozenset())


class TestDumperHelpers(unittest.TestCase):
    """The public helpers on ``Dumper`` and its error."""

    def test_dumper_error_is_a_type_error(self) -> None:
        self.assertTrue(issubclass(DumperError, TypeError))

    def test_make_object(self) -> None:
        """A record holds the type name, the value and any extra fields, in that order."""
        record = Dumper.make_object(b'x', 'x', hex='78', note='n')
        self.assertEqual(record, {'type': 'bytes', 'value': 'x', 'hex': '78', 'note': 'n'})
        self.assertEqual(list(record), ['type', 'value', 'hex', 'note'])
        self.assertEqual(Dumper.make_object((), []), {'type': 'tuple', 'value': []})

    def test_every_dumper_is_a_dumper(self) -> None:
        for dumper_cls in (dictdumper.JSON, dictdumper.PLIST, dictdumper.Tree):
            with self.subTest(dumper=dumper_cls.__name__):
                self.assertTrue(issubclass(dumper_cls, Dumper))


#: Every concrete dumper here, with an extension for its output file.
DUMPERS = ((dictdumper.JSON, 'json'), (dictdumper.PLIST, 'plist'), (dictdumper.Tree, 'txt'), (Lines, 'lines'))


class TestClosedKeywords(unittest.TestCase):
    """A dumper refuses an unknown keyword, and takes ``name`` by keyword only (#136)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def test_unknown_keyword_raises_and_writes_nothing(self) -> None:
        for dumper_cls, ext in DUMPERS:
            with self.subTest(dumper=dumper_cls.__name__):
                path = os.path.join(self.tmpdir, f'out.{ext}')
                with self.assertRaisesRegex(TypeError, 'bogus') as context:
                    dumper_cls(path, bogus=1)  # type: ignore[call-arg]
                self.assertIn('__init__', str(context.exception))
                self.assertFalse(os.path.exists(path))

    def test_subclass_keyword_in_init_alone(self) -> None:
        """A subclass's keyword-only option needs no ``__new__`` beside its ``__init__``."""
        class Tagged(Lines):
            def __init__(self, fname: str, *, tag: str = 'BEGIN') -> None:
                self._tag = tag
                super().__init__(fname)

            def _dump_header(self) -> None:
                self._hsrt = f'{self._tag}\n'
                super()._dump_header()

        path = os.path.join(self.tmpdir, 'tagged.lines')
        Tagged(path, tag='START')({'n': 1}, name='a')
        self.assertEqual(read_text(path), 'START\na: n=1\nEND\n')
        Tagged(path)
        self.assertEqual(read_text(path), 'BEGIN\nEND\n')
        with self.assertRaisesRegex(TypeError, 'bogus'):
            Tagged(os.path.join(self.tmpdir, 'bogus.lines'), bogus=1)  # type: ignore[call-arg]
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, 'bogus.lines')))

    def test_positional_name_raises_and_writes_nothing(self) -> None:
        for dumper_cls, ext in DUMPERS:
            with self.subTest(dumper=dumper_cls.__name__):
                path = os.path.join(self.tmpdir, f'out.{ext}')
                dumper = dumper_cls(path)
                before = read_text(path)
                with self.assertRaises(TypeError):
                    dumper({'n': 1}, 'a')  # type: ignore[call-arg]
                self.assertEqual(read_text(path), before)


class TestFailedBlock(unittest.TestCase):
    """A block that raises leaves the file, and the blocks after it, as if it was never dumped (#144)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def check(self, dumper_cls: type, ext: str, bad: dict, error: type[Exception]) -> None:
        """Dump ``bad`` before any block and after one, then compare with a dump that left it out."""
        clean = os.path.join(self.tmpdir, f'clean.{ext}')
        dumper_cls(clean)({'n': 1}, name='first')({'n': 2}, name='second')
        for prior in (0, 1):
            with self.subTest(dumper=dumper_cls.__name__, prior=prior):
                path = os.path.join(self.tmpdir, f'failed_{prior}.{ext}')
                dumper = dumper_cls(path)
                if prior:
                    dumper({'n': 1}, name='first')
                before = read_text(path)
                with self.assertRaises(error):
                    dumper(bad, name='bad')
                self.assertEqual(read_text(path), before)
                if not prior:
                    dumper({'n': 1}, name='first')
                dumper({'n': 2}, name='second')
                self.assertEqual(read_text(path), read_text(clean))

    def test_unsupported_type(self) -> None:
        nested = {'ok': 1, 'outer': {'n': 2, 'inner': {'n': 3, 'bad': object()}}}
        for dumper_cls, ext in DUMPERS:
            self.check(dumper_cls, ext, {'ok': 1, 'bad': 2.5} if dumper_cls is Lines else nested, DumperError)

    def test_unencodable_text(self) -> None:
        """A lone surrogate has no UTF-8 encoding: ``Tree`` raises, ``JSON`` escapes it, ``PLIST`` writes ``<data>``."""
        self.check(dictdumper.Tree, 'txt', {'ok': 1, 'outer': {'bad': '\udc80'}}, UnicodeEncodeError)

    def test_record_positions_count_from_the_append_point(self) -> None:
        """The in-memory record a block is encoded to takes and gives positions in the file's terms."""
        record = dictdumper.dumper._Record(10)  # pylint: disable=protected-access
        self.assertEqual(record.seek(10), 10)
        record.write('abc')
        self.assertEqual(record.tell(), 13)
        self.assertEqual(record.seek(11), 11)
        self.assertEqual(record.seek(0, os.SEEK_END), 13)
        self.assertEqual(record.getvalue(), 'abc')

    def test_record_writes_where_it_was_sought(self) -> None:
        """A write after a seek back into the record overwrites from that position (#181)."""
        record = dictdumper.dumper._Record(10)  # pylint: disable=protected-access
        record.seek(10)
        record.write('abc')
        record.seek(11)
        record.write('X')
        self.assertEqual(record.tell(), 12)
        self.assertEqual(record.getvalue(), 'aXc')

    def test_json_still_parses(self) -> None:
        """The reproduction from #144."""
        path = os.path.join(self.tmpdir, 'out.json')
        dumper = dictdumper.JSON(path)
        with self.assertRaises(DumperError):
            dumper({'x': object()}, name='x')
        self.assertEqual(load_json(path), {})


class TestEncoding(unittest.TestCase):
    """Output is UTF-8 whatever the locale, as the PLIST and XML headers declare (#143)."""

    #: Prints the locale encoding, then dumps a non-ASCII block with each dumper; ASCII itself, for the command line.
    CODE = (
        'import locale, sys, dictdumper\n'
        'print(locale.getencoding(), flush=True)\n'
        'dictdumper.PLIST(sys.argv[1])({"k": "caf\\u00e9"}, name="na\\u00efve")\n'
        'dictdumper.Tree(sys.argv[2])({"k": "caf\\u00e9"}, name="na\\u00efve")\n'
    )

    def test_non_ascii_under_an_ascii_locale(self) -> None:
        tmpdir = make_tempdir(self)
        plist, tree = os.path.join(tmpdir, 'out.plist'), os.path.join(tmpdir, 'out.txt')
        env = dict(os.environ, PYTHONUTF8='0', LC_ALL='C')
        result = subprocess.run([sys.executable, '-c', self.CODE, plist, tree],  # nosec
                                capture_output=True, text=True, env=env, check=False)
        if result.stdout.strip().lower().replace('-', '') == 'utf8':
            self.skipTest('the C locale is UTF-8 here')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(load_plist(plist), {'na\u00efve': {'k': 'caf\u00e9'}})
        self.assertEqual(read_text(tree), 'na\u00efve\n  |-- k -> caf\u00e9\n')


class TestObjectHook(unittest.TestCase):
    """A subclass's ``object_hook`` reaches every built-in dumper."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, dumper_cls: type, ext: str) -> str:
        hooked = type('Hooked', (dumper_cls,), {'object_hook': staticmethod(to_text)})
        path = os.path.join(self.tmpdir, f'out.{ext}')
        hooked(path)({'d': decimal.Decimal('1.5'), 'l': [decimal.Decimal('2')]}, name='x')
        return path

    def test_json(self) -> None:
        self.assertEqual(load_json(self.dump(dictdumper.JSON, 'json')), {'x': {'d': '1.5', 'l': ['2']}})

    def test_plist(self) -> None:
        self.assertEqual(load_plist(self.dump(dictdumper.PLIST, 'plist')), {'x': {'d': '1.5', 'l': ['2']}})

    def test_tree(self) -> None:
        self.assertEqual(read_text(self.dump(dictdumper.Tree, 'txt')), (
            'x\n'
            '  |-- d -> 1.5\n'
            '  |-- l\n'
            '        |--> 2\n'
        ))

    def test_without_a_hook_the_type_is_unsupported(self) -> None:
        for dumper_cls, ext in ((dictdumper.JSON, 'json'), (dictdumper.PLIST, 'plist'), (dictdumper.Tree, 'txt')):
            with self.subTest(dumper=dumper_cls.__name__):
                with self.assertRaises(DumperError):
                    dumper_cls(os.path.join(self.tmpdir, f'raw.{ext}'))({'d': decimal.Decimal('1.5')}, name='x')


if __name__ == '__main__':
    unittest.main()
