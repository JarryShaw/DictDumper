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
   :members:
   :undoc-members:
   :show-inheritance:

   .. autoattribute:: dictdumper.formats.json.JSON.__type__
   .. autoattribute:: dictdumper.formats.json.JSON._tctr

      Tab level counter.

      :type: :obj:`int`

   .. autoattribute:: dictdumper.formats.json.JSON._hsrt
   .. autoattribute:: dictdumper.formats.json.JSON._hend

   .. autoattribute:: dictdumper.formats.json.JSON._vctr

Internal utilities
------------------

.. autodata:: dictdumper.formats.json._HEADER_START
.. autodata:: dictdumper.formats.json._HEADER_END
