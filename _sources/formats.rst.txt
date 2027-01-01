Type Mappings
=============

What each dumper writes a Python value as. A JSON, PLIST, TOML or YAML cell is ✅
where the format's reader, :func:`json.load`, :func:`plistlib.load`,
:func:`tomllib.load` or PyYAML's ``safe_load``, reads the value back equal and of
its own type, and ❌ where it does not, naming what the file holds instead. JSON
Lines writes each value as JSON does. Tree has no reader, so a Tree cell is ✅
where Tree writes the value in a form of its own, and ❌ where it writes it as a
record, its :func:`repr` or another type's form, or escapes it.

A subclass the table does not name is written as its nearest base in the table is,
since a value takes the entry of the first type in its MRO that has one
(:ref:`registry`). The :class:`frozendict` row, and the :class:`sentinel` in the
:data:`Ellipsis` row, hold from Python 3.15, which builds the two types in.

.. _type-table:

.. csv-table::
   :header: Type, JSON, PLIST, TOML, Tree, YAML
   :widths: 35, 13, 13, 13, 13, 13

   :class:`str`, ✅ string, ✅ string, ✅ string, ✅ text, ✅ string
   :class:`str` holding a lone surrogate, ✅ string, "❌ data, surrogatepass", "❌ string, escaped", "❌ text, escaped", "❌ string, escaped"
   :class:`str` holding a high surrogate directly before a low one, "❌ string, paired", "❌ data, surrogatepass", "❌ string, escaped", "❌ text, escaped", "❌ string, escaped"
   :class:`str` holding a control character XML forbids, ✅ string, "❌ data, UTF-8", ✅ string, "❌ text, escaped", ✅ string
   :class:`str` holding another code point XML forbids, ✅ string, "❌ data, UTF-8", ✅ string, "❌ text, escaped", ✅ string
   :class:`str` holding another character Tree escapes, ✅ string, ✅ string, ✅ string, "❌ text, escaped", ✅ string
   :class:`bytes`, ❌ record, ✅ data, ❌ record, ✅ hex, ✅ binary
   ":class:`bytearray`, :class:`memoryview`", ❌ record, ❌ record, ❌ record, ❌ record, ❌ record
   :class:`bool`, ✅ boolean, ✅ boolean, ✅ boolean, ✅ boolean, ✅ boolean
   :class:`int`, ✅ number, ✅ integer, ✅ integer, ✅ number, ✅ integer
   :class:`float`, ✅ number, ✅ real, ✅ float, ✅ number, ✅ float
   ":class:`float`, NaN or infinite", ❌ record, ✅ real, ✅ float, ✅ number, ✅ float
   :class:`complex`, ❌ record, ❌ record, ❌ record, ✅ number, ❌ record
   :obj:`None`, ✅ null, ❌ record, ❌ left out, ✅ NIL, ✅ null
   :class:`list`, ✅ array, ✅ array, ✅ array, ✅ list, ✅ sequence
   :class:`dict` keyed by :class:`str`, ✅ object, ✅ dict, ✅ table, ✅ branch, ✅ mapping
   :class:`dict` keyed by :class:`str` holding a lone surrogate, ✅ object, "❌ dict, keys escaped", "❌ table, keys escaped", "❌ branch, keys escaped", "❌ mapping, keys escaped"
   :class:`dict` keyed by :class:`str` holding a high surrogate directly before a low one, "❌ object, keys paired", "❌ dict, keys escaped", "❌ table, keys escaped", "❌ branch, keys escaped", "❌ mapping, keys escaped"
   :class:`dict` keyed by :class:`str` holding a control character XML forbids, ✅ object, "❌ dict, keys escaped", ✅ table, "❌ branch, keys escaped", ✅ mapping
   :class:`dict` keyed by :class:`str` holding another code point XML forbids, ✅ object, "❌ dict, keys escaped", ✅ table, "❌ branch, keys escaped", ✅ mapping
   :class:`dict` keyed by :class:`str` holding another character Tree escapes, ✅ object, ✅ dict, ✅ table, "❌ branch, keys escaped", ✅ mapping
   :class:`dict` keyed by another type, "❌ object, keys as text", "❌ dict, keys as text", "❌ table, keys as text", "❌ branch, keys as text", "❌ mapping, keys as text"
   :class:`frozendict`, "❌ object, its items", "❌ dict, its items", "❌ table, its items", ✅ branch, "❌ mapping, its items"
   ":class:`tuple`, :class:`set`, :class:`frozenset`", ❌ record, ❌ record, ❌ record, ❌ record, ❌ record
   ":class:`collections.deque`, :class:`array.array`, :class:`types.SimpleNamespace`", ❌ record, ❌ record, ❌ record, ❌ record, ❌ record
   ":class:`range`, :class:`slice`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   ":data:`Ellipsis`, :data:`NotImplemented`, a :class:`sentinel`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   :class:`datetime.date`, "❌ string, ISO 8601", "❌ date, at midnight", ✅ local date, ✅ ISO 8601, ✅ timestamp
   ":class:`datetime.datetime`, naive, in whole seconds", "❌ string, ISO 8601", ✅ date, ✅ date-time, ✅ ISO 8601, ✅ timestamp
   :class:`datetime.datetime` with microseconds, "❌ string, ISO 8601", "❌ date, whole seconds", ✅ date-time, ✅ ISO 8601, ✅ timestamp
   ":class:`datetime.datetime`, aware", "❌ string, ISO 8601", "❌ date, in UTC", ✅ date-time, ✅ ISO 8601, ✅ timestamp
   ":class:`datetime.time`, naive", "❌ string, ISO 8601", ❌ record, ✅ local time, ✅ ISO 8601, ❌ record
   ":class:`datetime.time`, aware", "❌ string, ISO 8601", ❌ record, "❌ string, ISO 8601", ✅ ISO 8601, ❌ record
   ":class:`datetime.timedelta`, :class:`datetime.timezone`, :class:`zoneinfo.ZoneInfo`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   ":class:`decimal.Decimal`, :class:`fractions.Fraction`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   ":class:`uuid.UUID`, :class:`pathlib.PurePath`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   "an :mod:`ipaddress` address, interface or network", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   ":class:`enum.Enum`, :class:`enum.Flag`", ❌ record, ❌ record, ❌ record, ❌ repr, ❌ record
   ":class:`enum.IntEnum`, :class:`enum.IntFlag`", "❌ number, its value", "❌ integer, its value", "❌ integer, its value", "❌ number, its value", "❌ integer, its value"
   :class:`enum.StrEnum`, "❌ string, its value", "❌ string, its value", "❌ string, its value", "❌ text, its value", "❌ string, its value"
   another enumeration mixing in :class:`str`, "❌ string, its value", "❌ string, its value", "❌ string, its value", "❌ text, its value", "❌ string, its value"
   any other type, ❌ raises, ❌ raises, ❌ raises, ❌ raises, ❌ raises

:file:`tests/project/test_docs_formats_table_unit.py` derives every cell by dumping an
example of each type and reading it back.

The Lossy Mappings
------------------

What a ❌ cell's words mean:

*  **record** -- a :func:`~dictdumper.utilities.encoding.make_object` record: the
   value's type name as ``type``, then its ``value``, then the fields that rebuild
   it, from the type's encoder in :mod:`dictdumper.toolkit`. The ``value`` of
   :data:`Ellipsis`, :data:`NotImplemented` or a :class:`sentinel`, which no text
   builds, is its :func:`repr`, which names it. JSON's record of bytes,
   for one, keeps their ``hex`` beside their text, which has U+FFFD for what does
   not decode as UTF-8. Tree's record of a :class:`bytearray` or :class:`memoryview`
   holds that text too, as ``text`` after the bytes in its ``value``, a field that
   rebuilds nothing. JSON writes a NaN or infinite float's record itself, its
   ``value`` null and its number in ``number``, as ``NaN``, ``Infinity`` or
   ``-Infinity``. Each dumper writes a record as it writes a :class:`dict` of the
   same fields, Tree as a branch, so the two are written alike, as ``(1, 2)`` and
   ``{'type': 'tuple', 'value': [1, 2]}``. TOML leaves out a record's field that is
   :obj:`None`, as **left out** says, such as an open slice's ``start``. In a JSON
   array, a NaN or infinite float's record keeps the items inline, where a
   :class:`dict` of its fields puts each on a row of its own, though
   :func:`json.load` reads the two back as the same data.
*  **repr** -- the value's :func:`repr`, written as text.
*  **left out** -- TOML has no null, so a key whose value is :obj:`None` is not
   written, at any depth, and neither is :obj:`None` in an array: ``{'a': None,
   'b': [None, 1]}`` reads back as ``{'b': [1]}``, and one :exc:`UserWarning` for
   the block names where each was, here ``a, b[0]``.
*  **its value** -- an enumeration member written as its value, by its mixin's form.
*  **its items** -- a :class:`frozendict` written as the :class:`dict` of its items is,
   which is what a reader reads back.
*  **keys as text** -- each key written as the text
   :func:`~dictdumper.utilities.spelling.spell` gives it, so a reader gets a string:
   a string's by its characters, a number's by its type, a mixin enumeration member's
   by its mixed-in type's ``__str__`` unless that is :class:`object`'s, and any
   other key's by its ``str()``. Two keys of one spelling, such as ``1`` and ``'1'``,
   are both written, and :func:`json.load`, :func:`plistlib.load` and PyYAML keep the
   last; TOML refuses the block with :exc:`ValueError`, since a table defines a key
   once.
*  **keys escaped** -- each key holding a code point the format escapes written
   with that code point's escape, so a reader gets the escape: in PLIST any code
   point XML 1.0 forbids, as ``\uXXXX``, warning with :exc:`UnicodeWarning`, in
   TOML and YAML a surrogate, as **escaped** says, and in Tree what **escaped**
   names, a line feed included. Two keys of one spelling, such as ``'a\x00'`` and
   ``'a\\u0000'`` in PLIST or ``'a\ud800'`` and ``'a\\ud800'`` in YAML, are both
   written, and :func:`plistlib.load` and PyYAML keep the last; TOML refuses a block
   holding the second pair with :exc:`ValueError`.
*  **ISO 8601** -- the value's ``isoformat()``, a string where TOML or YAML has no
   form for it, as for an aware time in TOML, or in either an aware datetime whose
   UTC offset holds a fraction of a minute.
*  **at midnight**, **whole seconds**, **in UTC** -- a ``<date>`` holds a UTC time
   to the second (:func:`~dictdumper.utilities.datetime.format_date`), so a date
   reads back as a :class:`~datetime.datetime` at midnight, microseconds are dropped,
   and an aware datetime reads back naive, in UTC; one whose UTC year falls outside
   1 to 9999 raises :exc:`OverflowError`.
*  **data, UTF-8** -- a string XML 1.0 cannot carry is written as a ``<data>`` of
   its UTF-8 encoding.
*  **data, surrogatepass** -- a surrogate, a high one directly before a low one
   included, has no UTF-8 encoding, so the ``<data>`` holds what the
   ``surrogatepass`` error handler encodes it to, which UTF-8 does not decode.
*  **paired**, **keys paired** -- a high surrogate directly before a low one, in a
   string or a key, is written as two ``\uXXXX`` escapes, as JSON writes the
   character above U+FFFF they encode in UTF-16, so :func:`json.load` reads back that
   character. Two keys of one spelling, such as ``'\ud83d\ude00'`` and
   ``'\U0001f600'``, are both written, and :func:`json.load` keeps the last.
*  **escaped** -- in TOML and YAML, each surrogate in a string or a key, which no
   TOML string holds and whose YAML escape libyaml refuses, written as the text of
   its ``\uXXXX`` escape, warning with :exc:`UnicodeWarning`, so a high surrogate
   directly before a low one is two escapes. In Tree, each character
   :meth:`str.isprintable` rejects but a line feed in a value Tree writes as a
   string or a date, which starts a row, written as its escape: a control, a format
   character, a separator but U+0020, a private-use or unassigned code point or a
   surrogate, by the running Python's Unicode database. A backspace, tab, line
   feed, form feed or carriage return is ``\b``, ``\t``, ``\n``, ``\f`` or ``\r``,
   as :data:`~dictdumper.utilities.escape.ESCAPE_DCT` spells it, another character
   ``\uXXXX`` in the BMP and ``\UXXXXXXXX`` past it. A backslash is not escaped.
*  **raises** -- :exc:`~dictdumper.utilities.exceptions.DumperError`, unless the
   dumper's :meth:`~dictdumper.dumper.Dumper.default` converts the value.

Tree writes a string whose escaped text passes 40 characters, or the ``width`` its
dumper is given, on rows of that width:

*  A row's width counts the characters written, escapes included.
*  A row drops the spaces it ends in, and keeps an escape it ends in, such as a
   tab's ``\t``. A string on its key's row is written whole, as is one in a list
   that is not on rows of its own.
*  A line's leading spaces are dropped only where they would fill a row alone.
*  A row can end after a hyphen in a word, where :mod:`textwrap` breaks it, so a
   word longer than a row can be cut short of ``width``, on either side of a run
   of two or more hyphens that textwrap takes for a dash between words, and after
   the escape of a tab, vertical tab, form feed or carriage return, which stays on
   the row. Any other escape, such as U+00A0's, is part of its word.
*  A word longer than a row is cut outside its escapes, where it keeps together a
   character or an escape with the combining marks, variation selectors among
   them, and emoji modifiers after it, and a regional-indicator pair, and one of
   these longer than a row stays whole on one; an emoji sequence's zero-width
   joiners and tag characters are escapes, so it can be cut at one. This is a rule
   of thumb over :mod:`unicodedata`, not UAX #29, so the cut can split Hangul
   conjoining jamo, an Indic conjunct or a prepend character.

Tree also writes some values alike:

*  :obj:`None`, an empty :class:`str` or :class:`bytes`, whatever its truth, a false
   :class:`list` or :class:`dict`, such as an empty one or a non-empty one whose
   ``__bool__`` returns ``False``, a date or a time whose ``isoformat()``, or the
   ``str()`` of one that is no :class:`str`, is empty, and a value of a type a
   subclass registers to ``_append_none``, to ``_append_string`` or
   ``_append_number`` if its text is empty, to ``_append_date`` if its
   ``isoformat()``, or the ``str()`` of one that is no :class:`str`, is, to
   ``_append_bytes`` if it has no hex digits, or to ``_append_array`` or
   ``_append_branch`` if it is false, as ``NIL``;
*  an empty :class:`list` and an empty :class:`dict` that are true, such as one
   whose ``__bool__`` returns ``True``, and a true value of a type a subclass
   registers to ``_append_array`` or ``_append_branch`` that holds no item, as its
   key's row alone, such a :class:`dict` as a block as its name's row alone, and in
   a list as a ``|--> --`` row alone, as the string ``'--'`` is at a ``width`` of 2
   or more, so the key ``'a -> 1'`` over one is written as ``{'a': 1}`` is, and a
   block named ``'x -> NIL'`` holding one as an empty block named ``'x'`` is;
*  an :class:`int`, a :class:`float` or a :class:`complex`, or any other value Tree
   writes on one row, such as ``True``, :class:`bytes` of up to 16 or a date whose
   ``isoformat()``, or the ``str()`` of one that is no :class:`str`, holds no line
   feed, and a string of its text, while the text fits the ``width``: past it the
   string wraps and the value stays whole;
*  two values Tree writes on one row whose text is the same, at any ``width``, since
   each stays whole, as the :class:`int` ``64`` and the :class:`bytes` ``b'\x64'``;
*  a true value of a type a subclass registers to ``_append_array`` or
   ``_append_branch`` that holds items, and a :class:`list` or :class:`dict` of
   them, or a value of a type it registers to ``_append_bytes`` or
   ``_append_string``, and :class:`bytes` of the same hex digits or a :class:`str`
   of its text, at any ``width``, as a :class:`collections.UserList` registered to
   ``_append_array`` and a :class:`list` of its items;
*  a value Tree writes by its :func:`repr`, such as a :class:`decimal.Decimal`, a
   :class:`fractions.Fraction`, a :class:`datetime.timedelta` or a
   :class:`uuid.UUID`, or a date, a time or a value of a type a subclass registers
   to ``_append_date`` whose ``isoformat()``, or the ``str()`` of one that is no
   :class:`str`, holds a line feed, and a string of its text, at any ``width``,
   since Tree writes the value as that string;
*  :class:`bytes` of more than 16, which keep 16 to a row whatever the ``width``,
   and a string of their text, at a ``width`` of 47 to 49, where the string wraps
   16 to a row too;
*  a key and a string key of its text, or a block name and a string name of its
   text, at any ``width``, since neither wraps, as the keys ``1`` and ``'1'``;
*  on Python 3.15 and later, a :class:`frozendict` and a :class:`dict` of the same
   items and truth, at any ``width``, since Tree writes the one as the other, so every
   other case naming a :class:`dict` holds for a :class:`frozendict` too;
*  a value written as a record and a :class:`dict` holding the record's fields, as
   ``(1, 2)`` and ``{'type': 'tuple', 'value': [1, 2]}``;
*  a key and a value holding ``' -> '``, as ``{'a -> b': 'c'}`` and
   ``{'a': 'b -> c'}``, or a key ending in ``' ->'`` and a value starting with
   ``'-> '``, as ``{'a ->': 'b'}`` and ``{'a': '-> b'}``;
*  a string on rows of its own whose lines spell another value's rows, and that
   value, as ``{'k': '--\n |-- b -> c'}`` and ``{'k': [{'b': 'c'}]}``;
*  a string on rows of its own holding an empty line or a line of spaces, which
   Tree writes as a blank row where no branch runs on past it, as it does between
   blocks, and the same string ending before that line followed by an empty block
   whose row, its name led by the spaces the string's rows are indented by, spells
   the line after it, while that line fits the ``width``, as a block
   ``{'k': 'a\nb\n\nc -> NIL'}``, and a block ``{'k': 'a\nb'}`` followed by an
   empty one named ``' ' * 13 + 'c'``;
*  an escape and its text, as the keys ``'a\nb'`` and ``'a\\nb'``, since Tree
   does not escape a backslash;
*  a string and the same with a default-ignorable character :meth:`str.isprintable`
   accepts, such as U+3164 HANGUL FILLER or a variation selector, which Tree writes
   as it is and a viewer can show as nothing, as the keys ``'admin'`` and
   ``'admin\u3164'``;
*  a line feed, a space where the text wraps, a hyphen or an escape it wraps after,
   a run of hyphens it wraps before and a cut in a long word, each of which ends a
   row, as ``'ab\ncd'``, ``'ab cd'`` and ``'abcd'`` at a ``width`` of 2,
   ``'ab-\ncde'`` and ``'ab-cde'``, ``'abc\n--d'`` and ``'abc--d'``, or
   ``'ab\t\ncd'`` and ``'ab\tcd'`` at a ``width`` of 4;
*  strings on rows of their own that differ only in the spaces a row drops, as
   ``'a \nb'`` and ``'a\nb'``, or ``'a\n \nb'`` and ``'a\n\nb'``;
*  a key, a block name or a string on its key's row or in a list, and the same with
   trailing spaces where they end its row, which a viewer can show as nothing, as
   ``{'k': 'admin '}`` and ``{'k': 'admin'}``, or the keys ``' '`` and ``''`` over a
   branch;
*  a string on rows of its own that comes to one row, such as one whose trailing
   spaces take it past ``width``, and a list holding that row, as ``'ab '`` and
   ``['ab']`` at a ``width`` of 2.

:doc:`ext` shows how a subclass writes a type its own way.
