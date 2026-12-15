JSON Dumper
===========

.. module:: dictdumper.formats.json

.. versionadded:: 1.0.0

   Moved here from ``dictdumper.json`` (:issue:`183`).

.. versionremoved:: 1.0.0

   ``dictdumper.json``, with no alias (:issue:`183`).

:mod:`dictdumper.formats.json` contains :class:`~dictdumper.formats.json.JSON`
only, which dumps a JavaScript object notation (JSON) file.
Usage sample is described as below.

.. code:: python

   >>> dumper = JSON(file_name)
   >>> dumper(content_dict_1, name=content_name_1)
   >>> dumper(content_dict_2, name=content_name_2)
   ............

Dumper class
------------

.. autoclass:: dictdumper.formats.json.JSON
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Type Registry

   .. autoattribute:: __type__

   .. rubric:: Methods

   .. automethod:: write_block

   .. rubric:: Attributes

   .. autoattribute:: _hsrt
   .. autoattribute:: _hend
   .. autoattribute:: _vctr

   .. rubric:: Data Models

   .. automethod:: __init__

   .. rubric:: Functions

   .. automethod:: _append_object
   .. automethod:: _append_array
   .. automethod:: _append_string
   .. automethod:: _append_date
   .. automethod:: _append_number
   .. automethod:: _append_bool
   .. automethod:: _append_null

Internal utilities
------------------

.. autodata:: dictdumper.formats.json._HEADER_START
.. autodata:: dictdumper.formats.json._HEADER_END
