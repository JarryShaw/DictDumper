"""Tree-View Records
=======================

:mod:`dictdumper.toolkit.tree` holds the encoders
:class:`~dictdumper.formats.tree.Tree` registers for the values it writes as a
branch of their record.

"""
from typing import Any

from dictdumper.utilities.encoding import make_object

__all__ = ['encode_buffer']


def encode_buffer(o: bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type, its data as :obj:`bytes`, and its text.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its text decoded
        as UTF-8 with U+FFFD for what does not decode.

    """
    data = bytes(o)
    return make_object(o, data, text=data.decode(errors='replace'))
