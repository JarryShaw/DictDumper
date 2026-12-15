.. The root document carries the root ``toctree`` directives, which populate the
   global sidebar on every page.

===========================================
DictDumper - Stream Formatted Output Dumper
===========================================

DictDumper is an open source Python library that writes :class:`dict` contents
to a file as a stream of named blocks, in JSON, Apple property list or tree-view
text. The file is a complete document after every block.

.. important::

   DictDumper requires **Python 3.11** or later. CI tests CPython 3.11 to 3.15 and
   PyPy 3.12.

.. .. contents::
..    :depth: 2
..    :local:

.. toctree::
   :maxdepth: 1
   :caption: API Reference
   :hidden:

   dictdumper

.. toctree::
   :maxdepth: 1
   :caption: Guides
   :hidden:

   usage
   formats
   ext

.. toctree::
   :maxdepth: 1
   :caption: Changelog
   :hidden:

   changelog

.. toctree::
   :maxdepth: 1
   :caption: Contributing
   :hidden:

   contributing/testing
   contributing/conventions/index
   contributing/releasing
   contributing/workflows
   contributing/maintenance

About
=====

:mod:`dictdumper` is the formatted output dumper of
`PyPCAPKit <https://github.com/JarryShaw/PyPCAPKit>`__. Each format is a dumper
class:

.. list-table::
   :header-rows: 1

   * - Dumper
     - Writes
   * - :class:`~dictdumper.formats.json.JSON`
     - JSON
   * - :class:`~dictdumper.formats.plist.PLIST`
     - Apple property list, in its XML form
   * - :class:`~dictdumper.formats.tree.Tree`
     - tree-view text
   * - :class:`~dictdumper.formats.xml.XML`
     - nothing itself: the base class of :class:`~dictdumper.formats.plist.PLIST`, for
       XML-based formats
   * - :class:`~dictdumper.dumper.Dumper`
     - nothing itself: the base class a new format subclasses

Each arrow points at the class a dumper subclasses, and each class links to its API
entry:

.. mermaid::

   flowchart BT
       accTitle: DictDumper class hierarchy
       accDescr: Class tree: the abstract Dumper is the base of JSON, Tree and the abstract XML, and XML is the base of PLIST.

       Dumper["Dumper<br/>(abstract)"]
       XML["XML<br/>(abstract)"]

       JSON --> Dumper
       Tree --> Dumper
       XML --> Dumper
       PLIST --> XML
       XML ~~~ Tree ~~~ JSON

       classDef abstract stroke-dasharray: 6 3, font-style: italic
       class Dumper,XML abstract

       click Dumper href "dictdumper.dumper.html#dictdumper.dumper.Dumper"
       click JSON href "dictdumper.formats.json.html#dictdumper.formats.json.JSON"
       click Tree href "dictdumper.formats.tree.html#dictdumper.formats.tree.Tree"
       click XML href "dictdumper.formats.xml.html#dictdumper.formats.xml.XML"
       click PLIST href "dictdumper.formats.plist.html#dictdumper.formats.plist.PLIST"

Write Cycle
-----------

Each call rewrites the file's tail, so the file is a complete document after every
block:

.. figure:: /_static/diagrams/write-cycle.svg
   :figclass: only-light
   :alt: Flowchart: _dump_header writes _hsrt, marks _sptr and writes _hend, leaving a
         complete document. Each call encodes its block in memory, seeks to _sptr,
         writes the block over _hend, moves _sptr to its end and writes _hend after it,
         so the file is complete again. A block that raises while encoding restores the
         dumper and leaves the file untouched.

.. figure:: /_static/diagrams/write-cycle-dark.svg
   :figclass: only-dark
   :alt: Flowchart: _dump_header writes _hsrt, marks _sptr and writes _hend, leaving a
         complete document. Each call encodes its block in memory, seeks to _sptr,
         writes the block over _hend, moves _sptr to its end and writes _hend after it,
         so the file is complete again. A block that raises while encoding restores the
         dumper and leaves the file untouched.

Installation
============

Install the current version from PyPI:

.. code-block:: shell

   pip install dictdumper

Or the development version from the repository's ``develop`` branch (a plain
clone is the released ``main``):

.. code-block:: shell

   git clone -b develop https://github.com/JarryShaw/DictDumper.git
   cd DictDumper
   pip install -e .

From conda:

.. code-block:: shell

   conda install -c jarryshaw dictdumper

Indices and Tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
