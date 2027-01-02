"""JSON Lines Dumper
=======================

:mod:`dictdumper.formats.jsonl` contains :class:`~dictdumper.formats.jsonl.JSONL`
only, which dumps a JSON Lines file. Usage sample is described as below.

.. code:: python

    >>> dumper = JSONL(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

"""

from __future__ import annotations

from typing import Any, Literal, TextIO

from dictdumper.formats.json import JSON
from dictdumper.utilities.escape import encode_string
from dictdumper.utilities.spelling import spell

__all__ = ['JSONL']


class JSONL(JSON):
    """Dump JSON Lines format file.

    .. code:: python

        >>> dumper = JSONL(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Each block is one line, ``{"name": <name>, "value": <block>}`` and a line
    feed, laid out as :func:`json.dumps` lays out an object. The file has no head
    or tail, so a block never rewrites the lines before it: the file can be
    followed as it grows, and a write cut short loses its own line alone. A value
    is written as :class:`~dictdumper.formats.json.JSON` writes it, its records,
    hooks and escapes included, and the name as JSON writes a block name, a
    string.

    .. versionadded:: 1.1.0

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> Literal['jsonl']:  # type: ignore[override]
        """File format of current dumper."""
        return 'jsonl'

    ##########################################################################
    # Methods.
    ##########################################################################

    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: text stream the block goes to, positioned where it starts;
                it supports ``write``, ``seek`` and ``tell``
            name: name of current content block

        """
        file.write(f'{{"name": "{encode_string(spell(name))}", "value": ')
        self._append_object(value, file)
        file.write('}\n')

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: JSON Lines head string: none.
    _hsrt = ''
    #: JSON Lines tail string: none.
    _hend = ''

    ##########################################################################
    # Functions.
    ##########################################################################

    def _append_object(self, value: dict[Any, Any], file: TextIO) -> None:
        """Call this function to write object contents, on one line.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write('{')
        for index, (item, text) in enumerate(value.items()):
            file.write(f'{", " if index else ""}"{encode_string(spell(item))}": ')
            self.write(text, file)
        file.write('}')

    def _append_array(self, value: list[Any], file: TextIO) -> None:
        """Call this function to write array contents, on one line.

        Args:
            value: content to be dumped
            file: text stream the block goes to

        """
        file.write('[')
        for index, item in enumerate(value):
            if index:
                file.write(', ')
            self.write(item, file)
        file.write(']')
