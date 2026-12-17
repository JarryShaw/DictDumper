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
   :maxdepth: 1

   dictdumper.dumper
   dictdumper.formats
   dictdumper.toolkit
   dictdumper.utilities

Class Hierarchy
---------------

Each arrow runs from a base to a class subclassing it directly, and each class links
to its API entry:

.. mermaid::

   flowchart TD
       accTitle: DictDumper class hierarchy
       accDescr: Flowchart: the abstract Dumper is the base of JSON, Tree and the abstract XML, and XML is the base of PLIST.

       Dumper["Dumper<br/>(abstract)"]
       XML["XML<br/>(abstract)"]

       Dumper --> JSON
       Dumper --> Tree
       Dumper --> XML
       XML --> PLIST

       classDef abstract stroke-dasharray: 6 3, font-style: italic
       class Dumper,XML abstract

       click Dumper href "dictdumper.dumper.html#dictdumper.dumper.Dumper"
       click JSON href "dictdumper.formats.json.html#dictdumper.formats.json.JSON"
       click Tree href "dictdumper.formats.tree.html#dictdumper.formats.tree.Tree"
       click XML href "dictdumper.formats.xml.html#dictdumper.formats.xml.XML"
       click PLIST href "dictdumper.formats.plist.html#dictdumper.formats.plist.PLIST"

Module Contents
---------------

.. automodule:: dictdumper
   :noindex:
