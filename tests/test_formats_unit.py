# -*- coding: utf-8 -*-
"""``get_dumper``: the built-in formats, and those a distribution advertises under ``dictdumper.formats`` (#165).

A test distribution is a ``.dist-info`` directory and a module written to a
temporary directory put first on ``sys.path``, which is where
``importlib.metadata`` looks for distributions.

"""

import importlib
import importlib.metadata
import os
import sys
import types
import unittest
from unittest import mock

import dictdumper
from dictdumper.utilities.exceptions import FormatError
from tests._support import make_tempdir, read_text

#: Source of a module defining a third-party format, and a name that is no dumper.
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
'''


def formats() -> types.ModuleType:
    """The ``dictdumper.formats`` module, imported when the test runs."""
    return importlib.import_module('dictdumper.formats')


class TestBuiltInFormats(unittest.TestCase):
    """The formats ``dictdumper`` ships."""

    def test_names(self) -> None:
        for name, dumper_cls in (('json', dictdumper.JSON), ('plist', dictdumper.PLIST), ('tree', dictdumper.Tree)):
            with self.subTest(name=name):
                self.assertIs(dictdumper.get_dumper(name), dumper_cls)

    def test_advertised_as_entry_points(self) -> None:
        """The distribution advertises every built-in format, under the name ``get_dumper`` knows it by."""
        points = importlib.metadata.entry_points(group='dictdumper.formats')
        own = {point.name: point.load() for point in points
               if point.dist is not None and point.dist.name == 'dictdumper'}
        self.assertEqual(own, formats().BUILTIN)
        self.assertEqual(formats().GROUP, 'dictdumper.formats')

    def test_resolved_without_reading_metadata(self) -> None:
        with mock.patch('importlib.metadata.entry_points', side_effect=AssertionError('metadata read')):
            self.assertIs(dictdumper.get_dumper('json'), dictdumper.JSON)


class TestAdvertisedFormats(unittest.TestCase):
    """Formats other distributions advertise."""

    def setUp(self) -> None:
        self.root = make_tempdir(self)
        patcher = mock.patch.object(sys, 'path', [self.root, *sys.path])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(importlib.invalidate_caches)

    def install(self, dist: str, **points: str) -> None:
        """Write the metadata of ``dist``, advertising ``points``, and the module they load from."""
        # NOTE: the directory stem holds the name up to its first hyphen, so a wheel writes underscores.
        info = os.path.join(self.root, f"{dist.replace('-', '_')}-1.0.dist-info")
        os.mkdir(info)
        with open(os.path.join(info, 'METADATA'), 'w', encoding='utf-8') as file:
            file.write(f'Metadata-Version: 2.1\nName: {dist}\nVersion: 1.0\n')
        with open(os.path.join(info, 'entry_points.txt'), 'w', encoding='utf-8') as file:
            file.write('[dictdumper.formats]\n' + ''.join(f'{name} = {value}\n' for name, value in points.items()))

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
        self.install('dd-rival', json='dd_formats_plugin:Lines')
        self.assertIs(dictdumper.get_dumper('json'), dictdumper.JSON)
        self.assertNotIn('dd_formats_plugin', sys.modules)

    def test_unknown_format_raises(self) -> None:
        with self.assertRaisesRegex(FormatError, "unknown format: 'nosuch'") as context:
            dictdumper.get_dumper('nosuch')
        self.assertIsInstance(context.exception, LookupError)

    def test_format_advertised_twice_raises(self) -> None:
        self.install('dd-first', lines='dd_formats_plugin:Lines')
        self.install('dd-second', lines='dd_formats_plugin:NotADumper')
        with self.assertRaisesRegex(FormatError,
                                    "'lines' is advertised more than once: "
                                    'dd_formats_plugin:Lines, dd_formats_plugin:NotADumper'):
            dictdumper.get_dumper('lines')

    def test_entry_point_loading_no_dumper_raises(self) -> None:
        self.install('dd-broken', broken='dd_formats_plugin:NotADumper')
        with self.assertRaisesRegex(TypeError, "'broken' loads dd_formats_plugin:NotADumper, which is not a Dumper"):
            dictdumper.get_dumper('broken')


if __name__ == '__main__':
    unittest.main()
