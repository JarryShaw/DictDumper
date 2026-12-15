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
import base64
import datetime
import os
from typing import Any, Callable, Literal, TextIO

from dictdumper.formats.xml import XML
from dictdumper.toolkit.plist import encode_buffer, encode_none
from dictdumper.utilities.datetime import format_date
from dictdumper.utilities.escape import XML_FORBIDDEN, encode_xml, escape_key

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

#: Each type's own spelling, which a subclass's ``str()`` may differ from;
#: :obj:`bool` comes before :obj:`int`, its base.
_SPELLINGS: tuple[tuple[type, Callable[[Any], str]], ...] = (
    (bool, bool.__repr__), (str, str.__str__), (int, int.__repr__),
    (float, float.__repr__), (complex, complex.__repr__),
)


def _text(value: object) -> str:
    """The text PLIST writes for ``value`` as a number, a key or a block name.

    Args:
        value: object to write

    Returns:
        A :obj:`str`'s characters, a number's :func:`repr` by its type, which
        :mod:`plistlib` reads back, else ``str(value)``.

    Notes:
        A subclass's own ``str()`` may differ: an enum mixing in :obj:`str`,
        :obj:`int`, :obj:`float` or :obj:`complex` gives the member's name
        (:issue:`248`).

    """
    return next((spell for kind, spell in _SPELLINGS if isinstance(value, kind)), str)(value)


class PLIST(XML):
    """Dump Apple property list (PLIST) format file.

    .. code:: python

        >>> dumper = PLIST(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: start string (:data:`~dictdumper.formats.plist._HEADER_START`)
        _hend: end string (:data:`~dictdumper.formats.plist._HEADER_END`)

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

    .. versionchanged:: 0.6.0

       Writes :obj:`bytearray` and :obj:`memoryview` as data, and :obj:`range`,
       :obj:`set` and :obj:`frozenset` as arrays.

    .. versionchanged:: 0.8.0

       Writes :obj:`bytearray`, :obj:`memoryview`, :obj:`tuple`, :obj:`set` and
       :obj:`frozenset` as :meth:`~dictdumper.dumper.Dumper.make_object`
       objects; a :obj:`range` raises
       :exc:`~dictdumper.utilities.exceptions.DumperError`.

    .. versionchanged:: 1.0.0

       Writes :class:`datetime.time`, :obj:`complex`, :class:`decimal.Decimal`
       and the other types :attr:`Dumper.__type__ <dictdumper.dumper.Dumper.__type__>`
       holds a record for as that record (:issue:`151`).

       Writes a subclass of :obj:`int` or :obj:`float`, such as a member of an
       enum mixing one in, as its number: as a value, a key at any depth and a
       block name, and a :obj:`complex` one as a key or a block name. It was
       written by its own ``str()``, the member's name for an enum, which
       :mod:`plistlib` cannot read as a value (:issue:`248`).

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
    __type__ = {
        # string
        str: '_append_string',

        # bool, its own entry so that an int one never takes it
        bool: '_append_bool',

        # dict
        dict: '_append_dict',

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
        type(None): encode_none,
        bytearray: encode_buffer,
        memoryview: encode_buffer,
    }

    ##########################################################################
    # Methods.
    ##########################################################################

    def write_block(self, value: dict[str, Any], file: TextIO, *, name: str | None) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: output file
            name: name of current content block

        .. versionadded:: 1.0.0

        """
        tabs = '\t' * self._tctr
        keys = f'{tabs}<key>{escape_key(_text(name))}</key>\n'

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

    def _append_dict(self, value: dict[str, Any], file: TextIO) -> None:
        """Call this function to write dict contents.

        Args:
            value: content to be dumped
            file: output file

        """
        tabs = '\t' * self._tctr
        labs = f'{tabs}<dict>\n'
        file.write(labs)
        self._tctr += 1

        for (item, text) in value.items():
            tabs = '\t' * self._tctr
            keys = f'{tabs}<key>{escape_key(_text(item))}</key>\n'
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
            file: output file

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
            file: output file

        Notes:
            A string holding a code point XML 1.0 forbids is written as
            ``<data>``, its UTF-8 encoding, since a ``<string>`` cannot carry
            it; a surrogate is encoded with the ``surrogatepass`` handler.

        """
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
            file: output file

        """
        # binascii.b2a_base64(value) -> plistlib.Data
        # binascii.a2b_base64(Data) -> value(bytes)

        tabs = '\t' * self._tctr
        text = base64.b64encode(value).decode()
        labs = f'{tabs}<data>{text}</data>\n'
        file.write(labs)

    def _append_date(self, value: datetime.date, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: output file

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
            file: output file

        """
        text = _text(value)
        tabs = '\t' * self._tctr
        labs = f'{tabs}<integer>{text}</integer>\n'
        file.write(labs)

    def _append_real(self, value: float, file: TextIO) -> None:
        """Call this function to write real contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = _text(value)
        tabs = '\t' * self._tctr
        labs = f'{tabs}<real>{text}</real>\n'
        file.write(labs)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: output file

        """
        tabs = '\t' * self._tctr
        text = '<true/>' if value else '<false/>'
        labs = f'{tabs}{text}\n'
        file.write(labs)
