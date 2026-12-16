Type Mappings
=============

What each dumper writes a Python value as. A JSON or PLIST cell is ✅ where the
format's reader, :func:`json.load` or :func:`plistlib.load`, reads the value back
equal and of its own type, and ❌ where it does not, naming what the file holds
instead. Tree has no reader, so a Tree cell is ✅ where Tree writes the value in a
form of its own, and ❌ where it writes it as a record, its :func:`repr` or another
type's form, or escapes it.

A subclass the table does not name is written as its nearest base in the table is,
since a value takes the entry of the first type in its MRO that has one
(:ref:`registry`).

.. _type-table:

.. csv-table::
   :header: Type, JSON, PLIST, Tree
   :widths: 46, 18, 18, 18

   :class:`str`, ✅ string, ✅ string, ✅ text
   :class:`str` holding a lone surrogate, ✅ string, "❌ data, surrogatepass", "❌ text, escaped"
   :class:`str` holding another code point XML forbids, ✅ string, "❌ data, UTF-8", ✅ text
   :class:`bytes`, ❌ record, ✅ data, ✅ hex
   ":class:`bytearray`, :class:`memoryview`", ❌ record, ❌ record, ❌ record
   :class:`bool`, ✅ boolean, ✅ boolean, ✅ boolean
   :class:`int`, ✅ number, ✅ integer, ✅ number
   :class:`float`, ✅ number, ✅ real, ✅ number
   ":class:`float`, NaN or infinite", ❌ record, ✅ real, ✅ number
   :class:`complex`, ❌ record, ❌ record, ✅ number
   :obj:`None`, ✅ null, ❌ record, ✅ NIL
   :class:`list`, ✅ array, ✅ array, ✅ list
   :class:`dict` keyed by :class:`str`, ✅ object, ✅ dict, ✅ branch
   :class:`dict` keyed by :class:`str` holding a lone surrogate, ✅ object, "❌ dict, keys escaped", "❌ branch, keys escaped"
   :class:`dict` keyed by :class:`str` holding another code point XML forbids, ✅ object, "❌ dict, keys escaped", ✅ branch
   :class:`dict` keyed by another type, "❌ object, keys as text", "❌ dict, keys as text", "❌ branch, keys as text"
   ":class:`tuple`, :class:`set`, :class:`frozenset`", ❌ record, ❌ record, ❌ record
   ":class:`collections.deque`, :class:`array.array`, :class:`types.SimpleNamespace`", ❌ record, ❌ record, ❌ record
   ":class:`range`, :class:`slice`", ❌ record, ❌ record, ❌ repr
   ":data:`Ellipsis`, :data:`NotImplemented`", ❌ record, ❌ record, ❌ repr
   :class:`datetime.date`, "❌ string, ISO 8601", "❌ date, at midnight", ✅ ISO 8601
   ":class:`datetime.datetime`, naive, in whole seconds", "❌ string, ISO 8601", ✅ date, ✅ ISO 8601
   :class:`datetime.datetime` with microseconds, "❌ string, ISO 8601", "❌ date, whole seconds", ✅ ISO 8601
   ":class:`datetime.datetime`, aware", "❌ string, ISO 8601", "❌ date, in UTC", ✅ ISO 8601
   :class:`datetime.time`, "❌ string, ISO 8601", ❌ record, ✅ ISO 8601
   ":class:`datetime.timedelta`, :class:`datetime.timezone`, :class:`zoneinfo.ZoneInfo`", ❌ record, ❌ record, ❌ repr
   ":class:`decimal.Decimal`, :class:`fractions.Fraction`", ❌ record, ❌ record, ❌ repr
   ":class:`uuid.UUID`, :class:`pathlib.PurePath`", ❌ record, ❌ record, ❌ repr
   "an :mod:`ipaddress` address, interface or network", ❌ record, ❌ record, ❌ repr
   ":class:`enum.Enum`, :class:`enum.Flag`", ❌ record, ❌ record, ❌ repr
   ":class:`enum.IntEnum`, :class:`enum.IntFlag`", "❌ number, its value", "❌ integer, its value", "❌ number, its value"
   :class:`enum.StrEnum`, "❌ string, its value", "❌ string, its value", "❌ text, its value"
   another enumeration mixing in :class:`str`, "❌ string, its value", "❌ string, its value", "❌ text, its value"
   any other type, ❌ raises, ❌ raises, ❌ raises

:file:`tests/project/test_docs_formats_table_unit.py` derives every cell by dumping an
example of each type and reading it back.

The Lossy Mappings
------------------

What a ❌ cell's words mean:

*  **record** -- a :func:`~dictdumper.utilities.encoding.make_object` record: the
   value's type name as ``type``, then its ``value``, then the fields that rebuild
   it, from the type's encoder in :mod:`dictdumper.toolkit`. JSON's record of bytes,
   for one, keeps their ``hex`` beside their text, which has U+FFFD for what does
   not decode as UTF-8. JSON writes a NaN or infinite float's record itself, its
   ``value`` null and its number in ``number``, as ``NaN``, ``Infinity`` or
   ``-Infinity``. Tree writes a record as a branch.
*  **repr** -- the value's :func:`repr`, written as text.
*  **its value** -- an enumeration member written as its value, by its mixin's form.
*  **keys as text** -- each key written as the text
   :func:`~dictdumper.utilities.spelling.spell` gives it, so a reader gets a string:
   a number's by its type, a mixin enumeration member's by its mixed-in type, and
   any other key's by its ``str()``.
*  **keys escaped** -- each key holding a code point the format cannot write
   written with that code point's ``\uXXXX`` escape, so a reader gets the escape:
   in PLIST any code point XML 1.0 forbids, warning with :exc:`UnicodeWarning`,
   and in Tree a lone surrogate, as **escaped** is.
*  **ISO 8601** -- the value's ``isoformat()``.
*  **at midnight**, **whole seconds**, **in UTC** -- a ``<date>`` holds a UTC time
   to the second (:func:`~dictdumper.utilities.datetime.format_date`), so a date
   reads back as a :class:`~datetime.datetime` at midnight, microseconds are dropped,
   and an aware time reads back naive, in UTC.
*  **data, UTF-8** -- a string XML 1.0 cannot carry is written as a ``<data>`` of
   its UTF-8 encoding.
*  **data, surrogatepass** -- a lone surrogate has no UTF-8 encoding, so the
   ``<data>`` holds what the ``surrogatepass`` error handler encodes it to, which
   UTF-8 does not decode.
*  **escaped** -- a lone surrogate written as its ``\uXXXX`` escape, as JSON writes it.
*  **raises** -- :exc:`~dictdumper.utilities.exceptions.DumperError`, unless the
   dumper's :meth:`~dictdumper.dumper.Dumper.default` converts the value.

Tree also writes :obj:`None` and an empty :class:`str`, :class:`bytes`,
:class:`list` or :class:`dict` alike, as ``NIL``, and a number and a string of the
same text alike. Where it writes a string on rows of its own, each row drops the
whitespace it ends in, and a line's leading whitespace is dropped only where it
would fill a row alone. :doc:`ext` shows how a subclass writes a type its own way.
