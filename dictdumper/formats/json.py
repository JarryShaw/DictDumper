"""JSON Dumper
=================

:mod:`dictdumper.formats.json` contains :class:`~dictdumper.formats.json.JSON`
only, which dumps a JavaScript object notation (JSON) file.
Usage sample is described as below.

.. code:: python

    >>> dumper = JSON(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""

from __future__ import annotations

import collections
import datetime
import math
from typing import Any, Literal, TextIO

from dictdumper.dumper import _FROZENDICT, Dumper
from dictdumper.toolkit.json import encode_bytes
from dictdumper.utilities.compat import NoneType
from dictdumper.utilities.escape import encode_string
from dictdumper.utilities.spelling import spell

__all__ = ['JSON']

#: JSON head string.
_HEADER_START = '{\n'

#: JSON tail string.
_HEADER_END = '\n}'


class JSON(Dumper):
    """Dump JavaScript object notation (JSON) format file.

    .. code:: python

        >>> dumper = JSON(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    .. note::

        Terminology:

        .. code::

            object    ::=  "{}" | ("{" members "}")
            members   ::=  pair | (pair "," members)
            pair      ::=  string ":" value
            array     ::=  "[]" | ("[" elements "]")
            elements  ::=  value | (value "," elements)
            value     ::=  string | number | object
                            | array | true | false | null

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.5.1

       Raises :exc:`AttributeError` on a :obj:`dict` value that is a
       :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo`, a :class:`datetime.datetime` included, where
       it wrote one.

    .. versionchanged:: 0.6.0

       Writes :obj:`bytearray` and :obj:`memoryview` as bytes, and :obj:`range`,
       :obj:`set` and :obj:`frozenset` as arrays.

       Writes a :class:`datetime.date`, :class:`datetime.timedelta` or
       :class:`datetime.tzinfo` value in a :obj:`dict`, where it raised
       :exc:`AttributeError`, and an item of a list or tuple whose own type
       it had no writer for, such as a :class:`datetime.date` or an
       :class:`~collections.OrderedDict`, where it raised :exc:`KeyError`.

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a :func:`namedtuple <collections.namedtuple>`, as the string of its
       ``str()``, such as ``"Counter({'a': 1})"`` or ``"P(x=1, y=2)"``. As a
       value in a :obj:`dict`, such a subclass of :obj:`dict`, :obj:`list`,
       :obj:`tuple`, :obj:`str`, :obj:`bytes`, :obj:`int` or :obj:`float` was
       written with that type's writer.

       Writes a value of a type it has no writer for, such as a
       :class:`decimal.Decimal`, as the string of its :func:`repr`,
       ``"Decimal('1.5')"``; one in a :obj:`dict` was written as the string of
       its ``str()``, ``"1.5"``.

    .. versionchanged:: 0.7.0.post2

       Writes every value as the string of its :func:`repr`, a :obj:`str`, a
       :obj:`dict`, a :obj:`list` or a number included, such as ``"'abc'"``
       for ``'abc'`` or ``"[1, 2]"`` for ``[1, 2]``; it did so only for a
       value of a type it has no writer for.

    .. versionchanged:: 0.7.1

       Writes each value by its type again, and one of a type it has no writer
       for as the string of its ``str()``, ``"1.5"`` for ``Decimal('1.5')``,
       where 0.7.0 wrote the string of its :func:`repr`.

    .. versionchanged:: 0.8.0

       Writes :obj:`bytes`, :obj:`bytearray`, :obj:`memoryview`, :obj:`tuple`,
       :obj:`set`, :obj:`frozenset` and a NaN or infinite :obj:`float` as
       :meth:`~dictdumper.dumper.Dumper.make_object` objects, and dates and
       times by their ``isoformat()``; a :obj:`range` raises
       :exc:`~dictdumper.utilities.exceptions.DumperError`, and an :obj:`int`
       too large for a :obj:`float` raises :exc:`OverflowError`. Writes a pair
       as ``"key": value``, where it wrote ``"key" : value``, and an array
       holding a value it writes as an object, save a NaN or infinite
       :obj:`float`, with each item on a row of its own, where it wrote the
       items inline after its ``[``.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a value
       of a type it has no writer for, such as a :class:`decimal.Decimal` or a
       :obj:`complex`, where it was written as the string of its ``str()``.

       Raises :exc:`~dictdumper.utilities.exceptions.DumperError` on a
       subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`,
       where it was written as the string of its ``str()``; one of
       :obj:`bytes`, :obj:`bytearray`, :obj:`tuple`, :obj:`set` or
       :obj:`frozenset` is written as that type is.

       No longer starts its first block with a ``,`` once another JSON dumper
       has written a block, which left :func:`json.load` unable to read the
       file.

    .. versionchanged:: 0.8.1

       Writes a subclass of a written type other than :obj:`bool` and
       :class:`datetime.datetime`, such as an :class:`~collections.OrderedDict`
       or a member of an enum mixing in :obj:`str`, with that type's writer;
       it raised :exc:`~dictdumper.utilities.exceptions.DumperError`, save one
       of :obj:`bytes`, :obj:`bytearray`, :obj:`tuple`, :obj:`set` or
       :obj:`frozenset`, already written as that type is.

    .. versionchanged:: 0.8.4

       Escapes a backslash, form feed, line feed, carriage return and tab in a
       string value as ``\\\\``, ``\\f``, ``\\n``, ``\\r`` and ``\\t``, and any
       character outside :data:`string.printable`, a backspace included, as a
       ``\\u`` escape. It escaped ``"`` alone and wrote the rest raw, which is
       not valid JSON.

    .. versionchanged:: 0.8.4.post1

       Writes a vertical tab as ``\\U000b``, which JSON has no escape for; it
       was written raw.

    .. versionchanged:: 0.8.4.post2

       Writes a vertical tab as ``\\u000b``, where it wrote ``\\U000b``.

    .. versionchanged:: 0.8.5

       Escapes a key at any depth and a block name as it does a string value.
       They were written raw, so a ``"`` or a character below U+0020 in one
       broke the document, and a backslash began an escape sequence
       (:issue:`121`).

       Writes a subclass of :obj:`str`, such as a member of an enum mixing it
       in, by its characters, as a value, a key at any depth and a block name;
       it was written by its own ``str()``, ``S.X`` for a member ``X`` of an
       enum ``S`` (:issue:`121`).

    .. versionchanged:: 1.0.0

       Writes a character above U+FFFF as its UTF-16 surrogate pair, as
       :func:`json.dumps` does: ``\\ud83d\\ude00`` for U+1F600. It was written
       as one ``\\u`` escape of its code point, ``\\u1f600``, which a reader
       takes as U+1F60 and ``0`` (:issue:`137`).

       Writes :obj:`complex`, :obj:`range`, :class:`decimal.Decimal` and the
       other types :attr:`Dumper.__type__ <dictdumper.dumper.Dumper.__type__>`
       holds a record for, save :class:`datetime.time`, as that record. Such a
       value raised :exc:`~dictdumper.utilities.exceptions.DumperError`, save
       a :obj:`tuple`, :obj:`set` or :obj:`frozenset`, already a record
       (:issue:`151`).

       Writes a subclass of :obj:`int` or :obj:`float` other than :obj:`bool`,
       such as a member of an enum mixing one in, as its number, as
       :func:`json.dumps` does a finite one: as a value, a key at any depth
       and a block name, and a :obj:`complex` one as a key or a block name. It
       was written by its own ``str()``: ``N.A`` for a member ``A`` of an enum
       ``N``, but the value of an :class:`~enum.IntEnum` or
       :class:`~enum.IntFlag` member (:issue:`248`). A :obj:`bool` key or block
       name is spelt ``True`` or ``False``, where :func:`json.dumps` writes
       ``true`` or ``false``, and a NaN or infinite one ``nan``, ``inf`` or
       ``-inf``, where it writes ``NaN``, ``Infinity`` or ``-Infinity``.

       Writes an :obj:`int` too large for a :obj:`float` by its digits, as
       :func:`json.dumps` does; it raised :exc:`OverflowError` (:issue:`255`).

       Writes a key or a block name that is a member of an enum mixing in
       another type with a ``__str__`` of its own, such as :obj:`bytes`, a date
       or a :class:`decimal.Decimal`, as that ``__str__`` gives it: ``0:00:01``
       for a :class:`datetime.timedelta` one. It was written by its own
       ``str()``, ``D.X`` for a member ``X`` of an enum ``D`` (:issue:`256`).

       Escapes the ``isoformat()`` of a date or a time, or of a value of a type
       a subclass registers to the date writer, as it does a string value. It
       was written raw, so a ``"`` or a character below U+0020 in an
       ``isoformat()`` broke the document, and a backslash began an escape
       sequence (:issue:`444`).

       Writes a subclass of :obj:`str` by its characters, whatever methods it
       overrides, as a value, a key at any depth and a block name, and as the
       text a key's or a value's ``str()`` or the ``isoformat()`` of a date, a
       time or a value of a type a subclass registers to the date writer
       returns. All but an ``isoformat()``'s were escaped by iterating over
       them, so the subclass's own ``__iter__`` decided the characters written;
       the text of an ``isoformat()`` was written as ``format(value, '')``
       gives it, its own ``str()`` unless its ``__format__`` gives other text
       (:issue:`474`, :issue:`477`).

       Writes a :obj:`bytes` or :obj:`bytearray` subclass value by its bytes,
       whatever methods it overrides. Its record took its ``hex`` from its own
       ``hex()`` and its text from its own ``decode()``, and on CPython 3.12
       and later a :obj:`bytearray` one's text through its own ``__buffer__``
       (:issue:`478`).

       Writes an ``isoformat()`` that is no :obj:`str` by its ``str()``. It
       was written as ``format(value, '')`` gives it, which is that ``str()``
       unless its type's ``__format__`` gives other text (:issue:`444`).

       Writes a value of a type a subclass registers to the number writer
       that is a member of an enum mixing in another type with a ``__str__``
       of its own, such as :class:`decimal.Decimal`, as
       :func:`~dictdumper.utilities.spelling.spell` spells it, by that
       ``__str__``: ``1.5`` for a member ``X = '1.5'`` of an enum ``D``. It
       was written by its own ``str()``, ``D.X``, which no JSON reader takes
       (:issue:`526`).

       Raises :exc:`AttributeError` where a value of a type a subclass
       registers to the date writer has no ``isoformat()``; it raised
       :exc:`NotImplementedError` (:issue:`533`).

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
    def kind(self) -> Literal['json']:
        """File format of current dumper."""
        return 'json'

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
    #:    A subclass's entry for :obj:`bytes`, :obj:`bytearray`,
    #:    :obj:`memoryview`, :obj:`tuple`, :obj:`set` or :obj:`frozenset` takes
    #:    effect, where such a value was made a record before any entry was read
    #:    (:issue:`495`).
    #:
    #: .. versionchanged:: 1.1.0
    #:
    #:    Holds :class:`frozendict`, written as a :obj:`dict`, on Python 3.15 and
    #:    later, where the type is built in (:issue:`584`).
    __type__ = {
        # string
        str: '_append_string',

        # date
        datetime.date: '_append_date',
        datetime.time: '_append_date',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # number
        int: '_append_number',
        float: '_append_number',

        # object
        dict: '_append_object',
        **dict.fromkeys(_FROZENDICT, '_append_object'),

        # array
        list: '_append_array',

        # null
        NoneType: '_append_null',

        # records
        bytes: encode_bytes,
        bytearray: encode_bytes,
        memoryview: encode_bytes,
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
        cmma = ',\n' if self._vctr[self._tctr] else ''
        keys = f'{cmma}{tabs}"{encode_string(spell(name))}": '

        file.write(keys)

        self._vctr[self._tctr] += 1
        self._append_object(value, file)

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: JSON head string.
    _hsrt = _HEADER_START
    #: JSON tail string.
    _hend = _HEADER_END

    #: Value counter dict.
    _vctr: collections.defaultdict[int, int]

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init__(self, fname: str) -> None:
        """Initialise dumper.

        Args:
            fname: output file name

        .. versionremoved:: 1.0.0

           ``**kwargs``, so an unknown keyword raises :exc:`TypeError`
           (:issue:`136`).

        """
        super().__init__(fname)
        self._vctr = collections.defaultdict(int)  # value counter dict

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_object(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write object contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        labs = '{'
        file.write(labs)
        self._tctr += 1

        for (item, text) in value.items():
            tabs = '\t' * self._tctr
            cmma = ',' if self._vctr[self._tctr] else ''
            keys = f'{cmma}\n{tabs}"{encode_string(spell(item))}": '
            file.write(keys)

            self._vctr[self._tctr] += 1

            self.write(text, file)

        self._vctr[self._tctr] = 0
        self._tctr -= 1
        tabs = '\t' * self._tctr
        labs = f'\n{tabs}}}'
        file.write(labs)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        encoded = [self.encode(item) for item in value]
        mul_line = any(isinstance(item, (dict, *_FROZENDICT)) for item, _ in encoded)

        labs = '[\n' if mul_line else '[ '
        file.write(labs)

        self._tctr += 1

        tabs = '\t' * self._tctr
        for item, writer in encoded:
            if self._vctr[self._tctr]:
                file.write(',\n' if mul_line else ', ')
            if mul_line:
                file.write(tabs)

            self._vctr[self._tctr] += 1

            writer(item, file)

        self._vctr[self._tctr] = 0
        self._tctr -= 1

        if mul_line:
            tabs = '\t' * self._tctr
            labs = f'\n{tabs}]'
        else:
            labs = ' ]'
        file.write(labs)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        labs = f'"{encode_string(value)}"'
        file.write(labs)

    def _append_date(self, value: datetime.date | datetime.time, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        self._append_string(value.isoformat(), file)

    def _append_number(self, value: int | float, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        labs = spell(value)
        # NOTE: an int is always finite, and one too large for a float overflows math.isfinite (#255).
        if isinstance(value, int) or math.isfinite(value):
            file.write(labs)
        elif math.isnan(value):
            text = self.make_object(value, None, number=labs.replace('nan', 'NaN'))
            self._append_object(text, file)
        else:
            text = self.make_object(value, None, number=labs.replace('inf', 'Infinity'))
            self._append_object(text, file)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        labs = 'true' if value else 'false'
        file.write(labs)

    def _append_null(self, value: None, file: TextIO) -> None:  # pylint: disable=unused-argument
        """Call this function to write null contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        labs = 'null'
        file.write(labs)
