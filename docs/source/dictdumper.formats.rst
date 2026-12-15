Format Registry
===============

.. module:: dictdumper.formats

:mod:`dictdumper.formats` finds a dumper by the name of its format: a built-in
one, or one another distribution advertises under the ``dictdumper.formats``
entry-point group.

.. code:: toml

   [project.entry-points."dictdumper.formats"]
   yaml = "dictdumper_yaml:YAML"

.. code:: python

   >>> from dictdumper import get_dumper
   >>> dumper = get_dumper('yaml')(file_name)

Lookup
------

.. autofunction:: dictdumper.formats.get_dumper

.. autoexception:: dictdumper.formats.FormatError
   :members:
   :undoc-members:
   :show-inheritance:

Internal utilities
------------------

.. autodata:: dictdumper.formats.GROUP
.. autodata:: dictdumper.formats.BUILTIN
