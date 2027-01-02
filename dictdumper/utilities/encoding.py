"""Encoding Helpers
======================

:mod:`dictdumper.utilities.encoding` holds :func:`make_object`, which builds the
record an encoder returns for a value a format has no form for, and
:func:`format_chain`, which names the types an encoding passed through.

"""

from __future__ import annotations

import collections
from typing import Any

__all__ = ['format_chain', 'make_object']


def make_object(o: Any, value: Any, **fields: Any) -> collections.OrderedDict[str, Any]:
    """Create an object with conversion information.

    Args:
        o: object to convert
        value: converted value of ``o``
        **fields: additional information for the conversion

    Returns:
        The record, holding ``o``'s type name as ``type``, then ``value``, then
        ``fields`` in order; a field named ``type`` replaces the type name.

    """
    obj: collections.OrderedDict[str, Any] = collections.OrderedDict()
    obj['type'] = type(o).__name__
    obj['value'] = value
    for key, val in fields.items():
        obj[key] = val
    return obj


def format_chain(passed: list[type]) -> str:
    """Name the types an encoding passed through, up to the first that came back.

    Args:
        passed: the types, in the order the encoding passed through them

    Returns:
        Their names, joined by arrows.

    """
    names: list[str] = []
    seen: set[type] = set()
    for type_ in passed:
        names.append(type_.__name__)
        if type_ in seen:
            break
        seen.add(type_)
    return ' -> '.join(names)
