"""``encode_string``, ``encode_xml`` and ``escape_key`` given a ``str`` subclass, or an object whose ``str()`` is one,
against what each gives for a ``str`` of its characters, and ``encode_xml`` against ``xml.sax.saxutils.escape``. Their
other cases are in ``tests.test_json_unit`` and ``tests.test_plist_unit``.

"""

from __future__ import annotations

import enum
import json
import unittest
from collections.abc import Iterator
from typing import SupportsIndex
from xml.sax.saxutils import escape  # nosec: B406 # escape() quotes text and parses no XML

from dictdumper.utilities.escape import encode_string, encode_xml, escape_key
from tests._support import Self, catch_warnings


class Escaping(str):
    """A ``str`` whose ``replace()`` escapes the text it inserts, as ``markupsafe.Markup``'s does."""

    def replace(self, old: str, new: str, count: SupportsIndex = -1) -> Self:
        return type(self)(str.replace(self, old, new.replace('&', '&amp;'), count))


class Iterating(str):
    """A ``str`` whose iteration yields other characters."""

    def __iter__(self) -> Iterator[str]:
        return iter('XY')


class Representing(str):
    """A ``str`` whose ``repr()`` is other text."""

    def __repr__(self) -> str:
        return 'REPR'


class Spelt:
    """An object whose ``str()`` is the ``str`` subclass it holds, and whose ``__format__`` gives other text."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __str__(self) -> str:
        return self.text

    def __format__(self, spec: str) -> str:
        return 'FORMATTED'


class Renamed(str):
    """A ``str`` whose ``str()`` is other text."""

    def __str__(self) -> str:
        return 'OTHER'


class Mixed(str, enum.Enum):
    """A str-mixin enum, whose member's ``str()`` is its name, ``Mixed.B``, not its value."""

    B = 'a&b'


class TestStrSubclasses(unittest.TestCase):
    """Each helper reads a ``str`` subclass by its characters, whatever methods it overrides, as it reads one an
    object's ``str()`` returns (#474, #477)."""

    def test_encode_string(self) -> None:
        """Escaped as ``json.dumps`` escapes its characters, as is the subclass an object's ``str()`` returns (#477)."""
        text = 'a"b\\c\n\x00\U0001f600'
        for value in (Iterating(text), Spelt(Iterating(text))):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(encode_string(value), json.dumps(text)[1:-1])

    def test_encode_xml(self) -> None:
        """Escaped once, as a plain ``str``, though its ``replace()`` escapes again, as is the subclass an object's
        ``str()`` returns (#477)."""
        text = Escaping('Ann & Bob <b>\r')
        for value in (text, Spelt(text)):
            with self.subTest(type=type(value).__name__):
                escaped = encode_xml(value)
                self.assertEqual(escaped, 'Ann &amp; Bob &lt;b&gt;&#13;')
                self.assertIs(type(escaped), str)

    def test_escape_key(self) -> None:
        """Escaped as a plain ``str``, its warning naming it by the ``repr()`` of its characters, not its own, as is the
        subclass an object's ``str()`` returns (#477)."""
        text = 'a\x00b'
        escaped = 'a\\u0000b'
        for value in (Representing(text), Spelt(Representing(text))):
            with self.subTest(type=type(value).__name__):
                with catch_warnings(record=True, action='always') as caught:
                    self.assertEqual(escape_key(value), escaped)
                self.assertEqual(len(caught), 1)
                self.assertIs(caught[0].category, UnicodeWarning)
                self.assertIn(repr(text), str(caught[0].message))
                self.assertIn(repr(escaped), str(caught[0].message))

    def test_own_str(self) -> None:
        """Read by its characters, never by its own ``str()``, such as a str-mixin enum member's name (#474)."""
        for value in (Renamed('a&b'), Mixed.B):
            with self.subTest(type=type(value).__name__):
                self.assertEqual(encode_string(value), 'a&b')
                self.assertEqual(encode_xml(value), 'a&amp;b')
                self.assertEqual(escape_key(value), 'a&amp;b')


class TestXMLEscape(unittest.TestCase):
    """``encode_xml`` escapes by itself, giving the text ``xml.sax.saxutils.escape`` gives with ``&#13;`` for a carriage
    return (#581)."""

    #: The entity ``encode_xml`` writes beside the three ``escape()`` always replaces.
    ENTITIES = {'\r': '&#13;'}

    def test_each_code_point(self) -> None:
        """Every code point gives the same text, alone, beside each character escaped and all in one string."""
        for code in range(0x110000):
            char = chr(code)
            for text in (char, f'&{char}<{char}>\r{char}'):
                if (got := encode_xml(text)) != (want := escape(text, self.ENTITIES)):
                    self.fail(f'U+{code:04X} in {text!r}: {got!r} != {want!r}')
        text = ''.join(map(chr, range(0x110000)))
        self.assertEqual(encode_xml(text), escape(text, self.ENTITIES))


if __name__ == '__main__':
    unittest.main()
