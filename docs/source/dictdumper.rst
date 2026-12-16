DictDumper Package
==================

.. module:: dictdumper

.. versionchanged:: 0.5.0

   Renamed from ``jsformat``.

.. versionremoved:: 0.5.0

   ``jsformat``, now :mod:`dictdumper`, with no alias.

.. versionremoved:: 1.0.0

   ``dictdumper.vuejs`` and its deprecated ``VueJS`` dumper, which was
   ``dictdumper.html.JavaScript`` before 0.8.0 (:issue:`134`).

Table of Contents
-----------------

.. toctree::

   dictdumper.dumper
   dictdumper.formats
   dictdumper.toolkit
   dictdumper.utilities

Class Hierarchy
---------------

Each class subclasses the base of its row directly:

.. list-table::
   :header-rows: 1

   * - Base
     - Subclasses
   * - :class:`~dictdumper.dumper.Dumper`
     - :class:`~dictdumper.formats.json.JSON`,
       :class:`~dictdumper.formats.tree.Tree`,
       :class:`~dictdumper.formats.xml.XML`
   * - :class:`~dictdumper.formats.xml.XML`
     - :class:`~dictdumper.formats.plist.PLIST`

Module Contents
---------------

.. automodule:: dictdumper
   :noindex:
