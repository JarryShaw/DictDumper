"""User Defined Exceptions
=============================

:mod:`dictdumper.utilities.exceptions` holds the exceptions :mod:`dictdumper`
raises.

"""

__all__ = ['DumperError', 'FormatError']


class DumperError(TypeError):
    """Unsupported content type."""


class FormatError(LookupError):
    """No dumper is found for a format name."""
