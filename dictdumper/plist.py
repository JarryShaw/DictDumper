"""PLIST Dumper
==================

:mod:`dictdumper.plist` contains :class:`~dictdumper.plist.PLIST`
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
import inspect
import os
import re
import warnings
from typing import Any, Literal, TextIO
from xml.sax.saxutils import escape  # nosec: B406 # escape() quotes text and parses no XML

from dictdumper.xml import XML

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

#: Code points outside the ``Char`` production of XML 1.0, which neither a
#: ``<string>`` nor a ``<key>`` can carry: C0 controls but tab, line feed and
#: carriage return, surrogates, U+FFFE and U+FFFF.
_XML_FORBIDDEN = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def encode_xml(value: object) -> str:
    """Escape ``value`` for use as XML character data.

    Args:
        value: object to escape, converted to :obj:`str` beforehand
            should it not be one already

    Returns:
        The escaped text, with ``&``, ``<`` and ``>`` replaced by the
        corresponding XML entity references.

    Notes:
        Both mapping keys and string values are escaped through this function,
        so that a key XML can carry is written exactly as the string beside it
        would be.

    """
    return escape(value if isinstance(value, str) else str(value))


def _escape_key(value: object) -> str:
    """Escape ``value`` for use as the text of a ``<key>``.

    Args:
        value: mapping key or block name, converted to :obj:`str` beforehand
            should it not be one already

    Returns:
        The text :func:`encode_xml` returns, after each code point XML 1.0
        forbids is replaced by its ``\\uXXXX`` escape.

    Warns:
        UnicodeWarning: ``value`` holds such a code point; the warning names
            ``value`` and its escape.

    Notes:
        A ``<key>`` cannot be ``<data>``, so the key loads back spelt with the
        escapes, and can collide with a key already spelt that way.

    """
    text = value if isinstance(value, str) else str(value)
    safe, count = _XML_FORBIDDEN.subn(lambda match: f'\\u{ord(match.group()):04x}', text)
    if count:
        _warn(f'PLIST key {text!r} holds a code point XML 1.0 forbids, written as {safe!r}')
    return encode_xml(safe)


def _warn(message: str) -> None:
    """Issue ``message`` as a :exc:`UnicodeWarning` from the first caller outside :mod:`dictdumper`.

    Args:
        message: warning message

    Notes:
        The call depth grows with nesting, so no fixed ``stacklevel`` fits.

    """
    level, frame = 1, inspect.currentframe()
    while frame is not None and frame.f_globals.get('__name__', '').partition('.')[0] == 'dictdumper':
        level, frame = level + 1, frame.f_back
    warnings.warn(message, UnicodeWarning, stacklevel=level)


def _format_date(value: datetime.date) -> str:
    """Render ``value`` in the property list ``<date>`` format.

    Args:
        value: date to render

    Returns:
        The date as ``YYYY-MM-DDThh:mm:ssZ``.

    Notes:
        The format carries whole seconds only, so microseconds on ``value`` are
        discarded; this is the same rendering :func:`plistlib.dump` produces.
        A :obj:`datetime.date` has no time of day and is rendered at midnight.

        The fields are formatted rather than passed through
        :meth:`~datetime.date.strftime` because ``%Y`` is not guaranteed to be
        zero padded, and the reader requires a four digit year.

    """
    if isinstance(value, datetime.datetime):
        clock = (value.hour, value.minute, value.second)
    else:
        clock = (0, 0, 0)
    hour, minute, second = clock
    return f'{value.year:04d}-{value.month:02d}-{value.day:02d}T{hour:02d}:{minute:02d}:{second:02d}Z'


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
        _hsrt: start string (:data:`~dictdumper.plist._HEADER_START`)
        _hend: end string (:data:`~dictdumper.plist._HEADER_END`)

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

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['plist']:
        """File format of current dumper."""
        return 'plist'

    ##########################################################################
    # Type codes.
    ##########################################################################

    #: Type codes.
    __type__ = (
        # string
        (str, 'string'),

        # bool
        (bool, 'bool'),

        # dict
        (dict, 'dict'),

        # date
        (datetime.date, 'date'),
        (datetime.datetime, 'date'),

        # integer
        (int, 'integer'),

        # real
        (float, 'real'),

        # data
        (bytes, 'data'),

        # array
        (list, 'array'),
    )

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: PLIST head string.
    _hsrt = _HEADER_START
    #: PLIST tail string.
    _hend = _HEADER_END

    ##########################################################################
    # Utilities.
    ##########################################################################

    def _encode_value(self, o: Any) -> Any:
        """Check content type for function call.

        Args:
            o: object to convert

        Returns:
            The converted object.

        See Also:
            The function is a direct wrapper for :meth:`~dictdumper.dumper.Dumper.object_hook`.

        Notes:
            The function will by default converts :obj:`bytearray`, ``None``,
            :obj:`memoryview`, :obj:`tuple`, :obj:`set`, :obj:`frozenset` to
            PLIST serialisable data.

        """
        if o is None:
            return self.make_object(o, 'None')
        if isinstance(o, bytearray):
            return self.make_object(o, bytes(o))
        if isinstance(o, memoryview):
            return self.make_object(o, o.tobytes())
        if isinstance(o, (tuple, set, frozenset)):
            return self.make_object(o, list(o))
        return self.object_hook(o)

    def _append_value(self, value: dict[str, Any], file: TextIO, name: str | None) -> None:
        """Call this function to write contents.

        Args:
            value: content to be dumped
            file: output file
            name: name of current content block

        """
        tabs = '\t' * self._tctr
        keys = f'{tabs}<key>{_escape_key(name)}</key>\n'

        file.seek(self._sptr, os.SEEK_SET)
        file.write(keys)

        self._append_dict(value, file)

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
            keys = f'{tabs}<key>{_escape_key(item)}</key>\n'
            file.write(keys)

            enc_text = self._encode_value(text)
            func = self._encode_func(enc_text)
            func(enc_text, file)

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
            enc_text = self._encode_value(item)
            func = self._encode_func(enc_text)
            func(enc_text, file)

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
        if _XML_FORBIDDEN.search(value) is not None:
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
        text = _format_date(value)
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
