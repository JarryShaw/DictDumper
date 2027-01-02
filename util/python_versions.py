"""The Python versions in :file:`.github/python-versions.toml`, as the workflows read them (#149).

Every workflow matrix that runs Python legs, and the version of every job that
runs on one interpreter, comes from that file through this script. A workflow
runs it with the runner's own ``python3``, before any setup-python step, as
``python3 util/python_versions.py --github-output``, which appends one step
output per name below to ``$GITHUB_OUTPUT``. So it is standard library only,
but for the ``tomli`` pip vendors, which reads the file below 3.11, where a KTLO
leg's tests load the script (#639); ``ubuntu-latest``'s ``python3`` has
:mod:`tomllib`.

``latest``
    The newest supported CPython, for the single-interpreter jobs.
``test``
    unit-tests.yml's ``test``: the supported tier, CPython's versions, then
    PyPy's, the ``latest`` leg marked ``coverage: true``.
``test-latest``
    ``test``'s ``latest`` leg alone, for a test-only pull request.
``test-ktlo``
    unit-tests.yml's ``test-ktlo``: each KTLO version, CPython's then PyPy's, as
    a leg carrying ``ktlo: true``, and ``os``, its ``runner``, where it has one.
    Nothing gating needs that job (#638).
``compatibility``
    python-compatibility.yml's ``compatibility``: CPython's supported versions,
    and each KTLO one added by ``include`` as a ``test-ktlo`` leg.
``pypi``
    create-release.yml's ``pypi``: a wheel per supported CPython and PyPy version.
``conda``
    The ``conda-test`` of create-release.yml and conda-dry-run.yml: CPython's
    supported versions, as one matrix axis.

Each matrix is a ``python-version`` axis, then ``include``, so GitHub expands
it in the file's order.

Run without arguments it prints every output; with names, just their values.
Its annotations and outputs go through :file:`util/_actions.py`, so a sparse
checkout of this script lists that file too.

"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
from typing import TYPE_CHECKING

try:  # run as `python util/<script>.py`, with util/ first on sys.path
    import _actions
except ImportError:  # imported as util.<script>, or loaded by path, from the repository root
    from util import _actions

try:
    import tomllib
except ImportError:  # below 3.11: the tomli pip vendors (#639)
    from pip._vendor import tomli as tomllib  # type: ignore[no-redef]

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILE = ROOT / '.github' / 'python-versions.toml'

#: Each implementation, and how setup-python's ``python-version`` spells its versions.
SPELLING = {'cpython': re.compile(r'3\.(\d+)'), 'pypy': re.compile(r'pypy3\.(\d+)')}
#: The tiers a version may take: ``supported`` blocks, and ``ktlo``, an
#: end-of-life version at or above ``requires-python``, never does (#638).
TIERS = ('supported', 'ktlo')
#: The images a KTLO version may name as its ``runner``, where ``ubuntu-latest``
#: has no build of it (#639, after PyPCAPKit's file).
RUNNER = re.compile(r'ubuntu-\d{2}\.04')


def key(version: str) -> tuple[int, int]:
    """``'3.12'`` or ``'pypy3.12'`` as ``(3, 12)``, for ordering."""
    found = re.fullmatch(r'(?:pypy)?3\.(\d+)', version)
    if found is None:
        raise ValueError(f'not a Python version: {version!r}')
    return 3, int(found[1])


def load(path: pathlib.Path = FILE) -> dict[str, Any]:
    """The version file, validated.

    Raises :exc:`ValueError` naming the first problem: invalid TOML, an unknown
    key or tier, a misspelt version or runner, a runner on a supported version,
    versions out of order, or a ``latest`` that is not a supported CPython.

    """
    data = tomllib.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    if set(data) != {'latest', 'versions'}:
        raise ValueError('the top level holds "latest" and "versions", and nothing else')
    versions = data['versions']
    if not isinstance(versions, dict) or set(versions) != set(SPELLING):
        raise ValueError(f'"versions" maps each of {sorted(SPELLING)} to its versions')
    for impl, entries in versions.items():
        if not isinstance(entries, dict) or not entries:
            raise ValueError(f'{impl} lists no versions')
        for version, entry in entries.items():
            where = f'{impl} {version}'
            if not SPELLING[impl].fullmatch(version):
                raise ValueError(f'{where}: not spelt as {SPELLING[impl].pattern}')
            if not isinstance(entry, dict) or 'tier' not in entry or set(entry) - {'tier', 'runner'}:
                raise ValueError(f'{where}: an entry is {{"tier": ...}}, with an optional "runner"')
            if entry['tier'] not in TIERS:
                raise ValueError(f'{where}: tier {entry["tier"]!r} is not one of {TIERS}')
            if 'runner' in entry and not RUNNER.fullmatch(str(entry['runner'])):
                raise ValueError(f'{where}: runner {entry["runner"]!r} is not an ubuntu-YY.04 image')
            # The supported legs' jobs run on ubuntu-latest alone, so a runner there would go unread.
            if 'runner' in entry and entry['tier'] != 'ktlo':
                raise ValueError(f'{where}: only a KTLO version takes a runner')
        if list(entries) != sorted(entries, key=key):
            raise ValueError(f'{impl}: list the versions oldest first')
    if data['latest'] not in tier(data, 'cpython'):
        raise ValueError(f'latest {data["latest"]!r} is not a supported CPython version')
    if data['latest'] != max(tier(data, 'cpython'), key=key):
        raise ValueError(f'latest {data["latest"]!r} is not the newest supported CPython version')
    return data


def tier(data: dict[str, Any], impl: str, name: str = 'supported') -> list[str]:
    """The versions of ``impl`` in tier ``name``, oldest first."""
    return [version for version, entry in data['versions'][impl].items() if entry['tier'] == name]


def test_matrix(data: dict[str, Any]) -> dict[str, Any]:
    """unit-tests.yml's ``test``: CPython's legs, then PyPy's, the coverage leg on ``latest``."""
    return {'python-version': tier(data, 'cpython') + tier(data, 'pypy'),
            'include': [{'python-version': data['latest'], 'coverage': True}]}


def ktlo_legs(data: dict[str, Any], *impls: str) -> list[dict[str, Any]]:
    """Each KTLO version of ``impls``, in their order, as a leg carrying ``ktlo: true`` (#638), and ``os``, the image
    it needs, where it names a ``runner`` (#639)."""
    found = []
    for impl in impls:
        for version in tier(data, impl, 'ktlo'):
            runner = data['versions'][impl][version].get('runner')
            found.append({'python-version': version, 'ktlo': True, **({'os': runner} if runner else {})})
    return found


def ktlo_matrix(data: dict[str, Any]) -> dict[str, Any]:
    """unit-tests.yml's ``test-ktlo``: the KTLO legs, CPython's then PyPy's, out of ``test`` (PyPCAPKit's #1738)."""
    found = ktlo_legs(data, 'cpython', 'pypy')
    return {'python-version': [leg['python-version'] for leg in found], 'include': found}


def on_latest_only(matrix: dict[str, Any], latest: str) -> dict[str, Any]:
    """``matrix`` cut to its ``latest`` leg, the ``include`` entries for that leg kept."""
    return {'python-version': [version for version in matrix['python-version'] if version == latest],
            'include': [entry for entry in matrix['include'] if entry['python-version'] == latest]}


#: Each output's builder.
OUTPUTS: dict[str, Callable[[dict[str, Any]], Any]] = {
    'latest': lambda data: data['latest'],
    'test': test_matrix,
    'test-latest': lambda data: on_latest_only(test_matrix(data), data['latest']),
    'test-ktlo': ktlo_matrix,
    'compatibility': lambda data: {'python-version': tier(data, 'cpython'), 'include': ktlo_legs(data, 'cpython')},
    'pypi': lambda data: {'python-version': tier(data, 'cpython') + tier(data, 'pypy'), 'include': []},
    'conda': lambda data: tier(data, 'cpython'),
}


def outputs(data: dict[str, Any]) -> dict[str, str]:
    """Every output, as the string a workflow reads: JSON for a matrix, plain text otherwise."""
    found = {}
    for name, build in OUTPUTS.items():
        value = build(data)
        found[name] = value if isinstance(value, str) else json.dumps(value, separators=(',', ':'))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('names', nargs='*', metavar='NAME', help='print only these outputs, one per line')
    parser.add_argument('--file', type=pathlib.Path, default=FILE, help='the version file (default: %(default)s)')
    parser.add_argument('--github-output', action='store_true', help='append every output to $GITHUB_OUTPUT')
    args = parser.parse_args(argv)

    try:
        values = outputs(load(args.file))
        unknown = sorted(set(args.names) - set(values))
        if unknown:
            raise ValueError(f'no output named {", ".join(unknown)}; there are {", ".join(values)}')
    except (OSError, ValueError) as error:  # tomllib.TOMLDecodeError is a ValueError
        _actions.annotate('error', f'{args.file}: {error}', title='Cannot read the Python versions')
        return 1

    if args.github_output:
        if not os.environ.get('GITHUB_OUTPUT'):
            _actions.annotate('error', '--github-output only works inside a workflow step',
                              title='GITHUB_OUTPUT is not set')
            return 1
        for name, value in values.items():
            _actions.set_output(name, value)
    for name in args.names:
        print(values[name])
    if not args.names:
        for name, value in values.items():
            print(f'{name}: {value}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
