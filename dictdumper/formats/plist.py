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
from typing import Any, Literal, TextIO

from dictdumper.formats.xml import XML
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


def _encode_none(o: None) -> dict[str, Any]:
    """Record ``None``, which a property list has no element for.

    Args:
        o: ``None``

    Returns:
        The :meth:`~dictdumper.dumper.Dumper.make_object` record.

    """
    return XML.make_object(o, 'None')


def _encode_buffer(o: bytearray | memoryview) -> dict[str, Any]:
    """Record ``o``'s type and its data, as :obj:`bytes`.

    Args:
        o: object to encode

    Returns:
        The :meth:`~dictdumper.dumper.Dumper.make_object` record.

    """
    return XML.make_object(o, bytes(o))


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
        type(None): _encode_none,
        bytearray: _encode_buffer,
        memoryview: _encode_buffer,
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
        keys = f'{tabs}<key>{escape_key(name)}</key>\n'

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
            keys = f'{tabs}<key>{escape_key(item)}</key>\n'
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
        tabs = '\t' * self._tctr
        labs = f'{tabs}<integer>{value}</integer>\n'
        file.write(labs)

    def _append_real(self, value: float, file: TextIO) -> None:
        """Call this function to write real contents.

        Args:
            value: content to be dumped
            file: output file

        """
        tabs = '\t' * self._tctr
        labs = f'{tabs}<real>{value}</real>\n'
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
