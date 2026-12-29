"""#395: Unit Tests imports the installed wheel and sdist from outside the tree.

* :class:`TestTheScript`: :file:`util/installed_package.py`, run from beside a source
  tree, passes a venv holding a copy of it, and fails, naming what is missing, one
  without ``py.typed``, without a module the package's ``__init__`` imports, without
  one no ``__init__`` imports, or without a subpackage's ``__init__.py``, and one
  whose module imports from a file outside it. It fails a venv holding no package,
  which a probe reading the working directory or the tree would pass, and an install
  of the source tree itself, as an editable one is, and passes a good install with
  ``PYTHONPATH`` naming the tree, which ``-I`` keeps out. Given several interpreters,
  it fails when any one does, whichever comes first.
* :class:`TestTheProbe`: :func:`probe` refuses a stand-in interpreter that outlives
  its timeout, ends on a line that is not JSON, prints JSON that is not an object, or
  exits non-zero after a report, and :func:`problems` reports a package that imported
  as a namespace package as one that did not import.
* :class:`TestTheJob`: ``installed-package`` runs once, on ``latest``, on every path
  but ``gate-only``, builds as Create Release's ``pypi`` job builds, installs the
  sdist and the wheel into a venv each, runs the script on both, and
  ``required-checks`` needs it.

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
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._util_floors import skip_unless_util_latest
from tests.project.test_codeql_report import write_launcher
from tests.project.test_python_versions import live_outputs, resolve, setups

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any

SCRIPT = _workflows.ROOT / 'util' / 'installed_package.py'
WORKFLOW = 'unit-tests.yml'
JOB = 'installed-package'
#: The steps after setup-python, in order.
STEPS = ('Build the sdist and the wheel', 'Install each into a venv of its own',
         'Import each install from outside the checkout')
#: The source tree each test copies into a venv: the package's ``__init__`` imports
#: ``formats`` and ``formats.xml``, as :mod:`dictdumper` does, and no ``__init__``
#: imports ``orphan``.
TREE = {
    '__init__.py': 'from dictdumper.formats import XML\n',
    'py.typed': '',
    'formats/__init__.py': 'from dictdumper.formats.xml import XML\n',
    'formats/xml.py': 'XML = None\n',
    'orphan.py': '',
}


def load_script() -> ModuleType:
    """:file:`util/installed_package.py`, which is a script and not a package."""
    spec = importlib.util.spec_from_file_location('installed_package', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


skip_unless_util_latest('util/installed_package.py')
installed_package = load_script()


def job() -> dict[str, Any]:
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.job(WORKFLOW, JOB)


class TestTheScript(unittest.TestCase):
    """The script, run from beside the source tree, on venvs holding copies of it."""

    def setUp(self) -> None:
        self.root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-395-'))).resolve()
        self.source = self.root / 'src' / 'dictdumper'
        for name, text in TREE.items():
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            (self.source / name).write_text(text, encoding='utf-8')

    def venv(self, name: str, *, install: bool = True) -> tuple[str, pathlib.Path]:
        """A venv's interpreter, and its copy of the source tree, there only where ``install``."""
        home = self.root / name
        subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(home)],  # nosec: B603
                       capture_output=True, check=True, timeout=120)
        python = str(home / 'Scripts' / 'python.exe' if os.name == 'nt' else home / 'bin' / 'python')
        site = subprocess.run([python, '-I', '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'],  # nosec
                              capture_output=True, text=True, check=True, timeout=60).stdout.strip()
        package = pathlib.Path(site).resolve() / 'dictdumper'
        if install:
            shutil.copytree(self.source, package)
        return python, package

    def run_script(self, *pythons: str, source: pathlib.Path | None = None,
                   **env: str) -> tuple[int, str]:
        """The script's exit status and output, run from the source tree's parent with ``env`` added."""
        command = [sys.executable, '-B', str(SCRIPT), '--source', str(source or self.source), *pythons]
        done = subprocess.run(command, cwd=self.source.parent, env={**os.environ, **env},  # nosec: B603
                              capture_output=True, text=True, check=False, timeout=300)
        return done.returncode, done.stdout + done.stderr

    def assertFails(self, python: str, title: str, message: str) -> None:
        status, output = self.run_script(python)
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error title={title}::{python}: {message}', output)

    def test_the_modules_are_every_python_file_of_the_tree(self) -> None:
        self.assertEqual(installed_package.modules(self.source), {
            'dictdumper': pathlib.Path('__init__.py'),
            'dictdumper.formats': pathlib.Path('formats', '__init__.py'),
            'dictdumper.formats.xml': pathlib.Path('formats', 'xml.py'),
            'dictdumper.orphan': pathlib.Path('orphan.py'),
        })

    def test_the_default_source_is_this_repositorys_package(self) -> None:
        self.assertEqual(installed_package.SOURCE, _workflows.ROOT / 'dictdumper')

    def test_a_complete_install_passes(self) -> None:
        python, package = self.venv('complete')
        status, output = self.run_script(python)
        self.assertEqual(status, 0, output)
        self.assertEqual(output, f'{python}: dictdumper from {package}, its 4 modules and py.typed\n')

    def test_an_install_without_py_typed_fails(self) -> None:
        python, package = self.venv('untyped')
        (package / 'py.typed').unlink()
        self.assertFails(python, 'The installed package has no py.typed',
                         f"importlib.resources.files('dictdumper') finds no py.typed in {package}")

    def test_an_install_without_a_module_the_package_imports_fails(self) -> None:
        python, package = self.venv('no-xml')
        (package / 'formats' / 'xml.py').unlink()
        self.assertFails(python, 'dictdumper did not import',
                         "ModuleNotFoundError: No module named 'dictdumper.formats.xml'")

    def test_an_install_without_a_module_no_init_imports_fails(self) -> None:
        python, package = self.venv('no-orphan')
        (package / 'orphan.py').unlink()
        self.assertFails(python, 'An installed module did not import',
                         "dictdumper.orphan: ModuleNotFoundError: No module named 'dictdumper.orphan'")

    def test_an_install_without_a_subpackages_init_fails(self) -> None:
        """With the package importing nothing, ``formats/`` imports as a namespace package, which has no file."""
        python, package = self.venv('namespace')
        (package / '__init__.py').write_text('', encoding='utf-8')
        (package / 'formats' / '__init__.py').unlink()
        self.assertFails(python, 'An installed module imported from elsewhere',
                         f'dictdumper.formats imported from None, not {package / "formats" / "__init__.py"}')

    def test_an_install_whose_module_imports_from_elsewhere_fails(self) -> None:
        """The package's ``__path__`` reaches past its directory, to an ``orphan`` it does not hold."""
        python, package = self.venv('elsewhere')
        other = self.root / 'other'
        other.mkdir()
        (package / 'orphan.py').rename(other / 'orphan.py')
        (package / '__init__.py').write_text(f'__path__.append({str(other)!r})\n' + TREE['__init__.py'],
                                             encoding='utf-8')
        self.assertFails(python, 'An installed module imported from elsewhere',
                         f'dictdumper.orphan imported from {other / "orphan.py"}, not {package / "orphan.py"}')

    def test_pythonpath_naming_the_tree_is_ignored(self) -> None:
        """``-I`` keeps ``PYTHONPATH`` out of the probe, which would otherwise import the tree."""
        python, package = self.venv('complete')
        status, output = self.run_script(python, PYTHONPATH=str(self.source.parent))
        self.assertEqual(status, 0, output)
        self.assertEqual(output, f'{python}: dictdumper from {package}, its 4 modules and py.typed\n')

    def test_a_venv_without_the_package_fails_beside_the_tree(self) -> None:
        python, _ = self.venv('empty', install=False)
        self.assertFails(python, 'dictdumper did not import', "ModuleNotFoundError: No module named 'dictdumper'")

    def test_an_install_of_the_source_tree_fails(self) -> None:
        python, package = self.venv('editable', install=False)
        (package.parent / 'tree.pth').write_text(f'{self.source.parent}\n', encoding='utf-8')
        self.assertFails(python, 'dictdumper imported from the source tree',
                         f'{self.source} is the source tree, not an install')

    def test_each_interpreter_is_reported(self) -> None:
        good, package = self.venv('good')
        bad, _ = self.venv('bad', install=False)
        status, output = self.run_script(good, bad)
        self.assertEqual(status, 1, output)
        self.assertIn(f'{good}: dictdumper from {package}, its 4 modules and py.typed\n', output)
        self.assertIn(f'::error title=dictdumper did not import::{bad}: ', output)

    def test_a_failure_before_a_pass_still_fails(self) -> None:
        """The last interpreter does not decide: the job's order, wheel then sdist, would pass a broken wheel."""
        bad, _ = self.venv('bad', install=False)
        good, package = self.venv('good')
        status, output = self.run_script(bad, good)
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error title=dictdumper did not import::{bad}: ', output)
        self.assertIn(f'{good}: dictdumper from {package}, its 4 modules and py.typed\n', output)

    def test_an_interpreter_that_does_not_run_fails(self) -> None:
        missing = str(self.root / 'missing' / 'python')
        status, output = self.run_script(missing)
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error title=The probe did not run::{missing}: the probe did not run: ', output)

    def test_a_source_without_the_package_fails(self) -> None:
        python, _ = self.venv('complete')
        status, output = self.run_script(python, source=self.root)
        self.assertEqual(status, 1, output)
        self.assertIn(f'::error title=No dictdumper source tree::{self.root} holds no __init__.py', output)


@unittest.skipIf(os.name == 'nt', 'needs a POSIX shell')
class TestTheProbe(unittest.TestCase):
    """:func:`probe` on stand-in interpreters that run no probe, and :func:`problems` on a report no venv gives."""

    #: A report :func:`probe` would take, as the stand-ins print it.
    REPORT = "print('{\"modules\": {}, \"typed\": true}')\n"

    def setUp(self) -> None:
        self.root = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-395-')))

    def assertRefused(self, source: str, reason: str, **options: Any) -> None:
        """:func:`probe` raises :exc:`ProbeError`, naming ``reason``, on an interpreter running ``source``."""
        write_launcher(self.root, 'python', source)
        with self.assertRaises(installed_package.ProbeError) as caught:
            installed_package.probe(str(self.root / 'python'), ['dictdumper'], **options)
        self.assertIn(reason, str(caught.exception))

    def test_an_interpreter_outliving_its_timeout_is_refused(self) -> None:
        self.assertRefused('import time\ntime.sleep(60)\n', 'timed out after 0.2 seconds', timeout=0.2)

    def test_a_last_line_that_is_not_json_is_refused(self) -> None:
        self.assertRefused(self.REPORT + "print('not JSON')\n", 'the probe exited 0 with no report: ')

    def test_json_that_is_not_an_object_is_refused(self) -> None:
        self.assertRefused("print('[]')\n", 'the probe exited 0 with no report: []')

    def test_an_interpreter_that_prints_nothing_is_refused(self) -> None:
        self.assertRefused('pass\n', 'the probe exited 0 with no report')

    def test_a_report_from_a_run_that_failed_is_refused(self) -> None:
        self.assertRefused(self.REPORT + 'raise SystemExit(1)\n', 'the probe exited 1 with no report: ')

    def test_a_module_the_report_leaves_out_did_not_import(self) -> None:
        source, installed = self.root / 'source', (self.root / 'site' / 'dictdumper').resolve()
        for tree in (source, installed):
            tree.mkdir(parents=True)
            (tree / '__init__.py').write_text('', encoding='utf-8')
        (source / 'json.py').write_text('', encoding='utf-8')
        report = {'modules': {'dictdumper': {'file': str(installed / '__init__.py')}}, 'typed': True}
        self.assertEqual(installed_package.problems(source, report), (installed, [
            ('An installed module did not import', 'dictdumper.json: the probe did not import it')]))

    def test_a_namespace_package_did_not_import(self) -> None:
        title, message = 'dictdumper did not import', 'it imported as a namespace package, with no __init__.py'
        self.assertEqual(installed_package.problems(self.root, {'modules': {'dictdumper': {'file': None}}}),
                         (None, [(title, message)]))


class TestTheJob(unittest.TestCase):
    """Where ``installed-package`` runs, what it runs, and what it gates."""

    def setUp(self) -> None:
        self.job = job()
        self.steps = {entry.get('name'): entry for entry in self.job['steps']}

    def test_it_runs_on_every_path_but_gate_only_and_gates(self) -> None:
        self.assertEqual(self.job['if'], '${{ inputs.gate-only != true }}')
        self.assertNotIn('needs', self.job)
        self.assertIn(JOB, _workflows.job(WORKFLOW, 'required-checks')['needs'])

    def test_it_runs_once_on_latest(self) -> None:
        self.assertNotIn('strategy', self.job)
        (step,) = setups(self.job)
        self.assertEqual(resolve(WORKFLOW, JOB, step['with']['python-version']), live_outputs()['latest'])
        entries = self.job['steps']
        self.assertEqual(tuple(entry.get('name') for entry in entries[entries.index(step) + 1:]), STEPS)

    def test_it_builds_as_create_release_does(self) -> None:
        """``python -m build`` with no ``--sdist`` or ``--wheel`` builds the wheel from the sdist."""
        release = _workflows.job('create-release.yml', 'pypi')
        (build,) = [entry['run'] for entry in release['steps'] if entry.get('name') == 'Build Package']
        self.assertEqual(shlex.split(build.splitlines()[0]), ['python', '-m', 'build'])
        lines = self.steps[STEPS[0]]['run'].splitlines()
        self.assertEqual([shlex.split(line) for line in lines], [
            ['python', '-m', 'pip', 'install', 'build'],
            ['python', '-m', 'build', '--outdir', '$RUNNER_TEMP/dist'],
        ])

    def test_it_installs_each_into_its_own_venv_and_imports_both(self) -> None:
        lines = self.steps[STEPS[1]]['run'].splitlines()
        self.assertEqual([shlex.split(line) for line in lines], [
            ['python', '-m', 'venv', '$RUNNER_TEMP/wheel'],
            ['$RUNNER_TEMP/wheel/bin/python', '-m', 'pip', 'install', '$RUNNER_TEMP/dist/*.whl'],
            ['python', '-m', 'venv', '$RUNNER_TEMP/sdist'],
            ['$RUNNER_TEMP/sdist/bin/python', '-m', 'pip', 'install', '$RUNNER_TEMP/dist/*.tar.gz'],
        ])
        self.assertEqual(shlex.split(self.steps[STEPS[2]]['run']), [
            'python', 'util/installed_package.py', '$RUNNER_TEMP/wheel/bin/python', '$RUNNER_TEMP/sdist/bin/python'])


if __name__ == '__main__':
    unittest.main()
