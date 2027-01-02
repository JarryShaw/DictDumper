"""The ``Dumper`` base class, through a subclass defined here and the built-in dumpers.

``Dumper`` is abstract, so only its subclasses are constructed (#135).

``TestLineEndings`` compares the bytes written, since its point is the line ending a reader would not see (#460).

"""

from __future__ import annotations

import array
import collections
import contextlib
import copy
import datetime
import decimal
import errno
import os
import shutil
import signal
import subprocess  # nosec: B404
import sys
import threading
import types
import unittest
from collections.abc import Callable, Iterator
from typing import TextIO
from unittest import mock

import dictdumper
from dictdumper.dumper import Dumper
from dictdumper.utilities.exceptions import DumperError
from dictdumper.utilities.io import Record
from dictdumper.utilities.warnings import RegistryWarning
from tests import _support
from tests._support import (ATOMS, CONTAINERS, FROZENDICT, SENTINEL, catch_warnings, load_json, load_plist,
                            make_tempdir, read_text)


class Lines(Dumper):
    """Writes each block as a ``name: key=value ...`` line between a head and a tail, through the public hooks alone."""

    __type__ = {
        str: 'write_text',
        bool: 'write_flag',
        int: 'write_number',
    }

    _hsrt = 'BEGIN\n'
    _hend = 'END\n'

    @property
    def kind(self) -> str:
        return 'lines'

    def write_block(self, value: dict, file, *, name: str) -> None:
        file.write(f'{name}:')
        for key, item in value.items():
            file.write(f' {key}=')
            self.write(item, file)
        file.write('\n')

    def write_text(self, value: str, file) -> None:
        file.write(repr(value))

    def write_flag(self, value: bool, file) -> None:
        file.write('yes' if value else 'no')

    def write_number(self, value: int, file) -> None:
        file.write(str(int(value)))


class Amount:
    """A type no dumper registers, written as its text or its number by the encoders the tests register."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __str__(self) -> str:
        return self.text

    def __int__(self) -> int:
        return int(self.text)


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

    def test_most_specific_type_wins(self) -> None:
        """A value takes its own type's entry before a base type's, whatever order ``__type__`` lists them in (#165)."""
        class NumbersFirst(Lines):
            __type__ = {
                int: 'write_number',
                bool: 'write_flag',
            }

        Lines(self.path)({'v': True}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=yes\nEND\n')
        NumbersFirst(self.path)({'v': True}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=yes\nEND\n')

    def test_unknown_type_raises(self) -> None:
        with self.assertRaises(DumperError) as context:
            Lines(self.path)({'v': 2.5}, name='a')
        self.assertIn('float', str(context.exception))

    def test_object_entry_takes_unknown_types(self) -> None:
        """Registering ``object`` replaces the refusal of a type no other entry takes (#165)."""
        class Fallback(Lines):
            __type__ = {object: repr}

        dumper = Fallback(self.path)
        dumper({'v': 2.5, 'n': 1}, name='a')
        self.assertEqual(read_text(self.path), "BEGIN\na: v='2.5' n=1\nEND\n")
        with self.assertRaises(DumperError):
            Lines(self.path)({'v': 2.5}, name='a')

    def test_writer_is_resolved_by_name(self) -> None:
        """A subclass overriding a writer method changes the output without registering anything (#165)."""
        class Shouting(Lines):
            def write_text(self, value: str, file) -> None:
                file.write(value.upper())

        Shouting(self.path)({'v': 'quiet', 'n': 1}, name='a')
        self.assertEqual(read_text(self.path), 'BEGIN\na: v=QUIET n=1\nEND\n')


class TestDumperIsAbstract(unittest.TestCase):
    """``Dumper`` cannot be constructed until ``kind`` and ``write_block`` are defined (#135, #165)."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.lines')

    def test_abstract_methods(self) -> None:
        self.assertEqual(Dumper.__abstractmethods__, frozenset({'kind', 'write_block'}))

    def test_dumper_raises_and_writes_nothing(self) -> None:
        with self.assertRaisesRegex(TypeError, "abstract class Dumper"):
            Dumper(self.path)  # type: ignore[abstract]
        self.assertFalse(os.path.exists(self.path))

    def test_each_abstract_method_is_required(self) -> None:
        for missing in ('kind', 'write_block'):
            with self.subTest(missing=missing):
                partial = type('Partial', (Dumper,), {
                    name: getattr(Lines, name) for name in ('kind', 'write_block') if name != missing
                })
                with self.assertRaisesRegex(TypeError, missing):
                    partial(self.path)
                self.assertFalse(os.path.exists(self.path))

    def test_built_in_dumpers_are_concrete(self) -> None:
        for dumper_cls in (dictdumper.JSON, dictdumper.JSONL, dictdumper.PLIST, dictdumper.TOML, dictdumper.Tree,
                           dictdumper.YAML, Lines):
            with self.subTest(dumper=dumper_cls.__name__):
                self.assertEqual(dumper_cls.__abstractmethods__, frozenset())


class TestDumperHelpers(unittest.TestCase):
    """The public helpers on ``Dumper`` and its error."""

    def test_dumper_error_is_a_type_error(self) -> None:
        self.assertTrue(issubclass(DumperError, TypeError))

    def test_registry_warning_is_a_user_warning(self) -> None:
        self.assertTrue(issubclass(RegistryWarning, UserWarning))

    def test_make_object(self) -> None:
        """A record holds the type name, the value and any extra fields, in that order."""
        record = Dumper.make_object(b'x', 'x', hex='78', note='n')
        self.assertEqual(record, {'type': 'bytes', 'value': 'x', 'hex': '78', 'note': 'n'})
        self.assertEqual(list(record), ['type', 'value', 'hex', 'note'])
        self.assertEqual(Dumper.make_object((), []), {'type': 'tuple', 'value': []})

    def test_every_dumper_is_a_dumper(self) -> None:
        for dumper_cls in (dictdumper.JSON, dictdumper.JSONL, dictdumper.PLIST, dictdumper.TOML, dictdumper.Tree,
                           dictdumper.YAML):
            with self.subTest(dumper=dumper_cls.__name__):
                self.assertTrue(issubclass(dumper_cls, Dumper))


#: Every concrete dumper here, with an extension for its output file.
DUMPERS = ((dictdumper.JSON, 'json'), (dictdumper.JSONL, 'jsonl'), (dictdumper.PLIST, 'plist'),
           (dictdumper.TOML, 'toml'), (dictdumper.Tree, 'txt'), (dictdumper.YAML, 'yaml'), (Lines, 'lines'))

#: Blocks ``test_snapshot_does_not_grow_with_the_blocks`` dumps: enough that a copy growing with them stands out.
SNAPSHOT_BLOCKS = 200

#: Every dumper dictdumper ships, abstract ones included.
SHIPPED = (Dumper, dictdumper.XML, dictdumper.JSON, dictdumper.JSONL, dictdumper.PLIST, dictdumper.TOML,
           dictdumper.Tree, dictdumper.YAML)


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


class Interrupt(BaseException):
    """Not an ``Exception``, as ``KeyboardInterrupt`` is not."""


def stop_hook(self: Dumper, o: object) -> object:  # pylint: disable=unused-argument
    """An ``object_hook`` raising ``Interrupt`` at the value ``'stop'``."""
    if o == 'stop':
        raise Interrupt
    return o


def stop_append(self: Dumper, text: str, file: TextIO) -> None:
    """An ``_append`` raising ``Interrupt`` once a block holding ``stop`` is in the file."""
    Dumper._append(self, text, file)  # pylint: disable=protected-access
    if 'stop' in text:
        raise Interrupt


class TestFailedBlock(unittest.TestCase):
    """A block that raises leaves the file, and the blocks after it, as if it was never dumped (#144)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def check(self, dumper_cls: type, ext: str, bad: dict, error: type[BaseException]) -> None:
        """Dump ``bad`` before any block and after one: the dumper's state and the file stay as they were, and the
        next block reads as in a dump that left it out."""
        clean = os.path.join(self.tmpdir, f'clean.{ext}')
        dumper_cls(clean)({'n': 1}, name='first')({'n': 2}, name='second')
        for prior in (0, 1):
            with self.subTest(dumper=dumper_cls.__name__, prior=prior):
                path = os.path.join(self.tmpdir, f'failed_{prior}.{ext}')
                dumper = dumper_cls(path)
                if prior:
                    dumper({'n': 1}, name='first')
                before, state = read_text(path), copy.deepcopy(vars(dumper))
                with self.assertRaises(error):
                    dumper(bad, name='bad')
                self.assertEqual(read_text(path), before)
                self.assertEqual(vars(dumper), state)
                if not prior:
                    dumper({'n': 1}, name='first')
                dumper({'n': 2}, name='second')
                self.assertEqual(read_text(path), read_text(clean))

    def test_unsupported_type(self) -> None:
        nested = {'ok': 1, 'outer': {'n': 2, 'inner': {'n': 3, 'bad': object()}}}
        for dumper_cls, ext in DUMPERS:
            self.check(dumper_cls, ext, {'ok': 1, 'bad': 2.5} if dumper_cls is Lines else nested, DumperError)

    def test_unencodable_text(self) -> None:
        """``Lines`` writes a key as it is, so one holding a lone surrogate, which UTF-8 cannot encode, raises."""
        self.check(Lines, 'lines', {'ok': 1, '\udc80': 1}, UnicodeEncodeError)

    def test_base_exception_from_object_hook(self) -> None:
        """A ``BaseException`` that is no ``Exception``, as ``KeyboardInterrupt`` is not, is undone too: here raised
        while the block is encoded, before the file is opened (#144)."""
        nested = {'ok': 1, 'outer': {'n': 2, 'inner': {'n': 3, 'bad': 'stop'}}}
        for dumper_cls, ext in DUMPERS:
            local = type(dumper_cls.__name__, (dumper_cls,), {'object_hook': stop_hook})
            self.check(local, ext, {'ok': 1, 'bad': 'stop'} if dumper_cls is Lines else nested, Interrupt)

    def test_base_exception_once_in_the_file(self) -> None:
        """Raised once the block is in the file, the block is cut back off it (#224)."""
        for dumper_cls, ext in DUMPERS:
            local = type(dumper_cls.__name__, (dumper_cls,), {'_append': stop_append})
            self.check(local, ext, {'ok': 1, 'bad': 'stop'}, Interrupt)

    def test_list_and_set_changed_in_place(self) -> None:
        """A list or set attribute the block changes in place comes back with the items it had (#144)."""
        class Tally(Lines):
            def __init__(self, fname: str) -> None:
                self._names: list[object] = []
                self._keys: set[object] = set()
                super().__init__(fname)

            def write_block(self, value: dict, file, *, name: str) -> None:
                self._names.append(name)
                self._keys.update(value)
                super().write_block(value, file, name=name)

        self.check(Tally, 'lines', {'ok': 1, 'bad': 2.5}, DumperError)

    def test_snapshot_does_not_grow_with_the_blocks(self) -> None:
        """The snapshot a call takes copies no more for the last of many blocks than for the second, so a dump of N
        blocks takes work linear in N, TOML's included (#624). It counts the items copied rather than timing the
        calls, which a loaded runner would make flaky."""
        copied: list[int] = []

        def counted(value: object) -> object:
            copied.append(len(value))  # type: ignore[arg-type]
            return copy.copy(value)

        for dumper_cls, ext in DUMPERS:
            with self.subTest(dumper=dumper_cls.__name__):
                with mock.patch('dictdumper.dumper.copy', types.SimpleNamespace(copy=counted)):
                    dumper, sizes = dumper_cls(os.path.join(self.tmpdir, f'blocks.{ext}')), []
                    for index in range(SNAPSHOT_BLOCKS):
                        copied.clear()
                        dumper({'n': index}, name=f'b{index}')
                        sizes.append(sum(copied))
                    self.assertEqual(sizes[-1], sizes[1])

    def test_any_other_attribute_comes_back_as_it_was(self) -> None:
        """An attribute that is no dict, list or set comes back as the same object, never copied, so one no copy can
        take, as a lock, is kept, and a change inside it, or inside a list a dict attribute holds, stays (#144)."""
        class Kept(Lines):
            def __init__(self, fname: str) -> None:
                self.lock = threading.Lock()
                self.box = types.SimpleNamespace(seen=[])
                self.index: dict[str, list[str]] = {'names': []}
                super().__init__(fname)

            def write_block(self, value: dict, file, *, name: str) -> None:
                self.box.seen.append(name)
                self.index['names'].append(name)
                self.index['last'] = [name]
                super().write_block(value, file, name=name)

        dumper = Kept(os.path.join(self.tmpdir, 'kept.lines'))
        lock, box, names = dumper.lock, dumper.box, dumper.index['names']
        with self.assertRaises(DumperError):
            dumper({'ok': 1, 'bad': 2.5}, name='bad')
        self.assertIs(dumper.lock, lock)
        self.assertIs(dumper.box, box)
        self.assertEqual(box.seen, ['bad'])
        self.assertEqual(dumper.index, {'names': ['bad']})
        self.assertIs(dumper.index['names'], names)

    def test_record_positions_count_from_the_append_point(self) -> None:
        """The in-memory record a block is encoded to takes and gives positions offset to start at the append point."""
        record = Record(10)
        self.assertEqual(record.seek(10), 10)
        record.write('abc')
        self.assertEqual(record.tell(), 13)
        self.assertEqual(record.seek(0, os.SEEK_CUR), 13)
        self.assertEqual(record.seek(11), 11)
        self.assertEqual(record.seek(0, os.SEEK_END), 13)
        self.assertEqual(record.getvalue(), 'abc')

    def test_record_writes_where_it_was_sought(self) -> None:
        """A write after a seek back into the record overwrites from that position (#181)."""
        record = Record(10)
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

    def test_unsupported_type_never_opens_the_file(self) -> None:
        """A block is encoded before the file is opened, so one that fails to encode never opens it: a removed file
        stays removed, and its error carries no note (#144, #224)."""
        for dumper_cls, ext in DUMPERS:
            with self.subTest(dumper=dumper_cls.__name__):
                path = os.path.join(self.tmpdir, f'removed.{ext}')
                dumper = dumper_cls(path)
                os.remove(path)
                with self.assertRaises(DumperError) as context:
                    dumper({'x': object()}, name='x')
                self.assertFalse(getattr(context.exception, '__notes__', None))
                self.assertFalse(os.path.exists(path))


class TestFailedWrite(unittest.TestCase):
    """A write that fails partway, as on a full disk, is cut back off the file, and the blocks after it read back clean
    (#224)."""

    #: A block far longer than the room :func:`file_size_limit` leaves it.
    BIG = {'big': 'Z' * 10000}

    def setUp(self) -> None:
        # Each skip file_size_limit() would take inside a subTest, whose skip pytest passes, is taken here: Windows
        # has no resource module, and each limit set below is a small file and 1000 bytes, under 64 KiB.
        try:
            import resource  # pylint: disable=import-outside-toplevel
        except ImportError:
            self.skipTest('no resource module to limit the file size with')
        if not hasattr(signal, 'SIGXFSZ'):
            self.skipTest('no SIGXFSZ to ignore')
        hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
        if hard != resource.RLIM_INFINITY and hard < 64 * 1024:
            self.skipTest('the hard file size limit is below 64 KiB')
        self.tmpdir = make_tempdir(self)

    @staticmethod
    def read(path: str) -> bytes:
        with open(path, 'rb') as file:
            return file.read()

    def clean(self, dumper_cls: type, ext: str) -> bytes:
        """The file a dump of the two small blocks alone writes."""
        path = os.path.join(self.tmpdir, f'clean.{ext}')
        dumper_cls(path)({'n': 1}, name='first')({'n': 2}, name='second')
        if dumper_cls is dictdumper.JSON:
            self.assertEqual(load_json(path), {'first': {'n': 1}, 'second': {'n': 2}})
        if dumper_cls is dictdumper.PLIST:
            self.assertEqual(load_plist(path), {'first': {'n': 1}, 'second': {'n': 2}})
        return self.read(path)

    def test_first_and_later_block(self) -> None:
        for dumper_cls, ext in DUMPERS:
            clean = self.clean(dumper_cls, ext)
            for prior in (0, 1):
                with self.subTest(dumper=dumper_cls.__name__, prior=prior):
                    path = os.path.join(self.tmpdir, f'failed_{prior}.{ext}')
                    dumper = dumper_cls(path)
                    if prior:
                        dumper({'n': 1}, name='first')
                    before = self.read(path)
                    with file_size_limit(self, len(before) + 1000), self.assertRaises(OSError) as context:
                        dumper(self.BIG, name='big')
                    self.assertEqual(context.exception.errno, errno.EFBIG)
                    self.assertFalse(getattr(context.exception, '__notes__', None))
                    self.assertEqual(self.read(path), before)
                    if not prior:
                        dumper({'n': 1}, name='first')
                    dumper({'n': 2}, name='second')
                    self.assertEqual(self.read(path), clean)

    def test_restore_fails_too(self) -> None:
        """The block's own error is raised, noting the failed restore, and the next block that succeeds repairs the
        file."""
        real_open = open

        def full_after_first(file: str, *args: object, **kwargs: object) -> object:
            """Open ``file`` the first time; on a later call, raise as a full disk would."""
            opened.append(file)
            if len(opened) > 1:
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), file)
            return real_open(file, *args, **kwargs)

        for dumper_cls, ext in DUMPERS:
            clean = self.clean(dumper_cls, ext)
            with self.subTest(dumper=dumper_cls.__name__):
                path = os.path.join(self.tmpdir, f'failed.{ext}')
                dumper = dumper_cls(path)
                dumper({'n': 1}, name='first')
                before = self.read(path)
                opened: list[str] = []
                with file_size_limit(self, len(before) + 1000):
                    with mock.patch('dictdumper.dumper.open', full_after_first, create=True):
                        with self.assertRaises(OSError) as context:
                            dumper(self.BIG, name='big')
                self.assertEqual(context.exception.errno, errno.EFBIG)
                failure = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), path)
                self.assertEqual(context.exception.__notes__,
                                 [f'{path} was not restored ({failure}); the next block that succeeds repairs it'])
                self.assertGreater(len(self.read(path)), len(clean))
                dumper({'n': 2}, name='second')
                self.assertEqual(self.read(path), clean)


class TestEncoding(unittest.TestCase):
    """Output is UTF-8 whatever the locale, as the PLIST and XML headers declare (#143)."""

    #: Prints the locale encoding, then dumps a non-ASCII block with PLIST and Tree. With a Tree whose head and tail
    #: are non-ASCII, it dumps a block that fails in the file, so ``_restore`` rewrites the tail. ASCII itself, for the
    #: command line.
    CODE = (
        'import contextlib, locale, sys, dictdumper\n'
        'print(locale.getencoding() if sys.version_info >= (3, 11) else locale.getpreferredencoding(False),\n'
        '      flush=True)\n'
        'dictdumper.PLIST(sys.argv[1])({"k": "caf\\u00e9"}, name="na\\u00efve")\n'
        'dictdumper.Tree(sys.argv[2])({"k": "caf\\u00e9"}, name="na\\u00efve")\n'
        'class Marked(dictdumper.Tree):\n'
        '    _hsrt, _hend = "# caf\\u00e9\\n", "# na\\u00efve\\n"\n'
        '    def _append(self, text, file):\n'
        '        super()._append(text, file)\n'
        '        if text:\n'
        '            raise OSError("the disk is full")\n'
        'with contextlib.suppress(OSError):\n'
        '    Marked(sys.argv[3])({"k": "v"}, name="b")\n'
    )

    def test_non_ascii_under_an_ascii_locale(self) -> None:
        """Each file is UTF-8, a head and tail included, as ``_dump_header`` writes them and ``_restore`` the tail."""
        tmpdir = make_tempdir(self)
        plist, tree = os.path.join(tmpdir, 'out.plist'), os.path.join(tmpdir, 'out.txt')
        marked = os.path.join(tmpdir, 'marked.txt')
        env = dict(os.environ, PYTHONUTF8='0', LC_ALL='C')
        result = subprocess.run([sys.executable, '-c', self.CODE, plist, tree, marked],  # nosec
                                capture_output=True, text=True, env=env, check=False)
        if result.stdout.strip().lower().replace('-', '') == 'utf8':
            self.skipTest('the C locale is UTF-8 here')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(load_plist(plist), {'na\u00efve': {'k': 'caf\u00e9'}})
        self.assertEqual(read_text(tree), 'na\u00efve\n  |-- k -> caf\u00e9\n')
        self.assertEqual(read_text(marked), '# caf\u00e9\n# na\u00efve\n')


class TestLineEndings(unittest.TestCase):
    """A file's lines end in LF on every platform (#460)."""

    #: How each dumper spells the carriage return in ``'c\rd'``.
    ESCAPED_CR = {dictdumper.JSON: b'c\\rd', dictdumper.JSONL: b'c\\rd', dictdumper.PLIST: b'c&#13;d',
                  dictdumper.TOML: b'c\\rd', dictdumper.Tree: b'c\\rd', dictdumper.YAML: b'c\\rd', Lines: b'c\\rd'}

    def dump(self, dumper_cls: type, path: str) -> bytes:
        """Dump a head, two blocks, a block holding a line feed and a carriage return, and a block that fails in the
        file, so that ``_restore`` writes the tail back, and return the file's bytes."""
        dumper = type(dumper_cls.__name__, (dumper_cls,), {'_append': stop_append})(path)
        dumper({'n': 1}, name='first')({'n': 2}, name='second')({'feed': 'a\nb', 'cr': 'c\rd'}, name='text')
        with self.assertRaises(Interrupt):
            dumper({'bad': 'stop'}, name='bad')
        with open(path, 'rb') as file:
            return file.read()

    def test_lf_where_open_defaults_to_crlf(self) -> None:
        """With ``open`` writing CRLF unless given a ``newline``, as on Windows, a dump writes the bytes it writes
        with the real ``open``, a carriage return in the data still escaped."""
        real_open = open
        opened: list[str] = []

        def windows_open(file: str, mode: str = 'r', *args: object, **kwargs: object) -> object:
            """Open ``file``, writing a line feed as CRLF in text mode unless ``newline`` is given."""
            opened.append(file)
            if 'b' not in mode and kwargs.get('newline') is None:
                kwargs['newline'] = '\r\n'
            return real_open(file, mode, *args, **kwargs)

        tmpdir = make_tempdir(self)
        for dumper_cls, ext in DUMPERS:
            with self.subTest(dumper=dumper_cls.__name__):
                clean = self.dump(dumper_cls, os.path.join(tmpdir, f'clean.{ext}'))
                opened.clear()
                with mock.patch('dictdumper.dumper.open', windows_open, create=True):
                    data = self.dump(dumper_cls, os.path.join(tmpdir, f'crlf.{ext}'))
                self.assertTrue(opened)
                self.assertEqual(data, clean)
                self.assertNotIn(b'\r', data)
                self.assertIn(self.ESCAPED_CR[dumper_cls], data)


class TestRegistry(unittest.TestCase):
    """``register`` and ``__type__``: a registry per dumper, looked up along the value's MRO (#165)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, dumper_cls: type, value: object, ext: str = 'lines') -> str:
        """The text ``dumper_cls`` writes for ``{'v': value}`` alone."""
        path = os.path.join(self.tmpdir, f'out.{ext}')
        dumper_cls(path)({'v': value}, name='a')
        return read_text(path)

    def test_subclass_has_a_registry_of_its_own(self) -> None:
        local = type('Local', (Lines,), {})
        self.assertEqual(local.__type__, {})
        local.register(Amount, str)
        self.assertEqual(local.__type__, {Amount: str})
        self.assertNotIn(Amount, Lines.__type__)

    def test_entry_reaches_subclasses_registered_later_or_earlier(self) -> None:
        """A subclass sees its base's entries, including one registered after the subclass was defined."""
        base = type('Base', (Lines,), {})
        child = type('Child', (base,), {})
        base.register(Amount, str)
        self.assertEqual(self.dump(child, Amount('1.5')), "BEGIN\na: v='1.5'\nEND\n")
        self.assertEqual(self.dump(base, Amount('1.5')), "BEGIN\na: v='1.5'\nEND\n")
        with self.assertRaises(DumperError):
            self.dump(Lines, Amount('1.5'))

    def test_register_returns_the_encoder(self) -> None:
        local = type('Local', (Lines,), {})
        self.assertIs(local.register(Amount, str), str)

    def test_false_encoder_is_an_entry(self) -> None:
        """Only ``None`` is no encoder: a callable that is false registers, and encodes the value."""
        class Empty:
            def __len__(self) -> int:
                return 0

            def __call__(self, o: object) -> str:
                return 'empty'

        local = type('Local', (Lines,), {})
        encoder = Empty()
        self.assertIs(local.register(Amount, encoder), encoder)
        self.assertEqual(self.dump(local, Amount('1')), "BEGIN\na: v='empty'\nEND\n")

    def test_register_as_a_decorator(self) -> None:
        local = type('Local', (Lines,), {})

        @local.register(Amount)
        def encode(o: Amount) -> str:
            return f'D{o}'

        self.assertEqual(encode(Amount('2')), 'D2')
        self.assertIs(local.__type__[Amount], encode)
        self.assertEqual(self.dump(local, Amount('2')), "BEGIN\na: v='D2'\nEND\n")

    def test_entry_takes_subtypes(self) -> None:
        class Money(Amount):
            pass

        local = type('Local', (Lines,), {})
        local.register(Amount, str)
        self.assertEqual(self.dump(local, Money('3')), "BEGIN\na: v='3'\nEND\n")

    def test_user_subtype_beats_a_built_in_base(self) -> None:
        """An entry for a subtype of a built-in type wins over the built-in one, as first-match lookup never let it."""
        class Flag(int):
            pass

        flags = type('Flags', (dictdumper.JSON,), {})
        flags.register(Flag, lambda o: 'on' if o else 'off')
        path = os.path.join(self.tmpdir, 'flags.json')
        flags(path)({'f': Flag(1), 'n': 1, 'l': [Flag(0)]}, name='a')
        self.assertEqual(load_json(path), {'a': {'f': 'on', 'n': 1, 'l': ['off']}})

    def test_subclass_replaces_an_inherited_entry_silently(self) -> None:
        """Subclassing is how an entry is overridden: silent, and the shipped dumper keeps its own (#165)."""
        hexed = type('Hexed', (dictdumper.JSON,), {})
        with catch_warnings(action='error'):
            hexed.register(bytes, bytes.hex)
        path = os.path.join(self.tmpdir, 'hexed.json')
        hexed(path)({'b': b'hi'}, name='a')
        self.assertEqual(load_json(path), {'a': {'b': '6869'}})
        self.dump(dictdumper.JSON, b'hi', 'json')
        self.assertEqual(load_json(os.path.join(self.tmpdir, 'out.json')),
                         {'a': {'v': {'type': 'bytes', 'value': 'hi', 'hex': '6869'}}})

        for base in SHIPPED:
            with self.subTest(base=base.__name__):
                local = type('Local', (base,), {})
                inherited = dict(base.__type__)
                with catch_warnings(action='error'):
                    for type_ in (tuple, int):
                        local.register(type_, repr)
                self.assertEqual(local.__type__, {tuple: repr, int: repr})
                self.assertEqual(base.__type__, inherited)

    def test_replacing_its_own_entry_warns(self) -> None:
        local = type('Local', (Lines,), {})
        local.register(Amount, str)
        message = 'Local replaces its entry for Amount'
        with self.assertWarnsRegex(RegistryWarning, message) as context:
            local.register(Amount, repr)
        self.assertEqual(context.filename, __file__)
        self.assertIs(local.__type__[Amount], repr)

        with self.assertWarns(RegistryWarning) as context:
            local.register(Amount)(str)
        self.assertEqual(context.filename, __file__)
        self.assertIs(local.__type__[Amount], str)

    def test_encoders_chain_until_a_writer(self) -> None:
        """An encoder's result is encoded in turn: here a ``tuple``, which ``Dumper`` records with its items."""
        local = type('Local', (dictdumper.JSON,), {})
        local.register(Amount, lambda o: (str(o),))
        path = os.path.join(self.tmpdir, 'chain.json')
        local(path)({'d': Amount('1.5')}, name='a')
        self.assertEqual(load_json(path), {'a': {'d': {'type': 'tuple', 'value': ['1.5']}}})

    def test_encode_returns_what_the_writer_gets(self) -> None:
        dumper = dictdumper.JSON(os.path.join(self.tmpdir, 'encode.json'))
        self.assertEqual(dumper.encode((1,)), ({'type': 'tuple', 'value': [1]}, dumper._append_object))
        self.assertEqual(dumper.encode('text'), ('text', dumper._append_string))
        with self.assertRaises(DumperError):
            dumper.encode(object())

    def test_encoder_returning_its_input_raises(self) -> None:
        local = type('Local', (Lines,), {})
        local.register(Amount, lambda o: o)
        path = os.path.join(self.tmpdir, 'same.lines')
        dumper = local(path)
        with self.assertRaisesRegex(DumperError, '^encoding runs past 100 steps: Amount -> Amount$'):
            dumper({'v': Amount('1')}, name='a')
        self.assertEqual(read_text(path), 'BEGIN\nEND\n')

    def test_encoders_forming_a_cycle_raise(self) -> None:
        """Encoders returning each other's types raise past the step cap, naming them, rather than without end."""
        class Ping:
            pass

        class Pong:
            pass

        local = type('Local', (Lines,), {})
        local.register(Ping, lambda o: Pong())
        local.register(Pong, lambda o: Ping())
        path = os.path.join(self.tmpdir, 'cycle.lines')
        dumper = local(path)
        with self.assertRaisesRegex(DumperError, '^encoding runs past 100 steps: Ping -> Pong -> Ping$'):
            dumper({'v': Ping()}, name='a')
        self.assertEqual(read_text(path), 'BEGIN\nEND\n')

    def test_invalid_registrations_raise(self) -> None:
        """A string entry must name a method, so one naming an attribute that is none, such as ``kind``, raises too."""
        local = type('Local', (Lines,), {})
        for args, message in (((1, str), 'registers a type, not 1'),
                              ((Amount, 1), 'needs an encoder or a method name for Amount, not 1'),
                              ((Amount, 'write_amount'), "has no method 'write_amount' to write Amount"),
                              ((Amount, '_hsrt'), "has no method '_hsrt' to write Amount"),
                              ((Amount, 'kind'), "has no method 'kind' to write Amount")):
            with self.subTest(args=args):
                with self.assertRaisesRegex(TypeError, message):
                    local.register(*args)
                self.assertEqual(local.__type__, {})

    def test_invalid_class_body_raises(self) -> None:
        """A body's ``__type__`` is checked as ``register`` checks it, and the tuple form it replaces is refused."""
        for body, message in (({Amount: 'write_amount'}, "has no method 'write_amount'"),
                              ({Amount: '_hsrt'}, "has no method '_hsrt'"),
                              ({Amount: 'kind'}, "has no method 'kind'"),
                              ({'str': 'write_text'}, "registers a type, not 'str'"),
                              (((str, 'text'),), r'Bad\.__type__ maps types to entries, not a tuple')):
            with self.subTest(body=body):
                with self.assertRaisesRegex(TypeError, message):
                    type('Bad', (Lines,), {'__type__': body})

    def test_class_keywords_are_closed(self) -> None:
        with self.assertRaisesRegex(TypeError, 'keyword'):
            types.new_class('Bad', (Lines,), {'bogus': 1})


class TestRegisteredEncoder(unittest.TestCase):
    """An encoder registered on a subclass of a built-in dumper reaches every value it writes (#165)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, dumper_cls: type, ext: str) -> str:
        local = type('Local', (dumper_cls,), {})
        local.register(Amount, str)
        path = os.path.join(self.tmpdir, f'out.{ext}')
        local(path)({'d': Amount('1.5'), 'l': [Amount('2')]}, name='x')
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

    def test_built_in_dumper_is_untouched(self) -> None:
        for dumper_cls, ext in ((dictdumper.JSON, 'json'), (dictdumper.PLIST, 'plist'), (dictdumper.Tree, 'txt')):
            self.dump(dumper_cls, ext)
            with self.subTest(dumper=dumper_cls.__name__):
                with self.assertRaises(DumperError):
                    dumper_cls(os.path.join(self.tmpdir, f'raw.{ext}'))({'d': Amount('1.5')}, name='x')


class TestShippedDumpers(unittest.TestCase):
    """Registering on a shipped dumper works but warns, pointing to a subclass; its own entries do not (#165)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def marker(self, cls: type) -> type:
        """A type of the test's own, whose entry on ``cls`` goes when the test ends."""
        marker = type('Marker', (), {})
        self.addCleanup(cls.__type__.pop, marker, None)
        return marker

    def test_registering_on_a_shipped_dumper_warns(self) -> None:
        for cls in SHIPPED:
            with self.subTest(cls=cls.__name__):
                marker = self.marker(cls)
                with self.assertWarnsRegex(RegistryWarning,
                                           f'^{cls.__name__} ships with dictdumper: register on a subclass') as context:
                    cls.register(marker, repr)
                self.assertEqual(context.filename, __file__)
                self.assertIs(cls.__type__[marker], repr)

        marker = self.marker(dictdumper.JSON)
        with self.assertWarnsRegex(RegistryWarning, '^JSON ships with dictdumper') as context:
            dictdumper.JSON.register(marker)(repr)
        self.assertEqual(context.filename, __file__)

    def test_a_clash_on_a_shipped_dumper_warns_twice(self) -> None:
        """Registering a type a shipped dumper holds warns that it ships, and that it replaces the entry."""
        self.addCleanup(dictdumper.JSON.__type__.__setitem__, bytes, dictdumper.JSON.__type__[bytes])
        with catch_warnings(record=True, action='always') as caught:
            dictdumper.JSON.register(bytes, bytes.hex)
        self.assertCountEqual([str(item.message) for item in caught], [
            'JSON ships with dictdumper: register on a subclass, which leaves it untouched',
            'JSON replaces its entry for bytes',
        ])
        self.assertEqual([(item.category, item.filename) for item in caught], [(RegistryWarning, __file__)] * 2)
        self.assertIs(dictdumper.JSON.__type__[bytes], bytes.hex)

    def test_registering_on_a_shipped_dumper_still_works(self) -> None:
        marker = self.marker(dictdumper.JSON)
        with catch_warnings(action='ignore', category=RegistryWarning):
            dictdumper.JSON.register(marker, lambda o: 'marked')
        path = os.path.join(self.tmpdir, 'out.json')
        dictdumper.JSON(path)({'m': marker()}, name='a')
        self.assertEqual(load_json(path), {'a': {'m': 'marked'}})

    def test_own_registrations_are_silent(self) -> None:
        """``_register`` warns on a shipped dumper only for ``register``, which passes ``explicit``."""
        for cls in SHIPPED:
            with self.subTest(cls=cls.__name__):
                marker = self.marker(cls)
                with catch_warnings(action='error'):
                    cls._register(marker, repr)  # pylint: disable=protected-access
                self.assertIs(cls.__type__[marker], repr)

    def test_a_lookalike_module_is_not_shipped(self) -> None:
        """A subclass in a module whose name only starts with ``dictdumper`` registers silently."""
        cls = type('Mine', (dictdumper.JSON,), {'__module__': 'dictdumper_ext'})
        with catch_warnings(action='error'):
            cls.register(self.marker(cls), repr)


def tag_ints(self: Dumper, o: object) -> object:
    """An ``object_hook`` tagging each :obj:`int`, though not a :obj:`bool`, with the dumper's kind."""
    return f'{self.kind}:{o}' if type(o) is int else o  # pylint: disable=unidiomatic-typecheck


def counting(seen: list) -> Callable[[Dumper, object], object]:
    """An ``object_hook`` recording in ``seen`` each value it is called on."""
    def object_hook(self: Dumper, o: object) -> object:  # pylint: disable=unused-argument
        seen.append(o)
        return o
    return object_hook


class Step:
    """A value ``default`` steps down a countdown, each step of the same type."""

    def __init__(self, n: int) -> None:
        self.n = n


def step_down(self: Dumper, o: Step) -> object:  # pylint: disable=unused-argument
    """A ``default`` turning ``Step(n)`` into ``Step(n - 1)``, and ``Step(0)`` into text."""
    return Step(o.n - 1) if o.n else 'done'


def fresh_type(self: Dumper, o: object) -> object:  # pylint: disable=unused-argument
    """A ``default`` returning a value of a new type at each step, then text after 150 steps."""
    n = getattr(o, 'n', -1) + 1
    return type(f'T{n}', (), {'n': n})() if n < 150 else 'done'


def tag_all(self: Dumper, o: object) -> object:
    """A ``default`` writing what no entry takes as text, tagged with the dumper's kind."""
    return f'{self.kind}:{o}'


class TestHooks(unittest.TestCase):
    """Per instance, ``object_hook`` converts each value before its lookup, ``default`` what no entry takes (#165)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, dumper_cls: type, ext: str, value: dict, **hooks) -> str:
        path = os.path.join(self.tmpdir, f'{"_".join(hooks)}.{ext}')
        type('Local', (dumper_cls,), hooks)(path)(value, name='x')
        return path

    def test_object_hook_comes_before_the_registry(self) -> None:
        value = {'n': 1, 'b': True, 'l': [2]}
        self.assertEqual(load_json(self.dump(dictdumper.JSON, 'json', value, object_hook=tag_ints)),
                         {'x': {'n': 'json:1', 'b': True, 'l': ['json:2']}})
        self.assertEqual(load_plist(self.dump(dictdumper.PLIST, 'plist', value, object_hook=tag_ints)),
                         {'x': {'n': 'plist:1', 'b': True, 'l': ['plist:2']}})
        self.assertEqual(read_text(self.dump(dictdumper.Tree, 'txt', value, object_hook=tag_ints)),
                         'x\n  |-- n -> txt:1\n  |-- b -> True\n  |-- l\n        |--> txt:2\n')
        self.assertEqual(read_text(self.dump(Lines, 'lines', {'n': 1, 'b': True}, object_hook=tag_ints)),
                         "BEGIN\nx: n='lines:1' b=yes\nEND\n")

    def test_object_hook_runs_once_per_value(self) -> None:
        """Not again on what an encoder returns, nor on an array item a format encodes before writing it."""
        def double(self: Dumper, o: object) -> object:  # pylint: disable=unused-argument
            return o * 2 if type(o) is int else o  # pylint: disable=unidiomatic-typecheck

        value = {'d': Amount('3'), 'n': 3, 'l': [3, {'n': 3}]}
        paths = {}
        for dumper_cls, ext in ((dictdumper.JSON, 'json'), (dictdumper.Tree, 'txt')):
            local = type('Local', (dumper_cls,), {'object_hook': double})
            local.register(Amount, int)
            paths[ext] = os.path.join(self.tmpdir, f'once.{ext}')
            local(paths[ext])(value, name='x')
        self.assertEqual(load_json(paths['json']), {'x': {'d': 3, 'n': 6, 'l': [6, {'n': 6}]}})
        self.assertEqual(read_text(paths['txt']), (
            'x\n'
            '  |-- d -> 3\n'
            '  |-- n -> 6\n'
            '  |-- l\n'
            '        |--> 6\n'
            '        |--> --\n'
            '              |-- n -> 6\n'
        ))

    def test_object_hook_runs_once_per_written_value(self) -> None:
        """A counting hook is called as many times as there are values written, on each format (#165)."""
        nested = {'n': 1, 's': 'x', 'l': [1, {'b': True}], 'd': {'f': 2.5}}
        written = [1, 'x', [1, {'b': True}], 1, {'b': True}, True, {'f': 2.5}, 2.5]
        flat = {'n': 1, 's': 'x', 'f': False}
        for dumper_cls, ext, value, values in ((dictdumper.JSON, 'json', nested, written),
                                               (dictdumper.JSONL, 'jsonl', nested, written),
                                               (dictdumper.PLIST, 'plist', nested, written),
                                               (dictdumper.TOML, 'toml', nested, written),
                                               (dictdumper.Tree, 'txt', nested, written),
                                               (dictdumper.YAML, 'yaml', nested, written),
                                               (Lines, 'lines', flat, [1, 'x', False])):
            with self.subTest(dumper=dumper_cls.__name__):
                seen: list = []
                self.dump(dumper_cls, ext, value, object_hook=counting(seen))
                self.assertEqual(len(seen), len(values))
                self.assertEqual(sorted(map(repr, seen)), sorted(map(repr, values)))

    def test_default_takes_what_no_entry_takes(self) -> None:
        value = {'d': Amount('1.5'), 'l': [Amount('2')]}
        self.assertEqual(load_json(self.dump(dictdumper.JSON, 'json', value, default=tag_all)),
                         {'x': {'d': 'json:1.5', 'l': ['json:2']}})
        self.assertEqual(load_plist(self.dump(dictdumper.PLIST, 'plist', value, default=tag_all)),
                         {'x': {'d': 'plist:1.5', 'l': ['plist:2']}})
        self.assertEqual(read_text(self.dump(dictdumper.Tree, 'txt', value, default=tag_all)),
                         'x\n  |-- d -> txt:1.5\n  |-- l\n        |--> txt:2\n')
        self.assertEqual(read_text(self.dump(Lines, 'lines', {'d': Amount('1.5')}, default=tag_all)),
                         "BEGIN\nx: d='lines:1.5'\nEND\n")

    def test_default_refuses_by_default(self) -> None:
        dumper = Lines(os.path.join(self.tmpdir, 'refused.lines'))
        with self.assertRaisesRegex(DumperError, '^unsupported content type: Amount$'):
            dumper.default(Amount('1'))

    def test_default_returning_its_input_raises(self) -> None:
        local = type('Local', (Lines,), {'default': lambda self, o: o})
        with self.assertRaisesRegex(DumperError, '^encoding runs past 100 steps: Amount -> Amount$'):
            local(os.path.join(self.tmpdir, 'same.lines'))({'v': Amount('1')}, name='a')

    def test_steps_of_the_same_type_end(self) -> None:
        """A chain revisiting a type is no cycle while it ends within the step cap (#165)."""
        local = type('Local', (Lines,), {'default': step_down})
        limit = dictdumper.dumper._MAX_STEPS  # pylint: disable=protected-access
        self.assertEqual(limit, 100)
        for n in (2, limit - 1):
            with self.subTest(n=n):
                path = os.path.join(self.tmpdir, f'steps_{n}.lines')
                local(path)({'v': Step(n)}, name='a')
                self.assertEqual(read_text(path), "BEGIN\na: v='done'\nEND\n")
        with self.assertRaisesRegex(DumperError, '^encoding runs past 100 steps: Step -> Step$'):
            local(os.path.join(self.tmpdir, 'past.lines'))({'v': Step(limit)}, name='a')

    def test_steps_through_new_types_stop_at_the_cap(self) -> None:
        """A chain that never revisits a type is still refused at the step cap, naming every type it passed."""
        local = type('Local', (Lines,), {'default': fresh_type})
        with self.assertRaises(DumperError) as context:
            local(os.path.join(self.tmpdir, 'fresh.lines'))({'v': Amount('1')}, name='a')
        chain = str(context.exception).split(': ', 1)[1].split(' -> ')
        self.assertEqual(chain, ['Amount', *(f'T{n}' for n in range(99))])


class TestGoldenFiles(unittest.TestCase):
    """``python -m tests._support`` rewrites each golden file from the current dumpers, which already write them."""

    def test_regenerating_writes_each_golden_file_as_it_is(self) -> None:
        fixtures = os.path.join(make_tempdir(self), 'fixtures')
        with mock.patch.object(_support, 'FIXTURES', fixtures):
            _support.regenerate()
        for fmt in _support.GOLDEN_FORMATS:
            with self.subTest(fmt=fmt):
                names = sorted(os.listdir(os.path.join(_support.FIXTURES, fmt)))
                self.assertEqual(sorted(os.listdir(os.path.join(fixtures, fmt))), names)
                for name in names:
                    with open(os.path.join(fixtures, fmt, name), 'rb') as file:
                        written = file.read()
                    # As check_golden reads a golden file, so a checkout that writes it with CRLF still matches.
                    self.assertEqual(written, read_text(os.path.join(_support.FIXTURES, fmt, name)).encode('utf-8'))

    def test_run_as_a_module_it_rewrites_each_stale_golden_file(self) -> None:
        """Over a copy of the helpers whose golden files are stale, each comes back as the dumpers write it."""
        tests = os.path.join(make_tempdir(self), 'tests')
        here = os.path.dirname(os.path.abspath(_support.__file__))
        shutil.copytree(_support.FIXTURES, os.path.join(tests, 'fixtures'))
        for name in ('__init__.py', '_bash.py', '_support.py'):
            shutil.copyfile(os.path.join(here, name), os.path.join(tests, name))
        for fmt in _support.GOLDEN_FORMATS:
            for name in os.listdir(os.path.join(tests, 'fixtures', fmt)):
                with open(os.path.join(tests, 'fixtures', fmt, name), 'wb') as file:
                    file.write(b'stale\n')
        # The copy's directory comes first on the path of `-m`, ahead of the package's.
        env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(dictdumper.__file__))))
        env.pop('PYTHONSAFEPATH', None)
        result = subprocess.run([sys.executable, '-m', 'tests._support'], cwd=os.path.dirname(tests),  # nosec
                                capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        for fmt in _support.GOLDEN_FORMATS:
            for name in sorted(os.listdir(os.path.join(_support.FIXTURES, fmt))):
                with self.subTest(fmt=fmt, name=name):
                    with open(os.path.join(tests, 'fixtures', fmt, name), 'rb') as file:
                        written = file.read()
                    self.assertEqual(written, read_text(os.path.join(_support.FIXTURES, fmt, name)).encode('utf-8'))


class TestBooleans(unittest.TestCase):
    """Each format registers ``bool`` itself, so an ``int`` entry never takes a boolean (#165)."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)

    def dump(self, dumper_cls: type, ext: str) -> str:
        local = type('Local', (dumper_cls,), {})
        local.register(int, lambda o: f'int {o}')
        path = os.path.join(self.tmpdir, f'out.{ext}')
        local(path)({'b': True, 'n': 1}, name='x')
        return path

    def test_each_format_registers_bool(self) -> None:
        for cls in (dictdumper.JSON, dictdumper.PLIST, dictdumper.TOML, dictdumper.Tree, dictdumper.YAML):
            with self.subTest(cls=cls.__name__):
                self.assertIn(bool, vars(cls)['__type__'])

    def test_json(self) -> None:
        self.assertEqual(load_json(self.dump(dictdumper.JSON, 'json')), {'x': {'b': True, 'n': 'int 1'}})

    def test_plist(self) -> None:
        self.assertEqual(load_plist(self.dump(dictdumper.PLIST, 'plist')), {'x': {'b': True, 'n': 'int 1'}})

    def test_tree(self) -> None:
        self.assertEqual(read_text(self.dump(dictdumper.Tree, 'txt')), 'x\n  |-- b -> True\n  |-- n -> int 1\n')


class TestRecords(unittest.TestCase):
    """The records ``Dumper`` registers for the types a format may have no form for (#151)."""

    def test_every_entry_has_a_case(self) -> None:
        """Each type ``Dumper`` records, and each Tree writes by its ``repr``, is round-tripped by a format's tests."""
        covered = {klass for value in dict(ATOMS, **CONTAINERS).values() for klass in type(value).__mro__}
        # JSON and Tree write it natively, so only tests/test_plist_unit.py has a case
        covered.add(datetime.time)
        reprs = {type_ for type_, entry in vars(dictdumper.Tree)['__type__'].items() if entry is repr}
        self.assertLessEqual(set(vars(Dumper)['__type__']) | reprs, covered)

    def test_records_come_before_default(self) -> None:
        """``default`` sees no recorded type; a subclass registers one to write it another way."""
        local = type('Local', (dictdumper.JSON,), {'default': tag_all})
        path = os.path.join(make_tempdir(self), 'out.json')
        local(path)({'d': decimal.Decimal('1.5'), 'a': Amount('2')}, name='x')
        self.assertEqual(load_json(path), {'x': {'d': {'type': 'Decimal', 'value': '1.5'}, 'a': 'json:2'}})

    def test_tree_keeps_only_the_records_of_items(self) -> None:
        """Tree writes each other type ``Dumper`` records natively or by its ``repr``."""
        tree = vars(dictdumper.Tree)['__type__']
        self.assertEqual({type_ for type_ in vars(Dumper)['__type__'] if type_ not in tree},
                         {tuple, set, frozenset, collections.deque, array.array, types.SimpleNamespace})

    def test_new_built_ins_only_where_the_interpreter_has_them(self) -> None:
        """Each shipped dumper has an entry for frozendict and one for sentinel, Python 3.15's built-ins, where the
        interpreter has the type, and none naming it where it does not (#584)."""
        for cls in (dictdumper.JSON, dictdumper.JSONL, dictdumper.PLIST, dictdumper.TOML, dictdumper.Tree,
                    dictdumper.YAML):
            names = {type_.__name__ for klass in cls.__mro__ if issubclass(klass, Dumper)
                     for type_ in vars(klass)['__type__']}
            with self.subTest(cls=cls.__name__):
                self.assertEqual('frozendict' in names, FROZENDICT is not None)
                self.assertEqual('sentinel' in names, SENTINEL is not None)


@contextlib.contextmanager
def file_size_limit(test: unittest.TestCase, size: int) -> Iterator[None]:
    """Refuse writes past ``size`` bytes of a file, as a full disk would, with ``SIGXFSZ`` ignored so they raise."""
    try:
        import resource  # pylint: disable=import-outside-toplevel
    except ImportError:
        test.skipTest('no resource module to limit the file size with')
    if not hasattr(signal, 'SIGXFSZ'):
        test.skipTest('no SIGXFSZ to ignore')
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    if hard != resource.RLIM_INFINITY and hard < size:
        test.skipTest(f'the hard file size limit is below {size} bytes')
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        signal.signal(signal.SIGXFSZ, handler)


if __name__ == '__main__':
    unittest.main()
