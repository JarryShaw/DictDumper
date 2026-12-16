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
import uuid
import zoneinfo
from typing import Any, Literal, TextIO

from dictdumper.dumper import Dumper
from dictdumper.toolkit.tree import encode_buffer
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.textwrap import indent

__all__ = ['Tree']

# headers
#: Tree-view head string.
_HEADER_START = ''  # head
#: Tree-view tail string.
_HEADER_END = ''    # tail


def _text(value: object) -> str:
    """The text Tree writes for ``value`` as a string, a number, a key or a block name.

    Args:
        value: object to write

    Returns:
        The text :func:`~dictdumper.utilities.spelling.spell` gives ``value``,
        a lone surrogate, which UTF-8 cannot encode, spelt as its ``\\uXXXX``
        escape, as JSON spells it (:issue:`251`).

    """
    return spell(value).encode('utf-8', 'backslashreplace').decode('utf-8')


class Tree(Dumper):
    """Dump a tree-view text (TXT) format file.

    Tree writes for reading, where JSON and PLIST keep the data: a string on
    rows of its own drops the whitespace each row ends in, and drops a line's
    leading whitespace only where it would fill a row alone (:issue:`343`,
    :issue:`346`).

    .. code:: python

        >>> dumper = Tree(filename)
        >>> dumper(content_dict_1, name=contentname_1)
        >>> dumper(content_dict_2, name=contentname_2)
        ............


    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: start string (:data:`~dictdumper.formats.tree._HEADER_START`)
        _hend: end string (:data:`~dictdumper.formats.tree._HEADER_END`)
        _bctx: blank branch (indentation) context record
        _nctr: branch number counter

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
       :exc:`TypeError` (:issue:`140`).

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
       escape, as JSON does, in a value, a key at any depth and a block name; it
       raised :exc:`UnicodeEncodeError` (:issue:`251`).

       Writes a key or a block name that is a member of an enum mixing in
       another type, such as :obj:`bytes`, a date or a :class:`decimal.Decimal`,
       as that type's ``str()`` gives it: ``0:00:01`` for a
       :class:`datetime.timedelta` one. It was written as the member's name
       (:issue:`256`).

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
    def check_newline(value: Any) -> bool:
        """Check if newline is needed.

        Args:
            value: value to check if new line is needed

        Returns:
            If ``value`` is written on lines of its own.

        Notes:
            Newline is needed if

            1. ``value`` is a non-empty :obj:`dict` or :obj:`list`
            2. ``value`` is string (:obj:`str`) and its length is greater than
               40 characters, or it holds a newline
            3. ``value`` is bytestring (:obj:`bytes`) and the length of its hex
               representation is greater than 32 characters

        .. versionadded:: 0.8.0

        .. versionchanged:: 0.8.2

           A string needs a newline past 40 characters, where it did past 2.

        .. versionchanged:: 1.0.0

           An empty :obj:`dict` needs none, and a non-empty :obj:`list` or a
           string holding a newline needs one (:issue:`141`, :issue:`164`).

        """
        if isinstance(value, (dict, list)):
            return bool(value)
        if isinstance(value, str):
            return len(value) > 40 or '\n' in value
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
        if not self.check_newline(value):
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
                if not self.check_newline(enc_text):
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

                if self.check_newline(enc_text):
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

        if not self.check_newline(value):
            file.write(f'-> {_text(value)}')
            return

        # NOTE: a line's leading whitespace is dropped only where it would fill a row alone (#343); each row drops the
        # whitespace it ends in, which textwrap can keep, and a whitespace-only line is an empty row (#141, #346).
        rows: list[str] = []
        for line in value.split('\n'):
            wrapped = textwrap.wrap(line.rstrip(), 40, expand_tabs=False, replace_whitespace=False)
            rows.extend([text for text in (row.rstrip() for row in wrapped) if text] or [''])

        # NOTE: rows are cut by characters, as check_newline counts them, and
        # spelt after, so an escape is never cut (#251).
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
