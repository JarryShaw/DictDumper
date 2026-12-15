# -*- coding: utf-8 -*-
"""Helpers shared by the unit tests.

``golden_blocks`` is what the golden-file tests dump, and ``check_golden``
compares each step against ``tests/fixtures/<format>/``. After an intended
output change, ``python -m tests._support`` rewrites the golden files from the
current dumpers; review the diff before committing it.

"""

import datetime
import json
import os
import plistlib
import shutil
import tempfile
import unittest

import dictdumper

#: Directory holding the golden files, one subdirectory per format.
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')

#: Golden-file formats: fixture directory -> (dumper, extension, whether ``None`` is dumped).
GOLDEN_FORMATS = {
    'json': (dictdumper.JSON, 'json', True),
    # PLIST has no null, so its blocks leave the ``None`` out (#138).
    'plist': (dictdumper.PLIST, 'plist', False),
    'tree': (dictdumper.Tree, 'txt', True),
}

#: Values JSON and PLIST both write natively, so each loads back equal to itself.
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


def golden_blocks(*, none: bool = True) -> 'list[tuple[str, dict]]':
    """The ``(name, value)`` blocks the golden-file tests dump, in order.

    Args:
        none: keep the ``None`` value of the first block

    """
    test_1 = {
        'foo': -1,
        'bar': 'Hello, world!',
        'boo': {
            'foo_again': True,
            'bar_again': memoryview(b'bytes'),
            'boo_again': None,
        },
    }
    if not none:
        del test_1['boo']['boo_again']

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
    tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
    test.addCleanup(tmp.cleanup)
    return tmp.name


def read_text(path: str) -> str:
    """Read ``path`` as text."""
    with open(path, encoding='utf-8') as file:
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
    """Dump ``golden_blocks`` with ``fmt``, comparing the file to its golden file after every call."""
    dumper_cls, ext, none = GOLDEN_FORMATS[fmt]
    tmpdir = make_tempdir(test)

    # A second dumper in the same process catches state kept on the class.
    for run in range(2):
        path = os.path.join(tmpdir, f'run_{run}.{ext}')
        dumper = dumper_cls(path)
        with test.subTest(run=run, step=0):
            test.assertEqual(read_text(path), read_text(golden_path(fmt, 0)))

        for step, (name, value) in enumerate(golden_blocks(none=none), start=1):
            dumper(value, name=name)
            with test.subTest(run=run, step=step):
                test.assertEqual(read_text(path), read_text(golden_path(fmt, step)))


def regenerate() -> None:
    """Rewrite every golden file from the current dumpers."""
    for fmt, (dumper_cls, ext, none) in GOLDEN_FORMATS.items():
        os.makedirs(os.path.join(FIXTURES, fmt), exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, f'out.{ext}')
            dumper = dumper_cls(path)
            shutil.copyfile(path, golden_path(fmt, 0))
            for step, (name, value) in enumerate(golden_blocks(none=none), start=1):
                dumper(value, name=name)
                shutil.copyfile(path, golden_path(fmt, step))


if __name__ == '__main__':
    regenerate()
