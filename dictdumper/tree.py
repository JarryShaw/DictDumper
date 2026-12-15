"""Tree-View Dumper
======================

:mod:`dictdumper.tree` contains :class:`~dictdumper.tree.Tree`
only, which dumps a tree-view text (TXT) format file. Usage
sample is described as below.

.. code:: python

    >>> dumper = Tree(filename)
    >>> dumper(content_dict_1, name=contentname_1)
    >>> dumper(content_dict_2, name=contentname_2)
    ............

"""
import contextlib
import datetime
import math
import os
import textwrap
from typing import Any, Iterator, Literal, TextIO

from dictdumper.dumper import Dumper

__all__ = ['Tree']

# headers
#: Tree-view head string.
_HEADER_START = ''  # head
#: Tree-view tail string.
_HEADER_END = ''    # tail

# templates
#: Branch template
_TEMP_BRANCH = '  |   '  # branch
#: Spaces template
_TEMP_SPACES = '      '  # spaces


@contextlib.contextmanager
def indent(ctx: list[str], branch: bool = True) -> Iterator[None]:
    """Indentation context.

    Args:
        ctx: indentation context
        branch: if ``True`` push the branch template
            (:data:`~dictdumper.tree._TEMP_BRANCH`) to the context, else push
            the spaces template (:data:`~dictdumper.tree._TEMP_SPACES`)

    Yields:
        ``None``, while the template is pushed to the context.

    """
    if branch:
        ctx.append(_TEMP_BRANCH)
    else:
        ctx.append(_TEMP_SPACES)
    yield
    ctx.pop()


class Tree(Dumper):
    """Dump a tree-view text (TXT) format file.

    .. code:: python

        >>> dumper = Tree(filename)
        >>> dumper(content_dict_1, name=contentname_1)
        >>> dumper(content_dict_2, name=contentname_2)
        ............


    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: start string (:data:`~dictdumper.tree._HEADER_START`)
        _hend: end string (:data:`~dictdumper.tree._HEADER_END`)
        _bctx: blank branch (indentation) context record
        _nctr: branch number counter

    .. note::

        Terminology:

        .. code::

            value   ::=  branch | array | string | number | bool | N/A
            string
            |-- string
            |     |-- string -> value
            |     |-- string
            |     |     |-- string -> value
            |     |     |-- string -> value
            |     |-- string -> value
            |     |-- string -> value
            |           |-- string -> value
            |           |-- string -> value
            |-- string -> value, value, value
            |-- string -> True
            |-- string -> False
            |-- string -> N/A
            |-- string -> value
            |-- string -> value

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['txt']:
        """File format of current dumper."""
        return 'txt'

    ##########################################################################
    # Type codes.
    ##########################################################################

    #: Type codes.
    __type__ = (
        # string
        (str, 'string'),

        # bool
        (bool, 'bool'),

        # branch
        (dict, 'branch'),

        # none
        (type(None), 'none'),

        # date
        (datetime.date, 'date'),
        (datetime.datetime, 'date'),
        (datetime.time, 'date'),

        # number
        (int, 'number'),
        (float, 'number'),
        (complex, 'number'),

        # bytes
        (bytes, 'bytes'),

        # array
        (list, 'array'),
    )

    ##########################################################################
    # Methods.
    ##########################################################################

    @staticmethod
    def check_newline(value: Any) -> bool:
        """Check if newline is needed.

        Args:
            value: value to check if new line is needed

        Returns:
            If newline is needed.

        Notes:
            Newline is needed if

            1. ``value`` is a :obj:`dict`
            2. ``value`` is string (:obj:`str`) and its length is greater than
               32 distinct characters
            3. ``value`` is bytestring (:obj:`bytes`) and the length of its hex
               representation is greater than 40 distinct characters

        """
        if isinstance(value, dict):
            return True
        if isinstance(value, str):
            return len(value) > 40
        if isinstance(value, bytes):
            return len(value.hex()) > 32
        return False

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
    # Utilities.
    ##########################################################################

    def _encode_value(self, o: Any) -> Any:
        """Convert content for function call.

        Args:
            o: object to convert

        Returns:
            The converted object.

        See Also:
            The function is a direct wrapper for :meth:`~dictdumper.dumper.Dumper.object_hook`.

        Notes:
            The function will by default converts :obj:`bytearray`,
            :obj:`memoryview`, :obj:`tuple`, :obj:`set`, :obj:`frozenset` to
            tree-view represetable data.

        """
        if isinstance(o, bytearray):
            return self.make_object(o, bytes(o), text=o.decode(errors='replace'))
        if isinstance(o, memoryview):
            tobytes = o.tobytes()
            return self.make_object(o, tobytes, text=tobytes.decode(errors='replace'))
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
        file.seek(self._sptr, os.SEEK_SET)
        if self._nctr > 0:
            file.write('\n')
        file.write(name)  # type: ignore[arg-type]  # NOTE: None raises TypeError (#139).

        self._bctx = []  # blank branch indent context
        self._append_branch(value, file)

        self._nctr += 1
        file.write('\n')

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_branch(self, value: dict[str, Any], file: TextIO) -> None:
        """Call this function to write branch contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            file.write(' ')
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, (item, text)) in enumerate(value.items(), start=1):
            file.write('\n' + ''.join(self._bctx))
            file.write(f'  |-- {item} ')

            with indent(self._bctx, branch=vctr != vlen):
                enc_text = self._encode_value(text)
                func = self._encode_func(enc_text)
                func(enc_text, file)

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            file.write(' ')
            self._append_none(None, file)
            return

        vlen = len(value)
        for (vctr, item) in enumerate(value, start=1):
            file.write('\n' + ''.join(self._bctx) + '  |-')

            ctx: contextlib.AbstractContextManager[None]
            if vctr != vlen:
                ctx = indent(self._bctx)
            else:
                ctx = contextlib.nullcontext()

            with ctx:
                enc_text = self._encode_value(item)

                if self.check_newline(enc_text):
                    file.write('-> --')

                func = self._encode_func(enc_text)
                func(enc_text, file)

    def _append_string(self, value: str, file: TextIO) -> None:
        """Call this function to write string contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            file.write(' ')
            self._append_none(None, file)
            return

        if len(value) <= 40:
            labs = f'-> {value}'
        else:
            labs = '\n' + ''.join(self._bctx) + '  |-'

            text_list = textwrap.wrap(value, 40)
            labs += f'-> {text_list[0]}'
            for text in text_list[1:]:
                labs += '\n' + ''.join(self._bctx) + f'       {text}'
        file.write(labs)

    def _append_bytes(self, value: bytes, file: TextIO) -> None:
        """Call this function to write bytes contents.

        Args:
            value: content to be dumped
            file: output file

        """
        if not value:
            file.write(' ')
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
        # NOTE: math.isnan raises TypeError on a complex (#140).
        if math.isnan(value):  # type: ignore[arg-type]
            labs = f"-> {str(value).replace('nan', 'NaN')}"
        elif math.isinf(value):  # type: ignore[arg-type]
            labs = f"-> {str(value).replace('inf', 'Infinity')}"
        else:
            labs = f'-> {value}'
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
