"""``dictdumper.utilities.compat`` as each Python it ports to runs it (#639): the module run afresh with
``sys.version_info`` patched, and with stand-ins for ``typing_extensions`` and ``backports.zoneinfo``, so each port runs
on whichever Python runs the suite, no newer than the one that would take it.

"""

from __future__ import annotations

import collections.abc
import datetime
import importlib
import importlib.metadata
import importlib.util
import sys
import types
import typing
import unittest
from typing import Any
from unittest import mock

import dictdumper.utilities.compat

#: The Pythons each branch of the module is taken on, as far as the one running the suite.
VERSIONS = [version for version in ((3, 8), (3, 9), (3, 10), (3, 11)) if version <= sys.version_info[:2]]

#: What the stand-in ``typing_extensions`` holds, so the ports below Python 3.11 are told from the standard library's.
STAND_INS = {'Self': object(), 'TypeAlias': object()}

#: The stand-in ``backports.zoneinfo`` module's zone type.
BackportedZone = type('ZoneInfo', (), {})


def load(version: tuple[int, int], *, backports: bool = True) -> Any:
    """``dictdumper.utilities.compat`` run afresh as on Python ``version``, with ``backports.zoneinfo`` importing
    only with ``backports``."""
    extensions = types.ModuleType('typing_extensions')
    vars(extensions).update(STAND_INS)
    zone = types.ModuleType('backports.zoneinfo')
    zone.ZoneInfo = BackportedZone  # type: ignore[attr-defined]
    package = types.ModuleType('backports')
    package.zoneinfo = zone  # type: ignore[attr-defined]
    modules = {'typing_extensions': extensions, 'backports': package if backports else None,
               'backports.zoneinfo': zone if backports else None}
    spec = importlib.util.spec_from_file_location('dd_compat_under_test', dictdumper.utilities.compat.__file__)
    assert spec is not None and spec.loader is not None  # nosec: B101
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, 'version_info', (*version, 0, 'final', 0)), mock.patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class TestPorts(unittest.TestCase):
    """Each name is the standard library's own on the Python that added it, and a port on each before it."""

    def test_every_name_bound(self) -> None:
        for version in VERSIONS:
            module = load(version)
            with self.subTest(version=version):
                self.assertEqual([name for name in module.__all__ if not hasattr(module, name)], [])

    def test_typing_names(self) -> None:
        """``Self`` is from :mod:`typing` from Python 3.11, ``TypeAlias`` from 3.10, and each from
        ``typing_extensions`` before it."""
        for version in VERSIONS:
            module = load(version)
            with self.subTest(version=version):
                self.assertIs(module.Self, typing.Self if version >= (3, 11) else STAND_INS['Self'])
                self.assertIs(module.TypeAlias, typing.TypeAlias if version >= (3, 10) else STAND_INS['TypeAlias'])

    def test_singleton_types(self) -> None:
        for version in VERSIONS:
            module = load(version)
            with self.subTest(version=version):
                self.assertIs(module.NoneType, type(None))
                self.assertIs(module.EllipsisType, type(Ellipsis))
                self.assertIs(module.NotImplementedType, type(NotImplemented))

    def test_utc(self) -> None:
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertIs(load(version).UTC, datetime.timezone.utc)

    def test_exact_bytes(self) -> None:
        """A ``bytes`` subclass's data, whatever its ``__bytes__`` gives."""
        class Converting(bytes):
            def __bytes__(self) -> bytes:
                return b'zz'

        for version in VERSIONS:
            data = load(version).exact_bytes(Converting(b'ab'))
            with self.subTest(version=version):
                self.assertIs(type(data), bytes)
                self.assertEqual(data, b'ab')

    def test_add_note(self) -> None:
        """Each note lands in ``__notes__``, after any the exception already holds."""
        for version in VERSIONS:
            exc = ValueError('message')
            module = load(version)
            module.add_note(exc, 'first')
            module.add_note(exc, 'second')
            with self.subTest(version=version):
                self.assertEqual(exc.__notes__, ['first', 'second'])

    def test_entry_points(self) -> None:
        """A group's entry points are asked for by ``group=`` from Python 3.10, and read from the mapping of every
        group before it, a group with none giving none."""
        point = importlib.metadata.EntryPoint(name='lines', value='dictdumper:Tree', group='dictdumper.formats')
        for version in VERSIONS:
            module = load(version)
            with self.subTest(version=version):
                if version >= (3, 10):
                    with mock.patch('importlib.metadata.entry_points', return_value=[point]) as advertised:
                        self.assertEqual(list(module.entry_points('dictdumper.formats')), [point])
                    advertised.assert_called_once_with(group='dictdumper.formats')
                else:
                    found = {'dictdumper.formats': (point,)}
                    with mock.patch('importlib.metadata.entry_points', return_value=found) as advertised:
                        self.assertEqual(module.entry_points('dictdumper.formats'), (point,))
                        self.assertEqual(module.entry_points('console_scripts'), ())
                    advertised.assert_called_with()

    def test_union(self) -> None:
        """``|`` joins the members from Python 3.10, and :data:`typing.Union` before it."""
        for version in VERSIONS:
            union = load(version).union(str, collections.abc.Sized)
            with self.subTest(version=version):
                if version >= (3, 10):
                    self.assertEqual(union, str | collections.abc.Sized)
                else:
                    self.assertEqual(union, typing.Union[str, collections.abc.Sized])

    def test_callable(self) -> None:
        """:class:`collections.abc.Callable` from Python 3.9, which a subscript takes there, and
        :data:`typing.Callable` before it."""
        for version in VERSIONS:
            module = load(version)
            with self.subTest(version=version):
                self.assertIs(module.Callable, collections.abc.Callable if version >= (3, 9) else typing.Callable)
                self.assertEqual(module.Callable[[int], str].__args__, (int, str))

    def test_zoneinfo(self) -> None:
        """The zone type is :mod:`zoneinfo`'s from Python 3.9, ``backports.zoneinfo``'s before it, and there is none
        where that does not import."""
        for version in VERSIONS:
            with self.subTest(version=version):
                if version >= (3, 9):
                    module = load(version, backports=False)
                    self.assertIs(module.zoneinfo, importlib.import_module('zoneinfo'))
                    self.assertEqual(module.ZONEINFO, (module.zoneinfo.ZoneInfo,))
                else:
                    module = load(version)
                    self.assertIs(module.zoneinfo.ZoneInfo, BackportedZone)
                    self.assertEqual(module.ZONEINFO, (BackportedZone,))
                    module = load(version, backports=False)
                    self.assertIsNone(module.zoneinfo)
                    self.assertEqual(module.ZONEINFO, ())


if __name__ == '__main__':
    unittest.main()
