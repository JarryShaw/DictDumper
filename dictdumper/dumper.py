"""Base Dumper
=================

:mod:`dictdumper.dumper` contains :class:`~dictdumper.dumper.Dumper`, the
abstract base class of every dumper: :class:`~dictdumper.json.JSON`,
:class:`~dictdumper.plist.PLIST`, :class:`~dictdumper.tree.Tree` and
:class:`~dictdumper.xml.XML`.

"""
import abc
import collections
import copy
import io
import os
from typing import Any, Callable, ClassVar, Self, TextIO, cast

__all__ = ['Dumper']


class DumperError(TypeError):
    """Unsupported content type."""


class _Record:
    """In-memory stand-in for the output file while a block is encoded.

    Positions are offset by the append point, so the seek to
    :attr:`Dumper._sptr` that :meth:`Dumper._append_value` makes lands at the
    start.

    """

    def __init__(self, start: int) -> None:
        # NOTE: wrapped, not subclassed: PyPy's StringIO.tell calls self.seek,
        # so an override of both applies the offset twice (#181).
        self._text = io.StringIO()
        self._start = start

    def write(self, s: str, /) -> int:
        return self._text.write(s)

    def seek(self, pos: int, whence: int = os.SEEK_SET, /) -> int:
        if whence == os.SEEK_SET:
            pos -= self._start
        return self._text.seek(pos, whence) + self._start

    def tell(self) -> int:
        return self._text.tell() + self._start

    def getvalue(self) -> str:
        return self._text.getvalue()


class Dumper(abc.ABC):
    """Abstract base class of all dumpers.

    .. code:: python

        >>> dumper = JSON(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: start string (``_HEADER_START``)
        _hend: end string (``_HEADER_END``)

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    @abc.abstractmethod
    def kind(self) -> str:
        """File format of current dumper."""

    @property
    def filename(self) -> str:
        """Output file name."""
        return self._file

    ##########################################################################
    # Type codes.
    ##########################################################################

    #: Type codes.
    __type__: ClassVar[tuple[tuple[type, str], ...]] = ()

    ##########################################################################
    # Methods.
    ##########################################################################

    @staticmethod
    def make_object(o: Any, value: Any, **fields: Any) -> collections.OrderedDict[str, Any]:
        """Create an object with conversion information.

        Args:
            o: object to convert
            value: converted value of ``o``
            **fields: additional information for the conversion

        Returns:
            Information context of the conversion.

        """
        obj: collections.OrderedDict[str, Any] = collections.OrderedDict()
        obj['type'] = type(o).__name__
        obj['value'] = value
        for key, val in fields.items():
            obj[key] = val
        return obj

    def object_hook(self, o: Any) -> Any:
        """Convert content for function call.

        Args:
            o: object to convert

        Returns:
            The converted object.

        """
        return o

    def default(self, o: Any) -> str:
        """Check content type for function call.

        Args:
            o: object to check

        Returns:
            The type code of ``o``, from a subclass that supports it.

        Raises:
            DumperError: ``o`` is an unsupported content type

        """
        raise DumperError(f'unsupported content type: {type(o).__name__}')

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: Output file name.
    _file: str
    #: Indicates start of appending point (file pointer).
    _sptr: int = os.SEEK_SET
    #: Tab level counter.
    _tctr: int = 1

    #: Dumper head string.
    _hsrt: str = ''
    #: Dumper tail string.
    _hend: str = ''

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init__(self, fname: str) -> None:
        """Initialise dumper.

        Args:
            fname: output file name

        Notes:
            A subclass taking keywords of its own declares them on its
            :meth:`__init__` and sets them on the instance before calling this,
            for :meth:`_dump_header` to read.

        """
        self._file = fname   # dump file name
        self._dump_header()  # initialise output file

    def __call__(self, value: dict[str, Any], *, name: str | None = None) -> Self:
        """Dump a new block.

        Args:
            value: content to be dumped
            name: name of current content block

        Returns:
            The dumper itself, to support chain calling.

        Notes:
            The block is encoded in memory before the file is opened, so a
            block that raises leaves both the file and the dumper as they were.

        """
        # NOTE: containers are copied, since encoding mutates some in place,
        # e.g. JSON's value counters (#144).
        state = {key: copy.copy(val) if isinstance(val, (dict, list, set)) else val
                 for key, val in vars(self).items()}
        try:
            record = _Record(self._sptr)
            # NOTE: _Record implements only the TextIO methods the dumpers call.
            self._append_value(value, cast(TextIO, record), name)
            with open(self._file, 'r+', encoding='utf-8') as file:
                file.seek(self._sptr, os.SEEK_SET)
                file.write(record.getvalue())
                self._sptr = file.tell()
                file.write(self._hend)
        except BaseException:
            vars(self).clear()
            vars(self).update(state)
            raise
        return self

    ##########################################################################
    # Utilities.
    ##########################################################################

    def _dump_header(self) -> None:
        """Initially dump file heads and tails."""
        with open(self._file, 'w', encoding='utf-8') as file:
            file.write(self._hsrt)
            self._sptr = file.tell()
            file.write(self._hend)

    def _encode_func(self, o: Any) -> Callable[[Any, TextIO], None]:
        """Check content type for function call.

        Args:
            o: object to check

        Returns:
            The ``_append_*`` method writing ``o``.

        See Also:
            If the type of ``o`` is not defined in :attr:`~Dumper.__type__`,
            the function refers to :meth:`~Dumper.default` for custom hooks.

        """
        name: str | None = None
        for (kind, code) in self.__type__:
            if isinstance(o, kind):
                name = code
                break
        if name is None:
            name = self.default(o)  # pylint: disable=assignment-from-no-return

        func: Callable[[Any, TextIO], None] = getattr(self, f'_append_{name}')
        return func

    def _encode_value(self, o: Any) -> Any:
        """Convert content for function call.

        Args:
            o: object to convert

        Returns:
            The converted object.

        See Also:
            The function is a direct wrapper for :meth:`~Dumper.object_hook`.

        """
        return self.object_hook(o)

    @abc.abstractmethod
    def _append_value(self, value: dict[str, Any], file: TextIO, name: str | None) -> None:
        """Call this function to write contents.

        Args:
            value: content to be dumped
            file: text stream the block goes to; seek it to :attr:`_sptr` before writing
            name: name of current content block

        """
