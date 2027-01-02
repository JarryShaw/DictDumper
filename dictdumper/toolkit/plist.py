"""PLIST Records
===================

:mod:`dictdumper.toolkit.plist` holds the encoders
:class:`~dictdumper.formats.plist.PLIST` registers for the values a property list
has no element for. :class:`~dictdumper.formats.toml.TOML` registers
:func:`encode_none` too, and :class:`~dictdumper.formats.yaml.YAML`
:func:`encode_buffer`.

"""

from __future__ import annotations

from typing import Any

from dictdumper.utilities.encoding import make_object

__all__ = ['encode_buffer', 'encode_none']


def encode_none(o: None) -> dict[str, Any]:
    """Record ``None``, which a property list has no element for and TOML has no form for.

    Args:
        o: ``None``

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    return make_object(o, 'None')


def encode_buffer(o: bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type and its data, as :obj:`bytes`.

    Args:
        o: object to encode; a subclass of :obj:`bytearray` is read by its
            bytes, whatever methods it overrides

    Returns:
        The :func:`~dictdumper.utilities.encoding.make_object` record.

    """
    # NOTE: a bytearray subclass is read by bytearray's own copy(), never through a hook it overrides, such as
    # __bytes__ or __buffer__ (#478).
    return make_object(o, bytes(bytearray.copy(o) if isinstance(o, bytearray) else o))
