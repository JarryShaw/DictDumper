"""``get_dumper``: the built-in formats, those a class registers with the ``format`` keyword or ``register_dumper``
(#348), and those a distribution advertises under ``dictdumper.formats`` (#165), each name lowercased by
``str.lower()`` (#348, #541).

A test distribution is a ``.dist-info`` directory and a module written to a
temporary directory put first on ``sys.path``, which is where
``importlib.metadata`` looks for distributions. A test registering a format
restores the registry when it ends.

"""

from __future__ import annotations

import decimal
import importlib
import importlib.metadata
import linecache
import os
import re
import subprocess  # nosec: B404
import sys
import types
import unittest
from unittest import mock

import dictdumper
from dictdumper.formats import register_dumper
from dictdumper.utilities.exceptions import FormatError
from dictdumper.utilities.registry import hold
from dictdumper.utilities.warnings import RegistryWarning
from tests._support import DISTRIBUTION, NO_DISTRIBUTION, catch_warnings, enter_context, make_tempdir, read_text

#: Source of a module defining a third-party format, and names that are no dumper: a class, and no class at all.
FORMAT_SOURCE = '''\
import dictdumper


class Lines(dictdumper.Dumper):

    __type__ = {int: 'write_number'}

    @property
    def kind(self):
        return 'lines'

    def write_block(self, value, file, *, name):
        file.write(f'{name}:')
        for key, item in value.items():
            file.write(f' {key}=')
            self.write(item, file)
        file.write('\\n')

    def write_number(self, value, file):
        file.write(str(value))


NotADumper = dict
NotAClass = len
'''


class KeepsCase(str):
    """A format name whose own ``lower()`` keeps its letter case, which no registration or lookup calls (#541)."""

    def lower(self) -> str:
        return self


def held_as(registry: dict[str, type], dumper: type) -> dict[str, type]:
    """The type of each key ``registry`` holds ``dumper`` under."""
    return {key: type(key) for key, held in registry.items() if held is dumper}


def formats() -> types.ModuleType:
    """The ``dictdumper.formats`` module, imported when the test runs."""
    return importlib.import_module('dictdumper.formats')


def qualified(cls: type) -> str:
    """The name a registry warning gives ``cls``."""
    return f'{cls.__module__}.{cls.__qualname__}'


class TestBuiltInFormats(unittest.TestCase):
    """The formats ``dictdumper`` ships."""

    def test_names(self) -> None:
        for name, dumper_cls in (('json', dictdumper.JSON), ('jsonl', dictdumper.JSONL), ('plist', dictdumper.PLIST),
                                 ('toml', dictdumper.TOML), ('tree', dictdumper.Tree), ('yaml', dictdumper.YAML)):
            with self.subTest(name=name):
                self.assertIs(dictdumper.get_dumper(name), dumper_cls)

    @unittest.skipIf(DISTRIBUTION is None, NO_DISTRIBUTION)
    def test_advertised_as_entry_points(self) -> None:
        """The distribution advertises every built-in format, under the name ``get_dumper`` knows it by."""
        if sys.version_info >= (3, 10):
            points = [point for point in importlib.metadata.entry_points(group='dictdumper.formats')
                      if point.dist is not None and point.dist.name == 'dictdumper']
        else:
            # NOTE: an entry point has no dist, and entry_points() no group, before Python 3.10.
            points = [point for point in importlib.metadata.distribution('dictdumper').entry_points
                      if point.group == 'dictdumper.formats']
        own = {point.name: point.load() for point in points}
        self.assertEqual(own, formats().BUILTIN)
        self.assertEqual(formats().GROUP, 'dictdumper.formats')

    def test_resolved_without_reading_metadata(self) -> None:
        with mock.patch('importlib.metadata.entry_points', side_effect=AssertionError('metadata read')):
            self.assertIs(dictdumper.get_dumper('json'), dictdumper.JSON)

    def test_name_in_another_case_finds_the_same_dumper(self) -> None:
        """The name looked up is lowercased, so the registry answers it without reading metadata."""
        with mock.patch('importlib.metadata.entry_points', side_effect=AssertionError('metadata read')):
            for name, dumper_cls in formats().BUILTIN.items():
                for given in (name.upper(), name.title()):
                    with self.subTest(name=given):
                        self.assertIs(dictdumper.get_dumper(given), dumper_cls)

    def test_str_subclass_name_is_lowercased_by_str_lower(self) -> None:
        with mock.patch('importlib.metadata.entry_points', side_effect=AssertionError('metadata read')):
            for name, dumper_cls in formats().BUILTIN.items():
                with self.subTest(name=name.upper()):
                    self.assertIs(dictdumper.get_dumper(KeepsCase(name.upper())), dumper_cls)

    def test_format_not_a_str_raises(self) -> None:
        for value in (1, b'json', None, decimal.Decimal('1')):
            with self.subTest(format=value):
                message = f'^get_dumper takes a format name as a str, not {re.escape(repr(value))}$'
                with self.assertRaisesRegex(TypeError, message):
                    dictdumper.get_dumper(value)  # type: ignore[arg-type]


class TestAdvertisedFormats(unittest.TestCase):
    """Formats other distributions advertise."""

    def setUp(self) -> None:
        self.root = make_tempdir(self)
        enter_context(self, mock.patch.object(sys, 'path', [self.root, *sys.path]))
        self.addCleanup(importlib.invalidate_caches)

    def install(self, dist: str, *, group: str = 'dictdumper.formats', **points: str) -> None:
        """Write the metadata of ``dist``, advertising ``points`` under ``group``, and the module they load from."""
        # NOTE: the directory stem holds the name up to its first hyphen, so a wheel writes underscores.
        info = os.path.join(self.root, f"{dist.replace('-', '_')}-1.0.dist-info")
        os.mkdir(info)
        with open(os.path.join(info, 'METADATA'), 'w', encoding='utf-8') as file:
            file.write(f'Metadata-Version: 2.1\nName: {dist}\nVersion: 1.0\n')
        with open(os.path.join(info, 'entry_points.txt'), 'w', encoding='utf-8') as file:
            file.write(f'[{group}]\n' + ''.join(f'{name} = {value}\n' for name, value in points.items()))

        module = os.path.join(self.root, 'dd_formats_plugin.py')
        if not os.path.exists(module):
            with open(module, 'w', encoding='utf-8') as file:
                file.write(FORMAT_SOURCE)
            self.addCleanup(sys.modules.pop, 'dd_formats_plugin', None)
        importlib.invalidate_caches()

    def test_advertised_format_resolves(self) -> None:
        self.install('dd-lines', lines='dd_formats_plugin:Lines')
        lines = dictdumper.get_dumper('lines')
        self.assertEqual((lines.__module__, lines.__name__), ('dd_formats_plugin', 'Lines'))

        path = os.path.join(self.root, 'out.lines')
        lines(path)({'n': 1}, name='a')
        self.assertEqual(read_text(path), 'a: n=1\n')

    def test_built_in_name_is_never_displaced(self) -> None:
        """An entry point never displaces a built-in name, in any letter case, as a registration does."""
        self.install('dd-rival', json='dd_formats_plugin:Lines', JSON='dd_formats_plugin:Lines')
        for given in ('json', 'JSON'):
            with self.subTest(name=given):
                self.assertIs(dictdumper.get_dumper(given), dictdumper.JSON)
        self.assertNotIn('dd_formats_plugin', sys.modules)

    def test_advertised_name_in_another_case_resolves(self) -> None:
        """An entry point matches by its name lowercased, as the name looked up is."""
        self.install('dd-upper', LINES='dd_formats_plugin:Lines')
        for given in ('lines', 'Lines', 'LINES'):
            with self.subTest(name=given):
                self.assertEqual(dictdumper.get_dumper(given).__name__, 'Lines')

    def test_entry_point_str_subclass_name_is_lowercased_by_str_lower(self) -> None:
        """A distribution overriding ``entry_points`` may name an entry point by a str subclass."""
        point = importlib.metadata.EntryPoint(name=KeepsCase('LINES'), value='dictdumper:Tree', group=formats().GROUP)
        # NOTE: each distribution's entry points are read before Python 3.10 (#639).
        if sys.version_info >= (3, 10):
            advertised = mock.patch('importlib.metadata.entry_points', return_value=[point])
        else:
            dist = types.SimpleNamespace(metadata={'Name': 'dd-upper'}, entry_points=[point])
            advertised = mock.patch('importlib.metadata.distributions', return_value=[dist])
        with advertised:
            self.assertIs(dictdumper.get_dumper('lines'), dictdumper.Tree)

    def test_entry_point_of_another_group_is_no_format(self) -> None:
        """Only the ``dictdumper.formats`` group advertises formats: an entry point of another group, such as a
        console script, is none, whatever its name."""
        self.install('dd-script', group='console_scripts', lines='dd_formats_plugin:Lines')
        with self.assertRaisesRegex(FormatError, "^unknown format: 'lines'$"):
            dictdumper.get_dumper('lines')

    def test_unknown_format_raises(self) -> None:
        with self.assertRaisesRegex(FormatError, "unknown format: 'nosuch'") as context:
            dictdumper.get_dumper('nosuch')
        self.assertIsInstance(context.exception, LookupError)

    def test_format_advertised_twice_raises(self) -> None:
        self.install('dd-first', lines='dd_formats_plugin:Lines')
        self.install('dd-second', lines='dd_formats_plugin:NotADumper')
        with self.assertRaisesRegex(FormatError,
                                    "^format 'lines' is advertised more than once: "
                                    'dd_formats_plugin:Lines, dd_formats_plugin:NotADumper$'):
            dictdumper.get_dumper('lines')

    def test_format_advertised_in_two_cases_raises(self) -> None:
        """Two entry points whose names differ only in case advertise the same name."""
        self.install('dd-first', lines='dd_formats_plugin:Lines')
        self.install('dd-second', LINES='dd_formats_plugin:NotADumper')
        with self.assertRaisesRegex(FormatError,
                                    "^format 'Lines' is advertised more than once: "
                                    'dd_formats_plugin:Lines, dd_formats_plugin:NotADumper$'):
            dictdumper.get_dumper('Lines')

    def test_entry_point_loading_no_dumper_raises(self) -> None:
        """An entry point loading a class that is no dumper, or no class at all, raises naming the entry point."""
        self.install('dd-broken', broken='dd_formats_plugin:NotADumper', unclassed='dd_formats_plugin:NotAClass')
        for format_, value in (('broken', 'NotADumper'), ('unclassed', 'NotAClass')):
            with self.subTest(format=format_):
                message = f"^format '{format_}' loads dd_formats_plugin:{value}, which is not a Dumper subclass$"
                with self.assertRaisesRegex(TypeError, message):
                    dictdumper.get_dumper(format_)


class TestRegisteredFormats(unittest.TestCase):
    """Formats a class registers with the ``format`` keyword, as PyPCAPKit's dumpers take ``fmt`` (#348)."""

    def setUp(self) -> None:
        self.formats = enter_context(self, mock.patch.dict('dictdumper.utilities.registry.FORMATS'))

    def test_keyword_registers_the_name_in_lowercase(self) -> None:
        class Page(dictdumper.Dumper, format='HTML Page'):
            pass

        self.assertIs(self.formats['html page'], Page)
        self.assertNotIn('HTML Page', self.formats)
        for given in ('HTML Page', 'html page'):
            with self.subTest(name=given):
                self.assertIs(dictdumper.get_dumper(given), Page)

    def test_keyword_lowercases_a_str_subclass_by_str_lower(self) -> None:
        class Page(dictdumper.Dumper, format=KeepsCase('MyFmt')):
            pass

        self.assertEqual(held_as(self.formats, Page), {'myfmt': str})
        self.assertIs(dictdumper.get_dumper('myfmt'), Page)

    def test_registered_name_resolves_without_reading_metadata(self) -> None:
        """A registered name comes before the entry points, which are not read for it."""
        class HTML(dictdumper.Dumper, format='html'):
            pass

        with mock.patch('importlib.metadata.entry_points', side_effect=AssertionError('metadata read')):
            self.assertIs(dictdumper.get_dumper('html'), HTML)

    def test_no_keyword_registers_nothing(self) -> None:
        before = dict(self.formats)

        class Plain(dictdumper.Dumper):
            pass

        class Unnamed(dictdumper.Dumper, format=None):
            pass

        class PriceJSON(dictdumper.JSON):
            pass

        self.assertEqual(self.formats, before)
        for dumper in (Plain, Unnamed, PriceJSON):
            with self.subTest(dumper=dumper.__name__):
                self.assertNotIn(dumper, self.formats.values())

    def test_empty_keyword_is_a_name(self) -> None:
        """Only ``None`` registers nothing: an empty name is held, as ``register_dumper`` holds it."""
        class Blank(dictdumper.Dumper, format=''):
            pass

        self.assertIs(self.formats[''], Blank)
        self.assertIs(dictdumper.get_dumper(''), Blank)

    def test_subclass_registers_only_with_a_keyword_of_its_own(self) -> None:
        class HTML(dictdumper.Dumper, format='html'):
            pass

        class Plain(HTML):
            pass

        class XHTML(HTML, format='xhtml'):
            pass

        self.assertIs(dictdumper.get_dumper('html'), HTML)
        self.assertIs(dictdumper.get_dumper('xhtml'), XHTML)
        self.assertNotIn(Plain, self.formats.values())

    def test_held_name_goes_to_the_newcomer(self) -> None:
        """The newcomer replaces the holder, warning from its class statement with both classes' names."""
        class HTML(dictdumper.Dumper, format='html'):
            pass

        with self.assertWarns(RegistryWarning) as context:
            class Rival(dictdumper.Dumper, format='html'):
                pass

        self.assertEqual(str(context.warning), f"{qualified(Rival)} replaces {qualified(HTML)} as 'html'")
        self.assertIn('class Rival(', linecache.getline(context.filename, context.lineno))
        self.assertIs(dictdumper.get_dumper('html'), Rival)

    def test_name_held_in_another_case_is_the_same_name(self) -> None:
        class HTML(dictdumper.Dumper, format='html'):
            pass

        with self.assertWarns(RegistryWarning) as context:
            class Rival(dictdumper.Dumper, format='HTML'):
                pass

        self.assertEqual(str(context.warning), f"{qualified(Rival)} replaces {qualified(HTML)} as 'html'")
        self.assertIs(dictdumper.get_dumper('html'), Rival)

    def test_built_in_name_goes_to_the_newcomer(self) -> None:
        """A built-in name is registered from the start, and goes to a class taking it in any letter case until its
        dumper returns, in any letter case too."""
        for format_, dumper in formats().BUILTIN.items():
            for given in (format_, format_.upper()):
                with self.subTest(format=given):
                    self.assertIs(self.formats[format_], dumper)
                    with self.assertWarns(RegistryWarning) as context:
                        class Rival(dumper, format=given):  # type: ignore[valid-type,misc,call-arg]
                            pass
                    message = f'{qualified(Rival)} replaces {qualified(dumper)} as {format_!r}'
                    self.assertEqual(str(context.warning), message)
                    self.assertIs(dictdumper.get_dumper(format_), Rival)
                    with catch_warnings(action='error'):
                        register_dumper(given, dumper)
                    self.assertIs(dictdumper.get_dumper(format_), dumper)

    def test_warning_shows_under_the_default_filters(self) -> None:
        """A program on the default warning filters prints the warning, and finds the newcomer."""
        code = ('import dictdumper\nclass Rival(dictdumper.JSON, format="json"):\n    pass\n'
                'print(dictdumper.get_dumper("json").__name__)\n')
        env = {key: value for key, value in os.environ.items() if key != 'PYTHONWARNINGS'}
        result = subprocess.run([sys.executable, '-c', code],  # nosec
                                capture_output=True, text=True, check=False, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("<string>:2: RegistryWarning: __main__.Rival replaces dictdumper.formats.json.JSON as 'json'\n",
                      result.stderr)
        self.assertEqual(result.stdout, 'Rival\n')

    def test_format_not_a_str_raises_and_registers_nothing(self) -> None:
        before = dict(self.formats)
        for value in (1, b'html', ['html'], decimal.Decimal('1')):
            with self.subTest(format=value):
                message = f'^Bad takes its format name as a str, not {re.escape(repr(value))}$'
                with self.assertRaisesRegex(TypeError, message):
                    class Bad(dictdumper.Dumper, format=value):  # type: ignore[arg-type]
                        pass
        self.assertEqual(self.formats, before)

    def test_unknown_class_keyword_raises_and_registers_nothing(self) -> None:
        """The interpreter raises the TypeError, in wording CPython's and PyPy's do not share."""
        before = dict(self.formats)
        for keywords in ({'bogus': 1}, {'format': 'bogus', 'bogus': 1}):
            with self.subTest(keywords=keywords):
                with self.assertRaises(TypeError):
                    class Bad(dictdumper.Dumper, **keywords):
                        pass
                self.assertEqual(self.formats, before)

    def test_refused_body_registers_nothing(self) -> None:
        """A ``__type__`` that is no dict, and each entry ``register`` refuses, leave the name unregistered."""
        before = dict(self.formats)
        for declared, message in (([int], 'Bad.__type__ maps types to entries, not a list'),
                                  ({'int': 'write_number'}, "Bad registers a type, not 'int'"),
                                  ({int: 'nosuch'}, "Bad has no method 'nosuch' to write int"),
                                  ({int: 1}, 'Bad needs an encoder or a method name for int, not 1'),
                                  ({int: decimal.Decimal('1')},
                                   "Bad needs an encoder or a method name for int, not Decimal('1')")):
            with self.subTest(declared=declared):
                with self.assertRaisesRegex(TypeError, f'^{re.escape(message)}$'):
                    class Bad(dictdumper.Dumper, format='bad'):
                        __type__ = declared  # type: ignore[assignment]
                self.assertEqual(self.formats, before)


class TestRegisterDumper(unittest.TestCase):
    """``register_dumper`` registers a class without the keyword, under its rule, as PyPCAPKit's does (#348)."""

    def setUp(self) -> None:
        self.formats = enter_context(self, mock.patch.dict('dictdumper.utilities.registry.FORMATS'))

    def test_registers_a_class_without_the_keyword(self) -> None:
        class PriceJSON(dictdumper.JSON):
            pass

        with catch_warnings(action='error'):
            register_dumper('Price JSON', PriceJSON)
        self.assertIs(self.formats['price json'], PriceJSON)
        self.assertNotIn('Price JSON', self.formats)
        for given in ('Price JSON', 'price json'):
            with self.subTest(name=given):
                self.assertIs(dictdumper.get_dumper(given), PriceJSON)

    def test_str_subclass_name_is_lowercased_by_str_lower(self) -> None:
        """A new name is held as a plain str, a built-in one goes to another dumper, and back to its own silently."""
        class PriceJSON(dictdumper.JSON):
            pass

        with catch_warnings(action='error'):
            register_dumper(KeepsCase('PRICE'), PriceJSON)
        self.assertEqual(held_as(self.formats, PriceJSON), {'price': str})
        self.assertIs(dictdumper.get_dumper('price'), PriceJSON)

        with self.assertWarns(RegistryWarning) as context:
            register_dumper(KeepsCase('JSON'), PriceJSON)
        message = f"{qualified(PriceJSON)} replaces {qualified(dictdumper.JSON)} as 'json'"
        self.assertEqual(str(context.warning), message)
        with catch_warnings(action='error'):
            register_dumper(KeepsCase('JSON'), dictdumper.JSON)
        self.assertEqual(held_as(self.formats, dictdumper.JSON), {'json': str})

    def test_same_dumper_again_is_silent(self) -> None:
        class HTML(dictdumper.JSON, format='html'):
            pass

        with catch_warnings(action='error'):
            register_dumper('html', HTML)
            register_dumper('html', HTML)
        self.assertIs(dictdumper.get_dumper('html'), HTML)

    def test_held_name_goes_to_the_newcomer(self) -> None:
        """The newcomer replaces the holder, warning from the call with both classes' names."""
        class HTML(dictdumper.JSON, format='html'):
            pass

        class Rival(dictdumper.JSON):
            pass

        with self.assertWarns(RegistryWarning) as context:
            register_dumper('html', Rival)
        self.assertEqual(str(context.warning), f"{qualified(Rival)} replaces {qualified(HTML)} as 'html'")
        self.assertIn("register_dumper('html', Rival)", linecache.getline(context.filename, context.lineno))
        self.assertIs(dictdumper.get_dumper('html'), Rival)

    def test_name_held_in_another_case_is_the_same_name(self) -> None:
        class HTML(dictdumper.JSON, format='html'):
            pass

        class Rival(dictdumper.JSON):
            pass

        with self.assertWarns(RegistryWarning) as context:
            register_dumper('HTML', Rival)
        self.assertEqual(str(context.warning), f"{qualified(Rival)} replaces {qualified(HTML)} as 'html'")
        self.assertIs(dictdumper.get_dumper('html'), Rival)

    def test_built_in_name_goes_back_to_its_own_dumper_alone(self) -> None:
        """A built-in name goes to another dumper with a warning, a built-in one included, and back silently, in any
        letter case."""
        for format_, dumper in formats().BUILTIN.items():
            for given in (format_, format_.upper()):
                with self.subTest(format=given):
                    other = next(cls for cls in formats().BUILTIN.values() if cls is not dumper)
                    with self.assertWarns(RegistryWarning) as context:
                        register_dumper(given, other)
                    message = f'{qualified(other)} replaces {qualified(dumper)} as {format_!r}'
                    self.assertEqual(str(context.warning), message)
                    self.assertIs(dictdumper.get_dumper(format_), other)
                    with catch_warnings(action='error'):
                        register_dumper(given, dumper)
                    self.assertIs(dictdumper.get_dumper(format_), dumper)

    def test_format_not_a_str_raises_and_registers_nothing(self) -> None:
        before = dict(self.formats)
        for value in (1, b'json', None, ['json'], decimal.Decimal('1')):
            with self.subTest(format=value):
                message = f'^register_dumper takes a format name as a str, not {re.escape(repr(value))}$'
                with self.assertRaisesRegex(TypeError, message):
                    register_dumper(value, dictdumper.JSON)  # type: ignore[arg-type]
        self.assertEqual(self.formats, before)

    def test_no_dumper_raises_and_registers_nothing(self) -> None:
        before = dict(self.formats)
        for value in ('JSON', None, dict):
            with self.subTest(dumper=value):
                message = f'^register_dumper takes a Dumper subclass, not {re.escape(repr(value))}$'
                with self.assertRaisesRegex(TypeError, message):
                    register_dumper('html', value)  # type: ignore[arg-type]
        self.assertEqual(self.formats, before)


class TestHold(unittest.TestCase):
    """``hold``, which both routes register through, lowercases the name as they do (#348)."""

    def setUp(self) -> None:
        self.formats = enter_context(self, mock.patch.dict('dictdumper.utilities.registry.FORMATS'))

    def test_name_in_another_case_replaces_the_holder(self) -> None:
        class Rival(dictdumper.JSON):
            pass

        with self.assertWarns(RegistryWarning) as context:
            hold('JSON', Rival)
        self.assertEqual(str(context.warning), f"{qualified(Rival)} replaces {qualified(dictdumper.JSON)} as 'json'")
        self.assertEqual(context.filename, __file__)
        self.assertNotIn('JSON', self.formats)
        self.assertIs(dictdumper.get_dumper('json'), Rival)

    def test_holder_in_another_case_is_silent(self) -> None:
        """The dumper holding a name registered again under it, in another case, changes nothing."""
        before = dict(self.formats)
        with catch_warnings(action='error'):
            hold('JsOn', dictdumper.JSON)
        self.assertEqual(self.formats, before)
        self.assertIs(dictdumper.get_dumper('json'), dictdumper.JSON)


if __name__ == '__main__':
    unittest.main()
