TOML Dumper
===========

.. module:: dictdumper.formats.toml

.. versionadded:: 1.1.0

:mod:`dictdumper.formats.toml` contains :class:`~dictdumper.formats.toml.TOML`
only, which dumps a TOML file, a table per block; :doc:`/usage` has an example.

Dumper Class
------------

.. autoclass:: dictdumper.formats.toml.TOML
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Type Registry

   .. autoattribute:: __type__
      :no-value:

   .. rubric:: Methods

   .. automethod:: write_block

   .. rubric:: Data Models

   .. automethod:: __init__
   .. automethod:: __call__

   .. rubric:: Utilities

   .. automethod:: _write_table
   .. automethod:: _entries
   .. automethod:: _items
   .. automethod:: _write_array
   .. automethod:: _where

   .. rubric:: Functions

   .. automethod:: _append_table
   .. automethod:: _append_array
   .. automethod:: _append_string
   .. automethod:: _append_date
   .. automethod:: _append_number
   .. automethod:: _append_bool
   .. automethod:: _append_null
