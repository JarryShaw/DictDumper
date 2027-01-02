"""Version Compatibility
===========================

:mod:`dictdumper.utilities.compat` holds what :mod:`dictdumper` uses of a Python
newer than 3.8: the standard library's own object where the interpreter has it,
and a port below that. It is internal, so its names may change in any release.

"""

from __future__ import annotations

# NOTE: Python 3.15 imports these on first use (PEP 810); earlier Pythons ignore the name.
__lazy_modules__ = ['importlib.metadata']

import datetime
import functools
import importlib.metadata
import operator
import sys
import typing
from typing import Any

__all__ = [
    'Callable', 'EllipsisType', 'NoneType', 'NotImplementedType', 'Self', 'TypeAlias', 'UTC', 'ZONEINFO',
    'add_note', 'entry_points', 'exact_bytes', 'union', 'zoneinfo',
]

if sys.version_info >= (3, 11):
    from datetime import UTC
    from typing import Self

    def add_note(exc: BaseException, note: str) -> None:
        """Add ``note`` to ``exc``'s notes, through its ``add_note()``."""
        exc.add_note(note)

    def exact_bytes(value: bytes) -> bytes:
        """The data of ``value``, a :obj:`bytes`, as a :obj:`bytes`, whatever methods a subclass overrides."""
        return bytes.__bytes__(value)
else:
    from typing_extensions import Self

    UTC = datetime.timezone.utc

    def add_note(exc: BaseException, note: str) -> None:
        """Add ``note`` to ``exc``'s ``__notes__``, which no traceback prints before Python 3.11."""
        if not hasattr(exc, '__notes__'):
            exc.__notes__ = []  # type: ignore[attr-defined]
        exc.__notes__.append(note)  # type: ignore[attr-defined]

    def exact_bytes(value: bytes) -> bytes:
        """The data of ``value``, a :obj:`bytes`, as a :obj:`bytes`, read by its buffer, which no class overrides
        before Python 3.12."""
        return bytes(memoryview(value))

if sys.version_info >= (3, 10):
    from types import EllipsisType, NoneType, NotImplementedType
    from typing import TypeAlias

    def entry_points(group: str) -> Any:
        """The entry points advertised under ``group``."""
        return importlib.metadata.entry_points(group=group)

    def union(*members: Any) -> Any:
        """The union of ``members``, as ``|`` joins them."""
        return functools.reduce(operator.or_, members)
else:
    from typing_extensions import TypeAlias

    EllipsisType = type(Ellipsis)
    NoneType = type(None)
    NotImplementedType = type(NotImplemented)

    def entry_points(group: str) -> Any:
        """The entry points advertised under ``group``, from the mapping of every group to its own."""
        return importlib.metadata.entry_points().get(group, ())

    def union(*members: Any) -> Any:
        """The union of ``members``, as :data:`typing.Union` takes them, since no type takes ``|`` before 3.10."""
        return typing.Union[members]

if sys.version_info >= (3, 9):
    import zoneinfo
    from collections.abc import Callable
else:
    from typing import Callable

    try:
        from backports import zoneinfo
    except ImportError:
        zoneinfo = None

#: A tuple of :class:`zoneinfo.ZoneInfo`, empty where neither :mod:`zoneinfo` nor
#: ``backports.zoneinfo`` imports, so that a registry names the type only where it exists.
ZONEINFO: tuple[type, ...] = () if zoneinfo is None else (zoneinfo.ZoneInfo,)
