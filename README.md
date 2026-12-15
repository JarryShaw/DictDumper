# DictDumper -- Stream Formatted Output Dumper

> For technical and maintenance information, see the
> **[Official Documentation](https://jarryshaw.github.io/DictDumper/)**.

DictDumper is an open-source Python library that writes `dict` contents to a file as a
stream of named blocks, in JSON, Apple property list or tree-view text. The file is a
complete document after every block. [PyPCAPKit](https://github.com/JarryShaw/PyPCAPKit)
uses it as its output dumper.

![Class tree: the abstract Dumper is the base of JSON, Tree and the abstract XML, and XML is the base of PLIST](https://raw.githubusercontent.com/JarryShaw/DictDumper/develop/docs/source/_static/diagrams/hierarchy.svg)

Requires **Python 3.11** or later; CI tests CPython 3.11–3.15 and PyPy 3.12.

## Installation

```shell
pip install dictdumper
```

Or from a clone of `develop` (a plain clone is the released `main`), for unreleased changes and
development:

```shell
git clone -b develop https://github.com/JarryShaw/DictDumper.git
cd DictDumper
pip install -e .
```

From conda:

```shell
conda install -c jarryshaw dictdumper
```

## Usage

A dumper is created on an output file, and each call appends one block under its `name`:

```python
import datetime

import dictdumper

dumper = dictdumper.JSON('out.json')
dumper({'foo': -1, 'bar': 'Hello, world!', 'boo': None}, name='first')
dumper({'when': datetime.datetime(2020, 1, 31, 20, 15, 10),
        'data': b'bytes',
        'list': [1, 2.0, True]}, name='second')
```

```shell
$ cat out.json
{
	"first": {
		"foo": -1,
		"bar": "Hello, world!",
		"boo": null
	},
	"second": {
		"when": "2020-01-31T20:15:10",
		"data": {
			"type": "bytes",
			"value": "bytes",
			"hex": "6279746573"
		},
		"list": [ 1, 2.0, true ]
	}
}
```

`json.load` reads the file after any call, not only the last. A call returns the dumper, so calls
chain. The same two calls on `dictdumper.Tree('out.txt')` write a tree view instead:

```shell
$ cat out.txt
first
  |-- foo -> -1
  |-- bar -> Hello, world!
  |-- boo -> NIL

second
  |-- when -> 2020-01-31T20:15:10
  |-- data -> 62 79 74 65 73
  |-- list
        |--> 1
        |--> 2.0
        |--> True
```

A type a dumper does not write is registered on a subclass, which leaves the shipped dumper
untouched; registering on `dictdumper.JSON` itself also works, but warns:

```python
import decimal

class MyJSON(dictdumper.JSON):
    pass

@MyJSON.register(decimal.Decimal)
def encode_decimal(o):
    return str(o)

MyJSON('out.json')({'price': decimal.Decimal('9.99')}, name='order')  # "price": "9.99"
```

A subclass may also override `object_hook`, which converts each value before its type is looked
up, and `default`, which converts a value no registered type takes; both run per instance.

## Documentation

Each dumper has a page in the [official documentation](https://jarryshaw.github.io/DictDumper/):

| Dumper | Writes |
|---|---|
| [`JSON`](https://jarryshaw.github.io/DictDumper/dictdumper.formats.json.html) | JSON |
| [`PLIST`](https://jarryshaw.github.io/DictDumper/dictdumper.formats.plist.html) | Apple property list, in its XML form |
| [`Tree`](https://jarryshaw.github.io/DictDumper/dictdumper.formats.tree.html) | Tree-view text |
| [`XML`](https://jarryshaw.github.io/DictDumper/dictdumper.formats.xml.html) | Nothing itself: the base class of `PLIST`, for XML-based formats |
| [`Dumper`](https://jarryshaw.github.io/DictDumper/dictdumper.dumper.html) | Nothing itself: the base class a new format subclasses |

Release notes are on the [releases page](https://github.com/JarryShaw/DictDumper/releases);
contribution guidelines are in [CONTRIBUTING.md](CONTRIBUTING.md), and reporting a vulnerability
is covered in [SECURITY.md](SECURITY.md).
