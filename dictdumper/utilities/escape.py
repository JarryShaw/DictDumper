"""Text Escaping
===================

:mod:`dictdumper.utilities.escape` escapes text for the formats that quote it:
:func:`encode_string` for a JSON string, :func:`encode_xml` for XML character
data, and :func:`escape_key` for a PLIST ``<key>``.

"""

from __future__ import annotations

import re
import string

from dictdumper.utilities.warnings import warn

__all__ = ['ESCAPE_DCT', 'XML_FORBIDDEN', 'encode_string', 'encode_xml', 'escape_key']

#: Mapping for escaping special characters (c.f. ``json.encoder.ESCAPE_DCT``, which CPython does not document).
#:
#: .. versionadded:: 0.8.4
#:
#: .. versionchanged:: 0.8.4.post1
#:
#:    Maps a vertical tab to ``\U000b``, which JSON has no escape for; it was
#:    written raw.
#:
#: .. versionchanged:: 0.8.4.post2
#:
#:    Maps a vertical tab to ``\u000b``, where it gave ``\U000b``.
ESCAPE_DCT = {
    '\\': '\\\\',
    '"': '\\"',
    '\b': '\\b',
    '\f': '\\f',
    '\n': '\\n',
    '\r': '\\r',
    '\t': '\\t',
    '\x0b': '\\u000b',
}

#: Code points outside the ``Char`` production of XML 1.0, which neither a
#: ``<string>`` nor a ``<key>`` can carry: C0 controls but tab, line feed and
#: carriage return, surrogates, U+FFFE and U+FFFF.
XML_FORBIDDEN = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def encode_string(value: object) -> str:
    """Escape ``value`` for use as the body of a JSON string.

    Args:
        value: object to escape, converted to :obj:`str` beforehand
            should it not be one already; a subclass of :obj:`str`, as
            ``value`` or as the text its ``str()`` returns, is read by its
            characters, whatever methods it overrides

    Returns:
        The escaped text, *without* the enclosing quotation marks.

    Notes:
        Both mapping keys and string values are escaped through this function,
        so that a key is always written exactly as the string beside it would
        be. Characters outside :data:`string.printable` are emitted as ``\\uXXXX``
        escape sequences, which keeps the output pure ASCII; one above U+FFFF
        takes two, its UTF-16 surrogate pair, as :func:`json.dumps` writes it.

    .. versionadded:: 0.8.5

    .. versionchanged:: 1.0.0

       A character above U+FFFF takes its UTF-16 surrogate pair, where it took
       one ``\\u`` escape of its code point, ``\\u1f600`` for U+1F600, which a
       reader takes as U+1F60 and ``0`` (:issue:`137`).

       Reads a subclass of :obj:`str` by its characters, whatever methods it
       overrides, as ``value`` or as the text its ``str()`` returns. It
       iterated over the subclass, so the subclass's own ``__iter__`` decided
       the characters escaped (:issue:`474`, :issue:`477`).

    """
    text = ''
    # NOTE: a str subclass, as value or as its str(), is read by its characters, never through a method it overrides,
    # such as __iter__ (#474, #477).
    for char in str.__str__(value if isinstance(value, str) else str(value)):
        if char in string.printable:
            temp = ESCAPE_DCT.get(char, char)
        elif (code := ord(char)) > 0xFFFF:
            # NOTE: RFC 8259 section 7 escapes a non-BMP character as its UTF-16 surrogate pair (#137).
            code -= 0x10000
            temp = f'\\u{0xD800 | (code >> 10):04x}\\u{0xDC00 | (code & 0x3FF):04x}'
        else:
            temp = f'\\u{code:04x}'
        text += temp
    return text


def encode_xml(value: object) -> str:
    """Escape ``value`` for use as XML character data.

    Args:
        value: object to escape, converted to :obj:`str` beforehand
            should it not be one already; a subclass of :obj:`str`, as
            ``value`` or as the text its ``str()`` returns, is read by its
            characters, whatever methods it overrides

    Returns:
        The escaped text, with ``&``, ``<`` and ``>`` replaced by the
        corresponding XML entity references, and a carriage return by
        ``&#13;``, since an XML reader turns a raw one, or a CRLF, into a line
        feed.

    Notes:
        Both mapping keys and string values are escaped through this function,
        so that a key XML can carry is written exactly as the string beside it
        would be.

    .. versionadded:: 0.8.5

    .. versionchanged:: 1.0.0

       Writes a carriage return as ``&#13;``. It was written raw, which an XML
       reader reads as a line feed (:issue:`316`).

       Reads a subclass of :obj:`str` by its characters, whatever methods it
       overrides, as ``value`` or as the text its ``str()`` returns. It
       escaped the subclass through its own ``replace()``, so a
       ``markupsafe.Markup``, whose ``replace()`` escapes the text it inserts,
       was escaped twice (:issue:`474`, :issue:`477`).

    """
    # NOTE: a str subclass, as value or as its str(), is read by its characters, never through a method it overrides,
    # such as replace() (#474, #477).
    text = str.__str__(value if isinstance(value, str) else str(value))
    return text.replace('&', '&amp;').replace('>', '&gt;').replace('<', '&lt;').replace('\r', '&#13;')


def escape_key(value: object) -> str:
    """Escape ``value`` for use as the text of a ``<key>``.

    Args:
        value: mapping key or block name, converted to :obj:`str` beforehand
            should it not be one already; a subclass of :obj:`str`, as
            ``value`` or as the text its ``str()`` returns, is read by its
            characters, whatever methods it overrides

    Returns:
        The text :func:`encode_xml` returns, after each code point XML 1.0
        forbids is replaced by its ``\\uXXXX`` escape.

    Warns:
        UnicodeWarning: ``value`` holds such a code point; the warning names
            ``value`` and its escape.

    Notes:
        A ``<key>`` cannot be ``<data>``, so the key loads back spelt with the
        escapes, and can collide with a key already spelt that way.

    """
    # NOTE: a str subclass, as value or as its str(), is read by its characters, so the warning names it by those,
    # never by its own __repr__ (#474, #477).
    text = str.__str__(value if isinstance(value, str) else str(value))
    safe, count = XML_FORBIDDEN.subn(lambda match: f'\\u{ord(match.group()):04x}', text)
    if count:
        warn(f'PLIST key {text!r} holds a code point XML 1.0 forbids, written as {safe!r}')
    return encode_xml(safe)
