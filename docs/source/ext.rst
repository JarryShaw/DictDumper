Customisation & Extensions
==========================

A subclass of a dumper writes a type its own way, and a subclass of
:class:`~dictdumper.dumper.Dumper` writes a format of its own.

Customising a Type
------------------

Register the type on a subclass, which leaves the shipped dumper as it was. Here a
:class:`~decimal.Decimal` is written as its text rather than its record:

.. code-block:: python

   import decimal

   from dictdumper import JSON


   class PriceJSON(JSON):
       pass


   @PriceJSON.register(decimal.Decimal)
   def encode_decimal(o):
       return str(o)


   PriceJSON('order.json')({'price': decimal.Decimal('9.99')}, name='order')
   JSON('plain.json')({'price': decimal.Decimal('9.99')}, name='order')

.. code-block:: json
   :caption: order.json

   {
       "order": {
           "price": "9.99"
       }
   }

.. code-block:: json
   :caption: plain.json

   {
       "order": {
           "price": {
               "type": "Decimal",
               "value": "9.99"
           }
       }
   }

An encoder returns a value the dumper writes in turn, and the shipped ones are public
in :mod:`dictdumper.toolkit`, so a subclass may register one for a type of its own.
:ref:`registry` has the rules: how a value finds its entry, overriding one, and the
per-instance hooks :meth:`~dictdumper.dumper.Dumper.object_hook` and
:meth:`~dictdumper.dumper.Dumper.default`.

Writing a Dumper
----------------

A format subclasses :class:`~dictdumper.dumper.Dumper`, or
:class:`~dictdumper.formats.xml.XML` for one based on XML, and gives it:

*  :attr:`~dictdumper.dumper.Dumper.kind`, a property giving the file format the
   dumper writes: ``'txt'`` for Tree.
*  :attr:`~dictdumper.dumper.Dumper.__type__`, its entries: each type it has a form
   for, mapped to the name of the method writing it, ``_append_<form>`` by
   convention, or to an encoder. A type it has no entry for takes the base's record,
   where :class:`~dictdumper.dumper.Dumper` holds one (:doc:`formats`), or goes to
   :meth:`~dictdumper.dumper.Dumper.default`, which raises unless overridden.
*  :meth:`~dictdumper.dumper.Dumper.write_block`, which writes one block. A writer
   writes each value it holds with :meth:`~dictdumper.dumper.Dumper.write`, or with
   :meth:`~dictdumper.dumper.Dumper.encode` and the writer it returns where the
   layout depends on the encoded value, as Tree's line breaks do.
*  :attr:`~dictdumper.dumper.Dumper._hsrt` and :attr:`~dictdumper.dumper.Dumper._hend`,
   the header and the tail.
   :meth:`~dictdumper.dumper.Dumper._dump_header` writes both when the dumper is
   created, and each call writes its block where the tail began, then the tail
   again, as the :doc:`write cycle </index>` shows.

State a dumper keeps between blocks, as JSON's ``_vctr`` counts each level's
members to place its commas, is set in ``__init__``. A block that raises restores
the dumper's instance attributes, and the items of each :class:`dict`, :class:`list`
or :class:`set` among them, so a built-in dumper's state comes back whole. A change
inside any other mutable, or inside one nested in those, is the dumper's own to
undo. An option of its own is keyword-only, set before
``super().__init__(fname)`` so that :meth:`~dictdumper.dumper.Dumper._dump_header`
can read it (:ref:`public-signatures`). A built-in dumper lays its class body out
by :ref:`member-sections`.

Samples
~~~~~~~

A dumper writing each block as an HTML description list:

.. code-block:: python

   import decimal
   import html
   from typing import Any, Literal, TextIO

   from dictdumper.dumper import Dumper


   class HTML(Dumper):

       @property
       def kind(self) -> Literal['html']:
           return 'html'

       __type__ = {
           str: '_append_text',
           # NOTE: its own entry, so that an int entry a subclass registers never
           # takes a boolean.
           bool: '_append_text',
           int: '_append_text',
           float: '_append_text',
           type(None): '_append_text',
           dict: '_append_dict',
           # NOTE: an encoder, whose result is written in turn.
           bytes: bytes.hex,
       }

       def write_block(self, value: dict[str, Any], file: TextIO, *, name: str | None) -> None:
           file.write(f'<h2>{html.escape(str(name))}</h2>\n')
           self._append_dict(value, file)

       _hsrt = '<html>\n<body>\n'
       _hend = '</body>\n</html>\n'

       def _append_dict(self, value: dict[str, Any], file: TextIO) -> None:
           file.write('<dl>\n')
           for key, item in value.items():
               file.write(f'<dt>{html.escape(str(key))}</dt>\n<dd>')
               self.write(item, file)
               file.write('</dd>\n')
           file.write('</dl>\n')

       def _append_text(self, value: str | int | float | None, file: TextIO) -> None:
           file.write(html.escape(str(value)))


   HTML('out.html')({'name': 'Ann & Bob', 'key': b'\x00\xff', 'price': decimal.Decimal('9.99')}, name='team')

.. code-block:: html
   :caption: out.html

   <html>
   <body>
   <h2>team</h2>
   <dl>
   <dt>name</dt>
   <dd>Ann &amp; Bob</dd>
   <dt>key</dt>
   <dd>00ff</dd>
   <dt>price</dt>
   <dd><dl>
   <dt>type</dt>
   <dd>Decimal</dd>
   <dt>value</dt>
   <dd>9.99</dd>
   </dl>
   </dd>
   </dl>
   </body>
   </html>

A :class:`~decimal.Decimal` is written as its record, an entry
:class:`~dictdumper.dumper.Dumper` holds.

:func:`~dictdumper.formats.get_dumper` finds a dumper by the name its format is
registered under, which a distribution advertises in the ``dictdumper.formats``
entry-point group (:mod:`dictdumper.formats`). That name need not be its ``kind``:
Tree is registered as ``'tree'`` and writes ``'txt'``. :ref:`test-coverage` has the
tests a built-in dumper brings.
