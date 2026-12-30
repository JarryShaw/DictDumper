"""Format Registry
=====================

:mod:`dictdumper.formats` holds the built-in dumpers, a module each, and finds a
dumper by the name of its format: first among the names registered, which are the
built-in ones and those a class's ``format`` keyword or :func:`register_dumper`
adds, then among those an installed distribution advertises under the
``dictdumper.formats`` entry-point group, whose dumper is imported on lookup.

.. code:: python

    class HTML(Dumper, format='html'):
        ...

    register_dumper('htm', HTML)

.. code:: toml

    [project.entry-points."dictdumper.formats"]
    html = "dictdumper_html:HTML"

Each name is lowercased where it is registered or looked up, an entry point's
included, so ``get_dumper('JSON')`` finds JSON and a name in another case is the
same name. Registering a name another dumper holds, a built-in one included,
replaces that dumper and warns with
:exc:`~dictdumper.utilities.warnings.RegistryWarning`. Registering the dumper a name
holds, or a built-in name's own, is silent, so ``register_dumper('json', JSON)``
restores JSON.

"""
# NOTE: Python 3.15 imports these on first use (PEP 810); earlier Pythons ignore the name.
__lazy_modules__ = ['importlib.metadata']

import importlib.metadata

from dictdumper.dumper import Dumper
from dictdumper.formats.json import JSON
from dictdumper.formats.jsonl import JSONL
from dictdumper.formats.plist import PLIST
from dictdumper.formats.toml import TOML
from dictdumper.formats.tree import Tree
from dictdumper.formats.yaml import YAML
from dictdumper.utilities.exceptions import FormatError
from dictdumper.utilities.registry import FORMATS, hold

__all__ = ['get_dumper', 'register_dumper']

#: Entry-point group a distribution advertises its formats under.
GROUP = 'dictdumper.formats'

#: Built-in formats, by name, which :data:`~dictdumper.utilities.registry.FORMATS`
#: starts with and :func:`register_dumper` restores silently. A name registered
#: resolves without reading any distribution's metadata.
#:
#: .. versionchanged:: 1.1.0
#:
#:    Holds ``'jsonl'``, ``'toml'`` and ``'yaml'`` (:issue:`219`, :issue:`220`,
#:    :issue:`221`).
BUILTIN: dict[str, type[Dumper]] = {
    'json': JSON,
    'jsonl': JSONL,
    'plist': PLIST,
    'toml': TOML,
    'tree': Tree,
    'yaml': YAML,
}
FORMATS.update(BUILTIN)


def get_dumper(format: str) -> type[Dumper]:  # pylint: disable=redefined-builtin
    """Find the dumper of a format.

    The name is lowercased, as each name registered is, and matches an entry
    point's name lowercased too.

    Args:
        format: name of the format, in any letter case, such as ``'json'``

    Returns:
        The dumper class.

    Raises:
        FormatError: no dumper is registered or advertised as ``format``, or
            more than one entry point advertises it
        TypeError: ``format`` is no :obj:`str`, or the entry point advertising
            it loads no subclass of :class:`~dictdumper.dumper.Dumper`

    .. versionchanged:: 1.1.0

       ``'jsonl'``, ``'toml'`` and ``'yaml'`` are built-in names, so a dumper an
       entry point advertises under one is not found (:issue:`219`, :issue:`220`,
       :issue:`221`).

    """
    if not isinstance(format, str):
        raise TypeError(f'get_dumper takes a format name as a str, not {format!r}')
    # NOTE: a str subclass, as the name or an entry point's, is lowercased by str.lower(), never through a lower()
    # it overrides, so the names compared are plain str (#541).
    name = str.lower(format)
    if name in FORMATS:
        return FORMATS[name]

    found = sorted((point for point in importlib.metadata.entry_points(group=GROUP)
                    if str.lower(point.name) == name), key=lambda point: point.value)
    if not found:
        raise FormatError(f'unknown format: {format!r}')
    if len(found) > 1:
        values = ', '.join(point.value for point in found)
        raise FormatError(f'format {format!r} is advertised more than once: {values}')

    dumper = found[0].load()
    if not (isinstance(dumper, type) and issubclass(dumper, Dumper)):
        raise TypeError(f'format {format!r} loads {found[0].value}, which is not a Dumper subclass')
    return dumper


def register_dumper(format: str, dumper: type[Dumper]) -> None:  # pylint: disable=redefined-builtin
    """Register a dumper under the name of a format, for :func:`get_dumper` to find.

    The name is lowercased, so one held in another case is the same name. A name
    another dumper holds goes to ``dumper``, a built-in name included. Registering
    the dumper a name holds again is silent, and so is registering a built-in
    name's own dumper, which restores it.

    Args:
        format: name to register ``dumper`` under, lowercased, such as ``'json'``
        dumper: subclass of :class:`~dictdumper.dumper.Dumper`

    Raises:
        TypeError: ``format`` is no :obj:`str`, or ``dumper`` no subclass of
            :class:`~dictdumper.dumper.Dumper`

    Warns:
        RegistryWarning: another dumper held the name, and ``dumper`` is not
            its built-in one

    .. versionchanged:: 1.1.0

       ``'jsonl'``, ``'toml'`` and ``'yaml'`` are built-in names, so registering
       another dumper under one replaces the built-in one and warns with
       :exc:`~dictdumper.utilities.warnings.RegistryWarning`, where it was silent
       (:issue:`219`, :issue:`220`, :issue:`221`).

    """
    if not isinstance(format, str):
        raise TypeError(f'register_dumper takes a format name as a str, not {format!r}')
    if not (isinstance(dumper, type) and issubclass(dumper, Dumper)):
        raise TypeError(f'register_dumper takes a Dumper subclass, not {dumper!r}')
    # NOTE: a str subclass is lowercased by str.lower(), never through a lower() it overrides (#541).
    name = str.lower(format)
    if BUILTIN.get(name) is dumper:
        FORMATS[name] = dumper
    else:
        hold(name, dumper, stacklevel=2)
