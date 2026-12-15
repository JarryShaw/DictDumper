"""JSON Records
==================

:mod:`dictdumper.toolkit.json` holds the encoders
:class:`~dictdumper.formats.json.JSON` registers for the values JSON has no form
for.

"""
from typing import Any

from dictdumper.utilities.encoding import make_object

__all__ = ['encode_bytes']


def encode_bytes(o: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type, its text, and its hex digits.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record, its text decoded
        as UTF-8 with U+FFFD for what does not decode.

    """
    data = bytes(o)
    return make_object(o, data.decode(errors='replace'), hex=data.hex())
