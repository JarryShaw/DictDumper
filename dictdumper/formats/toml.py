"""TOML Dumper
=================

:mod:`dictdumper.formats.toml` contains :class:`~dictdumper.formats.toml.TOML`
only, which dumps a TOML file, a table per block. Usage sample is described as
below.

.. code:: python

    >>> dumper = TOML(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""

from __future__ import annotations

import datetime
import re
from typing import Any, Literal, TextIO

from dictdumper.dumper import _FROZENDICT, Dumper, _Writer
from dictdumper.toolkit.json import encode_bytes
from dictdumper.toolkit.plist import encode_none
from dictdumper.utilities.compat import NoneType, Self
from dictdumper.utilities.escape import ESCAPE_DCT
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.warnings import warn

__all__ = ['TOML']

#: A key TOML reads bare, which is written so.
_BARE = re.compile(r'[A-Za-z0-9_-]+', re.ASCII)
#: The shape ``isoformat()`` has for a date or a date-time, with a UTC offset
#: or without, its fields captured; ``_append_date`` writes text of this shape
#: bare where they are in range, which TOML reads as a date or a date-time.
_DATETIME = re.compile(r'(?P<year>\d{4})-(?P<month>\d\d)-(?P<day>\d\d)'
                       r'(?:T(?P<hour>\d\d):(?P<minute>\d\d):(?P<second>\d\d)(?:\.\d+)?'
                       r'(?:[+-](?P<offset_hour>\d\d):(?P<offset_minute>\d\d))?)?', re.ASCII)
#: The shape ``isoformat()`` has for a naive time, its fields captured;
#: ``_append_date`` writes text of this shape bare where they are in range,
#: which TOML reads as a time.
_TIME = re.compile(r'(?P<hour>\d\d):(?P<minute>\d\d):(?P<second>\d\d)(?:\.\d+)?', re.ASCII)
#: A surrogate, a high one directly before a low one included, which no TOML
#: string holds.
_SURROGATE = re.compile(r'[\ud800-\udfff]')


def _quote(value: object) -> str:
    """``value`` as a basic string.

    Args:
        value: object to quote, converted to :obj:`str` beforehand should it not
            be one already; a subclass of :obj:`str`, as ``value`` or as the text
            its ``str()`` returns, is read by its characters, whatever methods it
            overrides

    Returns:
        The text in quotes, a backslash, a quote and each character
        :meth:`str.isprintable` rejects escaped: by its
        :data:`~dictdumper.utilities.escape.ESCAPE_DCT` escape, such as ``\\t``,
        else ``\\uXXXX`` in the BMP or ``\\UXXXXXXXX`` past it.

    Warns:
        UnicodeWarning: ``value`` holds a surrogate, a high one directly
            before a low one included: each is written as the text of its
            ``\\uXXXX`` escape, and the warning names ``value`` and what it is
            written as.

    """
    text = str.__str__(value if isinstance(value, str) else str(value))
    safe, count = _SURROGATE.subn(lambda match: f'\\u{ord(match[0]):04x}', text)
    if count:
        warn(f'TOML text {text!r} holds a surrogate, written as {safe!r}')
    return '"' + ''.join([ESCAPE_DCT.get(char) or (char if char.isprintable() else
                                                   f'\\u{ord(char):04x}' if ord(char) <= 0xFFFF else
                                                   f'\\U{ord(char):08x}') for char in safe]) + '"'


def _key(value: object) -> str:
    """``value`` as a key: bare where TOML reads it so, else quoted.

    Args:
        value: key or block name, spelt as
            :func:`~dictdumper.utilities.spelling.spell` spells it

    Returns:
        The key as written.

    """
    text = spell(value)
    return text if _BARE.fullmatch(text) else _quote(text)


def _in_range(match: re.Match[str] | None) -> bool:
    """Whether each of the date, the time and the UTC offset ``match`` captures is in range.

    Args:
        match: match of ``_DATETIME`` or ``_TIME``, or :obj:`None`

    Returns:
        Whether :class:`datetime.date` and :class:`datetime.time` take the
        fields of its date and its time, which refuses hour 24 and second 60,
        and its offset is under 24 hours and 60 minutes; :obj:`False` for
        :obj:`None`.

    """
    if match is None:
        return False
    # NOTE: not fromisoformat(), which takes +05:60 on 3.11 and 24:00:00 on 3.15, both of which tomllib refuses (#599).
    fields = {name: int(text) for name, text in match.groupdict().items() if text is not None}
    try:
        if 'year' in fields:
            datetime.date(fields['year'], fields['month'], fields['day'])
        if 'hour' in fields:
            datetime.time(fields['hour'], fields['minute'], fields['second'])
    except ValueError:
        return False
    return fields.get('offset_hour', 0) < 24 and fields.get('offset_minute', 0) < 60


class _Names:
    """The names of the blocks a :class:`TOML` dumper writes, as keys, in the order written.

    No :obj:`dict`, :obj:`list` or :obj:`set`, so the snapshot
    :meth:`Dumper.__call__ <dictdumper.dumper.Dumper.__call__>` takes for each
    block keeps it rather than copying it; :meth:`TOML.__call__` drops what a
    failed block adds.

    """

    def __init__(self) -> None:
        self._keys: dict[str, None] = {}

    def __contains__(self, key: object) -> bool:
        return key in self._keys

    def __len__(self) -> int:
        return len(self._keys)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Names) and list(self._keys) == list(other._keys)

    def add(self, key: str) -> None:
        """Add ``key``, after the names already held."""
        self._keys[key] = None

    def trim(self, size: int) -> None:
        """Drop the names added after the first ``size``."""
        while len(self._keys) > size:
            self._keys.popitem()


class TOML(Dumper):
    """Dump TOML format file.

    .. code:: python

        >>> dumper = TOML(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Each block is a table of its own, ``[name]``, and the file has no head or
    tail, so a block never rewrites the tables before it. In a table, a
    :obj:`dict` is a sub-table and a :obj:`list` of them an array of tables,
    each written after the table's other keys, so it reads back after them; a
    :obj:`dict` in an array is an inline table.

    TOML has no null, so :obj:`None` is written as the record PLIST writes,
    ``{'type': 'NoneType', 'value': 'None'}``, as any other :obj:`dict` in its
    place is. Nor does it define a table or a key twice, so a block named as an
    earlier one is refused, and so is one holding two keys of one spelling in a
    table, such as ``1`` and ``'1'``. A surrogate, which no TOML string holds,
    is written as the text of its ``\\uXXXX`` escape, warning with
    :exc:`UnicodeWarning`, so a high surrogate directly before a low one is two
    escapes.

    .. versionadded:: 1.1.0

    .. versionchanged:: 1.1.2

       Warns with :exc:`UserWarning` on leaving out :obj:`None`, where it was
       silent (:issue:`623`).

    .. versionchanged:: 1.2.0

       Writes :obj:`None` as a ``NoneType`` record, with no warning, where it
       left out a key whose value is :obj:`None` and :obj:`None` in an array.
       Such a key is spelt and checked as any other, so ``{1: None, '1': 2}``
       raises :exc:`ValueError`, and one whose spelling raises refuses the
       block (:issue:`626`).

    .. versionremoved:: 1.2.0

       ``_append_null``, the writer of :obj:`None`, which wrote nothing; a
       subclass registering a type to it registers an encoder or another writer
       instead (:issue:`626`).

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['toml']:
        """File format of current dumper."""
        return 'toml'

    ##########################################################################
    # Type registry.
    ##########################################################################

    #: Entries this class registers, by type. :class:`frozendict` takes the
    #: :obj:`dict` writer on Python 3.15 and later, where the type is built in.
    #:
    #: .. versionchanged:: 1.2.0
    #:
    #:    Maps ``types.NoneType`` to
    #:    :func:`~dictdumper.toolkit.plist.encode_none`, where it named
    #:    ``_append_null`` (:issue:`626`).
    __type__ = {
        # string
        str: '_append_string',

        # date and time
        datetime.date: '_append_date',
        datetime.time: '_append_date',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # number
        int: '_append_number',
        float: '_append_number',

        # table
        dict: '_append_table',
        **dict.fromkeys(_FROZENDICT, '_append_table'),

        # array
        list: '_append_array',

        # record, as PLIST records it
        NoneType: encode_none,

        # records, of their text and hex digits, as JSON records them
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

        Raises:
            ValueError: an earlier block has the name, as spelt, or a table in
                the block holds two keys of one spelling

        .. versionchanged:: 1.1.2

           Warns on leaving out :obj:`None` (:issue:`623`).

        .. versionchanged:: 1.2.0

           Writes :obj:`None` as a record, with no warning, so a key whose
           value is :obj:`None` is checked as any other: ``{1: None, '1': 2}``
           raises :exc:`ValueError` (:issue:`626`).

        """
        key = _key(name)
        if key in self._names:
            raise ValueError(f'TOML defines a table once, and a block is named {key} already')
        self._names.add(key)
        self._path = [key]
        self._write_table(value, file, header='[{}]')

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: Names of the blocks written, as keys.
    _names: _Names
    #: Keys of the table being written, from its block's name.
    _path: list[str]

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init__(self, fname: str) -> None:
        """Initialise dumper.

        Args:
            fname: output file name

        """
        self._names = _Names()
        self._path = []
        super().__init__(fname)

    def __call__(self, value: dict[Any, Any], *, name: object = None) -> Self:
        """Dump a new block.

        Args:
            value: content to be dumped
            name: name of current content block

        Returns:
            The dumper itself, to support chain calling.

        Notes:
            A block that raises leaves no trace, its name included, as on
            :meth:`Dumper.__call__ <dictdumper.dumper.Dumper.__call__>`. That
            restores the instance attributes without copying the object that
            holds the names written, so this drops the failed block's name from
            it.

        .. versionchanged:: 1.1.2

           Takes time independent of how many blocks were dumped before it,
           where each call took time linear in their number (:issue:`624`).

        """
        size = len(self._names)
        try:
            return super().__call__(value, name=name)
        except BaseException:
            self._names.trim(size)
            raise

    ##########################################################################
    # Utilities.
    ##########################################################################

    def _write_table(self, value: dict[Any, Any], file: TextIO, *, header: str) -> None:
        """Write a table: its header, its other keys, then its sub-tables and arrays of tables.

        Args:
            value: content to be dumped
            file: text stream the block goes to
            header: the header's form, ``[{}]`` or ``[[{}]]``, filled with the
                keys ``_path`` holds

        Raises:
            ValueError: the table holds two keys of one spelling

        """
        gap = '\n' if file.tell() else ''
        file.write(f'{gap}{header.format(".".join(self._path))}\n')
        later: list[tuple[str, str, list[Any]]] = []
        for key, text, writer in self._entries(value):
            if writer == self._append_array:
                items = self._items(text)
                if items and all(item_writer == self._append_table for _, item_writer in items):
                    later.append((key, '[[{}]]', [item for item, _ in items]))
                    continue
                text, writer = items, self._write_array
            if writer == self._append_table:
                later.append((key, '[{}]', [text]))
                continue
            file.write(f'{key} =')
            writer(text, file)
            file.write('\n')
        for key, form, tables in later:
            self._path.append(key)
            for table in tables:
                self._write_table(table, file, header=form)
            self._path.pop()

    def _entries(self, value: dict[Any, Any]) -> list[tuple[str, Any, _Writer]]:
        """The keys of a table, each with its value encoded and its writer.

        Args:
            value: content to be dumped

        Returns:
            Each key, as written, its encoded value and its writer.

        Raises:
            ValueError: the table holds two keys of one spelling

        .. versionchanged:: 1.2.0

           Keeps a key whose value is :obj:`None`, as a record, where it left
           the key out (:issue:`626`).

        """
        entries, keys = [], set()
        for item, text in value.items():
            encoded, writer = self.encode(text)
            key = _key(item)
            if key in keys:
                raise ValueError(f'TOML defines a key once, and the table holds {key} already')
            keys.add(key)
            entries.append((key, encoded, writer))
        return entries

    def _items(self, value: list[Any]) -> list[tuple[Any, _Writer]]:
        """The items of an array, each encoded, with its writer.

        Args:
            value: content to be dumped

        Returns:
            Each item, encoded, and its writer.

        .. versionchanged:: 1.2.0

           Keeps :obj:`None`, as a record, where it left it out (:issue:`626`).

        """
        return [self.encode(item) for item in value]

    def _write_array(self, items: list[tuple[Any, _Writer]], file: TextIO) -> None:
        """Write an inline array of the items :meth:`_items` gives.

        Args:
            items: encoded items, each with its writer
            file: text stream the block goes to

        """
        file.write(' [')
        for index, (item, writer) in enumerate(items):
            file.write(',' if index else '')
            writer(item, file)
        file.write(' ]' if items else ']')

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_table(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write table contents, as an inline table.

        A table's own :obj:`dict` is a sub-table instead, which
        :meth:`_write_table` writes.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(' {')
        entries = self._entries(value)
        for index, (key, text, writer) in enumerate(entries):
            file.write(f'{"," if index else ""} {key} =')
            writer(text, file)
        file.write(' }' if entries else '}')

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents, as an inline array.

        A table's own :obj:`list` of tables is an array of tables instead, which
        :meth:`_write_table` writes.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        self._write_array(self._items(value), file)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(f' {_quote(value)}')

    def _append_date(self, value: datetime.date | datetime.time, file: TextIO) -> None:
        """Call this function to write date and time contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            The ``isoformat()`` is written as it is where it has the shape
            ``isoformat()`` has for a date, a naive time or a date-time, each
            field in range, which TOML reads as one, an aware date-time as an
            offset date-time and a naive one as a local date-time. Other text is
            quoted as a string, as for an aware time, an offset of a fraction of
            a minute, a subclass's ``2021-02-29``, or its ``2020-01-31 20:15:10``,
            which TOML would read as a date-time.

        """
        text = value.isoformat()
        text = str.__str__(text if isinstance(text, str) else str(text))
        bare = _in_range(_DATETIME.fullmatch(text) or _TIME.fullmatch(text))
        file.write(f' {text}' if bare else f' {_quote(text)}')

    def _append_number(self, value: int | float, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A NaN or infinite :obj:`float` is ``nan``, ``inf`` or ``-inf``, as
            :func:`~dictdumper.utilities.spelling.spell` spells it.

        """
        file.write(f' {spell(value)}')

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(' true' if value else ' false')
