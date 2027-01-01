Usage
=====

A dumper is created on an output file, which it writes at once as an empty
document. Each call appends a block, a :class:`dict`, under its ``name``, and leaves
the file a complete document again. The examples below dump this block, and the JSON
and PLIST files they show indent with tabs, shown as four spaces:

.. code-block:: python

   import datetime

   block = {
       'name': 'Alice',
       'id': 1,
       'admin': False,
       'manager': None,
       'tags': ['staff', 'remote'],
       'joined': datetime.datetime(2020, 1, 31, 20, 15, 10),
       'key': b'\x00\xff',
       'notes': 'Moved to the Paris office after two years in the London one.',
   }

:doc:`formats` has what each format writes a type as.

JSON
----

:class:`~dictdumper.formats.json.JSON` writes each block as a member of one object,
which :func:`json.load` reads after any call:

.. code-block:: python

   from dictdumper import JSON

   JSON('out.json')(block, name='alice')

.. code-block:: json
   :caption: out.json

   {
       "alice": {
           "name": "Alice",
           "id": 1,
           "admin": false,
           "manager": null,
           "tags": [ "staff", "remote" ],
           "joined": "2020-01-31T20:15:10",
           "key": {
               "type": "bytes",
               "value": "\u0000\ufffd",
               "hex": "00ff"
           },
           "notes": "Moved to the Paris office after two years in the London one."
       }
   }

JSON Lines
----------

:class:`~dictdumper.formats.jsonl.JSONL` writes each block as a line of its own, a
JSON object of its name and its value, which :func:`json.loads` reads line by line.
A value is written as JSON writes it, and no block rewrites the lines before it, so
the file can be followed as it grows:

.. code-block:: python

   from dictdumper import JSONL

   dumper = JSONL('out.jsonl')
   dumper({'id': 1, 'tags': ['staff', 'remote']}, name='alice')
   dumper({'id': 2, 'key': b'\x00\xff'}, name='bob')

.. code-block:: text
   :caption: out.jsonl

   {"name": "alice", "value": {"id": 1, "tags": ["staff", "remote"]}}
   {"name": "bob", "value": {"id": 2, "key": {"type": "bytes", "value": "\u0000\ufffd", "hex": "00ff"}}}

Property List
-------------

:class:`~dictdumper.formats.plist.PLIST` writes an Apple property list in its XML
form, each block a key of the top-level ``<dict>``, which :func:`plistlib.load`
reads:

.. code-block:: python

   from dictdumper import PLIST

   PLIST('out.plist')(block, name='alice')

.. code-block:: xml
   :caption: out.plist

   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0">
   <dict>
       <key>alice</key>
       <dict>
           <key>name</key>
           <string>Alice</string>
           <key>id</key>
           <integer>1</integer>
           <key>admin</key>
           <false/>
           <key>manager</key>
           <dict>
               <key>type</key>
               <string>NoneType</string>
               <key>value</key>
               <string>None</string>
           </dict>
           <key>tags</key>
           <array>
               <string>staff</string>
               <string>remote</string>
           </array>
           <key>joined</key>
           <date>2020-01-31T20:15:10Z</date>
           <key>key</key>
           <data>AP8=</data>
           <key>notes</key>
           <string>Moved to the Paris office after two years in the London one.</string>
       </dict>
   </dict>
   </plist>

TOML
----

:class:`~dictdumper.formats.toml.TOML` writes each block as a table of its own,
which :func:`tomllib.load` reads after any call, and no block rewrites the tables
before it. A table's other keys come first, then each :class:`dict` as a sub-table
and each :class:`list` of them as an array of tables:

.. code-block:: python

   from dictdumper import TOML

   TOML('out.toml')(block, name='alice')

.. code-block:: toml
   :caption: out.toml

   [alice]
   name = "Alice"
   id = 1
   admin = false
   tags = [ "staff", "remote" ]
   joined = 2020-01-31T20:15:10
   notes = "Moved to the Paris office after two years in the London one."

   [alice.manager]
   type = "NoneType"
   value = "None"

   [alice.key]
   type = "bytes"
   value = "\u0000�"
   hex = "00ff"

TOML has no null, so ``manager`` is written as the ``NoneType`` record PLIST
writes, a sub-table here, as any other :class:`dict` value is (:doc:`formats`). Nor
does TOML define a table or a key twice, so the dumper refuses a block named as an
earlier one, or holding two keys written alike, such as ``1`` and ``'1'``, with
:exc:`ValueError`. An :class:`int` past 64 bits is written as it is: :mod:`tomllib`
reads it, but TOML specifies 64-bit signed integers, so another reader may refuse
it.

Tree View
---------

:class:`~dictdumper.formats.tree.Tree` writes text to read rather than parse: each
block is its name over a branch per key, and a string whose escaped text passes 40
characters, or the ``width`` the dumper is given, wraps (:doc:`formats`):

.. code-block:: python

   from dictdumper import Tree

   Tree('out.txt')(block, name='alice')

.. code-block:: text
   :caption: out.txt

   alice
     |-- name -> Alice
     |-- id -> 1
     |-- admin -> False
     |-- manager -> NIL
     |-- tags
     |     |--> staff
     |     |--> remote
     |-- joined -> 2020-01-31T20:15:10
     |-- key -> 00 ff
     |-- notes
           |--> Moved to the Paris office after two
                years in the London one.

``Tree('out.txt', width=72)`` would write ``notes`` on its key's row.

YAML
----

:class:`~dictdumper.formats.yaml.YAML` writes each block as a document of a YAML
stream, a mapping of its name and its value, which PyYAML's ``safe_load_all`` reads.
Each string, key and name is quoted, so it reads back as a string, and no block
rewrites the documents before it:

.. code-block:: python

   from dictdumper import YAML

   YAML('out.yaml')(block, name='alice')

.. code-block:: yaml
   :caption: out.yaml

   ---
   name: "alice"
   value:
     "name": "Alice"
     "id": 1
     "admin": false
     "manager": null
     "tags":
       - "staff"
       - "remote"
     "joined": 2020-01-31T20:15:10
     "key": !!binary "AP8="
     "notes": "Moved to the Paris office after two years in the London one."

.. warning::

   A document cut short, as by a writer stopped inside a block, can still load
   without an error, as data the block did not hold, such as a mapping missing the
   keys not yet written.

Appending Blocks
----------------

A block goes after the last, and the file's tail is rewritten after it:

.. code-block:: python

   dumper = JSON('team.json')
   dumper({'id': 1}, name='alice')

.. code-block:: json
   :caption: team.json

   {
       "alice": {
           "id": 1
       }
   }

.. code-block:: python

   dumper({'id': 2}, name='bob')

.. code-block:: json
   :caption: team.json

   {
       "alice": {
           "id": 1
       },
       "bob": {
           "id": 2
       }
   }

A block that raises leaves the file and the dumper as they were, as the
:doc:`write cycle </index>` shows:

.. code-block:: python

   from dictdumper.utilities.exceptions import DumperError

   try:
       dumper({'id': object()}, name='carol')
   except DumperError as error:
       print(error)

.. code-block:: text
   :caption: Output

   unsupported content type: object

.. code-block:: json
   :caption: team.json

   {
       "alice": {
           "id": 1
       },
       "bob": {
           "id": 2
       }
   }

A dumper created on an existing file writes it anew, so a file takes its blocks from
one dumper.

Naming a Block
--------------

``name`` is keyword-only, and defaults to :obj:`None`, which is written as
``None``. A dumper does not check that names differ, or that keys written as text
do, such as ``1`` and ``'1'`` (:doc:`formats`), save TOML, which refuses either
(`TOML`_). :mod:`json` and :mod:`plistlib` keep the last block of a repeated name
and the last value of a repeated key, where JSON Lines and YAML keep each block, on
a line or in a document of its own:

.. code-block:: python

   import json

   dumper = JSON('names.json')
   dumper({'n': 1})
   dumper({'n': 2}, name='x')
   dumper({'n': 3}, name='x')
   with open('names.json', encoding='utf-8') as file:
       print(json.load(file))

.. code-block:: text
   :caption: Output

   {'None': {'n': 1}, 'x': {'n': 3}}

Chaining Calls
--------------

A call returns the dumper, so calls chain:

.. code-block:: python

   Tree('chain.txt')({'a': 1}, name='first')({'b': [1, 2]}, name='second')

.. code-block:: text
   :caption: chain.txt

   first
     |-- a -> 1

   second
     |-- b
           |--> 1
           |--> 2

Choosing a Format by Name
-------------------------

:func:`~dictdumper.formats.get_dumper` finds a dumper by the name its format is
registered under, in any letter case: ``'json'``, ``'jsonl'``, ``'plist'``,
``'toml'``, ``'tree'`` or ``'yaml'`` for a built-in one, the name a dumper's
``format`` class keyword or :func:`~dictdumper.formats.register_dumper` gives it
(:doc:`ext`), and the name another distribution advertises for its own
(:mod:`dictdumper.formats`). That name need not be the dumper's ``kind``, the file
format it writes:

.. code-block:: python

   from dictdumper import get_dumper

   print(get_dumper('plist'))
   tree = get_dumper('tree')('found.txt')
   print(type(tree), tree.kind)

.. code-block:: text
   :caption: Output

   <class 'dictdumper.formats.plist.PLIST'>
   <class 'dictdumper.formats.tree.Tree'> txt

:doc:`ext` covers writing a type another way, and writing a format of your own.
