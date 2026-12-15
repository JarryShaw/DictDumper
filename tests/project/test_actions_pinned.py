# -*- coding: utf-8 -*-
"""#149: every action the ported workflows run is pinned to a commit.

A tag or a branch is a reference the action's owner can move, so ``uses:
owner/repo@v4`` runs whatever that reference names on the day of the run. Each
``uses:`` outside this repository therefore names a full commit and carries the
release that commit is as a trailing comment::

    uses: actions/checkout@<40-hex sha> # v7.0.1

which is the form Dependabot's ``github-actions`` ecosystem rewrites on a bump,
commit and comment together. A local ``./`` reference and a ``docker://`` image
are not actions fetched by tag, so they are left alone.

The check reads the raw text of :data:`PINNED_WORKFLOWS`, since YAML drops the
comment, and the job Create Release reads the Python versions in.

"""

from __future__ import annotations

import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    import pathlib

#: The workflows held to commit pins. A workflow ported from PyPCAPKit joins
#: them in the change that ports it.
PINNED_WORKFLOWS = (
    'ci-reports.yml',
    'codeql-analysis.yml',
    'coverage-comment.yml',
    'create-release.yml',
    'cron-python-versions.yml',
    'deploy-pages.yml',
    'lint.yml',
    'milestone.yml',
    'project-status-on-release.yml',
    'python-compatibility.yml',
    'stable-branch.yml',
    'sync-develop.yml',
    'unit-tests.yml',
)
#: Every ``uses:`` key, quoted or not, with whatever follows it on the line.
USES = re.compile(r'''(?m)^\s*(?:-\s+)?uses:\s*(?P<ref>['"]?[^\s'"#]+['"]?)(?P<rest>.*)$''')
#: What must follow a non-local reference's ``@``: a commit, then its version.
PIN = re.compile(r'[0-9a-f]{40}')
COMMENT = re.compile(r'\s+# v\d[\w.-]*\s*')


def files() -> 'list[pathlib.Path]':
    """:data:`PINNED_WORKFLOWS`, or the caller skipped where :file:`.github/` is missing."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return [_workflows.WORKFLOWS / name for name in PINNED_WORKFLOWS]


def unpinned(text: 'str') -> 'list[str]':
    """Each non-local ``uses:`` line of ``text`` not pinned to a commit with a version comment."""
    bad = []
    for match in USES.finditer(text):
        ref = match['ref'].strip('\'"')
        if ref.startswith(('./', 'docker://')):
            continue
        _, _, version = ref.partition('@')
        if PIN.fullmatch(version) is None or COMMENT.fullmatch(match['rest']) is None:
            bad.append(match.group(0).strip())
    return bad


class TestEveryActionIsPinned(unittest.TestCase):
    """No ``uses:`` of a ported workflow names a tag or a branch."""

    def test_the_files_exist(self) -> None:
        for path in files():
            with self.subTest(file=path.name):
                self.assertTrue(path.is_file())

    def test_every_action_is_a_commit_with_its_version(self) -> None:
        texts = {path.name: path.read_text(encoding='utf-8') for path in files()}
        self.assertTrue(any(USES.search(text) for text in texts.values()))
        for name, text in texts.items():
            with self.subTest(file=name):
                self.assertEqual(unpinned(text), [])

    def test_the_parsed_reference_is_the_commit(self) -> None:
        """What GitHub runs is what YAML reads, and the comment is not part of it."""
        for path in files():
            for job_id, job in (_workflows.load(path).get('jobs') or {}).items():
                for entry in job.get('steps') or []:
                    uses = str(entry.get('uses', ''))
                    if not uses or uses.startswith(('./', 'docker://')):
                        continue
                    with self.subTest(file=path.name, job=job_id, uses=uses):
                        action, _, sha = uses.partition('@')
                        self.assertRegex(sha, r'^[0-9a-f]{40}$')
                        self.assertTrue(_workflows.pinned(uses, action))
                        self.assertTrue(_workflows.versions(path, action))

    def test_each_action_is_pinned_to_one_release(self) -> None:
        """A bump moves every pin of an action, so no two workflows run different ones."""
        pins = {}  # type: dict[str, set[tuple[str, str]]]
        for path in files():
            for match in _workflows.PINNED.finditer(path.read_text(encoding='utf-8')):
                pins.setdefault(match['action'], set()).add((match['sha'], match['version']))
        self.assertTrue(pins)
        for action, found in pins.items():
            with self.subTest(action=action):
                self.assertEqual(len(found), 1, found)

    def test_create_release_reads_the_versions_with_a_pinned_checkout(self) -> None:
        files()
        for entry in _workflows.steps('create-release.yml', 'python-versions'):
            if 'uses' in entry:
                with self.subTest(uses=entry['uses']):
                    self.assertTrue(_workflows.pinned(entry['uses'], entry['uses'].partition('@')[0]))

    def test_the_check_refuses_a_tag_a_branch_and_a_missing_comment(self) -> None:
        sha = '0' * 40
        for line in ('- uses: actions/checkout@v7',
                     '  uses: pypa/gh-action-pypi-publish@release/v1',
                     f'- uses: actions/checkout@{sha}',
                     f'- uses: actions/checkout@{sha} # latest',
                     f'- uses: actions/checkout@{sha[:7]} # v7.0.1',
                     "- uses: 'actions/checkout@v7' # v7.0.1"):
            with self.subTest(line=line):
                self.assertEqual(unpinned(line + '\n'), [line.strip()])
        for line in (f'- uses: actions/checkout@{sha} # v7.0.1',
                     f'  uses: github/codeql-action/init@{sha} # v4.39.0',
                     '  uses: ./.github/workflows/unit-tests.yml',
                     '  uses: docker://alpine:3.20',
                     '#   uses: some/action@master'):
            with self.subTest(line=line):
                self.assertEqual(unpinned(line + '\n'), [])


if __name__ == '__main__':
    unittest.main()
