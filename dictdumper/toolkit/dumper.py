"""Shared Records
====================

:mod:`dictdumper.toolkit.dumper` holds the encoders
:class:`~dictdumper.dumper.Dumper` registers, and so every dumper inherits: a
record for each built-in and common standard library type a format may have no
native form for, its text or items plus the fields that rebuild it, or, where no
text builds it, as for a :class:`sentinel`, the text that names it.

"""

from __future__ import annotations

import array
import collections
import datetime
import enum
import types
from typing import Any

from dictdumper.utilities.compat import member_name, zoneinfo
from dictdumper.utilities.encoding import make_object
from dictdumper.utilities.spelling import spell

__all__ = [
    'encode_array', 'encode_complex', 'encode_deque', 'encode_enum', 'encode_items', 'encode_namespace',
    'encode_span', 'encode_text', 'encode_timedelta', 'encode_timezone', 'encode_zone',
]


def encode_items(o: tuple[Any, ...] | set[Any] | frozenset[Any]) -> dict[str, Any]:
    """Record ``o``'s type and its items, as a :obj:`list`.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    return make_object(o, list(o))


def encode_text(o: Any) -> dict[str, Any]:
    """Record ``o``'s type and its text, which rebuilds it or names it.

    A type that parses its text, such as :class:`~decimal.Decimal`, is rebuilt
    from it; :data:`Ellipsis`, :data:`NotImplemented` and a :class:`sentinel`,
    which no text builds, are named by it, their :func:`repr`.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its text as
        :func:`~dictdumper.utilities.spelling.spell` gives it.

    """
    return make_object(o, spell(o))


def encode_complex(o: complex) -> dict[str, Any]:
    """Record ``o``'s type, its text, and its parts.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``real`` and ``imag``, its
        text ``str(o)``, or an enum member's as :func:`~dictdumper.utilities.spelling.spell` gives it.

    """
    # NOTE: only a member is spelt as a complex; another subclass keeps its own str() (#256).
    return make_object(o, spell(o) if isinstance(o, enum.Enum) else str(o), real=o.real, imag=o.imag)


def encode_span(o: range | slice) -> dict[str, Any]:
    """Record ``o``'s type, its text, and its bounds.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``start``, ``stop`` and
        ``step``.

    """
    return make_object(o, str(o), start=o.start, stop=o.stop, step=o.step)


def encode_timedelta(o: datetime.timedelta) -> dict[str, Any]:
    """Record ``o``'s type, its text, and its fields.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``days``, ``seconds`` and
        ``microseconds``, its text as :func:`~dictdumper.utilities.spelling.spell` gives it.

    """
    return make_object(o, spell(o), days=o.days, seconds=o.seconds, microseconds=o.microseconds)


def encode_timezone(o: datetime.timezone) -> dict[str, Any]:
    """Record ``o``'s type, its name, and its offset.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``offset``, a
        :obj:`datetime.timedelta`.

    """
    return make_object(o, str(o), offset=o.utcoffset(None))


def encode_zone(o: zoneinfo.ZoneInfo) -> dict[str, Any]:
    """Record ``o``'s type and its key.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its value :obj:`None` for a zone
        read from a file, which has no key.

    """
    return make_object(o, o.key)


def encode_enum(o: enum.Enum) -> dict[str, Any]:
    """Record ``o``'s type, its value, and its name.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``name``, a combined flag's joined from
        its members' as Python 3.11 names it, on every Python.

    """
    return make_object(o, o.value, name=member_name(o))


def encode_deque(o: collections.deque[Any]) -> dict[str, Any]:
    """Record ``o``'s type, its items, as a :obj:`list`, and its bound.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``maxlen``.

    """
    return make_object(o, list(o), maxlen=o.maxlen)


def encode_array(o: array.array) -> dict[str, Any]:
    """Record ``o``'s type, its items, as a :obj:`list`, and its type code.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, with ``typecode``.

    """
    return make_object(o, o.tolist(), typecode=o.typecode)


def encode_namespace(o: types.SimpleNamespace) -> dict[str, Any]:
    """Record ``o``'s type and its attributes, as a :obj:`dict`.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    return make_object(o, dict(vars(o)))
