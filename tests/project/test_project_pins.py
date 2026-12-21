# -*- coding: utf-8 -*-
"""#252: the project pins, by :mod:`tests._pins`, PyPCAPKit's rule.

A :file:`tests/project` module that imports :mod:`dictdumper`, or compares
``sys.version_info`` or ``sys.implementation``, may answer differently on another
interpreter, so it is no pin and ``test`` runs it on every leg; ``project-tests`` runs
the pins once. A test reading :file:`.github/` skips in the sdist, which does not ship it.

"""

from __future__ import annotations

import os
import pathlib
import shlex
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _pins, _workflows
from tests._bash import bash_argv

if TYPE_CHECKING:
    from typing import Optional

#: The arguments the ``test`` step gives pytest before it leaves out each pin.
TESTS = ['tests', '-p', 'no:cacheprovider']
#: How both steps run ``python``: under :file:`util/cap_file_size.py` (#435).
CAP = ['util/cap_file_size.py', 'python']


def scratch(case: 'unittest.TestCase') -> 'pathlib.Path':
    tmp = tempfile.TemporaryDirectory(prefix='dictdumper-252-')  # pylint: disable=consider-using-with
    case.addCleanup(tmp.cleanup)
    return pathlib.Path(tmp.name).resolve()


class TestTheRule(unittest.TestCase):
    """:func:`~tests._pins.varies_by_interpreter` on a module written for each case."""

    def varies(self, source: 'str') -> 'bool':
        path = scratch(self) / 'test_probe.py'
        path.write_text(source, encoding='utf-8')
        return _pins.varies_by_interpreter(path)

    def test_each_way_of_reaching_the_package_is_seen(self) -> None:
        cases = {
            'import dictdumper': 'import dictdumper\n',
            'nested from-import': 'def test():\n    from dictdumper.formats import json\n',
            'import_module, literal': 'import importlib\nimportlib.import_module("dictdumper.formats")\n',
            'import_module, computed': 'import importlib\ndef f(name):\n    importlib.import_module(name)\n',
            'mock.patch target': 'from unittest import mock\n@mock.patch("dictdumper.dumper.Dumper")\n'
                                 'def test(_):\n    pass\n',
            '-m in a child': 'import subprocess, sys\nsubprocess.run([sys.executable, "-m", "dictdumper"])\n',
            '-c in a child': 'import subprocess, sys\nSCRIPT = "import dictdumper"\n'
                             'subprocess.run([sys.executable, "-c", SCRIPT])\n',
            'version branch': 'import sys, unittest\n@unittest.skipIf(sys.version_info < (3, 13), "")\n'
                              'def test():\n    pass\n',
            'version branch, imported bare': 'from sys import version_info\nNEW = version_info >= (3, 13)\n',
            'implementation branch': 'import sys\nPYPY = sys.implementation.name == "pypy"\n',
            'platform branch': 'import platform\nPYPY = platform.python_implementation() == "PyPy"\n',
            'a file that imports it, by path': 'import importlib.util\nfrom tests._pins import ROOT\n'
                                               'importlib.util.spec_from_file_location('
                                               '"s", ROOT / "tests" / "_support.py")\n',
            'a computed script name': 'import importlib.util\ndef load(name):\n'
                                      '    importlib.util.spec_from_file_location(name, f"util/{name}.py")\n',
            'a module that imports it on import': 'from tests._support import ROUND_TRIP\n',
            'a test directory a child collects': 'import subprocess, sys\n'
                                                 'subprocess.run([sys.executable, "-m", "pytest", "tests/project"])\n',
            'a module a child runs by name': 'import subprocess, sys\n'
                                             'subprocess.run([sys.executable, "-m", "unittest", "tests._support"])\n',
            'a file a child runs by a ./ path': 'import subprocess, sys\n'
                                                'subprocess.run([sys.executable, "./tests/_support.py"])\n',
            'unparsable': 'def broken(:\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), True)

    def test_text_and_scripts_that_import_nothing_are_independent(self) -> None:
        cases = {
            'reads text': 'from tests._pins import ROOT\nTEXT = (ROOT / "dictdumper" / "__init__.py").read_text()\n',
            'names it in prose': 'MESSAGE = "run python -c \'import dictdumper\' to check"\n'
                                 'PATH = "util/bump_version.py"\n',
            'a dotted name, not imported': 'NAME = "dictdumper.formats.json"\n',
            'a script that imports nothing, by path': 'import importlib.util\nfrom tests._pins import ROOT\n'
                                                      'importlib.util.spec_from_file_location('
                                                      '"m", ROOT / "util" / "milestone.py")\n',
            'an attribute of a helper module': 'from tests import _workflows as workflows\nROOT = workflows.ROOT\n',
            'a version only assigned': 'import types\nFAKE = types.SimpleNamespace()\nFAKE.version_info = (3, 5)\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), False)

    def test_a_relative_import_resolves_against_its_package(self) -> None:
        """``from .. import _helper`` in :file:`tests/project` runs :file:`tests/_helper.py`."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        (root / 'tests' / '_helper.py').write_text('import dictdumper\n', encoding='utf-8')
        probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
        probe.write_text('from .. import _helper\n', encoding='utf-8')
        with mock.patch.object(_pins, 'ROOT', root):
            self.assertIs(_pins.varies_by_interpreter(probe), True)

    def test_a_pin_is_a_test_module_under_tests_project(self) -> None:
        for module in ('tests/test_json_unit.py', 'tests/project/__init__.py', 'tests/_pins.py',
                       'util/milestone.py', 'tests/project/test_absent.py'):
            with self.subTest(module=module):
                self.assertIs(_pins.is_project_pin(module), False)


class TestThePins(unittest.TestCase):
    """The modules under :file:`tests/project` as they are."""

    def test_every_module_is_classified(self) -> None:
        pins = _pins.project_pin_paths()
        self.assertEqual(list(pins), sorted(set(pins)))
        rest = [path.relative_to(_pins.ROOT).as_posix()
                for path in (_pins.TESTS_ROOT / _pins.PROJECT_PINS_DIR).rglob('test_*.py')
                if path.relative_to(_pins.ROOT).as_posix() not in pins]
        self.assertTrue(pins)
        self.assertTrue(rest)
        for module in pins:
            with self.subTest(module=module):
                self.assertTrue(module.startswith(f'tests/{_pins.PROJECT_PINS_DIR}/'))
                self.assertFalse(_pins.varies_by_interpreter(module))
        for module in rest:
            with self.subTest(module=module):
                self.assertTrue(_pins.varies_by_interpreter(module))

    def test_a_pin_that_reaches_the_package_or_the_interpreter_is_no_pin(self) -> None:
        """Each pin, copied as it is, stays one; copied with either line added, it is none."""
        root = scratch(self) / 'tests'
        (root / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        mutations = {'imports': '\nimport dictdumper\n',
                     'compares': '\nimport sys\nNEW = sys.version_info >= (3, 13)\n'}
        pins = _pins.project_pin_paths()
        with mock.patch.object(_pins, 'TESTS_ROOT', root):
            for module in pins:
                source = (_pins.ROOT / module).read_text(encoding='utf-8')
                path = root / _pins.PROJECT_PINS_DIR / pathlib.PurePosixPath(module).name
                path.write_text(source, encoding='utf-8')
                with self.subTest(module=module):
                    self.assertIs(_pins.is_project_pin(path), True)
                for name, line in mutations.items():
                    mutated = path.with_name(f'{path.stem}_{name}.py')
                    mutated.write_text(source + line, encoding='utf-8')
                    with self.subTest(module=module, mutation=name):
                        self.assertIs(_pins.is_project_pin(mutated), False)


class TestTheSteps(unittest.TestCase):
    """``test`` and ``project-tests`` select through :data:`~tests._pins.PROJECT_PINS_SELECTOR`."""

    def setUp(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        if not _workflows.HAS_YAML:
            raise unittest.SkipTest(_workflows.NO_YAML)
        self.tests = next(step for step in _workflows.steps('unit-tests.yml', 'test') if step.get('id') == 'tests')
        self.pins = next(step for step in _workflows.steps('unit-tests.yml', 'project-tests')
                         if step.get('name') == 'Run the project pins')
        self.tmp = scratch(self)

    def run_step(self, step: 'dict[str, str]', selector: 'Optional[str]' = None,
                 **env: 'str') -> 'tuple[int, str, Optional[list[str]]]':
        """``step``'s script under ``bash -e``, its ``python -c`` running ``selector``, the
        real classifier by default; its status, output, and what it ran ``python`` with."""
        bin_dir = self.tmp / 'bin'
        bin_dir.mkdir(exist_ok=True)
        record = self.tmp / 'argv'
        record.unlink(missing_ok=True)
        selected = f'exec {shlex.quote(sys.executable)} "$@"' if selector is None else selector
        python = bin_dir / 'python'
        python.write_text(f'#!/bin/sh\nif [ "$1" = "-c" ]; then\n  {selected}\nfi\n'
                          'printf "%s\\n" "$@" > "$RECORD"\n', encoding='utf-8')
        python.chmod(0o755)
        environ = {**os.environ, 'PATH': f'{bin_dir}{os.pathsep}{os.environ.get("PATH", "")}',
                   'RECORD': str(record), **env}
        result = subprocess.run(bash_argv('-e', '-c', step['run']),  # nosec: B603 B607
                                cwd=_pins.ROOT, env=environ, capture_output=True, text=True, check=False,
                                timeout=120)
        argv = record.read_text(encoding='utf-8').splitlines() if record.exists() else None
        return result.returncode, result.stdout + result.stderr, argv

    def test_both_ask_the_classifier(self) -> None:
        for step in (self.tests, self.pins):
            with self.subTest(step=step['name']):
                self.assertIn(f'pins=$({_pins.PROJECT_PINS_SELECTOR})', step['run'])

    def test_test_leaves_out_each_pin(self) -> None:
        ignored = [f'--ignore={pin}' for pin in _pins.project_pin_paths()]
        for coverage, command in (('', ['-m', 'pytest']),
                                  ('true', ['-m', 'coverage', 'run', '--parallel-mode', '-m', 'pytest'])):
            with self.subTest(coverage=coverage):
                status, output, argv = self.run_step(self.tests, COVERAGE=coverage)
                self.assertEqual(status, 0, output)
                self.assertEqual(argv, [*CAP, *command, *TESTS, *ignored])

    def test_project_tests_runs_the_pins_and_all_of_tests_project_on_a_docs_only_diff(self) -> None:
        for code, selection in (('true', list(_pins.project_pin_paths())), ('', list(_pins.project_pin_paths())),
                                ('false', ['tests/project'])):
            with self.subTest(code=code):
                status, output, argv = self.run_step(self.pins, CODE=code)
                self.assertEqual(status, 0, output)
                self.assertEqual(argv, [*CAP, '-m', 'pytest', *selection, '-p', 'no:cacheprovider'])

    def test_a_selection_that_cannot_be_computed_fails(self) -> None:
        for step, env in ((self.tests, {'COVERAGE': ''}), (self.pins, {'CODE': 'true'})):
            with self.subTest(step=step['name']):
                status, output, argv = self.run_step(step, 'exit 1', **env)
                self.assertEqual((status, argv), (1, None), output)
                self.assertIn('::error title=Could not compute the project pins::', output)

    def test_no_pins_is_refused_rather_than_running_the_whole_suite(self) -> None:
        status, output, argv = self.run_step(self.pins, 'echo; exit 0', CODE='true')
        self.assertEqual((status, argv), (1, None), output)
        self.assertIn('::error title=No project pins::', output)


if __name__ == '__main__':
    unittest.main()
