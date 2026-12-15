Base Dumper
===========

.. module:: dictdumper.dumper

.. versionadded:: 0.5.0

.. versionremoved:: 1.0.0

   ``dictdumper.dumper.deprecated``, which marked a class deprecated
   (:issue:`134`).

:mod:`~dictdumper.dumper` contains :class:`~dictdumper.dumper.Dumper` only,
which is an abstract base class for all dumpers, eg.
:class:`~dictdumper.formats.json.JSON`, :class:`~dictdumper.formats.plist.PLIST`,
:class:`~dictdumper.formats.tree.Tree`, and :class:`~dictdumper.formats.xml.XML`.

Dumper class
------------

.. autoclass:: dictdumper.dumper.Dumper
   :members:
   :undoc-members:
   :show-inheritance:

   .. autoattribute:: dictdumper.dumper.Dumper.__type__
   .. autoattribute:: dictdumper.dumper.Dumper._sptr
   .. autoattribute:: dictdumper.dumper.Dumper._tctr

   .. autoattribute:: dictdumper.dumper.Dumper._hsrt
   .. autoattribute:: dictdumper.dumper.Dumper._hend
