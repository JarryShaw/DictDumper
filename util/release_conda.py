# -*- coding: utf-8 -*-
"""The ``conda`` job's steps in Create Release (#160).

:file:`.github/workflows/create-release.yml`'s ``conda`` job builds
:file:`conda/dictdumper/` once per leg, a runner and a Python, and runs this
script from the checkout's root in these forms, with ``DICTDUMPER_CONDA_OS``, the
leg's ``runs-on``, and ``DICTDUMPER_PYTHON_VERSION``, its Python:

``python3 util/release_conda.py leg``
    "Check whether this leg is already on Anaconda", on the image's ``python3``.
    It reads :data:`ANACONDA_URL` for ``DICTDUMPER_VERSION`` and appends
    ``DICTDUMPER_LEG_EXISTS`` to ``$GITHUB_OUTPUT``: ``true`` where a distribution
    there is for the leg's platform and has a build starting ``py<major><minor>_``.
    A reply other than a ``200`` that parses reads ``false``, so the upload runs,
    and fails loudly where Anaconda has the file, since it is never forced.
``python util/release_conda.py build``
    "Build the conda package", under ``bash -el``, so on conda's base ``python``.
    It runs ``conda build`` on the recipe for ``DICTDUMPER_PYTHON_VERSION`` into a
    fresh directory, and appends ``packages``, each package built, one a line, to
    ``$GITHUB_OUTPUT``. A build that leaves no package, or one for a platform
    other than the leg's, gets an ``::error`` and exits 1.

:data:`PLATFORMS` maps each runner to the platform it publishes. Standard
library only.

"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
# conda, with a fixed argument list and no shell.
import subprocess  # nosec: B404
import sys
import tempfile
import urllib.error
import urllib.request
from typing import TYPE_CHECKING

try:  # run as `python util/release_conda.py`, with util/ first on sys.path
    import _actions
except ImportError:  # imported as util.release_conda, or loaded by path
    from util import _actions

if TYPE_CHECKING:
    from typing import Any, Optional

__all__ = ['PLATFORMS', 'ANACONDA_URL', 'RECIPE', 'PATTERNS', 'py_tag', 'fetch', 'published', 'packages', 'leg',
           'build', 'main']

#: The conda platform each runner label of the ``conda`` matrix builds.
PLATFORMS = {
    'macos-latest': 'osx-arm64',
    'ubuntu-latest': 'linux-64',
}
#: The per-version endpoint, before the version.
ANACONDA_URL = 'https://api.anaconda.org/release/jarryshaw/dictdumper/'
#: The recipe, from the repository root.
RECIPE = os.path.join('conda', 'dictdumper')
#: The names of the files ``conda build`` writes that are packages.
PATTERNS = ('*.tar.bz2', '*.conda')


def py_tag(version: 'str') -> 'str':
    """The build string's prefix ``conda build --python version`` gives: ``py313`` for ``3.13``."""
    return 'py' + ''.join(version.split('.')[:2])


def fetch(url: 'str') -> 'tuple[int, Any]':
    """``url``'s HTTP status and its body parsed as JSON; ``(0, None)`` where it could not be read."""
    try:
        with urllib.request.urlopen(url, timeout=60) as reply:  # nosec: B310 - a fixed https URL
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, None
    except (OSError, ValueError):
        return 0, None


def published(reply: 'Any', platform: 'str', tag: 'str') -> 'bool':
    """Whether ``reply``, Anaconda's release record, holds ``platform``'s build tagged ``tag``."""
    distributions = reply.get('distributions') if isinstance(reply, dict) else None
    found = [item.get('attrs') for item in distributions if isinstance(item, dict)] \
        if isinstance(distributions, list) else []
    return any(isinstance(attrs, dict) and attrs.get('subdir') == platform
               and str(attrs.get('build', '')).startswith(tag + '_') for attrs in found)


def packages(out_dir: 'str') -> 'list[str]':
    """Each file under ``out_dir`` that :data:`PATTERNS` names, sorted."""
    return sorted(os.path.join(root, name) for root, _, files in os.walk(out_dir) for name in files
                  if any(fnmatch.fnmatchcase(name, pattern) for pattern in PATTERNS))


def leg() -> 'int':
    """Output ``DICTDUMPER_LEG_EXISTS``, whether Anaconda has this leg's package; the exit status."""
    version = os.environ['DICTDUMPER_VERSION']
    platform = PLATFORMS.get(os.environ['DICTDUMPER_CONDA_OS'], '')
    tag = py_tag(os.environ['DICTDUMPER_PYTHON_VERSION'])
    status, reply = fetch(ANACONDA_URL + version)
    exists = status == 200 and published(reply, platform, tag)
    print(f'http {status or "unreachable"}; dictdumper {version} {platform} {tag} on Anaconda: '
          f'{str(exists).lower()}', flush=True)
    _actions.set_output('DICTDUMPER_LEG_EXISTS', str(exists).lower())
    if exists:
        _actions.annotate('notice', f"dictdumper {version} for {platform} / {tag} is on anaconda.org/jarryshaw; "
                                    "this leg's upload is skipped.", title='Conda leg already published', escape=False)
    return 0


def build() -> 'int':
    """``conda build`` this leg's package, and output where it is; the exit status."""
    label = os.environ['DICTDUMPER_CONDA_OS']
    target = PLATFORMS.get(label, '')
    out_dir = tempfile.mkdtemp(prefix='compilation-')
    command = ['conda', 'build', RECIPE, '--python', os.environ['DICTDUMPER_PYTHON_VERSION'],
               '--package-format', '.tar.bz2', '--no-anaconda-upload', '--output-folder', out_dir]
    sys.stdout.flush()
    try:
        status = subprocess.run(command, check=False).returncode  # nosec: B603 B607
    except FileNotFoundError:
        print('conda: command not found', file=sys.stderr, flush=True)
        return 127
    if status:
        return _actions.exit_status(status)
    built = packages(out_dir)
    if not built:
        _actions.annotate('error', f'conda build left no package in {out_dir}.', title='No conda package built',
                          escape=False)
        return 1
    hosts = sorted({os.path.basename(os.path.dirname(path)) for path in built})
    if hosts != [target]:
        _actions.annotate('error', f'{label} publishes {target or "nothing"}, and conda built {", ".join(hosts)}; a '
                                   'package is published only for the platform it was built on.',
                          title=f'Wrong platform on {label}', escape=False)
        return 1
    print('\n'.join(built), flush=True)
    _actions.set_output('packages', '\n'.join(built))
    return 0


def main(argv: 'Optional[list[str]]' = None) -> 'int':
    """Run the subcommand ``argv`` names; the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('command', choices=('leg', 'build'),
                        help="leg: whether Anaconda has this leg's package; build: build it")
    args = parser.parse_args(argv)
    return leg() if args.command == 'leg' else build()


if __name__ == '__main__':
    sys.exit(main())
