.. The root document carries the root ``toctree`` directives, which populate the
   global sidebar on every page.

===========================================
DictDumper - Stream Formatted Output Dumper
===========================================

DictDumper is an open source Python library that writes :class:`dict` contents
to a file as a stream of named blocks, in JSON, JSON Lines, Apple property list,
TOML, tree-view text or YAML. The file is a complete document after every block.

.. important::

   DictDumper requires **Python 3.8** or later. CI tests CPython 3.11–3.15 and
   PyPy 3.12.

.. .. contents::
..    :depth: 2
..    :local:

.. toctree::
   :maxdepth: 1
   :caption: API Reference
   :hidden:

   dictdumper/index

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
   * - :class:`~dictdumper.formats.jsonl.JSONL`
     - JSON Lines, a block to a line
   * - :class:`~dictdumper.formats.plist.PLIST`
     - Apple property list, in its XML form
   * - :class:`~dictdumper.formats.toml.TOML`
     - TOML, a block to a table
   * - :class:`~dictdumper.formats.tree.Tree`
     - tree-view text
   * - :class:`~dictdumper.formats.yaml.YAML`
     - a YAML stream, a block to a document
   * - :class:`~dictdumper.formats.xml.XML`
     - nothing itself: the base class of :class:`~dictdumper.formats.plist.PLIST`, for
       XML-based formats
   * - :class:`~dictdumper.dumper.Dumper`
     - nothing itself: the base class a new format subclasses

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

.. _below-3-11:

Below Python 3.11
-----------------

On Python 3.8 to 3.10, :mod:`dictdumper.utilities.compat` ports what the standard
library lacks, so each format writes what 3.11 writes, a combined flag's name
included, and :func:`~dictdumper.formats.get_dumper` reads one distribution of each
name, as 3.10 does (:issue:`639`). What remains different there:

* a traceback prints no note :mod:`dictdumper` adds to an exception, which keeps it
  in ``__notes__``;
* :func:`typing.get_type_hints` raises on :mod:`dictdumper`'s annotations below
  3.10, which spell a union with ``|``;
* Tree writes a combined flag as its :func:`repr`, which names its members from the
  highest value down below 3.11, as ``<Perm.W|R: 3>`` for 3.11's ``<Perm.R|W: 3>``;
* ``~`` of a flag can differ: an :class:`enum.IntFlag` member's is negative, as
  ``~Bits.A`` is ``-2`` where 3.11's is ``2``, and an :class:`enum.Flag`'s can keep
  a multi-bit member 3.11 drops, and each format writes that value;
* 3.8's :mod:`ipaddress` refuses a scoped IPv6 address, such as ``fe80::1%eth0``;
* on PyPy 3.10, for a :class:`str` subclass whose ``__len__`` returns 0, JSON,
  JSONL and YAML write ``""`` wherever it is, the name included, TOML ``""`` as a
  value or a list item, and Tree ``NIL`` as a value or a list item and nothing as
  a key whose value it writes on the lines below, since PyPy's ``str.__str__``
  keeps that ``__len__``;
* building from the source distribution needs Python 3.10, which the ``setuptools``
  it builds with requires, so 3.8 and 3.9 install the wheel.

.. _extras:

Extras
------

The extras are for working on :mod:`dictdumper` itself, installed from a clone as
``pip install -e '.[test,docs]'``:

.. list-table::
   :header-rows: 1
   :widths: 14 40 46

   * - Extra
     - Installs
     - For
   * - ``docs``
     - ``Sphinx>=9.0``, ``furo``, ``sphinx-autodoc-typehints``,
       ``sphinxext-opengraph``, ``sphinx-copybutton`` and ``sphinxcontrib-mermaid``
     - building these docs, and the tests gated on Sphinx, furo or Jinja2
   * - ``test``
     - ``pytest``, ``pytest-timeout``, ``coverage``, ``isort``, ``PyYAML``, ``packaging``,
       ``tomli; python_version < '3.11'`` and ``tzdata; sys_platform == 'win32'``
     - running :doc:`the test suite <contributing/testing>`

Indices and Tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
