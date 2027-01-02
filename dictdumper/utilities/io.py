"""In-Memory Record
======================

:mod:`dictdumper.utilities.io` holds :class:`Record`, which a dumper writes a block
to before the block reaches its output file.

"""

from __future__ import annotations

import io
import os

__all__ = ['Record']


class Record:
    """In-memory stand-in for the output file while a block is encoded.

    Positions are the record's own, offset so that it starts at the append point,
    :attr:`Dumper._sptr <dictdumper.dumper.Dumper._sptr>`. They count characters
    where the file counts bytes, so a dumper seeks only to the record's start or
    to a position :meth:`tell` gave.

    """

    def __init__(self, start: int) -> None:
        """Start an empty record.

        Args:
            start: file position the record stands in at

        """
        # NOTE: wrapped, not subclassed: PyPy's StringIO.tell calls self.seek,
        # so an override of both applies the offset twice (#181).
        self._text = io.StringIO()
        self._start = start

    def write(self, s: str, /) -> int:
        """Write ``s`` at the current position and return the number of characters written."""
        return self._text.write(s)

    def seek(self, pos: int, whence: int = os.SEEK_SET, /) -> int:
        """Move to ``pos`` relative to ``whence`` and return the new position.

        Args:
            pos: offset; under :data:`os.SEEK_SET`, the record's start or a
                position :meth:`tell` gave
            whence: :data:`os.SEEK_SET`, :data:`os.SEEK_CUR` or
                :data:`os.SEEK_END`

        """
        if whence == os.SEEK_SET:
            pos -= self._start
        return self._text.seek(pos, whence) + self._start

    def tell(self) -> int:
        """Return the current position."""
        return self._text.tell() + self._start

    def getvalue(self) -> str:
        """Return the record's text."""
        return self._text.getvalue()
