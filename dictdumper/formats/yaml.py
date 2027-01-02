"""YAML Dumper
=================

:mod:`dictdumper.formats.yaml` contains :class:`~dictdumper.formats.yaml.YAML`
only, which dumps a YAML stream, a document per block. Usage sample is described
as below.

.. code:: python

    >>> dumper = YAML(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""

from __future__ import annotations

import base64
import datetime
import math
import re
from typing import Any, Literal, TextIO

from dictdumper.dumper import _FROZENDICT, Dumper
from dictdumper.toolkit.plist import encode_buffer
from dictdumper.utilities.compat import NoneType, exact_bytes
from dictdumper.utilities.escape import ESCAPE_DCT
from dictdumper.utilities.spelling import spell
from dictdumper.utilities.warnings import warn

__all__ = ['YAML']

#: The shape ``isoformat()`` has for a date or a date-time, with a fraction and
#: a UTC offset or without, its fields captured; ``_append_date`` writes text of
#: this shape bare where they are in range, which YAML 1.1 reads as a timestamp.
_TIMESTAMP = re.compile(r'(?P<year>\d{4})-(?P<month>\d\d)-(?P<day>\d\d)'
                        r'(?:T(?P<hour>\d\d):(?P<minute>\d\d):(?P<second>\d\d)(?:\.\d+)?'
                        r'(?:[+-](?P<offset_hour>\d\d):(?P<offset_minute>\d\d))?)?', re.ASCII)
#: The most characters YAML reads as an implicit key, its quotes and escapes
#: included.
_IMPLICIT = 1024
#: A surrogate, a high one directly before a low one included, which YAML's
#: character set leaves out, so libyaml refuses its escape.
_SURROGATE = re.compile(r'[\ud800-\udfff]')


def _quote(value: object) -> str:
    """``value`` as a double-quoted scalar, which YAML reads as a string whatever its text.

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
        warn(f'YAML text {text!r} holds a surrogate, written as {safe!r}')
    return '"' + ''.join([ESCAPE_DCT.get(char) or (char if char.isprintable() else
                                                   f'\\u{ord(char):04x}' if ord(char) <= 0xFFFF else
                                                   f'\\U{ord(char):08x}') for char in safe]) + '"'


def _in_range(match: re.Match[str] | None) -> bool:
    """Whether each of the date, the time and the UTC offset ``match`` captures is in range.

    Args:
        match: match of ``_TIMESTAMP``, or :obj:`None`

    Returns:
        Whether :class:`datetime.date` and :class:`datetime.time` take the
        fields of its date and its time, which refuses hour 24 and second 60,
        and its offset is under 24 hours and 60 minutes; :obj:`False` for
        :obj:`None`.

    """
    if match is None:
        return False
    # NOTE: not fromisoformat(), which takes T24:00:00 on 3.15, which PyYAML refuses, and +05:60 on 3.11, which
    # PyYAML reads as +06:00 (#599).
    fields = {name: int(text) for name, text in match.groupdict().items() if text is not None}
    try:
        datetime.date(fields['year'], fields['month'], fields['day'])
        if 'hour' in fields:
            datetime.time(fields['hour'], fields['minute'], fields['second'])
    except ValueError:
        return False
    return fields.get('offset_hour', 0) < 24 and fields.get('offset_minute', 0) < 60


class YAML(Dumper):
    """Dump YAML format file.

    .. code:: python

        >>> dumper = YAML(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Each block is a document of its own, ``---`` and then a mapping of its
    ``name`` and its ``value``. The stream has no head or tail, so a block never
    rewrites the documents before it, but a document cut short can still load,
    as other data than the block written.

    Every string, key and block name is double-quoted, so YAML reads it back as
    a string, whatever its text; a key or a block name of another type is written
    as the text :func:`~dictdumper.utilities.spelling.spell` gives it. A key
    whose quoted text is longer than 1024 characters, the most YAML reads as an
    implicit key, is written as an explicit key, ``? "key"`` and then ``: value``
    on the next row, as PyYAML's emitter writes a long key. A surrogate, whose
    escape libyaml refuses, is written as the text of its ``\\uXXXX`` escape,
    warning with :exc:`UnicodeWarning`, so a high surrogate directly before a
    low one is two escapes.

    .. versionadded:: 1.1.0

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['yaml']:
        """File format of current dumper."""
        return 'yaml'

    ##########################################################################
    # Type registry.
    ##########################################################################

    #: Entries this class registers, by type. :class:`frozendict` takes the
    #: :obj:`dict` writer on Python 3.15 and later, where the type is built in.
    __type__ = {
        # string
        str: '_append_string',

        # timestamp
        datetime.date: '_append_date',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # number
        int: '_append_number',
        float: '_append_number',

        # mapping
        dict: '_append_mapping',
        **dict.fromkeys(_FROZENDICT, '_append_mapping'),

        # sequence
        list: '_append_sequence',

        # null
        NoneType: '_append_null',

        # binary
        bytes: '_append_binary',

        # records, of their data as bytes, as PLIST records them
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

        """
        file.write(f'---\nname: {_quote(spell(name))}\nvalue:')
        self._append_mapping(value, file)
        file.write('\n')

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: Whether the next mapping or sequence starts on the row of the ``-`` it
    #: is an item of.
    _hang: bool = False

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_mapping(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write mapping contents, a key to a row.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A key whose quoted text is longer than 1024 characters is an
            explicit key: ``? "key"``, then ``:`` and the value on the next
            row, at the same indent.

        """
        hang, self._hang = self._hang, False
        rows = 0
        for item, text in value.items():
            indent = f'\n{"  " * self._tctr}'
            key = _quote(spell(item))
            file.write(' ' if hang and not rows else indent)
            # NOTE: YAML reads no implicit key past 1024 characters, so a longer one is explicit, as PyYAML's emitter
            # writes one past 128 (#576).
            file.write(f'{key}:' if len(key) <= _IMPLICIT else f'? {key}{indent}:')
            rows += 1
            self._tctr += 1
            self.write(text, file)
            self._tctr -= 1
        if not rows:
            file.write(' {}')

    def _append_sequence(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write sequence contents, an item to a row.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        hang, self._hang = self._hang, False
        rows = 0
        for item in value:
            file.write(' -' if hang and not rows else f'\n{"  " * self._tctr}-')
            rows += 1
            self._tctr += 1
            self._hang = True
            self.write(item, file)
            self._hang = False
            self._tctr -= 1
        if not rows:
            file.write(' []')

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(f' {_quote(value)}')

    def _append_date(self, value: datetime.date, file: TextIO) -> None:
        """Call this function to write timestamp contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            The ``isoformat()`` is written as it is where it has the shape
            ``isoformat()`` has for a date or a date-time, each field in range,
            which YAML reads as a timestamp. Other text is quoted as a string,
            as for an offset of a fraction of a minute, a subclass's
            ``2021-02-29``, or its ``2020-01-31 20:15:10``, which YAML would read
            as a timestamp.

        """
        text = value.isoformat()
        text = str.__str__(text if isinstance(text, str) else str(text))
        file.write(f' {text}' if _in_range(_TIMESTAMP.fullmatch(text)) else f' {_quote(text)}')

    def _append_number(self, value: int | float, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A NaN or infinite :obj:`float` is ``.nan``, ``.inf`` or ``-.inf``,
            and a finite one in an exponent's form gains a ``.0``, as ``1.0e-07``,
            which YAML 1.1 needs to read it as a number.

        """
        text = spell(value)
        if isinstance(value, int):
            pass
        elif math.isnan(value):
            text = '.nan'
        elif math.isinf(value):
            text = text.replace('inf', '.inf')
        elif 'e' in text and '.' not in text:
            text = text.replace('e', '.0e')
        file.write(f' {text}')

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(' true' if value else ' false')

    def _append_null(self, value: None, file: TextIO) -> None:  # pylint: disable=unused-argument
        """Call this function to write null contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write(' null')

    def _append_binary(self, value: bytes, file: TextIO) -> None:
        """Call this function to write binary contents, as Base64.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        Notes:
            A :obj:`bytes` or :obj:`bytearray` is written by its bytes, whatever
            methods a subclass of one overrides, and a value of another type a
            subclass registers here by its buffer. Python 3.11 reads no
            ``__buffer__`` a class defines (:pep:`688`), so there such a value
            whose only buffer that is raises :exc:`TypeError`, and one whose base
            has a buffer, such as an :class:`array.array` subclass, is read by the
            base's; 3.12 and later read the ``__buffer__``, though PyPy 3.12, like
            3.11, reads an :class:`array.array` subclass by the array's own buffer.

        """
        # NOTE: a bytes or bytearray subclass is written by its bytes, never through a hook it overrides, as PLIST
        # writes one (#478, #490).
        if isinstance(value, bytes):
            value = exact_bytes(value)
        elif isinstance(value, bytearray):
            value = bytes(bytearray.copy(value))
        else:
            value = bytes(memoryview(value))
        file.write(f' !!binary "{base64.b64encode(value).decode()}"')
