"""Base XML Dumper
=====================

.. note::

    Do not use the :class:`~dictdumper.formats.xml.XML` directly.

:mod:`dictdumper.formats.xml` contains :class:`~dictdumper.formats.xml.XML`
only, the abstract base of an XML-based format such as
:class:`~dictdumper.formats.plist.PLIST`, used as below.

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
    """Abstract base class of an XML-based dumper.

    Note:
        No ``dtd`` supported.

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

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.8.0

       No longer warns that it is deprecated when instantiated.

    .. versionchanged:: 1.0.0

       Abstract, so instantiating it raises :exc:`TypeError` (:issue:`135`).

    """

    ##########################################################################
    # Properties.
    ##########################################################################

    @property
    def kind(self) -> str:
        """File format of current dumper."""
        return 'xml'

    ##########################################################################
    # Type registry.
    ##########################################################################

    #: Entries this class registers, by type. It registers none;
    #: :class:`~dictdumper.formats.plist.PLIST` registers the types it writes.
    #:
    #: .. versionadded:: 0.8.0
    #:
    #:    Inherited from :class:`~dictdumper.dumper.Dumper`, and empty.
    #:
    #: .. versionchanged:: 0.8.1
    #:
    #:    An empty tuple.
    #:
    #: .. versionchanged:: 1.0.0
    #:
    #:    Its own, still empty, and an entry registered on it applies to its
    #:    subclasses (:issue:`165`).
    __type__ = {}

    ##########################################################################
    # Methods.
    ##########################################################################

    @abc.abstractmethod
    def write_block(self, value: dict[Any, Any], file: TextIO, *, name: object) -> None:
        """Write a block.

        Args:
            value: content to be dumped
            file: output file
            name: name of current content block

        .. versionadded:: 1.0.0

        """

    ##########################################################################
    # Attributes.
    ##########################################################################

    #: XML head string.
    _hsrt = _HEADER_START
    #: XML tail string.
    _hend = _HEADER_END
