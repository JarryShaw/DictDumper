"""Base Dumper
=================

:mod:`dictdumper.dumper` contains :class:`~dictdumper.dumper.Dumper`, the
abstract base class of every dumper: :class:`~dictdumper.json.JSON`,
:class:`~dictdumper.plist.PLIST`, :class:`~dictdumper.tree.Tree` and
:class:`~dictdumper.xml.XML`.

"""
import abc
import collections
import os
from typing import Any, Callable, ClassVar, Self, TextIO

__all__ = ['Dumper']


class DumperError(TypeError):
    """Unsupported content type."""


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
    def make_object(o: Any, value: Any, **kwargs: Any) -> collections.OrderedDict[str, Any]:
        """Create an object with conversion information.

        Args:
            o: object to convert
            value: converted value of ``o``
            **kwargs: additional information for the conversion

        Returns:
            Information context of the conversion.

        """
        obj: collections.OrderedDict[str, Any] = collections.OrderedDict()
        obj['type'] = type(o).__name__
        obj['value'] = value
        for key, val in kwargs.items():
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

    def __new__(cls, fname: str, **kwargs: Any) -> Self:  # pylint: disable=unused-argument
        return super().__new__(cls)

    def __init__(self, fname: str, **kwargs: Any) -> None:
        """Initialise dumper.

        Args:
            fname: output file name
            **kwargs: addition keyword arguments for initialisation

        """
        self._file = fname           # dump file name
        self._dump_header(**kwargs)  # initialise output file

    def __call__(self, value: dict[str, Any], name: str | None = None) -> Self:
        """Dump a new block.

        Args:
            value: content to be dumped
            name: name of current content block

        Returns:
            The dumper itself, to support chain calling.

        """
        with open(self._file, 'r+') as file:
            self._append_value(value, file, name)
            self._sptr = file.tell()
            file.write(self._hend)
        return self

    ##########################################################################
    # Utilities.
    ##########################################################################

    def _dump_header(self, **kwargs: Any) -> None:  # pylint: disable=unused-argument
        """Initially dump file heads and tails.

        Keyword Args:
            **kwargs: Arbitrary keyword arguments.

        """
        with open(self._file, 'w') as file:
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
            file: output file
            name: name of current content block

        """
