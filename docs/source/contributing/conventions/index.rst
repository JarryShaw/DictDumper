House Conventions
=================

.. important::

   The pages below record **design rulings** for :mod:`dictdumper`: decisions not
   derivable from the code, which a maintainer or an automated contributor would
   otherwise rediscover from a closed issue thread. Each ruling names where it was
   settled. DictDumper adopts PyPCAPKit's conventions for 1.0.0 (:issue:`126`), so
   a rule that names no issue is carried over from PyPCAPKit's page of the same
   name, or from *Protocol Member Order* for :ref:`member-sections` and *The
   Registry Protocol* for :ref:`registry`.

   What each page governs:

   * :ref:`process` -- the repository rather than any of its code;
   * :ref:`documentation` -- the prose itself, on these pages and in the API
     reference, rather than any code at all;
   * :ref:`test-coverage` -- what the test suite has to prove;
   * :ref:`public-signatures` -- how a dumper takes its arguments;
   * :ref:`registry` -- what writes a value: a dumper's ``__type__``, how an entry
     is overridden, and the hooks beside it;
   * :ref:`member-sections` -- the section comments a class body is laid out
     under.

   **A ruling that stays in its thread is a ruling that gets rediscovered.** So a
   question answered in a way the code cannot express on its own -- a
   classification, a naming rule, a deliberate asymmetry -- is written onto the page
   that covers it in the same change that implements it.

.. toctree::
   :maxdepth: 1

   process
   documentation
   test-coverage
   public-signatures
   registry
   member-sections
