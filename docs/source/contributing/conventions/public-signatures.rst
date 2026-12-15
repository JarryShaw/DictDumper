.. _public-signatures:

Public Signatures
-----------------

How a dumper takes its arguments: :class:`~dictdumper.dumper.Dumper` and every class
deriving from it, the built-in dumpers and a user's subclass alike. The owner ruled on
:issue:`136` that 1.0.0 adopts PyPCAPKit's public-signature rules (:issue:`126`).

The Rules
~~~~~~~~~

#. **The primary input stays positional, and everything after it is keyword-only**,
   so adding a parameter moves no other: a constructor takes ``fname``, and a call
   takes ``value`` then a keyword-only ``name``.
#. **A keyword set is closed.** An unknown keyword raises :exc:`TypeError` before the
   file is written, never accepted and ignored.

.. code-block:: python

   Dumper(fname)
   dumper(value, *, name=None)

:meth:`~dictdumper.dumper.Dumper.make_object` keeps ``**fields``: its keywords are
the fields of the record it builds, data rather than options.

**A format's hooks take their inputs positionally**, as :issue:`165` set them:
``encode(o)``, ``write(o, file)`` and ``write_block(value, file, *, name)``, whose
``name`` is keyword-only as on the call.

Subclass Options
~~~~~~~~~~~~~~~~

**A subclass that takes an option declares it on its own** ``__init__``,
keyword-only after ``fname``, sets it on the instance, and then calls
``super().__init__(fname)``, which writes the file's head and tail through
``_dump_header``. No dumper defines ``__new__``, so ``__init__`` alone holds the
keyword set, and the subclass's set is closed as the base's is.

:file:`tests/test_package_unit.py`'s ``TestSignatures`` pins the built-in signatures,
the hooks' included, and :file:`tests/test_dumper_unit.py`'s ``TestClosedKeywords``
the refusals, a subclass's option included.

Incompatible Changes
~~~~~~~~~~~~~~~~~~~~

**An incompatible signature change is made outright, with no shim.** A shim taking the
old arguments hides what the call accepts from its signature, which these rules exist
to show. So 1.0.0 refuses a positional ``name``, and a caller passes it by keyword.
