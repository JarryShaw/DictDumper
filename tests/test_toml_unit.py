"""``TOML`` output: a table per block, read back with ``tomllib`` (#221).

The layout is pinned by ``test_layout``; ``test_new_file_is_empty``, ``test_each_call_appends_a_table``,
``test_duplicates_refused`` and ``test_none_warning_only_for_a_block_encoded`` compare bytes, a new file's and those a
call leaves in place, and ``test_escapes_spelt_by_code_point`` and ``test_in_range_date_text_bare`` a value's;
``test_frozendict_written_as_a_dict`` and ``test_frozendict_keeps_the_format_writer`` compare the file a frozendict
gives, on ``TOML`` and on a subclass replacing the dict entry, against the file ``TOML`` writes for the same dict
(#584); every other case compares what ``tomllib`` reads back, a value of each type the registry takes against its
own type and ``repr``, or against what ``JSON`` writes with each ``None`` dropped, and a key or a block name against
the text ``JSON`` spells it as.

"""

import contextlib
import copy
import datetime
import decimal
import math
import os
import re
import tomllib
import unittest
import warnings
from typing import Any
from unittest import mock

import dictdumper
from dictdumper.dumper import Dumper
from dictdumper.formats.toml import TOML
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, CONTAINERS, DICT_SHAPES, FROZENDICT, MIXIN_MEMBERS, NO_FROZENDICT, OWN_TEXT_KEYS,
                            ROUND_TRIP, TYPE_MIXIN_MEMBERS, dict_entry_replaced, frozen, golden_blocks, load_json,
                            make_tempdir, read_bytes, read_text, rebuild, thawed, written_alike)
from tests.test_json_unit import DATE_TEXTS, JSON_STRINGS, dated

#: Strings TOML would read as another type, or not at all, written bare, each read back as itself.
LOOKALIKES = ['true', 'false', 'nan', 'inf', '-inf', '+inf', '1', '-1', '1e3', '0x1F', '0o17', '0b1', '1_000',
              '2020-01-31', '2020-01-31T20:15:10', '20:15:10', '', ' ', ' lead', 'trail ', 'a = b', 'a.b', '[a]',
              '[[a]]', '{a}', '#c', "'s'", '"q"', '"""', "'''", 'a\nb', 'a\r\nb', 'a\x85b', 'a\u2028b', 'a\tb',
              '\ufeffbom', 'a\\nb', 'a\\u0041', 'a\u00a0b', 'café', 'A-b_9']

#: Values TOML has a form for, beyond ``ROUND_TRIP``, each read back equal and of its own type.
NATIVE = {
    'nan': math.nan,
    'inf': math.inf,
    'negative_inf': -math.inf,
    'huge_int': 10 ** 400,
    'date': datetime.date(2020, 1, 31),
    'datetime': datetime.datetime(2020, 1, 31, 20, 15, 10),
    'microseconds': datetime.datetime(2020, 1, 31, 20, 15, 10, 5),
    'aware': datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=datetime.timezone(datetime.timedelta(hours=-3.5))),
    'utc': datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=datetime.timezone.utc),
    'early': datetime.datetime(1, 1, 1),
    'time': datetime.time(20, 15, 10, 5),
    'nested': [[{'a': [[], {}]}], {}, []],
    'tables_in_tables': [{'a': {'b': [{'c': 1}, {'d': {}}]}}, {}],
}

#: Subclass ``isoformat()`` texts of a date's, a date-time's or a time's shape with a field out of range, which TOML
#: reads as none of them (#599).
OUT_OF_RANGE = ['2021-02-29', '2020-02-30', '2020-01-32', '2020-13-01', '2020-00-00', '2020-00-01', '2020-01-00',
                '0000-01-01', '2020-01-01T24:00:00', '2020-01-01T12:60:00', '2020-01-01T23:59:60',
                '2020-01-01T12:00:00+24:00', '2020-01-01T12:00:00-99:00', '2020-01-01T12:00:00+05:60', '24:00:00',
                '25:00:00', '12:60:00', '23:59:60']

#: Arabic-Indic digits for the ASCII ones, which ``int()`` reads as digits too.
ARABIC_DIGITS = {ord(digit): 0x0660 + int(digit) for digit in '0123456789'}
#: A date's, a date-time's and a time's ``isoformat()`` in Arabic-Indic digits, which ``tomllib`` reads as none
#: of them.
NON_ASCII_DIGITS = [text.translate(ARABIC_DIGITS) for text in ('2020-01-31', '2020-01-31T20:15:10', '20:15:10')]

#: Subclass ``isoformat()`` texts the reader takes as a date-time, in forms ``isoformat()`` never gives (#599).
OTHER_FORMS = ['2020-01-31 20:15:10', '2020-01-31t20:15:10', '2020-01-31T20:15:10Z']

#: Subclass ``isoformat()`` texts at the edges of each field's range or with a fraction of three digits, and the value
#: TOML reads each as (#599).
IN_RANGE = {
    '2020-02-29': datetime.date(2020, 2, 29),
    '0001-01-01': datetime.date(1, 1, 1),
    '9999-12-31T23:59:59.999999+23:59': datetime.datetime(
        9999, 12, 31, 23, 59, 59, 999999, tzinfo=datetime.timezone(datetime.timedelta(hours=23, minutes=59))),
    '2020-01-01T00:00:00-23:59': datetime.datetime(
        2020, 1, 1, tzinfo=datetime.timezone(-datetime.timedelta(hours=23, minutes=59))),
    '2020-01-01T00:00:00-00:00': datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc),
    '2020-01-01T00:00:00.123': datetime.datetime(2020, 1, 1, 0, 0, 0, 123000),
    '23:59:59.999999': datetime.time(23, 59, 59, 999999),
    '23:59:59.123': datetime.time(23, 59, 59, 123000),
    '00:00:00': datetime.time(0, 0),
}


def load(path: str) -> dict[str, Any]:
    """The document of ``path``, read with ``tomllib``."""
    return tomllib.loads(read_text(path))


def dropped(value: object) -> object:
    """``value`` with each ``None`` left out, as a key's value and as an item."""
    if isinstance(value, dict):
        return {key: dropped(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [dropped(item) for item in value if item is not None]
    return value


def holds_none(value: object) -> bool:
    """Whether ``value`` holds ``None`` at any depth."""
    if isinstance(value, dict):
        return any(holds_none(item) for item in value.values())
    if isinstance(value, list):
        return any(holds_none(item) for item in value)
    return value is None


def rebuilt(back: object) -> object:
    """``back`` with each record rebuilt, or as it is where a record lacks a field, its ``None`` left out."""
    try:
        return rebuild(back)
    except KeyError:
        return back


def same(back: object, value: object) -> bool:
    """Whether ``back`` is ``value``'s type and ``repr``, a NaN's included."""
    return type(back) is type(value) and (repr(back) == repr(value) or back == value)


class TestTOMLFile(unittest.TestCase):
    """The document a ``TOML`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.toml')

    def dump(self, value: object) -> object:
        """Dump ``{'v': value}`` to a fresh file and return what ``tomllib`` reads back as ``v``."""
        dictdumper.TOML(self.path)({'v': value}, name='block')
        return load(self.path)['block']['v']

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.TOML(self.path)
        self.assertEqual((dumper.kind, dumper.filename), ('toml', self.path))
        self.assertIs(dictdumper.get_dumper('toml'), dictdumper.TOML)

    def test_new_file_is_empty(self) -> None:
        dictdumper.TOML(self.path)
        self.assertEqual(read_bytes(self.path), b'')
        self.assertEqual(load(self.path), {})

    def test_layout(self) -> None:
        """A table's other keys first, then its sub-tables and arrays of tables, each after a blank line; a key
        bare where TOML reads it so; an array, and a table in one, inline; each value one space after its ``=``."""
        dumper = dictdumper.TOML(self.path)
        with self.assertWarnsRegex(UserWarning, 'leaves out None at g$'):
            dumper({'t': {'u': 1}, 'a': [{'b': 1}, {}], 'c d': [1, {'e': [], 'f': {}}], 'g': None, 'h': [], 's': 'v',
                    'k': True, 'd': datetime.date(2020, 1, 31), 'z': datetime.time(1, 2, 3, tzinfo=datetime.UTC),
                    'K_9-z': 1, 'f': False}, name='x')
        dumper({}, name='Frame 2')
        self.assertEqual(read_text(self.path), '[x]\n"c d" = [ 1, { e = [], f = {} } ]\nh = []\ns = "v"\nk = true\n'
                                               'd = 2020-01-31\nz = "01:02:03+00:00"\nK_9-z = 1\nf = false\n\n'
                                               '[x.t]\nu = 1\n\n[[x.a]]\nb = 1\n\n[[x.a]]\n\n["Frame 2"]\n')

    def test_escapes_spelt_by_code_point(self) -> None:
        """A printable character is written raw, past ASCII too, and any other with no short escape as ``\\uXXXX``
        in the BMP, U+FFFF included, and as ``\\UXXXXXXXX`` past it; the case of the hex digits is not pinned."""
        dictdumper.TOML(self.path)({'k': 'é' + chr(0xFFFF) + chr(0xE0001) + chr(0x7F)}, name='x')
        written = re.sub(r'(?<=\\[uU])[0-9A-Fa-f]+', lambda match: match[0].lower(), read_text(self.path))
        self.assertEqual(written, '[x]\nk = "é\\uffff\\U000e0001\\u007f"\n')

    def test_each_call_appends_a_table(self) -> None:
        """A call leaves every byte before it as it was, and the document reads back a table per block."""
        dumper = dictdumper.TOML(self.path)
        written, names = b'', []
        for name, value in golden_blocks():
            with warnings.catch_warnings(record=True, action='always') as caught:
                dumper(value, name=name)
            names.append(name)
            with self.subTest(name=name):
                self.assertEqual([item.category for item in caught], [UserWarning] * holds_none(value))
                text = read_bytes(self.path)
                self.assertTrue(text.startswith(written))
                self.assertEqual(list(load(self.path)), names)
                written = text

    def test_round_trip(self) -> None:
        """Every value TOML has a form for reads back equal and of its own type."""
        strings = {case: text for case, text in JSON_STRINGS.items() if case != 'lone_surrogates'}
        for case, value in {**ROUND_TRIP, **strings, **NATIVE}.items():
            with self.subTest(case=case):
                self.assertTrue(same(back := self.dump(value), value), f'{back!r} != {value!r}')

    def test_none_is_left_out(self) -> None:
        """A key whose value is ``None`` is left out, at any depth, and so is ``None`` in an array, with one warning
        for the block, at the caller's line, naming where each is, a quoted key's surrogate as the text of its escape
        with no warning of its own (#623)."""
        block = {'a': None, 'b': [None, 1, None], 'c': {'d': None}, 'e': [{'f': None}], 'g': [None],
                 'h': [None, [None]], 'i': {'j': [None, {'k': None}]}, 'x y': None, 't': [{'u': 1}, None, {'v': None}],
                 'w': [1, {'z': None, 'y': {'q': None}}], 'a\ud800': None}
        with warnings.catch_warnings(record=True, action='always') as caught:
            dictdumper.TOML(self.path)(block, name='block')
        self.assertEqual([(item.category, item.filename) for item in caught], [(UserWarning, __file__)])
        self.assertEqual(str(caught[0].message), 'TOML has no null, so the block leaves out None at a, "x y", '
                                                 '"a\\\\ud800", b[0], b[2], g[0], h[0], h[1][0], t[1], w[1].z, '
                                                 'w[1].y.q, c.d, e[0].f, i.j[0], i.j[1].k, t[2].v')
        self.assertEqual(load(self.path), {'block': dropped(block)})
        self.assertEqual(dropped(block), {'b': [1], 'c': {}, 'e': [{}], 'g': [], 'h': [[]], 'i': {'j': [{}]},
                                          't': [{'u': 1}, {}], 'w': [1, {'y': {}}]})

    def test_none_key_that_cannot_be_spelt(self) -> None:
        """A key left out for its ``None`` is spelt only for the warning, so one whose spelling raises, an ``int`` past
        the digits ``str()`` converts or one whose ``__str__`` raises or gives no ``str``, is named by its type, at any
        depth, and the block is written as for any other key left out (#623)."""
        class Raising:
            def __str__(self) -> str:
                raise RuntimeError('no text')

        class Numbered:
            def __str__(self) -> str:
                return 1  # type: ignore[return-value]

        for key in (10 ** 5000, Raising(), Numbered()):
            name = f'<{type(key).__name__}>'
            with self.subTest(key=name):
                with self.assertWarns(UserWarning) as caught:
                    dictdumper.TOML(self.path)({key: None, 'a': 1, 't': [{key: None}, {'b': 2}]}, name='r')
                self.assertEqual(str(caught.warning),
                                 f'TOML has no null, so the block leaves out None at {name}, t[0].{name}')
                self.assertEqual(load(self.path), {'r': {'a': 1, 't': [{}, {'b': 2}]}})

    def test_none_warning_only_for_a_block_encoded(self) -> None:
        """A block holding no ``None`` does not warn, and one refused while it is encoded, after a ``None`` is found,
        warns of none; a warning raised as an error refuses the block, leaving the file and the dumper as they were and
        its name free (#623)."""
        dumper = dictdumper.TOML(self.path)
        with warnings.catch_warnings(action='error'):
            dumper({'a': 1, 'b': [1, {'c': []}]}, name='first')
        written, state = read_bytes(self.path), copy.deepcopy(vars(dumper))
        with warnings.catch_warnings(record=True, action='always') as caught:
            with self.assertRaises(DumperError):
                dumper({'a': None, 'b': object()}, name='refused')
        self.assertEqual(caught, [])
        with warnings.catch_warnings(action='error', category=UserWarning):
            with self.assertRaisesRegex(UserWarning, 'leaves out None at a$'):
                dumper({'a': None}, name='second')
        self.assertEqual(read_bytes(self.path), written)
        self.assertEqual(vars(dumper), state)
        with self.assertWarnsRegex(UserWarning, 'leaves out None at a$'):
            dumper({'a': None}, name='second')
        self.assertEqual(load(self.path), {'first': {'a': 1, 'b': [1, {'c': []}]}, 'second': {}})

    def test_failed_block_forgets_its_name(self) -> None:
        """A block that raises, while it is encoded or once it is in the file, leaves its name free for the next, and
        the names written before it taken (#624)."""
        def stop(dumper: TOML, text: str, file: object) -> None:
            raise OSError('stop')

        cases = {'encoded': ({'a': object()}, DumperError, contextlib.nullcontext()),
                 'in the file': ({'a': 1}, OSError, mock.patch.object(TOML, '_append', stop))}
        for where, (bad, error, context) in cases.items():
            with self.subTest(where=where):
                dumper = dictdumper.TOML(self.path)
                dumper({}, name='first')
                with self.assertRaises(error), context:
                    dumper(bad, name='second')
                dumper({'a': 2}, name='second')
                with self.assertRaisesRegex(ValueError, 'is named first already'):
                    dumper({}, name='first')
                self.assertEqual(load(self.path), {'first': {}, 'second': {'a': 2}})

    def test_names_read_none_of_them_per_block(self) -> None:
        """Checking a block's name against those written, and trimming them after a failed block, reads none of them and
        keeps the dict that holds them, so a dump of N blocks takes work linear in N (#624)."""
        class Counted(dict):
            reads = 0

            def __iter__(self) -> Any:
                Counted.reads += 1
                return super().__iter__()

            def keys(self) -> Any:
                Counted.reads += 1
                return super().keys()

            def items(self) -> Any:
                Counted.reads += 1
                return super().items()

            def values(self) -> Any:
                Counted.reads += 1
                return super().values()

            def __reversed__(self) -> Any:
                Counted.reads += 1
                return super().__reversed__()

        dumper, names = dictdumper.TOML(self.path), Counted()
        dumper._names._keys = names  # pylint: disable=protected-access
        for index in range(50):
            dumper({'a': index}, name=f'b{index}')
        with self.assertRaises(DumperError):
            dumper({'a': object()}, name='bad')
        self.assertEqual(Counted.reads, 0)
        self.assertIs(dumper._names._keys, names)  # pylint: disable=protected-access

    def test_strings_read_back_as_strings(self) -> None:
        """A string is quoted, and a key or a block name quoted unless TOML reads it bare, so each reads back as
        itself, as a value, a key and a block name alike."""
        block = {text: [text, {text: text}] for text in LOOKALIKES}
        dictdumper.TOML(self.path)(block, name='lookalikes')
        self.assertEqual(load(self.path), {'lookalikes': block})
        for text in LOOKALIKES:
            dictdumper.TOML(self.path)({text: text, 't': {text: text}}, name=text)
            with self.subTest(text=text):
                self.assertEqual(load(self.path), {text: {text: text, 't': {text: text}}})

    def test_string_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the string writer is written as a string of its ``str()``, whatever its
        ``__format__`` gives."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return 'formatted'

        class Decimals(dictdumper.TOML):
            __type__ = {decimal.Decimal: '_append_string'}

        Decimals(self.path)({'d': decimal.Decimal('1.5'), 'f': Formatted('2.5')}, name='x')
        self.assertEqual(load(self.path), {'x': {'d': '1.5', 'f': '2.5'}})

    def test_lone_surrogates_written_as_escapes(self) -> None:
        """A lone surrogate, which no TOML string holds, is written as the text of its escape, with a warning,
        in a value, a key and a block name alike, a value of a single surrogate included; the warning names a
        ``str`` subclass's text by its characters, whatever its ``__repr__``."""
        text = JSON_STRINGS['lone_surrogates']
        safe = text.encode('ascii', 'backslashreplace').decode()
        with self.assertWarnsRegex(UnicodeWarning, 'holds a surrogate') as caught:
            dictdumper.TOML(self.path)({text: [text]}, name=text)
        self.assertEqual(caught.filename, __file__)
        self.assertEqual(load(self.path), {safe: {safe: [safe]}})
        with warnings.catch_warnings(action='error'):
            dictdumper.TOML(self.path)({safe: safe}, name='plain')
        with self.assertWarnsRegex(UnicodeWarning, 'holds a surrogate'):
            dictdumper.TOML(self.path)({'v': '\ud800'}, name='one')

        class Masked(str):
            def __repr__(self) -> str:
                return 'Masked()'

        masked = 'a' + chr(0xD800)
        with warnings.catch_warnings(record=True, action='always') as caught:
            dictdumper.TOML(self.path)({'v': Masked(masked)}, name='masked')
        self.assertEqual(len(caught), 1)
        self.assertRegex(str(caught[0].message), re.escape(f'TOML text {masked!r} holds'))

    def test_warning_skips_only_the_package(self) -> None:
        """The surrogate warning and the ``None`` one point at the first frame outside :mod:`dictdumper`, so a caller
        in a module whose name only starts with ``dictdumper`` is the one named, and so is code run with no
        ``__name__``."""
        for value, category, match in (('chr(0xD800)', UnicodeWarning, 'holds a surrogate'),
                                       ('None', UserWarning, 'leaves out None at v$')):
            caller = compile(f"dictdumper.TOML(path)({{'v': {value}}}, name='x')", 'dictdumper_ext.py', 'exec')
            for extra in ({'__name__': 'dictdumper_ext'}, {}):
                with self.subTest(category=category.__name__, extra=extra):
                    namespace = {**extra, 'dictdumper': dictdumper, 'path': self.path}
                    with self.assertWarnsRegex(category, match) as caught:
                        exec(caller, namespace)  # pylint: disable=exec-used  # nosec: B102
                    self.assertEqual(caught.filename, 'dictdumper_ext.py')

    def test_surrogate_pair_written_as_escapes(self) -> None:
        """A high surrogate directly before a low one, whose escapes ``tomllib`` refuses too, is two escapes, warning
        that the text holds a surrogate, in a value, a key and a block name alike (#596)."""
        text = 'a' + chr(0xD83D) + chr(0xDE00) + 'b'
        safe = text.encode('ascii', 'backslashreplace').decode()
        with warnings.catch_warnings(record=True, action='always') as caught:
            dictdumper.TOML(self.path)({text: [text]}, name=text)
        self.assertEqual([(item.category, item.filename) for item in caught], [(UnicodeWarning, __file__)] * 3)
        self.assertEqual({str(item.message) for item in caught},
                         {f'TOML text {text!r} holds a surrogate, written as {safe!r}'})
        self.assertEqual(load(self.path), {safe: {safe: [safe]}})

    def test_every_registered_type_reads_back(self) -> None:
        """A value of each type an entry takes, on ``TOML`` or ``Dumper``, reads back as itself, as the record
        rebuilding it, a frozendict as the same dict, or, where the record holds ``None``, as what ``JSON`` writes
        with each ``None`` dropped."""
        corpus = {**ROUND_TRIP, **NATIVE, **ATOMS, **CONTAINERS, 'none': [None], 'bytes': b'\x00\xff',
                  'empty_bytes': b'', 'bytearray': bytearray(b'\x00\xff'), 'memoryview': memoryview(b'\x00\xff')}
        if FROZENDICT is not None:
            corpus['frozendict'] = frozen(NATIVE['tables_in_tables'][0])
        registered = {type_ for cls in dictdumper.TOML.__mro__ if issubclass(cls, Dumper) for type_ in cls.__type__}
        covered = {type_ for value in corpus.values() for type_ in type(value).__mro__}
        covered.add(type(None))
        self.assertEqual(registered - covered, set())
        plain = os.path.join(self.tmpdir, 'out.json')
        for case, value in corpus.items():
            # the None a record holds warns (#623)
            with self.subTest(case=case), warnings.catch_warnings(action='ignore', category=UserWarning):
                back = self.dump(value)
                if isinstance(value, (bytes, bytearray, memoryview)):
                    self.assertEqual(back, {'type': type(value).__name__,
                                            'value': bytes(value).decode(errors='replace'), 'hex': bytes(value).hex()})
                    continue
                if same(again := rebuilt(back), thawed(value)):
                    continue
                dictdumper.JSON(plain)({'v': value}, name='block')
                written = load_json(plain)['block']['v']  # type: ignore[index]
                self.assertTrue(holds_none(written), f'{again!r} != {value!r}')
                self.assertEqual(back, dropped(written))

    def test_keys_and_names_as_json_spells_them(self) -> None:
        """A key at any depth or a block name that is no ``str`` reads back as the text ``JSON`` gives it."""
        keys = [1, 2.5, None, True, math.nan, *MIXIN_MEMBERS.values(),
                *(key for key, _ in {**TYPE_MIXIN_MEMBERS, **OWN_TEXT_KEYS}.values())]
        for key in keys:
            with self.subTest(key=key):
                plain = os.path.join(self.tmpdir, 'out.json')
                dictdumper.JSON(plain)({key: {key: 0}}, name=key)
                dictdumper.TOML(self.path)({key: {key: 0}}, name=key)
                self.assertEqual(load(self.path), load_json(plain))

    def test_mixin_values(self) -> None:
        """A str- or number-mixin member reads back as its value."""
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                self.assertTrue(same(self.dump(member), member.value))

    def test_date_text_quoted(self) -> None:
        """A date, a datetime or a time whose ``isoformat()`` TOML has no form for reads back as its text: an aware
        time, an offset holding seconds, or a subclass's own text."""
        offset = datetime.timezone(datetime.timedelta(hours=1, seconds=1))
        for value in (datetime.datetime(2020, 1, 31, tzinfo=offset), datetime.time(20, 15, tzinfo=offset),
                      datetime.time(20, 15, tzinfo=datetime.timezone.utc)):
            with self.subTest(value=value):
                self.assertEqual(self.dump(value), value.isoformat())
        for case, text in DATE_TEXTS.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    dictdumper.TOML(self.path)({'v': value, text: [value]}, name='block')
                    self.assertEqual(load(self.path), {'block': {'v': text, text: [text]}})

    def test_out_of_range_date_text_quoted(self) -> None:
        """A subclass's ``isoformat()`` of a date's, a date-time's or a time's shape with a field out of range, such
        as ``2021-02-29``, hour 24, second 60 or an offset of 24 hours or 60 minutes, is quoted and reads back as its
        text (#599)."""
        for text in OUT_OF_RANGE:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    dictdumper.TOML(self.path)({'v': value, 'a': [value]}, name='block')
                    self.assertEqual(load(self.path), {'block': {'v': text, 'a': [text]}})

    def test_non_ascii_digit_date_text_quoted(self) -> None:
        """A subclass's ``isoformat()`` of a date's, a date-time's or a time's shape in Arabic-Indic digits is quoted
        and reads back as its text (#599)."""
        for text in NON_ASCII_DIGITS:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    dictdumper.TOML(self.path)({'v': value}, name='block')
                    self.assertEqual(load(self.path), {'block': {'v': text}})

    def test_other_date_forms_quoted(self) -> None:
        """A subclass's ``isoformat()`` in a form ``tomllib`` reads as a date-time but ``isoformat()`` never gives, a
        space or a ``t`` for its ``T`` or a ``Z`` for its offset, is quoted and reads back as its text (#599)."""
        for text in OTHER_FORMS:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    dictdumper.TOML(self.path)({'v': value}, name='block')
                    self.assertEqual(load(self.path), {'block': {'v': text}})

    def test_in_range_date_text_bare(self) -> None:
        """A subclass's ``isoformat()`` at the edges of each field's range or with a fraction of three digits is
        written as it is and reads back as the value it spells (#599)."""
        for text, back in IN_RANGE.items():
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    dictdumper.TOML(self.path)({'v': value}, name='block')
                    self.assertEqual(read_text(self.path), f'[block]\nv = {text}\n')
                    self.assertTrue(same(load(self.path)['block']['v'], back))

    def test_date_isoformat_not_a_str(self) -> None:
        """A date whose ``isoformat()`` is no ``str`` is written by its ``str()``, whatever its ``__format__`` gives,
        natively where TOML reads it so."""
        class Formatted:
            def __str__(self) -> str:
                return '2020-12-31'

            def __format__(self, spec: str) -> str:
                return 'FORMATTED'

        class Day(datetime.date):
            def isoformat(self) -> object:  # type: ignore[override]
                return datetime.date(2020, 12, 31)

        class Text(datetime.date):
            def isoformat(self) -> object:  # type: ignore[override]
                return 31

        class Shown(datetime.date):
            def isoformat(self) -> object:  # type: ignore[override]
                return Formatted()

        self.assertEqual(self.dump(Day(2020, 1, 1)), datetime.date(2020, 12, 31))
        self.assertEqual(self.dump(Text(2020, 1, 1)), '31')
        self.assertEqual(self.dump(Shown(2020, 1, 1)), datetime.date(2020, 12, 31))

    def test_date_isoformat_by_its_characters_not_its_str(self) -> None:
        """A date whose ``isoformat()`` is a ``str`` subclass with a ``str()`` of other text is written by its
        characters, natively where TOML reads it so."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Day(datetime.date):
            def isoformat(self) -> str:
                return Renamed('2020-12-31')

        self.assertEqual(self.dump(Day(2020, 1, 1)), datetime.date(2020, 12, 31))

    def test_duplicates_refused(self) -> None:
        """A block named as an earlier one, as spelt, is refused, and so is a table holding two keys of one spelling;
        each leaves the file and the dumper as they were. A key left out for its ``None`` is not written, so it clashes
        with none, and the warning names each such key, two of one spelling included (#623)."""
        dumper = dictdumper.TOML(self.path)
        dumper({'a': 1}, name=1)
        written = read_bytes(self.path)
        table, key = 'table once, and a block is named', 'key once, and the table holds'
        cases = [({}, '1', f'{table} 1'), ({}, 1, f'{table} 1'), ({1: 1, '1': 2}, 'other', f'{key} 1'),
                 ({'t': [{True: 1, 'True': 2}]}, 'other', f'{key} True'),
                 ({'t': [1, {1: 1, '1': 2}]}, 'other', f'{key} 1'),
                 ({'t': {'a\ud800': 1, 'a\\ud800': 2}}, 'other', f'{key} "a\\\\ud800"')]
        for block, name, message in cases:
            with (self.subTest(block=block, name=name),
                  warnings.catch_warnings(action='ignore', category=UnicodeWarning)):
                with self.assertRaisesRegex(ValueError, f'^TOML defines a {re.escape(message)} already$'):
                    dumper(block, name=name)
                self.assertEqual(read_bytes(self.path), written)
        with self.assertWarnsRegex(UserWarning, 'leaves out None at 1$'):
            dumper({1: None, '1': 2}, name='other')
        with self.assertWarnsRegex(UserWarning, 'leaves out None at 1, 1$'):
            dumper({1: None, '1': None}, name='both')
        self.assertEqual(load(self.path), {'1': {'a': 1}, 'other': {'1': 2}, 'both': {}})

    def test_hooks_and_registry(self) -> None:
        """A value passes through ``object_hook`` and the registry before TOML writes it, a ``None`` they give
        included."""
        class Hooked(dictdumper.TOML):
            __type__ = {complex: lambda value: [value.real, value.imag]}

            def object_hook(self, o: Any) -> Any:
                return None if o == 'drop' else o

        with self.assertWarnsRegex(UserWarning, 'leaves out None at a, b\\[1\\], c.d$'):
            Hooked(self.path)({'a': 'drop', 'b': [1j, 'drop'], 'c': {'d': 'drop'}}, name='block')
        self.assertEqual(load(self.path), {'block': {'b': [[0.0, 1.0]], 'c': {}}})

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth, as a sub-table, an inline table and
        an array of tables, and as a block (#584)."""
        for case, value in DICT_SHAPES.items():
            # the None a shape holds warns (#623)
            with self.subTest(case=case), warnings.catch_warnings(action='ignore', category=UserWarning):
                self.assertEqual(*written_alike(dictdumper.TOML, self.tmpdir, value))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``TOML`` writes the same dict, which the subclass writes its own way (#584)."""
        for case, value in DICT_SHAPES.items():
            # the None a shape holds warns (#623)
            with self.subTest(case=case), warnings.catch_warnings(action='ignore', category=UserWarning):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.TOML, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)

    def test_unsupported_types(self) -> None:
        for value in (object(), int):
            with self.subTest(type=type(value).__name__):
                with self.assertRaisesRegex(DumperError, type(value).__name__):
                    self.dump(value)


if __name__ == '__main__':
    unittest.main()
