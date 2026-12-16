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

Dumper Class
------------

.. autoclass:: dictdumper.dumper.Dumper
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind
   .. autoproperty:: filename

   .. rubric:: Type Registry

   .. autoattribute:: __type__
      :no-value:

   .. rubric:: Methods

   .. automethod:: register
   .. automethod:: object_hook
   .. automethod:: default
   .. automethod:: make_object
   .. automethod:: encode
   .. automethod:: write
   .. automethod:: write_block

   .. rubric:: Attributes

   .. autoattribute:: _file
   .. autoattribute:: _sptr
   .. autoattribute:: _tctr
   .. autoattribute:: _hsrt
   .. autoattribute:: _hend

   .. rubric:: Data Models

   .. automethod:: __init_subclass__
   .. automethod:: __init__
   .. automethod:: __call__

   .. rubric:: Utilities

   .. automethod:: _dump_header
   .. automethod:: _append
   .. automethod:: _restore
   .. automethod:: _register
   .. automethod:: _check_entry
   .. automethod:: _lookup
