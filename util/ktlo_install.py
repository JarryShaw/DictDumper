"""Install a KTLO leg's requirements from :file:`pyproject.toml`, building nothing (#639).

``[build-system]``'s setuptools floor has no release for the oldest KTLO versions,
so no KTLO leg builds the project: its Python imports :mod:`dictdumper` from the
checkout. On a KTLO leg, :file:`.github/workflows/unit-tests.yml`'s ``Install
package and test dependencies`` and :file:`.github/workflows/python-compatibility.yml`'s
``Install package`` run, from the checkout's root and on the leg's own interpreter::

    python util/ktlo_install.py test    # test-ktlo: the test extra too
    python util/ktlo_install.py         # compatibility

It reads ``[project] dependencies`` and then each extra named, in that order, and
runs ``python -m pip install`` on those requirement strings as written, so pip
evaluates each marker on the leg, and exits with pip's status. Where there are none
it runs no pip and exits 0. An extra the file does not declare, or a file it cannot
read, exits 1 with the reason, before pip runs.

It runs before anything is installed, on every KTLO interpreter, so it keeps to the
floor of :file:`util/` (:file:`tests/_util_floors.py`) and reads the file through
:func:`python_floor.load`: :mod:`tomllib`, or below 3.11 the ``tomli`` pip vendors.

"""

from __future__ import annotations

import argparse
import pathlib
import subprocess  # nosec: B404
import sys
from typing import TYPE_CHECKING

try:  # run as `python util/<script>.py`, with util/ first on sys.path
    import python_floor
except ImportError:  # imported as util.<script>, or loaded by path, from the repository root
    from util import python_floor

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

__all__ = ['requirements', 'main']


def _strings(value: Any, where: str) -> list[str]:
    """``value``, a list of requirement strings, as :file:`pyproject.toml` holds ``where``."""
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise python_floor.Unreadable(f'{where} is not a list of requirement strings')
    return value


def requirements(text: str, extras: Sequence[str] = (), path: str = python_floor.PYPROJECT) -> list[str]:
    """``[project] dependencies`` of ``text``, read from ``path``, then those of each of ``extras``, as written."""
    project = python_floor.load(text, path).get('project')
    if not isinstance(project, dict):
        raise python_floor.Unreadable(f'{path} has no [project] table')
    found = list(_strings(project.get('dependencies', []), f'{path} [project] dependencies'))
    optional = project.get('optional-dependencies', {})
    for extra in extras:
        if not isinstance(optional, dict) or extra not in optional:
            raise python_floor.Unreadable(f'{path} declares no extra {extra!r}')
        found.extend(_strings(optional[extra], f'{path} extra {extra!r}'))
    return found


def main(argv: list[str] | None = None) -> int:
    """Install the requirements; pip's exit status, or 1 where they cannot be read."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('extras', nargs='*', metavar='EXTRA', help='an extra whose requirements are installed too')
    parser.add_argument('--pyproject', default=python_floor.PYPROJECT, metavar='PATH',
                        help=f'the file the requirements are read from (default: {python_floor.PYPROJECT})')
    args = parser.parse_args(argv)

    try:
        try:
            text = pathlib.Path(args.pyproject).read_text(encoding='utf-8')
        except (OSError, UnicodeError) as error:
            raise python_floor.Unreadable(f'{args.pyproject} could not be read: {error}') from error
        found = requirements(text, args.extras, args.pyproject)
    except python_floor.Unreadable as error:
        print(f'ktlo_install.py: {error}', file=sys.stderr)
        return 1
    if not found:
        print('Nothing to install.')
        return 0
    print('Installing, with nothing built:', *found, sep='\n  ', flush=True)
    return subprocess.run([sys.executable, '-m', 'pip', 'install', *found], check=False).returncode  # nosec: B603


if __name__ == '__main__':
    sys.exit(main())
