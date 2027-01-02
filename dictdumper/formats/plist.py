"""PLIST Dumper
==================

:mod:`dictdumper.formats.plist` contains :class:`~dictdumper.formats.plist.PLIST`
only, which dumps an Apple property list (PLIST) file. Usage
sample is described as below.

.. code:: python

    >>> dumper = PLIST(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""

from __future__ import annotations

import base64
import datetime
import os
from typing import Any, Literal, TextIO

from dictdumper.dumper import _FROZENDICT
from dictdumper.formats.xml import XML
from dictdumper.toolkit.plist import encode_buffer, encode_none
from dictdumper.utilities.compat import NoneType, exact_bytes
from dictdumper.utilities.datetime import format_date
from dictdumper.utilities.escape import XML_FORBIDDEN, encode_xml, escape_key
from dictdumper.utilities.spelling import spell

__all__ = ['PLIST']

#: PLIST head string.
_HEADER_START = '''\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
'''

#: PLIST tail string.
_HEADER_END = '''\
</dict>
</plist>
'''


class PLIST(XML):
    """Dump Apple property list (PLIST) format file.

    .. code:: python

        >>> dumper = PLIST(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    .. note::

        Terminology:

        .. code::

            value    ::=  array | dict | string | data
                            | date | integer | real | bool
            array    ::=  "<array>" value* "</array>"
            dict     ::=  "<dict>" ("<key>" str "</key>" value)* "</dict>"
            string   ::=  "<string>" str "</string>"
            data     ::=  "<data>" bytes "</data>"
            date     ::=  "<date>" datetime "</date>"
            integer  ::=  "<integer>" int "</integer>"
            real     ::=  "<real>" float "</real>"
            bool     ::=  "<true/>" | "<false/>"

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.5.1

       Raises :exc:`AttributeError` on a :obj:`dict` value that is a
       :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo`, a :class:`datetime.datetime` included, where
       it wrote one.

    .. versionchanged:: 0.6.0

       Writes :obj:`bytearray` and :obj:`memoryview` as data, and :obj:`range`,
       :obj:`set` and :obj:`frozenset` as arrays.

       Writes a :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo` value in a :obj:`dict`, where it raised
       :exc:`AttributeError`, and an item of a list or tuple whose own type
       it had no writer for, such as a :class:`datetime.date` or an
       :class:`~collections.OrderedDict`, where it raised :exc:`KeyError`.

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a :func:`namedtuple <collections.namedtuple>`, as a ``<string>`` of
       its ``str()``, such as ``<string>Counter({'a': 1})</string>`` or
       ``<string>P(x=1, y=2)</string>``. As a value in a :obj:`dict`, such a
       subclass of :obj:`dict`, :obj:`list`, :obj:`tuple`, :obj:`str`,
       :obj:`bytes`, :obj:`int` or :obj:`float` was written with that type's
       writer.

       Writes a value of a type it has no writer for, such as a
       :class:`decimal.Decimal`, as a ``<string>`` of its :func:`repr`,
       ``<string>Decimal('1.5')</string>``; one in a :obj:`dict` was a
       ``<string>`` of its ``str()``, ``<string>1.5</string>``.

    .. versionchanged:: 0.6.1

       Writes ``<data>`` in Base64, as the property list format requires,
       where it wrote hexadecimal.

    .. versionchanged:: 0.7.0.post2

       Writes every value but ``None``, which it still drops, as a
       ``<string>`` of its :func:`repr`, a :obj:`str`, a :obj:`dict`, a
       :obj:`list` or a number included, such as ``<string>'abc'</string>``
       or ``<string>[1, 2]</string>``; it did so only for a value of a type it
       has no writer for.

    .. versionchanged:: 0.7.1

       Writes each value by its type again, and one of a type it has no writer
       for as a ``<string>`` of its ``str()``, ``<string>1.5</string>`` for
       ``Decimal('1.5')``, where 0.7.0 wrote one of its :func:`repr`.

    .. versionchanged:: 0.8.0

       Writes :obj:`bytearray`, :obj:`memoryview`, :obj:`tuple`, :obj:`set` and
       :obj:`frozenset` as :meth:`~dictdumper.dumper.Dumper.make_object`
       objects, and a :class:`datetime.date` as a ``<date>`` at midnight,
       where it wrote a ``<string>`` of its ``str()``; a :obj:`range` raises
       :exc:`~dictdumper.utilities.exceptions.DumperError`.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a value
       of a type it has no writer for, such as a :class:`decimal.Decimal` or a
       :obj:`complex`, where it was written as a ``<string>`` of its ``str()``.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a
       subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`,
       where it was written as a ``<string>`` of its ``str()``; one of
       :obj:`bytearray`, :obj:`tuple`, :obj:`set` or :obj:`frozenset` is
       written as that type is.

    .. versionchanged:: 0.8.1

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a member of an enum mixing in :obj:`str`, with that type's writer;
       it raised :exc:`~dictdumper.utilities.exceptions.DumperError`, save one
       of :obj:`bytearray`, :obj:`tuple`, :obj:`set` or :obj:`frozenset`,
       already written as that type is.

    .. versionchanged:: 0.8.5

       Escapes ``&``, ``<`` and ``>`` in a string value, a key at any depth and
       a block name. They were written raw, so an ``&`` or a ``<`` broke the
       document (:issue:`121`).

       Writes a subclass of :obj:`str`, such as a member of an enum mixing it
       in, by its characters, as a value, a key at any depth and a block name;
       it was written by its own ``str()``, ``S.X`` for a member ``X`` of an
       enum ``S`` (:issue:`121`).

       Writes a ``<date>`` as ``YYYY-MM-DDThh:mm:ssZ``, in whole seconds with
       a four-digit year, so :mod:`plistlib` reads it. It was written as
       :meth:`~datetime.date.strftime` gives ``%Y-%m-%dT%H:%M:%S.%fZ``, whose
       fractional seconds :mod:`plistlib` cannot read (:issue:`122`).

    .. versionchanged:: 1.0.0

       Writes ``None`` as a ``NoneType`` record, and a string value holding a
       control character XML 1.0 forbids as ``<data>`` of its UTF-8 encoding,
       which :mod:`plistlib` reads back as :obj:`bytes`. It dropped ``None``,
       as a value with its key and as an array's item, and wrote the character
       raw, in a file :mod:`plistlib` could not read (:issue:`138`).

       Writes :class:`datetime.time`, :obj:`complex`, :class:`decimal.Decimal`
       and the other types :attr:`Dumper.__type__ <dictdumper.dumper.Dumper.__type__>`
       holds a record for as that record. Such a value raised
       :exc:`~dictdumper.utilities.exceptions.DumperError`, save a
       :obj:`tuple`, :obj:`set` or :obj:`frozenset`, already a record
       (:issue:`151`).

       Writes a string value holding U+FFFE, U+FFFF or a surrogate as
       ``<data>``, and a key or a block name holding any code point XML 1.0
       forbids as its ``\\uXXXX`` escape, warning with :exc:`UnicodeWarning`.
       It wrote each raw, in a file :mod:`plistlib` could not read, but raised
       :exc:`UnicodeEncodeError` on a surrogate (:issue:`172`).

       Converts an aware :class:`datetime.datetime` to UTC before writing it,
       and raises :exc:`OverflowError` on one whose UTC year falls outside
       1 to 9999. It wrote the local time with a ``Z`` suffix, which
       :mod:`plistlib` read back off by its UTC offset (:issue:`206`).

       Writes a subclass of :obj:`int` or :obj:`float` other than :obj:`bool`,
       such as a member of an enum mixing one in, as its number: as a value, a
       key at any depth and a block name, and a :obj:`complex` one as a key or
       a block name. It was written by its own ``str()``, but as a value as
       ``format(value, '')`` gives it, which is that ``str()`` unless its
       type's ``__format__`` gives other text: ``N.A`` for a member ``A`` of an
       enum ``N``, which :mod:`plistlib` cannot read as a value, but the value
       of an :class:`~enum.IntEnum` or :class:`~enum.IntFlag` member
       (:issue:`248`). A :obj:`bool` key or block name is spelt ``True`` or
       ``False``.

       Writes a key or a block name that is a member of an enum mixing in
       another type with a ``__str__`` of its own, such as :obj:`bytes`, a date
       or a :class:`decimal.Decimal`, as that ``__str__`` gives it: ``0:00:01``
       for a :class:`datetime.timedelta` one. It was written by its own
       ``str()``, ``D.X`` for a member ``X`` of an enum ``D`` (:issue:`256`).

       Writes a carriage return as ``&#13;`` in a string value, a key and a
       block name, so :mod:`plistlib` reads it back. It was written raw, which
       an XML reader reads as a line feed, as it does a CRLF (:issue:`316`).

       Writes a subclass of :obj:`str` by its characters, whatever methods it
       overrides, as a value, a key at any depth and a block name, and as the
       text a key's or a value's ``str()`` returns. Each was escaped through
       its own ``replace()``, so a ``markupsafe.Markup``, whose ``replace()``
       escapes the text it inserts, was escaped twice and read back as other
       text (:issue:`474`, :issue:`477`).

       Writes a :obj:`bytes` or :obj:`bytearray` subclass value by its bytes,
       whatever methods it overrides. A :obj:`bytearray` one's record took its
       data from its own ``__bytes__``, and on CPython 3.12 and later either
       one's data came through its own ``__buffer__`` (:issue:`478`).

       Writes a value of a type a subclass registers to the data writer by the
       bytes of a :obj:`memoryview` of it, so a buffer that is not contiguous
       is written too. A :class:`pickle.PickleBuffer` of a strided
       :obj:`memoryview`, and on CPython 3.12 and later a value whose
       ``__buffer__`` returns one, each raised :exc:`BufferError`
       (:issue:`490`).

       Writes a value of a type a subclass registers to the integer or real
       writer, other than an :obj:`int` or :obj:`float`, as
       :func:`~dictdumper.utilities.spelling.spell` spells it. It was written
       as ``format(value, '')`` gives it, its ``str()`` unless its type's
       ``__format__`` gives other text (:issue:`523`).

    .. versionchanged:: 1.1.0

       Writes a :class:`frozendict` in a block as a :obj:`dict`, and a
       :class:`sentinel` as a record of its text, on Python 3.15 and later,
       where the types are built in; each raised
       :exc:`~dictdumper.utilities.exceptions.DumperError` (:issue:`584`).

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['plist']:
        """File format of current dumper."""
        return 'plist'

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
    #:    A subclass's entry for ``types.NoneType``, :obj:`bytearray`,
    #:    :obj:`memoryview`, :obj:`tuple`, :obj:`set` or :obj:`frozenset` takes
    #:    effect, where ``None`` was dropped, and a value of another of these
    #:    types made a record, before any entry was read (:issue:`495`).
    #:
    #: .. versionchanged:: 1.1.0
    #:
    #:    Holds :class:`frozendict`, written as a :obj:`dict`, on Python 3.15 and
    #:    later, where the type is built in (:issue:`584`).
    __type__ = {
        # string
        str: '_append_string',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # dict
        dict: '_append_dict',
        **dict.fromkeys(_FROZENDICT, '_append_dict'),

        # date
        datetime.date: '_append_date',

        # integer
        int: '_append_integer',

        # real
        float: '_append_real',

        # data
        bytes: '_append_data',

        # array
        list: '_append_array',

        # records
        NoneType: encode_none,
        bytearray: encode_buffer,
        memoryview: encode_buffer,
    }

    ##########################################################################
    # Methods.
    ##########################################################################

    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: text stream the block goes to, positioned where it starts;
                it supports ``write``, ``seek`` and ``tell``
            name: name of current content block

        .. versionadded:: 1.0.0

        """
        tabs = '\t' * self._tctr
        keys = f'{tabs}<key>{escape_key(spell(name))}</key>\n'

        file.seek(self._sptr, os.SEEK_SET)
        file.write(keys)

        self._append_dict(value, file)

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: PLIST head string.
    _hsrt = _HEADER_START
    #: PLIST tail string.
    _hend = _HEADER_END

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_dict(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write dict contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        tabs = '\t' * self._tctr
        labs = f'{tabs}<dict>\n'
        file.write(labs)
        self._tctr += 1

        for (item, text) in value.items():
            tabs = '\t' * self._tctr
            keys = f'{tabs}<key>{escape_key(spell(item))}</key>\n'
            file.write(keys)

            self.write(text, file)

        self._tctr -= 1
        tabs = '\t' * self._tctr
        labs = f'{tabs}</dict>\n'
        file.write(labs)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        tabs = '\t' * self._tctr
        labs = f'{tabs}<array>\n'
        file.write(labs)
        self._tctr += 1

        for item in value:
            self.write(item, file)

        self._tctr -= 1
        tabs = '\t' * self._tctr
        labs = f'{tabs}</array>\n'
        file.write(labs)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A string holding a code point XML 1.0 forbids is written as
            ``<data>``, its UTF-8 encoding, since a ``<string>`` cannot carry
            it; a surrogate is encoded with the ``surrogatepass`` handler.

        """
        # NOTE: a str subclass, as value or as the str() of a type a subclass registers here (#475), is written by its
        # characters, never through a method it overrides, such as encode() (#474, #477).
        value = str.__str__(value if isinstance(value, str) else str(value))
        if XML_FORBIDDEN.search(value) is not None:
            self._append_data(value.encode('utf-8', 'surrogatepass'), file)
            return

        tabs = '\t' * self._tctr
        text = encode_xml(value)
        labs = f'{tabs}<string>{text}</string>\n'
        file.write(labs)

    def _append_data(self, value: bytes, file: TextIO) -> None:
        """Call this function to write data contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A :obj:`bytes` or :obj:`bytearray` is written by its bytes,
            whatever methods a subclass of one overrides, and a value of another
            type a subclass registers here by its buffer, read as PLIST reads a
            :obj:`memoryview`, so one that is not contiguous is written too.
            Python 3.11 reads no ``__buffer__`` a class defines (:pep:`688`), so
            there such a value whose only buffer that is raises
            :exc:`TypeError`, and one whose base has a buffer, such as an
            :class:`array.array` subclass, is read by the base's; 3.12 and later
            read the ``__buffer__``, though PyPy 3.12, like 3.11, reads an
            :class:`array.array` subclass by the array's own buffer.

        """
        # NOTE: a bytes or bytearray subclass is written by its bytes, never through a hook it overrides, such as the
        # __buffer__ b64encode() reads (#478, #483); any other value by its buffer, as PLIST reads a memoryview (#490).
        if isinstance(value, bytes):
            value = exact_bytes(value)
        elif isinstance(value, bytearray):
            value = bytes(bytearray.copy(value))
        else:
            value = bytes(memoryview(value))
        tabs = '\t' * self._tctr
        text = base64.b64encode(value).decode()
        labs = f'{tabs}<data>{text}</data>\n'
        file.write(labs)

    def _append_date(self, value: datetime.date, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A property list ``<date>`` carries whole seconds only, so any
            microseconds on ``value`` are discarded -- the same thing
            :func:`plistlib.dump` does. Callers needing sub-second precision
            have to record it in a field of their own.

        """
        tabs = '\t' * self._tctr
        text = format_date(value)
        labs = f'{tabs}<date>{text}</date>\n'
        file.write(labs)

    def _append_integer(self, value: int, file: TextIO) -> None:
        """Call this function to write integer contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        text = spell(value)
        tabs = '\t' * self._tctr
        labs = f'{tabs}<integer>{text}</integer>\n'
        file.write(labs)

    def _append_real(self, value: float, file: TextIO) -> None:
        """Call this function to write real contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        text = spell(value)
        tabs = '\t' * self._tctr
        labs = f'{tabs}<real>{text}</real>\n'
        file.write(labs)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        tabs = '\t' * self._tctr
        text = '<true/>' if value else '<false/>'
        labs = f'{tabs}{text}\n'
        file.write(labs)
