Shared Records
==============

.. module:: dictdumper.toolkit.dumper

.. versionadded:: 1.0.0

:mod:`dictdumper.toolkit.dumper` holds the encoders
:class:`~dictdumper.dumper.Dumper` registers, and so every dumper inherits: a
record for each built-in and common standard library type a format may have no
native form for.

.. autofunction:: dictdumper.toolkit.dumper.encode_items
.. autofunction:: dictdumper.toolkit.dumper.encode_text
.. autofunction:: dictdumper.toolkit.dumper.encode_complex
.. autofunction:: dictdumper.toolkit.dumper.encode_span
.. autofunction:: dictdumper.toolkit.dumper.encode_timedelta
.. autofunction:: dictdumper.toolkit.dumper.encode_timezone
.. autofunction:: dictdumper.toolkit.dumper.encode_zone
.. autofunction:: dictdumper.toolkit.dumper.encode_enum
.. autofunction:: dictdumper.toolkit.dumper.encode_deque
.. autofunction:: dictdumper.toolkit.dumper.encode_array
.. autofunction:: dictdumper.toolkit.dumper.encode_namespace
