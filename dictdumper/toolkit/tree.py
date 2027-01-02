"""Tree-View Records
=======================

:mod:`dictdumper.toolkit.tree` holds the encoders
:class:`~dictdumper.formats.tree.Tree` registers for the values it writes as a
branch of their record.

"""

from __future__ import annotations

from typing import Any

from dictdumper.utilities.encoding import make_object

__all__ = ['encode_buffer']


def encode_buffer(o: bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type, its data as :obj:`bytes`, and its text.

    Args:
        o: object to encode; a subclass of :obj:`bytearray` is read by its
            bytes, whatever methods it overrides

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its text decoded
        as UTF-8 with U+FFFD for what does not decode.

    """
    # NOTE: a bytearray subclass is read by bytearray's own copy(), never through a hook it overrides, such as
    # __bytes__ or __buffer__ (#478).
    data = bytes(bytearray.copy(o) if isinstance(o, bytearray) else o)
    return make_object(o, data, text=data.decode(errors='replace'))
