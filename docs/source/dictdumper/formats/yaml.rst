YAML Dumper
===========

.. module:: dictdumper.formats.yaml

.. versionadded:: 1.1.0

:mod:`dictdumper.formats.yaml` contains :class:`~dictdumper.formats.yaml.YAML`
only, which dumps a YAML stream, a document per block; :doc:`/usage` has an example.

Dumper Class
------------

.. autoclass:: dictdumper.formats.yaml.YAML
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Type Registry

   .. autoattribute:: __type__
      :no-value:

   .. rubric:: Methods

   .. automethod:: write_block

   .. rubric:: Functions

   .. automethod:: _append_mapping
   .. automethod:: _append_sequence
   .. automethod:: _append_string
   .. automethod:: _append_date
   .. automethod:: _append_number
   .. automethod:: _append_bool
   .. automethod:: _append_null
   .. automethod:: _append_binary
