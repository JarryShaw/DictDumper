"""The two floors of :file:`util/` (#586), import-light, for the tests that load or run a script.

:data:`UTIL_FLOOR_SCRIPTS` lists the scripts held to :data:`UTIL_FLOOR`, which
:mod:`tests.project.test_requires_python_floor` derives from the workflows. Every other
script may need :data:`UTIL_LATEST`, ``latest`` of :file:`.github/python-versions.toml`,
and :func:`skip_unless_util_latest` skips a test loading or running one on an older
Python. :mod:`tests._pins` does not count that skip's ``sys.version_info``
comparison: ``project-tests`` runs the pins on ``latest``, where it never skips, so a
pin calling it stays one. Standard library only, but for ``tomli`` below 3.11, which
the ``test`` extra installs there.

"""

from __future__ import annotations

import pathlib
import re
import sys
import unittest

try:
    import tomllib
except ImportError:  # below 3.11 (#639)
    import tomli as tomllib

__all__ = ['UTIL_FLOOR', 'UTIL_FLOOR_SCRIPTS', 'VERSIONS', 'UTIL_LATEST', 'read_latest', 'skip_unless_util_latest']

#: The repository root.
ROOT = pathlib.Path(__file__).resolve().parents[1]

#: The floor of the :file:`util/` scripts a leg's own Python, a runner image's ``python3``
#: or conda's base ``python`` runs (#586), and the grammar of every other: the oldest
#: version a matrix holds, of either tier, so a script a KTLO leg runs keeps to the
#: oldest KTLO version (#638, #639). An image's ``python3`` differs by label, and a
#: ``-latest`` label can name the older image while it migrates.
UTIL_FLOOR = (3, 8)

#: The :file:`util/` scripts held to :data:`UTIL_FLOOR`, each with the reason (#586).
UTIL_FLOOR_SCRIPTS = {
    'util/_actions.py': 'imported by the scripts here that write a workflow command, an output or a summary',
    'util/cap_file_size.py': "the leg's Python, under each test command of unit-tests.yml's test",
    'util/check_suite_report.py': "ubuntu-latest's image python3, in ci-reports.yml's discussion",
    'util/classify_changes.py': "ubuntu-latest's image python3, in each changes job",
    'util/codeql_report.py': "ubuntu-latest's image python3, in codeql-analysis.yml's discussion",
    'util/discussion_report.py': "ubuntu-latest's image python3, in every discussion job",
    'util/index_listed.py': "the pypi leg's Python, in create-release.yml",
    'util/issue_pr_kinds.py': "ubuntu-latest's image python3, in cron-issue-pr-kinds.yml",
    'util/ktlo_install.py': "the leg's Python, in the install step of unit-tests.yml's test and "
                            "python-compatibility.yml's compatibility",
    'util/leg_summary.py': "ubuntu-latest's image python3, in each KTLO summary",
    'util/milestone.py': "ubuntu-latest's image python3, in milestone.yml",
    'util/project_status.py': "ubuntu-latest's image python3, as the copy project-status.yml fetches",
    'util/python_floor.py': "the leg's Python, in each Check the tree's Python floor, and imported by "
                            'ktlo_install.py and update_python_versions.py',
    'util/python_versions.py': "ubuntu-latest's image python3, in every job reading the versions",
    'util/release_conda.py': "conda's base python, for `build` in each conda-build job, and the image's python3 in "
                             "create-release.yml's conda",
    'util/release_status.py': "ubuntu-latest's image python3, in create-release.yml's release_status",
    'util/release_tags.py': "the image's python3 before any setup-python, in create-release.yml's github, tag, pypi, "
                            'conda-build and conda',
    'util/release_upload.py': "the pypi leg's Python, and the image's python3 in conda, in create-release.yml",
    'util/stable_branch.py': "ubuntu-latest's image python3, in stable-branch.yml",
    'util/sync_develop.py': "ubuntu-latest's image python3, in sync-develop.yml, and imported by stable_branch.py",
    'util/update_python_versions.py': "ubuntu-latest's image python3, for `publish` in cron-python-versions.yml's pr",
    'util/wheel_rename.py': "the pypi leg's Python, in create-release.yml's Build Package",
}

#: :file:`.github/python-versions.toml`, which the source distribution leaves out.
VERSIONS = ROOT / '.github' / 'python-versions.toml'

#: A ``Programming Language :: Python :: 3.N`` classifier.
_VERSION_CLASSIFIER = re.compile(r'^Programming Language :: Python :: (\d+\.\d+)$')


def read_latest(versions: pathlib.Path = VERSIONS) -> tuple[int, int]:
    """``latest`` of ``versions``, :file:`.github/python-versions.toml`, or, where the source distribution leaves it
    out, the newest version classifier, which :mod:`tests.project.test_requires_python_floor` holds to it."""
    if versions.is_file():
        text = tomllib.loads(versions.read_text(encoding='utf-8'))['latest']
    else:
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        text = max((match.group(1) for match in map(_VERSION_CLASSIFIER.match, project['classifiers']) if match),
                   key=lambda version: tuple(map(int, version.split('.'))))
    major, minor = text.split('.')
    return int(major), int(minor)


#: The version whose standard library and typing the :file:`util/` scripts off the floor
#: set may use (#586): ``latest``, the newest CPython, which each job running one sets up.
UTIL_LATEST = read_latest()


def skip_unless_util_latest(*scripts: str) -> None:
    """Skip the caller on a Python older than :data:`UTIL_LATEST`, which ``scripts``, the :file:`util/` scripts off
    the floor set it loads or runs, may need (#586)."""
    floor = sorted(set(scripts) & set(UTIL_FLOOR_SCRIPTS))
    if not scripts or floor:
        raise AssertionError(f'no script off the floor set to skip for: {floor or "none given"}')
    if sys.version_info[:2] < UTIL_LATEST:
        raise unittest.SkipTest(f'{", ".join(scripts)} may need Python {UTIL_LATEST[0]}.{UTIL_LATEST[1]} (#586)')
