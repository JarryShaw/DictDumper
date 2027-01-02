"""Tree-View Indentation
===========================

:mod:`dictdumper.utilities.textwrap` holds :func:`indent`, which indents what a
tree-view branch holds while it is written.

"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

__all__ = ['TEMP_BRANCH', 'TEMP_SPACES', 'indent']

#: Branch template
TEMP_BRANCH = '  |   '  # branch
#: Spaces template
TEMP_SPACES = '      '  # spaces


@contextlib.contextmanager
def indent(ctx: list[str], branch: bool = True) -> Iterator[None]:
    """Indentation context.

    Args:
        ctx: indentation context
        branch: if ``True`` push the branch template
            (:data:`~dictdumper.utilities.textwrap.TEMP_BRANCH`) to the context,
            else push the spaces template
            (:data:`~dictdumper.utilities.textwrap.TEMP_SPACES`)

    Yields:
        ``None``, while the template is pushed to the context.

    .. versionadded:: 0.8.0

    .. versionchanged:: 1.0.0

       Pops the template when the body raises too, where it stayed pushed
       (:issue:`402`).

    """
    if branch:
        ctx.append(TEMP_BRANCH)
    else:
        ctx.append(TEMP_SPACES)
    try:
        yield
    finally:
        ctx.pop()
