# -*- coding: utf-8 -*-
"""How a test starts ``bash``: through :func:`bash_argv`, as a runner's ``shell: bash`` step.

Standard library only, unlike :mod:`tests._support`, which re-exports both names:
a project pin takes them from here and stays one (#252).

"""

__all__ = ['BASH_STARTUP', 'bash_argv']

#: Flags every ``bash`` a test starts is run with, as GitHub Actions runs a
#: ``shell: bash`` step (#438). Without them, a ``bash -c`` started with ``SHLVL``
#: unset or 0, as a top-level shell is, sources :file:`~/.bashrc` when
#: ``SSH_CLIENT`` is set or its stdin is a socket, and that file's output and
#: ``PATH`` leak into the step under test. A stdin of :data:`subprocess.DEVNULL`
#: does not help: ``SSH_CLIENT`` alone is enough.
BASH_STARTUP = ('--noprofile', '--norc')


def bash_argv(*args: str, executable: str = 'bash') -> 'list[str]':
    """The argv running ``bash`` with ``args`` and no startup files.

    Args:
        *args: What follows :data:`BASH_STARTUP`, such as ``'-e', '-c', script``.
        executable: The ``bash`` to run, such as a path :func:`shutil.which`
            resolved.

    Returns:
        ``executable``, then :data:`BASH_STARTUP`, then ``args``.

    """
    return [executable, *BASH_STARTUP, *args]
