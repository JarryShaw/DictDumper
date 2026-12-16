PLIST Dumper
============

.. module:: dictdumper.formats.plist

.. versionadded:: 1.0.0

   Moved here from ``dictdumper.plist`` (:issue:`183`).

.. versionremoved:: 1.0.0

   ``dictdumper.plist``, with no alias (:issue:`183`).

:mod:`dictdumper.formats.plist` contains :class:`~dictdumper.formats.plist.PLIST`
only, which dumps an Apple property list (PLIST) file; :doc:`/usage` has an example.

Dumper Class
------------

.. autoclass:: dictdumper.formats.plist.PLIST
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

   .. rubric:: Functions

   .. automethod:: _append_dict
   .. automethod:: _append_array
   .. automethod:: _append_string
   .. automethod:: _append_data
   .. automethod:: _append_date
   .. automethod:: _append_integer
   .. automethod:: _append_real
   .. automethod:: _append_bool

Internal Utilities
------------------

.. autodata:: dictdumper.formats.plist._HEADER_START
.. autodata:: dictdumper.formats.plist._HEADER_END
