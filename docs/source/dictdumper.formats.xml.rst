Base XML Dumper
===============

.. module:: dictdumper.formats.xml

.. versionadded:: 1.0.0

   Moved here from ``dictdumper.xml`` (:issue:`183`).

.. versionremoved:: 1.0.0

   ``dictdumper.xml``, with no alias (:issue:`183`).

.. note::

    Do not use the :class:`~dictdumper.formats.xml.XML` directly.

:mod:`dictdumper.formats.xml` contains :class:`~dictdumper.formats.xml.XML`
only, which dumps an extensible markup language (XML) format
file. Usage sample is described as below.

.. code:: python

   >>> dumper = PLIST(file_name)
   >>> dumper(content_dict_1, name=content_name_1)
   >>> dumper(content_dict_2, name=content_name_2)
   ............

.. todo::

    * Supports more ``dtd`` of XML.

Dumper class
------------

.. autoclass:: dictdumper.formats.xml.XML
   :members:
   :undoc-members:
   :show-inheritance:

   .. autoattribute:: dictdumper.formats.xml.XML.__type__

   .. autoattribute:: dictdumper.formats.xml.XML._tctr

      Tab level counter.

      :type: :obj:`int`

   .. autoattribute:: dictdumper.formats.xml.XML._hsrt
   .. autoattribute:: dictdumper.formats.xml.XML._hend

Internal utilities
------------------

.. autodata:: dictdumper.formats.xml._HEADER_START
.. autodata:: dictdumper.formats.xml._HEADER_END
