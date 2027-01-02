"""Tree-View Dumper
======================

:mod:`dictdumper.formats.tree` contains :class:`~dictdumper.formats.tree.Tree`
only, which dumps a tree-view text (TXT) format file. Usage
sample is described as below.

.. code:: python

    >>> dumper = Tree(filename)
    >>> dumper(content_dict_1, name=contentname_1)
    >>> dumper(content_dict_2, name=contentname_2)
    ............

"""

from __future__ import annotations

import contextlib
import datetime
import decimal
import enum
import fractions
import ipaddress
import math
import os
import pathlib
import re
import textwrap
import unicodedata
import uuid
from typing import Any, Literal, TextIO

from dictdumper.dumper import _FROZENDICT, _SENTINEL, Dumper, _Writer
from dictdumper.toolkit.tree import encode_buffer
from dictdumper.utilities.compat import (ZONEINFO, EllipsisType, NoneType, NotImplementedType, Self,
                                         exact_bytes)
from dictdumper.utilities.escape import ESCAPE_DCT
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.textwrap import indent

__all__ = ['Tree']

# headers
#: Tree-view head string.
_HEADER_START = ''  # head
#: Tree-view tail string.
_HEADER_END = ''    # tail

#: What follows the backslash of each escape
#: :data:`~dictdumper.utilities.escape.ESCAPE_DCT` holds for a character
#: :meth:`str.isprintable` rejects, by that character.
_SHORT = {char: escape[1:] for char, escape in ESCAPE_DCT.items() if not char.isprintable()}
#: What stands for an escape's backslash while a string is cut into rows: a
#: noncharacter, which Tree escapes, so it is never raw text, and an escape is
#: told apart from a backslash the text holds.
_MARK = '\ufdd0'
#: The characters an escape holds, by the one after its backslash.
_LENGTHS = {'b': 2, 'f': 2, 'n': 2, 'r': 2, 't': 2, 'u': 6, 'U': 10}
#: Where a row can end inside a word, as after a hyphen: after the escape of a
#: tab, vertical tab, form feed or carriage return, the characters but a space
#: and a line feed that :mod:`textwrap` ends a row at (:issue:`370`).
_BREAKS = re.compile(f'(?<={_MARK}[tfr])|(?<={_MARK}u000b)')


def _escape(char: str) -> str:
    """The escape of ``char``, with ``_MARK`` for its backslash.

    Args:
        char: character :meth:`str.isprintable` rejects

    Returns:
        Its :data:`~dictdumper.utilities.escape.ESCAPE_DCT` escape, such as
        ``\\t``, else ``\\uXXXX`` in the BMP, a surrogate's included, or
        ``\\UXXXXXXXX`` past it.

    """
    code = ord(char)
    return _MARK + (_SHORT.get(char) or (f'u{code:04x}' if code <= 0xFFFF else f'U{code:08x}'))


def _escaped(text: str) -> str:
    """``text`` with each character :meth:`str.isprintable` rejects escaped, as ``_escape`` spells it.

    Args:
        text: text to escape

    Returns:
        ``text`` itself if it is printable.

    """
    if text.isprintable():
        return text
    return ''.join([char if char.isprintable() else _escape(char) for char in text])


def _written(text: str) -> str:
    """``text`` as Tree writes it, a backslash for each ``_MARK``."""
    return text.replace(_MARK, '\\')


def _text(value: object) -> str:
    """The text Tree writes for ``value`` as a string, a key or a block name.

    The number writer passes it a number's text with NaN and infinity
    respelt, so that no escape is respelt.

    Args:
        value: object to write

    Returns:
        The text :func:`~dictdumper.utilities.spelling.spell` gives ``value``,
        each character :meth:`str.isprintable` rejects escaped, a line feed and
        a surrogate among them; a backslash is left as it is (:issue:`251`,
        :issue:`354`, :issue:`362`, :issue:`370`).

    """
    return _written(_escaped(spell(value)))


def _bytes_of(value: bytes | bytearray | memoryview) -> bytes:
    """The contents of ``value``, a buffer Tree writes as bytes.

    Args:
        value: object to write; a subclass of :obj:`bytes` or :obj:`bytearray`
            is read by its bytes, whatever methods it overrides

    Returns:
        An exact :obj:`bytes` of them (:issue:`478`, :issue:`481`).

    """
    if isinstance(value, bytes):
        return exact_bytes(value)
    return bytes(bytearray.copy(value) if isinstance(value, bytearray) else value)


def _hex_of(value: Any) -> str:
    """The hex digits Tree's bytes writer writes for ``value``.

    Args:
        value: object to write: a :obj:`bytes`, :obj:`bytearray` or
            :obj:`memoryview` is read by its bytes, whatever methods it
            overrides, and any other by its ``hex()`` where it has one, else by
            the bytes of a :obj:`memoryview` of it, contiguous or not

    Returns:
        The digits, a ``hex()`` read by its characters (:issue:`482`,
        :issue:`484`), and a buffer's whether or not it is contiguous
        (:issue:`493`).

    Raises:
        TypeError: ``value`` has neither a ``hex()`` nor a buffer, or its
            ``hex()`` returns no :obj:`str`.

    """
    if isinstance(value, (bytes, bytearray, memoryview)):
        return _bytes_of(value).hex()
    # NOTE: a value's own hex() comes before its buffer (#482), and is read by its characters, never through a method a
    # str subclass overrides (#484).
    if hasattr(value, 'hex'):
        return str.__str__(value.hex())
    # NOTE: read as Tree reads a memoryview, so a buffer that is not contiguous is too, which hexlify() refuses (#493).
    return _bytes_of(memoryview(value)).hex()


def _iso_of(value: Any) -> str:
    """The text Tree's date writer writes for ``value``, its ``isoformat()``.

    Args:
        value: object to write, a date, a time or a value of a type a subclass
            registers to the date writer

    Returns:
        An ``isoformat()`` that is a :obj:`str` by its characters, whatever
        methods a subclass of it overrides (:issue:`477`), and any other by the
        characters of its ``str()``, such as ``20201231`` for an :obj:`int`
        (:issue:`518`).

    """
    text = value.isoformat()
    return str.__str__(text if isinstance(text, str) else str(text))


def _on_rows(dumper: Tree, value: Any, writer: _Writer) -> bool:
    """Whether Tree writes ``value`` on rows of its own, by the writer that writes it.

    Args:
        dumper: dumper writing ``value``
        value: object to write, as ``writer`` takes it: a :obj:`str` of its
            text for the string writer, and a :obj:`bytes` for a
            :obj:`bytearray` or :obj:`memoryview` the bytes writer takes
        writer: the writer the entry of ``value`` names, or the branch writer
            for a block's own value

    Returns:
        Whether its key's row ends at the key, a block's at its name, and a
        list opens it with ``|--> --``, measured as the writer reads it
        (:issue:`501`, :issue:`504`): for the array and branch writers, if it
        is true, as a non-empty :obj:`list` or :obj:`dict` is; for the date
        writer, if its ``isoformat()``, or the ``str()`` of one that is no
        :obj:`str`, holds a line feed; for the bool, number and none writers,
        never; and for the bytes writer, one of another type than :obj:`bytes`
        if the hex digits it writes for it, escaped, pass 32 (:issue:`482`,
        :issue:`489`). The string writer's text and a :obj:`bytes` go on rows
        of their own where :meth:`Tree.check_newline` says, but never empty, by
        their characters or bytes, as their writers write ``NIL``
        (:issue:`515`), and the value of a writer Tree does not ship where it
        says.

    """
    # pylint: disable=protected-access
    if writer in (dumper._append_array, dumper._append_branch):
        # NOTE: as these writers tell NIL from rows, by the value's truth.
        return bool(value)
    if writer == dumper._append_date:
        # NOTE: an isoformat() is read as the date writer reads it (#444, #477, #518).
        return '\n' in _iso_of(value)
    if writer in (dumper._append_bool, dumper._append_number, dumper._append_none):
        return False
    if writer == dumper._append_bytes and not isinstance(value, bytes):
        return len(_escaped(_hex_of(value))) > 32
    # NOTE: an empty str or bytes is NIL on its key's row, as its writer writes it, whatever check_newline says, read
    # by its characters or bytes, never by a method it overrides, such as __len__ or __bool__ (#474, #478, #515).
    if writer == dumper._append_string and not spell(value):
        return False
    if writer == dumper._append_bytes and not _bytes_of(value):
        return False
    return dumper.check_newline(value, width=dumper._width)


def _hex_rows(digits: str) -> list[list[str]]:
    """The groups of two characters Tree's bytes writer writes ``digits`` in, by row.

    Args:
        digits: text :func:`_hex_of` gives a value

    Returns:
        ``digits`` cut into groups of two characters, whatever they are, a
        space and a hyphen included, one :meth:`str.isprintable` rejects
        written as Tree escapes it in a key, a line feed as ``\\n`` rather than
        starting a row. A row holds the groups whose written text fits in 32,
        so a printable ``digits`` goes 16 groups to a row (:issue:`489`,
        :issue:`494`, :issue:`496`).

    """
    # NOTE: cut by characters, never by textwrap, which splits at a space or a hyphen and drops a space, a tab or a line
    # break; a row counts each group as it is written, escapes included (#370, #489, #494, #496).
    rows: list[list[str]] = [[]]
    size = 0
    for index in range(0, len(digits), 2):
        group = _written(_escaped(digits[index:index + 2]))
        if rows[-1] and size + len(group) > 32:
            rows.append([])
            size = 0
        rows[-1].append(group)
        size += len(group)
    return rows


def _continues(text: str, index: int, start: int = 0) -> bool:
    """Whether a cut before ``text[index]`` would split what Tree keeps together.

    Args:
        text: escaped text holding the word being cut
        index: position of a character of the word after its first
        start: position of the word's first character

    Returns:
        If the character is inside an escape, or continues the character or
        escape before it: a combining mark, the variation selectors among them,
        an emoji modifier, or the second regional indicator of a pair. A rule of
        thumb over :mod:`unicodedata`, not UAX #29 (:issue:`355`, :issue:`370`).

    """
    # NOTE: an escape holds at most 10 characters, so one holding text[index] starts among the 9 before it (#370).
    escape = text.rfind(_MARK, max(index - 9, start), index)
    if escape >= 0 and index < escape + _LENGTHS[text[escape + 1]]:
        return True
    char = text[index]
    if unicodedata.category(char) in ('Mn', 'Mc', 'Me') or '\U0001F3FB' <= char <= '\U0001F3FF':
        return True
    if not '\U0001F1E6' <= char <= '\U0001F1FF':
        return False
    first = index
    while first > start and '\U0001F1E6' <= text[first - 1] <= '\U0001F1FF':
        first -= 1
    return (index - first) % 2 == 1


class _Rest(str):
    """What is left of a word longer than a row once a row is cut from it, held without a copy.

    :mod:`textwrap` reads only the length of a chunk it has not put on a row,
    and whether the chunk is whitespace, so the text of one is the first
    character left and :func:`len` gives the number left; ``_Wrapper`` cuts
    each row from the word itself, so a word is cut in time linear in its
    length (:issue:`370`).

    """

    chunk: str
    start: int

    def __new__(cls, chunk: str, start: int) -> Self:
        rest = super().__new__(cls, chunk[start])
        rest.chunk, rest.start = chunk, start
        return rest

    def __len__(self) -> int:
        return len(self.chunk) - self.start


class _Wrapper(textwrap.TextWrapper):
    """A :class:`textwrap.TextWrapper` that can end a row at ``_BREAKS`` too, and cuts a word longer than a row.

    The cut moves back to keep an escape whole, and together a character or an
    escape with the combining marks and emoji modifiers after it and a
    regional-indicator pair, and one of these longer than a row stays whole on
    one. It is a rule of thumb over :mod:`unicodedata`, not UAX #29
    (:issue:`355`, :issue:`370`).

    """

    def _split(self, text: str) -> list[str]:
        chunks = super()._split(text)
        if _MARK not in text:
            return chunks
        return [piece for chunk in chunks for piece in _BREAKS.split(chunk) if piece]

    def _handle_long_word(self, reversed_chunks: list[str], cur_line: list[str], cur_len: int, width: int) -> None:
        chunk, space = reversed_chunks[-1], width - cur_len
        if space < 1:
            super()._handle_long_word(reversed_chunks, cur_line, cur_len, width)
            return
        # NOTE: the cut starts where textwrap's does, after the last hyphen that fits if a character but a hyphen is
        # before it, else where the row ends; what is left is a _Rest while it is longer than a row (#355, #370).
        text, start = (chunk.chunk, chunk.start) if isinstance(chunk, _Rest) else (chunk, 0)
        end = start + space
        hyphen = text.rfind('-', start, end)
        if hyphen > start and any(char != '-' for char in text[start:hyphen]):
            end = hyphen + 1
        cut = end
        while cut > start and _continues(text, cut, start):
            cut -= 1
        if cut == start and not cur_len:
            cut = end
            while cut < len(text) and _continues(text, cut, start):
                cut += 1
        if cut > start:
            cur_line.append(text[start:cut])
        rest = len(text) - cut
        if rest > width:
            reversed_chunks[-1] = _Rest(text, cut)
        elif rest:
            reversed_chunks[-1] = text[cut:]
        else:
            del reversed_chunks[-1]


def _write_rows(dumper: Tree, value: str, file: TextIO) -> None:
    """Write ``value`` on rows of its own, as Tree's string writer writes a string there.

    Args:
        dumper: dumper writing ``value``
        value: a non-empty :obj:`str` of the characters to write
        file: text stream the block goes to

    """
    # pylint: disable=protected-access
    # NOTE: a line's leading spaces are dropped only where they would fill a row alone (#343); its rows drop the
    # spaces they end in, never an escape, and a line of spaces alone is an empty row (#141, #346, #370).
    rows: list[str] = []
    wrapper = _Wrapper(dumper._width, expand_tabs=False, replace_whitespace=False)
    for line in value.split('\n'):
        texts = (row.rstrip(' ') for row in wrapper.wrap(_escaped(line.rstrip(' '))))
        rows.extend([text for text in texts if text] or [''])

    # NOTE: rows are cut from the escaped text, as check_newline counts it, never inside an escape, and hold
    # _MARK for each escape's backslash until written (#251, #354, #370).
    labs = ''
    prefix = '  |--> '
    for text in rows:
        row = ''.join(dumper._bctx) + prefix
        labs += '\n' + (row + _written(text) if text else row.rstrip())
        prefix = '       '
    file.write(labs)


class Tree(Dumper):
    """Dump a tree-view text (TXT) format file.

    Tree writes for reading, where the other formats write data to parse back.
    Each character :meth:`str.isprintable` rejects is escaped, in a key, a block
    name and a value, but a line feed starts a row in a value the string or date
    writer writes; the number writer escapes it as ``\\n``, as the bytes writer
    does, and keeps the value on one row (:issue:`354`, :issue:`362`,
    :issue:`370`, :issue:`538`). A string whose escaped text passes the dumper's
    ``width`` goes on rows of that width (:issue:`343`, :issue:`346`,
    :issue:`354`, :issue:`355`, :issue:`370`):

    * A row's width counts the characters written, escapes included.
    * Each row drops the spaces it ends in, and keeps an escape it ends in,
      such as a tab's ``\\t``. A string on its key's row is written whole, as
      is one in a list that is not on rows of its own.
    * A line's leading spaces are dropped only where they would fill a row
      alone.
    * A row can end after a hyphen in a word, where :mod:`textwrap` breaks it,
      so a word longer than a row can be cut short of ``width``, on either side
      of a run of two or more hyphens that textwrap takes for a dash between
      words, and after the escape of a tab, vertical tab, form feed or carriage
      return, which stays on the row. Any other escape, such as U+00A0's, is
      part of its word.
    * A word longer than a row is cut outside its escapes, where it keeps
      together a character or an escape with the combining marks, variation
      selectors among them, and emoji modifiers after it, and a
      regional-indicator pair, and one of these longer than a row stays whole
      on one; an emoji sequence's zero-width joiners and tag characters are
      escapes, so it can be cut at one. This is a rule of thumb over
      :mod:`unicodedata`, not UAX #29, so the cut can split Hangul conjoining
      jamo, an Indic conjunct or a prepend character.

    So Tree writes some values alike (:issue:`356`):

    * :obj:`None`, an empty :obj:`str` or :obj:`bytes`, whatever its truth, a
      false :obj:`list` or :obj:`dict`, such as an empty one or a non-empty one
      whose ``__bool__`` returns ``False``, a date or a time whose
      ``isoformat()``, or the ``str()`` of one that is no :obj:`str`, is
      empty, and a value of a type a subclass registers to the none writer, to
      the string or number writer if its text is empty, to the date writer if
      its ``isoformat()``, or the ``str()`` of one that is no :obj:`str`, is,
      to the bytes writer if it has no hex digits, or to the array or branch
      writer if it is false, as ``NIL``;
    * an empty :obj:`list` and an empty :obj:`dict` that are true, such as one
      whose ``__bool__`` returns ``True``, and a true value of a type a
      subclass registers to the array or branch writer that holds no item, as
      its key's row alone, such a :obj:`dict` as a block as its name's row
      alone, and in a list as a ``|--> --`` row alone, as the string ``'--'``
      is at a ``width`` of 2 or more, so the key ``'a -> 1'`` over one is
      written as ``{'a': 1}`` is, and a block named ``'x -> NIL'`` holding one
      as an empty block named ``'x'`` is;
    * an :obj:`int`, a :obj:`float` or a :obj:`complex`, or any other value
      Tree writes on one row, such as ``True``, :obj:`bytes` of up to 16 or a
      date whose ``isoformat()``, or the ``str()`` of one that is no
      :obj:`str`, holds no line feed, and a string of its text, while the text
      fits the ``width``: past it the string wraps and the value stays whole;
    * two values Tree writes on one row whose text is the same, at any
      ``width``, since each stays whole, as the :obj:`int` ``64`` and the
      :obj:`bytes` ``b'\\x64'``;
    * a true value of a type a subclass registers to the array or branch
      writer that holds items, and a :obj:`list` or :obj:`dict` of them, or a
      value of a type it registers to the bytes or string writer, and
      :obj:`bytes` of the same hex digits or a :obj:`str` of its text, at any
      ``width``, as a :class:`collections.UserList` registered to the array
      writer and a :obj:`list` of its items;
    * a value Tree writes by its :func:`repr`, such as a
      :class:`decimal.Decimal`, a :class:`fractions.Fraction`, a
      :class:`datetime.timedelta` or a :class:`uuid.UUID`, or a date, a time
      or a value of a type a subclass registers to the date writer whose
      ``isoformat()``, or the ``str()`` of one that is no :obj:`str`, holds a
      line feed, and a string of its text, at any ``width``, since Tree writes
      the value as that string;
    * :obj:`bytes` of more than 16, which keep 16 to a row whatever the
      ``width``, and a string of their text, at a ``width`` of 47 to 49,
      where the string wraps 16 to a row too;
    * a key and a string key of its text, or a block name and a string name
      of its text, at any ``width``, since neither wraps, as the keys ``1``
      and ``'1'``;
    * on Python 3.15 and later, a :class:`frozendict` and a :obj:`dict` of the
      same items and truth, at any ``width``, since Tree writes the one as the
      other, so every other case naming a :obj:`dict` holds for a
      :class:`frozendict` too;
    * a value written as a record and a :obj:`dict` holding the record's
      fields, as ``(1, 2)`` and ``{'type': 'tuple', 'value': [1, 2]}``;
    * a key and a value holding ``' -> '``, as ``{'a -> b': 'c'}`` and
      ``{'a': 'b -> c'}``, or a key ending in ``' ->'`` and a value starting
      with ``'-> '``, as ``{'a ->': 'b'}`` and ``{'a': '-> b'}``;
    * a string on rows of its own whose lines spell another value's rows,
      and that value, as ``{'k': '--\\n |-- b -> c'}`` and
      ``{'k': [{'b': 'c'}]}``;
    * a string on rows of its own holding an empty line or a line of spaces,
      which Tree writes as a blank row where no branch runs on past it, as it
      does between blocks, and the same string ending before that line
      followed by an empty block whose row, its name led by the spaces the
      string's rows are indented by, spells the line after it, while that
      line fits the ``width``, as a block ``{'k': 'a\\nb\\n\\nc -> NIL'}``,
      and a block ``{'k': 'a\\nb'}`` followed by an empty one named
      ``' ' * 13 + 'c'``;
    * an escape and its text, as the keys ``'a\\nb'`` and ``'a\\\\nb'``, since
      Tree does not escape a backslash;
    * a string and the same with a default-ignorable character
      :meth:`str.isprintable` accepts, such as U+3164 HANGUL FILLER or a
      variation selector, which Tree writes as it is and a viewer can show as
      nothing, as the keys ``'admin'`` and ``'admin\\u3164'``;
    * a line feed, a space where the text wraps, a hyphen or an escape it wraps
      after, a run of hyphens it wraps before and a cut in a long word, each of
      which ends a row, as ``'ab\\ncd'``, ``'ab cd'`` and ``'abcd'`` at a
      ``width`` of 2, ``'ab-\\ncde'`` and ``'ab-cde'``, ``'abc\\n--d'`` and
      ``'abc--d'``, or ``'ab\\t\\ncd'`` and ``'ab\\tcd'`` at a ``width`` of 4;
    * strings on rows of their own that differ only in the spaces a row
      drops, as ``'a \\nb'`` and ``'a\\nb'``, or ``'a\\n \\nb'`` and
      ``'a\\n\\nb'``;
    * a key, a block name or a string on its key's row or in a list, and the
      same with trailing spaces where they end its row, which a viewer can
      show as nothing, as ``{'k': 'admin '}`` and ``{'k': 'admin'}``, or the
      keys ``' '`` and ``''`` over a branch;
    * a string on rows of its own that comes to one row, such as one whose
      trailing spaces take it past ``width``, and a list holding that row, as
      ``'ab '`` and ``['ab']`` at a ``width`` of 2.

    .. code:: python

        >>> dumper = Tree(filename)
        >>> dumper(content_dict_1, name=contentname_1)
        >>> dumper(content_dict_2, name=contentname_2)
        ............


    .. note::

        Terminology:

        .. code::

            value   ::=  branch | array | string | bytes | number | bool | NIL
            string
              |-- string
              |     |-- string -> value
              |     |-- string
              |     |     |-- string -> value
              |     |     |-- string -> value
              |     |-- string -> value
              |     |-- string
              |           |-- string -> value
              |           |-- string -> value
              |-- string
              |     |--> value
              |     |--> value
              |     |--> value
              |-- string -> True
              |-- string -> False
              |-- string -> NIL
              |-- string -> value
              |-- string -> value

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.5.1

       Raises :exc:`AttributeError` on a :obj:`dict` value that is a
       :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo`, a :class:`datetime.datetime` included, where
       it wrote one.

    .. versionchanged:: 0.6.0

       Writes :obj:`bytearray` and :obj:`memoryview` as bytes, :obj:`range`,
       :obj:`set` and :obj:`frozenset` as arrays, and :obj:`complex` as a
       number.

       Writes a :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo` value in a :obj:`dict`, where it raised
       :exc:`AttributeError`.

       Writes each item of a list by its own type, where it wrote each by its
       ``str()`` and a falsy one, such as ``0``, as ``NIL NULL``, and an empty
       value as ``NIL`` alone, where an empty :obj:`str` was written
       ``NIL NULL``.

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a :func:`namedtuple <collections.namedtuple>`, by its ``str()``,
       such as ``-> Counter({'a': 1})`` or ``-> P(x=1, y=2)``. As a value in a
       :obj:`dict`, such a subclass of :obj:`dict`, :obj:`list`, :obj:`tuple`,
       :obj:`str`, :obj:`bytes`, :obj:`int` or :obj:`float` was written with
       that type's writer.

       Writes a value of a type it has no writer for, such as a
       :class:`decimal.Decimal`, by its :func:`repr`, ``-> Decimal('1.5')``,
       where it wrote its ``str()``, ``-> 1.5``.

    .. versionchanged:: 0.6.3

       Starts a :obj:`list` value holding a :obj:`dict` or more than one item,
       and a :obj:`tuple` value holding one :obj:`dict`, on a line of its own,
       as it did a :obj:`tuple` value of more than one item; each began on its
       key's row, after ``->``.

       Prints each value it writes on its key's row to standard output, with
       the key, and raises :exc:`IndexError` on an empty :obj:`list` or
       :obj:`tuple` value, which it wrote as ``NIL``.

    .. versionchanged:: 0.6.4

       Writes no ``NIL`` for an empty :obj:`dict`, wherever it sits: nothing
       after the key of one as a value, or the block name of one as the whole
       value, where it wrote ``NIL``, though 0.8.0 writes ``-> NIL`` after
       either; nothing after the ``|-->`` of one in a list, where it wrote
       ``|--> NIL``, or the ``->`` of a ``[[{}]]`` value, where it wrote
       ``-> NIL``; and an empty row for one alone in a list, where it wrote a
       bare ``NIL`` row.

       No longer prints to standard output, and writes an empty :obj:`list`
       or :obj:`tuple` value as ``NIL`` again, where it raised
       :exc:`IndexError`.

    .. versionchanged:: 0.6.5

       Raises :exc:`NameError` when constructed.

    .. versionchanged:: 0.6.5.post1

       Can be constructed, where it raised :exc:`NameError`, and with
       ``quiet`` leaves out the blank line before each block's name as well
       as the header line.

    .. versionchanged:: 0.7.0.post2

       Writes every value by its :func:`repr` on its key's row, a :obj:`str`,
       a :obj:`dict`, a :obj:`list` or a number included, such as ``-> 'abc'``
       or ``-> [1, 2]``; it did so only for a value of a type it has no writer
       for.

    .. versionchanged:: 0.7.1

       Writes each value by its type again, and one of a type it has no writer
       for by its ``str()``, ``-> 1.5`` for ``Decimal('1.5')``, where 0.7.0
       wrote its :func:`repr`.

    .. versionchanged:: 0.8.0

       Writes :obj:`bytearray`, :obj:`memoryview`, :obj:`tuple`, :obj:`set` and
       :obj:`frozenset` as :meth:`~dictdumper.dumper.Dumper.make_object`
       objects, dates and times by their ``isoformat()``, a NaN or infinite
       :obj:`float` as ``NaN``, ``Infinity`` or ``-Infinity``, and no header
       line or blank line before its first block; a :obj:`range` raises
       :exc:`~dictdumper.utilities.exceptions.DumperError`, a :obj:`complex`
       raises :exc:`TypeError`, and an :obj:`int` too large for a
       :obj:`float` raises :exc:`OverflowError`.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a value
       of a type it has no writer for, such as a :class:`decimal.Decimal`,
       where it was written by its ``str()``.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a
       subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`,
       where it was written by its ``str()``; one of :obj:`bytearray`,
       :obj:`tuple`, :obj:`set` or :obj:`frozenset` is written as that type
       is.

       Writes an empty :obj:`dict` value as ``-> NIL``, where nothing followed
       its key, and a :obj:`list` value of one item on rows below its key, as
       a longer one, where it was written as its item. Opens a :obj:`dict` in
       a list with ``|--> --`` and a :obj:`list` in a list with ``|-``,
       drawing either on the rows below, indented under any item but the
       list's last; the first row of each followed the ``|-->``, the rest
       were level with the list's items, and a blank line followed the
       :obj:`dict`.

       Writes a string longer than 40 characters on rows of its own 40
       characters wide, and opens one in a list with ``|--> --``; it was
       written whole after its key's ``->`` or the ``|-->``. Writes a string
       of 3 to 40 characters in a list as ``|--> ---> abc``, where it was
       ``|--> abc``.

       Ends in a space the row of a key whose value is drawn below it, where
       it ended at the key, and writes two spaces before the ``->`` of an
       empty value but :obj:`None`, as ``|-- b  -> NIL``. In a list it writes
       an empty :obj:`str`, :obj:`bytes` or :obj:`list` as ``|- -> NIL``,
       where it was ``|--> NIL``, and an empty :obj:`dict` as
       ``|--> -- -> NIL``, where nothing followed the ``|-->``.

    .. versionremoved:: 0.8.0

       ``quiet``, which 0.6.5 added to leave out the header line.

    .. versionchanged:: 0.8.1

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a member of an enum mixing in :obj:`str`, with that type's writer;
       it raised :exc:`~dictdumper.utilities.exceptions.DumperError`, save one
       of :obj:`bytearray`, :obj:`tuple`, :obj:`set` or :obj:`frozenset`,
       already written as that type is.

    .. versionchanged:: 0.8.2

       Writes a string of 3 to 40 characters in a list as ``|--> abc``, where
       it was ``|--> ---> abc``.

    .. versionchanged:: 1.0.0

       Writes a block name that is not a :obj:`str`, as JSON and PLIST do, an
       omitted one as ``None``; it raised :exc:`TypeError` (:issue:`139`).

       Writes a :obj:`complex`, spelling a NaN or infinite part ``NaN`` or
       ``Infinity`` as for a :obj:`float`, such as ``(NaN+1j)``; it raised
       :exc:`TypeError`. Writes an :obj:`int` too large for a :obj:`float` by
       its digits; it raised :exc:`OverflowError` (:issue:`140`).

       Writes a string holding a newline on rows of its own, each line
       wrapping on its own and a line of spaces alone as an empty row. A row
       drops the spaces it ends in, and a line's leading spaces are dropped
       only where they would fill a row alone. It wrote a short string's
       newline raw, putting the next line at column 0. A long string's
       newlines and tabs became spaces, a whitespace-only line in it was
       dropped, and one of whitespace alone raised :exc:`IndexError`, but
       :mod:`textwrap` could keep whitespace it does not split at, such as
       U+00A0, and leave whitespace at a row's end beside it or, on Python 3.11
       and 3.12, before a word longer than a row (:issue:`141`, :issue:`346`).

       Writes a value of :obj:`range`, :class:`decimal.Decimal` or another
       type :attr:`Dumper.__type__ <dictdumper.dumper.Dumper.__type__>` holds
       a record for, save :class:`datetime.time` and :obj:`complex`, by its
       :func:`repr`, as a string, and one whose record holds items or
       attributes, such as a :class:`collections.deque` or a
       :class:`types.SimpleNamespace`, as a branch of its record. Such a value
       raised :exc:`~dictdumper.utilities.exceptions.DumperError`, save a
       :obj:`tuple`, :obj:`set` or :obj:`frozenset`, already a branch of its
       record. A key of one of these types is spelt by its ``str()``, but an
       enum member mixing in one with a ``__str__`` of its own, such as
       :class:`datetime.timedelta`, by that ``__str__``. Such a key was
       written as ``format(value, '')`` gives it, which is its ``str()``
       unless its type's ``__format__`` gives other text (:issue:`151`,
       :issue:`519`).

       Writes the space before ``->`` only for a value on its key's row: an
       empty value's row is ``|-- b -> NIL``, and a key whose value is drawn
       below it ends at the key, an empty key's row at ``|--``. It was written
       ``|-- b  -> NIL``, and such a key was followed by a space, making an
       empty key's row ``|--`` and two spaces (:issue:`163`, :issue:`369`).

       Writes an empty :obj:`str` or :obj:`bytes`, a false :obj:`dict` or
       :obj:`list`, as an empty one is, and a false value of a type a subclass
       registers to the array or branch writer, in a list as ``|--> NIL``, as
       ``None``, and opens a true list in a list with ``|--> --``, as a
       branch. The :obj:`dict` was written ``|--> -- -> NIL``, the others
       ``|- -> NIL``, and the list opened with ``|-`` (:issue:`164`,
       :issue:`507`).

       Indents a value written on lines of its own, such as a branch, under a
       list's last item, as under any other item; it was drawn level with the
       list's items (:issue:`173`).

       Writes a subclass of :obj:`str`, :obj:`int`, :obj:`float` or
       :obj:`complex` other than :obj:`bool`, such as a member of an enum
       mixing one in, as its base type, as a value, a key at any depth and a
       block name: a :obj:`str` by its characters, a number by its type's
       :func:`repr`. A key, a :obj:`str` value of up to 40 characters and an
       :obj:`int` or :obj:`float` value were written as ``format(value, '')``
       gives them, which is their own ``str()`` unless their type's
       ``__format__`` gives other text, and a NaN or infinite :obj:`float`
       value by its own ``str()``, ``nan`` and ``inf`` spelt ``NaN`` and
       ``Infinity``: ``S.X`` for a member ``X`` of an enum ``S``, but the
       value of an :class:`~enum.IntEnum`, :class:`~enum.IntFlag` or
       :class:`~enum.StrEnum` member (:issue:`242`). A longer :obj:`str` value
       and a :obj:`str` block name were written by their characters, and a
       :obj:`complex` value and a number block name raised :exc:`TypeError`
       (:issue:`139`, :issue:`140`). A :obj:`bool` value, key or block name is
       spelt ``True`` or ``False``.

       Writes a surrogate, which UTF-8 cannot encode, as its ``\\uXXXX`` escape
       in a value, a key at any depth and a block name; it raised
       :exc:`UnicodeEncodeError` (:issue:`251`).

       Writes a key or a block name that is a member of an enum mixing in
       another type with a ``__str__`` of its own, such as :obj:`bytes`, a date
       or a :class:`decimal.Decimal`, as that ``__str__`` gives it: ``0:00:01``
       for a :class:`datetime.timedelta` one. As a key it was written as
       ``format(value, '')`` gives it, ``D.X`` for a member ``X`` of an enum
       ``D``, and as a block name it raised :exc:`TypeError` (:issue:`139`,
       :issue:`256`).

       Writes a key of any other type, such as a date, a :obj:`bytes` or a
       class of its own, by its ``str()``. It was written as
       ``format(value, '')`` gives it, which is that ``str()`` unless its
       type's ``__format__`` gives other text (:issue:`519`, :issue:`525`).

       Escapes, in a value, a key at any depth and a block name, each character
       :meth:`str.isprintable` rejects but a line feed in a value the string
       or date writer writes: ``\\b``, ``\\t``, ``\\n``, ``\\f`` and ``\\r``
       as :data:`~dictdumper.utilities.escape.ESCAPE_DCT` spells them, another
       in the BMP as ``\\uXXXX``, such as ``\\u001b`` or ``\\u202e``, and one
       past it as ``\\UXXXXXXXX``, though a backslash is not escaped. The
       number writer escapes a line feed as ``\\n``, as the bytes writer does,
       and keeps the value on one row. A string goes on rows of its own once
       its escaped text passes the width, and its rows are cut from that text,
       never inside an escape; a row can end after the escape of a tab,
       vertical tab, form feed or carriage return, and keeps an escape it ends
       in. It wrote them raw, so a line break in a key or a block name broke
       the tree, a line feed in a value the number writer wrote put the rest
       of its text at column 0, an escape sequence acted on the terminal
       showing the file, a bidi control could reorder the rest of its row in a
       viewer applying the Unicode bidirectional algorithm, and a character
       such as U+200B or U+00A0 could pass for nothing or a space; a carriage
       return, vertical tab or form feed in a string past 40 characters became
       a space (:issue:`354`, :issue:`362`, :issue:`370`, :issue:`538`).

       Cuts a word longer than a row where it keeps together a character with
       the combining marks and emoji modifiers after it and a
       regional-indicator pair, by a rule of thumb over :mod:`unicodedata`, so
       a row can hold fewer characters than the width, and one of these longer
       than a row stays whole on one. It cut after 40 characters, so a
       combining mark could start a row and a flag be split across two
       (:issue:`355`).

       Writes the ``isoformat()`` of a date or a time, or of a value of a type
       a subclass registers to the date writer, as it writes a string of that
       text, escaped, with a line feed starting a row and an empty text as
       ``NIL``, though no ``width`` puts it on rows of its own. It was written
       raw, so an ``isoformat()`` holding a line break or an escape sequence
       broke the tree or acted on the terminal showing the file, and an empty
       one was written as ``->`` and a space, and as ``|-->`` and a space in a
       list (:issue:`444`).

       Writes a :obj:`str` subclass by its characters, whatever methods it
       overrides, as a value and as the text the ``isoformat()`` of a date, a
       time or a value of a type a subclass registers to the date writer
       returns. A value was measured by its own truth and ``len()``, so the
       subclass's ``__bool__`` or ``__len__`` could make it ``NIL``, its
       ``__len__`` could put it on rows of its own, and a long one was cut
       into rows through its own methods; the text of an ``isoformat()`` was
       written as ``format(value, '')`` gives it, its own ``str()`` unless its
       ``__format__`` gives other text (:issue:`474`, :issue:`477`).

       Writes a :obj:`bytes` or :obj:`bytearray` subclass value by its bytes,
       whatever methods it overrides. A :obj:`bytes` one was written through
       its own ``hex()``, ``__len__`` and ``__bool__``, so an override could
       change its digits, make it ``NIL`` or decide whether it went on rows of
       its own, and a :obj:`bytearray` one's record through its own
       ``__bytes__``, ``decode()`` and, on CPython 3.12 and later,
       ``__buffer__`` (:issue:`478`).

       Writes a value of a type a subclass registers to the string writer as it
       writes a :obj:`str` of its text. Such a value was measured by its truth
       and its ``len()``: a false one was ``NIL``, a type with no ``len()``,
       such as :class:`~decimal.Decimal`, raised :exc:`TypeError`, and one with
       a ``__len__`` went whole on its key's row up to a ``len()`` of 40, as
       ``format(value, '')`` gives it, and past it was cut into rows from what
       its ``expandtabs()`` returned, raising :exc:`AttributeError` where it
       had none, :exc:`IndexError` where that text was empty or whitespace
       alone, and :exc:`TypeError` for a :class:`collections.UserString`, whose
       ``expandtabs()`` returns no :obj:`str` (:issue:`479`, :issue:`523`,
       :issue:`528`). A list opens such a value that goes on rows of its own
       with ``|--> --``, where it went whole after ``|-->`` up to a ``len()``
       of 40 and after a bare ``|-`` row past it (:issue:`532`).

       Writes a value of a type a subclass registers to the number writer
       that :func:`math.isnan` refuses by its text, such as ``-> {'a': 1}``
       for a :obj:`dict` or ``-> sNaN`` for ``Decimal('sNaN')``, as it writes
       one :func:`math.isnan` takes, a NaN or infinite one respelt as a
       :obj:`float` is. The number writer raised what :func:`math.isnan`
       raised on such a value, :exc:`TypeError` for the :obj:`dict` and
       :exc:`ValueError` for ``Decimal('sNaN')``, and wrote a finite one
       :func:`math.isnan` takes as ``format(value, '')`` gives it
       (:issue:`507`, :issue:`523`). Writes one whose text is empty as
       ``NIL``, as it writes an empty :obj:`str`, whether :func:`math.isnan`
       takes it or not; one :func:`math.isnan` takes whose ``str()`` was
       empty was written as ``->`` and a space, and as ``|-->`` and a space
       in a list, if it was NaN or infinite or its ``format(value, '')`` was
       empty too (:issue:`537`).

       Writes a value of a type a subclass registers to the bytes writer, other
       than a :obj:`bytes`, :obj:`bytearray` or :obj:`memoryview`, as a
       :obj:`bytes` of the same hex digits, taken from its ``hex()`` by their
       characters, else from its buffer: ``NIL`` where there are none, whatever
       the value's truth, and opened with ``|--> --`` in a list past 32. One
       with neither a ``hex()`` nor a buffer, or whose ``hex()`` returns no
       :obj:`str`, raises :exc:`TypeError`, whatever its truth. A false one
       was ``NIL``; a true one with an empty ``hex()``, or with no ``hex()``
       and an empty buffer, such as ``pickle.PickleBuffer(b'')``, was written
       as ``->`` and a space on its key's row and as ``|-->`` and a space in a
       list; a ``hex()`` returning a :obj:`str` subclass or an object that is
       no :obj:`str` was measured by its own ``len()`` and cut from what its
       own ``expandtabs()`` returned; and one past 32 digits was opened in a
       list with a bare ``|-`` row (:issue:`482`, :issue:`484`,
       :issue:`532`). Where ``hex()`` returned a :obj:`list`, or another
       object with a ``len()`` and no ``expandtabs()``, it raised
       :exc:`AttributeError` (:issue:`533`).

       Escapes each character :meth:`str.isprintable` rejects in the
       ``hex()`` of a value of a type a subclass registers to the bytes
       writer, spelt as in a string, within the groups of two characters it is
       cut into, so ``'de\\x1b[31mad\\x07'`` is written
       ``de \\u001b[ 31 ma d\\u0007``. A line feed is escaped there too, as
       ``\\n`` within its group, rather than starting a row as in a string.
       The escapes count against the 32 past which the value goes on rows of
       its own and that a row holds. Each such character was written raw, so
       an escape sequence acted on the terminal showing the file, a tab, line
       feed, carriage return, vertical tab or form feed ended a group and was
       dropped, and a surrogate raised :exc:`UnicodeEncodeError`
       (:issue:`489`).

       Writes a value of a type a subclass registers to the bytes writer with
       no ``hex()`` by the bytes of a :obj:`memoryview` of it, so a buffer
       that is not contiguous is written too. A :class:`pickle.PickleBuffer`
       of a strided :obj:`memoryview`, and on CPython 3.12 and later a value
       whose ``__buffer__`` returns one, each raised :exc:`BufferError`
       (:issue:`493`).

       Keeps each space in the ``hex()`` of a value of a type a subclass
       registers to the bytes writer as a character of the group of two it
       falls in, so ``'ab cd'`` is written ``ab  c d``. On rows of its own,
       each row drops the spaces it ends in, and the value drops the rows of
       spaces alone it ends in, keeping one empty row if it holds only spaces.
       A space ended a group and was dropped, as was a run of them, leading
       ones too, so a value of up to 32 spaces was written as an empty
       ``hex()`` was, as ``->`` and a space, and one of 33 or more raised
       :exc:`IndexError` (:issue:`494`).

       Cuts the ``hex()`` of a value of a type a subclass registers to the
       bytes writer into groups of two characters, a hyphen as any other, so
       ``'ab-cd'`` is written ``ab -c d``, and a row of its own holds whole
       groups up to 32 characters. :mod:`textwrap` cut it, which breaks a word
       at a hyphen, so ``'ab-cd'`` was written ``ab - cd``, ``'a--bc'`` as
       ``a -- bc``, and a row could hold a hyphen alone or end early after one
       (:issue:`496`).

       Lays out a value of a type a subclass registers by the writer it names,
       as that writer reads it. One the array or branch writer takes goes
       below its key if it is true, as a non-empty :obj:`list` or :obj:`dict`
       does, its key's row ending at the key, an empty key's at ``|--``, and a
       list opening it with ``|--> --``, as does one the date writer takes
       whose ``isoformat()``, or the ``str()`` of one that is no :obj:`str`,
       holds a line feed; one the bool, number or none writer takes stays on
       one row, as ``|--> True`` in a list. The array or branch writer's value
       ended its key's row in a space, an empty key's in two, and opened in a
       list with a bare ``|-`` row; the date writer's was written raw on its
       key's row and after ``|-->`` in a list; and a list opened with
       ``|--> --`` any :obj:`dict`, :obj:`str` past 40 characters or
       :obj:`bytes` past 32 hex digits, whatever writer took it, so text a
       writer wrote on one row followed a ``--->``, as ``|--> ---> True`` or
       ``|--> ---> 2020-01-01`` (:issue:`501`, :issue:`509`, :issue:`518`,
       :issue:`532`).

       Writes an ``isoformat()`` that is no :obj:`str` by its ``str()``. It
       was written as ``format(value, '')`` gives it, which is that ``str()``
       unless its type's ``__format__`` gives other text (:issue:`518`).

       Raises :exc:`AttributeError` where a value of a type a subclass
       registers to the date writer has no ``isoformat()``; it raised
       :exc:`NotImplementedError` (:issue:`533`).

    .. versionchanged:: 1.1.0

       Writes a :class:`frozendict` in a block as a :obj:`dict`, and a
       :class:`sentinel` by its :func:`repr`, as a string, on Python 3.15 and
       later, where the types are built in; each raised
       :exc:`~dictdumper.utilities.exceptions.DumperError` (:issue:`584`).

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['txt']:
        """File format of current dumper."""
        return 'txt'

    ##########################################################################
    # Type registry.
    ##########################################################################

    #: Entries this class registers, by type.
    #:
    #: .. versionadded:: 0.6.0
    #:
    #:    A tuple of the types it writes.
    #:
    #: .. versionchanged:: 0.8.0
    #:
    #:    Maps each type to the code of its writer.
    #:
    #: .. versionchanged:: 0.8.1
    #:
    #:    A tuple of ``(type, code)`` pairs; a value takes the first whose type it
    #:    is an instance of.
    #:
    #: .. versionchanged:: 1.0.0
    #:
    #:    Maps each type to an encoder or the name of a writer, holding only those
    #:    this class registers, and a value takes the entry of the first type in
    #:    its MRO (:issue:`165`).
    #:
    #:    A subclass's entry for :obj:`bytearray`, :obj:`memoryview`,
    #:    :obj:`tuple`, :obj:`set` or :obj:`frozenset` takes effect, where such a
    #:    value was made a record before any entry was read (:issue:`495`).
    #:
    #: .. versionchanged:: 1.1.0
    #:
    #:    Holds :class:`frozendict`, written as a :obj:`dict`, and
    #:    :class:`sentinel`, by its :func:`repr`, on Python 3.15 and later, where
    #:    the types are built in (:issue:`584`).
    __type__ = {
        # string
        str: '_append_string',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # branch
        dict: '_append_branch',
        **dict.fromkeys(_FROZENDICT, '_append_branch'),

        # none
        NoneType: '_append_none',

        # date
        datetime.date: '_append_date',
        datetime.time: '_append_date',

        # number
        int: '_append_number',
        float: '_append_number',
        complex: '_append_number',

        # bytes
        bytes: '_append_bytes',

        # array
        list: '_append_array',

        # records
        bytearray: encode_buffer,
        memoryview: encode_buffer,

        # repr, written as a string
        range: repr,
        slice: repr,
        datetime.timedelta: repr,
        datetime.timezone: repr,
        **dict.fromkeys(ZONEINFO, repr),
        enum.Enum: repr,
        EllipsisType: repr,
        NotImplementedType: repr,
        **dict.fromkeys(_SENTINEL, repr),
        decimal.Decimal: repr,
        fractions.Fraction: repr,
        uuid.UUID: repr,
        pathlib.PurePath: repr,
        ipaddress.IPv4Address: repr,
        ipaddress.IPv6Address: repr,
        ipaddress.IPv4Network: repr,
        ipaddress.IPv6Network: repr,
    }

    ##########################################################################
    # Methods.
    ##########################################################################

    @staticmethod
    def check_newline(value: Any, *, width: int = 40) -> bool:
        """Check if newline is needed.

        Args:
            value: value to check if new line is needed; Tree passes the
                :obj:`str` its string writer writes and the :obj:`bytes` its
                bytes writer writes, either one only if it is not empty, and
                the value :meth:`~dictdumper.dumper.Dumper.encode` returns for
                a writer it does not ship
            width: characters a string's row holds, escapes included, which a
                dumper passes as its own ``width``

        Returns:
            If ``value`` is written on lines of its own.

        Notes:
            Newline is needed if

            1. ``value`` is a :obj:`dict`, a :class:`frozendict` or a
               :obj:`list` that is true, as a non-empty one is
            2. ``value`` is string (:obj:`str`) and its escaped text, as Tree
               writes it, is longer than ``width`` characters, or it holds a
               newline
            3. ``value`` is bytestring (:obj:`bytes`) and the length of its hex
               representation is greater than 32 characters, whatever the
               ``width``
            4. ``value`` is a :class:`datetime.date` or a :class:`datetime.time`
               whose ``isoformat()``, or the ``str()`` of one that is no
               :obj:`str`, holds a newline, whatever the ``width``

            Tree lays out any other value by the writer its entry names, and a
            block's own value by its branch writer, as that writer reads it
            (:issue:`501`, :issue:`504`, :issue:`515`): one its array or branch
            writer takes goes on lines of its own if it is true, one its date
            writer takes if its ``isoformat()``, or the ``str()`` of one that
            is no :obj:`str`, holds a newline, one its bool, number or none
            writer takes and an empty string or :obj:`bytes`, by its characters
            or bytes, never, and one of another type its bytes writer takes if
            the hex digits that writer writes for it, escaped as it writes
            them, pass 32.

        .. versionadded:: 0.8.0

        .. versionchanged:: 0.8.2

           A string needs a newline past 40 characters, where it did past 2.

        .. versionchanged:: 1.0.0

           A :obj:`dict` or :obj:`list` that is true needs one, where every
           :obj:`dict` needed one and no :obj:`list` did, and a string holding
           a newline needs one (:issue:`141`, :issue:`164`, :issue:`507`).

           Takes ``width``, past which a string needs a newline, where it was
           always 40 characters (:issue:`355`).

           Tree calls it with ``width=``, and only for a string its string
           writer writes or a :obj:`bytes` its bytes writer writes, either one
           only if it is not empty, or a value of a writer it does not ship, so
           an override takes ``width`` and decides whether such a string or
           :obj:`bytes` goes on rows of its own, but not how a list opens a
           :obj:`dict`, a :obj:`list`, an empty string or :obj:`bytes` or a
           value of the date, bool, number or none writer: Tree called
           ``check_newline(value)`` on each item of a list and nowhere else,
           and wrote a string past 40 characters or a :obj:`bytes` past 32 hex
           digits on rows of its own whatever it returned (:issue:`355`,
           :issue:`501`, :issue:`510`, :issue:`515`).

           Counts a string's escaped text, where it counted its characters
           (:issue:`370`).

           A date or a time needs one if its ``isoformat()``, or the ``str()``
           of one that is no :obj:`str`, holds a newline (:issue:`444`,
           :issue:`518`).

           Measures a :obj:`str` subclass by its characters and a :obj:`bytes`
           subclass by its bytes, where it went through their own ``len()`` and
           ``hex()`` (:issue:`474`, :issue:`478`).

        .. versionchanged:: 1.1.0

           A :class:`frozendict` that is true needs one, as a :obj:`dict` does,
           on Python 3.15 and later, where the type is built in (:issue:`584`).

        """
        if isinstance(value, (dict, list, *_FROZENDICT)):
            return bool(value)
        if isinstance(value, str):
            # NOTE: a str subclass is measured by its characters, never by a method it overrides (#474); escaping only
            # lengthens a string, so one past width needs no escaping to tell (#370).
            value = str.__str__(value)
            return len(value) > width or '\n' in value or len(_text(value)) > width
        if isinstance(value, (datetime.date, datetime.time)):
            # NOTE: the width puts only a string on rows of its own, so a date goes there only for a line feed (#444),
            # its isoformat() read as the date writer reads it (#477, #518).
            return '\n' in _iso_of(value)
        if isinstance(value, bytes):
            # NOTE: a bytes subclass is measured by its bytes, never by a method it overrides, such as hex() (#478).
            return len(_hex_of(value)) > 32
        return False

    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: text stream the block goes to, positioned where it starts;
                it supports ``write``, ``seek`` and ``tell``
            name: name of current content block

        .. versionadded:: 1.0.0

        """
        file.seek(self._sptr, os.SEEK_SET)
        if self._nctr > 0:
            file.write('\n')
        file.write(_text(name))
        # NOTE: the branch writer writes a block's own value, so its name's row ends as that writer lays the value out,
        # by its truth (#504).
        if not _on_rows(self, value, self._append_branch):
            file.write(' ')

        self._bctx = []  # blank branch indent context
        self._append_branch(value, file)

        self._nctr += 1
        file.write('\n')

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: Branch number counter.
    _nctr: int = 0
    #: Blank branch (indentation) context record.
    _bctx: list[str] = []

    #: Tree-view head string.
    _hsrt = _HEADER_START
    #: Tree-view tail string.
    _hend = _HEADER_END

    #: Characters a string's row holds, escapes included.
    _width: int

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init__(self, fname: str, *, width: int = 40) -> None:
        """Initialise dumper.

        Args:
            fname: output file name
            width: characters a string's row holds, escapes included, and past
                which a string goes on rows of its own; bytes keep 16 to a row

        Raises:
            TypeError: ``width`` is no :obj:`int`, or is a :obj:`bool`
            ValueError: ``width`` is below 1

        .. versionchanged:: 0.6.5

           Takes ``quiet``, to leave out the header line, but raises
           :exc:`NameError`, so no dumper is constructed.

        .. versionchanged:: 0.6.5.post1

           Constructs the dumper, where it raised :exc:`NameError`, and with
           ``quiet`` leaves out the blank line before each block's name as well
           as the header line.

        .. versionremoved:: 0.8.0

           ``quiet``, which is accepted and ignored, as any other keyword is.

        .. versionchanged:: 1.0.0

           Takes ``width``, where a row held 40 characters (:issue:`355`).

        .. versionremoved:: 1.0.0

           ``**kwargs``, so an unknown keyword, ``quiet`` included, raises
           :exc:`TypeError` (:issue:`136`).

        """
        if isinstance(width, bool) or not isinstance(width, int):
            raise TypeError(f'{type(self).__name__} takes its width as an int, not {width!r}')
        if width < 1:
            raise ValueError(f'{type(self).__name__} takes a width of at least 1, not {width!r}')
        self._width = width
        super().__init__(fname)

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_branch(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write branch contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        if not value:
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, (item, text)) in enumerate(value.items(), start=1):
            file.write('\n' + ''.join(self._bctx))
            key = _text(item)

            with indent(self._bctx, branch=vctr != vlen):
                enc_text, writer = self.encode(text)
                # NOTE: a value of another type the string writer takes goes as a str of its text, and a bytearray or a
                # memoryview the bytes writer takes as a bytes, so that the layout and the writer agree (#479, #481).
                if writer == self._append_string and not isinstance(enc_text, str):
                    enc_text = spell(enc_text)
                elif writer == self._append_bytes and isinstance(enc_text, (bytearray, memoryview)):
                    enc_text = _bytes_of(enc_text)
                # NOTE: a value on rows of its own, as the writer its entry names lays it out (#501), ends its key's row
                # at the key, so an empty key's row ends at '|--' rather than in a space neither holds (#163, #369).
                if _on_rows(self, enc_text, writer):
                    file.write(f'  |-- {key}' if key else '  |--')
                else:
                    file.write(f'  |-- {key} ')

                writer(enc_text, file)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        if not value:
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, item) in enumerate(value, start=1):
            file.write('\n' + ''.join(self._bctx) + '  |-')

            with indent(self._bctx, branch=vctr != vlen):
                enc_text, writer = self.encode(item)
                # NOTE: as in _append_branch (#479, #481, #501).
                if writer == self._append_string and not isinstance(enc_text, str):
                    enc_text = spell(enc_text)
                elif writer == self._append_bytes and isinstance(enc_text, (bytearray, memoryview)):
                    enc_text = _bytes_of(enc_text)
                if _on_rows(self, enc_text, writer):
                    file.write('-> --')

                writer(enc_text, file)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        # NOTE: a str subclass is written by its characters, never through a method it overrides, such as __len__ or
        # split() (#474), and a value of another type as a str of its text (#479).
        text = spell(value)
        if not text:
            self._append_none(None, file)
            return

        # NOTE: laid out by _on_rows on the str it is given, as its key's row is, so that the two agree (#515).
        if not _on_rows(self, value if isinstance(value, str) else text, self._append_string):
            file.write(f'-> {_text(text)}')
            return
        _write_rows(self, text, file)

    def _append_bytes(self, value: Any, file: TextIO) -> None:
        """Call this function to write bytes contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A :obj:`bytes`, :obj:`bytearray` or :obj:`memoryview` is written by
            the hex digits of its bytes, whatever methods a subclass of one
            overrides, and a value of another type a subclass registers here by
            those of its ``hex()`` where it has one, else of the bytes of a
            :obj:`memoryview` of it, contiguous or not: ``NIL`` where there are
            none, and on rows of its own past 32, but a :obj:`bytes` where
            :meth:`check_newline` says so of it, a :obj:`bytearray` or
            :obj:`memoryview` a subclass registers here being asked as a
            :obj:`bytes` of its contents (:issue:`515`). A value with neither a
            ``hex()`` nor a buffer, or whose ``hex()`` returns no :obj:`str`,
            raises :exc:`TypeError`, whatever its truth (:issue:`532`).
            A character :meth:`str.isprintable` rejects in a ``hex()`` is
            escaped within its group of two, spelt as in a string, a line feed
            too, as ``\\n``, rather than starting a row: the value goes on rows
            of its own once its escaped text passes 32, and a row holds up to
            32 characters of that text, in whole groups. A space or a hyphen is
            a character of its group too, written as it is: the value is
            written whole on its key's row. On rows of its own, each row drops
            the spaces it ends in, and the value drops the rows of spaces alone
            it ends in, keeping one empty row if it holds only spaces.
            Python 3.11 reads no ``__buffer__`` a class defines
            (:pep:`688`), so there such a value whose only buffer that is
            raises :exc:`TypeError`, and one whose base has a buffer, such as
            an :class:`array.array` subclass, is read by the base's; 3.12 and
            later read the ``__buffer__``, though PyPy 3.12, like 3.11, reads
            an :class:`array.array` subclass by the array's own buffer.

        """
        # NOTE: written by the digits _hex_of reads, never by a method a bytes subclass overrides, such as hex(),
        # __len__ or __bool__ (#478), nor by a value's truth (#484).
        value_hex = _hex_of(value)
        if not value_hex:
            self._append_none(None, file)
            return

        # NOTE: a character isprintable() rejects is escaped, spelt as in a string, and counted so, but a line feed is
        # escaped too and keeps its group rather than starting a row (#370, #489).
        rows = [' '.join(groups) for groups in _hex_rows(value_hex)]
        # NOTE: a bytes is laid out by _on_rows, as its key's row is, so that check_newline decides its rows (#515); a
        # value of another type by the digits read above, as _on_rows measures them, never by a hex() read again.
        if isinstance(value, bytes):
            on_rows = _on_rows(self, value, self._append_bytes)
        else:
            on_rows = len(_escaped(value_hex)) > 32
        if not on_rows:
            # NOTE: on its key's row the value is written whole, each of its groups.
            labs = '-> ' + ' '.join(rows)
        else:
            # NOTE: on rows of its own each row drops the spaces it ends in, and the value drops the rows of spaces
            # alone it ends in, keeping one if it holds only spaces (#346, #494).
            texts = [text.rstrip(' ') for text in rows]
            while len(texts) > 1 and not texts[-1]:
                texts.pop()
            labs = ''
            prefix = '  |--> '
            for text in texts:
                row = ''.join(self._bctx) + prefix
                labs += '\n' + (row + text if text else row.rstrip())
                prefix = '       '
        file.write(labs)

    def _append_date(self, value: datetime.date | datetime.time, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        # NOTE: read by _iso_of, as _on_rows and check_newline read it, so that the three agree (#477, #518).
        text = _iso_of(value)
        # NOTE: written as a string of its text, but on rows of its own only where the text holds a line feed, as
        # _on_rows lays it out, whatever check_newline says (#444, #501, #515).
        if not text:
            self._append_none(None, file)
        elif '\n' in text:
            _write_rows(self, text, file)
        else:
            file.write(f'-> {_text(text)}')

    def _append_number(self, value: Any, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        text = spell(value)
        # NOTE: an empty text is NIL, as in the string writer, checked before math.isnan() is asked about a value with
        # no text to respell, so its __float__ is not called (#537).
        if not text:
            self._append_none(None, file)
            return

        # NOTE: an int is never NaN or infinite, so it is not converted; a complex
        # can be both, one per part (#140).
        if isinstance(value, (float, complex)):
            text = text.replace('nan', 'NaN').replace('inf', 'Infinity')
        elif not isinstance(value, int):
            # NOTE: respelt as a float is where math.isnan() finds it NaN or math.isinf() infinite (#508); a value they
            # refuse with TypeError (a dict), ValueError (Decimal('sNaN')) or OverflowError keeps its text (#507).
            with contextlib.suppress(TypeError, ValueError, OverflowError):
                if math.isnan(value):
                    text = text.replace('nan', 'NaN')
                elif math.isinf(value):
                    text = text.replace('inf', 'Infinity')
        labs = f'-> {_text(text)}'
        file.write(labs)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        text = 'True' if value else 'False'
        labs = f'-> {text}'
        file.write(labs)

    def _append_none(self, value: None, file: TextIO) -> None:  # pylint: disable=unused-argument
        """Call this function to write none contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        text = 'NIL'
        labs = f'-> {text}'
        file.write(labs)
