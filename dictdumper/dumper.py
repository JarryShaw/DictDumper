"""Base Dumper
=================

:mod:`dictdumper.dumper` contains :class:`~dictdumper.dumper.Dumper`, the
abstract base class of every dumper: :class:`~dictdumper.formats.json.JSON`,
:class:`~dictdumper.formats.jsonl.JSONL`, :class:`~dictdumper.formats.plist.PLIST`,
:class:`~dictdumper.formats.toml.TOML`, :class:`~dictdumper.formats.tree.Tree`,
:class:`~dictdumper.formats.xml.XML` and :class:`~dictdumper.formats.yaml.YAML`.

"""

from __future__ import annotations

import abc
import array
import collections
import copy
import datetime
import decimal
import enum
import fractions
import ipaddress
import os
import pathlib
import sys
import types
import uuid
import warnings
from typing import Any, ClassVar, TextIO, cast, overload

from dictdumper.toolkit.dumper import (encode_array, encode_complex, encode_deque, encode_enum,
                                       encode_items, encode_namespace, encode_span, encode_text,
                                       encode_timedelta, encode_timezone, encode_zone)
from dictdumper.utilities.compat import (ZONEINFO, Callable, EllipsisType, NoneType,
                                         NotImplementedType, Self, TypeAlias, add_note, union)
from dictdumper.utilities.encoding import format_chain
from dictdumper.utilities.encoding import make_object as _make_object
from dictdumper.utilities.exceptions import DumperError
from dictdumper.utilities.io import Record
from dictdumper.utilities.registry import hold
from dictdumper.utilities.warnings import RegistryWarning

__all__ = ['Dumper']

#: A callable converting a value into one the dumper writes.
_Encoder: TypeAlias = Callable[[Any], Any]

#: An entry of :attr:`Dumper.__type__`: an encoder, or the name of the method
#: writing the type.
_Entry: TypeAlias = union(str, _Encoder)

#: A dumper's method writing an encoded value to a file.
_Writer: TypeAlias = Callable[[Any, TextIO], None]

#: Steps of the encoders and :meth:`Dumper.default` a value may take before it
#: is refused, so that a cycle among them ends.
_MAX_STEPS = 100

#: A tuple of :class:`frozendict` (:pep:`814`), built in from Python 3.15, and
#: empty before it, so that a registry names the type only where it exists.
_FROZENDICT: tuple[type, ...] = (frozendict,) if sys.version_info >= (3, 15) else ()
#: A tuple of :class:`sentinel` (:pep:`661`), built in from Python 3.15, and
#: empty before it, so that a registry names the type only where it exists.
_SENTINEL: tuple[type, ...] = (sentinel,) if sys.version_info >= (3, 15) else ()


class Dumper(abc.ABC):
    """Abstract base class of all dumpers.

    .. code:: python

        >>> dumper = JSON(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    :meth:`register`, :meth:`object_hook` and :meth:`default` customise how
    values are written:

    * :meth:`register`, per class, adds or replaces the entry for a type: an
      encoder returning a value the dumper writes, such as a :meth:`make_object`
      record. An entry reaches the subclasses of the dumper it is registered on,
      so registering on a class dictdumper ships, as ``JSON.register`` or
      ``Dumper.register``, changes it for the whole process and warns with
      :exc:`~dictdumper.utilities.warnings.RegistryWarning`. Register on a
      subclass instead: its entry overrides its base's silently, and the
      shipped class keeps its entries.
    * :meth:`object_hook`, per instance, converts each value inside a block, but
      not the block itself, before its entry is looked up.
    * :meth:`default`, per instance, converts a value no entry takes, so never
      one of the types :class:`Dumper` records, and raises
      :exc:`~dictdumper.utilities.exceptions.DumperError` unless overridden.

    An encoder gets no dumper instance, so :meth:`object_hook` and
    :meth:`default` are the only per-instance customisation.

    .. code:: python

        >>> class MyJSON(JSON):
        ...     pass
        >>> @MyJSON.register(decimal.Decimal)
        ... def encode_decimal(o):
        ...     return str(o)  # its text, in place of the record

    A format subclasses :class:`Dumper`: it defines :attr:`kind` and
    :meth:`write_block`, maps each type it writes natively to its writer method
    in :attr:`__type__`, and writes each value once, with :meth:`write`, or with
    :meth:`encode` and the writer it returns when the layout depends on the
    encoding.

    The ``format`` class keyword, as in ``class HTML(Dumper, format='html')``,
    registers the subclass for :func:`~dictdumper.formats.get_dumper` to find by
    that name (:meth:`__init_subclass__`), and
    :func:`~dictdumper.formats.register_dumper` registers a class without it.

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.8.0

       No longer warns that it is deprecated when instantiated. A value no
       writer takes raises :exc:`~dictdumper.utilities.exceptions.DumperError`,
       where it was written as a string. A dumper is hashable, where
       :func:`hash` raised :exc:`TypeError`.

    .. versionchanged:: 1.0.0

       An :class:`abc.ABC`, so instantiating it raises :exc:`TypeError`
       (:issue:`135`).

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
        """Output file name.

        .. versionadded:: 0.8.0

        """
        return self._file

    ##########################################################################
    # Type registry.
    ##########################################################################

    #: Entries this class registers, by type. A writer is named rather than
    #: held, so a subclass overriding the method overrides the writer. A value
    #: no entry takes goes to :meth:`~dictdumper.dumper.Dumper.default`, and an
    #: entry for ``object`` takes them all.
    #:
    #: .. versionadded:: 0.6.0
    #:
    #:    On :class:`~dictdumper.formats.json.JSON`,
    #:    :class:`~dictdumper.formats.plist.PLIST` and
    #:    :class:`~dictdumper.formats.tree.Tree`, as the types each writes.
    #:
    #: .. versionchanged:: 0.8.0
    #:
    #:    Maps each type to the code of its writer, on every dumper.
    #:
    #: .. versionchanged:: 0.8.1
    #:
    #:    A tuple of ``(type, code)`` pairs; a value takes the first whose type it
    #:    is an instance of.
    #:
    #: .. versionchanged:: 1.0.0
    #:
    #:    Maps each type to an entry, holding only those its own class registers,
    #:    and a value takes the entry of the first type in its MRO (:issue:`165`).
    #:    On :class:`Dumper`, holds a :meth:`make_object` record for the built-in
    #:    and common standard library types a format may have no native form for;
    #:    a format with one overrides the record, and neither :meth:`default` nor
    #:    an ``object`` entry sees them (:issue:`151`).
    #:
    #: .. versionchanged:: 1.1.0
    #:
    #:    Holds the record of a :class:`sentinel`, its text, on Python 3.15 and
    #:    later, where the type is built in (:issue:`584`).
    __type__: ClassVar[dict[type, _Entry]] = {
        # records of items
        tuple: encode_items,
        set: encode_items,
        frozenset: encode_items,
        collections.deque: encode_deque,
        array.array: encode_array,
        types.SimpleNamespace: encode_namespace,

        # records of fields
        complex: encode_complex,
        range: encode_span,
        slice: encode_span,
        datetime.timedelta: encode_timedelta,
        datetime.timezone: encode_timezone,
        **dict.fromkeys(ZONEINFO, encode_zone),
        enum.Enum: encode_enum,

        # records of text
        EllipsisType: encode_text,
        NotImplementedType: encode_text,
        **dict.fromkeys(_SENTINEL, encode_text),
        datetime.time: encode_text,
        decimal.Decimal: encode_text,
        fractions.Fraction: encode_text,
        uuid.UUID: encode_text,
        pathlib.PurePath: encode_text,
        # an interface subclasses its address, so takes the address's entry
        ipaddress.IPv4Address: encode_text,
        ipaddress.IPv6Address: encode_text,
        ipaddress.IPv4Network: encode_text,
        ipaddress.IPv6Network: encode_text,
    }

    ##########################################################################
    # Methods.
    ##########################################################################

    @overload
    @classmethod
    def register(cls, type_: type, encoder: None = None) -> Callable[[_Encoder], _Encoder]: ...

    @overload
    @classmethod
    def register(cls, type_: type, encoder: _Entry) -> _Entry: ...

    @classmethod
    def register(cls, type_: type, encoder: _Entry | None = None) -> Any:
        """Register how this dumper and its subclasses write ``type_``.

        Args:
            type_: type to register
            encoder: callable converting a value of ``type_`` into one the dumper
                writes, or the name of the method writing it

        Returns:
            ``encoder``; without one, a decorator registering the callable it
            decorates.

        Raises:
            TypeError: ``type_`` is not a type, or ``encoder`` is neither callable
                nor the name of a method; without ``encoder``, the decorator
                raises it when applied

        Warns:
            RegistryWarning: this class ships with dictdumper, or already registers
                ``type_``; without ``encoder``, the decorator warns when applied

        Notes:
            A value takes the entry of the first type in its MRO that has one,
            and a subclass's entry for a type comes before its base's. So an
            entry is overridden by registering on a subclass, which is silent
            and leaves the shipped dumper as it was.

        .. versionadded:: 1.0.0

        """
        if encoder is None:
            def decorator(func: _Encoder) -> _Encoder:
                cls._register(type_, func, explicit=True)
                return func
            return decorator
        cls._register(type_, encoder, explicit=True)
        return encoder

    def object_hook(self, o: Any) -> Any:
        """Convert a value before its entry is looked up.

        It runs once on each value inside a block, but not on the block itself,
        and what it returns is encoded and written instead.

        Args:
            o: object to convert

        Returns:
            The value to write in place of ``o``; by default ``o`` itself.

        .. versionadded:: 0.6.0

           As a class method, which the ``object_hook`` keyword overrode per
           instance. It returns the string of the :func:`repr` of a value of a
           type the dumper does not write. Such a value in a :obj:`dict` was
           written by its ``str()``, save a :class:`datetime.timedelta` or
           :class:`datetime.tzinfo`, which raised :exc:`AttributeError`.

        .. versionchanged:: 0.7.0.post2

           Returns the string of every value's :func:`repr`, a :obj:`dict` or
           a number included, so a dumper writes each as a string; it did so
           only for a value of a type the dumper does not write.

        .. versionchanged:: 0.7.1

           Returns each value unchanged, so a dumper writes it by its type, and
           one of a type it does not write as the string of its ``str()``,
           where 0.7.0 returned the string of its :func:`repr`.

        .. versionchanged:: 0.8.0

           An instance method, which a subclass overrides, though no built-in
           dumper calls it until 0.8.2.

        .. versionchanged:: 0.8.2

           :class:`~dictdumper.formats.json.JSON`,
           :class:`~dictdumper.formats.plist.PLIST` and
           :class:`~dictdumper.formats.tree.Tree` call it on each value they do
           not convert themselves; they had not, so an override took no effect.

        .. versionchanged:: 1.0.0

           Runs on each value before the dumper's own conversions
           (:issue:`165`).

        """
        return o

    def default(self, o: Any) -> Any:
        """Convert a value no entry takes.

        Args:
            o: object no entry takes

        Returns:
            A value the dumper writes instead, encoded in turn.

        Raises:
            DumperError: unless a subclass overrides it

        .. versionadded:: 0.8.0

        .. versionchanged:: 1.0.0

           Returns a value to write in place of ``o``, where it returned the
           code of a writer (:issue:`165`). It no longer sees the types
           :attr:`__type__` records on :class:`Dumper`, such as
           :class:`decimal.Decimal`: register one on a subclass, or convert it
           in :meth:`object_hook`, instead (:issue:`151`).

        .. versionchanged:: 1.1.0

           On Python 3.15 and later, it no longer sees a :class:`sentinel`, nor
           a :class:`frozendict` on a built-in dumper or a subclass of one
           (:issue:`584`).

        """
        raise DumperError(f'unsupported content type: {type(o).__name__}')

    @staticmethod
    def make_object(o: Any, value: Any, **fields: Any) -> collections.OrderedDict[str, Any]:
        """Create an object with conversion information.

        Args:
            o: object to convert
            value: converted value of ``o``
            **fields: additional information for the conversion

        Returns:
            Information context of the conversion.

        Notes:
            It calls :func:`dictdumper.utilities.encoding.make_object`, which the
            encoders of :mod:`dictdumper.toolkit` call too.

        .. versionadded:: 0.8.0

        .. versionchanged:: 0.8.1

           Returns an :class:`~collections.OrderedDict`, ``type`` first.

        """
        return _make_object(o, value, **fields)

    def encode(self, o: Any) -> tuple[Any, _Writer]:
        """Convert ``o`` with its hooks and encoders until a writer takes it.

        Args:
            o: object to encode

        Returns:
            The encoded value, and the writer to call with it and the file.

        Raises:
            DumperError: :meth:`default` refuses ``o``, or converting it takes
                more steps than a value may

        .. versionadded:: 1.0.0

           Replaces ``_encode_value`` and ``_encode_func`` (:issue:`165`). A
           conversion an ``_encode_value`` override made goes in
           :meth:`register` on a subclass, or in :meth:`object_hook`.

        """
        value = self.object_hook(o)
        passed: list[type] = []
        while not isinstance(entry := self._lookup(value), str):
            if len(passed) == _MAX_STEPS:
                raise DumperError(f'encoding runs past {_MAX_STEPS} steps: {format_chain(passed)}')
            passed.append(type(value))
            value = self.default(value) if entry is None else entry(value)
        writer: _Writer = getattr(self, entry)
        return value, writer

    def write(self, o: Any, file: TextIO) -> None:
        """Encode ``o``, then write it with its writer.

        Args:
            o: object to write
            file: text stream the block goes to

        Raises:
            DumperError: :meth:`default` refuses ``o``, or converting it takes
                more steps than a value may

        .. versionadded:: 1.0.0

        """
        value, writer = self.encode(o)
        writer(value, file)

    @abc.abstractmethod
    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: text stream the block goes to, positioned where it starts;
                it supports ``write``, ``seek`` and ``tell``
            name: name of current content block

        .. versionadded:: 1.0.0

           Replaces ``_append_value`` (:issue:`165`).

        """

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
    #:
    #: .. versionadded:: 0.7.0.post2
    _hsrt: str = ''
    #: Dumper tail string.
    #:
    #: .. versionadded:: 0.7.0.post2
    _hend: str = ''

    ##########################################################################
    # Data models.
    ##########################################################################

    def __init_subclass__(cls, /, *, format: str | None = None,  # pylint: disable=redefined-builtin
                          **kwargs: Any) -> None:
        """Give the subclass a registry of its own, holding the entries its body declares.

        Given ``format``, it also registers the subclass under that name, as
        :func:`~dictdumper.formats.register_dumper` does, for
        :func:`~dictdumper.formats.get_dumper` to find; a subclass of it registers
        only with a ``format`` of its own.

        Args:
            format: name to register the subclass under, lowercased; without
                one, it is registered under none
            **kwargs: passed to the next class in the MRO

        Raises:
            TypeError: ``format`` is no :obj:`str`, or the body's ``__type__`` is
                no :obj:`dict` or holds an entry :meth:`register` refuses

        Warns:
            RegistryWarning: another dumper held the name, a built-in one
                included, which the subclass replaces

        .. versionadded:: 1.0.0

        .. versionchanged:: 1.1.0

           ``'jsonl'``, ``'toml'`` and ``'yaml'`` are built-in names, so a
           ``format`` of one replaces the built-in dumper and warns with
           :exc:`~dictdumper.utilities.warnings.RegistryWarning`, where it was
           silent (:issue:`219`, :issue:`220`, :issue:`221`).

        """
        if not isinstance(format, (str, NoneType)):
            raise TypeError(f'{cls.__name__} takes its format name as a str, not {format!r}')
        super().__init_subclass__(**kwargs)
        declared = vars(cls).get('__type__', {})
        if not isinstance(declared, dict):
            raise TypeError(f'{cls.__name__}.__type__ maps types to entries, not a {type(declared).__name__}')
        cls.__type__ = {}
        for type_, entry in declared.items():
            cls._check_entry(type_, entry)
            cls.__type__[type_] = entry
        # NOTE: last, so that a class refused above holds no name. stacklevel=3 passes
        # ABCMeta.__new__ to reach the class statement.
        if format is not None:
            hold(format, cls, stacklevel=3)

    def __init__(self, fname: str) -> None:
        """Initialise dumper.

        Args:
            fname: output file name

        Notes:
            A subclass taking keywords of its own declares them on its
            :meth:`__init__` and sets them on the instance before calling this,
            for :meth:`_dump_header` to read.

        .. versionchanged:: 0.6.0

           Takes ``object_hook``, a function each value passes through before
           it is written.

        .. versionremoved:: 0.8.0

           The ``object_hook`` keyword; override :meth:`default` in a subclass
           instead, or :meth:`object_hook` from 0.8.2.

        .. versionchanged:: 0.8.3

           Passes ``**kwargs`` on to :meth:`_dump_header`.

        .. versionremoved:: 1.0.0

           ``**kwargs``, so an unknown keyword raises :exc:`TypeError`
           (:issue:`136`).

        """
        self._file = fname   # dump file name
        self._dump_header()  # initialise output file

    def __call__(self, value: dict[Any, Any], *, name: object = None) -> Self:
        """Dump a new block.

        Args:
            value: content to be dumped
            name: name of current content block

        Returns:
            The dumper itself, to support chain calling.

        Notes:
            The block is encoded in memory before the file is opened, and a
            write that fails is cut back off the file, so a block that raises
            leaves the file as it was. If cutting it back fails too, the
            exception says so in a note, and the next block that succeeds
            repairs the file.

            A block that raises also restores the dumper's instance attributes,
            and the items of each :class:`dict`, :class:`list` or :class:`set`
            among them, so a built-in dumper's state comes back whole. A change
            inside any other mutable, or inside one nested in those, is the
            dumper's own to undo.

        .. versionchanged:: 0.7.0.post1

           ``name`` may be given positionally, but the wheels for CPython 3.4
           and 3.5 on macOS carry 0.7.0's code and keep it keyword-only
           (:issue:`457`).

        .. versionchanged:: 0.7.0.post2

           ``name`` may be given positionally with the wheels for CPython 3.4
           and 3.5 on macOS too.

        .. versionchanged:: 0.8.0

           Returns the dumper, so calls chain.

        .. versionchanged:: 1.0.0

           ``name`` is keyword-only again (:issue:`136`).

           Writes the block in UTF-8, where, with UTF-8 mode off, the default
           before Python 3.15 (:pep:`686`), it used the locale's encoding and
           raised :exc:`UnicodeEncodeError` on writing a character that
           encoding lacks (:issue:`143`).

           A block that raises leaves the file as it was and restores the
           dumper's instance attributes, where its partial write stayed in the
           file (:issue:`144`, :issue:`224`).

           Writes LF line endings on every platform, where Windows got CRLF
           (:issue:`460`).

        """
        # NOTE: containers are copied, since encoding mutates some in place,
        # e.g. JSON's value counters (#144).
        state = {key: copy.copy(val) if isinstance(val, (dict, list, set)) else val
                 for key, val in vars(self).items()}
        opened = False
        try:
            record = Record(self._sptr)
            # NOTE: Record implements only the TextIO methods the dumpers call.
            self.write_block(value, cast(TextIO, record), name=name)
            with open(self._file, 'r+', encoding='utf-8', newline='') as file:
                opened = True
                self._append(record.getvalue(), file)
        except BaseException as exc:
            vars(self).clear()
            vars(self).update(state)
            if opened:
                self._restore(exc)
            raise
        return self

    ##########################################################################
    # Utilities.
    ##########################################################################

    def _dump_header(self) -> None:
        """Initially dump file heads and tails.

        .. versionchanged:: 0.8.3

           Takes ``**kwargs``, the keywords given to :meth:`__init__`, so that a
           subclass can write its header from them; this one ignores them.

        .. versionchanged:: 1.0.0

           Writes the file as UTF-8, whatever the locale (:issue:`143`).

           Writes LF line endings on every platform, where Windows got CRLF
           (:issue:`460`).

        .. versionremoved:: 1.0.0

           ``**kwargs``: a dumper sets an option of its own on the instance
           before ``super().__init__(fname)``, so that this can read it
           (:issue:`136`).

        """
        with open(self._file, 'w', encoding='utf-8', newline='') as file:
            file.write(self._hsrt)
            self._sptr = file.tell()
            file.write(self._hend)

    def _append(self, text: str, file: TextIO) -> None:
        """Write ``text`` at the append point, then the tail, and end the file there.

        Args:
            text: encoded block
            file: output file

        .. versionadded:: 1.0.0

        """
        file.seek(self._sptr, os.SEEK_SET)
        file.write(text)
        self._sptr = file.tell()
        file.write(self._hend)
        file.truncate()

    def _restore(self, exc: BaseException) -> None:
        """Cut the file back to how the last block that succeeded left it.

        Args:
            exc: what the failed block raised; a failure to restore is noted on
                it rather than raised over it

        .. versionadded:: 1.0.0

        """
        try:
            with open(self._file, 'r+', encoding='utf-8', newline='') as file:
                self._append('', file)
        except OSError as err:
            add_note(exc, f'{self._file} was not restored ({err}); the next block that succeeds repairs it')

    @classmethod
    def _register(cls, type_: type, entry: _Entry, *, explicit: bool = False) -> None:
        """Write ``entry`` for ``type_`` in this class's registry.

        Args:
            type_: type to register
            entry: encoder, or name of the writer method
            explicit: whether :meth:`register` writes it, which warns on a class
                dictdumper ships; the shipped entries come in through the class
                bodies, which :meth:`__init_subclass__` reads

        .. versionadded:: 1.0.0

        """
        cls._check_entry(type_, entry)
        # NOTE: a clash replaces the entry: unlike PyPCAPKit's by-name registry,
        # this one is open to overwriting, made explicit by subclassing.
        if explicit and cls.__module__.partition('.')[0] == 'dictdumper':
            warnings.warn(f'{cls.__name__} ships with dictdumper: register on a subclass, which leaves it untouched',
                          RegistryWarning, stacklevel=3)
        if type_ in cls.__type__:
            warnings.warn(f'{cls.__name__} replaces its entry for {type_.__name__}', RegistryWarning, stacklevel=3)
        cls.__type__[type_] = entry

    @classmethod
    def _check_entry(cls, type_: object, entry: object) -> None:
        """Refuse an entry this class cannot use.

        Args:
            type_: type to register
            entry: encoder, or name of the writer method

        Raises:
            TypeError: ``type_`` is not a type, or ``entry`` is neither callable
                nor the name of a method

        .. versionadded:: 1.0.0

        """
        if not isinstance(type_, type):
            raise TypeError(f'{cls.__name__} registers a type, not {type_!r}')
        if isinstance(entry, str):
            if not callable(getattr(cls, entry, None)):
                raise TypeError(f'{cls.__name__} has no method {entry!r} to write {type_.__name__}')
        elif not callable(entry):
            raise TypeError(f'{cls.__name__} needs an encoder or a method name for {type_.__name__}, not {entry!r}')

    def _lookup(self, o: Any) -> _Entry | None:
        """Find the entry for ``o``.

        Args:
            o: object to look up

        Returns:
            The entry of the first type in the MRO of ``o`` that has one,
            searching the dumper's own registry before its bases', else
            :obj:`None`.

        .. versionadded:: 1.0.0

        """
        registries: list[dict[type, _Entry]] = [vars(klass)['__type__'] for klass in type(self).__mro__
                                                if issubclass(klass, Dumper)]
        for type_ in type(o).__mro__:
            for registry in registries:
                if (entry := registry.get(type_)) is not None:
                    return entry
        return None
