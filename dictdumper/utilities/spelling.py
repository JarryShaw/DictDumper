"""Value Spelling
====================

:mod:`dictdumper.utilities.spelling` holds :func:`spell`, which spells a value
as the dumpers write a key, a block name, a number and a record's text.

"""

from __future__ import annotations

import enum
from collections.abc import Callable

__all__ = ['spell']


def spell(value: object) -> str:
    """Spell ``value`` as a key, a block name, a number or a record's text.

    Args:
        value: object to spell

    Returns:
        A plain :obj:`str`, whatever subclass of :obj:`str` a ``__str__``
        returns, holding a :obj:`str`'s characters; ``True`` or ``False`` for a
        :obj:`bool`; any other :obj:`int`'s, a :obj:`float`'s or a
        :obj:`complex`'s :func:`repr` by its type, as :func:`json.dumps` writes
        a finite number, a NaN or infinite :obj:`float` being ``nan``, ``inf``
        or ``-inf``; an enum member mixing in another type as that type's
        ``__str__`` gives it; else ``str(value)``.

    Notes:
        A subclass's own ``str()`` may differ: a mixin enum member's is ``D.A``
        for a member ``A`` of an enum ``D``, where its
        :class:`datetime.timedelta` gives ``0:00:01``, but an
        :class:`enum.IntEnum`, :class:`enum.IntFlag` or :class:`enum.StrEnum`
        member's is its value (:issue:`242`, :issue:`248`, :issue:`256`). A
        member whose mixed-in type's ``__str__`` is :class:`object`'s, a plain
        :class:`enum.Enum`'s included, keeps ``str(value)``, as does a subclass
        of another type.

    """
    if isinstance(value, str):
        return str.__str__(value)
    # NOTE: bool before int, its base; a number's __str__ is object's, which
    # gives an enum member's repr.
    for type_ in (bool, int, float, complex):
        if isinstance(value, type_):
            return type_.__repr__(value)
    # NOTE: a __str__, a mixin's included, may return a str subclass, read by
    # its characters, never through a method it overrides (#477).
    if isinstance(value, enum.Enum):
        mixin = type(value)._member_type_  # type: ignore[attr-defined]  # pylint: disable=protected-access
        spelling: Callable[[object], str] = mixin.__str__
        if spelling is not object.__str__:
            return str.__str__(spelling(value))
    return str.__str__(str(value))
