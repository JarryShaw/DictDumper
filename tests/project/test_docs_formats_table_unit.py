# -*- coding: utf-8 -*-
"""#146: the type table on :file:`docs/source/formats.rst` is what the dumpers write.

Each row of the table names Python types, and :data:`ROWS` gives an example of
each. :func:`cell` dumps an example and reads it back -- JSON with :mod:`json`,
PLIST with :mod:`plistlib`, TOML with :mod:`tomllib` (#221) and YAML with PyYAML's
``safe_load`` (#220), where PyYAML is installed -- marking ✅ where it comes back
an equal value of its own type, and ❌ with what the file holds where it does not.
A row of a type the interpreter lacks, as :class:`frozendict` before Python 3.15, has no
example there, and its cells skip (#584).
Tree has no reader, so its cells come from :meth:`~dictdumper.dumper.Dumper.encode`:
✅ where a Tree writer takes the value as it is, ❌ where an encoder converts it
first, or the writer writes it as another type or escapes it or its keys.

* :class:`TableTests` -- the page's table is the one :func:`cell` derives, row for
  row, every example of a row giving its cells, and the ❌ cells' words are the
  terms the bullets under *The Lossy Mappings* open with.

It imports :mod:`dictdumper` to run the dumpers. The source distribution ships only
the changelog pages of :file:`docs/`, so there these skip.

"""

from __future__ import annotations

import array
import builtins
import collections
import csv
import datetime
import decimal
import enum
import fractions
import ipaddress
import itertools
import json
import math
import pathlib
import plistlib
import re
import tempfile
import tomllib
import types
import unittest
import uuid
import warnings
import zoneinfo
from typing import TYPE_CHECKING

from dictdumper.formats.json import JSON
from dictdumper.formats.plist import PLIST
from dictdumper.formats.toml import TOML
from dictdumper.formats.tree import Tree
from dictdumper.formats.yaml import YAML
from dictdumper.utilities.exceptions import DumperError
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from typing import Any

PAGE = SOURCE_DIR / 'formats.rst'
#: A directive option, as ``   :header: ...``; a row may open with a role instead.
OPTION = re.compile(r'^   :[\w-]+:(?:\s|$)')
#: The table's columns, by the dumper each is.
FORMATS = {'JSON': JSON, 'PLIST': PLIST, 'TOML': TOML, 'Tree': Tree, 'YAML': YAML}


Color = enum.Enum('Color', {'RED': 1})
Shade = enum.Flag('Shade', {'DARK': 1})
Level = enum.IntEnum('Level', {'LOW': 1})
Perm = enum.IntFlag('Perm', {'READ': 4})
Name = enum.StrEnum('Name', {'ALICE': 'alice'})
#: Mixes in :class:`str` as :class:`enum.StrEnum` does, without its ``__str__``.
Mixed = enum.Enum('Mixed', {'BOB': 'bob'}, type=str)

EAST = datetime.timezone(datetime.timedelta(hours=8))
#: Python 3.15's built-ins frozendict (PEP 814) and sentinel (PEP 661), each None where the interpreter lacks it.
FROZENDICT = vars(builtins).get('frozendict')
SENTINEL = vars(builtins).get('sentinel')

#: Each row's label as the page writes it, and an example of each type it names.
ROWS = {
    ':class:`str`': ['text', 'a b', 'a\u3164b', 'a\ufe0fb', 'a\U000e0100b'],
    ':class:`str` holding a lone surrogate': ['a\ud800b', 'a\udfffb', 'a\udfff\ud800b'],
    ':class:`str` holding a high surrogate directly before a low one': ['a\ud800\udc00b', 'a\udbff\udfffb'],
    ':class:`str` holding a control character XML forbids': ['a\x00b', 'a\x0bb', 'a\x1bb'],
    ':class:`str` holding another code point XML forbids': ['a\ufffeb', 'a\uffffb'],
    ':class:`str` holding another character Tree escapes': [
        'a\tb', 'a\rb', 'a\x7fb', 'a\x85b', 'a\xa0b', 'a\u200bb', 'a\u2028b', 'a\u061cb', 'a\u202eb', 'a\u2060b',
        'a\u2069b', 'a\u3000b', 'a\ue000b', 'a\u0378b', 'a\ufeffb', 'a\U000e0041b'],
    ':class:`bytes`': [b'\x00\xff'],
    ':class:`bytearray`, :class:`memoryview`': [bytearray(b'ab'), memoryview(b'ab')],
    ':class:`bool`': [True, False],
    ':class:`int`': [7, -1, 2 ** 64, -2 ** 63 - 1],
    ':class:`float`': [1.5],
    ':class:`float`, NaN or infinite': [math.nan, math.inf, -math.inf],
    ':class:`complex`': [1 + 2j],
    ':obj:`None`': [None],
    ':class:`list`': [[1, 'a']],
    ':class:`dict` keyed by :class:`str`': [{'a': 1}, {'a b': 1}, {'a\u3164b': 1}],
    ':class:`dict` keyed by :class:`str` holding a lone surrogate': [{'a\ud800b': 1}, {'a\udfffb': 1}],
    ':class:`dict` keyed by :class:`str` holding a high surrogate directly before a low one': [
        {'a\ud800\udc00b': 1}, {'a\udbff\udfffb': 1}],
    ':class:`dict` keyed by :class:`str` holding a control character XML forbids': [{'a\x00b': 1}, {'a\x1bb': 1}],
    ':class:`dict` keyed by :class:`str` holding another code point XML forbids': [{'a\ufffeb': 1}],
    ':class:`dict` keyed by :class:`str` holding another character Tree escapes': [
        {'a\tb': 1}, {'a\rb': 1}, {'a\nb': 1}, {'a\x85b': 1}, {'a\u200bb': 1}, {'a\u200eb': 1}, {'a\u3000b': 1},
        {'a\U000e0041b': 1}],
    ':class:`dict` keyed by another type': [{1: 'a'}, {None: 'a'}],
    ':class:`frozendict`': [FROZENDICT({'a': 1}), FROZENDICT()] if FROZENDICT else [],
    ':class:`tuple`, :class:`set`, :class:`frozenset`': [(1, 2), {1}, frozenset({1})],
    ':class:`collections.deque`, :class:`array.array`, :class:`types.SimpleNamespace`': [
        collections.deque([1], maxlen=2), array.array('i', [1]), types.SimpleNamespace(a=1)],
    ':class:`range`, :class:`slice`': [range(3), slice(1, 3)],
    ':data:`Ellipsis`, :data:`NotImplemented`, a :class:`sentinel`': [
        Ellipsis, NotImplemented, *([SENTINEL('MISSING'), SENTINEL('Unset', repr='<unset>')] if SENTINEL else [])],
    ':class:`datetime.date`': [datetime.date(2020, 1, 31)],
    ':class:`datetime.datetime`, naive, in whole seconds': [datetime.datetime(2020, 1, 31, 20, 15, 10)],
    ':class:`datetime.datetime` with microseconds': [datetime.datetime(2020, 1, 31, 20, 15, 10, 5)],
    ':class:`datetime.datetime`, aware': [datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=EAST)],
    ':class:`datetime.time`, naive': [datetime.time(20, 15)],
    ':class:`datetime.time`, aware': [datetime.time(20, 15, tzinfo=EAST)],
    ':class:`datetime.timedelta`, :class:`datetime.timezone`, :class:`zoneinfo.ZoneInfo`': [
        datetime.timedelta(days=1), EAST, zoneinfo.ZoneInfo('UTC')],
    ':class:`decimal.Decimal`, :class:`fractions.Fraction`': [decimal.Decimal('9.99'), fractions.Fraction(1, 3)],
    ':class:`uuid.UUID`, :class:`pathlib.PurePath`': [uuid.UUID(int=1), pathlib.PurePosixPath('/tmp')],
    'an :mod:`ipaddress` address, interface or network': [
        ipaddress.IPv4Address('127.0.0.1'), ipaddress.IPv6Interface('::1/128'), ipaddress.IPv4Network('10.0.0.0/8')],
    ':class:`enum.Enum`, :class:`enum.Flag`': [Color.RED, Shade.DARK],
    ':class:`enum.IntEnum`, :class:`enum.IntFlag`': [Level.LOW, Perm.READ],
    ':class:`enum.StrEnum`': [Name.ALICE],
    'another enumeration mixing in :class:`str`': [Mixed.BOB],
    'any other type': [object()],
}  # type: dict[str, list[Any]]

#: What each reader gives back, by its type.
JSON_FORMS = {str: 'string', bool: 'boolean', int: 'number', float: 'number', type(None): 'null', list: 'array',
              dict: 'object'}
PLIST_FORMS = {str: 'string', bytes: 'data', bool: 'boolean', int: 'integer', float: 'real',
               datetime.datetime: 'date', list: 'array', dict: 'dict'}
TOML_FORMS = {str: 'string', bool: 'boolean', int: 'integer', float: 'float', datetime.date: 'local date',
              datetime.datetime: 'date-time', datetime.time: 'local time', list: 'array', dict: 'table'}
YAML_FORMS = {str: 'string', bytes: 'binary', bool: 'boolean', int: 'integer', float: 'float', type(None): 'null',
              datetime.date: 'timestamp', datetime.datetime: 'timestamp', list: 'sequence', dict: 'mapping'}
#: What TOML's reader gives back for a value TOML leaves out, :obj:`None`.
LEFT_OUT = object()
#: Each reader, the block's value it reads back and its names for what it reads, by the dumper's column.
READERS = {
    'JSON': (lambda text: json.loads(text)['block']['value'], JSON_FORMS),
    'PLIST': (lambda text: plistlib.loads(text.encode('utf-8'))['block']['value'], PLIST_FORMS),
    'TOML': (lambda text: tomllib.loads(text)['block'].get('value', LEFT_OUT), TOML_FORMS),
    'YAML': (lambda text: yaml.safe_load(text)['value']['value'], YAML_FORMS),
}
#: What each Tree writer writes, by its name.
TREE_FORMS = {'_append_string': 'text', '_append_bytes': 'hex', '_append_bool': 'boolean', '_append_number': 'number',
              '_append_none': 'NIL', '_append_date': 'ISO 8601', '_append_branch': 'branch', '_append_array': 'list'}

#: A code point outside the ``Char`` production of XML 1.0, section 2.2.
NOT_XML = re.compile(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')
#: A surrogate, which no TOML string holds and whose YAML escape libyaml refuses.
SURROGATE = re.compile(r'[\ud800-\udfff]')


def plist_escaped(text: 'str') -> 'str':
    """``text`` with each code point XML 1.0 forbids as its ``\\uXXXX`` escape, as PLIST writes a key."""
    return NOT_XML.sub(lambda match: f'\\u{ord(match[0]):04x}', text)


def toml_escaped(text: 'str') -> 'str':
    """``text`` with each surrogate as its ``\\uXXXX`` escape, as TOML and YAML write a string and a key."""
    return SURROGATE.sub(lambda match: f'\\u{ord(match[0]):04x}', text)


def tree_escaped(text: 'str') -> 'str':
    """``text`` as Tree writes text and a key: each character ``str.isprintable()`` rejects spelt as :func:`json.dumps`
    spells it in the BMP, a lone surrogate's included, and as ``\\U`` and eight hex digits past it, and a backslash
    left as it is (#251, #354, #362, #370)."""
    return ''.join(char if char.isprintable() else json.dumps(char)[1:-1] if ord(char) <= 0xFFFF
                   else f'\\U{ord(char):08x}' for char in text)


def paired(text: 'str') -> 'str':
    """``text`` with each high surrogate directly before a low one read as the character the pair encodes in UTF-16,
    as :func:`json.load` reads JSON's two escapes for them."""
    return text.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'surrogatepass')


def tree_keys(text: 'str') -> 'list[str]':
    """The keys Tree wrote for the flat dict under ``value``, a row each."""
    return [row.split('|-- ', 1)[1].split(' -> ', 1)[0] for row in text.split('\n')[2:] if row]


def is_record(back: 'Any', value: 'Any') -> 'bool':
    """Whether ``back`` is the :func:`~dictdumper.utilities.encoding.make_object` record of ``value``."""
    return isinstance(back, dict) and back.get('type') == type(value).__name__ and 'value' in back


def lossy(back: 'Any', value: 'Any', form: 'str') -> 'str':
    """What a reader that gave ``back`` for ``value`` read, ``form`` being its own name for ``back``."""
    if back is LEFT_OUT:
        return 'left out'
    if is_record(back, value):
        return 'record'
    if isinstance(value, enum.Enum) and back == value.value:
        return f'{form}, its value'
    if FROZENDICT is not None and isinstance(value, FROZENDICT) and back == dict(value):
        return f'{form}, its items'
    if isinstance(value, dict) and back == {str(key): item for key, item in value.items()}:
        return f'{form}, keys as text'
    if isinstance(value, dict) and back == {plist_escaped(str(key)): item for key, item in value.items()}:
        return f'{form}, keys escaped'
    if isinstance(value, dict) and back == {paired(str(key)): item for key, item in value.items()}:
        return f'{form}, keys paired'
    if isinstance(value, (datetime.date, datetime.time)) and back == value.isoformat():
        return 'string, ISO 8601'
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None and back == value.replace(microsecond=0):
            return 'date, whole seconds'
        if back == value.astimezone(datetime.timezone.utc).replace(tzinfo=None, microsecond=0):
            return 'date, in UTC'
    if isinstance(value, datetime.date) and back == datetime.datetime.combine(value, datetime.time()):
        return 'date, at midnight'
    if isinstance(value, str) and back == toml_escaped(value):
        return f'{form}, escaped'
    if isinstance(value, str) and back == paired(value):
        return f'{form}, paired'
    if isinstance(value, str) and back == value.encode('utf-8', 'surrogatepass'):
        return 'data, UTF-8' if back.decode('utf-8', 'replace') == value else 'data, surrogatepass'
    raise AssertionError(f'no word for {value!r} read back as {back!r}: name it here and on the page')


def same(back: 'Any', value: 'Any') -> 'bool':
    """Whether ``back`` is ``value``'s type and equal to it, a NaN equal to a NaN."""
    if type(back) is not type(value):
        return False
    return back == value or (isinstance(value, float) and math.isnan(value) and math.isnan(back))


def dump(name: 'str', value: 'Any', root: 'pathlib.Path') -> 'str':
    """The file the dumper ``name`` writes for one block holding ``value``, a carriage return kept as written."""
    path = root / f'out.{name.lower()}'
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UnicodeWarning)  # PLIST escaping a key (#172), TOML and YAML a surrogate
        FORMATS[name](str(path))({'value': value}, name='block')
    # NOTE: decoded as written, since universal newlines would read a carriage return as a line feed (#316).
    return path.read_bytes().decode('utf-8')


def cell(name: 'str', value: 'Any', root: 'pathlib.Path') -> 'str':
    """The cell of ``value`` in the column of the dumper ``name``."""
    try:
        text = dump(name, value, root)
    except DumperError:
        return '❌ raises'
    if name != 'Tree':
        read, forms = READERS[name]
        back = read(text)
        form = forms.get(type(back), type(back).__name__)
        return f'✅ {form}' if same(back, value) else f'❌ {lossy(back, value, form)}'
    encoded, writer = Tree(str(root / 'encode.txt')).encode(value)
    if encoded is not value:
        if is_record(encoded, value):
            return '❌ record'
        if encoded == repr(value):
            return '❌ repr'
        raise AssertionError(f'Tree encodes {value!r} as {encoded!r}: name it here and on the page')
    form = TREE_FORMS[writer.__name__]
    if isinstance(value, enum.Enum):
        written = text.split(' -> ', 1)[1].rstrip('\n')
        if written == str(value.value):
            return f'❌ {form}, its value'
        raise AssertionError(f'Tree writes {value!r} as {written!r}: name it here and on the page')
    if isinstance(value, dict) and any(not isinstance(key, str) for key in value):
        return f'❌ {form}, keys as text'
    if isinstance(value, dict) and (keys := tree_keys(text)) != list(value):
        if keys == [tree_escaped(key) for key in value]:
            return f'❌ {form}, keys escaped'
        raise AssertionError(f'Tree writes the keys of {value!r} as {keys!r}: name them here and on the page')
    if isinstance(value, str) and (written := text.split(' -> ', 1)[1].rstrip('\n')) != value:
        if written == tree_escaped(value):
            return f'❌ {form}, escaped'
        raise AssertionError(f'Tree writes {value!r} as {written!r}: name it here and on the page')
    return f'✅ {form}'


def page_table(text: 'str') -> 'list[list[str]]':
    """The header and the rows of the ``csv-table`` under ``.. _type-table:``, each a list of its cells."""
    _, found, rest = text.partition('.. _type-table:\n')
    if not found:
        raise AssertionError(f'{PAGE.name} has no table labelled type-table')
    lines = rest.split('.. csv-table::\n', 1)[-1].splitlines()
    header = next(line for line in lines if line.startswith('   :header: '))
    body = list(itertools.takewhile(str.strip, itertools.dropwhile(
        lambda line: not line.strip() or OPTION.match(line), lines)))
    return [[cell.strip() for cell in row]
            for row in csv.reader([header[len('   :header: '):], *body], skipinitialspace=True)]


def lossy_terms(text: 'str') -> 'set[str]':
    """The bold terms each bullet under *The Lossy Mappings* opens with, before its ``--``."""
    _, found, rest = text.partition('\nThe Lossy Mappings\n')
    if not found:
        raise AssertionError(f'{PAGE.name} has no section The Lossy Mappings')
    lines = itertools.takewhile(str.strip, itertools.dropwhile(lambda line: not line.startswith('*  '),
                                                               rest.splitlines()))
    bullets = re.split(r'\n(?=\*  )', '\n'.join(lines))
    return {term for bullet in bullets for term in re.findall(r'\*\*(.+?)\*\*', bullet.partition(' -- ')[0])}


class TableTests(unittest.TestCase):
    """The page's table, against what the dumpers write."""

    def setUp(self) -> None:
        docs()
        if yaml is None:  # pragma: no cover
            self.skipTest('needs PyYAML, from the test extra')
        self.assertTrue(PAGE.is_file(), f'{PAGE.relative_to(SOURCE_DIR.parent.parent)} is missing')
        self.rows = page_table(PAGE.read_text(encoding='utf-8'))
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-146-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def test_the_columns_are_the_dumpers(self) -> None:
        self.assertEqual(self.rows[0], ['Type', *FORMATS])

    def test_the_rows_are_the_examples(self) -> None:
        self.assertEqual([row[0] for row in self.rows[1:]], list(ROWS))

    def test_each_cell_is_what_its_dumper_writes(self) -> None:
        for label, cells in ((row[0], row[1:]) for row in self.rows[1:]):
            with self.subTest(row=label):
                if not ROWS[label]:
                    self.skipTest(f'no example of {label} on this interpreter')
                derived = [{cell(name, value, self.root) for value in ROWS[label]} for name in FORMATS]
                self.assertEqual([found.pop() if len(found) == 1 else found for found in derived], cells)

    def test_each_lossy_word_is_a_bullet(self) -> None:
        """Each ❌ cell's word, the whole text after the mark where a bullet names it, else the text after the form's
        comma, is a bold term a bullet under *The Lossy Mappings* opens with, so the page says what it means."""
        terms = lossy_terms(PAGE.read_text(encoding='utf-8'))
        for label, cells in ((row[0], row[1:]) for row in self.rows[1:]):
            for name, found in zip(FORMATS, cells):
                if not found.startswith('❌ '):
                    continue
                body = found.removeprefix('❌ ')
                with self.subTest(row=label, column=name):
                    self.assertIn(body if body in terms else body.partition(', ')[2], terms)

    def test_each_bullet_is_a_lossy_word(self) -> None:
        """Each bold term a bullet under *The Lossy Mappings* opens with is a ❌ cell's word, read as
        ``test_each_lossy_word_is_a_bullet`` reads it, so no bullet outlives the cells it explains."""
        terms = lossy_terms(PAGE.read_text(encoding='utf-8'))
        words = {body if body in terms else body.partition(', ')[2]
                 for row in self.rows[1:] for found in row[1:] if found.startswith('❌ ')
                 for body in (found.removeprefix('❌ '),)}
        self.assertEqual(terms - words, set())


if __name__ == '__main__':
    unittest.main()
