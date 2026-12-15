Format Registry
===============

.. module:: dictdumper.formats

.. versionadded:: 1.0.0

:mod:`dictdumper.formats` holds the built-in dumpers, a module each, and finds a
dumper by the name of its format: a built-in one, or one another distribution
advertises under the ``dictdumper.formats`` entry-point group.

.. code:: toml

   [project.entry-points."dictdumper.formats"]
   yaml = "dictdumper_yaml:YAML"

.. code:: python

   >>> from dictdumper import get_dumper
   >>> dumper = get_dumper('yaml')(file_name)

Built-in formats
----------------

.. toctree::

   dictdumper.formats.json
   dictdumper.formats.plist
   dictdumper.formats.tree
   dictdumper.formats.xml

Lookup
------

.. autofunction:: dictdumper.formats.get_dumper

Internal utilities
------------------

.. autodata:: dictdumper.formats.GROUP
.. autodata:: dictdumper.formats.BUILTIN
