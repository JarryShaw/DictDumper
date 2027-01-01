<p align="center"><img src="https://raw.githubusercontent.com/JarryShaw/DictDumper/main/docs/DictDumper.svg" alt="DictDumper logo" width="160"></p>

# DictDumper -- Stream Formatted Output Dumper

> For technical and maintenance information, see the
> **[Official Documentation](https://jarryshaw.github.io/DictDumper/)**.

DictDumper is an open-source Python library that writes `dict` contents to a file as a
stream of named blocks, in JSON, JSON Lines, Apple property list, TOML, tree-view text or
YAML. The file is a complete document after every block. [PyPCAPKit](https://github.com/JarryShaw/PyPCAPKit)
uses it as its output dumper.

Requires **Python 3.11** or later; CI tests CPython 3.11–3.15 and PyPy 3.12.

## Features

| Feature | What it does |
|---|---|
| 📝 **Streaming output** | A dumper [appends each `dict`](https://jarryshaw.github.io/DictDumper/usage.html#appending-blocks) to its JSON, JSON Lines, PLIST, TOML, Tree or YAML file as a named block, and a block that raises leaves the file as it was. |
| 🔄 **Type mappings** | Each format writes [the common built-in and standard library types](https://jarryshaw.github.io/DictDumper/formats.html), `bytes`, `datetime` and `Decimal` among them, in a form of its own, as a record naming the type, as its `repr` or as its ISO 8601 text, and an `IntEnum`, `IntFlag` or `StrEnum` member, or one of an enumeration mixing in `str`, as its value. |
| 🔧 **Type registry** | A subclass [registers how it writes a type](https://jarryshaw.github.io/DictDumper/ext.html#customising-a-type), leaving the shipped dumper as it is, and overrides `object_hook` or `default` to convert values per instance. |
| 🧰 **Encoders** | The shipped encoders are public in [`dictdumper.toolkit`](https://jarryshaw.github.io/DictDumper/dictdumper/toolkit/index.html), so a subclass can register one for a type of its own. |
| 🧩 **New formats** | A format of your own [subclasses `Dumper`](https://jarryshaw.github.io/DictDumper/ext.html#writing-a-dumper), and `get_dumper` finds it by name, as it finds the built-in ones, once the class statement's `format` keyword or `register_dumper` registers it, or a distribution advertises it under the `dictdumper.formats` entry-point group. |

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

The `docs` and `test` extras are for working on DictDumper itself, and are listed under
[Extras](https://jarryshaw.github.io/DictDumper/#extras) in the documentation.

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

How a dumper writes a type is registered on a subclass, which leaves the shipped dumper as it is;
registering on `dictdumper.formats.json.JSON` itself also works, but warns. Here a `Decimal` is
written as its text rather than its built-in record:

```python
import decimal

class MyJSON(dictdumper.JSON):
    pass

@MyJSON.register(decimal.Decimal)
def encode_decimal(o):
    return str(o)

MyJSON('out.json')({'price': decimal.Decimal('9.99')}, name='order')  # "price": "9.99"
```

The shipped encoders are public in `dictdumper.toolkit`, so a subclass can reuse one:
`MyJSON.register(collections.UserList, dictdumper.toolkit.encode_items)` records a `UserList` as
a `tuple` is recorded.

A subclass may also override `object_hook`, which converts each value inside a block before its
type is looked up, and `default`, which converts a value no registered type takes, so none of the
standard library types every dumper records; both run per instance.

## Documentation

The [official documentation](https://jarryshaw.github.io/DictDumper/) covers
[using the dumpers](https://jarryshaw.github.io/DictDumper/usage.html),
[what each writes a type as](https://jarryshaw.github.io/DictDumper/formats.html) and
[writing a dumper](https://jarryshaw.github.io/DictDumper/ext.html), and has a page per dumper:

| Dumper | Writes |
|---|---|
| [`JSON`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/json.html) | JSON |
| [`JSONL`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/jsonl.html) | JSON Lines, a block to a line |
| [`PLIST`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/plist.html) | Apple property list, in its XML form |
| [`TOML`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/toml.html) | TOML, a block to a table |
| [`Tree`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/tree.html) | Tree-view text |
| [`YAML`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/yaml.html) | A YAML stream, a block to a document |
| [`XML`](https://jarryshaw.github.io/DictDumper/dictdumper/formats/xml.html) | Nothing itself: the base class of `PLIST`, for XML-based formats |
| [`Dumper`](https://jarryshaw.github.io/DictDumper/dictdumper/dumper.html) | Nothing itself: the base class a new format subclasses |

Release notes are in the [changelog](https://jarryshaw.github.io/DictDumper/changelog.html);
contribution guidelines are in
[CONTRIBUTING.md](https://github.com/JarryShaw/DictDumper/blob/main/CONTRIBUTING.md), and
reporting a vulnerability is covered in
[SECURITY.md](https://github.com/JarryShaw/DictDumper/blob/main/SECURITY.md).
