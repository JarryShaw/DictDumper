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
   :class:`str` holding a high surrogate directly before a low one, "❌ string, paired", "❌ data, surrogatepass", "❌ text, escaped"
   :class:`str` holding a control character XML forbids, ✅ string, "❌ data, UTF-8", "❌ text, escaped"
   :class:`str` holding another code point XML forbids, ✅ string, "❌ data, UTF-8", ✅ text
   :class:`str` holding another character Tree escapes, ✅ string, ✅ string, "❌ text, escaped"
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
   :class:`dict` keyed by :class:`str` holding a high surrogate directly before a low one, "❌ object, keys paired", "❌ dict, keys escaped", "❌ branch, keys escaped"
   :class:`dict` keyed by :class:`str` holding a control character XML forbids, ✅ object, "❌ dict, keys escaped", "❌ branch, keys escaped"
   :class:`dict` keyed by :class:`str` holding another code point XML forbids, ✅ object, "❌ dict, keys escaped", ✅ branch
   :class:`dict` keyed by :class:`str` holding another character Tree escapes, ✅ object, ✅ dict, "❌ branch, keys escaped"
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
   ``-Infinity``. Each dumper writes a record as it writes a :class:`dict` of the
   same fields, Tree as a branch, so the two are written alike, as ``(1, 2)`` and
   ``{'type': 'tuple', 'value': [1, 2]}``.
*  **repr** -- the value's :func:`repr`, written as text.
*  **its value** -- an enumeration member written as its value, by its mixin's form.
*  **keys as text** -- each key written as the text
   :func:`~dictdumper.utilities.spelling.spell` gives it, so a reader gets a string:
   a number's by its type, a mixin enumeration member's by its mixed-in type, and
   any other key's by its ``str()``. Two keys of one spelling, such as ``1`` and
   ``'1'``, are both written, and :func:`json.load` and :func:`plistlib.load` keep
   the last.
*  **keys escaped** -- each key holding a code point the format escapes written
   with that code point's escape, so a reader gets the escape: in PLIST any code
   point XML 1.0 forbids, as ``\uXXXX``, warning with :exc:`UnicodeWarning`, and
   in Tree what **escaped** names, a line feed included. Two keys of one spelling,
   such as ``'a\x00'`` and ``'a\\u0000'``, are both written, and
   :func:`plistlib.load` keeps the last.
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
*  **paired**, **keys paired** -- a high surrogate directly before a low one, in a
   string or a key, is written as two ``\uXXXX`` escapes, as JSON writes the
   character above U+FFFF they encode in UTF-16, so :func:`json.load` reads back that
   character.
*  **escaped** -- in Tree, each character :meth:`str.splitlines` breaks at but a
   value's line feed, which starts a row, each other C0 control but tab, DEL, each
   C1 control, each bidi control (U+061C, U+200E, U+200F, U+202A to U+202E and
   U+2066 to U+2069) and each lone surrogate written as its escape, spelt as JSON
   spells it: ``\b``, ``\f``, ``\n`` or ``\r``, and ``\uXXXX`` for the rest. A
   backslash is not escaped, and one :meth:`str.rstrip` counts as whitespace is
   dropped where it ends a row of a string on rows of its own (below).
*  **raises** -- :exc:`~dictdumper.utilities.exceptions.DumperError`, unless the
   dumper's :meth:`~dictdumper.dumper.Dumper.default` converts the value.

Tree writes a string past 40 characters, or past the ``width`` its dumper is given,
on rows of that width:

*  A row's width counts characters before they are escaped, so a row holding an
   escape can be written wider than ``width``.
*  A row drops the whitespace it ends in, the characters Tree escapes that
   :meth:`str.rstrip` counts as whitespace among them: U+000B to U+000D, U+001C to
   U+001F, U+0085, U+2028 and U+2029. A string on its key's row is written whole,
   with them escaped.
*  A line's leading whitespace is dropped only where it would fill a row alone.
*  A row can end after a hyphen in a word, where :mod:`textwrap` breaks it, so a
   word longer than a row can be cut short of ``width``.
*  A word longer than a row is cut where it keeps together a character with the
   combining marks, variation selectors among them, emoji modifiers and tag
   characters after it, a zero-width-joiner sequence and a regional-indicator pair,
   and one of these longer than a row stays whole on one. This is a rule of thumb
   over :mod:`unicodedata`, not UAX #29, so the cut can split Hangul conjoining
   jamo, an Indic conjunct or a prepend character.

Tree also writes some values alike:

*  :obj:`None` and an empty :class:`str`, :class:`bytes`, :class:`list` or
   :class:`dict`, as ``NIL``;
*  a number, or any other value, such as ``True`` or a date, and a string of its
   text;
*  a value written as a record and a :class:`dict` holding the record's fields, as
   ``(1, 2)`` and ``{'type': 'tuple', 'value': [1, 2]}``;
*  a key and a value holding ``' -> '``, as ``{'a -> b': 'c'}`` and
   ``{'a': 'b -> c'}``;
*  an escape and its text, as the keys ``'a\nb'`` and ``'a\\nb'``, since Tree
   does not escape a backslash;
*  a string and the same with a zero-width character, U+200B, U+2060 or U+FEFF,
   which Tree writes as it is and a viewer shows as nothing, as the keys
   ``'admin'`` and ``'admin\u200b'``;
*  a line feed, whitespace where the text wraps, a hyphen it wraps after and a cut
   in a long word, each of which ends a row, as ``'ab\ncd'``, ``'ab cd'`` and
   ``'abcd'`` at a ``width`` of 2, or ``'ab-\ncde'`` and ``'ab-cde'`` at a ``width``
   of 4;
*  strings on rows of their own that differ only in the whitespace a row drops, as
   ``'a\r\nb'`` and ``'a\nb'``, or ``'a\n \nb'`` and ``'a\n\nb'``;
*  a string on rows of its own that comes to one row, such as one whose trailing
   whitespace takes it past ``width``, and a list holding that row, as ``'ab '`` and
   ``['ab']`` at a ``width`` of 2.

:doc:`ext` shows how a subclass writes a type its own way.
