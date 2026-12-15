PLIST Dumper
============

.. module:: dictdumper.formats.plist

.. versionadded:: 1.0.0

   Moved here from ``dictdumper.plist`` (:issue:`183`).

.. versionremoved:: 1.0.0

   ``dictdumper.plist``, with no alias (:issue:`183`).

:mod:`dictdumper.formats.plist` contains :class:`~dictdumper.formats.plist.PLIST`
only, which dumps an Apple property list (PLIST) file. Usage
sample is described as below.

Dumper class
------------

.. autoclass:: dictdumper.formats.plist.PLIST
   :members:
   :undoc-members:
   :show-inheritance:

   .. autoattribute:: dictdumper.formats.plist.PLIST.__type__
   .. autoattribute:: dictdumper.formats.plist.PLIST._tctr

      Tab level counter.

      :type: :obj:`int`

   .. autoattribute:: dictdumper.formats.plist.PLIST._hsrt
   .. autoattribute:: dictdumper.formats.plist.PLIST._hend

Internal utilities
------------------

.. autodata:: dictdumper.formats.plist._HEADER_START
.. autodata:: dictdumper.formats.plist._HEADER_END
