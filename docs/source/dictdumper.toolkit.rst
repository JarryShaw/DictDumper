Encoding Tools
==============

.. module:: dictdumper.toolkit

.. versionadded:: 1.0.0

:mod:`dictdumper.toolkit` holds the encoders the dumpers register, each returning
a :func:`~dictdumper.utilities.encoding.make_object` record, so a subclass may
register one for a type of its own. It imports nothing from :mod:`dictdumper` but
:mod:`dictdumper.utilities`.

It re-exports the encoders of :mod:`~dictdumper.toolkit.dumper` under their own
names, and a format's under that format's name, as ``plist_encode_buffer`` for
:func:`dictdumper.toolkit.plist.encode_buffer`.

.. toctree::

   dictdumper.toolkit.dumper
   dictdumper.toolkit.json
   dictdumper.toolkit.plist
   dictdumper.toolkit.tree
