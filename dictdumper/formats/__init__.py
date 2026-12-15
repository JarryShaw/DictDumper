"""Format Registry
=====================

:mod:`dictdumper.formats` holds the built-in dumpers, a module each, and finds a
dumper by the name of its format: a built-in one, or one another distribution
advertises under the ``dictdumper.formats`` entry-point group.

.. code:: toml

    [project.entry-points."dictdumper.formats"]
    yaml = "dictdumper_yaml:YAML"

"""
import importlib.metadata

from dictdumper.dumper import Dumper
from dictdumper.formats.json import JSON
from dictdumper.formats.plist import PLIST
from dictdumper.formats.tree import Tree
from dictdumper.utilities.exceptions import FormatError

__all__ = ['get_dumper']

#: Entry-point group a distribution advertises its formats under.
GROUP = 'dictdumper.formats'

#: Built-in formats, by name. An entry point never displaces one, so a name
#: here resolves without reading any distribution's metadata.
BUILTIN: dict[str, type[Dumper]] = {
    'json': JSON,
    'plist': PLIST,
    'tree': Tree,
}


def get_dumper(format: str) -> type[Dumper]:  # pylint: disable=redefined-builtin
    """Find the dumper of a format.

    Args:
        format: name of the format, such as ``'json'``

    Returns:
        The dumper class.

    Raises:
        FormatError: no dumper, or more than one distribution, advertises
            ``format``
        TypeError: the entry point advertising ``format`` loads no subclass
            of :class:`~dictdumper.dumper.Dumper`

    """
    if format in BUILTIN:
        return BUILTIN[format]

    found = sorted(importlib.metadata.entry_points(group=GROUP, name=format), key=lambda point: point.value)
    if not found:
        raise FormatError(f'unknown format: {format!r}')
    if len(found) > 1:
        values = ', '.join(point.value for point in found)
        raise FormatError(f'format {format!r} is advertised more than once: {values}')

    dumper = found[0].load()
    if not (isinstance(dumper, type) and issubclass(dumper, Dumper)):
        raise TypeError(f'format {format!r} loads {found[0].value}, which is not a Dumper subclass')
    return dumper
