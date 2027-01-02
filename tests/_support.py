"""Helpers shared by the unit tests.

``golden_blocks`` is what the golden-file tests dump, and ``check_golden``
compares each step against ``tests/fixtures/<format>/``. After an intended
output change, ``python -m tests._support`` rewrites the golden files from the
current dumpers; review the diff before committing it. ``BASH_STARTUP`` and
``bash_argv`` are :mod:`tests._bash`'s. The helpers after them port what the tests
use of a Python newer than 3.8, each taking the standard library's own where the
interpreter has it (#639).

"""

from __future__ import annotations

import array
import builtins
import collections
import contextlib
import datetime
import decimal
import enum
import fractions
import importlib.metadata
import io
import ipaddress
import json
import os
import pathlib
import plistlib
import shutil
import struct
import sys
import tempfile
import types
import unittest
import uuid
import warnings
from collections.abc import Callable, Iterator
from typing import Any, TypeVar

import dictdumper
# NOTE: a project pin imports these from tests._bash, since importing this module
# imports dictdumper, which makes the pin none (#252).
from tests._bash import BASH_STARTUP, bash_argv

#: A context manager's type, for :func:`enter_context`.
_T = TypeVar('_T')

# NOTE: each name is the standard library's own from the Python that added it, and a port before it (#639).
if sys.version_info >= (3, 11):
    from typing import Self

    UTC = datetime.UTC
    StrEnum = enum.StrEnum
    catch_warnings = warnings.catch_warnings

    def enter_context(test: unittest.TestCase, manager: contextlib.AbstractContextManager[_T]) -> _T:
        """Enter ``manager`` and exit it once ``test`` finishes."""
        return test.enterContext(manager)
else:
    from typing_extensions import Self

    UTC = datetime.timezone.utc

    class StrEnum(str, enum.Enum):
        """A ``str`` enumeration whose member's ``str()`` is its value, as :class:`enum.StrEnum`'s."""

        __str__ = str.__str__  # type: ignore[assignment]

    @contextlib.contextmanager
    def catch_warnings(*, record: bool = False, action: str | None = None, category: type[Warning] = Warning,
                       lineno: int = 0, append: bool = False) -> Iterator[list[warnings.WarningMessage] | None]:
        """:class:`warnings.catch_warnings`, applying ``action`` on entry as it does from Python 3.11."""
        with warnings.catch_warnings(record=record) as caught:
            if action is not None:
                warnings.simplefilter(action, category, lineno, append)  # type: ignore[arg-type]
            yield caught

    def enter_context(test: unittest.TestCase, manager: contextlib.AbstractContextManager[_T]) -> _T:
        """Enter ``manager`` and exit it once ``test`` finishes, as ``test.enterContext()`` does from Python 3.11."""
        result = type(manager).__enter__(manager)
        test.addCleanup(type(manager).__exit__, manager, None, None, None)
        return result

if sys.version_info >= (3, 9):
    import zoneinfo
else:
    from backports import zoneinfo

#: An IPv6 address with a scope, which :mod:`ipaddress` reads from Python 3.9, and without one before it.
IPV6_ADDRESS = 'fe80::1%eth0' if sys.version_info >= (3, 9) else 'fe80::1'

#: Directory holding the golden files, one subdirectory per format.
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')

#: Golden-file formats: fixture directory -> (dumper, extension).
GOLDEN_FORMATS = {
    'json': (dictdumper.JSON, 'json'),
    'plist': (dictdumper.PLIST, 'plist'),
    'tree': (dictdumper.Tree, 'txt'),
}

#: Values every format that keeps the data writes natively, for its tests to read each back equal to itself.
ROUND_TRIP = {
    'ascii': 'Hello, world!',
    'escapes': 'quote" back\\slash amp& lt< gt> apos\' tab\t newline\n',
    'empty_str': '',
    'zero': 0,
    'negative': -1,
    'int64_max': 2 ** 63 - 1,
    'int64_min': -2 ** 63,
    'float': 2.5,
    'inexact_float': 0.1,
    'negative_float': -0.5,
    'negative_zero': -0.0,
    'tiny_float': 1e-07,
    'fraction_exponent': 1.5e-07,
    'huge_float': 1e+100,
    'true': True,
    'false': False,
    'empty_dict': {},
    'empty_list': [],
    'flat_list': [1, 'two', 3.0, False],
    'nested_list': [[], [1, [2, [3]]], [{}]],
    'list_of_dicts': [{'x': 1}, {'y': []}, {'z': {'w': 'deep'}}],
    'nested_dict': {'a': {'b': {'c': {'d': [True, 0, 'e']}}}, 'f': {}},
}


class Color(enum.Enum):
    """An enumeration, which no format writes natively."""

    RED = 1
    BLUE = 'blue'


class Perm(enum.Flag):
    """A flag, whose combined members have a name of their own."""

    READ = 4
    WRITE = 2


class Text(str, enum.Enum):
    """An enumeration mixing in ``str``, whose ``str()`` is a member's name."""

    B = 'b'


class Number(int, enum.Enum):
    """An enumeration mixing in ``int``, whose ``str()`` is a member's name."""

    A = 1


class Real(float, enum.Enum):
    """An enumeration mixing in ``float``, whose ``str()`` is a member's name."""

    A = 1.5
    NAN = float('nan')
    NEG_INF = float('-inf')


class Pair(complex, enum.Enum):
    """An enumeration mixing in ``complex``, whose ``str()`` is a member's name."""

    A = 1 + 2j


class Bits(enum.IntFlag):
    """An ``int`` flag, whose combined members are ``int`` as well."""

    A = 1
    B = 2


class Whole(int):
    """An ``int`` whose own ``repr()``, and so ``str()``, is not its number."""

    def __repr__(self) -> str:
        return 'other'


class Part(float):
    """A ``float`` whose own ``str()`` is not its number."""

    def __str__(self) -> str:
        return 'other'


#: Members JSON and PLIST write as their value, as values, keys and block names
#: alike, since each is a ``str`` or a number (#248).
MIXIN_MEMBERS = {
    'str_mixin': Text.B,
    'str_enum': StrEnum('Name', {'B': 'b'}).B,
    'int_mixin': Number.A,
    'int_enum': enum.IntEnum('Code', {'A': 1}).A,
    'int_flags': Bits.A | Bits.B,
    'float_mixin': Real.A,
}


class Octets(bytes, enum.Enum):
    """An enumeration mixing in ``bytes``, whose ``str()`` is a member's name."""

    A = b'ab'


class Day(datetime.date, enum.Enum):
    """An enumeration mixing in ``date``, whose ``str()`` is a member's name."""

    A = (2024, 1, 2)


class Moment(datetime.datetime, enum.Enum):
    """An enumeration mixing in ``datetime``, whose ``str()`` is a member's name."""

    A = (2024, 1, 2, 3, 4, 5)


class Clock(datetime.time, enum.Enum):
    """An enumeration mixing in ``time``, whose ``str()`` is a member's name."""

    A = (1, 2, 3)


class Amount(decimal.Decimal, enum.Enum):
    """An enumeration mixing in ``Decimal``, whose ``str()`` is a member's name."""

    A = '1.50'


class Span(datetime.timedelta, enum.Enum):
    """An enumeration mixing in ``timedelta``, whose ``str()`` is a member's name."""

    A = (0, 1)


class Place(pathlib.PurePosixPath, enum.Enum):
    """An enumeration mixing in ``PurePosixPath``, whose ``str()`` is a member's name."""

    A = '/a'


#: Members of an enum mixing in a type that is no ``str`` or number, each with
#: the text its type's ``str()`` gives, which every format writes for it as a key
#: and a block name, and a record holds as its ``value`` (#256).
TYPE_MIXIN_MEMBERS = {
    'bytes_mixin': (Octets.A, "b'ab'"),
    'date_mixin': (Day.A, '2024-01-02'),
    'datetime_mixin': (Moment.A, '2024-01-02 03:04:05'),
    'time_mixin': (Clock.A, '01:02:03'),
    'decimal_mixin': (Amount.A, '1.50'),
    'timedelta_mixin': (Span.A, '0:00:01'),
    'path_mixin': (Place.A, '/a'),
}


class Box:
    """A type an enumeration can mix in, with no ``__str__`` of its own."""

    def __new__(cls, *args: object) -> Self:
        return object.__new__(cls)


class Boxed(Box, enum.Enum):
    """An enumeration mixing in ``Box``, whose ``str()`` is a member's name."""

    A = 1


class Odd(decimal.Decimal):
    """A ``Decimal`` whose own ``str()`` is not its number."""

    def __str__(self) -> str:
        return 'other'


class OddPair(complex):
    """A ``complex`` whose own ``str()`` is not its number, and whose ``__format__`` gives other text."""

    def __str__(self) -> str:
        return 'other'

    def __format__(self, spec: str) -> str:
        return 'formatted'


#: Keys every format writes by their own ``str()``: a member of an enum mixing
#: in nothing, or a type with no ``__str__``, and a subclass that is no member
#: and no ``str`` or number (#256).
OWN_TEXT_KEYS = {
    'plain_enum': (Color.RED, 'Color.RED'),
    'box_mixin': (Boxed.A, 'Boxed.A'),
    'decimal_subclass': (Odd('1.5'), 'other'),
}


#: A named tuple, recorded as a tuple of its type.
Point = collections.namedtuple('Point', 'x y')

#: Values JSON and PLIST write as a record of the fields that rebuild them, and
#: Tree as their ``repr`` (#151).
ATOMS = {
    'complex': 1 + 2j,
    'range': range(1, 10, 2),
    'empty_range': range(0),
    'slice': slice(1, 10, 2),
    'open_slice': slice(None, 5),
    'ellipsis': Ellipsis,
    'not_implemented': NotImplemented,
    'timedelta': datetime.timedelta(days=-1, seconds=2, microseconds=3),
    'timezone': datetime.timezone(datetime.timedelta(hours=8)),
    'named_timezone': datetime.timezone(datetime.timedelta(hours=-3, minutes=-30), 'NST'),
    'utc': datetime.timezone.utc,
    'zoneinfo': zoneinfo.ZoneInfo('UTC'),
    'enum': Color.RED,
    'enum_of_text': Color.BLUE,
    'flag': Perm.READ | Perm.WRITE,
    'decimal': decimal.Decimal('1.50'),
    'signalling_nan': decimal.Decimal('-sNaN12'),
    'fraction': fractions.Fraction(-1, 3),
    'uuid': uuid.UUID(int=1),
    'pure_posix_path': pathlib.PurePosixPath('/a/b'),
    'pure_windows_path': pathlib.PureWindowsPath('C:/a/b'),
    'path': pathlib.Path('a/b'),
    'ipv4_address': ipaddress.IPv4Address('192.0.2.1'),
    'ipv6_address': ipaddress.IPv6Address(IPV6_ADDRESS),
    'ipv4_network': ipaddress.IPv4Network('192.0.2.0/24'),
    'ipv6_network': ipaddress.IPv6Network('2001:db8::/32'),
    'ipv4_interface': ipaddress.IPv4Interface('192.0.2.1/24'),
    'ipv6_interface': ipaddress.IPv6Interface('2001:db8::1/64'),
}

#: Python 3.15's built-ins frozendict (PEP 814) and sentinel (PEP 661), each None where the interpreter lacks it.
FROZENDICT = vars(builtins).get('frozendict')
SENTINEL = vars(builtins).get('sentinel')
#: Why a case of either skips where the interpreter lacks it.
NO_FROZENDICT = 'needs frozendict, a built-in from Python 3.15 (PEP 814)'
NO_SENTINEL = 'needs sentinel, a built-in from Python 3.15 (PEP 661)'


class _Exporter:
    """A class whose buffer is the one its ``__buffer__`` gives, where the interpreter reads that."""

    def __buffer__(self, flags: int, /) -> memoryview:
        return memoryview(b'')


class _Hollow(str):
    """A ``str`` subclass whose ``len()`` is 0."""

    def __len__(self) -> int:
        return 0


def _reads_buffer() -> bool:
    try:
        memoryview(_Exporter())
    except TypeError:
        return False
    return True


#: Whether the interpreter reads a ``__buffer__`` a class defines, as CPython does from 3.12 (PEP 688), and PyPy
#: 3.10 does too (#639).
READS_BUFFER = _reads_buffer()
#: Whether ``str.__str__`` gives a ``str`` subclass's characters as a ``str`` whose ``len()`` is its own, which PyPy
#: 3.10's does not: it stays the subclass's, so a subclass's ``__len__`` reaches Tree through it (#639).
EXACT_STR = len(str.__str__(_Hollow('a'))) == 1
#: Why a test of a ``str`` subclass's characters skips where :data:`EXACT_STR` is false.
NO_EXACT_STR = "PyPy 3.10's str.__str__ keeps a str subclass's __len__ (#639)"
#: The sentinels ATOMS holds where the interpreter has the type, by their repr, which their record holds (#584).
SENTINELS: dict[str, Any] = {}
if SENTINEL is not None:
    SENTINELS.update((repr(item), item) for item in (SENTINEL('MISSING'), SENTINEL('Unset', repr='<unset>')))
    ATOMS.update(sentinel=SENTINELS['MISSING'], sentinel_of_its_own_repr=SENTINELS['<unset>'])

#: The installed ``dictdumper`` distribution, or None where the tests run from a tree with none, as a KTLO leg's do:
#: it builds nothing (#639).
try:
    DISTRIBUTION: importlib.metadata.Distribution | None = importlib.metadata.distribution('dictdumper')
except importlib.metadata.PackageNotFoundError:
    DISTRIBUTION = None
#: Why a case reading the distribution's metadata skips where there is none.
NO_DISTRIBUTION = 'needs dictdumper installed, for its metadata; a KTLO leg runs the tests from the tree (#639)'

#: Values holding a dict where each format lays one out, which :func:`frozen` gives with a frozendict for each (#584).
DICT_SHAPES = {
    'flat': {'a': 1, 'b': 'two'},
    'empty': {},
    'nested': {'a': {'b': {}}, 'c': [{'d': None}, 1]},
    'in_a_list': [1, {'a': 1}, [{}]],
    'list_of_dicts': [{'a': 1}, {'b': [2]}],
    'keyed_by_other_types': {1: 'a', None: 'b'},
}

#: Values every format writes as a record of their items (#151).
CONTAINERS = {
    'deque': collections.deque([1, 'two'], maxlen=3),
    'unbounded_deque': collections.deque(),
    'namedtuple': Point(1, (2,)),
    'set': {1},
    'frozenset': frozenset({'a'}),
    'array': array.array('d', [1.5, float('-inf')]),
    'int_array': array.array('i', [1, -2]),
    'namespace': types.SimpleNamespace(a=1, b=[None]),
}


def _by_name(module: types.ModuleType) -> Callable[[dict], Any]:
    """Rebuild a record whose ``type`` names a class of ``module`` taking its ``value``."""
    return lambda record: getattr(module, record['type'])(record['value'])


def _timezone(record: dict) -> datetime.timezone:
    """Rebuild a ``timezone`` record, naming the zone only where its name is not the default."""
    zone = datetime.timezone(record['offset'])
    return zone if str(zone) == record['value'] else datetime.timezone(record['offset'], record['value'])


#: How a record rebuilds its value, by the type it names. The reader's side of
#: the cycle, sharing no code with the writers.
REBUILD: dict[str, Callable[[dict], Any]] = {
    'complex': lambda record: complex(record['real'], record['imag']),
    'range': lambda record: range(record['start'], record['stop'], record['step']),
    'slice': lambda record: slice(record['start'], record['stop'], record['step']),
    'ellipsis': lambda record: Ellipsis,
    'NotImplementedType': lambda record: NotImplemented,
    'time': lambda record: datetime.time.fromisoformat(record['value']),
    'timedelta': lambda record: datetime.timedelta(record['days'], record['seconds'], record['microseconds']),
    'timezone': _timezone,
    'ZoneInfo': lambda record: zoneinfo.ZoneInfo(record['value']),
    'Color': lambda record: Color[record['name']],
    'Perm': lambda record: Perm(record['value']),
    'Decimal': lambda record: decimal.Decimal(record['value']),
    'Fraction': lambda record: fractions.Fraction(record['value']),
    'UUID': lambda record: uuid.UUID(record['value']),
    **dict.fromkeys(('PurePosixPath', 'PureWindowsPath', 'PosixPath', 'WindowsPath'), _by_name(pathlib)),
    **dict.fromkeys(('IPv4Address', 'IPv6Address', 'IPv4Network', 'IPv6Network', 'IPv4Interface', 'IPv6Interface'),
                    _by_name(ipaddress)),
    'deque': lambda record: collections.deque(record['value'], record['maxlen']),
    'Point': lambda record: Point(*record['value']),
    'tuple': lambda record: tuple(record['value']),
    'set': lambda record: set(record['value']),
    'frozenset': lambda record: frozenset(record['value']),
    'array': lambda record: array.array(record['typecode'], record['value']),
    'SimpleNamespace': lambda record: types.SimpleNamespace(**record['value']),
    # a reader finds a sentinel by the text its record holds
    'sentinel': lambda record: SENTINELS[record['value']],
    # JSON's record of a non-finite float, and PLIST's of None
    'float': lambda record: float(record['number']),
    'NoneType': lambda record: None,
}


def frozen(value: object) -> object:
    """``value`` with each dict in it, at any depth, a frozendict of the same items."""
    if isinstance(value, dict):
        return FROZENDICT({key: frozen(item) for key, item in value.items()})
    if isinstance(value, list):
        return [frozen(item) for item in value]
    return value


def thawed(value: object) -> object:
    """``value`` with each frozendict in it, at any depth, a dict of the same items, as a reader reads it back."""
    if FROZENDICT is not None and isinstance(value, FROZENDICT):
        return {key: thawed(item) for key, item in value.items()}
    if isinstance(value, list):
        return [thawed(item) for item in value]
    return value


def _laid_out(dumper_cls: type, path: str, item: object, *, block: bool) -> bytes:
    """The file ``dumper_cls`` writes for ``item`` in a block, in a list, and, where ``block``, as a block of its
    own."""
    dumper = dumper_cls(path)
    dumper({'v': item, 'l': [item, item]}, name='x')
    if block:
        dumper(item, name='y')
    return read_bytes(path)


def written_alike(dumper_cls: type, tmpdir: str, value: object) -> tuple[bytes, bytes]:
    """The files ``dumper_cls`` writes for ``value`` with each dict a frozendict and as it is: the value in a block,
    in a list, and, where it is a dict, as a block of its own."""
    block = isinstance(value, dict)
    return (_laid_out(dumper_cls, os.path.join(tmpdir, 'frozen.out'), frozen(value), block=block),
            _laid_out(dumper_cls, os.path.join(tmpdir, 'plain.out'), value, block=block))


def dict_entry_replaced(dumper_cls: type, tmpdir: str, value: object) -> tuple[bytes, bytes, bytes]:
    """The files a subclass of ``dumper_cls`` registering only :class:`dict`, as the text of its count of items,
    writes for ``value`` with each dict a frozendict and as it is, then the file ``dumper_cls`` writes for ``value``,
    each laid out as :func:`written_alike` lays out its files (#584)."""
    counting = type('Counting', (dumper_cls,), {'__type__': {dict: lambda item: f'{len(item)} items'}})
    block = isinstance(value, dict)
    return (_laid_out(counting, os.path.join(tmpdir, 'frozen.out'), frozen(value), block=block),
            _laid_out(counting, os.path.join(tmpdir, 'plain.out'), value, block=block),
            _laid_out(dumper_cls, os.path.join(tmpdir, 'base.out'), value, block=block))


def keyless_zone() -> zoneinfo.ZoneInfo:
    """A zone read from a TZif file, UTC alone, so it has no key."""
    data = b'TZif' + bytes(16) + struct.pack('>6l', 0, 0, 0, 0, 1, 4) + struct.pack('>lBB', 0, 0, 0) + b'UTC\x00'
    return zoneinfo.ZoneInfo.from_file(io.BytesIO(data))


def rebuild(loaded: object) -> object:
    """Rebuild each record in what a reader loaded, innermost first."""
    if isinstance(loaded, list):
        return [rebuild(item) for item in loaded]
    if isinstance(loaded, dict):
        fields = {key: rebuild(item) for key, item in loaded.items()}
        return REBUILD[fields['type']](fields) if fields.get('type') in REBUILD else fields
    return loaded


def golden_blocks() -> list[tuple[str, dict]]:
    """The ``(name, value)`` blocks the golden-file tests dump, in order."""
    test_1 = {
        'foo': -1,
        'bar': 'Hello, world!',
        'boo': {
            'foo_again': True,
            'bar_again': memoryview(b'bytes'),
            'boo_again': None,
        },
    }

    test_2 = {
        'foo': [1, 2.0, 3],
        'bar': (1.0, bytearray(b'a long long bytes'), 3.0),
        'boo': {
            'foo_again': b'bytestring',
            'bar_again': datetime.datetime(2020, 1, 31, 20, 15, 10, 163010),
            'boo_again': float('-inf'),
        },
    }

    test_3 = {
        'foo': 'string' * 10,
        'bar': ['s1', False, 's3'],
        'boo': ['s4', {'s': '5', 'j': '5'}, 's6'],
        'far': {
            'far_foo': ['s1', 's2', 's3'],
            'far_var': 's4',
        },
        'biu': float('nan'),
    }

    return [('test_1', test_1), ('test_2', test_2), ('test_3', test_3)]


def golden_path(fmt: str, step: int) -> str:
    """Path of the golden file for ``fmt`` after its first ``step`` blocks."""
    ext = GOLDEN_FORMATS[fmt][1]
    return os.path.join(FIXTURES, fmt, f'test_{step}.{ext}')


def make_tempdir(test: unittest.TestCase) -> str:
    """Create a temporary directory, removed once ``test`` finishes."""
    return enter_context(test, tempfile.TemporaryDirectory())


def read_text(path: str) -> str:
    """Read ``path`` as text."""
    with open(path, encoding='utf-8') as file:
        return file.read()


def read_bytes(path: str) -> bytes:
    """Read ``path`` as written, its line endings included."""
    with open(path, 'rb') as file:
        return file.read()


def load_json(path: str) -> object:
    """Parse ``path`` with ``json``."""
    with open(path, encoding='utf-8') as file:
        return json.load(file)


def load_plist(path: str) -> object:
    """Parse ``path`` with ``plistlib``."""
    with open(path, 'rb') as file:
        return plistlib.load(file)


def check_golden(test: unittest.TestCase, fmt: str) -> None:
    """Dump ``golden_blocks`` with ``fmt``, comparing the file's bytes to its golden file after every call.

    The output is compared as written, its line endings included, and the golden as :func:`read_text` reads it,
    with universal newlines, so a checkout that writes it with CRLF still matches.

    """
    dumper_cls, ext = GOLDEN_FORMATS[fmt]
    tmpdir = make_tempdir(test)

    # A second dumper in the same process catches state kept on the class.
    for run in range(2):
        path = os.path.join(tmpdir, f'run_{run}.{ext}')
        dumper = dumper_cls(path)
        with test.subTest(run=run, step=0):
            test.assertEqual(read_bytes(path), read_text(golden_path(fmt, 0)).encode('utf-8'))

        for step, (name, value) in enumerate(golden_blocks(), start=1):
            dumper(value, name=name)
            with test.subTest(run=run, step=step):
                test.assertEqual(read_bytes(path), read_text(golden_path(fmt, step)).encode('utf-8'))


def regenerate() -> None:
    """Rewrite every golden file from the current dumpers."""
    for fmt, (dumper_cls, ext) in GOLDEN_FORMATS.items():
        os.makedirs(os.path.join(FIXTURES, fmt), exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, f'out.{ext}')
            dumper = dumper_cls(path)
            shutil.copyfile(path, golden_path(fmt, 0))
            for step, (name, value) in enumerate(golden_blocks(), start=1):
                dumper(value, name=name)
                shutil.copyfile(path, golden_path(fmt, step))


if __name__ == '__main__':
    regenerate()
