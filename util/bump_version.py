# -*- coding: utf-8 -*-
"""Bump ``dictdumper.__version__``, and the metadata that moves with it.

The current version is read from :data:`INIT` through :mod:`ast`, never by
importing :mod:`dictdumper`: an import answers for whichever copy is installed,
and not at all once the file stops parsing. The next version follows :pep:`440`:
a ``devN``, pre-release or ``postN`` counter goes up by one, and a final release
gains ``.post1``. The script then

* rewrites the ``__version__`` assignment in :data:`INIT`, refusing, before
  anything is written, a rewrite that would not read back as the new version;
* moves the ``version`` and ``date-released`` fields of :data:`CITATION`, the
  latter to the bump's UTC date rather than the later publication date;
* resets :data:`BUILD`, the conda build number, to ``0``.

The citation rewrite is line-oriented rather than a YAML round trip, which would
reorder keys, normalise quoting and drop the comment header. Each field keeps its
quoting; an inline comment after either value is lost. An absent citation file is
reported and skipped, but one without a top-level ``version`` field raises
:exc:`CitationFieldError`, since its shape has changed underneath the script.

``--print-version`` prints the current version and writes nothing;
``--github-output`` hands the new one to a workflow as the step output
``version``.

"""

from __future__ import annotations

import argparse
import ast
import datetime
import os
import pathlib
import sys
from typing import TYPE_CHECKING, cast

from packaging.version import Version

try:  # run as `python util/bump_version.py`, with util/ first on sys.path
    import _actions
except ImportError:  # imported as util.bump_version, or loaded by path
    from util import _actions

if TYPE_CHECKING:
    from typing import Optional, Sequence, Union

__all__ = ['CitationFieldError', 'bump', 'read_version', 'current_version', 'rewrite_init',
           'read_citation', 'plan_citation', 'main']

#: Repository root, from this file rather than the working directory.
ROOT = pathlib.Path(__file__).resolve().parent.parent

#: The module carrying ``__version__``.
INIT = ROOT / 'dictdumper' / '__init__.py'

#: Citation metadata, in Citation File Format 1.2.0.
CITATION = ROOT / 'CITATION.cff'

#: The conda build number.
BUILD = ROOT / 'conda' / 'build'

#: Top-level citation key naming the version. Matched at column zero, so neither
#: an indented key nor ``cff-version`` matches it.
VERSION_KEY = 'version:'

#: Top-level citation key naming the release date, optional in the format.
RELEASED_KEY = 'date-released:'


class CitationFieldError(RuntimeError):
    """:file:`CITATION.cff` exists but has no top-level ``version`` field."""


def read_version(text: str, filename: str = '<unknown>') -> str:
    """Read the module-level ``__version__`` assignment of ``text`` through :mod:`ast`.

    The last assignment counts, as on import.

    Raises:
        SyntaxError: If ``text`` does not parse.
        RuntimeError: If no module-level statement assigns ``__version__`` a string
            literal.

    """
    values = [node.value for node in ast.parse(text, filename).body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == '__version__' for target in node.targets)]
    if not values:
        raise RuntimeError(f'cannot find version: {filename} has no module-level __version__ assignment')

    try:
        version = ast.literal_eval(values[-1])
    except ValueError:
        version = None
    if not isinstance(version, str):
        raise RuntimeError(f'cannot find version: {filename} assigns __version__ '
                           f'{ast.get_source_segment(text, values[-1])}, not a string literal')
    return version


def current_version(path: Union[str, os.PathLike[str]] = INIT) -> str:
    """Read the version about to be bumped from the file at ``path``, as :func:`read_version`."""
    with open(path, 'r', encoding='utf-8') as file:
        return read_version(file.read(), os.fspath(path))


def bump(version: str) -> str:
    """Work out the version after ``version`` under :pep:`440`.

    A development release keeps its pre- and post-release segments, which
    ``base_version`` drops: without them the result would sort before its input.
    Every result carries a non-numeric suffix, so YAML never reads it as a number.

    """
    ver_obj = Version(version)
    base_version = ver_obj.base_version

    if ver_obj.is_devrelease:
        dev = cast('int', ver_obj.dev)
        pre_str = ''
        if ver_obj.pre is not None:
            pre_tuple = cast('tuple[str, int]', ver_obj.pre)
            pre_str = pre_tuple[0] + str(pre_tuple[1])
        post_str = '' if ver_obj.post is None else '.post' + str(ver_obj.post)
        return base_version + pre_str + post_str + '.dev' + str(dev + 1)

    if ver_obj.is_prerelease:
        pre = cast('tuple[str, int]', ver_obj.pre)
        return base_version + pre[0] + str(pre[1] + 1)

    if ver_obj.is_postrelease:
        post = cast('int', ver_obj.post)
        return base_version + '.post' + str(post + 1)

    return base_version + '.post1'


def rewrite_init(path: Union[str, os.PathLike[str]], new_ver: str) -> None:
    """Write ``new_ver`` into the ``__version__`` assignment at ``path``.

    Every other line, and each line's terminator, is carried through byte for
    byte. The result goes through :func:`read_version` first, so a rewrite that
    would not parse or not hold ``new_ver`` leaves the file as it was.

    Raises:
        RuntimeError: If the rewritten file would not read back as ``new_ver``.

    """
    contents = []  # type: list[str]
    with open(path, 'r', encoding='utf-8', newline='') as in_file:
        for line in in_file:
            body = line.rstrip('\r\n')
            if body.startswith('__version__'):
                line = f'__version__ = {new_ver!r}' + line[len(body):]
            contents.append(line)
    planned = ''.join(contents)

    try:
        written = read_version(planned, os.fspath(path))
    except (SyntaxError, RuntimeError) as error:
        raise RuntimeError(f'refusing to bump {os.fspath(path)} to {new_ver}, as the rewritten '
                           f'file would not read back ({error}); it is left as it was') from error
    if written != new_ver:
        raise RuntimeError(f'refusing to bump {os.fspath(path)} to {new_ver}, as the rewritten '
                           f'file would assign {written!r}; it is left as it was')

    with open(path, 'w', encoding='utf-8', newline='') as out_file:
        out_file.write(planned)


def _restyle(key: str, body: str, value: str) -> str:
    """Re-emit ``key`` with ``value``, in the quoting ``body`` already used."""
    current = body[len(key):].strip()

    quote = ''
    if len(current) > 1 and current[0] in ('"', "'") and current[-1] == current[0]:
        quote = current[0]

    return f'{key} {quote}{value}{quote}'


def plan_citation(text: str, version: str, released: Optional[str] = None) -> str:
    """Return ``text`` with its ``version`` and ``date-released`` fields moved on.

    Nothing is written. Every other line, and each line's terminator, is carried
    through byte for byte. ``released`` defaults to today in UTC, and is written
    only where the file already has the field.

    Raises:
        CitationFieldError: If ``text`` carries no top-level ``version`` field.

    """
    if released is None:
        released = datetime.datetime.now(datetime.timezone.utc).date().isoformat()

    found = False
    contents = []  # type: list[str]

    for line in text.splitlines(keepends=True):
        body = line.rstrip('\r\n')
        ending = line[len(body):]

        if body.startswith(VERSION_KEY):
            contents.append(_restyle(VERSION_KEY, body, version) + ending)
            found = True
        elif body.startswith(RELEASED_KEY):
            contents.append(_restyle(RELEASED_KEY, body, released) + ending)
        else:
            contents.append(line)

    if not found:
        raise CitationFieldError(
            f'no top-level {VERSION_KEY!r} field in the citation file; restore it at '
            f'column zero, or drop CITATION.cff, rather than leave a file this script '
            f'cannot keep in step with dictdumper.__version__'
        )

    return ''.join(contents)


def read_citation(path: pathlib.Path) -> Optional[str]:
    """Read the citation file, reporting on :data:`sys.stderr` what is not there.

    Returns:
        The file's contents, line terminators untranslated, or :obj:`None` if it
        does not exist.

    """
    if not path.is_file():
        print(f'{path} is absent, so the citation metadata still names an older release; '
              f'restore it, or record the version there by hand', file=sys.stderr)
        return None

    with open(path, 'r', encoding='utf-8', newline='') as file:
        text = file.read()

    if not any(line.startswith(RELEASED_KEY) for line in text.splitlines()):
        print(f'{path} carries no {RELEASED_KEY!r} field, so no release date was written',
              file=sys.stderr)

    return text


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command line entry point; failures raise rather than return a code."""
    parser = argparse.ArgumentParser(
        prog='bump_version.py',
        description='Bump dictdumper.__version__ and the citation metadata that tracks it.',
    )
    parser.add_argument('--init', type=pathlib.Path, default=INIT,
                        help='module carrying __version__ (default: %(default)s)')
    parser.add_argument('--citation', type=pathlib.Path, default=CITATION,
                        help='citation file to keep in step (default: %(default)s)')
    parser.add_argument('--build', type=pathlib.Path, default=BUILD,
                        help='conda build number file to reset (default: %(default)s)')
    parser.add_argument('--github-output', action='store_true',
                        help='append the new version to $GITHUB_OUTPUT as the step output "version"')
    parser.add_argument('--print-version', action='store_true',
                        help='print the current version and exit, bumping nothing')
    args = parser.parse_args(argv)
    if args.print_version:
        print(current_version(args.init))
        return 0
    if args.github_output and not os.environ.get('GITHUB_OUTPUT'):
        parser.error('--github-output only works inside a workflow step, where GITHUB_OUTPUT is set')

    new_ver = bump(current_version(args.init))

    # Planned before anything is written, so a refusal leaves the tree untouched.
    text = read_citation(args.citation)
    planned = None if text is None else plan_citation(text, new_ver)

    rewrite_init(args.init, new_ver)

    if planned is not None:
        with open(args.citation, 'w', encoding='utf-8', newline='') as file:
            file.write(planned)

    args.build.write_text('0', encoding='utf-8')

    if args.github_output:
        _actions.set_output('version', new_ver)

    return 0


if __name__ == '__main__':
    sys.exit(main())
