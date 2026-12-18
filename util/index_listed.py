# -*- coding: utf-8 -*-
"""Fail where a package index does not list each of a leg's files by its own name (#230).

The ``pypi`` job of :file:`.github/workflows/create-release.yml` runs, from the
checkout's root, once per index after the leg's uploads::

    python3 util/index_listed.py

with ``DICTDUMPER_INDEX_URL``, the index's simple API root, and
``DICTDUMPER_FILES``, the files uploaded, ``dist/*``, expanded as
:func:`release_upload.expand` expands a line. It reads the project's page,
:data:`PROJECT` under the root, as :data:`ACCEPT`, and looks for each file's
name among its ``files``.

``skip-existing`` turns an upload the index refused as ``File already exists``
into a warning, and PyPI gives that refusal for a file whose bytes it holds
under another name too. So a passing upload step proves nothing, and a file the
index does not list is what this catches. A file listed passes, whoever uploaded
it, so a re-run whose files the index already has passes too. The page is read
up to :data:`ATTEMPTS` times, :data:`DELAY` seconds apart, for the index's lag; a
reply other than a ``200`` that parses lists nothing. A file still not listed
gets an ``::error``, saying whether the last read got the page or failed, and
the script exits 1, as it does where ``DICTDUMPER_FILES`` names no file.
Standard library only.

"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import TYPE_CHECKING

try:  # run as `python util/index_listed.py`, with util/ first on sys.path
    import _actions
    import release_upload
except ImportError:  # imported as util.index_listed, or loaded by path
    from util import _actions, release_upload

if TYPE_CHECKING:
    from typing import Any, Optional

__all__ = ['PROJECT', 'ACCEPT', 'ATTEMPTS', 'DELAY', 'fetch', 'listed', 'main']

#: The project's normalized name, its page under the simple API root.
PROJECT = 'dictdumper'
#: The simple API's JSON form (PEP 691).
ACCEPT = 'application/vnd.pypi.simple.v1+json'
#: How many times the page is read before a file not listed fails, and how many seconds apart.
ATTEMPTS = 6
DELAY = 10


def fetch(url: 'str') -> 'tuple[int, Any]':
    """``url``'s HTTP status and its body parsed as JSON; ``(0, None)`` where it could not be read.

    ``Cache-Control: max-age=0`` asks the index's CDN for a fresh page, as pip
    asks for one.

    """
    request = urllib.request.Request(url, headers={'Accept': ACCEPT, 'Cache-Control': 'max-age=0'})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:  # nosec: B310 - a fixed https URL
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, None
    except (OSError, ValueError):
        return 0, None


def listed(reply: 'Any') -> 'set[str]':
    """Each ``filename`` of ``reply``'s ``files``, the parsed page; none where it has no such list."""
    files = reply.get('files') if isinstance(reply, dict) else None
    if not isinstance(files, list):
        return set()
    return {entry['filename'] for entry in files if isinstance(entry, dict) and isinstance(entry.get('filename'), str)}


def main(argv: 'Optional[list[str]]' = None) -> 'int':
    """Check that the index lists each of ``$DICTDUMPER_FILES``; the exit status."""
    argparse.ArgumentParser(description=__doc__.split('\n', 1)[0]).parse_args(argv)
    url = os.environ['DICTDUMPER_INDEX_URL'].rstrip('/') + f'/{PROJECT}/'
    index = urllib.parse.urlsplit(url).netloc
    names = []  # type: list[str]
    for pattern in os.environ['DICTDUMPER_FILES'].split('\n'):
        for file in release_upload.expand(pattern):
            if not os.path.isfile(file):
                _actions.annotate('error', f"'{pattern}' matches no file, so nothing of it can be checked on {index}.",
                                  title='Nothing to check')
                return 1
            names.append(os.path.basename(file))
    if not names:
        _actions.annotate('error', 'DICTDUMPER_FILES names no file.', title='Nothing to check')
        return 1

    status, missing = 0, names
    for attempt in range(1, ATTEMPTS + 1):
        if attempt > 1:
            time.sleep(DELAY)
        status, reply = fetch(url)
        found = listed(reply) if status == 200 else set()
        missing = [name for name in names if name not in found]
        if not missing:
            break
        print(f'{url}: HTTP {status or "unread"}, {len(missing)} of {len(names)} files not listed '
              f'(read {attempt} of {ATTEMPTS})', flush=True)
    for name in names:
        if name not in missing:
            print(f'{name} is on {index}', flush=True)
        elif status == 200:
            _actions.annotate('error', f'{url} does not list it after {ATTEMPTS} reads: the upload was refused, '
                                       'which skip-existing passes. An index refuses a file whose bytes it holds '
                                       'under another name.', title=f'{name} is not on {index}')
        else:
            _actions.annotate('error', f'{url} answered HTTP {status or "nothing"} to the last of {ATTEMPTS} reads, '
                                       'so whether it lists the file is unknown.', title=f'{name} unchecked on {index}')
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
