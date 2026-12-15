"""PLIST Records
===================

:mod:`dictdumper.toolkit.plist` holds the encoders
:class:`~dictdumper.formats.plist.PLIST` registers for the values a property list
has no element for.

"""
from typing import Any

from dictdumper.utilities.encoding import make_object

__all__ = ['encode_buffer', 'encode_none']


def encode_none(o: None) -> dict[str, Any]:
    """Record ``None``, which a property list has no element for.

    Args:
        o: ``None``

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    return make_object(o, 'None')


def encode_buffer(o: bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type and its data, as :obj:`bytes`.

    Args:
        o: object to encode

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    return make_object(o, bytes(o))
