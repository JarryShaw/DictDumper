Registered Formats
==================

.. module:: dictdumper.utilities.registry

.. versionadded:: 1.0.0

:mod:`dictdumper.utilities.registry` holds the dumpers by the name of their
format, which :func:`~dictdumper.formats.get_dumper` looks up, and :func:`hold`,
which registers one. It sits in :mod:`dictdumper.utilities`, so that
:meth:`~dictdumper.dumper.Dumper.__init_subclass__` registers a class without
importing :mod:`dictdumper.formats`, which imports the dumpers.

.. autodata:: dictdumper.utilities.registry.FORMATS
   :no-value:

.. autofunction:: dictdumper.utilities.registry.hold
