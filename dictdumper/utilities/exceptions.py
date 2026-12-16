"""User Defined Exceptions
=============================

:mod:`dictdumper.utilities.exceptions` holds the exceptions :mod:`dictdumper`
raises.

"""

__all__ = ['DumperError', 'FormatError']


class DumperError(TypeError):
    """Unsupported content type.

    .. versionadded:: 0.8.0

    """


class FormatError(LookupError):
    """No dumper, or more than one, is found for a format name."""
