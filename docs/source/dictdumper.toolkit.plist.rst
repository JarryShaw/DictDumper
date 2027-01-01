PLIST Records
=============

.. module:: dictdumper.toolkit.plist

.. versionadded:: 1.0.0

:mod:`dictdumper.toolkit.plist` holds the encoders
:class:`~dictdumper.formats.plist.PLIST` registers for the values a property list
has no element for. :class:`~dictdumper.formats.toml.TOML` registers
:func:`encode_none` too, and :class:`~dictdumper.formats.yaml.YAML`
:func:`encode_buffer`.

.. autofunction:: dictdumper.toolkit.plist.encode_none
.. autofunction:: dictdumper.toolkit.plist.encode_buffer
