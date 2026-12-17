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
import datetime
import decimal
import enum
import fractions
import ipaddress
import os
import pathlib
import textwrap
import types
import unicodedata
import uuid
import zoneinfo
from typing import Any, Literal, TextIO

from dictdumper.dumper import Dumper
from dictdumper.toolkit.tree import encode_buffer
from dictdumper.utilities.escape import ESCAPE_DCT
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.textwrap import indent

__all__ = ['Tree']

# headers
#: Tree-view head string.
_HEADER_START = ''  # head
#: Tree-view tail string.
_HEADER_END = ''    # tail

#: Each character Tree escapes but a lone surrogate, by code point, spelt as JSON
#: spells it: those :meth:`str.splitlines` breaks at, the other C0 controls but
#: tab, DEL and the C1 controls (:issue:`354`), and the bidi controls, which can
#: reorder the rest of a row (:issue:`362`). A backslash is not among them.
_ESCAPES = {code: ESCAPE_DCT.get(chr(code), f'\\u{code:04x}')
            for code in (*range(0x09), *range(0x0A, 0x20), *range(0x7F, 0xA0), 0x061C, 0x200E, 0x200F, 0x2028, 0x2029,
                         *range(0x202A, 0x202F), *range(0x2066, 0x206A))}


def _text(value: object) -> str:
    """The text Tree writes for ``value`` as a string, a key or a block name.

    A number's text starts from it, and Tree then respells NaN and infinity.

    Args:
        value: object to write

    Returns:
        The text :func:`~dictdumper.utilities.spelling.spell` gives ``value``, a
        line break, a control character other than tab or a bidi control spelt
        as JSON spells it, and a lone surrogate, which UTF-8 cannot encode, as
        its ``\\uXXXX`` escape; a backslash is left as it is (:issue:`251`,
        :issue:`354`, :issue:`362`).

    """
    return spell(value).translate(_ESCAPES).encode('utf-8', 'backslashreplace').decode('utf-8')


def _continues(text: str, index: int) -> bool:
    """Whether a cut before ``text[index]`` would split what Tree keeps together.

    Args:
        text: word being cut
        index: position of a character after the first

    Returns:
        If the character continues the cluster: a combining mark, the variation
        selectors among them, an emoji modifier, a tag character, a zero-width
        joiner and the character after it, or the second regional indicator of
        a pair. A rule of thumb over :mod:`unicodedata`, not UAX #29
        (:issue:`355`).

    """
    char = text[index]
    if '\u200d' in (char, text[index - 1]) or unicodedata.category(char) in ('Mn', 'Mc', 'Me'):
        return True
    if '\U0001F3FB' <= char <= '\U0001F3FF' or '\U000E0020' <= char <= '\U000E007F':
        return True
    if not '\U0001F1E6' <= char <= '\U0001F1FF':
        return False
    start = index
    while start and '\U0001F1E6' <= text[start - 1] <= '\U0001F1FF':
        start -= 1
    return (index - start) % 2 == 1


class _Wrapper(textwrap.TextWrapper):
    """A :class:`textwrap.TextWrapper` that cuts a word longer than a row where ``_continues`` lets it.

    The cut moves back to keep together a character with the combining marks,
    emoji modifiers and tag characters after it, a zero-width-joiner sequence
    and a regional-indicator pair, and one of these longer than a row stays
    whole on one. It is a rule of thumb over :mod:`unicodedata`, not UAX #29
    (:issue:`355`).

    """

    def _handle_long_word(self, reversed_chunks: list[str], cur_line: list[str], cur_len: int, width: int) -> None:
        word, held = reversed_chunks[-1], len(cur_line)
        super()._handle_long_word(reversed_chunks, cur_line, cur_len, width)
        cut = start = len(cur_line[-1]) if len(cur_line) > held else 0
        while start and _continues(word, start):
            start -= 1
        if start == cut:
            return
        if not start and not cur_len:
            start = cut
            while start < len(word) and _continues(word, start):
                start += 1
        del cur_line[held:]
        cur_line.extend([word[:start]] if start else [])
        reversed_chunks[-1:] = [word[start:]] if start < len(word) else []


class Tree(Dumper):
    """Dump a tree-view text (TXT) format file.

    Tree writes for reading, where JSON and PLIST keep the data. A line break, a
    control character other than tab or a bidi control is escaped, in a key, a
    block name and a value, but a value's line feed starts a row (:issue:`354`,
    :issue:`362`). A string past the dumper's ``width`` goes on rows of that
    width (:issue:`343`, :issue:`346`, :issue:`354`, :issue:`355`):

    * A row's width counts characters before they are escaped, so a row
      holding an escape can be written wider than ``width``.
    * Each row drops the whitespace it ends in, the escaped characters
      :meth:`str.rstrip` counts as whitespace among them: U+000B to U+000D,
      U+001C to U+001F, U+0085, U+2028 and U+2029. A string on its key's row is
      written whole, with them escaped.
    * A line's leading whitespace is dropped only where it would fill a row
      alone.
    * A row can end after a hyphen in a word, where :mod:`textwrap` breaks it,
      so a word longer than a row can be cut short of ``width``.
    * A word longer than a row is cut where it keeps together a character with
      the combining marks, variation selectors among them, emoji modifiers and
      tag characters after it, a zero-width-joiner sequence and a
      regional-indicator pair, and one of these longer than a row stays whole
      on one. This is a rule of thumb over :mod:`unicodedata`, not UAX #29, so
      the cut can split Hangul conjoining jamo, an Indic conjunct or a prepend
      character.

    So Tree writes some values alike (:issue:`356`):

    * :obj:`None` and an empty :obj:`str`, :obj:`bytes`, :obj:`list` or
      :obj:`dict`, as ``NIL``;
    * a number, or any other value, such as ``True`` or a date, and a string
      of its text;
    * a value written as a record and a :obj:`dict` holding the record's
      fields, as ``(1, 2)`` and ``{'type': 'tuple', 'value': [1, 2]}``;
    * a key and a value holding ``' -> '``, as ``{'a -> b': 'c'}`` and
      ``{'a': 'b -> c'}``;
    * an escape and its text, as the keys ``'a\\nb'`` and ``'a\\\\nb'``, since
      Tree does not escape a backslash;
    * a string and the same with a zero-width character, U+200B, U+2060 or
      U+FEFF, which Tree writes as it is and a viewer shows as nothing, as
      the keys ``'admin'`` and ``'admin\\u200b'``;
    * a line feed, whitespace where the text wraps, a hyphen it wraps after
      and a cut in a long word, each of which ends a row, as ``'ab\\ncd'``,
      ``'ab cd'`` and ``'abcd'`` at a ``width`` of 2, or ``'ab-\\ncde'`` and
      ``'ab-cde'`` at a ``width`` of 4;
    * strings on rows of their own that differ only in the whitespace a row
      drops, as ``'a\\r\\nb'`` and ``'a\\nb'``, or ``'a\\n \\nb'`` and
      ``'a\\n\\nb'``;
    * a string on rows of its own that comes to one row, such as one whose
      trailing whitespace takes it past ``width``, and a list holding that
      row, as ``'ab '`` and ``['ab']`` at a ``width`` of 2.

    .. code:: python

        >>> dumper = Tree(filename)
        >>> dumper(content_dict_1, name=contentname_1)
        >>> dumper(content_dict_2, name=contentname_2)
        ............


    .. note::

        Terminology:

        .. code::

            value   ::=  branch | array | string | number | bool | NIL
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

    .. versionchanged:: 0.6.0

       Writes :obj:`bytearray` and :obj:`memoryview` as bytes, :obj:`range`,
       :obj:`set` and :obj:`frozenset` as arrays, and :obj:`complex` as a
       number.

    .. versionchanged:: 0.8.0

       Writes :obj:`bytearray`, :obj:`memoryview`, :obj:`tuple`, :obj:`set` and
       :obj:`frozenset` as :meth:`~dictdumper.dumper.Dumper.make_object`
       objects, dates and times by their ``isoformat()``, and no header line or
       blank line before its first block; a :obj:`range` raises
       :exc:`~dictdumper.utilities.exceptions.DumperError`.

    .. versionremoved:: 0.8.0

       ``quiet``, which 0.6.5 added to leave out the header line.

    .. versionchanged:: 1.0.0

       Writes a block name that is not a :obj:`str`, as JSON and PLIST do, an
       omitted one as ``None``; it raised :exc:`TypeError` (:issue:`139`).

       Writes a :obj:`complex`, spelling a NaN or infinite part ``NaN`` or
       ``Infinity`` as for a :obj:`float`, such as ``(NaN+1j)``; it raised
       :exc:`TypeError`. Writes an :obj:`int` too large for a :obj:`float` by
       its digits; it raised :exc:`OverflowError` (:issue:`140`).

       Writes a string holding a newline on rows of its own, each line
       wrapping on its own and a whitespace-only line as an empty row, and
       keeps a long string's tabs. A row drops the whitespace it ends in, and
       a line's leading whitespace is dropped only where it would fill a row
       alone. It wrote a short string's newline raw, putting the next line at
       column 0. A long string's newlines and tabs became spaces, a
       whitespace-only line in it was dropped, and one of whitespace alone
       raised :exc:`IndexError`, but :mod:`textwrap` could keep whitespace it
       does not split at, such as U+00A0, and leave whitespace at a row's end
       beside it or, on Python 3.11 and 3.12, before a word longer than a row
       (:issue:`141`, :issue:`346`).

       Writes :obj:`range`, :class:`decimal.Decimal` and the other types
       :attr:`Dumper.__type__ <dictdumper.dumper.Dumper.__type__>` holds a
       record for, save :class:`datetime.time` and :obj:`complex`, by their
       :func:`repr`, as a string; one whose record holds items, such as a
       :class:`collections.deque`, is a branch of its record (:issue:`151`).

       Writes the space before ``->`` only for a value on its key's row: an
       empty value's row is ``|-- b -> NIL``, and a key whose value is drawn
       below it ends at the key. It was written ``|-- b  -> NIL``, and such a
       key was followed by a space (:issue:`163`).

       Writes an empty :obj:`dict`, :obj:`list`, :obj:`str` or :obj:`bytes` in
       a list as ``|--> NIL``, as ``None``, and opens a non-empty list in a
       list with ``|--> --``, as a branch. The :obj:`dict` was written
       ``|--> -- -> NIL``, the others ``|- -> NIL``, and the list opened with
       ``|-`` (:issue:`164`).

       Indents a value written on lines of its own, such as a branch, under a
       list's last item, as under any other item; it was drawn level with the
       list's items (:issue:`173`).

       Writes a subclass of :obj:`str`, :obj:`int`, :obj:`float` or
       :obj:`complex` other than :obj:`bool`, such as a member of an enum
       mixing one in, as its base type, as a value, a key at any depth and a
       block name: a :obj:`str` by its characters, a number by its type's
       :func:`repr`. It was written by its own ``str()``, the member's name for
       an enum (:issue:`242`). A :obj:`bool` value, key or block name is spelt
       ``True`` or ``False``.

       Writes a lone surrogate, which UTF-8 cannot encode, as its ``\\uXXXX``
       escape in a value, a key at any depth and a block name; it raised
       :exc:`UnicodeEncodeError` (:issue:`251`).

       Writes a key or a block name that is a member of an enum mixing in
       another type, such as :obj:`bytes`, a date or a :class:`decimal.Decimal`,
       as that type's ``str()`` gives it: ``0:00:01`` for a
       :class:`datetime.timedelta` one. It was written as the member's name
       (:issue:`256`).

       Escapes, in a value, a key at any depth and a block name, each character
       :meth:`str.splitlines` breaks at but a value's line feed, each other C0
       control but tab, DEL and each C1 control, spelt as JSON spells it, such
       as ``\\r`` or ``\\u001b``, though a backslash is not escaped, and a
       string on rows of its own drops one :meth:`str.rstrip` counts as
       whitespace where a row ends in it. It wrote them raw, so a line break in
       a key or a block name broke the tree, and an escape sequence acted on the
       terminal showing the file; a carriage return, vertical tab or form feed
       in a string past 40 characters became a space (:issue:`354`).

       Cuts a word longer than a row where it keeps together a character with
       the combining marks, emoji modifiers and tag characters after it, a
       zero-width-joiner sequence and a regional-indicator pair, by a rule of
       thumb over :mod:`unicodedata`, so a row can hold fewer characters than
       the width, and one of these longer than a row stays whole on one. It cut
       after 40 characters, so a combining mark could start a row and a flag be
       split across two (:issue:`355`).

       Escapes each bidi control, U+061C, U+200E, U+200F, U+202A to U+202E and
       U+2066 to U+2069, in a value, a key at any depth and a block name, as its
       ``\\uXXXX`` escape, such as ``\\u202e``. It wrote them raw, so one could
       reorder the rest of its row in a viewer applying the Unicode
       bidirectional algorithm (:issue:`362`).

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
    __type__ = {
        # string
        str: '_append_string',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # branch
        dict: '_append_branch',

        # none
        type(None): '_append_none',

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
        zoneinfo.ZoneInfo: repr,
        enum.Enum: repr,
        types.EllipsisType: repr,
        types.NotImplementedType: repr,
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
            value: value to check if new line is needed
            width: characters a string's row holds, counted before escaping,
                which a dumper passes as its own ``width``

        Returns:
            If ``value`` is written on lines of its own.

        Notes:
            Newline is needed if

            1. ``value`` is a non-empty :obj:`dict` or :obj:`list`
            2. ``value`` is string (:obj:`str`) and its length is greater than
               ``width`` characters, or it holds a newline
            3. ``value`` is bytestring (:obj:`bytes`) and the length of its hex
               representation is greater than 32 characters, whatever the
               ``width``

        .. versionadded:: 0.8.0

        .. versionchanged:: 0.8.2

           A string needs a newline past 40 characters, where it did past 2.

        .. versionchanged:: 1.0.0

           An empty :obj:`dict` needs none, and a non-empty :obj:`list` or a
           string holding a newline needs one (:issue:`141`, :issue:`164`).

           Takes ``width``, past which a string needs a newline, where it was
           always 40 characters (:issue:`355`).

        """
        if isinstance(value, (dict, list)):
            return bool(value)
        if isinstance(value, str):
            return len(value) > width or '\n' in value
        if isinstance(value, bytes):
            return len(value.hex()) > 32
        return False

    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: output file
            name: name of current content block

        .. versionadded:: 1.0.0

        """
        file.seek(self._sptr, os.SEEK_SET)
        if self._nctr > 0:
            file.write('\n')
        file.write(_text(name))
        if not self.check_newline(value, width=self._width):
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

    #: Characters a string's row holds, counted before escaping.
    _width: int

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init__(self, fname: str, *, width: int = 40) -> None:
        """Initialise dumper.

        Args:
            fname: output file name
            width: characters a string's row holds, counted before escaping,
                and past which a string goes on rows of its own; bytes keep 16
                to a row

        Raises:
            TypeError: ``width`` is no :obj:`int`, or is a :obj:`bool`
            ValueError: ``width`` is below 1

        .. versionchanged:: 1.0.0

           Takes ``width``, where a row held 40 characters (:issue:`355`).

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
            file: output file

        """
        if not value:
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, (item, text)) in enumerate(value.items(), start=1):
            file.write('\n' + ''.join(self._bctx))
            file.write(f'  |-- {_text(item)}')

            with indent(self._bctx, branch=vctr != vlen):
                enc_text, writer = self.encode(text)
                if not self.check_newline(enc_text, width=self._width):
                    file.write(' ')

                writer(enc_text, file)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, item) in enumerate(value, start=1):
            file.write('\n' + ''.join(self._bctx) + '  |-')

            with indent(self._bctx, branch=vctr != vlen):
                enc_text, writer = self.encode(item)

                if self.check_newline(enc_text, width=self._width):
                    file.write('-> --')

                writer(enc_text, file)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            self._append_none(None, file)
            return

        if not self.check_newline(value, width=self._width):
            file.write(f'-> {_text(value)}')
            return

        # NOTE: a line's leading whitespace is dropped only where it would fill a row alone (#343); each row drops the
        # whitespace it ends in, which textwrap can keep, and a whitespace-only line is an empty row (#141, #346).
        rows: list[str] = []
        wrapper = _Wrapper(self._width, expand_tabs=False, replace_whitespace=False)
        for line in value.split('\n'):
            rows.extend([text for text in (row.rstrip() for row in wrapper.wrap(line.rstrip())) if text] or [''])

        # NOTE: rows are cut and stripped by characters, as check_newline counts them, and spelt after, so an escape
        # is never cut, and a line break a row ends in, a CRLF line's CR among them, is dropped (#251, #346, #354).
        labs = ''
        prefix = '  |--> '
        for text in rows:
            row = ''.join(self._bctx) + prefix
            labs += '\n' + (row + _text(text) if text else row.rstrip())
            prefix = '       '
        file.write(labs)

    def _append_bytes(self, value: bytes, file: TextIO) -> None:
        """Call this function to write bytes contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            self._append_none(None, file)
            return

        value_hex = value.hex()
        if len(value_hex) <= 32:
            text = ' '.join(textwrap.wrap(value_hex, 2))
            labs = f'-> {text}'
        else:
            labs = '\n' + ''.join(self._bctx) + '  |-'

            text_list = textwrap.wrap(value_hex, 32)
            text = ' '.join(textwrap.wrap(text_list[0], 2))
            labs += f'-> {text}'
            for item in text_list[1:]:
                text = ' '.join(textwrap.wrap(item, 2))
                labs += '\n' + ''.join(self._bctx) + f'       {text}'
        file.write(labs)

    def _append_date(self, value: datetime.date | datetime.time, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = value.isoformat()
        labs = f'-> {text}'
        file.write(labs)

    def _append_number(self, value: int | float | complex, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = _text(value)
        # NOTE: an int is never NaN or infinite, so it is not converted; a complex
        # can be both, one per part (#140).
        if isinstance(value, (float, complex)):
            text = text.replace('nan', 'NaN').replace('inf', 'Infinity')
        labs = f'-> {text}'
        file.write(labs)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = 'True' if value else 'False'
        labs = f'-> {text}'
        file.write(labs)

    def _append_none(self, value: None, file: TextIO) -> None:  # pylint: disable=unused-argument
        """Call this function to write none contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = 'NIL'
        labs = f'-> {text}'
        file.write(labs)
