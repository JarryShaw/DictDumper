Format Registry
===============

.. module:: dictdumper.formats

.. versionadded:: 1.0.0

:mod:`dictdumper.formats` holds the built-in dumpers, a module each, and finds a
dumper by the name of its format: first among the names registered, which are the
built-in ones and those a class's ``format`` keyword or :func:`register_dumper`
adds, then among those an installed distribution advertises under the
``dictdumper.formats`` entry-point group, whose dumper is imported on lookup.

.. code:: python

   class HTML(Dumper, format='html'):
       ...

   register_dumper('htm', HTML)

.. code:: toml

   [project.entry-points."dictdumper.formats"]
   html = "dictdumper_html:HTML"

.. code:: python

   >>> from dictdumper import get_dumper
   >>> dumper = get_dumper('html')(file_name)

Each name is lowercased where it is registered or looked up, an entry point's
included, so ``get_dumper('JSON')`` finds JSON and a name in another case is the
same name. Registering a name another dumper holds, a built-in one included,
replaces that dumper and warns with
:exc:`~dictdumper.utilities.warnings.RegistryWarning`. Registering the dumper a name
holds, or a built-in name's own, is silent, so ``register_dumper('json', JSON)``
restores JSON.

Built-in Formats
----------------

.. toctree::

   dictdumper.formats.json
   dictdumper.formats.jsonl
   dictdumper.formats.plist
   dictdumper.formats.toml
   dictdumper.formats.tree
   dictdumper.formats.xml
   dictdumper.formats.yaml

Lookup and Registration
-----------------------

.. autofunction:: dictdumper.formats.get_dumper
.. autofunction:: dictdumper.formats.register_dumper

Internal Utilities
------------------

.. autodata:: dictdumper.formats.GROUP
.. autodata:: dictdumper.formats.BUILTIN
