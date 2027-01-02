"""User Defined Warnings
===========================

:mod:`dictdumper.utilities.warnings` holds the warnings :mod:`dictdumper`
issues, and :func:`warn`, which issues one from the caller's frame.

"""

from __future__ import annotations

# NOTE: Python 3.15 imports these on first use (PEP 810); earlier Pythons ignore the name.
__lazy_modules__ = ['inspect']

import inspect
import warnings

__all__ = ['RegistryWarning', 'warn']


class RegistryWarning(UserWarning):
    """A registration changes a dumper dictdumper ships, or replaces an entry of the same class or a format's dumper."""


def warn(message: str) -> None:
    """Issue ``message`` as a :exc:`UnicodeWarning` from the first caller outside :mod:`dictdumper`.

    Args:
        message: warning message

    Notes:
        The call depth grows with nesting, so no fixed ``stacklevel`` fits.

    """
    level, frame = 1, inspect.currentframe()
    while frame is not None and frame.f_globals.get('__name__', '').partition('.')[0] == 'dictdumper':
        level, frame = level + 1, frame.f_back
    warnings.warn(message, UnicodeWarning, stacklevel=level)
