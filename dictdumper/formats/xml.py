"""Base XML Dumper
=====================

.. note::

    Do not use the :class:`~dictdumper.formats.xml.XML` directly.

:mod:`dictdumper.formats.xml` contains :class:`~dictdumper.formats.xml.XML`
only, which dumps an extensible markup language (XML) format
file. Usage sample is described as below.

.. code:: python

    >>> dumper = PLIST(file_name)
    >>> dumper(content_dict_1, name=content_name_1)
    >>> dumper(content_dict_2, name=content_name_2)
    ............

.. todo::

    * Supports more ``dtd`` of XML.

"""
# TODO: Supports more ``dtd`` of XML.  # pylint: disable=fixme

import abc
from typing import Any, TextIO

from dictdumper.dumper import Dumper

__all__ = ['XML']

#: XML head string.
_HEADER_START = '''\
<?xml version="1.0" encoding="UTF-8"?>
<content>
'''

#: XML tail string.
_HEADER_END = '''\
</content>
'''


class XML(Dumper):
    """Dump extensible markup language (XML) file.

    Note:
        This is a base dumper for XML format. No ``dtd`` supported.

    .. code:: python

        >>> dumper = PLIST(file_name)
        >>> dumper(content_dict_1, name=content_name_1)
        >>> dumper(content_dict_2, name=content_name_2)
        ............

    Attributes:
        _file: output file name
        _sptr: indicates start of appending point (file pointer)
        _tctr: tab level counter
        _hsrt: start string (:data:`~dictdumper.formats.xml._HEADER_START`)
        _hend: end string (:data:`~dictdumper.formats.xml._HEADER_END`)

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> str:
        """File format of current dumper."""
        return 'xml'

    ##########################################################################
    # Methods.
    ##########################################################################

    @abc.abstractmethod
    def write_block(self, value: dict[str, Any], file: TextIO, *, name: str | None) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: output file
            name: name of current content block

        """

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: XML head string.
    _hsrt = _HEADER_START
    #: XML tail string.
    _hend = _HEADER_END
