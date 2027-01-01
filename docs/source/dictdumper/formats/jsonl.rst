JSON Lines Dumper
=================

.. module:: dictdumper.formats.jsonl

.. versionadded:: 1.1.0

:mod:`dictdumper.formats.jsonl` contains :class:`~dictdumper.formats.jsonl.JSONL`
only, which dumps a JSON Lines file; :doc:`/usage` has an example.

Dumper Class
------------

.. autoclass:: dictdumper.formats.jsonl.JSONL
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Methods

   .. automethod:: write_block

   .. rubric:: Functions

   .. automethod:: _append_object
   .. automethod:: _append_array
