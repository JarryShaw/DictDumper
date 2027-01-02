"""JSON Records
==================

:mod:`dictdumper.toolkit.json` holds the encoders
:class:`~dictdumper.formats.json.JSON` registers for the values JSON has no form
for. :class:`~dictdumper.formats.toml.TOML` registers :func:`encode_bytes` too.

"""

from __future__ import annotations

from typing import Any

from dictdumper.utilities.compat import exact_bytes
from dictdumper.utilities.encoding import make_object

__all__ = ['encode_bytes']


def encode_bytes(o: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type, its text, and its hex digits.

    Args:
        o: object to encode; a subclass of :obj:`bytes` or :obj:`bytearray`
            is read by its bytes, whatever methods it overrides

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its text decoded
        as UTF-8 with U+FFFD for what does not decode.

    """
    # NOTE: a bytes or bytearray subclass is read by its base type's own method, never through a hook it overrides,
    # such as __bytes__ or __buffer__ (#478).
    if isinstance(o, bytes):
        data = exact_bytes(o)
    else:
        data = bytes(bytearray.copy(o) if isinstance(o, bytearray) else o)
    return make_object(o, data.decode(errors='replace'), hex=data.hex())
