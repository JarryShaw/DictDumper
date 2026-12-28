# -*- coding: utf-8 -*-
"""#129: 1.0.0 requires Python 3.11, and claims the supported tier only.

1.0.0 supports CPython 3.11-3.15 and PyPy 3.12 (#126). Pinned here:

* ``requires-python`` is floored at 3.11, and at nothing else;
* the version classifiers name the supported tier, with ``3 :: Only`` and both
  implementations;
* no requirement carries a ``python_version`` marker that reads the same on every
  version from the floor up;
* the conda recipe's ``python`` run requirement names the same floor;
* the workflows test and build the supported tier and PyPy 3.12, and nothing else,
  as :file:`.github/python-versions.toml` lists them (#149);
* the license is an SPDX expression with no license classifier, and setuptools is
  floored at the first release on PyPI that reads one, in the conda recipe too;
* :file:`vermin.ini` targets the ``requires-python`` floor with a ``-``, and no
  Makefile recipe running vermin overrides it (#433).

#586 gives :file:`util/` two floors, by the Python each script runs on, after
PyPCAPKit's #4280:

* :data:`~tests._util_floors.UTIL_FLOOR_SCRIPTS`, the scripts a matrix leg's own
  Python, a runner image's ``python3`` or conda's base ``python`` runs, as
  :func:`floor_set` derives them from the workflows, and the scripts they import, parse
  at :data:`~tests._util_floors.UTIL_FLOOR` and import only each other and the
  standard library;
* every other :file:`util/` script runs only on setup-python's ``latest`` or by hand,
  and parses at :data:`~tests._util_floors.UTIL_LATEST`; a test loading or running one
  calls :func:`~tests._util_floors.skip_unless_util_latest`, which skips it on an older
  Python.

"""

from __future__ import annotations

import ast
import configparser
import pathlib
import re
import sys
import tomllib
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows
from tests._util_floors import (UTIL_FLOOR, UTIL_FLOOR_SCRIPTS, UTIL_LATEST, VERSIONS, read_latest,
                                skip_unless_util_latest)
from tests.project.test_python_versions import legs, live_outputs, matrix, python_versions, resolve

if TYPE_CHECKING:
    from typing import Any, Iterator

ROOT = pathlib.Path(__file__).resolve().parents[2]

#: The floor #129 set.
FLOOR = (3, 11)

#: The supported CPython tier (#126).
SUPPORTED = ('3.11', '3.12', '3.13', '3.14', '3.15')

#: The supported PyPy, as setup-python names it.
PYPY = ('pypy3.12',)

#: A ``python_version`` comparison in a requirement's marker.
MARKER = re.compile(r'''python_version\s*(<=|>=|==|!=|<|>)\s*['"](\d+)\.(\d+)['"]''')

#: A ``Programming Language :: Python :: 3.N`` classifier.
VERSION_CLASSIFIER = re.compile(r'^Programming Language :: Python :: (\d+\.\d+)$')

#: The first setuptools on PyPI that reads an SPDX ``license`` string (PEP 639).
FIRST_WITH_PEP_639 = (77, 0, 1)

#: The first setuptools past every advisory the GitHub Advisory Database lists for it
#: (GHSA-xmj3-9gf7-h52w's fix, #557): the build floor both files hold.
FIRST_PAST_ADVISORIES = (84, 1, 0)

#: A ``setuptools>=X.Y.Z`` requirement, as either file spells it.
SETUPTOOLS_FLOOR = re.compile(r'^\s*(?:-\s*)?setuptools\s*>=\s*(\d+)\.(\d+)\.(\d+)\s*$')

#: vermin's configuration, which the source distribution leaves out.
VERMIN_INI = ROOT / 'vermin.ini'

#: The Makefile, whose recipes run vermin from the root, where it finds :data:`VERMIN_INI`.
MAKEFILE = ROOT / 'Makefile'

#: A vermin option that adds to or clears :data:`VERMIN_INI`'s targets, or stops vermin
#: reading it.
VERMIN_OVERRIDE = re.compile(r'(?<!\S)(?:-t=\S*|--target=\S*|--no-target|--no-config-file|--config-file|-c)(?!\S)')

#: The modules outside the standard library a floor script may import, each with the reason.
FLOOR_THIRD_PARTY = {
    'util/update_python_versions.py': dict.fromkeys(
        ('requests', 'yaml'), "imported lazily by `update`, which detect runs on setup-python's latest"),
}

#: The Pythons :func:`script_runs` names that hold a script to :data:`~tests._util_floors.UTIL_FLOOR`.
FLOOR_PYTHONS = frozenset({'leg', 'image', 'conda'})

#: A setup-python ``python-version`` naming the leg's version, or the script's ``latest`` output.
LEG_VERSION = re.compile(r'\$\{\{\s*matrix\.python-version\s*\}\}')
LATEST_VERSION = re.compile(r'\$\{\{\s*(?:needs|steps)\.[\w-]+\.outputs\.latest\s*\}\}')

#: A :file:`util/` script a ``run:`` runs: ``python`` or ``python3``, bare or as the image's
#: ``/usr/bin/python3``, its options, then the script by any path ending in its name, as
#: project-status.yml runs the copy it fetches, or as ``-m util.<name>``. A compile, as
#: ``python -m compileall``, runs none.
RUN = re.compile(r'''(?<![\w./${}-])(?P<image>/usr/bin/)?python3?\s+(?:-[WX]\s+\S+\s+|-(?!m\s)\S+\s+)*'''
                 r'''(?:-m\s+util\.(?P<module>\w+)\b|["']?[^\s"']*?(?<![\w.-])(?P<name>\w+)\.py\b)''')

#: A login shell, which activates conda's base environment after setup-miniconda.
LOGIN_SHELL = re.compile(r'^bash\s+-\w*l')

#: A script's file name in a string, as a test names a script it loads or runs.
SCRIPT_NAME = re.compile(r'(?<![\w.-])(?P<stem>\w+)\.py\b')

#: The test modules naming a script off :data:`UTIL_FLOOR_SCRIPTS` that neither load nor
#: run one, each with what they read.
READS_ONLY = {
    'tests/project/test_check_suite_report.py': "a step's command line",
    'tests/project/test_conda_dry_run.py': "the workflow's sparse checkout",
    'tests/project/test_file_size_caps.py': "a step's command line",
    'tests/project/test_project_pins.py': "a scratch module's text",
}


def requires_python_floor(requires_python: str) -> str:
    """The ``X.Y`` of the one ``>=`` clause of ``requires_python``."""
    floors = [clause.strip()[2:].strip() for clause in requires_python.split(',') if clause.strip().startswith('>=')]
    if len(floors) != 1 or not re.fullmatch(r'\d+\.\d+', floors[0]):
        raise AssertionError(f'requires-python {requires_python!r} has no one ">=X.Y" clause')
    return floors[0]


def util_imports(tree: ast.Module) -> set[str]:
    """Each absolute import of ``tree``, as its top-level module, or as ``util/<name>.py`` for a script.

    A script imports another as ``_actions`` or as ``util._actions``, the latter also
    spelt ``from util import _actions``.

    """
    found = set()  # type: set[str]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [f'{node.module}.{alias.name}' for alias in node.names] if node.module == 'util' else [node.module]
        else:
            continue
        for name in names:
            parts = name.split('.')
            script = parts[1] if parts[0] == 'util' and len(parts) > 1 else parts[0]
            found.add(f'util/{script}.py' if (ROOT / 'util' / f'{script}.py').is_file() else parts[0])
    return found


def script_runs(documents: dict[str, Any]) -> Iterator[tuple[str, str, frozenset[str]]]:
    """Each :file:`util/` script a step of ``documents``, parsed workflows by file name, runs: where, the script,
    and each Python it may run on.

    A job starts on the runner image's ``python3``, ``image``. A setup-python moves it to
    ``leg``, the leg's version, to ``latest``, or to ``setup-python <version>`` for any
    other, and one with an ``if:`` may not run, so the Python before it stays possible.
    After setup-miniconda, a login shell's ``python`` is conda's base, ``conda``. A
    comment line runs nothing.

    """
    for name, document in sorted(documents.items()):
        shell = ((document.get('defaults') or {}).get('run') or {}).get('shell')
        for job_id, job in (document.get('jobs') or {}).items():
            job_shell = ((job.get('defaults') or {}).get('run') or {}).get('shell', shell)
            pythons, conda = frozenset({'container' if 'container' in job else 'image'}), False
            for step in job.get('steps') or []:
                uses = str(step.get('uses', ''))
                if uses.startswith('actions/setup-python@'):
                    version = str((step.get('with') or {}).get('python-version'))
                    found = ('leg' if LEG_VERSION.fullmatch(version) else
                             'latest' if LATEST_VERSION.fullmatch(version) else f'setup-python {version}')
                    pythons = pythons | {found} if 'if' in step else frozenset({found})
                elif uses.startswith('conda-incubator/setup-miniconda@'):
                    conda = True
                run = '\n'.join(line for line in str(step.get('run') or '').splitlines()
                                if not line.lstrip().startswith('#'))
                login = conda and LOGIN_SHELL.match(str(step.get('shell', job_shell) or '')) is not None
                for match in RUN.finditer(run):
                    script = f"util/{match['module'] or match['name']}.py"
                    if (ROOT / script).is_file():
                        where = f"{name} {job_id}: {step.get('name') or uses or 'a step'}"
                        yield where, script, (frozenset({'image'}) if match['image'] else
                                              frozenset({'conda'}) if login else pythons)


def floor_set(documents: dict[str, Any]) -> set[str]:
    """The scripts :func:`script_runs` finds on a :data:`FLOOR_PYTHONS` Python, and each script they import."""
    found = {script for _, script, pythons in script_runs(documents) if pythons & FLOOR_PYTHONS}
    todo = sorted(found)
    while todo:
        path = ROOT / todo.pop()
        for name in util_imports(ast.parse(path.read_text(encoding='utf-8'), filename=str(path))):
            if name.startswith('util/') and name not in found:
                found.add(name)
                todo.append(name)
    return found


def workflows() -> dict[str, Any]:
    """Every workflow under :data:`tests._workflows.WORKFLOWS`, parsed, by file name."""
    return {path.name: _workflows.load(path.name) for path in sorted(_workflows.WORKFLOWS.glob('*.yml'))}


def vermin_targets(text: str) -> list[str]:
    """The targets of vermin configuration ``text``, read as vermin reads them: each line of ``[vermin] targets``."""
    parser = configparser.ConfigParser(allow_no_value=True)
    parser.read_string(text)
    value = parser.get('vermin', 'targets', fallback=None) or ''
    return [line.strip() for line in value.strip().splitlines() if line.strip()]


def constant_from_floor(operator: str, version: tuple[int, int]) -> bool:
    """Whether ``python_version <operator> version`` reads the same on every version from :data:`FLOOR`."""
    if operator in ('<', '>='):
        return version <= FLOOR
    return version < FLOOR


class RequiresPythonFloorTests(unittest.TestCase):
    """``requires-python``, the classifiers and the requirements agree on 3.11."""

    def setUp(self) -> None:
        self.pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        self.project = self.pyproject['project']

    def requirements(self) -> list[tuple[str, str]]:
        """Every requirement string, with where it is declared."""
        found = [('build-system.requires', text) for text in self.pyproject['build-system']['requires']]
        found += [('project.dependencies', text) for text in self.project['dependencies']]
        for extra, texts in self.project['optional-dependencies'].items():
            found += [(f'project.optional-dependencies.{extra}', text) for text in texts]
        return found

    def test_requires_python_is_floored_at_3_11(self) -> None:
        clauses = [clause.strip() for clause in self.project['requires-python'].split(',')]
        floors = [clause for clause in clauses if clause.startswith('>')]
        self.assertEqual(floors, ['>=3.11'])

    def test_version_classifiers_are_the_supported_tier(self) -> None:
        versions = tuple(match.group(1) for match in map(VERSION_CLASSIFIER.match, self.project['classifiers'])
                         if match)
        self.assertEqual(versions, SUPPORTED)

    def test_classifiers_claim_python_3_only_on_both_implementations(self) -> None:
        classifiers = set(self.project['classifiers'])
        self.assertIn('Programming Language :: Python :: 3 :: Only', classifiers)
        self.assertEqual({text for text in classifiers if ':: Implementation ::' in text}, {
            'Programming Language :: Python :: Implementation :: CPython',
            'Programming Language :: Python :: Implementation :: PyPy',
        })

    def test_no_marker_is_constant_from_the_floor(self) -> None:
        constant = [f'{where}: {text}' for where, text in self.requirements()
                    for operator, major, minor in MARKER.findall(text)
                    if constant_from_floor(operator, (int(major), int(minor)))]
        self.assertEqual(constant, [])

    def test_a_marker_constant_from_the_floor_is_caught(self) -> None:
        """The fault case: a ``python_version`` marker below the floor, or ``<`` or ``>=`` the floor itself, reads
        the same on every version from it; one at the floor otherwise, or above it, does not."""
        below, floor, above = (f'{major}.{minor}' for major, minor in ((FLOOR[0], FLOOR[1] - 1), FLOOR,
                                                                       (FLOOR[0], FLOOR[1] + 1)))
        cases = (
            (f"tomli; python_version < '{floor}'", True), (f"tomli; python_version >= '{floor}'", True),
            (f"tomli; python_version <= '{below}'", True), (f"tomli; python_version > '{below}'", True),
            (f"tomli; python_version == '{below}'", True), (f"tomli; python_version != '{below}'", True),
            (f"tomli; python_version < '{above}'", False), (f"tomli; python_version>='{above}'", False),
            (f"tomli; python_version <= '{floor}'", False), (f'tomli; python_version > "{floor}"', False),
            (f"tomli; python_version == '{floor}'", False), (f"tomli; python_version != '{floor}'", False),
        )
        for text, constant in cases:
            with self.subTest(text=text):
                found = [constant_from_floor(op, (int(major), int(minor))) for op, major, minor in MARKER.findall(text)]
                self.assertEqual(found, [constant])

    def test_conda_recipe_runs_on_the_floor(self) -> None:
        recipe = ROOT / 'conda' / 'dictdumper' / 'meta.yaml'
        if not recipe.is_file():
            self.skipTest('conda/ is not shipped in the source distribution')

        # The recipe is Jinja-templated, so it is read as lines rather than as YAML.
        run = re.search(r'(?ms)^  run:\n((?:    - .*\n)+)', recipe.read_text(encoding='utf-8'))
        self.assertIsNotNone(run, f'no run requirements in {recipe}')
        assert run is not None
        pythons = [line.strip()[2:] for line in run.group(1).splitlines() if re.match(r'\s*- python\b', line)]
        self.assertEqual(pythons, ['python >=3.11'])


class VerminTargetTests(unittest.TestCase):
    """vermin checks the code against the ``requires-python`` floor (#433)."""

    def setUp(self) -> None:
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        self.floor = requires_python_floor(project['requires-python'])

    def test_vermin_targets_the_floor(self) -> None:
        """``X.Y-``: nothing needs a newer Python. A bare ``X.Y`` fails unless some code needs exactly that."""
        if not VERMIN_INI.is_file():
            self.skipTest('vermin.ini is not shipped in the source distribution')
        self.assertEqual(vermin_targets(VERMIN_INI.read_text(encoding='utf-8')), [f'{self.floor}-'])

    def test_no_makefile_recipe_overrides_the_target(self) -> None:
        if not MAKEFILE.is_file():
            self.skipTest('Makefile is not shipped in the source distribution')
        text = MAKEFILE.read_text(encoding='utf-8')
        flags = ' '.join(re.findall(r'(?m)^VERMIN_FLAGS\s*[:?+]?=\s*(.*)$', text))
        lines = [line.replace('$(VERMIN_FLAGS)', flags)
                 for line in text.splitlines() if re.match(r'\t\$\(RUN\) vermin\b', line)]
        self.assertTrue(lines, 'no Makefile recipe runs vermin')
        self.assertEqual([line for line in lines if VERMIN_OVERRIDE.search(line)], [])

    def test_the_floor_and_the_target_read_back_in_each_spelling(self) -> None:
        self.assertEqual(requires_python_floor('>=3.11, <4'), '3.11')
        for text in ('[vermin]\ntargets = 3.11-\n', '[vermin]\ntargets=3.11-\n', '[vermin]\ntargets: 3.11-\n'):
            with self.subTest(text=text):
                self.assertEqual(vermin_targets(text), ['3.11-'])
        self.assertIsNone(VERMIN_OVERRIDE.search('--eval-annotations -vv --no-tips dictdumper'))

    def test_a_target_off_the_floor_is_caught(self) -> None:
        """The fault case: none of these reads as the floor with a ``-``, or as no override."""
        for text in ('[vermin]\ntargets = 3.11\n', '[vermin]\ntargets = 3.10-\n', '[vermin]\n#targets = 3.11-\n',
                     '[vermin]\ntargets =\n  3.11-\n  3.12-\n', '[other]\ntargets = 3.11-\n'):
            with self.subTest(text=text):
                self.assertNotEqual(vermin_targets(text), ['3.11-'])
        with self.assertRaises(configparser.Error):
            vermin_targets('[vermin]\ntargets = 3.11-\ntargets = 3.12-\n')
        for requires in ('>3.11', '~=3.11', '>=3', '>=3.11, >=3.12', '<4'):
            with self.subTest(requires=requires):
                with self.assertRaises(AssertionError):
                    requires_python_floor(requires)
        for flags in ('-t=3.12-', '--target=3.12-', '--no-target', '--no-config-file', '--config-file x', '-c x'):
            with self.subTest(flags=flags):
                self.assertIsNotNone(VERMIN_OVERRIDE.search(f'--eval-annotations {flags} dictdumper'))


class LicenseMetadataTests(unittest.TestCase):
    """The PEP 639 license fields, and the setuptools that reads them."""

    def setUp(self) -> None:
        self.pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))

    def test_the_license_is_an_spdx_expression_without_a_classifier(self) -> None:
        project = self.pyproject['project']
        self.assertEqual(project['license'], 'BSD-3-Clause')
        self.assertEqual(project['license-files'], ['LICENSE'])
        self.assertEqual([text for text in project['classifiers'] if text.startswith('License ::')], [])

    def test_setuptools_is_floored_past_its_advisories(self) -> None:
        self.assertGreaterEqual(FIRST_PAST_ADVISORIES, FIRST_WITH_PEP_639, 'the floor should still read PEP 639')
        requires = [text for text in self.pyproject['build-system']['requires'] if text.startswith('setuptools')]
        floors = [tuple(map(int, match.groups())) for match in map(SETUPTOOLS_FLOOR.match, requires) if match]
        self.assertEqual(len(floors), len(requires), 'every setuptools requirement should be a plain ">=" floor')
        self.assertEqual(floors, [FIRST_PAST_ADVISORIES])

        recipe = ROOT / 'conda' / 'dictdumper' / 'meta.yaml'
        if not recipe.is_file():
            self.skipTest('conda/ is not shipped in the source distribution')
        pins = {tuple(map(int, match.groups()))
                for match in map(SETUPTOOLS_FLOOR.match, recipe.read_text(encoding='utf-8').splitlines()) if match}
        self.assertEqual(pins, {FIRST_PAST_ADVISORIES})


class WorkflowMatrixTests(unittest.TestCase):
    """The workflows test and build the tier the classifiers claim, read from the version file."""

    def setUp(self) -> None:
        if not (ROOT / '.github').is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')

    def assertMatrix(self, workflow: str, job: str, expected: tuple[str, ...]) -> None:
        """``job``'s ``python-version`` axis, as a push expands it, is ``expected``, its ``include`` entries' too."""
        spec = matrix(workflow, job)
        self.assertEqual(tuple(spec['python-version']), expected, f'{workflow}: {job}')
        included = [entry['python-version'] for entry in spec.get('include', []) if 'python-version' in entry]
        self.assertEqual([version for version in included if version not in expected], [],
                         f'{workflow}: {job} includes a version off the matrix')

    def test_the_version_file_lists_the_supported_tier_and_pypy(self) -> None:
        data = python_versions.load()
        self.assertEqual(tuple(python_versions.tier(data, 'cpython')), SUPPORTED)
        self.assertEqual(tuple(python_versions.tier(data, 'pypy')), PYPY)

    def test_unit_tests_run_the_supported_tier_and_pypy(self) -> None:
        self.assertMatrix('unit-tests.yml', 'test', SUPPORTED + PYPY)
        self.assertEqual(tuple(leg['python-version'] for leg in legs(matrix('unit-tests.yml', 'test'))),
                         SUPPORTED + PYPY)

    def test_compatibility_checks_the_supported_tier(self) -> None:
        self.assertMatrix('python-compatibility.yml', 'compatibility', SUPPORTED)

    def test_wheels_are_built_for_the_supported_tier_and_pypy(self) -> None:
        self.assertMatrix('create-release.yml', 'pypi', SUPPORTED + PYPY)

    def test_the_conda_package_installs_on_the_supported_tier(self) -> None:
        """#384: the one noarch package, installed on each version of the tier."""
        self.assertMatrix('create-release.yml', 'conda-test', SUPPORTED)


class UtilFloorTests(unittest.TestCase):
    """#586: each :file:`util/` script parses at the floor of the Python it runs on.

    ``feature_version`` is best-effort on a newer interpreter, so ``Compile the util
    scripts`` on each Compat leg is the authoritative check of :data:`UTIL_FLOOR_SCRIPTS`,
    as :file:`tests/project/test_compat_util_floor.py` pins.

    """

    def test_util_latest_is_the_version_files_latest(self) -> None:
        if not VERSIONS.is_file():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.assertEqual(f'{UTIL_LATEST[0]}.{UTIL_LATEST[1]}', live_outputs()['latest'])
        self.assertEqual(read_latest(VERSIONS.with_name('missing.toml')), UTIL_LATEST, 'the sdist reads the same')
        self.assertLess(UTIL_FLOOR, UTIL_LATEST)

    def test_util_floor_is_the_oldest_supported_cpython(self) -> None:
        self.assertEqual(f'{UTIL_FLOOR[0]}.{UTIL_FLOOR[1]}', SUPPORTED[0])

    def test_the_floor_scripts_parse_at_the_util_floor(self) -> None:
        for name in sorted(UTIL_FLOOR_SCRIPTS):
            with self.subTest(script=name):
                path = ROOT / name
                ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=UTIL_FLOOR)

    def test_every_other_script_parses_at_util_latest(self) -> None:
        others = sorted({f'util/{path.name}' for path in (ROOT / 'util').glob('*.py')} - set(UTIL_FLOOR_SCRIPTS))
        self.assertTrue(others)
        skip_unless_util_latest(*others)
        for name in others:
            with self.subTest(script=name):
                path = ROOT / name
                ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=UTIL_LATEST)

    def test_the_floor_scripts_import_only_floor_scripts_and_the_standard_library(self) -> None:
        """Exact on the floor's own leg, whose :data:`sys.stdlib_module_names` is the floor's."""
        for name in sorted(UTIL_FLOOR_SCRIPTS):
            with self.subTest(script=name):
                path = ROOT / name
                self.assertTrue(path.is_file(), f'{name} is no util/ script')
                imported = util_imports(ast.parse(path.read_text(encoding='utf-8'), filename=str(path)))
                allowed = set(UTIL_FLOOR_SCRIPTS) | set(sys.stdlib_module_names) | set(FLOOR_THIRD_PARTY.get(name, ()))
                self.assertEqual(sorted(imported - allowed), [])

    def test_each_test_naming_another_script_skips_below_util_latest(self) -> None:
        """A module under :file:`tests` naming a script off the floor set, other than in a docstring, calls
        :func:`~tests._util_floors.skip_unless_util_latest`, or is one of :data:`READS_ONLY`."""
        others = {path.stem for path in (ROOT / 'util').glob('*.py')} - {
            pathlib.PurePosixPath(name).stem for name in UTIL_FLOOR_SCRIPTS}
        unguarded, readers = [], set()
        for path in sorted((ROOT / 'tests').rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                          if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                          and node.body and isinstance(node.body[0], ast.Expr)
                          and isinstance(node.body[0].value, ast.Constant)}
            named = {match['stem'] for node in ast.walk(tree)
                     if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
                     for match in SCRIPT_NAME.finditer(node.value)} & others
            guarded = any(isinstance(node, ast.Call) and skip_unless_util_latest.__name__ in (
                getattr(node.func, 'id', None), getattr(node.func, 'attr', None)) for node in ast.walk(tree))
            relative = path.relative_to(ROOT).as_posix()
            if named and relative in READS_ONLY:
                readers.add(relative)
                self.assertFalse(guarded, f'{relative} skips, so it is no reader only')
            elif named and not guarded:
                unguarded.append(f'{relative}: {", ".join(sorted(named))}')
        self.assertEqual(unguarded, [])
        self.assertEqual(sorted(READS_ONLY), sorted(readers), 'a reader listed names no such script')

    def test_the_guard_skips_below_util_latest_alone(self) -> None:
        newer, older = (UTIL_LATEST[0], UTIL_LATEST[1] + 1), (UTIL_LATEST[0], UTIL_LATEST[1] - 1)
        for version, skips in ((UTIL_LATEST, False), (newer, False), (older, True), (UTIL_FLOOR, True)):
            with self.subTest(version=version):
                with mock.patch.object(sys, 'version_info', (*version, 0, 'final', 0)):
                    if skips:
                        with self.assertRaises(unittest.SkipTest) as caught:
                            skip_unless_util_latest('util/bump_version.py')
                        self.assertEqual(str(caught.exception), 'util/bump_version.py may need Python '
                                                                f'{UTIL_LATEST[0]}.{UTIL_LATEST[1]} (#586)')
                    else:
                        self.assertIsNone(skip_unless_util_latest('util/bump_version.py'))
        for scripts in ((), ('util/_actions.py',), ('util/bump_version.py', 'util/milestone.py')):
            with self.subTest(scripts=scripts):
                with self.assertRaises(AssertionError):
                    skip_unless_util_latest(*scripts)


class UtilFloorSetTests(unittest.TestCase):
    """#586: :data:`UTIL_FLOOR_SCRIPTS` is what the workflows run on a leg's, an image's or conda's Python."""

    def setUp(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.documents = workflows()
        self.runs = list(script_runs(self.documents))

    def test_the_floor_set_is_what_the_workflows_run_on_such_a_python(self) -> None:
        where = {}  # type: dict[str, list[str]]
        for place, script, pythons in self.runs:
            where.setdefault(script, []).append(f'{place} on {"/".join(sorted(pythons))}')
        found = floor_set(self.documents)
        extra = {script: where.get(script, ['imported']) for script in sorted(found - set(UTIL_FLOOR_SCRIPTS))}
        self.assertEqual(extra, {}, 'runs on a floor Python, so it is held to the floor')
        self.assertEqual(sorted(set(UTIL_FLOOR_SCRIPTS) - found), [], 'runs on no floor Python, so it leaves the list')

    def test_every_python_a_script_runs_on_is_known(self) -> None:
        unknown = [f'{place}: {script} on {python}' for place, script, pythons in self.runs
                   for python in sorted(pythons - FLOOR_PYTHONS - {'latest'})]
        self.assertEqual(unknown, [])

    def test_each_latest_is_the_version_files(self) -> None:
        """Each setup-python :func:`script_runs` reads as ``latest`` resolves to the script's ``latest``."""
        latest = live_outputs()['latest']
        resolved = [(name, job_id, resolve(name, job_id, version))
                    for name, document in self.documents.items() for job_id, job in document['jobs'].items()
                    for step in job.get('steps') or []
                    for version in [str((step.get('with') or {}).get('python-version'))]
                    if str(step.get('uses', '')).startswith('actions/setup-python@')
                    and LATEST_VERSION.fullmatch(version)]
        self.assertTrue(resolved)
        for name, job_id, version in resolved:
            with self.subTest(workflow=name, job=job_id):
                self.assertEqual(version, latest)

    def test_every_other_script_runs_on_latest_alone_or_by_hand(self) -> None:
        others = {f'util/{path.name}' for path in (ROOT / 'util').glob('*.py')} - set(UTIL_FLOOR_SCRIPTS)
        elsewhere = [f'{place}: {script} on {"/".join(sorted(pythons))}' for place, script, pythons in self.runs
                     if script in others and pythons != {'latest'}]
        self.assertEqual(elsewhere, [])

    def test_read_the_docs_runs_no_util_script(self) -> None:
        """Neither :file:`.readthedocs.yaml`'s commands nor :file:`docs/source/conf.py`'s imports."""
        config = (ROOT / '.readthedocs.yaml').read_text(encoding='utf-8')
        self.assertEqual([match.group(0) for match in RUN.finditer(config)], [])
        conf = ROOT / 'docs' / 'source' / 'conf.py'
        found = util_imports(ast.parse(conf.read_text(encoding='utf-8'), filename=str(conf)))
        self.assertEqual(sorted(name for name in found if name.startswith('util/')), [])

    def test_the_derivation_sees_each_python(self) -> None:
        """The fault cases: a step on each Python, or reaching a script each way, is read as it runs."""
        latest = {'uses': 'actions/setup-python@x', 'with': {'python-version': '${{ steps.v.outputs.latest }}'}}
        leg = {'uses': 'actions/setup-python@x', 'with': {'python-version': '${{ matrix.python-version }}'}}
        conda = {'uses': 'conda-incubator/setup-miniconda@x'}
        run = {'run': 'python util/bump_version.py'}
        for steps, job, expected in (
                ([{'run': 'python3 util/bump_version.py'}], {}, {'image'}),
                ([latest, {'run': 'python util/bump_version.py --print-version'}], {}, {'latest'}),
                ([leg, {'run': 'version="$(python util/bump_version.py)"'}], {}, {'leg'}),
                ([latest, {'run': '/usr/bin/python3 util/bump_version.py'}], {}, {'image'}),
                ([latest, conda, dict(run, shell='bash -el {0}')], {}, {'conda'}),
                ([latest, conda, run], {}, {'latest'}),
                ([latest, conda, run], {'defaults': {'run': {'shell': 'bash -l {0}'}}}, {'conda'}),
                ([{'run': 'python3 "${RUNNER_TEMP}/bump_version.py" --item 1'}], {}, {'image'}),
                ([{'run': 'python -I -X dev -m util.bump_version'}], {}, {'image'}),
                ([latest, {'run': 'python util/cap_file_size.py python util/bump_version.py'}], {}, {'latest'}),
                ([dict(latest, **{'if': 'false'}), run], {}, {'image', 'latest'}),
                ([{'uses': 'actions/setup-python@x', 'with': {'python-version': '3.13'}}, run], {},
                 {'setup-python 3.13'}),
                ([run], {'container': 'python:3.11'}, {'container'}),
                ([{'run': '# python3 util/bump_version.py\npython3 -m compileall -q util/bump_version.py'}], {}, None),
                ([{'run': 'python3 util/missing.py; cat util/bump_version.py'}], {}, None)):
            with self.subTest(steps=steps, job=job):
                documents = {'probe.yml': {'jobs': {'probe': dict(job, steps=steps)}}}
                found = {script: set(pythons) for _, script, pythons in script_runs(documents)
                         if script == 'util/bump_version.py'}
                self.assertEqual(found, {} if expected is None else {'util/bump_version.py': expected})
        documents = {'probe.yml': {'jobs': {'probe': {'steps': [{'run': 'python3 util/stable_branch.py'}]}}}}
        self.assertEqual(floor_set(documents), {'util/stable_branch.py', 'util/sync_develop.py', 'util/_actions.py'})


if __name__ == '__main__':
    unittest.main()
