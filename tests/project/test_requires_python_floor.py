"""#639: DictDumper requires Python 3.8, and claims the supported tier only.

It supports CPython 3.11-3.15 and PyPy 3.12 (#126), and installs from the oldest
Python whose parser reads its code (#639). Pinned here:

* ``requires-python`` is floored at 3.8, and at nothing else;
* the version classifiers name the supported tier, with ``3 :: Only`` and both
  implementations;
* no requirement carries a ``python_version`` marker that reads the same on every
  version from the floor up;
* the conda recipe's ``python`` run requirement names the same floor;
* the workflows test the supported tier, PyPy 3.12 and the KTLO tier (#638), and
  nothing else, as :file:`.github/python-versions.toml` lists them (#149), and
  build the one wheel on ``latest`` (#639);
* the license is an SPDX expression with no license classifier, and setuptools is
  floored at the first release on PyPI that reads one, in the conda recipe too;
* :file:`vermin.ini` targets the ``requires-python`` floor with a ``-``, and no
  Makefile recipe running vermin overrides it (#433).

#586 gives :file:`util/` two floors, by the Python each script runs on, after
PyPCAPKit's #4280:

* :data:`~tests._util_floors.UTIL_FLOOR_SCRIPTS`, the scripts a matrix leg's own
  Python, a runner image's ``python3`` or conda's base ``python`` runs, as
  :func:`floor_set` derives them from the workflows, and the scripts they import, parse
  at :data:`~tests._util_floors.UTIL_FLOOR` and import only each other, the
  standard library and what :data:`FLOOR_THIRD_PARTY` allows;
* every other :file:`util/` script runs only on setup-python's ``latest`` or by hand,
  and may use :data:`~tests._util_floors.UTIL_LATEST`'s standard library and typing,
  but only grammar :data:`~tests._util_floors.UTIL_FLOOR` parses (#586), since
  :mod:`tests._pins` and :mod:`tests._dependency_gates` parse every script on each
  leg's Python; a test loading or running one calls
  :func:`~tests._util_floors.skip_unless_util_latest`, which skips it on an older
  Python.

"""

from __future__ import annotations

import ast
import configparser
import itertools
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
from tests._workflows import NULL, STATUS, UnsupportedExpression, evaluate_condition, parse_condition
from tests.project.test_python_versions import legs, live_outputs, matrix, python_versions, resolve

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]

#: The floor #639 set.
FLOOR = (3, 8)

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
    'util/python_floor.py': dict.fromkeys(
        ('packaging', 'pip'), "imported lazily, where the leg's Python has it, or pip's vendored copy"),
    'util/python_versions.py': {'pip': "its vendored tomli, below 3.11, which has no tomllib (#639)"},
    'util/update_python_versions.py': {
        **dict.fromkeys(('requests', 'yaml'),
                        "imported lazily by `update`, which detect runs on setup-python's latest"),
        'pip': "its vendored tomli, below 3.11, which has no tomllib (#639)",
    },
}

#: The Pythons :func:`script_runs` names that hold a script to :data:`~tests._util_floors.UTIL_FLOOR`.
FLOOR_PYTHONS = frozenset({'leg', 'image', 'conda'})

#: A setup-python ``python-version`` naming the leg's version, or the script's ``latest`` output.
LEG_VERSION = re.compile(r'\$\{\{\s*matrix\.python-version\s*\}\}')
LATEST_VERSION = re.compile(r'\$\{\{\s*(?:needs|steps)\.[\w-]+\.outputs\.latest\s*\}\}')
#: A setup-python's ``python-path`` output, as a step's ``env`` passes it on.
PYTHON_PATH = re.compile(r'\$\{\{\s*steps\.(?P<id>[\w-]+)\.outputs\.python-path\s*\}\}')

#: A :file:`util/` script a ``run:`` runs: an interpreter, its options, then the script by
#: any path ending in its name, as project-status.yml runs the copy it fetches, or as
#: ``-m util.<name>``. The interpreter is ``python`` or ``python3``, bare or as the image's
#: ``/usr/bin/python3``, ``"${pythonLocation}/bin/python"``,
#: ``"$(command -v python || command -v python3)"`` or a quoted variable; anything else
#: naming a Python or a variable is ``other``, which :func:`script_runs` reads as unplaced.
#: A compile, as ``python -m compileall``, runs none. Not seen, so a script reached only so
#: goes unread: ``pypy3 util/x.py``, ``coverage run``, ``./util/x.py``, ``sh util/x.py``, a
#: backslash-newline before the path, and a loop running each name of a list, as
#: ``for f in a.py b.py; do python3 "$f"; done``. A listed script reached only so fails, as running
#: on no floor Python.
RUN = re.compile(
    r'''(?<![\w./${}-])(?:(?P<image>/usr/bin/)?(?P<bare>python3?)|(?P<located>"\$\{pythonLocation\}/bin/python3?")'''
    r'''|(?P<either>"\$\(command -v python \|\| command -v python3\)")|"\$\{?(?P<var>\w+)\}?"'''
    r'''|(?P<other>"\$\([^"]*\)"|"\$[^"\s]*"|\$\{?\w+\}?|[^\s"'=()]*python[\w.]*(?<!\.py)))'''
    r'''\s+(?:-[WX]\s+\S+\s+|-(?!m\s)\S+\s+)*'''
    r'''(?:-m\s+util\.(?P<module>\w+)\b|["']?[^\s"']*?(?<![\w.-])(?P<name>\w[\w-]*)\.py\b)''')

#: The setup actions that change the Python a step runs on.
SETUPS = ('actions/setup-python@', 'conda-incubator/setup-miniconda@')

#: A login shell, which activates conda's base environment after setup-miniconda.
LOGIN_SHELL = re.compile(r'^bash\s+-\w*l')

#: A script's file name in a string, as a test names a script it loads or runs.
SCRIPT_NAME = re.compile(r'(?<![\w.-])(?P<stem>\w[\w-]*)\.py\b')

#: The test modules naming a script off :data:`UTIL_FLOOR_SCRIPTS` that neither load nor
#: run one, each with what they read.
READS_ONLY = {
    'tests/project/test_check_suite_report.py': "a step's command line",
    'tests/project/test_conda_dry_run.py': "the workflow's sparse checkout",
    'tests/project/test_file_size_caps.py': "a step's command line",
    'tests/project/test_project_pins.py': "a scratch module's text",
    'tests/project/test_pytest_timeout.py': "a step's command line",
}


def version_of(version: str) -> tuple[int, ...]:
    """``'3.11'`` or ``'pypy3.11'`` as ``(3, 11)``."""
    return tuple(map(int, version.removeprefix('pypy').split('.')))


def ktlo(impl: str) -> tuple[str, ...]:
    """``impl``'s KTLO tier, as :file:`.github/python-versions.toml` lists it (#638)."""
    return tuple(python_versions.tier(python_versions.load(), impl, 'ktlo'))


def read_project() -> dict[str, Any]:
    """:file:`pyproject.toml`'s ``[project]`` table."""
    return tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']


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
    found: set[str] = set()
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


def outcomes(condition: Any, leg: dict[str, Any]) -> set[bool]:
    """What an ``if:`` can read on ``leg``, whatever the contexts other than ``matrix`` hold.

    Each other path takes each string the condition or the leg holds, ``''``, ``null``
    and one more, and each status function both answers; a condition outside
    :func:`~tests._workflows.parse_condition`'s subset raises.

    """
    if condition is None or isinstance(condition, bool):
        return {condition is not False}
    # Beside the strings it names, a path can be empty, unset or any other value, and each reads differently.
    paths, values, todo = set(), {NULL, '', 'other'}, [parse_condition(str(condition))]
    values.update(value for value in leg.values() if isinstance(value, str))
    while todo:
        node = todo.pop()
        if node[0] == 'path' and not node[1].startswith('matrix.'):
            paths.add(node[1])
        elif node[0] == 'lit' and isinstance(node[1], str):
            values.add(node[1])
        todo.extend(child for part in node[1:] for child in (part if isinstance(part, list) else [part])
                    if isinstance(child, tuple))
    found: set[bool] = set()
    for assignment in itertools.product(sorted(values, key=repr), repeat=len(paths)):
        for status in itertools.product((False, True), repeat=3):
            context: Any = {'matrix': leg, STATUS: dict(zip(('cancelled', 'success', 'failure'), status))}
            for path, value in zip(sorted(paths), assignment):
                *parents, last = path.split('.')
                node = context
                for part in parents:
                    node = node.setdefault(part, {})
                if value is not NULL:
                    node[last] = value
            try:
                found.add(evaluate_condition(str(condition), context))
            except ValueError:  # fromJSON of a value no run writes
                found.update((True, False))
            if found == {True, False}:
                return found
    return found


def job_legs(name: str, job_id: str, job: dict[str, Any]) -> list[dict[str, Any]]:
    """The legs ``job`` expands to: one with no matrix, else as :func:`~tests.project.test_python_versions.legs`
    expands its matrix, read from the script's outputs by :func:`~tests.project.test_python_versions.matrix` where it
    holds an expression."""
    spec = (job.get('strategy') or {}).get('matrix')
    if spec is None:
        return [{}]
    return legs(matrix(name, job_id) if '${{' in str(spec) else spec)


def setup_python(name: str, job_id: str, step: dict[str, Any], leg: dict[str, Any], latest: str) -> str | None:
    """The Python a setup-python step puts first: ``latest``, ``leg`` for an older one, or ``setup-python <version>``
    for a version neither the leg nor an output names; :data:`None` where the output names none."""
    text = str((step.get('with') or {}).get('python-version'))
    if LATEST_VERSION.fullmatch(text):
        return 'latest'
    try:
        version = leg.get('python-version') if LEG_VERSION.fullmatch(text) else resolve(name, job_id, text)
    except (AssertionError, KeyError, OSError, StopIteration):
        version = None
    if version is None:
        return f'setup-python {text}'
    versions = str(version).split()
    return None if not versions else 'latest' if set(versions) == {latest} else 'leg'


def script_runs(documents: dict[str, Any], latest: str) -> Iterator[tuple[str, str, frozenset[str]]]:
    """Each :file:`util/` script a step of ``documents``, parsed workflows by file name, runs: where, the script,
    and each Python it may run on, over the legs of its job.

    A job starts on the runner image's ``python3``, ``image``, with ``pythonLocation``
    unset. A setup-python moves both to its own Python, as :func:`setup_python` names it,
    and one that may not run leaves the Python before it possible; one with
    ``update-environment: false`` moves neither, and a variable holding its
    ``python-path`` output reads its Python, any other variable an unplaced one. A
    setup-python whose version reads empty moves neither. After setup-miniconda, a
    login shell's ``python`` is conda's base, ``conda``. A step whose ``if:`` cannot
    hold on a leg, and a comment line, run nothing there.

    """
    for name, document in sorted(documents.items()):
        shell = ((document.get('defaults') or {}).get('run') or {}).get('shell')
        for job_id, job in (document.get('jobs') or {}).items():
            job_shell = ((job.get('defaults') or {}).get('run') or {}).get('shell', shell)
            found: dict[tuple[str, str], set[str]] = {}
            for leg in job_legs(name, job_id, job):
                pythons = frozenset({'container' if 'container' in job else 'image'})
                located: frozenset[str] = frozenset({'unset pythonLocation'})
                conda: frozenset[str] = frozenset()
                paths: dict[Any, str] = {}
                for step in job.get('steps') or []:
                    uses = str(step.get('uses', ''))
                    run = '\n'.join(line for line in str(step.get('run') or '').splitlines()
                                    if not line.lstrip().startswith('#'))
                    matches = [match for match in RUN.finditer(run)
                               if (ROOT / f"util/{match['module'] or match['name']}.py").is_file()]
                    if not (matches or uses.startswith(SETUPS)):
                        continue
                    ran = outcomes(step.get('if'), leg)
                    if True not in ran:
                        continue
                    if uses.startswith('actions/setup-python@'):
                        python = setup_python(name, job_id, step, leg, latest)
                        if python is None:
                            continue
                        paths[step.get('id')] = python
                        if str((step.get('with') or {}).get('update-environment', True)).lower() != 'false':
                            pythons = pythons | {python} if False in ran else frozenset({python})
                            located = located | {python} if False in ran else frozenset({python})
                    elif uses.startswith('conda-incubator/setup-miniconda@'):
                        conda = conda | {'conda'} | (pythons if False in ran else frozenset())
                    bare = conda if conda and LOGIN_SHELL.match(str(step.get('shell', job_shell) or '')) else pythons
                    env = dict(document.get('env') or {}, **(job.get('env') or {}), **(step.get('env') or {}))
                    for match in matches:
                        if match['image']:
                            on = {'image'}
                        elif match['bare'] or match['either']:
                            on = set(bare)
                        elif match['located']:
                            on = set(located)
                        else:
                            source = PYTHON_PATH.fullmatch(str(env.get(match['var']))) if match['var'] else None
                            on = ({paths[source['id']]} if source and source['id'] in paths else
                                  {f'unplaced {match["other"] or match["var"]}'})
                        where = f"{name} {job_id}: {step.get('name') or uses or 'a step'}"
                        found.setdefault((where, f"util/{match['module'] or match['name']}.py"), set()).update(on)
            for (where, script), on in sorted(found.items()):
                yield where, script, frozenset(on)


def floor_set(documents: dict[str, Any], latest: str) -> set[str]:
    """The scripts :func:`script_runs` finds on a :data:`FLOOR_PYTHONS` Python, and each script they import."""
    found = {script for _, script, pythons in script_runs(documents, latest) if pythons & FLOOR_PYTHONS}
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
    """``requires-python``, the classifiers and the requirements agree on 3.8."""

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

    def test_requires_python_is_floored_at_3_8(self) -> None:
        clauses = [clause.strip() for clause in self.project['requires-python'].split(',')]
        floors = [clause for clause in clauses if clause.startswith('>')]
        self.assertEqual(floors, ['>=3.8'])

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
        self.assertEqual(pythons, [f'python >={FLOOR[0]}.{FLOOR[1]}'])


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

    def test_each_ktlo_version_is_at_or_above_the_floor_and_older_than_its_supported(self) -> None:
        """#638's option B: the tier follows ``requires-python``, so no version of it is below the floor."""
        floor = version_of(requires_python_floor(read_project()['requires-python']))
        for impl, supported in (('cpython', SUPPORTED), ('pypy', PYPY)):
            for version in ktlo(impl):
                with self.subTest(version=version):
                    self.assertGreaterEqual(version_of(version), floor)
                    self.assertLess(version_of(version), version_of(supported[0]))

    def test_the_ktlo_legs_are_test_ktlos(self) -> None:
        found = [(leg['python-version'], leg.get('ktlo')) for leg in legs(matrix('unit-tests.yml', 'test-ktlo'))]
        self.assertEqual(found, [(version, True) for version in ktlo('cpython') + ktlo('pypy')])

    def test_unit_tests_run_the_supported_tier_and_pypy(self) -> None:
        self.assertMatrix('unit-tests.yml', 'test', SUPPORTED + PYPY)
        self.assertEqual(tuple(leg['python-version'] for leg in legs(matrix('unit-tests.yml', 'test'))),
                         SUPPORTED + PYPY)

    def test_compatibility_checks_the_supported_tier_and_ktlo_cpython(self) -> None:
        spec = matrix('python-compatibility.yml', 'compatibility')
        found = [(leg['python-version'], leg.get('ktlo') is True) for leg in legs(spec)]
        self.assertEqual(found, [(version, False) for version in SUPPORTED]
                         + [(version, True) for version in ktlo('cpython')])

    def test_the_one_wheel_is_built_on_latest(self) -> None:
        """#639: no matrix, so no wheel is tagged for one version, and the KTLO tier installs it too."""
        job = _workflows.job('create-release.yml', 'pypi')
        self.assertNotIn('strategy', job)
        (step,) = [step for step in job['steps'] if str(step.get('uses', '')).startswith('actions/setup-python@')]
        self.assertEqual(resolve('create-release.yml', 'pypi', step['with']['python-version']),
                         live_outputs()['latest'])

    def test_the_conda_package_installs_on_the_supported_tier(self) -> None:
        """#384: the one noarch package, installed on each version of the tier."""
        self.assertMatrix('create-release.yml', 'conda-test', SUPPORTED)


class UtilFloorTests(unittest.TestCase):
    """#586: every :file:`util/` script parses at :data:`~tests._util_floors.UTIL_FLOOR`, and a floor script
    imports only the standard library, other floor scripts and what :data:`FLOOR_THIRD_PARTY` allows it.

    ``feature_version`` is best-effort on a newer interpreter: there it rejects PEP 695's
    and PEP 758's grammar but reads PEP 701's f-strings. ``Compile the util scripts``
    compiles every script on each Compat leg, the floor's included, so it is the
    authoritative check of their grammar (#595), as
    :file:`tests/project/test_compat_util_floor.py` pins.

    """

    def test_util_latest_is_the_version_files_latest(self) -> None:
        if not (ROOT / '.github').is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.assertEqual(VERSIONS, ROOT / '.github' / 'python-versions.toml')
        self.assertEqual(f'{UTIL_LATEST[0]}.{UTIL_LATEST[1]}', live_outputs()['latest'])
        self.assertEqual(read_latest(VERSIONS.with_name('missing.toml')), UTIL_LATEST, 'the sdist reads the same')
        self.assertLess(UTIL_FLOOR, UTIL_LATEST)

    def test_util_floor_is_the_oldest_version_a_matrix_holds(self) -> None:
        """Of either tier (#638): the lowest KTLO version's interpreter runs the floor scripts too."""
        if not (ROOT / '.github').is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.assertEqual(UTIL_FLOOR, min(map(version_of, SUPPORTED + PYPY + ktlo('cpython') + ktlo('pypy'))))

    def test_the_floor_scripts_parse_at_the_util_floor(self) -> None:
        for name in sorted(UTIL_FLOOR_SCRIPTS):
            with self.subTest(script=name):
                path = ROOT / name
                ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=UTIL_FLOOR)

    def test_every_other_script_parses_at_the_util_floor(self) -> None:
        """Grammar only, on every Python: a newer standard library or typing name parses (#586)."""
        others = sorted({f'util/{path.name}' for path in (ROOT / 'util').glob('*.py')} - set(UTIL_FLOOR_SCRIPTS))
        self.assertTrue(others)
        for name in others:
            with self.subTest(script=name):
                path = ROOT / name
                ast.parse(path.read_text(encoding='utf-8'), filename=str(path), feature_version=UTIL_FLOOR)

    def test_only_absolute_imports_are_read(self) -> None:
        tree = ast.parse('from .json import loads\nfrom util import _actions\n')
        self.assertEqual(util_imports(tree), {'util/_actions.py'})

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
                        try:
                            self.assertIsNone(skip_unless_util_latest('util/bump_version.py'))
                        except unittest.SkipTest as error:
                            self.fail(f'skips on {version}: {error}')
        for scripts in ((), ('util/_actions.py',), ('util/bump_version.py', 'util/milestone.py')):
            with self.subTest(scripts=scripts):
                with self.assertRaises(AssertionError):
                    skip_unless_util_latest(*scripts)


class UtilFloorSetTests(unittest.TestCase):
    """#586: :data:`UTIL_FLOOR_SCRIPTS` is what the workflows run on a leg's, an image's or conda's Python."""

    def setUp(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.latest = live_outputs()['latest']
        self.documents = workflows()
        self.runs = list(script_runs(self.documents, self.latest))

    def test_the_floor_set_is_what_the_workflows_run_on_such_a_python(self) -> None:
        where: dict[str, list[str]] = {}
        for place, script, pythons in self.runs:
            where.setdefault(script, []).append(f'{place} on {"/".join(sorted(pythons))}')
        found = floor_set(self.documents, self.latest)
        extra = {script: where.get(script, ['imported']) for script in sorted(found - set(UTIL_FLOOR_SCRIPTS))}
        self.assertEqual(extra, {}, 'runs on a floor Python, so it is held to the floor')
        self.assertEqual(sorted(set(UTIL_FLOOR_SCRIPTS) - found), [], 'runs on no floor Python, so it leaves the list')

    def test_every_python_a_script_runs_on_is_known(self) -> None:
        unknown = [f'{place}: {script} on {python}' for place, script, pythons in self.runs
                   for python in sorted(pythons - FLOOR_PYTHONS - {'latest'})]
        self.assertEqual(unknown, [])

    def test_each_latest_is_the_version_files(self) -> None:
        """Each setup-python :data:`LATEST_VERSION` reads as ``latest`` resolves to the script's ``latest``."""
        resolved = [(name, job_id, resolve(name, job_id, version))
                    for name, document in self.documents.items() for job_id, job in document['jobs'].items()
                    for step in job.get('steps') or []
                    for version in [str((step.get('with') or {}).get('python-version'))]
                    if str(step.get('uses', '')).startswith('actions/setup-python@')
                    and LATEST_VERSION.fullmatch(version)]
        self.assertTrue(resolved)
        for name, job_id, version in resolved:
            with self.subTest(workflow=name, job=job_id):
                self.assertEqual(version, self.latest)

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
        legs_of = {'strategy': {'matrix': {'python-version': ['3.11', '3.15']}}}
        covered = {'strategy': {'matrix': {'python-version': ['3.11', '3.15'],
                                           'include': [{'python-version': '3.15', 'coverage': True}]}}}
        aside = dict(latest, **{'with': dict(latest['with'], **{'update-environment': False})})
        watcher = dict(aside, id='w')
        by_path = {'run': '"$W" util/bump_version.py', 'env': {'W': '${{ steps.w.outputs.python-path }}'}}
        for steps, job, expected in (
                ([{'run': 'python3 util/bump_version.py'}], {}, {'image'}),
                ([latest, {'run': 'python util/bump_version.py --print-version'}], {}, {'latest'}),
                ([leg, {'run': 'version="$(python util/bump_version.py)"'}], {},
                 {'setup-python ${{ matrix.python-version }}'}),
                ([leg, run], legs_of, {'leg', 'latest'}),
                ([leg, dict(run, **{'if': "${{ matrix.python-version == '3.15' }}"})], legs_of, {'latest'}),
                ([leg, dict(run, **{'if': '${{ !cancelled() && matrix.coverage }}'})], covered, {'latest'}),
                ([latest, {'run': '/usr/bin/python3 util/bump_version.py'}], {}, {'image'}),
                ([latest, conda, dict(run, shell='bash -el {0}')], {}, {'conda'}),
                ([latest, dict(conda, **{'if': "${{ steps.p.outcome == 'success' }}"}),
                  dict(run, shell='bash -el {0}')], {}, {'conda', 'latest'}),
                ([latest, conda, run], {}, {'latest'}),
                ([latest, conda, run], {'defaults': {'run': {'shell': 'bash -l {0}'}}}, {'conda'}),
                ([latest, conda, {'run': '"${pythonLocation}/bin/python" util/bump_version.py',
                                  'shell': 'bash -el {0}'}], {}, {'latest'}),
                ([{'run': '"${pythonLocation}/bin/python" util/bump_version.py'}], {}, {'unset pythonLocation'}),
                ([dict(latest, **{'if': "${{ steps.c.outcome == 'success' }}"}),
                  {'run': '"${pythonLocation}/bin/python" util/bump_version.py'}], {},
                 {'latest', 'unset pythonLocation'}),
                ([{'run': '"$(command -v python || command -v python3)" util/bump_version.py'}], {}, {'image'}),
                ([watcher, by_path], {}, {'latest'}),
                ([dict(leg, id='w', **{'with': dict(leg['with'], **{'update-environment': False})}), by_path],
                 legs_of, {'leg', 'latest'}),
                ([latest, dict(by_path, env={'W': '${{ steps.x.outputs.python-path }}'})], {}, {'unplaced W'}),
                ([leg, run], {'strategy': {'matrix': {'python-version': ['']}}}, {'image'}),
                ([aside, {'run': 'python3 util/bump_version.py'}], {}, {'image'}),
                ([{'run': '"$W" util/bump_version.py'}], {}, {'unplaced W'}),
                ([latest, {'run': '"$(command -v python3)" util/bump_version.py'}], {},
                 {'unplaced "$(command -v python3)"'}),
                ([{'run': 'python3 "${RUNNER_TEMP}/bump_version.py" --item 1'}], {}, {'image'}),
                ([{'run': 'python -I -X dev -m util.bump_version'}], {}, {'image'}),
                ([latest, {'run': 'python util/cap_file_size.py python util/bump_version.py'}], {}, {'latest'}),
                ([dict(latest, **{'if': 'false'}), run], {}, {'image'}),
                ([dict(latest, **{'if': "${{ steps.c.outcome == 'success' }}"}), run], {}, {'image', 'latest'}),
                ([{'uses': 'actions/setup-python@x', 'with': {'python-version': '3.13'}}, run], {},
                 {'setup-python 3.13'}),
                ([run], {'container': 'python:3.11'}, {'container'}),
                ([{'run': '# python3 util/bump_version.py\npython3 -m compileall -q util/bump_version.py'}], {}, None),
                ([{'run': 'python3 util/missing.py; cat util/bump_version.py'}], {}, None)):
            with self.subTest(steps=steps, job=job):
                documents = {'probe.yml': {'jobs': {'probe': dict(job, steps=steps)}}}
                found = {script: set(pythons) for _, script, pythons in script_runs(documents, '3.15')
                         if script == 'util/bump_version.py'}
                self.assertEqual(found, {} if expected is None else {'util/bump_version.py': expected})
        documents = {'probe.yml': {'defaults': {'run': {'shell': 'bash -el {0}'}}, 'jobs': {'probe': {'steps': [
            latest, conda, run]}}}}
        self.assertEqual([pythons for _, _, pythons in script_runs(documents, '3.15')], [frozenset({'conda'})])
        documents = {'probe.yml': {'jobs': {'probe': {'steps': [{'run': 'python3 util/stable_branch.py'}]}}}}
        self.assertEqual(floor_set(documents, '3.15'),
                         {'util/stable_branch.py', 'util/sync_develop.py', 'util/_actions.py'})


class ScriptNameTests(unittest.TestCase):
    """:data:`RUN` and :data:`SCRIPT_NAME` read a script's name whole, from text alone, so in the sdist too."""

    def test_a_hyphenated_script_name_is_read_whole(self) -> None:
        """No :file:`util/` script has a hyphen, so the patterns are read on the text alone."""
        self.assertEqual([match['name'] for match in RUN.finditer('python util/conda-build.py')], ['conda-build'])
        self.assertEqual([match['stem'] for match in SCRIPT_NAME.finditer("'util/conda-build.py'")], ['conda-build'])


class ConditionTests(unittest.TestCase):
    """:func:`outcomes` reads a step's ``if:`` through :func:`~tests._workflows.parse_condition`, function calls
    included, and refuses a form outside its subset."""

    def test_each_form_reads_as_it_can_hold(self) -> None:
        leg = {'python-version': '3.11', 'os': 'ubuntu-latest'}
        for condition, expected in ((None, {True}), (True, {True}), (False, {False}), ('false', {False}),
                                    ("${{ matrix.python-version == '3.11' }}", {True}),
                                    ("matrix.python-version != '3.11'", {False}),
                                    ('${{ steps.v.outputs.version == matrix.python-version }}', {True, False}),
                                    ('${{ always() }}', {True}), ('${{ !cancelled() }}', {True, False}),
                                    ('${{ success() }}', {True, False}),
                                    ("${{ failure() && steps.r.outcome == 'failure' }}", {True, False}),
                                    ('${{ fromJSON(steps.v.outputs.ok) }}', {True, False}),
                                    ("${{ startsWith(github.ref, 'refs/tags/') }}", {True, False}),
                                    ("${{ contains(matrix.os, 'UBUNTU') }}", {True}),
                                    ("${{ contains(fromJSON('[1, 2]'), 3) || !(matrix.os) }}", {False}),
                                    ("${{ case(matrix.coverage, 'yes', '') == '' && 0 == '' }}", {True})):
            with self.subTest(condition=condition):
                self.assertEqual(outcomes(condition, leg), expected)

    def test_each_function_and_comparison_reads_as_actions_does(self) -> None:
        """PyPCAPKit's rows: strings compare without case, in ``==``, ``startsWith`` and ``contains``; ``contains``
        over an array is membership; ``case`` returns the first true predicate's value, else its default; ``0`` is
        false; ``&&`` binds tighter than ``||``; ``||`` reads no operand past the one that decides it. And what the
        evaluator states besides: ``!`` binds tighter than ``==``, ``||`` returns an operand, not a boolean, ``''`` is
        false, ``null`` compares as ``0`` and reads as ``''``, ``true`` compares as ``1`` and an array as no number,
        and ``${{true}}`` needs no spaces."""
        context = {'a': {'b-c': 'X'}, 'needs': {'v': {'result': 'skipped'}}}
        for condition, expected in (("${{ 'SUCCESS' == 'success' }}", True), ("${{ 'it''s' == 'IT''S' }}", True),
                                    ("${{ startsWith('V1.5.0', 'v') }}", True),
                                    ("${{ startsWith('v1.5.0', 'V') }}", True),
                                    ("${{ contains('conda-1.5.0+0', 'CONDA-') }}", True),
                                    ('${{ contains(fromJSON(\'["success","skipped"]\'), needs.v.result) }}', True),
                                    ('${{ contains(fromJSON(\'["success","skipped"]\'), \'failure\') }}', False),
                                    ('${{ contains(fromJSON(\'["success"]\'), \'succ\') }}', False),
                                    ("${{ case(a.b-c != '', 'yes', 'no') == 'yes' }}", True),
                                    ("${{ case(a.d == 'x', 'yes', a.b-c == 'x', 'it''s', 'no') == 'it''s' }}", True),
                                    ("${{ case(true, 'first', true, 'second', 'no') == 'first' }}", True),
                                    ("${{ case(a.d == 'x', 'yes', 'no') == 'no' }}", True),
                                    ("${{ false || true && false }}", False), ("${{ true || false && false }}", True),
                                    ("${{ !a.b-c == 'other' }}", False), ("${{ (a.d || 'x') == 'x' }}", True),
                                    ("${{ '' }}", False), ("${{ a.d == 0 }}", True),
                                    ("${{ true || steps.nope.outputs.x == 'y' }}", True),
                                    ('${{ 0 }}', False), ("${{ 25 == '25' }}", True), ("${{ 'true' == true }}", False),
                                    ("${{ contains(null, 'l') }}", False), ("${{ contains('', null) }}", True),
                                    ('${{ 0 == a.d }}', True),
                                    ('${{ true == true }}', True), ('${{ true == 1 }}', True),
                                    ('${{ 1 == true }}', True), ("${{ fromJSON('[1]') == 1 }}", False),
                                    ("${{ startsWith('a-v1', 'v') }}", False), ('${{true}}', True),
                                    ("${{ case(false, 'a', true, '', 'c') == '' }}", True)):
            with self.subTest(condition=condition):
                self.assertIs(evaluate_condition(condition, context), expected)

    def test_a_path_can_read_as_a_value_the_condition_does_not_name(self) -> None:
        self.assertEqual(outcomes("${{ steps.a.outputs.v == '' || steps.a.outputs.v == 'x' }}", {}), {True, False})

    def test_a_form_outside_the_subset_raises(self) -> None:
        for condition in ('${{ toJSON(github) }}', '${{ case(true) }}', '${{ case(true, 1) }}',
                          "${{ case(true, 'a', false, 'b') }}", '${{ always(1) }}', '${{ github.ref == }}',
                          '${{ (github.ref }}', "${{ github.ref 'x' }}", '${{ a ~ b }}', '${{ && }}',
                          "${{ github.ref }} == ${{ 'x' }}", '${{ == true) }}'):
            with self.subTest(condition=condition), self.assertRaises(UnsupportedExpression):
                outcomes(condition, {})
        for status in ('cancelled', 'success', 'failure'):
            with self.subTest(status=status), self.assertRaises(UnsupportedExpression):
                evaluate_condition(f'{status}()', {})
        with self.assertRaises(UnsupportedExpression):
            evaluate_condition('steps.x.outcome', {'matrix': {}})
        # Half a template is no expression, whatever the rest would read as.
        for condition in ('${{ github.ref', 'github.ref }}'):
            with self.subTest(condition=condition), self.assertRaises(UnsupportedExpression):
                parse_condition(condition)

    def test_an_array_or_an_object_is_true_and_has_no_property(self) -> None:
        """An array or an object reads as true, and a path past an array reads as ``null``, as Actions reads them."""
        context = {'a': {'l': ['x'], 'o': {}}}
        for condition in ("${{ fromJSON('[]') }}", "${{ fromJSON('{}') }}", '${{ a.l }}', '${{ a.o }}',
                          '${{ a.l.x == null }}'):
            with self.subTest(condition=condition):
                self.assertIs(evaluate_condition(condition, context), True)


if __name__ == '__main__':
    unittest.main()
