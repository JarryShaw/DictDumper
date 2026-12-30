.. _registry:

The Type Registry
-----------------

How a dumper finds what writes a value: the registry each
:class:`~dictdumper.dumper.Dumper` subclass keeps in
:attr:`~dictdumper.dumper.Dumper.__type__`, and the hooks
:meth:`~dictdumper.dumper.Dumper.object_hook` and
:meth:`~dictdumper.dumper.Dumper.default` beside it. The owner chose a per-dumper
registry looked up along the MRO on :issue:`165`, and ruled in review of :pr:`187`
(:issue:`165`) on overriding an entry and on keeping both hooks. The format registry,
:mod:`dictdumper.formats`, maps a format's name to its dumper and is not covered here.

Entries
~~~~~~~

An entry maps a type to a writer or an encoder (:issue:`165`):

*  **a writer**, named by a string: the dumper method that writes the value. It is
   named rather than held, so a subclass overriding the method overrides the writer
   without registering anything;
*  **an encoder**, a callable converting the value into another, which is encoded in
   turn: a type the dumper writes, or a :meth:`~dictdumper.dumper.Dumper.make_object`
   record.

A format declares its entries in its class body's ``__type__``, under
``# Type registry.`` (:ref:`member-sections`).
:meth:`~dictdumper.dumper.Dumper.__init_subclass__` gives every subclass a registry of
its own, holding only what its body declares, and checks each entry as
:meth:`~dictdumper.dumper.Dumper.register` does: a key that is no type, or a writer
the class has no method for, raises :exc:`TypeError`. The order a registry lists its
entries in is irrelevant.

**A format that writes** :class:`int` **gives** :class:`bool` **an entry of its own**,
ruled in review of :pr:`187` (:issue:`165`). :class:`bool` subclasses :class:`int`, so
without one a user's :class:`int` entry would take every boolean (`Lookup`_).

**The base** :class:`~dictdumper.dumper.Dumper` **holds the fallback records**
(:issue:`151`): an encoder of :mod:`dictdumper.toolkit.dumper` for each built-in and
common standard library type a format may have no form for, which the format's own
entry overrides. A mixin enumeration takes its mixin's entry first, since an
:class:`enum.IntEnum` member is an :class:`int` before it is an :class:`enum.Enum` in
its MRO (`Lookup`_). :meth:`~dictdumper.dumper.Dumper.default` sees only what no entry
takes, so a type that gains a base record stops reaching it.

**A type a later Python builds in has entries only where the interpreter has it**, so
the floor stays where it is (:issue:`584`). :mod:`dictdumper.dumper` holds the type in
a tuple behind a :data:`sys.version_info` gate, as PyPCAPKit gates a name a version
adds rather than probing for it with :func:`getattr`, and the tuple is empty before
that release, so a registry spreads it with :meth:`dict.fromkeys` and names no missing
type. :class:`frozendict`, from Python 3.15, takes each format's :obj:`dict` writer, the
owner's choice on :issue:`581` over sending any mapping there, so
:class:`types.MappingProxyType` and :class:`collections.ChainMap` stay refused. A
:class:`frozendict` is no :obj:`dict`, so an entry of its own names that writer. A
subclass that replaces the :obj:`dict` entry leaves a :class:`frozendict` written by
the format's own writer, and registers the :class:`frozendict` entry too where the two
should be written alike. A :class:`sentinel`, from the same release, is written as a
record of its :func:`repr`, and Tree writes the repr itself, as :data:`Ellipsis` and
:data:`NotImplemented` are, ruled in review of :pr:`589` (:issue:`584`).

**A mixin enumeration member that is a** :class:`str` **is spelt by its characters, one
that is an** :class:`int`, :class:`float` **or** :class:`complex` **by that type's**
:func:`repr`, **and any other by its mixed-in type's** ``__str__`` **unless that is**
:meth:`object.__str__`\ **, else by its** ``str()``, as a key, a block name and a
record's text.
:func:`~dictdumper.utilities.spelling.spell` checks in that order, taking
``_member_type_``'s ``__str__`` unless that is :class:`object`'s: ``3`` for a member
``A = 3`` of an enum mixing in :class:`int`, ``0:00:01`` for a :class:`datetime.timedelta`
one, but ``Q.A`` for a member ``A`` of an enum ``Q`` mixing in :class:`tuple` or
:class:`frozenset`. Ruled on :issue:`256` over spelling it by the first base defining
``__str__``, which would change a subclass that is no member as well.

**A shipped encoder is public, in** :mod:`dictdumper.toolkit`, ruled in review of
:pr:`241` (:issue:`151`): a format's own in the module named after it. The toolkit
imports nothing from :mod:`dictdumper` but :mod:`dictdumper.utilities`, so a subclass
registers one of its encoders with no import cycle.

Lookup
~~~~~~

**A value takes the entry of the first type in its MRO that has one, and of that
type's entries the most derived dumper's** (:issue:`165`).
:meth:`~dictdumper.dumper.Dumper._lookup` walks the value's MRO outside the dumper's,
so the value's type decides first:

*  An entry for a subtype beats one for its base, whichever dumper holds either: a
   subclass's entry for ``class Flag(int)`` takes a ``Flag`` before JSON's
   :class:`int` entry does.
*  An entry for a base type reaches no subtype another entry takes: a subclass's
   :class:`int` entry leaves booleans to the format's :class:`bool` entry, and an
   :class:`object` entry takes only what no other entry takes, so
   :meth:`~dictdumper.dumper.Dumper.default` never runs.
*  A registry is read at lookup time, so an entry reaches a subclass defined before
   it was registered.

:meth:`~dictdumper.dumper.Dumper.encode` converts a value until a writer takes it:

.. mermaid::

   flowchart TD
       accTitle: Dumper.encode conversion loop
       accDescr: Flowchart: object_hook converts a value once, then its entry is looked up. A writer named by the entry writes it, and otherwise its encoder, or the default hook where it has no entry, converts it and the result is looked up again. DumperError is raised once 100 steps are taken, or by the default hook instead of converting.

       V["a value to write"] --> H["object_hook converts it, once"]
       H --> L{"look up its entry"}
       L -->|"a writer name"| W["the writer writes it"]
       L -->|"an encoder, or no entry"| C{"100 steps taken?"}
       C -->|"yes"| E["DumperError:<br/>encoding runs past 100 steps"]
       C -->|"no, an encoder"| N["the encoder converts it"]
       C -->|"no, no entry"| D["default converts it,<br/>or raises DumperError"]
       N --> L
       D --> L

Overriding an Entry
~~~~~~~~~~~~~~~~~~~

**Override an entry by registering on a subclass.** Ruled in review of :pr:`187`
(:issue:`165`): the registry need not keep an entry it replaces, but an override is
made explicit by subclassing, which leaves the shipped dumper as it was. What
:meth:`~dictdumper.dumper.Dumper.register` does with a type ``T``:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Registered on
     - Does
   * - a class outside :mod:`dictdumper` with no entry of its own for ``T``
     - adds one silently, overriding any base's entry for ``T``
   * - a class with an entry of its own for ``T``
     - replaces it, and warns with
       :exc:`~dictdumper.utilities.warnings.RegistryWarning` that it did
   * - a class defined under :mod:`dictdumper`: every shipped dumper, and
       :class:`~dictdumper.dumper.Dumper` itself
     - writes the entry, which reaches every subclass in the process, and warns with
       :exc:`~dictdumper.utilities.warnings.RegistryWarning` to register on a
       subclass instead

The last two warn independently, so a clash on a shipped dumper warns twice.

**dictdumper's own entries do not warn.** A format declares them in its class body,
and code under :mod:`dictdumper` that adds one after the class is defined calls
:meth:`~dictdumper.dumper.Dumper._register`, which warns on a clash alone.

This departs from PyPCAPKit's registry protocol in these ways. No validating wrapper, as
in ``pcapkit.foundation.registry``, sits in front of ``register``, which checks its own
arguments. And where PyPCAPKit's wrappers register onto the shipped class, registering
on a shipped dumper here warns and points to a subclass.

The Per-Instance Hooks
~~~~~~~~~~~~~~~~~~~~~~

**Both hooks stay beside the registry**, ruled in review of :pr:`187` (:issue:`165`):
the registry customises a type per class, the hooks per instance. They are methods a
subclass overrides, so each gets the dumper, its :attr:`~dictdumper.dumper.Dumper.kind`
and options included, where an encoder gets the value alone.

*  :meth:`~dictdumper.dumper.Dumper.object_hook` converts each value once, before its
   entry is looked up: every value a writer writes, at any depth, the items of a record
   an encoder returns included. It does not run on the block itself, on a key, or on
   what an encoder or :meth:`~dictdumper.dumper.Dumper.default` returns, which goes
   straight to the next lookup.
*  :meth:`~dictdumper.dumper.Dumper.default` converts a value no entry takes, and its
   result is looked up in turn. Unless overridden it raises
   :exc:`~dictdumper.utilities.exceptions.DumperError`, naming the value's type.

The Step Cap
~~~~~~~~~~~~

**A value takes at most 100 conversions**, ``_MAX_STEPS`` in :mod:`dictdumper.dumper`,
each a call to an encoder or to :meth:`~dictdumper.dumper.Dumper.default`. Where a
101st would follow, :meth:`~dictdumper.dumper.Dumper.encode` raises
:exc:`~dictdumper.utilities.exceptions.DumperError`, a :exc:`TypeError`, naming the
types the value passed through:

.. code-block:: text

   encoding runs past 100 steps: Ping -> Pong -> Ping

The chain stops at the first type it repeats, so a loop shows its cycle once, and a
chain that never repeats names every type it passed. The call that raised leaves the
file and the dumper as they were, as in the :doc:`write cycle </index>`.

**It is a cap, not a cycle check**, ruled in review of :pr:`187` (:issue:`165`). A
loop among the encoders and :meth:`~dictdumper.dumper.Dumper.default` raises
:exc:`~dictdumper.utilities.exceptions.DumperError` rather than :exc:`RecursionError`,
and a chain revisiting a type is no loop while it ends, as a
:meth:`~dictdumper.dumper.Dumper.default` stepping ``Step(2)`` to ``Step(1)`` to
``Step(0)`` does.

:file:`tests/test_dumper_unit.py` pins these rules: ``TestDumperSubclass`` and
``TestRegistry`` the entries, their lookup, the warnings on a clash and the encoder
loops, ``TestRegisteredEncoder`` and ``TestShippedDumpers`` a subclass's entry and a
shipped dumper's, ``TestHooks`` both hooks and the cap on
:meth:`~dictdumper.dumper.Dumper.default`, and ``TestBooleans`` the :class:`bool`
entries.
