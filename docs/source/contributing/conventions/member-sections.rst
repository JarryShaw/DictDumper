.. _member-sections:

Member Sections
---------------

A class body is laid out under section comments, each a banner of ``#`` lines around
one title:

.. code-block:: python

   class JSON(Dumper):

       ##########################################################################
       # Properties.
       ##########################################################################

       @property
       def kind(self) -> Literal['json']:
           ...

The Meanings
~~~~~~~~~~~~

These comments carry a meaning, the same in every class body that uses section
comments:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Comment
     - Holds
   * - ``# Properties.``
     - every ``@property``
   * - ``# Methods.``
     - every public method
   * - ``# Data models.``
     - every dunder method, ``__init__`` and ``__call__`` included
   * - ``# Utilities.``
     - every other private method

They run in that order. **A topic section keeps what it gathers.** It sits where
its members are read (:issue:`148`): ``# Type registry.``, the dumper's
``__type__``, between ``# Properties.`` and ``# Methods.``; ``# Attributes.``, the
class attributes and the instance annotations, between ``# Methods.`` and
``# Data models.``; and ``# Functions.``, the ``_append_<kind>`` writers
``__type__`` names, last. A class leaves out a section it has nothing for.

**No member sits above a class's first section comment.** A small helper class may
take no section comments at all, as the in-memory record
:class:`~dictdumper.utilities.io.Record` does; these rules bind a class that has them.

:file:`tests/project/test_member_sections.py` holds every class under
:file:`dictdumper/` to these meanings and their order, with the topic sections in
their places, ``__type__`` under ``# Type registry.`` and every other name the body
assigns or annotates under ``# Attributes.``, and fails a member above the first
comment. An API page titles a class's members by these sections
(:ref:`documentation-member-lists`).
