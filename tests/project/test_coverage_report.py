# -*- coding: utf-8 -*-
"""#149: the ``coverage`` job's report, and the comment Coverage Comment renders from it.

:file:`util/coverage_report.py` is run as the ``coverage`` job runs it, on data a
real ``coverage run --parallel-mode`` wrote for a scratch ``dictdumper`` package,
and its summary is then rendered by the script Coverage Comment's step runs, read
out of :file:`.github/workflows/coverage-comment.yml`. So the writer and the
renderer are held to one shape, and the renderer is shown to refuse an artifact
that strays from it.

"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import textwrap
import unittest
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'coverage_report.py'
#: The scratch package: a top-level module with a branch, and a subpackage.
PACKAGE = {
    'pyproject.toml': '[tool.coverage.run]\nsource = ["dictdumper"]\nbranch = true\n',
    'dictdumper/__init__.py': 'from dictdumper.mod import pick\n',
    'dictdumper/mod.py': 'def pick(flag):\n    if flag:\n        return 1\n    return 2\n',
    'dictdumper/sub/__init__.py': '',
    'dictdumper/sub/deep.py': 'def deep():\n    return 3\n',
    'run.py': 'import dictdumper\nfrom dictdumper.sub import deep\ndictdumper.pick(True)\ndeep.deep()\n',
}
SHA = '0123456789abcdef' * 2 + '01234567'


def renderer() -> 'str':
    """The Python Coverage Comment's step feeds the artifact to, from its heredoc."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    (step,) = _workflows.steps('coverage-comment.yml', 'comment')
    found = re.search(r"<<'PY'\n(.*?)\nPY\n", step['run'], re.S)
    assert found is not None, 'the comment step has no Python heredoc'
    return found.group(1)


class TestTheReport(unittest.TestCase):
    """The ``coverage`` job's ``Report coverage`` step, in a scratch checkout."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-149-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.work = pathlib.Path(tmp.name)
        for path, text in PACKAGE.items():
            (self.work / path).parent.mkdir(parents=True, exist_ok=True)
            (self.work / path).write_text(text, encoding='utf-8')
        self.part = self.work / 'coverage-data'
        self.part.mkdir()
        self.page = self.work / 'step-summary.md'
        self.env = {'PATH': os.environ.get('PATH', ''), 'GITHUB_STEP_SUMMARY': str(self.page),
                    'PYTHON': '3.15', 'SHA': SHA, 'LC_ALL': 'C'}

    def measure(self, outcome: 'str' = 'success') -> None:
        """What the coverage leg uploads: its data files and its tests' outcome."""
        result = subprocess.run([sys.executable, '-m', 'coverage', 'run', '--parallel-mode', 'run.py'],  # nosec: B603
                                cwd=self.work, env=self.env, capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for path in self.work.glob('.coverage.*'):
            shutil.move(str(path), str(self.part / path.name))
        (self.part / 'coverage-tests-outcome').write_text(outcome + '\n', encoding='utf-8')

    def report(self) -> 'tuple[int, str]':
        result = subprocess.run([sys.executable, str(SCRIPT), 'coverage-data'],  # nosec: B603
                                cwd=self.work, env=self.env, capture_output=True, text=True, check=False, timeout=60)
        return result.returncode, result.stdout + result.stderr

    def render(self, summary: 'Any') -> 'subprocess.CompletedProcess[str]':
        """Coverage Comment's renderer, run on ``summary`` as the artifact."""
        artifact = self.work / 'artifact.json'
        artifact.write_text(json.dumps(summary), encoding='utf-8')
        script = self.work / 'render.py'
        script.write_text(textwrap.dedent(renderer()), encoding='utf-8')
        env = dict(self.env, HEAD_SHA=SHA, RUN_CONCLUSION='success', RUN_URL='https://example.invalid/run')
        return subprocess.run([sys.executable, '-I', str(script), str(artifact)],  # nosec: B603
                              cwd=self.work, env=env, capture_output=True, text=True, check=False, timeout=60)

    def test_the_summary_counts_each_module_and_the_comment_renders_it(self) -> None:
        self.measure('failure')
        status, output = self.report()
        self.assertEqual(status, 0, output)
        summary = json.loads((self.work / 'coverage-comment' / 'coverage-summary.json').read_text(encoding='utf-8'))
        self.assertEqual(set(summary), {'total', 'tests', 'modules', 'python'})
        self.assertEqual((summary['tests'], summary['python']), ('failure', '3.15'))
        self.assertEqual([row[0] for row in summary['modules']],
                         ['dictdumper/__init__.py', 'dictdumper/mod.py', 'dictdumper/sub'])
        # mod.py: 4 statements, 1 missed, 2 branches, 1 partial.
        self.assertEqual(summary['modules'][1][1:5], [4, 1, 2, 1])
        self.assertTrue(0 < summary['total'] < 100)
        self.assertTrue((self.work / 'coverage-html' / 'index.html').is_file())

        page = self.page.read_text(encoding='utf-8')
        self.assertIn(f"**Coverage: {summary['total']:.2f}%** -- **tests failure**, so this is partial "
                      f'(Python 3.15, `{SHA[:9]}`)', page)
        self.assertIn('| `dictdumper/sub` |', page)

        rendered = self.render(summary)
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        self.assertIn('| `dictdumper/mod.py` | 4 | 1 | 2 | 1 |', rendered.stdout)
        self.assertIn('**tests failure**, so this is partial (Python 3.15', rendered.stdout)
        self.assertTrue(rendered.stdout.rstrip().endswith('<!-- dictdumper-coverage-report -->'))

    def test_the_comment_refuses_an_artifact_off_the_shape(self) -> None:
        good = {'total': 90.0, 'tests': 'success', 'python': '3.15',
                'modules': [['dictdumper/json.py', 10, 1, 4, 1, 85.71]]}
        self.assertEqual(self.render(good).returncode, 0)
        for label, summary in (
                ('markup in a name', dict(good, modules=[['dictdumper/<img src=x>', 10, 1, 4, 1, 85.71]])),
                ('a name off the package', dict(good, modules=[['../etc/passwd', 10, 1, 4, 1, 85.71]])),
                ('a short row', dict(good, modules=[['dictdumper/json.py', 10, 1, 4, 85.71]])),
                ('a float count', dict(good, modules=[['dictdumper/json.py', 10.5, 1, 4, 1, 85.71]])),
                ('a boolean total', dict(good, total=True)),
                ('a negative total', dict(good, total=-1)),
                ('an unknown outcome', dict(good, tests='passed')),
                ('a version holding text', dict(good, python='3.15 [x](y)')),
                ('no version', {key: value for key, value in good.items() if key != 'python'})):
            with self.subTest(case=label):
                self.assertNotEqual(self.render(summary).returncode, 0)

    def test_data_that_did_not_arrive_reports_nothing(self) -> None:
        for label, outcome in (('no data', True), ('no outcome', False)):
            with self.subTest(case=label):
                shutil.rmtree(self.part)
                self.part.mkdir()
                self.page.write_text('', encoding='utf-8')
                if outcome:
                    (self.part / 'coverage-tests-outcome').write_text('success\n', encoding='utf-8')
                else:
                    (self.part / '.coverage.host.1.x').write_text('', encoding='utf-8')
                status, output = self.report()
                self.assertEqual(status, 1, output)
                self.assertIn('::error::Coverage data is incomplete: no ', output)
                self.assertIn('**Coverage not reported:**', self.page.read_text(encoding='utf-8'))
                self.assertFalse((self.work / 'coverage-comment').exists())


if __name__ == '__main__':
    unittest.main()
