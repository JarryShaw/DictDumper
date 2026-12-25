# -*- coding: utf-8 -*-
"""Why a Create Release run did or did not release anything, in one place (#160).

:file:`.github/workflows/create-release.yml`'s ``release_status`` job runs it as
``python3 util/release_status.py``, the step "Report why this run did or did not
release anything", on ``!cancelled()``, so it reports whatever skipped or failed
upstream. It reads each job's ``needs.<job>.result`` and ``version_check``'s
outputs from the step's ``env:`` and prints one annotation, the first that
applies:

1. ``version_check`` did not succeed, a tag not named after the version
   included: a warning.
2. The version is a ``.devN``, which skips the gate and every publisher on
   purpose: a notice.
3. The release test gate did not complete (:func:`incomplete`): a warning.
4. Every job of :data:`JOBS` succeeded: a notice.
5. A release job did not complete, ``github``'s rejected approval included: a
   warning naming each job's result.
6. Otherwise a release job skipped with nothing upstream to explain it: an
   ``::error``, and status 1, the one outcome that fails the job, since every
   release job runs whenever the gate and ``github`` succeed.

A variable the step's ``env:`` names that is unset, which Actions never leaves
it, ends the script with ``<name>: unbound variable`` and status 1, as a shell's
``set -u`` would. The job checks out :file:`util/` alone and has no setup-python,
so this is standard library only.

"""

from __future__ import annotations

import argparse
import os
import sys
from typing import TYPE_CHECKING

try:  # run as `python util/release_status.py`, with util/ first on sys.path
    import _actions
except ImportError:  # imported as util.release_status, or loaded by path
    from util import _actions

if TYPE_CHECKING:
    from typing import Optional

__all__ = ['JOBS', 'Unbound', 'var', 'incomplete', 'report', 'main']

#: Each release job, by the variable carrying its ``needs.<job>.result``: the
#: publishers, with the build and the install test ``conda`` publishes after (#384).
JOBS = (
    ('github', 'DICTDUMPER_GITHUB_JOB'),
    ('tag', 'DICTDUMPER_TAG_JOB'),
    ('pypi', 'DICTDUMPER_PYPI_JOB'),
    ('conda-build', 'DICTDUMPER_CONDA_BUILD_JOB'),
    ('conda-test', 'DICTDUMPER_CONDA_TEST_JOB'),
    ('conda', 'DICTDUMPER_CONDA_JOB'),
)


class Unbound(Exception):
    """A variable read as ``$NAME`` that is unset, which ``set -u`` refuses."""


def var(name: 'str') -> 'str':
    """``$name``; :exc:`Unbound` where it is unset."""
    try:
        return os.environ[name]
    except KeyError:
        raise Unbound(name) from None


def incomplete(result: 'str') -> 'bool':
    """Whether a job's ``result`` says it did not complete: any but ``success`` or ``skipped``.

    Besides ``failure`` and ``cancelled``, that covers ``abandoned``, which GitHub
    gives a job no runner acquired and does not document, and any result it adds.

    """
    return result not in ('success', 'skipped')


def say(level: 'str', title: 'str', message: 'str') -> 'None':
    """Print the ``::level`` annotation unescaped, as a shell's ``echo`` writes it."""
    _actions.say(_actions.annotation(level, message, title=title, escape=False))


def report() -> 'int':
    """Print the run's outcome; the exit status."""
    version = var('DICTDUMPER_VERSION')
    if var('DICTDUMPER_VERSION_CHECK') != 'success':
        say('warning', 'Release blocked before it could start',
            f"version_check concluded '{var('DICTDUMPER_VERSION_CHECK')}', so neither the release test gate nor any "
            "release job ran. Its log says why, a tag not named after __version__ included.")
        return 0
    if var('DICTDUMPER_DEV_RELEASE') == 'true':
        say('notice', 'Nothing to release',
            f'{version} is a development release (.devN), so the gate and every publisher skipped on purpose.')
        return 0
    if incomplete(var('DICTDUMPER_UNIT_TESTS')):
        say('warning', 'Release blocked by the test gate',
            f"the release test gate concluded '{var('DICTDUMPER_UNIT_TESTS')}', so no release job ran for "
            f'{version}.')
        return 0
    results = {job: var(name) for job, name in JOBS}
    jobs = ' '.join(f'{job}={result}' for job, result in results.items())
    if all(result == 'success' for result in results.values()):
        say('notice', 'Release complete', f'dictdumper {version} is released: {jobs}.')
        return 0
    if any(incomplete(result) for result in results.values()):
        say('warning', 'Release did not complete',
            f"{jobs} for {version}. A release job did not complete: it failed, was cancelled, got no runner or had "
            "its approval rejected, so the jobs after it skipped; see its log or annotations, then re-run this run's "
            "failed jobs.")
        return 0
    say('error', 'Release skipped without a cause',
        f"{jobs} for {version}, with the gate '{var('DICTDUMPER_UNIT_TESTS')}': a release job skipped though nothing "
        "before it failed. Check the jobs' needs and if: conditions.")
    return 1


def main(argv: 'Optional[list[str]]' = None) -> 'int':
    """Report the run's outcome from the step's ``env:``; the exit status."""
    argparse.ArgumentParser(description=__doc__.split('\n', 1)[0]).parse_args(argv)
    try:
        return report()
    except Unbound as error:
        sys.stdout.flush()
        print(f'{error}: unbound variable', file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
