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
   :members:
   :undoc-members:
   :show-inheritance:

   .. autoattribute:: dictdumper.formats.tree.Tree.__type__
   .. autoattribute:: dictdumper.formats.tree.Tree._tctr

      Tab level counter.

      :type: :obj:`int`

   .. autoattribute:: dictdumper.formats.tree.Tree._hsrt
   .. autoattribute:: dictdumper.formats.tree.Tree._hend

   .. autoattribute:: dictdumper.formats.tree.Tree._nctr
   .. autoattribute:: dictdumper.formats.tree.Tree._bctx

Internal utilities
------------------

.. autodata:: dictdumper.formats.tree._HEADER_START
.. autodata:: dictdumper.formats.tree._HEADER_END
