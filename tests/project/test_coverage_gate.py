"""#150: the coverage floor, and the gate that fails a pull request below its base.

* :class:`TestTheFloor`: :file:`pyproject.toml` sets ``fail_under`` where coverage
  reads it, and :file:`util/coverage_report.py` still writes the summary the comment
  renders when a total is under it, then fails.
* :class:`TestTheBaseGate`: ``coverage_report.py --base`` measures a scratch base
  checkout as the coverage leg measures the head, less the project pins its own
  :file:`tests/_pins.py` prints (#252), and compares ``TOTAL`` with it.
* :class:`TestTheGateInTheWorkflow`: the ``coverage`` job runs it on its own pull
  request against the merge commit's first parent, with the leg's own pytest
  arguments.

"""

from __future__ import annotations

import importlib.util
import os
import pathlib
import shlex
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import tomllib
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._util_floors import skip_unless_util_latest
from tests.project.test_coverage_report import PACKAGE, SHA

if TYPE_CHECKING:
    from types import ModuleType

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'coverage_report.py'
#: ``fail_under``: develop measured 100.00% on CPython 3.11 and 3.15 (#150).
FLOOR = 100
#: A scratch base: :data:`PACKAGE`'s module, under a test that takes one branch of
#: ``pick``, and a :file:`tests/project` the leg leaves out, which would fail.
BASE = {
    'pyproject.toml': ('[tool.coverage.run]\nsource = ["dictdumper"]\nbranch = true\n'
                       '[tool.coverage.report]\nfail_under = 100\n'),
    'dictdumper/__init__.py': PACKAGE['dictdumper/__init__.py'],
    'dictdumper/mod.py': PACKAGE['dictdumper/mod.py'],
    'tests/test_mod.py': ('import unittest\nimport dictdumper\n\n\nclass TestPick(unittest.TestCase):\n'
                          '    def test_pick(self):\n        self.assertEqual(dictdumper.pick(True), 1)\n'),
    'tests/project/test_pins.py': 'def test_left_out():\n    raise AssertionError\n',
}
#: :data:`BASE`'s total: 4 of 5 statements and 1 of 2 branches.
BASE_TOTAL = '71.43'


def script() -> ModuleType:
    """:file:`util/coverage_report.py`, loaded by path from the repository root."""
    skip_unless_util_latest('util/coverage_report.py')
    spec = importlib.util.spec_from_file_location('coverage_report_150', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Scratch(unittest.TestCase):
    """A scratch directory, and the script run in it with a job's environment."""

    def setUp(self) -> None:
        skip_unless_util_latest('util/coverage_report.py')
        self.work = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-150-')))
        self.page = self.work / 'step-summary.md'
        self.outputs = self.work / 'outputs'
        self.page.write_text('', encoding='utf-8')
        self.outputs.write_text('', encoding='utf-8')
        self.env = {'PATH': os.environ.get('PATH', ''), 'GITHUB_STEP_SUMMARY': str(self.page),
                    'GITHUB_OUTPUT': str(self.outputs), 'PYTHON': '3.15', 'SHA': SHA, 'BASE_SHA': SHA[::-1],
                    'LC_ALL': 'C'}

    def write(self, files: dict[str, str], into: pathlib.Path) -> None:
        for path, text in files.items():
            (into / path).parent.mkdir(parents=True, exist_ok=True)
            (into / path).write_text(text, encoding='utf-8')

    def run_script(self, *argv: str, **env: str) -> tuple[int, str]:
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), *argv],  # nosec: B603
                                cwd=self.work, env=dict(self.env, **env), capture_output=True, text=True,
                                check=False, timeout=120)
        return result.returncode, result.stdout + result.stderr


class TestTheFloor(_Scratch):
    """``fail_under``, as coverage and the ``Report coverage`` step apply it."""

    def test_pyproject_sets_the_floor_where_coverage_reads_it(self) -> None:
        if not (ROOT / 'pyproject.toml').is_file():  # pragma: no cover
            self.skipTest('pyproject.toml is not present')
        report = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['coverage']['report']
        self.assertEqual(report['fail_under'], FLOOR)
        # coverage reads the first of these it finds, ahead of pyproject.toml.
        self.assertFalse((ROOT / '.coveragerc').exists())
        for name in ('setup.cfg', 'tox.ini'):
            with self.subTest(file=name):
                path = ROOT / name
                self.assertFalse(path.is_file() and 'coverage:' in path.read_text(encoding='utf-8'))

    def report(self, fail_under: int) -> tuple[int, str]:
        """The ``coverage`` job's report on :data:`PACKAGE`, measured below 100, under ``fail_under``."""
        self.write(dict(PACKAGE, **{'pyproject.toml': PACKAGE['pyproject.toml']
                                    + f'[tool.coverage.report]\nfail_under = {fail_under}\n'}), self.work)
        part = self.work / 'coverage-data'
        part.mkdir()
        measured = subprocess.run([sys.executable, '-m', 'coverage', 'run', '--parallel-mode', 'run.py'],  # nosec: B603
                                  cwd=self.work, env=self.env, capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(measured.returncode, 0, measured.stdout + measured.stderr)
        for path in self.work.glob('.coverage.*'):
            shutil.move(str(path), str(part / path.name))
        (part / 'coverage-tests-outcome').write_text('success\n', encoding='utf-8')
        return self.run_script('coverage-data')

    def total(self) -> str:
        lines = self.outputs.read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith('total='), lines)
        return lines[0].partition('=')[2]

    def test_a_total_under_the_floor_is_reported_then_fails(self) -> None:
        status, output = self.report(100)
        self.assertEqual(status, 2, output)
        total = self.total()
        self.assertRegex(total, r'^\d+\.\d\d$')
        self.assertLess(float(total), 100)
        # What the comment and the HTML artifact need is still written.
        self.assertTrue((self.work / 'coverage-comment' / 'coverage-summary.json').is_file())
        self.assertTrue((self.work / 'coverage-html' / 'index.html').is_file())
        # An annotation escapes `%` as `%25`.
        self.assertIn(f"::error::Coverage {total}%25 is below pyproject.toml's fail_under.", output)
        page = self.page.read_text(encoding='utf-8')
        self.assertIn(f'**Coverage: {total}%**', page)
        self.assertIn(f"\n\n**Coverage below the floor:** {total}% is under pyproject.toml's `fail_under`.\n", page)

    def test_a_total_at_the_floor_passes(self) -> None:
        status, output = self.report(50)
        self.assertEqual(status, 0, output)
        self.assertGreater(float(self.total()), 50)
        self.assertNotIn('::error', output)
        self.assertNotIn('below the floor', self.page.read_text(encoding='utf-8'))


class TestTheBaseGate(_Scratch):
    """``coverage_report.py --base``, on a scratch base checkout."""

    def setUp(self) -> None:
        super().setUp()
        self.base = self.work / 'base'
        self.write(BASE, self.base)

    def compare(self, total: str) -> tuple[int, str]:
        return self.run_script('--base', str(self.base), TOTAL=total)

    def test_a_total_at_or_above_the_base_passes(self) -> None:
        for total in (BASE_TOTAL, '80.00', '100.00'):
            with self.subTest(total=total):
                status, output = self.compare(total)
                self.assertEqual(status, 0, output)
                self.assertNotIn('::error', output)
                # tests/project was left out, as the leg leaves it out.
                self.assertNotIn('::warning', output)
                self.assertIn(f"**No coverage drop:** {total}% against the base's {BASE_TOTAL}% (`{SHA[::-1][:9]}`).",
                              self.page.read_text(encoding='utf-8'))

    def test_a_total_below_the_base_fails(self) -> None:
        status, output = self.compare('71.42')
        self.assertEqual(status, 1, output)
        self.assertIn(f"::error::Coverage 71.42%25 is below the base's {BASE_TOTAL}%25 ({SHA[::-1][:9]}).", output)
        self.assertIn(f"**Coverage dropped:** 71.42%, below the base's {BASE_TOTAL}% (`{SHA[::-1][:9]}`).",
                      self.page.read_text(encoding='utf-8'))

    def test_a_base_that_rounds_down_is_compared_rounded(self) -> None:
        # 5 of 5 statements and 1 of 2 branches: 6/7 is 85.714...%, which rounds down.
        self.write({'dictdumper/mod.py': 'def pick(flag):\n    if flag:\n        pass\n    return 1\n'}, self.base)
        status, output = self.compare('85.71')
        self.assertEqual(status, 0, output)
        self.assertNotIn('::error', output)
        self.assertIn(f"**No coverage drop:** 85.71% against the base's 85.71% (`{SHA[::-1][:9]}`).",
                      self.page.read_text(encoding='utf-8'))

    def test_a_base_whose_tests_fail_is_compared_as_partial(self) -> None:
        self.write({'tests/test_broken.py': 'def test_broken():\n    raise AssertionError\n'}, self.base)
        status, output = self.compare(BASE_TOTAL)
        self.assertEqual(status, 0, output)
        self.assertIn(f'::warning::The base, {SHA[::-1][:9]}, failed its tests, so its total is partial.', output)
        self.assertIn(', partial as its tests failed).', self.page.read_text(encoding='utf-8'))
        self.assertEqual(self.compare('70.00')[0], 1)

    def test_no_total_for_either_side_fails_closed(self) -> None:
        # pytest finds no tests, so no line runs, which `coverage json` reports as 0%.
        shutil.rmtree(self.base / 'tests')
        status, output = self.compare('100.00')
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error::Coverage not compared with the base: nothing of the base, {SHA[::-1][:9]}, '
                      'was measured.', output)
        self.assertIn(f'**Coverage not compared with the base:** nothing of the base, {SHA[::-1][:9]}, was measured.',
                      self.page.read_text(encoding='utf-8'))
        # coverage cannot read the base's configuration, so writes no data.
        self.write({'pyproject.toml': 'not [toml\n'}, self.base)
        status, output = self.compare('100.00')
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error::Coverage not compared with the base: `coverage combine` exited 1 on the base, '
                      f'{SHA[::-1][:9]}.', output)
        for total in ('', 'n/a'):
            with self.subTest(total=total):
                status, output = self.compare(total)
                self.assertEqual(status, 1, output)
                self.assertIn(f"::error::Coverage not compared with the base: TOTAL is {total!r}", output)

    def test_a_base_predating_the_coverage_leg_passes_with_a_notice(self) -> None:
        """A base whose :file:`pyproject.toml` holds no ``[tool.coverage.run]`` table, as v0.8.5's does, predates the
        coverage leg."""
        why = f'the base, {SHA[::-1][:9]}, predates the coverage leg, so it has no total to drop from'
        for pyproject in ('[project]\nname = "dictdumper"\n', '[tool.coverage.report]\nfail_under = 100\n'):
            with self.subTest(pyproject=pyproject):
                self.write({'pyproject.toml': pyproject}, self.base)
                self.page.write_text('', encoding='utf-8')
                status, output = self.compare('0.00')
                self.assertEqual(status, 0, output)
                self.assertIn(f'::notice::Coverage not compared with the base: {why}.', output)
                self.assertNotIn('::error', output)
                self.assertNotIn('::group::', output)  # the base's tests never ran
                self.assertEqual(self.page.read_text(encoding='utf-8').strip(),
                                 f'**Coverage not compared with the base:** {why}.')
        # Without a total of its own, the pull request fails closed.
        status, output = self.compare('')
        self.assertEqual(status, 1, output)
        self.assertIn("::error::Coverage not compared with the base: TOTAL is ''", output)

    def test_a_base_with_a_classifier_measures_the_modules_that_vary(self) -> None:
        """#252: of :file:`tests/project`, only the pins the base's :file:`tests/_pins.py` prints are left out."""
        self.write({'tests/__init__.py': '', 'tests/project/__init__.py': '',
                    'tests/_pins.py': (ROOT / 'tests' / '_pins.py').read_text(encoding='utf-8'),
                    'tests/project/test_varies.py': ('import dictdumper\n\n\ndef test_other():\n'
                                                     '    assert dictdumper.pick(False) == 2\n')}, self.base)
        status, output = self.compare('100.00')
        self.assertEqual(status, 0, output)
        self.assertNotIn('::warning', output)  # the failing pin was left out
        self.assertIn("**No coverage drop:** 100.00% against the base's 100.00%",
                      self.page.read_text(encoding='utf-8'))

    def test_a_base_whose_pins_cannot_be_computed_fails_closed(self) -> None:
        self.write({'tests/_pins.py': 'raise SystemExit(3)\n'}, self.base)
        status, output = self.compare('100.00')
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error::Coverage not compared with the base: the project pins of the base, '
                      f'{SHA[::-1][:9]}, could not be computed.', output)

    def test_it_takes_either_a_part_or_a_base(self) -> None:
        for argv in ((), ('coverage-data', '--base', str(self.base))):
            with self.subTest(argv=argv):
                status, output = self.run_script(*argv)
                self.assertEqual(status, 2, output)
                self.assertIn('give either PART or --base', output)


class TestTheGateInTheWorkflow(unittest.TestCase):
    """The ``coverage`` job's ``Compare with the base`` step."""

    def setUp(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        self.steps = _workflows.steps('unit-tests.yml', 'coverage')
        self.names = [step.get('name') for step in self.steps]

    def test_the_checkout_fetches_the_merge_commits_parent(self) -> None:
        self.assertEqual(self.steps[0]['with'], {'fetch-depth': 2, 'persist-credentials': False})

    def test_it_compares_the_reported_total_on_its_own_pull_request(self) -> None:
        report = self.steps[self.names.index('Report coverage')]
        self.assertEqual((report['id'], report['run']), ('report', 'python util/coverage_report.py "$DATA"'))
        step = self.steps[self.names.index('Compare with the base')]
        self.assertGreater(self.steps.index(step), self.steps.index(report))
        self.assertEqual(step['if'], "${{ !cancelled() && steps.report.outputs.total != '' && "
                                     "github.event_name == 'pull_request' && github.workflow == 'Unit Tests' }}")
        self.assertEqual(step['env'], {'TOTAL': '${{ steps.report.outputs.total }}'})
        self.assertEqual(step['run'].splitlines(), [
            'base=$(git rev-parse HEAD^1)',
            'git worktree add --detach "$RUNNER_TEMP/base" "$base"',
            'python -m pip install -e "$RUNNER_TEMP/base[test]"',
            'BASE_SHA="$base" python util/cap_file_size.py python util/coverage_report.py --base "$RUNNER_TEMP/base"',
        ])

    def test_the_base_is_measured_as_the_coverage_leg_measures_the_head(self) -> None:
        run = next(step['run'] for step in _workflows.steps('unit-tests.yml', 'test') if step.get('id') == 'tests')
        self.assertIn('python -m coverage run --parallel-mode -m pytest "$@"', run)
        module = script()
        self.assertIn(f'\nset -- {shlex.join(module.TESTS)}\n', run)
        self.assertIn(f'pins=$(python -c "{module.PINS}")', run)
        self.assertIn('set -- "$@" --ignore="$pin"\n', run)
        self.assertEqual(module.BASE_COMMANDS[0], ('run', '--parallel-mode', '-m', 'pytest'))


if __name__ == '__main__':
    unittest.main()
