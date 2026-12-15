"""In-Memory Record
======================

:mod:`dictdumper.utilities.io` holds :class:`Record`, which a dumper writes a block
to before the block reaches its output file.

"""
import io
import os

__all__ = ['Record']


class Record:
    """In-memory stand-in for the output file while a block is encoded.

    Positions are offset by the append point, so they read as positions in the
    file, and the record starts at :attr:`Dumper._sptr <dictdumper.dumper.Dumper._sptr>`.

    """

    def __init__(self, start: int) -> None:
        # NOTE: wrapped, not subclassed: PyPy's StringIO.tell calls self.seek,
        # so an override of both applies the offset twice (#181).
        self._text = io.StringIO()
        self._start = start

    def write(self, s: str, /) -> int:
        return self._text.write(s)

    def seek(self, pos: int, whence: int = os.SEEK_SET, /) -> int:
        if whence == os.SEEK_SET:
            pos -= self._start
        return self._text.seek(pos, whence) + self._start

    def tell(self) -> int:
        return self._text.tell() + self._start

    def getvalue(self) -> str:
        return self._text.getvalue()
