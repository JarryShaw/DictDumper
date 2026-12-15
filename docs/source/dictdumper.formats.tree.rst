Tree-View Dumper
================

.. module:: dictdumper.formats.tree

.. versionadded:: 1.0.0

   Moved here from ``dictdumper.tree`` (:issue:`183`).

.. versionremoved:: 1.0.0

   ``dictdumper.tree``, with no alias (:issue:`183`).

:mod:`dictdumper.formats.tree` contains :class:`~dictdumper.formats.tree.Tree`
only, which dumps a tree-view text (TXT) format file. Usage
sample is described as below.

.. code:: python

    >>> dumper = Tree(filename)
    >>> dumper(content_dict_1, name=contentname_1)
    >>> dumper(content_dict_2, name=contentname_2)
    ............

Dumper class
------------

.. autoclass:: dictdumper.formats.tree.Tree
   :no-members:
   :show-inheritance:

   .. rubric:: Properties

   .. autoproperty:: kind

   .. rubric:: Type Registry

   .. autoattribute:: __type__

   .. rubric:: Methods

   .. automethod:: check_newline
   .. automethod:: write_block

   .. rubric:: Attributes

   .. autoattribute:: _nctr
   .. autoattribute:: _bctx
   .. autoattribute:: _hsrt
   .. autoattribute:: _hend

   .. rubric:: Functions

   .. automethod:: _append_branch
   .. automethod:: _append_array
   .. automethod:: _append_string
   .. automethod:: _append_bytes
   .. automethod:: _append_date
   .. automethod:: _append_number
   .. automethod:: _append_bool
   .. automethod:: _append_none

Internal utilities
------------------

.. autodata:: dictdumper.formats.tree._HEADER_START
.. autodata:: dictdumper.formats.tree._HEADER_END
