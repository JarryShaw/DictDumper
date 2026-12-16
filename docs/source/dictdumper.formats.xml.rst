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
only, the base of an XML-based format such as
:class:`~dictdumper.formats.plist.PLIST`; :doc:`/ext` covers writing one.

.. todo::

    * Supports more ``dtd`` of XML.

Dumper Class
------------

.. autoclass:: dictdumper.formats.xml.XML
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Type Registry

   .. autoattribute:: __type__
      :no-value:

   .. rubric:: Methods

   .. automethod:: write_block

   .. rubric:: Attributes

   .. autoattribute:: _hsrt
   .. autoattribute:: _hend

Internal Utilities
------------------

.. autodata:: dictdumper.formats.xml._HEADER_START
.. autodata:: dictdumper.formats.xml._HEADER_END
