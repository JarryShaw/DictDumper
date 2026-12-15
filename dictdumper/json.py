"""JSON Dumper
=================

:mod:`dictdumper.json` contains :class:`~dictdumper.json.JSON`
only, which dumps a JavaScript object notation (JSON) file.
Usage sample is described as below.

.. code:: python

    >>> dumper = JSON(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""
import collections
import datetime
import math
import os
import string
from typing import Any, Literal, TextIO

from dictdumper.dumper import Dumper

__all__ = ['JSON']

#: JSON head string.
_HEADER_START = '{\n'

#: JSON tail string.
_HEADER_END = '\n}'

#: Mapping for escaping special characters (c.f. :data:`json.encoder.ESCAPE_DCT`).
ESCAPE_DCT = {
    '\\': '\\\\',
    '"': '\\"',
    '\b': '\\b',
    '\f': '\\f',
    '\n': '\\n',
    '\r': '\\r',
    '\t': '\\t',
    '\x0b': '\\u000b',
}


def encode_string(value: object) -> str:
    """Escape ``value`` for use as the body of a JSON string.

    Args:
        value: object to escape, converted to :obj:`str` beforehand
            should it not be one already

    Returns:
        The escaped text, *without* the enclosing quotation marks.

    Notes:
        Both mapping keys and string values are escaped through this function,
        so that a key is always written exactly as the string beside it would
        be. Characters outside :data:`string.printable` are emitted as ``\\uXXXX``
        escape sequences, which keeps the output pure ASCII; one above U+FFFF
        takes two, its UTF-16 surrogate pair, as :func:`json.dumps` writes it.

    """
    text = ''
    for char in value if isinstance(value, str) else str(value):
        if char in string.printable:
            temp = ESCAPE_DCT.get(char, char)
        elif (code := ord(char)) > 0xFFFF:
            # NOTE: RFC 8259 section 7 escapes a non-BMP character as its UTF-16 surrogate pair (#137).
            code -= 0x10000
            temp = f'\\u{0xD800 | (code >> 10):04x}\\u{0xDC00 | (code & 0x3FF):04x}'
        else:
            temp = f'\\u{code:04x}'
        text += temp
    return text


class JSON(Dumper):
    """Dump JavaScript object notation (JSON) format file.

    .. code:: python

        >>> dumper = JSON(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: :data:`~dictdumper.json._HEADER_START`
        _hend: :data:`~dictdumper.json._HEADER_END`
        _vctr: value counter dict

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

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['json']:
        """File format of current dumper."""
        return 'json'

    ##########################################################################
    # Type codes.
    ##########################################################################

    #: Type codes.
    __type__ = (
        # string
        (str, 'string'),

        # date
        (datetime.date, 'date'),
        (datetime.datetime, 'date'),
        (datetime.time, 'date'),

        # bool
        (bool, 'bool'),

        # number
        (int, 'number'),
        (float, 'number'),

        # object
        (dict, 'object'),

        # array
        (list, 'array'),

        # null
        (type(None), 'null'),
    )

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

    def __init__(self, fname: str, **kwargs: Any) -> None:
        """Initialise dumper.

        Args:
            fname: output file name
            **kwargs: addition keyword arguments for initialisation

        """
        super().__init__(fname, **kwargs)
        self._vctr = collections.defaultdict(int)  # value counter dict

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
            The function will by default converts :obj:`bytearray`,
            :obj:`memoryview`, :obj:`tuple`, :obj:`set`, :obj:`frozenset` to
            JSON serialisable data.

        """
        if isinstance(o, (bytes, bytearray)):
            return self.make_object(o, o.decode(errors='replace'), hex=o.hex())
        if isinstance(o, memoryview):
            tobytes = o.tobytes()
            return self.make_object(o, tobytes.decode(errors='replace'), hex=tobytes.hex())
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
        cmma = ',\n' if self._vctr[self._tctr] else ''
        keys = f'{cmma}{tabs}"{encode_string(name)}": '

        file.seek(self._sptr, os.SEEK_SET)
        file.write(keys)

        self._vctr[self._tctr] += 1
        self._append_object(value, file)

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_object(self, value: dict[str, Any], file: TextIO) -> None:
        """Call this function to write object contents.

        Args:
            value: content to be dumped
            file: output file

        """
        labs = '{'
        file.write(labs)
        self._tctr += 1

        for (item, text) in value.items():
            tabs = '\t' * self._tctr
            cmma = ',' if self._vctr[self._tctr] else ''
            keys = f'{cmma}\n{tabs}"{encode_string(item)}": '
            file.write(keys)

            self._vctr[self._tctr] += 1

            enc_text = self._encode_value(text)
            func = self._encode_func(enc_text)
            func(enc_text, file)

        self._vctr[self._tctr] = 0
        self._tctr -= 1
        tabs = '\t' * self._tctr
        labs = f'\n{tabs}}}'
        file.write(labs)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: output file

        """
        val_list = [self._encode_value(item) for item in value]
        mul_line = False
        for item in val_list:
            if isinstance(item, dict):
                mul_line = True
                break

        labs = '[\n' if mul_line else '[ '
        file.write(labs)

        self._tctr += 1

        tabs = '\t' * self._tctr
        for item in val_list:
            if self._vctr[self._tctr]:
                file.write(',\n' if mul_line else ', ')
            if mul_line:
                file.write(tabs)

            self._vctr[self._tctr] += 1

            func = self._encode_func(item)
            func(item, file)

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
            file: output file

        """
        labs = f'"{encode_string(value)}"'
        file.write(labs)

    def _append_date(self, value: datetime.date | datetime.time, file: TextIO) -> None:
        """Call this function to write date contents.

        Args:
            value: content to be dumped
            file: output file

        """
        text = value.isoformat()
        labs = f'"{text}"'
        file.write(labs)

    def _append_number(self, value: int | float, file: TextIO) -> None:
        """Call this function to write number contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if math.isnan(value):
            text = self.make_object(value, None, number=str(value).replace('nan', 'NaN'))
            self._append_object(text, file)
        elif math.isinf(value):
            text = self.make_object(value, None, number=str(value).replace('inf', 'Infinity'))
            self._append_object(text, file)
        else:
            labs = str(value)
            file.write(labs)

    def _append_bool(self, value: bool, file: TextIO) -> None:
        """Call this function to write bool contents.

        Args:
            value: content to be dumped
            file: output file

        """
        labs = 'true' if value else 'false'
        file.write(labs)

    def _append_null(self, value: None, file: TextIO) -> None:  # pylint: disable=unused-argument
        """Call this function to write null contents.

        Args:
            value: content to be dumped
            file: output file

        """
        labs = 'null'
        file.write(labs)
