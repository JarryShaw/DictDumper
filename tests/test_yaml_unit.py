"""``YAML`` output: a document per block, read back with PyYAML's ``SafeLoader`` (#220), and with libyaml's
``CSafeLoader`` too where PyYAML is built with it, the two reading the same.

The layout is pinned by ``test_layout``, and an explicit key's and an implicit one's by
``test_long_keys_written_explicit`` and ``test_keys_up_to_1024_characters_implicit`` (#576); ``test_new_file_is_empty``
and ``test_each_call_appends_a_document`` compare bytes, a new file's and those each call leaves in place, and
``test_escapes_spelt_by_code_point``, ``test_non_ascii_digit_date_text_quoted`` and ``test_in_range_date_text_bare`` a
value's; ``test_frozendict_written_as_a_dict`` and ``test_frozendict_keeps_the_format_writer`` compare the file a
frozendict gives, on ``YAML`` and on a subclass replacing the dict entry, against the file ``YAML`` writes for the
same dict (#584); every other case compares what PyYAML reads back, a value of each type the registry takes against
its own type and ``repr``, and a key or a block name against the text ``JSON`` spells it as.

"""

from __future__ import annotations

import array
import datetime
import decimal
import math
import os
import re
import sys
import unittest
from collections.abc import Iterator

import dictdumper
from dictdumper.dumper import Dumper
from dictdumper.utilities.exceptions import DumperError
from tests._support import (ATOMS, CONTAINERS, DICT_SHAPES, FROZENDICT, MIXIN_MEMBERS, NO_FROZENDICT, OWN_TEXT_KEYS,
                            READS_BUFFER, ROUND_TRIP, TYPE_MIXIN_MEMBERS, catch_warnings, dict_entry_replaced, frozen,
                            golden_blocks, load_json, make_tempdir, read_bytes, read_text, rebuild, thawed,
                            written_alike)
from tests.test_json_unit import DATE_TEXTS, JSON_STRINGS, dated

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

#: Strings a plain scalar would turn into another type or break, each read back as itself.
LOOKALIKES = ['yes', 'No', 'on', 'OFF', 'y', 'n', 'true', 'False', 'null', '~', 'Null', '', ' ', '1e3', '0x1F',
              '0o17', '017', '0b1', '1_000', '12:30', '190:20:30', '.inf', '-.Inf', '.NaN', '2020-01-31',
              '2020-01-31 20:15:10', '=', '<<', ' lead', 'trail ', 'a: b', 'a #b', '#c', '- x', '? x', '[1]', '{a}',
              '!tag', '&a', '*a', '|', '>', '%YAML', '@', '`', '---', '...', 'a\nb', 'a\r\nb', 'a\x85b',
              'a\u2028b', 'a\u2029b', 'a\tb', '\ufeffbom', 'a\\nb', 'q"q', "s's", 'a\u00a0b']

#: Values YAML has a form for, beyond ``ROUND_TRIP``, each read back equal and of its own type.
NATIVE = {
    'none': None,
    'nan': math.nan,
    'inf': math.inf,
    'negative_inf': -math.inf,
    'exponent': 1e-07,
    'large_exponent': 1e+100,
    'huge_int': 10 ** 400,
    'bytes': b'\x00\xff',
    'empty_bytes': b'',
    'date': datetime.date(2020, 1, 31),
    'datetime': datetime.datetime(2020, 1, 31, 20, 15, 10),
    'microseconds': datetime.datetime(2020, 1, 31, 20, 15, 10, 5),
    'aware': datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=datetime.timezone(datetime.timedelta(hours=-3.5))),
    'utc': datetime.datetime(2020, 1, 31, 20, 15, 10, tzinfo=datetime.timezone.utc),
    'early': datetime.datetime(1, 1, 1),
    'nested': [[{'a': [[], {}]}], {}, []],
}

#: Subclass ``isoformat()`` texts of a date's or a date-time's shape with a field out of range, which YAML reads as
#: no timestamp or, for ``+05:60``, as one of another offset (#599).
OUT_OF_RANGE = ['2021-02-29', '2020-02-30', '2020-01-32', '2020-13-01', '2020-00-00', '2020-00-01', '2020-01-00',
                '0000-01-01', '2020-01-01T24:00:00', '2020-01-01T12:60:00', '2020-01-01T23:59:60',
                '2020-01-01T12:00:00+24:00', '2020-01-01T12:00:00-99:00', '2020-01-01T12:00:00+05:60']

#: Arabic-Indic digits for the ASCII ones, which ``int()`` reads as digits too.
ARABIC_DIGITS = {ord(digit): 0x0660 + int(digit) for digit in '0123456789'}
#: A date's, a date-time's and a time's ``isoformat()`` in Arabic-Indic digits, which PyYAML reads as no timestamp.
NON_ASCII_DIGITS = [text.translate(ARABIC_DIGITS) for text in ('2020-01-31', '2020-01-31T20:15:10', '20:15:10')]

#: Subclass ``isoformat()`` texts the reader takes as a date-time, in forms ``isoformat()`` never gives (#599).
OTHER_FORMS = ['2020-01-31 20:15:10', '2020-01-31t20:15:10', '2020-01-31T20:15:10Z']

#: Subclass ``isoformat()`` texts at the edges of each field's range or with a fraction of three digits, and the
#: timestamp YAML reads each as (#599).
IN_RANGE = {
    '2020-02-29': datetime.date(2020, 2, 29),
    '0001-01-01': datetime.date(1, 1, 1),
    '9999-12-31T23:59:59.999999+23:59': datetime.datetime(
        9999, 12, 31, 23, 59, 59, 999999, tzinfo=datetime.timezone(datetime.timedelta(hours=23, minutes=59))),
    '2020-01-01T00:00:00-23:59': datetime.datetime(
        2020, 1, 1, tzinfo=datetime.timezone(-datetime.timedelta(hours=23, minutes=59))),
    '2020-01-01T00:00:00-00:00': datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc),
    '2020-01-01T00:00:00.123': datetime.datetime(2020, 1, 1, 0, 0, 0, 123000),
}


def load_all(text: str) -> list[object]:
    """The documents of ``text``, read with ``yaml.SafeLoader`` and, where PyYAML has libyaml, ``yaml.CSafeLoader``,
    which must read the same."""
    loaders = [yaml.SafeLoader, *([yaml.CSafeLoader] if yaml.__with_libyaml__ else [])]
    (back, *others) = [list(yaml.load_all(text, Loader=loader)) for loader in loaders]  # nosec: B506 - safe loaders
    for other in others:
        assert repr(other) == repr(back), f'{other!r} != {back!r}'
    return back


def documents(path: str) -> list[object]:
    """The documents of ``path``, read with :func:`load_all`."""
    return load_all(read_text(path))


def same(back: object, value: object) -> bool:
    """Whether ``back`` is ``value``'s type and ``repr``, a NaN's included."""
    return type(back) is type(value) and (repr(back) == repr(value) or back == value)


@unittest.skipIf(yaml is None, 'needs PyYAML, from the test extra')
class TestYAMLFile(unittest.TestCase):
    """The stream a ``YAML`` dumper writes, call by call."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.yaml')

    def dump(self, value: object) -> object:
        """Dump ``{'v': value}`` to a fresh file and return what PyYAML reads back as ``v``."""
        dictdumper.YAML(self.path)({'v': value}, name='block')
        (document,) = documents(self.path)
        return document['value']['v']

    def test_kind_and_filename(self) -> None:
        dumper = dictdumper.YAML(self.path)
        self.assertEqual((dumper.kind, dumper.filename), ('yaml', self.path))
        self.assertIs(dictdumper.get_dumper('yaml'), dictdumper.YAML)

    def test_new_file_is_empty(self) -> None:
        dictdumper.YAML(self.path)
        self.assertEqual(read_bytes(self.path), b'')
        self.assertEqual(documents(self.path), [])

    def test_layout(self) -> None:
        """A key or an item to a row, indented by two spaces, and a mapping or sequence in a sequence from its
        ``-``."""
        dictdumper.YAML(self.path)({'a': [{'b': 1, 'c': []}, [2, [3]], {}], 'd': {'e': None}, 'f': {}}, name='x')
        self.assertEqual(read_text(self.path), '---\nname: "x"\nvalue:\n  "a":\n    - "b": 1\n      "c": []\n'
                                               '    - - 2\n      - - 3\n    - {}\n  "d":\n    "e": null\n  "f": {}\n')

    def test_a_value_after_an_empty_sequence_starts_its_own_row(self) -> None:
        """A mapping or a sequence after an empty sequence in a mapping reads back, as after any other value."""
        block = {'a': [], 'b': {'c': 1}, 'd': [], 'e': [1]}
        dictdumper.YAML(self.path)(block, name='x')
        self.assertEqual(documents(self.path), [{'name': 'x', 'value': block}])

    def test_escapes_spelt_by_code_point(self) -> None:
        """A printable character is written raw, past ASCII too, and any other with no short escape as ``\\uXXXX``
        in the BMP, U+FFFF included, and as ``\\UXXXXXXXX`` past it; the case of the hex digits is not pinned."""
        dictdumper.YAML(self.path)({'k': 'é' + chr(0xFFFF) + chr(0xE0001) + chr(0x7F)}, name='x')
        written = re.sub(r'(?<=\\[uU])[0-9A-Fa-f]+', lambda match: match[0].lower(), read_text(self.path))
        self.assertEqual(written, '---\nname: "x"\nvalue:\n  "k": "é\\uffff\\U000e0001\\u007f"\n')

    def test_each_call_appends_a_document(self) -> None:
        """A call leaves every byte before it as it was, and the stream reads back a document per block."""
        dumper = dictdumper.YAML(self.path)
        written, names = b'', []
        for name, value in golden_blocks():
            dumper(value, name=name)
            names.append(name)
            with self.subTest(name=name):
                text = read_bytes(self.path)
                self.assertTrue(text.startswith(written))
                self.assertEqual([document['name'] for document in documents(self.path)], names)
                written = text

    def test_a_torn_document_loads_as_other_data(self) -> None:
        """A stream cut inside its last document can still load, as data no block held."""
        dumper = dictdumper.YAML(self.path)
        dumper({'a': 1}, name='first')
        dumper({'b': [1, 2], 'c': 'text'}, name='second')
        text = read_text(self.path)
        torn = load_all(text[:text.rindex('\n  "c"')])
        self.assertEqual(torn[-1], {'name': 'second', 'value': {'b': [1, 2]}})

    def test_round_trip(self) -> None:
        """Every value YAML has a form for reads back equal and of its own type."""
        strings = {case: text for case, text in JSON_STRINGS.items() if case != 'lone_surrogates'}
        for case, value in {**ROUND_TRIP, **strings, **NATIVE}.items():
            with self.subTest(case=case):
                self.assertTrue(same(back := self.dump(value), value), f'{back!r} != {value!r}')

    def test_strings_read_back_as_strings(self) -> None:
        """A string is quoted, so one a plain scalar would read as another type, or break, reads back as itself, as
        a value, a key and a block name alike."""
        block = {text: [text, {text: text}] for text in LOOKALIKES}
        dictdumper.YAML(self.path)(block, name='lookalikes')
        self.assertEqual(documents(self.path), [{'name': 'lookalikes', 'value': block}])
        for text in LOOKALIKES:
            dictdumper.YAML(self.path)({text: text}, name=text)
            with self.subTest(text=text):
                self.assertEqual(documents(self.path), [{'name': text, 'value': {text: text}}])

    def test_string_writer_takes_other_types(self) -> None:
        """A type a subclass registers to the string writer is written as a string of its ``str()``, whatever its
        ``__format__`` gives."""
        class Formatted(decimal.Decimal):
            def __format__(self, spec: str) -> str:
                return 'formatted'

        class Decimals(dictdumper.YAML):
            __type__ = {decimal.Decimal: '_append_string'}

        Decimals(self.path)({'d': decimal.Decimal('1.5'), 'f': Formatted('2.5')}, name='x')
        self.assertEqual(documents(self.path), [{'name': 'x', 'value': {'d': '1.5', 'f': '2.5'}}])

    def test_lone_surrogates_written_as_escapes(self) -> None:
        """A lone surrogate, whose escape libyaml refuses, is written as the text of its escape, a high surrogate
        directly before a low one as two, with a warning for each value, key and block name holding one, a value
        of a single surrogate included (#577); the warning names a ``str`` subclass's text by its characters,
        whatever its ``__repr__``."""
        text = JSON_STRINGS['lone_surrogates'] + ' pair\ud83d\ude00'
        safe = text.encode('ascii', 'backslashreplace').decode()
        with catch_warnings(record=True, action='always') as caught:
            dictdumper.YAML(self.path)({text: [text]}, name=text)
        self.assertEqual([(item.category, item.filename) for item in caught], [(UnicodeWarning, __file__)] * 3)
        self.assertEqual({str(item.message) for item in caught},
                         {f'YAML text {text!r} holds a surrogate, written as {safe!r}'})
        self.assertEqual(documents(self.path), [{'name': safe, 'value': {safe: [safe]}}])
        with catch_warnings(action='error'):
            dictdumper.YAML(self.path)({safe: safe}, name='plain')
        self.assertEqual(documents(self.path), [{'name': 'plain', 'value': {safe: safe}}])
        with self.assertWarnsRegex(UnicodeWarning, 'holds a surrogate'):
            dictdumper.YAML(self.path)({'v': '\ud800'}, name='one')

        class Masked(str):
            def __repr__(self) -> str:
                return 'Masked()'

        masked = 'a' + chr(0xD800)
        with catch_warnings(record=True, action='always') as caught:
            dictdumper.YAML(self.path)({'v': Masked(masked)}, name='masked')
        self.assertEqual(len(caught), 1)
        self.assertRegex(str(caught[0].message), re.escape(f'YAML text {masked!r} holds'))

    def test_surrogate_pair_written_as_escapes(self) -> None:
        """A high surrogate directly before a low one, whose escapes libyaml refuses too, is two escapes, warning that
        the text holds a surrogate, in a value, a key and a block name alike (#596)."""
        text = 'a' + chr(0xD83D) + chr(0xDE00) + 'b'
        safe = text.encode('ascii', 'backslashreplace').decode()
        with catch_warnings(record=True, action='always') as caught:
            dictdumper.YAML(self.path)({text: [text]}, name=text)
        self.assertEqual([(item.category, item.filename) for item in caught], [(UnicodeWarning, __file__)] * 3)
        self.assertEqual({str(item.message) for item in caught},
                         {f'YAML text {text!r} holds a surrogate, written as {safe!r}'})
        self.assertEqual(documents(self.path), [{'name': safe, 'value': {safe: [safe]}}])

    def test_every_registered_type_reads_back(self) -> None:
        """A value of each type an entry takes, on ``YAML`` or ``Dumper``, reads back as itself, as the record
        rebuilding it, or, a frozendict, as the same dict."""
        corpus = {**ROUND_TRIP, **NATIVE, **ATOMS, **CONTAINERS, 'time': datetime.time(20, 15, 10, 5),
                  'bytearray': bytearray(b'\x00\xff'), 'memoryview': memoryview(b'\x00\xff')}
        if FROZENDICT is not None:
            corpus['frozendict'] = frozen(NATIVE['nested'][0][0])
        registered = {type_ for cls in dictdumper.YAML.__mro__ if issubclass(cls, Dumper) for type_ in cls.__type__}
        covered = {type_ for value in corpus.values() for type_ in type(value).__mro__}
        self.assertEqual(registered - covered, set())
        for case, value in corpus.items():
            with self.subTest(case=case):
                back = self.dump(value)
                if isinstance(value, (bytearray, memoryview)):
                    back = type(value)(back['value']) if back['type'] == type(value).__name__ else back
                    self.assertEqual(bytes(back), bytes(value))
                else:
                    back, value = rebuild(back), thawed(value)
                self.assertIs(type(back), type(value))
                self.assertTrue(repr(back) == repr(value) or back == value, f'{back!r} != {value!r}')

    def test_keys_and_names_as_json_spells_them(self) -> None:
        """A key at any depth or a block name that is no ``str`` reads back as the text ``JSON`` gives it."""
        keys = [1, 2.5, None, True, math.nan, *MIXIN_MEMBERS.values(),
                *(key for key, _ in {**TYPE_MIXIN_MEMBERS, **OWN_TEXT_KEYS}.values())]
        for key in keys:
            with self.subTest(key=key):
                plain = os.path.join(self.tmpdir, 'out.json')
                dictdumper.JSON(plain)({key: {key: 0}}, name=key)
                dictdumper.YAML(self.path)({key: {key: 0}}, name=key)
                ((text, value),) = load_json(plain).items()
                self.assertEqual(documents(self.path), [{'name': text, 'value': value}])

    def test_long_keys_written_explicit(self) -> None:
        """A key whose quoted text is longer than 1024 characters, the most YAML reads as an implicit key, is an
        explicit key at the top, nested and in a sequence, and the documents after it load (#576)."""
        for key in ('k' * 1023, '\x00' * 171):
            block = {key: 1, 'a': {key: {key: [1]}}, 'b': [{key: {}}, [{key: 'x', 'c': 2}]]}
            with self.subTest(key=key[0]):
                dumper = dictdumper.YAML(self.path)
                dumper({'x': 1}, name='before')
                dumper(block, name=key)
                dumper({'y': 2}, name='after')
                self.assertEqual(documents(self.path), [{'name': 'before', 'value': {'x': 1}},
                                                        {'name': key, 'value': block},
                                                        {'name': 'after', 'value': {'y': 2}}])
        quoted = '"' + 'k' * 1023 + '"'
        dictdumper.YAML(self.path)({'k' * 1023: 1, 'a': [{'k' * 1023: {}}]}, name='x')
        self.assertEqual(read_text(self.path), f'---\nname: "x"\nvalue:\n  ? {quoted}\n  : 1\n  "a":\n'
                                               f'    - ? {quoted}\n      : {{}}\n')

    def test_keys_up_to_1024_characters_implicit(self) -> None:
        """A key whose quoted text is up to 1024 characters stays an implicit key (#576)."""
        for key in ('k' * 1022, '\x00' * 170, '\U0001f600' * 1022):
            with self.subTest(key=key[0]):
                dictdumper.YAML(self.path)({key: [{key: 1}]}, name='x')
                quoted = '"' + key.replace('\x00', '\\u0000') + '"'
                self.assertEqual(read_text(self.path), f'---\nname: "x"\nvalue:\n  {quoted}:\n    - {quoted}: 1\n')
                self.assertEqual(documents(self.path), [{'name': 'x', 'value': {key: [{key: 1}]}}])

    def test_mixin_values(self) -> None:
        """A str- or number-mixin member reads back as its value."""
        for case, member in MIXIN_MEMBERS.items():
            with self.subTest(case=case):
                self.assertTrue(same(self.dump(member), member.value))

    def test_date_text_quoted(self) -> None:
        """A date, a datetime or a time of a subclass whose ``isoformat()`` is no timestamp reads back as its text,
        a timestamp followed by more text among them, and so does an aware datetime whose offset holds seconds."""
        offset = datetime.timezone(datetime.timedelta(hours=1, seconds=1))
        seconds = datetime.datetime(2020, 1, 31, tzinfo=offset)
        self.assertEqual(self.dump(seconds), seconds.isoformat())

        class Registered(dictdumper.YAML):
            __type__ = {datetime.time: '_append_date'}

        for case, text in {**DATE_TEXTS, 'timestamp_first': '2020-01-31 #c'}.items():
            for value in dated(text):
                with self.subTest(case=case, type=type(value).__mro__[1].__name__):
                    Registered(self.path)({'v': value, text: [value]}, name='block')
                    self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'v': text, text: [text]}}])

    def test_out_of_range_date_text_quoted(self) -> None:
        """A subclass's ``isoformat()`` of a date's or a date-time's shape with a field out of range, such as
        ``2021-02-29``, hour 24, second 60 or an offset of 24 hours or 60 minutes, is quoted and reads back as its
        text (#599)."""
        class Registered(dictdumper.YAML):
            __type__ = {datetime.time: '_append_date'}

        for text in OUT_OF_RANGE:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    Registered(self.path)({'v': value, 'a': [value]}, name='block')
                    self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'v': text, 'a': [text]}}])

    def test_non_ascii_digit_date_text_quoted(self) -> None:
        """A subclass's ``isoformat()`` of a date's, a date-time's or a time's shape in Arabic-Indic digits is quoted,
        which the written text shows, since PyYAML reads it back as the same string bare too (#599)."""
        class Registered(dictdumper.YAML):
            __type__ = {datetime.time: '_append_date'}

        for text in NON_ASCII_DIGITS:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    Registered(self.path)({'v': value}, name='block')
                    self.assertEqual(read_text(self.path), f'---\nname: "block"\nvalue:\n  "v": "{text}"\n')
                    self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'v': text}}])

    def test_other_date_forms_quoted(self) -> None:
        """A subclass's ``isoformat()`` in a form PyYAML reads as a timestamp but ``isoformat()`` never gives, a
        space or a ``t`` for its ``T`` or a ``Z`` for its offset, is quoted and reads back as its text (#599)."""
        class Registered(dictdumper.YAML):
            __type__ = {datetime.time: '_append_date'}

        for text in OTHER_FORMS:
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    Registered(self.path)({'v': value}, name='block')
                    self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'v': text}}])

    def test_in_range_date_text_bare(self) -> None:
        """A subclass's ``isoformat()`` at the edges of each field's range or with a fraction of three digits is
        written as it is and reads back as the timestamp it spells (#599)."""
        class Registered(dictdumper.YAML):
            __type__ = {datetime.time: '_append_date'}

        for text, back in IN_RANGE.items():
            for value in dated(text):
                with self.subTest(text=text, type=type(value).__mro__[1].__name__):
                    Registered(self.path)({'v': value}, name='block')
                    self.assertEqual(read_text(self.path), f'---\nname: "block"\nvalue:\n  "v": {text}\n')
                    (document,) = documents(self.path)
                    self.assertTrue(same(document['value']['v'], back))

    def test_date_isoformat_not_a_str(self) -> None:
        """A date whose ``isoformat()`` is no ``str`` is written by its ``str()``, whatever its ``__format__`` gives, as
        a timestamp where YAML reads it so."""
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
        characters, as a timestamp where YAML reads it so."""
        class Renamed(str):
            def __str__(self) -> str:
                return 'OTHER'

        class Day(datetime.date):
            def isoformat(self) -> str:
                return Renamed('2020-12-31')

        self.assertEqual(self.dump(Day(2020, 1, 1)), datetime.date(2020, 12, 31))

    def test_binary_by_its_bytes(self) -> None:
        """A ``bytes`` subclass is written by its bytes, whatever methods it overrides."""
        class Overriding(bytes):
            def __bytes__(self) -> bytes:
                return b'zz'

            def __iter__(self) -> Iterator[int]:
                return iter(b'zz')

        self.assertEqual(self.dump(Overriding(b'ab')), b'ab')

    def test_buffer_overrides_by_their_bytes(self) -> None:
        """A ``bytes`` subclass value is written by its bytes, and a ``bytearray`` subclass value's record holds them,
        never those of its own ``__buffer__``, which CPython reads from 3.12 (PEP 688): on 3.11 the case pins nothing
        (#478)."""
        class Buffered(bytes):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class BufferedArray(bytearray):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        self.assertEqual(self.dump(Buffered(b'ab')), b'ab')
        self.assertEqual(self.dump(BufferedArray(b'ab')), {'type': 'BufferedArray', 'value': b'ab'})

    def test_binary_by_its_buffer(self) -> None:
        """A ``bytearray`` or ``memoryview`` a subclass registers to the binary writer is written by its bytes, a
        ``bytearray`` subclass's never those of its own ``__iter__``, ``__bytes__`` or ``__buffer__``; CPython reads a
        ``__buffer__`` from 3.12 (PEP 688), so on 3.11 that one pins nothing. Another type is read by its buffer, never
        by its ``__bytes__``: one a ``__buffer__`` it defines gives where the interpreter reads that (CPython from
        3.12, PyPy 3.10), else one with no other raises ``TypeError``; PyPy, like CPython 3.11, reads an
        ``array.array`` subclass by the array's own buffer (#478, #639)."""
        class Overriding(bytearray):
            def __iter__(self) -> Iterator[int]:
                return iter(b'zz')

            def __bytes__(self) -> bytes:
                return b'zz'

            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

        class Exporter:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'ab')

        class Exported(array.array):
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'zz')

            def __bytes__(self) -> bytes:
                return b'yy'

        class Registered(dictdumper.YAML):
            __type__ = {bytearray: '_append_binary', memoryview: '_append_binary', Exporter: '_append_binary',
                        array.array: '_append_binary'}

        for value in (bytearray(b'\x00\xff'), Overriding(b'\x00\xff'), memoryview(b'\x00\xff')):
            with self.subTest(type=type(value).__name__):
                Registered(self.path)({'v': value}, name='block')
                self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'v': b'\x00\xff'}}])
        if READS_BUFFER:
            exported = b'ab' if sys.implementation.name == 'pypy' else b'zz'
            Registered(self.path)({'e': Exporter(), 'a': Exported('B', b'ab')}, name='block')
            self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'e': b'ab', 'a': exported}}])
        else:
            Registered(self.path)({'a': Exported('B', b'ab')}, name='block')
            self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'a': b'ab'}}])
            with self.assertRaises(TypeError):
                Registered(self.path)({'e': Exporter()}, name='block')

    def test_binary_by_a_buffer_that_is_not_contiguous(self) -> None:
        """A ``memoryview`` a subclass registers to the binary writer is written by its bytes where it is not
        contiguous too, as YAML's own record of it holds them, and so is a type whose ``__buffer__`` returns such a
        view where the interpreter reads one a class defines (PEP 688), else that raises ``TypeError`` (#490, #639)."""
        class Strided:
            def __buffer__(self, flags: int, /) -> memoryview:
                return memoryview(b'abcd')[::2]

        class Buffers(dictdumper.YAML):
            __type__ = {memoryview: '_append_binary', Strided: '_append_binary'}

        views = {'b': memoryview(b'abcd')[::2], 'r': memoryview(b'abcd')[::-1],
                 'h': memoryview(array.array('H', [1, 2, 3, 4]))[::2]}
        Buffers(self.path)(views, name='block')
        (document,) = documents(self.path)
        self.assertEqual(document, {'name': 'block',
                                    'value': {'b': b'ac', 'r': b'dcba', 'h': array.array('H', [1, 3]).tobytes()}})
        self.assertEqual(document['value'], {case: self.dump(view)['value'] for case, view in views.items()})
        if READS_BUFFER:
            Buffers(self.path)({'s': Strided()}, name='block')
            self.assertEqual(documents(self.path), [{'name': 'block', 'value': {'s': b'ac'}}])
        else:
            with self.assertRaises(TypeError):
                Buffers(self.path)({'s': Strided()}, name='block')

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_written_as_a_dict(self) -> None:
        """A frozendict is written byte for byte as the same dict, at any depth and as a block (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                self.assertEqual(*written_alike(dictdumper.YAML, self.tmpdir, value))

    @unittest.skipIf(FROZENDICT is None, NO_FROZENDICT)
    def test_frozendict_keeps_the_format_writer(self) -> None:
        """A subclass registering only dict leaves a frozendict to the format's own writer, so it is written byte for
        byte as ``YAML`` writes the same dict, which the subclass writes its own way (#584)."""
        for case, value in DICT_SHAPES.items():
            with self.subTest(case=case):
                frozen_file, plain_file, base_file = dict_entry_replaced(dictdumper.YAML, self.tmpdir, value)
                self.assertEqual(frozen_file, base_file)
                self.assertNotEqual(plain_file, base_file)

    def test_unsupported_types(self) -> None:
        for value in (object(), int):
            with self.subTest(type=type(value).__name__):
                with self.assertRaisesRegex(DumperError, type(value).__name__):
                    self.dump(value)


if __name__ == '__main__':
    unittest.main()
