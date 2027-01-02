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
import enum
import functools
import importlib.metadata
import operator
import re
import sys
import typing
from typing import Any

__all__ = [
    # functions
    'add_note', 'entry_points', 'exact_bytes', 'member_name', 'union',

    # classes
    'EllipsisType', 'NoneType', 'NotImplementedType',

    # constants
    'UTC', 'ZONEINFO',

    # modules
    'zoneinfo',

    # typing
    'Callable', 'Self', 'TypeAlias',
]

# Vermin cannot see that the ``else`` branch of a ``sys.version_info`` guard never
# runs on the older interpreter, so each use of a newer standard library there
# carries ``# novermin``, per line, as PyPCAPKit's compat module does.

# collections.abc.Callable takes a subscript from 3.9; before it, typing's does.
if sys.version_info < (3, 9):
    from typing import Callable
else:
    from collections.abc import Callable  # novermin

# zoneinfo is new in 3.9; before it, backports.zoneinfo, which pyproject.toml
# requires there and the conda package does not, so it may be missing.
if sys.version_info < (3, 9):
    try:
        from backports import zoneinfo
    except ImportError:
        zoneinfo = None
else:
    import zoneinfo  # novermin

#: A tuple of :class:`zoneinfo.ZoneInfo`, empty where neither :mod:`zoneinfo` nor
#: ``backports.zoneinfo`` imports, so that a registry names the type only where it exists.
ZONEINFO: tuple[type, ...] = () if zoneinfo is None else (zoneinfo.ZoneInfo,)

# typing.TypeAlias is new in 3.10; before it, typing_extensions'.
if sys.version_info < (3, 10):
    from typing_extensions import TypeAlias
else:
    from typing import TypeAlias  # novermin

# types names the singletons' types from 3.10; before it, each is its singleton's type.
if sys.version_info < (3, 10):
    EllipsisType = type(Ellipsis)
    NoneType = type(None)
    NotImplementedType = type(NotImplemented)
else:
    from types import EllipsisType, NoneType, NotImplementedType  # novermin

# entry_points() takes group= from 3.10, and there reads one distribution per
# normalized name, the first on sys.path; before it, it maps every group to the
# entry points of every distribution, so one installed twice advertises a format
# twice, which get_dumper refuses (#639).
if sys.version_info < (3, 10):
    def entry_points(group: str) -> Any:
        """The entry points advertised under ``group``, by the first distribution of each normalized name, as
        Python 3.10 reads them."""
        seen: set[str] = set()
        found = []
        for dist in importlib.metadata.distributions():
            name = dist.metadata['Name']
            if name is not None:
                key = re.sub(r'[-_.]+', '_', name).lower()
                if key in seen:
                    continue
                seen.add(key)
            found.extend(point for point in dist.entry_points if point.group == group)
        return tuple(found)
else:
    def entry_points(group: str) -> Any:
        """The entry points advertised under ``group``."""
        return importlib.metadata.entry_points(group=group)  # novermin

# A type takes | from 3.10; before it, typing.Union joins them.
if sys.version_info < (3, 10):
    def union(*members: Any) -> Any:
        """The union of ``members``, as :data:`typing.Union` takes them, since no type takes ``|`` before 3.10."""
        return typing.Union[members]
else:
    def union(*members: Any) -> Any:
        """The union of ``members``, as ``|`` joins them."""
        return functools.reduce(operator.or_, members)

# typing.Self is new in 3.11; before it, typing_extensions'.
if sys.version_info < (3, 11):
    from typing_extensions import Self
else:
    from typing import Self  # novermin

# datetime.UTC is new in 3.11, an alias of timezone.utc.
if sys.version_info < (3, 11):
    UTC = datetime.timezone.utc
else:
    from datetime import UTC  # novermin

# BaseException.add_note is new in 3.11; before it, the note goes to __notes__,
# which no traceback prints there.
if sys.version_info < (3, 11):
    def add_note(exc: BaseException, note: str) -> None:
        """Add ``note`` to ``exc``'s ``__notes__``, which no traceback prints before Python 3.11."""
        if not hasattr(exc, '__notes__'):
            exc.__notes__ = []  # type: ignore[attr-defined]
        exc.__notes__.append(note)  # type: ignore[attr-defined]
else:
    def add_note(exc: BaseException, note: str) -> None:
        """Add ``note`` to ``exc``'s notes, through its ``add_note()``."""
        exc.add_note(note)  # novermin

# bytes.__bytes__ is new in 3.11; before it, the buffer, which no class overrides
# before 3.12, reads the data.
if sys.version_info < (3, 11):
    def exact_bytes(value: bytes) -> bytes:
        """The data of ``value``, a :obj:`bytes`, as a :obj:`bytes`, read by its buffer, which no class overrides
        before Python 3.12."""
        return bytes(memoryview(value))
else:
    def exact_bytes(value: bytes) -> bytes:
        """The data of ``value``, a :obj:`bytes`, as a :obj:`bytes`, whatever methods a subclass overrides."""
        return bytes.__bytes__(value)  # novermin

# A combined flag is named from 3.11, its members' names joined by |; before it,
# its name is None, so the formats writing a member's name write what 3.11 does
# through this (#639).
if sys.version_info < (3, 11):
    def member_name(member: enum.Enum) -> str | None:
        """``member``'s name, a combined flag's as Python 3.11 names it: the names of its one-bit members in
        definition order, then of each other member it holds whole, joined by ``|``, then any bits none holds as a
        number; :data:`None` for a flag holding no member. An :class:`enum.IntFlag` below zero is read by the flag's
        bit width first, as 3.11 reads it."""
        if member.name is not None or not isinstance(member, enum.Flag):
            return member.name
        cls = type(member)
        flag_mask = functools.reduce(operator.or_, (flag.value for flag in cls.__members__.values()), 0)
        all_bits = (1 << flag_mask.bit_length()) - 1
        value = member.value
        if value < 0 and (value < ~all_bits or value & (all_bits ^ flag_mask)):
            value += max(all_bits + 1, 1 << value.bit_length())
        if value < 0:
            value += all_bits + 1
        for flag in cls.__members__.values():  # a value read so is the member holding it, where one does
            if flag.value == value:
                return flag.name
        singles = [flag for flag in cls if flag.value > 0 and not flag.value & (flag.value - 1)]
        found = [flag for flag in singles if value & flag.value]
        if value & ~functools.reduce(operator.or_, (flag.value for flag in singles), 0):
            for flag in cls.__members__.values():  # an alias is its member again, so once
                if flag not in found and flag.value and flag.value & value == flag.value:
                    found.append(flag)
        combined = functools.reduce(operator.or_, (flag.value for flag in found), 0)
        if not combined:
            return None
        unknown = value ^ combined
        return '|'.join(flag.name for flag in found) + (f'|{unknown!r}' if unknown else '')
else:
    def member_name(member: enum.Enum) -> str | None:
        """``member``'s name, a combined flag's joined by ``|`` from its members'."""
        return member.name
