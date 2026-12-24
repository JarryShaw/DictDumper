Text Escaping
=============

.. module:: dictdumper.utilities.escape

.. versionadded:: 1.0.0

   :func:`encode_string` and :data:`ESCAPE_DCT` move here from
   ``dictdumper.json``, and :func:`encode_xml` from ``dictdumper.plist``
   (:issue:`183`).

:mod:`dictdumper.utilities.escape` escapes text for the formats that quote it.

.. autodata:: dictdumper.utilities.escape.ESCAPE_DCT
.. autodata:: dictdumper.utilities.escape.XML_FORBIDDEN

.. autofunction:: dictdumper.utilities.escape.encode_string
.. autofunction:: dictdumper.utilities.escape.encode_xml
.. autofunction:: dictdumper.utilities.escape.escape_key
