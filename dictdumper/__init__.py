"""Stream Formatted Output Dumper
====================================

:mod:`dictdumper` writes :class:`dict` contents to a file as a stream of named
blocks, in these formats:

- :class:`~dictdumper.formats.json.JSON` writes JSON;
- :class:`~dictdumper.formats.jsonl.JSONL` writes JSON Lines, a block to a line;
- :class:`~dictdumper.formats.plist.PLIST` writes an Apple property list, in its
  XML form;
- :class:`~dictdumper.formats.toml.TOML` writes TOML, a block to a table;
- :class:`~dictdumper.formats.tree.Tree` writes tree-view text;
- :class:`~dictdumper.formats.yaml.YAML` writes a YAML stream, a block to a
  document.

The abstract base classes write nothing themselves:

- :class:`~dictdumper.dumper.Dumper` is the base class a new format subclasses;
- :class:`~dictdumper.formats.xml.XML` is the base class of
  :class:`~dictdumper.formats.plist.PLIST`, for XML-based formats.

:func:`~dictdumper.formats.get_dumper` finds a dumper by its format's name,
including the formats other distributions advertise under the
``dictdumper.formats`` entry-point group, and
:func:`~dictdumper.formats.register_dumper` registers a dumper under a name for
it to find.

"""

from __future__ import annotations

# Base Class for DictDumper
# NOTE: `as` re-exports them to type checkers without adding them to `__all__`.
from dictdumper.dumper import Dumper as Dumper  # pylint: disable=unused-import,useless-import-alias
from dictdumper.formats.xml import XML as XML  # pylint: disable=unused-import,useless-import-alias

# Utility Classes
from dictdumper.formats.json import JSON
from dictdumper.formats.jsonl import JSONL
from dictdumper.formats.plist import PLIST
from dictdumper.formats.toml import TOML
from dictdumper.formats.tree import Tree
from dictdumper.formats.yaml import YAML

# Format Registry
from dictdumper.formats import get_dumper as get_dumper  # pylint: disable=unused-import,useless-import-alias
from dictdumper.formats import register_dumper as register_dumper  # pylint: disable=unused-import,useless-import-alias

__all__ = ['JSON', 'JSONL', 'PLIST', 'TOML', 'Tree', 'YAML']

# version string
__version__ = '1.2.0'
