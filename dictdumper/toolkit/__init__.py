"""Encoding Tools
====================

:mod:`dictdumper.toolkit` holds the encoders the dumpers register: those of
:mod:`~dictdumper.toolkit.dumper`, which every dumper inherits, and a module for
each format with encoders of its own. Each returns a
:func:`~dictdumper.utilities.encoding.make_object` record, and imports nothing
from :mod:`dictdumper` but :mod:`dictdumper.utilities`, so a subclass may register
one for a type of its own.

A format's encoders are re-exported under its name, as ``plist_encode_buffer``
for :func:`dictdumper.toolkit.plist.encode_buffer`.

"""

from __future__ import annotations

# records every dumper inherits
from dictdumper.toolkit.dumper import (encode_array, encode_complex, encode_deque, encode_enum, encode_items,
                                       encode_namespace, encode_span, encode_text, encode_timedelta, encode_timezone,
                                       encode_zone)
# records of a format
from dictdumper.toolkit.json import encode_bytes as json_encode_bytes
from dictdumper.toolkit.plist import encode_buffer as plist_encode_buffer
from dictdumper.toolkit.plist import encode_none as plist_encode_none
from dictdumper.toolkit.tree import encode_buffer as tree_encode_buffer

__all__ = [
    # records every dumper inherits
    'encode_array', 'encode_complex', 'encode_deque', 'encode_enum', 'encode_items', 'encode_namespace',
    'encode_span', 'encode_text', 'encode_timedelta', 'encode_timezone', 'encode_zone',

    # records of a format
    'json_encode_bytes',
    'plist_encode_buffer', 'plist_encode_none',
    'tree_encode_buffer',
]
