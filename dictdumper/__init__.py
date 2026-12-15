"""Stream Formatted Output Dumper
====================================

:mod:`dictdumper` is an open source Python program works as a
stream formatted output dumper. Currently, it supports
following formats:

- :class:`~dictdumper.dumper.Dumper`

  Abstract base class of all dumpers.

- :class:`~dictdumper.formats.json.JSON`

  Dump JavaScript object notation (``JSON``) format file.

- :class:`~dictdumper.formats.plist.PLIST`

  Dump Apple property list (``PLIST``) format file.

- :class:`~dictdumper.formats.tree.Tree`

  Dump tree-view text (``TXT``) format file.

- :class:`~dictdumper.formats.xml.XML`

  Dump extensible markup language (``XML``) file;
  this is an abstract base class

``get_dumper`` finds a dumper by its format's name, including the formats other
distributions advertise under the ``dictdumper.formats`` entry-point group.

"""
# Base Class for DictDumper
# NOTE: `as` re-exports them to type checkers without adding them to `__all__`.
from dictdumper.dumper import Dumper as Dumper  # pylint: disable=unused-import,useless-import-alias
from dictdumper.formats.xml import XML as XML  # pylint: disable=unused-import,useless-import-alias

# Utility Classes
from dictdumper.formats.json import JSON
from dictdumper.formats.plist import PLIST
from dictdumper.formats.tree import Tree

# Format Registry
from dictdumper.formats import get_dumper as get_dumper  # pylint: disable=unused-import,useless-import-alias

__all__ = ['JSON', 'PLIST', 'Tree']

# version string
__version__ = '1.0.0a1'
