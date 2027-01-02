Version Compatibility
=====================

.. module:: dictdumper.utilities.compat

.. versionadded:: 1.3.0

:mod:`dictdumper.utilities.compat` gives :mod:`dictdumper` what it uses of a
Python newer than 3.8: on an interpreter older than the version given, each name
below is the port in the third column, and on a newer one the standard-library
object in the last (:issue:`639`). It is internal, so its names may change in
any release.

.. list-table::
   :header-rows: 1

   * - Name
     - Below
     - Supplied By
     - On Newer Interpreters
   * - ``Callable``
     - Python 3.9
     - :obj:`typing.Callable`
     - :class:`collections.abc.Callable`
   * - ``zoneinfo`` and ``ZONEINFO``
     - Python 3.9
     - ``backports.zoneinfo``, else :data:`None` and an empty tuple
     - :mod:`zoneinfo`, and a tuple of :class:`zoneinfo.ZoneInfo`
   * - ``TypeAlias``
     - Python 3.10
     - ``typing_extensions.TypeAlias``
     - :data:`typing.TypeAlias`
   * - ``NoneType``, ``EllipsisType`` and ``NotImplementedType``
     - Python 3.10
     - ``type(None)``, ``type(Ellipsis)`` and ``type(NotImplemented)``
     - :class:`types.NoneType`, :class:`types.EllipsisType` and
       :class:`types.NotImplementedType`
   * - ``entry_points(group)``
     - Python 3.10
     - the group's entry points of the first distribution of each normalized name,
       as 3.10 reads them
     - :func:`importlib.metadata.entry_points` called with ``group=``
   * - ``union(*members)``
     - Python 3.10
     - :obj:`typing.Union` of the members
     - the members joined by ``|``
   * - ``Self``
     - Python 3.11
     - ``typing_extensions.Self``
     - :data:`typing.Self`
   * - ``UTC``
     - Python 3.11
     - :attr:`datetime.timezone.utc`
     - :data:`datetime.UTC`
   * - ``add_note(exc, note)``
     - Python 3.11
     - appends to ``exc.__notes__``, which no traceback prints there
     - :meth:`BaseException.add_note`
   * - ``exact_bytes(value)``
     - Python 3.11
     - ``bytes(memoryview(value))``
     - ``bytes.__bytes__(value)``
   * - ``member_name(member)``
     - Python 3.11
     - a combined flag's members' names joined by ``|``: its one-bit members in
       definition order, then each other member it holds whole, then any bits
       none holds
     - :attr:`enum.Enum.name`
