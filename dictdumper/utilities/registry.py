"""Registered Formats
========================

:mod:`dictdumper.utilities.registry` holds the dumpers by the name of their
format, which :func:`~dictdumper.formats.get_dumper` looks up, and :func:`hold`,
which registers one. It sits in :mod:`dictdumper.utilities`, so that
:meth:`~dictdumper.dumper.Dumper.__init_subclass__` registers a class without
importing :mod:`dictdumper.formats`, which imports the dumpers.

"""

from __future__ import annotations

import warnings
from typing import Any

from dictdumper.utilities.warnings import RegistryWarning

__all__ = ['FORMATS', 'hold']

#: Dumpers by the name of their format, in lowercase. :mod:`dictdumper.formats`
#: adds the built-in ones, and :func:`hold` each one that a class's ``format``
#: keyword or :func:`~dictdumper.formats.register_dumper` registers.
#:
#: .. versionchanged:: 1.1.0
#:
#:    Holds ``'jsonl'``, ``'toml'`` and ``'yaml'`` (:issue:`219`, :issue:`220`,
#:    :issue:`221`).
FORMATS: dict[str, type[Any]] = {}


def hold(format: str, dumper: type[Any], *, stacklevel: int = 1) -> None:  # pylint: disable=redefined-builtin
    """Register ``dumper`` under ``format`` lowercased, replacing the dumper holding it.

    Args:
        format: name to register ``dumper`` under, in any letter case,
            lowercased
        dumper: dumper class
        stacklevel: frame the warning names, counted as :func:`warnings.warn`
            counts it from the caller of :func:`hold`

    Warns:
        RegistryWarning: another dumper held the name

    .. versionchanged:: 1.1.0

       ``'jsonl'``, ``'toml'`` and ``'yaml'`` are built-in names, so registering
       another dumper under one replaces the built-in one and warns with
       :exc:`~dictdumper.utilities.warnings.RegistryWarning`, where it was silent
       (:issue:`219`, :issue:`220`, :issue:`221`).

    """
    # NOTE: a str subclass is lowercased by str.lower(), never through a lower() it overrides, so the key is a
    # plain str (#541).
    format = str.lower(format)
    holder = FORMATS.get(format)
    if holder is not None and holder is not dumper:
        warnings.warn(f'{dumper.__module__}.{dumper.__qualname__} replaces '
                      f'{holder.__module__}.{holder.__qualname__} as {format!r}', RegistryWarning,
                      stacklevel=stacklevel + 1)
    FORMATS[format] = dumper
