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
  floored at the first release on PyPI that reads one, in the conda recipe too.

"""

from __future__ import annotations

import pathlib
import re
import tomllib
import unittest

from tests.project.test_python_versions import legs, matrix, python_versions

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

#: A ``setuptools>=X.Y.Z`` requirement, as either file spells it.
SETUPTOOLS_FLOOR = re.compile(r'^\s*(?:-\s*)?setuptools\s*>=\s*(\d+)\.(\d+)\.(\d+)\s*$')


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


class LicenseMetadataTests(unittest.TestCase):
    """The PEP 639 license fields, and the setuptools that reads them."""

    def setUp(self) -> None:
        self.pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))

    def test_the_license_is_an_spdx_expression_without_a_classifier(self) -> None:
        project = self.pyproject['project']
        self.assertEqual(project['license'], 'BSD-3-Clause')
        self.assertEqual(project['license-files'], ['LICENSE'])
        self.assertEqual([text for text in project['classifiers'] if text.startswith('License ::')], [])

    def test_setuptools_is_floored_where_pep_639_lands(self) -> None:
        requires = [text for text in self.pyproject['build-system']['requires'] if text.startswith('setuptools')]
        floors = [tuple(map(int, match.groups())) for match in map(SETUPTOOLS_FLOOR.match, requires) if match]
        self.assertEqual(len(floors), len(requires), 'every setuptools requirement should be a plain ">=" floor')
        self.assertEqual(floors, [FIRST_WITH_PEP_639])

        recipe = ROOT / 'conda' / 'dictdumper' / 'meta.yaml'
        if not recipe.is_file():
            self.skipTest('conda/ is not shipped in the source distribution')
        pins = {tuple(map(int, match.groups()))
                for match in map(SETUPTOOLS_FLOOR.match, recipe.read_text(encoding='utf-8').splitlines()) if match}
        self.assertEqual(pins, {FIRST_WITH_PEP_639})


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


if __name__ == '__main__':
    unittest.main()
