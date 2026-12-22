# -*- coding: utf-8 -*-
"""#238: every Unit Tests job reaching a ``skipUnless`` dependency gate installs what it needs.

:mod:`tests._dependency_gates` derives the gates, what each needs, and which jobs reach
them. A gate a job reaches without its dependency skips there, and pytest prints no
reason, so the guard fails instead.

* :class:`DependencyRequirementTests` reads the extras out of :file:`pyproject.toml`.
* :class:`DependencyGateScanTests` finds the gates and resolves each flag, on modules
  written for the purpose and on the suite.
* :class:`DependencyGateSelectionTests` reads each pytest job's install line and
  selection.
* :class:`DependencyGateCoverageTests` is the guard, with the checks that keep its
  tables honest, and :class:`DependencyGateFalsifiabilityTests` breaks a copy of an
  input and watches it fire.
* :class:`DependencyGateDegradationTests`: a malformed input fails loudly, or is
  skipped where pytest reports it.

A test reading :file:`.github/` skips in the source distribution, which does not ship it.

"""

from __future__ import annotations

import pathlib
import tempfile
import textwrap
import unittest
from unittest import mock

from tests import _dependency_gates, _workflows
from tests._dependency_gates import Gate, Job
from tests._workflows import HAS_YAML, NO_YAML

#: What :func:`~tests._dependency_gates.pytest_jobs` reads off the workflow.
JOBS = {
    'test': Job('test', ('test',), ('tests',), (), 'ignored'),
    'platforms': Job('platforms', ('test',), ('tests',), ('tests/project',)),
    'project-tests': Job('project-tests', ('test', 'docs'), ('tests/project',), (), 'run'),
    'gate': Job('gate', ('test', 'docs'), ('tests',)),
    'sdist-tests': Job('sdist-tests', ('test',), ('tests',)),
}
#: The lru-cached readers, cleared around a test that doctors an input.
CACHED = ('declared_requirements', 'extras_providing', '_suite_readings', 'flag_requirements',
          'flag_alternatives', 'gated_scopes')
#: A workflow with one pytest job, installing the extras it is formatted with.
ONE_JOB = '''\
jobs:
  unit:
    steps:
      - name: Install
        run: python -m pip install -e '.[{extras}]'

      - name: Test
        run: python -m pytest tests -p no:cacheprovider
'''
#: Gates on a flag read through its module, an inline probe and an ``or`` of probes.
SHAPES = {
    '_helpers.py': """
        import importlib.util

        HAS_YAML = importlib.util.find_spec('yaml') is not None
        """,
    'test_shapes.py': """
        import importlib.util
        import unittest

        from tests import _helpers


        @unittest.skipUnless(_helpers.HAS_YAML, 'no PyYAML')
        class Attribute(unittest.TestCase):
            pass


        @unittest.skipUnless(importlib.util.find_spec('furo') is not None, 'no furo')
        class Inline(unittest.TestCase):
            pass


        @unittest.skipUnless(importlib.util.find_spec('furo') or importlib.util.find_spec('yaml'), 'neither')
        class Either(unittest.TestCase):
            pass
        """,
}
INLINE = "importlib.util.find_spec('furo') is not None"
EITHER = "importlib.util.find_spec('furo') or importlib.util.find_spec('yaml')"


def workflow() -> 'None':
    """Skip the caller where the workflow is missing, as the source distribution leaves it out."""
    if not _dependency_gates.WORKFLOW.is_file():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')


def scratch(case: 'unittest.TestCase') -> 'pathlib.Path':
    tmpdir = tempfile.TemporaryDirectory(prefix='dictdumper-238-')  # pylint: disable=consider-using-with
    case.addCleanup(tmpdir.cleanup)
    return pathlib.Path(tmpdir.name)


def write_module(directory: 'pathlib.Path', name: 'str', source: 'str') -> 'pathlib.Path':
    """``source``, dedented and without its leading newline, so its line numbers read off the literal."""
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source).lstrip('\n'), encoding='utf-8')
    return path


def fresh(case: 'unittest.TestCase') -> 'None':
    """Clear the readers' caches now and once ``case`` ends, so a doctored input neither reads stale nor leaks."""
    def clear() -> 'None':
        for name in CACHED:
            getattr(_dependency_gates, name).cache_clear()

    clear()
    case.addCleanup(clear)


def patch(case: 'unittest.TestCase', name: 'str', value: 'object') -> 'None':
    patcher = mock.patch.object(_dependency_gates, name, value)
    patcher.start()
    case.addCleanup(patcher.stop)


def suite(case: 'unittest.TestCase', files: 'dict[str, str]') -> 'pathlib.Path':
    """A scratch repository whose ``tests/`` holds ``files``, read in place of the suite until ``case`` ends."""
    root = scratch(case)
    for name, source in files.items():
        write_module(root / 'tests', name, source)
    fresh(case)
    patch(case, 'ROOT', root)
    patch(case, 'TESTS', root / 'tests')
    return root


def doctored_workflow(case: 'unittest.TestCase', old: 'str', new: 'str') -> 'pathlib.Path':
    """A copy of the workflow with ``old``, which must still be there, replaced by ``new`` once."""
    text = _dependency_gates.WORKFLOW.read_text(encoding='utf-8')
    case.assertIn(old, text, f'{old!r} is no longer in the workflow')
    path = scratch(case) / 'unit-tests.yml'
    path.write_text(text.replace(old, new, 1), encoding='utf-8')
    return path


def doctored_pyproject(case: 'unittest.TestCase', old: 'str', new: 'str') -> 'None':
    """Read a copy of :file:`pyproject.toml` with ``old`` replaced by ``new`` once, until ``case`` ends."""
    text = _dependency_gates.PYPROJECT.read_text(encoding='utf-8')
    case.assertIn(old, text, f'{old!r} is no longer in pyproject.toml')
    path = scratch(case) / 'pyproject.toml'
    path.write_text(text.replace(old, new, 1), encoding='utf-8')
    fresh(case)
    patch(case, 'PYPROJECT', path)


def one_job(case: 'unittest.TestCase', extras: 'str') -> 'pathlib.Path':
    path = scratch(case) / 'unit-tests.yml'
    path.write_text(ONE_JOB.format(extras=extras), encoding='utf-8')
    return path


class DependencyRequirementTests(unittest.TestCase):
    """Reading :file:`pyproject.toml`, and deciding what an extra provides."""

    def test_a_requirement_splits_into_name_extras_and_marker(self) -> None:
        """The name normalised per PEP 503, so ``sphinx_autodoc_typehints`` is ``sphinx-autodoc-typehints``."""
        cases = {
            'PyYAML': ('pyyaml', frozenset(), None),
            'Sphinx.Autodoc_Typehints>=3': ('sphinx-autodoc-typehints', frozenset(), None),
            "furo; python_version >= '3.12'": ('furo', frozenset(), "python_version >= '3.12'"),
            "requests[socks]>=2; os_name == 'nt'": ('requests', frozenset({'socks'}), "os_name == 'nt'"),
        }
        for text, expected in cases.items():
            with self.subTest(requirement=text):
                requirement = _dependency_gates.requirement_key(text)
                self.assertEqual((requirement.name, requirement.extras, requirement.marker), expected)
                self.assertEqual(requirement.text, text)

    def test_asking_for_an_extra_of_a_requirement_is_not_symmetric(self) -> None:
        """An extra of a requirement installs it, not the other way round; a specifier or marker is no bar."""
        plain = (_dependency_gates.requirement_key("requests>=2; os_name == 'nt'"),)
        with_extra = (_dependency_gates.requirement_key('requests[socks]'),)

        self.assertTrue(_dependency_gates.provided_by(with_extra, 'requests'))
        self.assertTrue(_dependency_gates.provided_by(with_extra, 'requests[socks]'))
        self.assertTrue(_dependency_gates.provided_by(plain, 'requests'))
        self.assertFalse(_dependency_gates.provided_by(plain, 'requests[socks]'))
        self.assertFalse(_dependency_gates.provided_by(plain, 'PyYAML'))

    def test_the_extras_read_back_what_pyproject_declares(self) -> None:
        declared = _dependency_gates.declared_requirements()
        for provider in ('Sphinx', 'furo'):
            with self.subTest(provider=provider):
                self.assertTrue(_dependency_gates.provided_by(declared['docs'], provider))
                self.assertFalse(_dependency_gates.provided_by(declared['test'], provider))
        for provider in ('PyYAML', 'wheel'):
            with self.subTest(provider=provider):
                self.assertTrue(_dependency_gates.provided_by(declared['test'], provider))

    def test_a_bracket_inside_a_requirement_does_not_end_the_array(self) -> None:
        text = 'extra = [\n    "requests[socks]",  # a comment ] with a bracket\n    "furo",\n]\nnext = [ "x" ]\n'
        array = _dependency_gates._toml_array(text, 'extra')  # pylint: disable=protected-access
        self.assertIsNotNone(array)
        self.assertEqual([requirement.text for requirement in array or ()], ['requests[socks]', 'furo'])

    def test_a_hash_inside_a_requirement_is_no_comment(self) -> None:
        text = 'extra = [\n    "pkg @ https://example.com/pkg.zip#sha256=0",  # a comment\n]\n'
        array = _dependency_gates._toml_array(text, 'extra')  # pylint: disable=protected-access
        self.assertEqual([requirement.text for requirement in array or ()],
                         ['pkg @ https://example.com/pkg.zip#sha256=0'])

    def test_the_core_dependencies_are_read_from_project_not_build_system(self) -> None:
        """``[build-system] requires`` holds ``setuptools``; ``[project] dependencies`` is empty."""
        self.assertEqual(_dependency_gates.declared_requirements()[_dependency_gates.CORE], ())

    def test_every_extra_any_pytest_job_installs_is_declared(self) -> None:
        workflow()
        declared = _dependency_gates.declared_requirements()
        for job in _dependency_gates.pytest_jobs():
            for extra in job.extras:
                with self.subTest(job=job.name, extra=extra):
                    self.assertIn(extra, declared)


class DependencyGateScanTests(unittest.TestCase):
    """Finding the gates, and resolving what each flag requires."""

    def setUp(self) -> None:
        self.tmp_path = scratch(self)

    def test_class_level_and_method_level_gates_are_both_found(self) -> None:
        """At the line of the decorated ``class`` or ``def``, not of the decorator; ``skipIf`` and
        ``expectedFailure`` are no gate."""
        module = write_module(self.tmp_path, 'test_gates.py', """
            import unittest


            @unittest.skipUnless(HAS_FURO, 'furo not installed')
            class Two(unittest.TestCase):
                def test_a(self):
                    pass

                @unittest.skipIf(HAS_FURO, 'furo is installed')
                def test_b(self):
                    pass


            class One(unittest.TestCase):
                @unittest.skipUnless(HAS_FURO, 'furo not installed')
                def test_c(self):
                    pass

                @unittest.expectedFailure
                def test_d(self):
                    pass


            @unittest.skipUnless(HAS_FURO, 'furo not installed')
            def test_it():
                pass
            """)
        self.assertEqual([(gate.flag, gate.lineno, gate.class_name, gate.func_name)
                          for gate in _dependency_gates.module_gates(module, 'test_gates.py')],
                         [('HAS_FURO', 5, 'Two', None), ('HAS_FURO', 16, 'One', 'test_c'),
                          ('HAS_FURO', 25, None, 'test_it')])

    def test_every_shape_a_flag_is_written_in_resolves(self) -> None:
        """A flag resolving to no module could never be a gap, so each shape is read."""
        module = write_module(self.tmp_path, 'test_shapes.py', """
            import importlib
            import importlib.util

            DOCS = ('sphinx', 'furo')


            def _importable(*modules):
                for module in modules:
                    try:
                        importlib.import_module(module)
                    except ImportError:
                        return False
                return True


            def _has_cyaml():
                importlib.import_module('yaml.cyaml')
                return True


            HAS_PLAIN = importlib.util.find_spec('wheel') is not None
            HAS_TUPLE = all(importlib.util.find_spec(n) is not None for n in DOCS)
            HAS_INLINE = all(importlib.util.find_spec(n) is not None for n in ('jinja2', 'yaml'))
            HAS_HELPER_ARGS = _importable('sphinx.ext')
            HAS_HELPER_BODY = _has_cyaml()
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {
            'HAS_PLAIN': frozenset({'wheel'}),
            'HAS_TUPLE': frozenset({'sphinx', 'furo'}),
            'HAS_INLINE': frozenset({'jinja2', 'yaml'}),
            'HAS_HELPER_ARGS': frozenset({'sphinx.ext'}),
            'HAS_HELPER_BODY': frozenset({'yaml.cyaml'}),
        })

    def test_a_negated_probe_is_not_a_requirement(self) -> None:
        """``find_spec('a') and not find_spec('b')`` needs ``a``, and ``b`` absent, as does ``b`` compared ``is None``
        or ``== None`` on either side; a ``not`` over a comparison negates it again (#319)."""
        module = write_module(self.tmp_path, 'test_negated.py', """
            import importlib.util

            HAS_PURE = importlib.util.find_spec('yaml') is not None and not importlib.util.find_spec('_yaml')
            HAS_IS = importlib.util.find_spec('yaml') is not None and importlib.util.find_spec('_yaml') is None
            HAS_EQ = importlib.util.find_spec('yaml') != None and importlib.util.find_spec('_yaml') == None
            HAS_LEFT = None is not importlib.util.find_spec('yaml') and None is importlib.util.find_spec('_yaml')
            HAS_NOT_IS = not (importlib.util.find_spec('yaml') is None) and not (
                importlib.util.find_spec('_yaml') is not None)
            HAS_NOT_EQ = not (importlib.util.find_spec('yaml') == None) and not (
                importlib.util.find_spec('_yaml') != None)
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module),
                         dict.fromkeys(('HAS_PURE', 'HAS_IS', 'HAS_EQ', 'HAS_LEFT', 'HAS_NOT_IS', 'HAS_NOT_EQ'),
                                       frozenset({'yaml'})))

    def test_a_flag_that_asks_about_something_pip_cannot_install_requires_nothing(self) -> None:
        """Which :data:`~tests._dependency_gates.NON_DISTRIBUTION_FLAGS` must then name."""
        module = write_module(self.tmp_path, 'test_bash.py', """
            import shutil

            HAS_BASH = shutil.which('bash') is not None
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_BASH': frozenset()})

    def test_a_flag_gated_where_it_is_not_defined_resolves_through_the_import(self) -> None:
        requirements = _dependency_gates.flag_requirements()
        self.assertEqual(requirements[('tests/project/test_bump_version.py', 'HAS_YAML')], frozenset({'yaml'}))

    def test_one_flag_name_may_mean_two_things_and_is_resolved_per_module(self) -> None:
        gate = """
            import importlib.util
            import unittest

            HAS_X = importlib.util.find_spec({name!r}) is not None


            @unittest.skipUnless(HAS_X, 'not installed')
            class Tests(unittest.TestCase):
                pass
            """
        suite(self, {'test_a.py': gate.format(name='yaml'), 'test_b.py': gate.format(name='furo')})
        requirements = _dependency_gates.flag_requirements()
        self.assertEqual(requirements[('tests/test_a.py', 'HAS_X')], frozenset({'yaml'}))
        self.assertEqual(requirements[('tests/test_b.py', 'HAS_X')], frozenset({'furo'}))

    def test_a_flag_read_through_its_module_resolves_through_the_import(self) -> None:
        """``_helpers.HAS_YAML`` is a gate on ``HAS_YAML``, read from the module ``_helpers`` names."""
        suite(self, SHAPES)
        (attribute,) = [gate for gate in _dependency_gates.gated_scopes() if gate.flag == 'HAS_YAML']
        self.assertEqual((attribute.module, attribute.via), ('tests/test_shapes.py', '_helpers'))
        self.assertEqual(_dependency_gates.flag_requirements()[('tests/test_shapes.py', 'HAS_YAML')],
                         frozenset({'yaml'}))

    def test_a_module_bound_by_import_as_resolves_too(self) -> None:
        """``import tests._helpers as _helpers`` binds the module as ``from tests import _helpers`` does."""
        shapes = {**SHAPES, 'test_shapes.py': SHAPES['test_shapes.py'].replace(
            'from tests import _helpers', 'import tests._helpers as _helpers')}
        suite(self, shapes)
        (attribute,) = [gate for gate in _dependency_gates.gated_scopes() if gate.flag == 'HAS_YAML']
        self.assertEqual((attribute.module, attribute.via), ('tests/test_shapes.py', '_helpers'))
        self.assertEqual(_dependency_gates.flag_requirements()[('tests/test_shapes.py', 'HAS_YAML')],
                         frozenset({'yaml'}))

    def test_a_flag_read_through_its_module_and_defined_beside_it_is_refused(self) -> None:
        suite(self, {**SHAPES, 'test_shapes.py': SHAPES['test_shapes.py'] + '\n        HAS_YAML = False\n'})
        with self.assertRaisesRegex(AssertionError, 'Rename one of them'):
            _dependency_gates.flag_requirements()

    def test_an_inline_probe_is_a_gate_named_by_its_source(self) -> None:
        """A condition that probes a module itself gates on it; one that probes nothing does not."""
        module = write_module(self.tmp_path, 'test_inline.py', """
            import importlib.util
            import os
            import unittest


            class Tests(unittest.TestCase):
                @unittest.skipUnless(importlib.util.find_spec('furo') is not None, 'furo not installed')
                def test_a(self):
                    pass

                @unittest.skipUnless(os.name == 'posix', 'POSIX only')
                def test_b(self):
                    pass
            """)
        self.assertEqual([(gate.flag, gate.func_name) for gate in _dependency_gates.module_gates(module)],
                         [(INLINE, 'test_a')])
        self.assertEqual(_dependency_gates.module_inline_requirements(module), {INLINE: frozenset({'furo'})})

    def test_an_or_of_probes_needs_one_side(self) -> None:
        """``find_spec('furo') or find_spec('yaml')`` runs on either; a side probing nothing voids it."""
        module = write_module(self.tmp_path, 'test_either.py', """
            import importlib.util
            import os
            import unittest


            class Tests(unittest.TestCase):
                @unittest.skipUnless(importlib.util.find_spec('furo') or importlib.util.find_spec('yaml'),
                                     'neither furo nor PyYAML is installed')
                def test_a(self):
                    pass

                @unittest.skipUnless(importlib.util.find_spec('furo') or os.name == 'nt', 'no furo')
                def test_b(self):
                    pass
            """)
        self.assertEqual(_dependency_gates.module_flag_alternatives(module),
                         {EITHER: (frozenset({'furo'}), frozenset({'yaml'}))})

    def test_each_gate_shape_goes_dark_without_its_extra(self) -> None:
        """A flag read through its module, an inline probe, and an ``or`` only without either side."""
        suite(self, SHAPES)
        for extras, dark in (('test', {INLINE: ('furo',)}), ('docs', {'HAS_YAML': ('yaml',)}), ('test,docs', {})):
            with self.subTest(extras=extras):
                gaps = _dependency_gates.dependency_gate_gaps(one_job(self, extras))
                self.assertEqual({gap.flag: gap.missing for gap in gaps}, dark)

        doctored_pyproject(self, '\n    "PyYAML",\n', '\n')
        missing = {gap.flag: gap.missing for gap in _dependency_gates.dependency_gate_gaps(one_job(self, 'test'))}
        self.assertEqual(missing, {'HAS_YAML': ('yaml',), INLINE: ('furo',), EITHER: ('furo', 'yaml')})

    def test_a_gap_is_found_in_each_spelling_and_behind_any_gate_passed_over(self) -> None:
        """A bare ``find_spec``, a module imported under an alias, an ``and`` needing both sides, a job selecting one
        file or no path, and gates before them the job does not reach or no distribution satisfies; each gate is
        located by its class or its function alone."""
        suite(self, {
            'other/test_unreached.py': """
                import importlib.util
                import unittest

                HAS_SKIPPED = importlib.util.find_spec('yaml') is not None


                @unittest.skipUnless(HAS_SKIPPED, 'no PyYAML')
                class Unreached(unittest.TestCase):
                    pass
                """,
            '_helpers.py': """
                from importlib.util import find_spec

                HAS_FURO = find_spec('furo') is not None
                HAS_BOTH = find_spec('furo') is not None and find_spec('yaml') is not None
                """,
            'test_spelling.py': """
                import unittest

                from tests import _helpers as helpers


                @unittest.skipUnless(helpers.HAS_FURO, 'no furo')
                class Bare(unittest.TestCase):
                    pass


                @unittest.skipUnless(helpers.HAS_BOTH, 'not both')
                class Both(unittest.TestCase):
                    pass


                @unittest.skipUnless(helpers.HAS_FURO, 'no furo')
                def test_bare():
                    pass
                """,
        })
        for selected, standing in (('tests/test_spelling.py', {}), ('', {'HAS_SKIPPED': 'stood in for this test'})):
            with self.subTest(selected=selected), mock.patch.dict(_dependency_gates.NON_DISTRIBUTION_FLAGS, standing):
                path = one_job(self, 'test')
                path.write_text(path.read_text(encoding='utf-8').replace('pytest tests ', f'pytest {selected} '),
                                encoding='utf-8')
                gaps = {gap.flag: gap for gap in _dependency_gates.dependency_gate_gaps(path)}
                self.assertEqual({flag: gap.missing for flag, gap in gaps.items()},
                                 {'HAS_FURO': ('furo',), 'HAS_BOTH': ('furo',)})
                self.assertRegex(_dependency_gates.describe_gap(gaps['HAS_FURO']),
                                 r'\n    tests/test_spelling\.py:\d+ Bare\n    tests/test_spelling\.py:\d+ test_bare$')

    def test_a_gap_is_found_through_a_probe_compared_with_none(self) -> None:
        """A side compared ``is None`` needs its module absent, so the gap names only the other side and no provider
        is looked up for it; a ``not`` over ``== None`` needs its module, so it is a gap (#319)."""
        suite(self, {
            '_helpers.py': """
                from importlib.util import find_spec

                HAS_PURE = find_spec('furo') is not None and find_spec('_yaml') is None
                HAS_PRESENT = not (find_spec('furo') == None)
                """,
            'test_inverted.py': """
                import unittest

                from tests import _helpers


                @unittest.skipUnless(_helpers.HAS_PURE, 'no furo, or libyaml is installed')
                class Pure(unittest.TestCase):
                    pass


                @unittest.skipUnless(_helpers.HAS_PRESENT, 'no furo')
                class Present(unittest.TestCase):
                    pass
                """,
        })
        gaps = {gap.flag: gap for gap in _dependency_gates.dependency_gate_gaps(one_job(self, 'test'))}
        self.assertEqual({flag: gap.missing for flag, gap in gaps.items()},
                         {'HAS_PURE': ('furo',), 'HAS_PRESENT': ('furo',)})
        self.assertRegex(_dependency_gates.describe_gap(gaps['HAS_PRESENT']),
                         r'\n    tests/test_inverted\.py:\d+ Present$')

    def test_the_suite_gates_its_optional_dependencies_visibly(self) -> None:
        """#238: each a ``skipUnless``, since a ``skipIf`` or a skip in a test's body is invisible to the scan."""
        seen = {(gate.module, gate.class_name, gate.func_name, gate.flag)
                for gate in _dependency_gates.gated_scopes()}
        self.assertLessEqual({
            ('tests/project/test_bump_version.py', 'CitationDateTests', 'test_the_rewritten_fields_load_as_strings',
             'HAS_YAML'),
            ('tests/project/test_docs_footer_github_unit.py', 'TestTheConf', 'test_the_mark_is_furos', 'HAS_FURO'),
            ('tests/project/test_docs_footer_github_unit.py', 'TestTheRender', None, 'HAS_FURO'),
            ('tests/project/test_pages_versions.py', 'TestTheSwitch', None, 'HAS_JINJA2'),
            ('tests/project/test_wheel_rename.py', 'TestTheTag', None, 'HAS_WHEEL'),
        }, seen)

    def test_the_suite_scan_only_looks_at_modules_pytest_collects(self) -> None:
        """A gate in a helper module gates nothing, since nothing collects it."""
        modules = {gate.module for gate in _dependency_gates.gated_scopes()}
        self.assertTrue(modules)
        for module in sorted(modules):
            with self.subTest(module=module):
                self.assertTrue(pathlib.PurePosixPath(module).name.startswith('test_'))


class DependencyGateSelectionTests(unittest.TestCase):
    """Which pytest jobs there are, what each installs, and which gates each reaches."""

    def setUp(self) -> None:
        workflow()

    def test_each_job_is_read_as_it_runs(self) -> None:
        """A new pytest job, install line or selection fails here rather than being guessed at."""
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs()}, JOBS)

    def test_only_the_jobs_that_run_pytest_are_considered(self) -> None:
        """``docs`` installs a project and ``changelog`` runs a script; neither runs pytest."""
        sections = _dependency_gates.job_sections(_dependency_gates.WORKFLOW.read_text(encoding='utf-8'))
        self.assertLessEqual({'docs', 'changelog'}, set(sections))
        self.assertFalse({'docs', 'changelog'} & {job.name for job in _dependency_gates.pytest_jobs()})

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_the_job_slices_are_the_workflows_jobs(self) -> None:
        sections = _dependency_gates.job_sections(_dependency_gates.WORKFLOW.read_text(encoding='utf-8'))
        self.assertEqual(list(sections), list(_workflows.load(_dependency_gates.WORKFLOW.name)['jobs']))

    def test_a_comment_does_not_change_the_selection(self) -> None:
        gate = '        run: python util/cap_file_size.py python -m pytest tests -p no:cacheprovider\n'
        doctored = doctored_workflow(self, gate, '        # python -m pytest tests --ignore=tests/project\n' + gate)
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(doctored)}, JOBS)

    def test_a_job_whose_pytest_step_is_renamed_is_still_read(self) -> None:
        """The step is found by what it runs, not by what it is called."""
        doctored = doctored_workflow(self, '- name: Run the project pins', '- name: Pin the project')
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(doctored)}, JOBS)

    def test_two_install_lines_in_one_pytest_job_are_refused(self) -> None:
        doctored = doctored_workflow(self, "python -m pip install -e '.[test,docs]'",
                                     "python -m pip install -e '.[test,docs]'\n"
                                     "          python -m pip install -e '.[test]'")
        with self.assertRaisesRegex(AssertionError, "'project-tests' job runs pytest but has 2 install lines"):
            _dependency_gates.pytest_jobs(doctored)

    def test_two_pytest_steps_in_one_job_are_refused(self) -> None:
        doctored = doctored_workflow(self, '      - name: Run the project pins',
                                     '      - name: Run one pin first\n'
                                     '        run: python -m pytest tests/project/test_bump_version.py\n'
                                     '\n'
                                     '      - name: Run the project pins')
        with self.assertRaisesRegex(AssertionError, 'in 2 of its steps'):
            _dependency_gates.pytest_jobs(doctored)

    def test_a_selection_it_cannot_read_is_refused(self) -> None:
        for option in ('-k switch', '--deselect tests/project/test_bump_version.py',
                       'tests/project/test_bump_version.py::CitationDateTests'):
            with self.subTest(option=option):
                doctored = doctored_workflow(self, 'set -- tests/project\n', f'set -- tests/project {option}\n')
                with self.assertRaisesRegex(AssertionError, "'project-tests' job selects tests with"):
                    _dependency_gates.pytest_jobs(doctored)

    def test_each_job_reaches_what_it_collects(self) -> None:
        """An ignored path is a path, not a prefix: ``tests/projector`` is not under ``tests/project``.

        ``test`` leaves out the project pins alone, and ``project-tests`` runs all of
        :file:`tests/project` on a docs-only diff (#252).

        """
        cases = {
            ('test', 'tests/test_json_unit.py'): True,
            ('test', 'tests/projector/test_x.py'): True,
            ('test', 'tests/project/test_bump_version.py'): False,
            ('test', 'tests/project/test_milestone.py'): True,
            ('project-tests', 'tests/project/test_bump_version.py'): True,
            ('project-tests', 'tests/project/test_milestone.py'): True,
            ('project-tests', 'tests/test_json_unit.py'): False,
            ('gate', 'tests/project/test_bump_version.py'): True,
            ('gate', 'tests/test_json_unit.py'): True,
            ('sdist-tests', 'tests/project/test_bump_version.py'): True,
        }
        for (job, module), expected in cases.items():
            with self.subTest(job=job, module=module):
                self.assertIs(_dependency_gates.job_reaches(JOBS[job], Gate('HAS_YAML', module, 1, 'Tests', None)),
                              expected)


class DependencyGateCoverageTests(unittest.TestCase):
    """The guard, and the checks that keep its tables honest."""

    def setUp(self) -> None:
        workflow()

    def test_every_gate_a_job_reaches_has_its_dependency_installed(self) -> None:
        """Bar the gaps an exclusion names, by flag and by job, so one job's excuse covers no other."""
        exclusions = _dependency_gates.DEPENDENCY_GATE_EXCLUSIONS
        unexplained = [gap for gap in _dependency_gates.dependency_gate_gaps()
                       if gap.flag not in exclusions or gap.job not in exclusions[gap.flag].dark]
        self.assertEqual(unexplained, [], '\n\n'.join(map(_dependency_gates.describe_gap, unexplained)))

    def test_the_docs_gates_run_in_project_tests_and_gate(self) -> None:
        """#238: which jobs reach them is checked too, since no gap also holds where none does."""
        reaching = {(gate.flag, job.name) for job in _dependency_gates.pytest_jobs()
                    for gate in _dependency_gates.gated_scopes()
                    if gate.flag in ('HAS_FURO', 'HAS_JINJA2') and _dependency_gates.job_reaches(job, gate)}
        self.assertEqual({job for _, job in reaching}, {'project-tests', 'gate', 'sdist-tests'})
        gaps = {(gap.flag, gap.job) for gap in _dependency_gates.dependency_gate_gaps()}
        self.assertEqual(gaps & reaching, {('HAS_FURO', 'sdist-tests'), ('HAS_JINJA2', 'sdist-tests')})

    def test_each_exclusion_still_describes_a_gap_that_is_really_there(self) -> None:
        """Exactly, so an entry outliving its gap fails rather than hiding the next one."""
        derived = {}  # type: dict[str, dict[str, tuple[str, ...]]]
        for gap in _dependency_gates.dependency_gate_gaps():
            derived.setdefault(gap.flag, {})[gap.job] = gap.missing
        for flag, exclusion in sorted(_dependency_gates.DEPENDENCY_GATE_EXCLUSIONS.items()):
            with self.subTest(flag=flag):
                self.assertIn(flag, derived, f'{flag} is excluded but has no gap, so delete the entry')
                self.assertEqual(dict(exclusion.dark), derived[flag])

    def test_each_exclusion_gives_a_reason_worth_reading(self) -> None:
        for flag, exclusion in sorted(_dependency_gates.DEPENDENCY_GATE_EXCLUSIONS.items()):
            with self.subTest(flag=flag):
                self.assertGreater(len(exclusion.reason), 120)
                self.assertRegex(exclusion.reason, r'#\d+')

    def test_every_gated_flag_is_classified(self) -> None:
        """It resolves to mapped modules, or is a non-distribution flag; an unresolved one could never be a gap."""
        requirements = _dependency_gates.flag_requirements()
        gates = _dependency_gates.gated_scopes()
        self.assertTrue(gates, 'the gate scan found nothing')
        for gate in gates:
            with self.subTest(flag=gate.flag, module=gate.module, line=gate.lineno):
                if gate.flag in _dependency_gates.NON_DISTRIBUTION_FLAGS:
                    continue
                modules = requirements.get((gate.module, gate.flag))
                self.assertTrue(modules, f'{gate.module}:{gate.lineno} gates on {gate.flag}, which this scan '
                                         f'cannot resolve: teach tests._dependency_gates its shape, or name it '
                                         f'in NON_DISTRIBUTION_FLAGS')
                for module in sorted(modules or ()):
                    self.assertIn(module.partition('.')[0], _dependency_gates.MODULE_PROVIDERS)

    def test_no_provider_mapping_or_exclusion_is_vestigial(self) -> None:
        requirements = _dependency_gates.flag_requirements()
        gated = {gate.flag for gate in _dependency_gates.gated_scopes()}
        needed = {module.partition('.')[0]
                  for (_, flag), modules in requirements.items() if flag in gated for module in modules}
        self.assertEqual(set(_dependency_gates.MODULE_PROVIDERS), needed)
        self.assertLessEqual(set(_dependency_gates.NON_DISTRIBUTION_FLAGS), gated)
        self.assertFalse(set(_dependency_gates.NON_DISTRIBUTION_FLAGS)
                         & set(_dependency_gates.DEPENDENCY_GATE_EXCLUSIONS))


class DependencyGateFalsifiabilityTests(unittest.TestCase):
    """Break an input on a copy, and watch the guard fire."""

    def setUp(self) -> None:
        workflow()

    def test_removing_docs_from_project_tests_is_caught(self) -> None:
        """#238's own defect: ``project-tests`` installing ``test`` alone."""
        pins = '\n\n      - name: Run the project pins'
        doctored = doctored_workflow(self, f"python -m pip install -e '.[test,docs]'{pins}",
                                     f"python -m pip install -e '.[test]'{pins}")
        gaps = {(gap.flag, gap.job): gap for gap in _dependency_gates.dependency_gate_gaps(doctored)}
        self.assertEqual({key for key in gaps if key[1] == 'project-tests'},
                         {('HAS_FURO', 'project-tests'), ('HAS_JINJA2', 'project-tests'),
                          ('HAS_SPHINX', 'project-tests')})
        self.assertEqual(gaps[('HAS_FURO', 'project-tests')].missing, ('furo', 'sphinx'))
        jinja2 = gaps[('HAS_JINJA2', 'project-tests')]
        self.assertEqual(jinja2.missing, ('jinja2',))
        self.assertEqual({gate.module for gate in jinja2.gates}, {'tests/project/test_pages_versions.py'})
        message = _dependency_gates.describe_gap(jinja2)
        for part in ("the 'project-tests' job", 'jinja2', "['docs']", 'tests/project/test_pages_versions.py:',
                     'TestTheSwitch'):
            with self.subTest(part=part):
                self.assertIn(part, message)

    def test_removing_pyyaml_from_the_test_extra_is_caught(self) -> None:
        doctored_pyproject(self, '\n    "PyYAML",\n', '\n')
        gaps = {gap.job for gap in _dependency_gates.dependency_gate_gaps() if gap.flag == 'HAS_YAML'}
        self.assertEqual(gaps, {'project-tests', 'gate', 'sdist-tests'})


class DependencyGateDegradationTests(unittest.TestCase):
    """A module the scan cannot read stays quiet, since pytest reports it; a
    :file:`pyproject.toml` or workflow it cannot read fails, since the guard would
    reason about extras or jobs it never found."""

    def setUp(self) -> None:
        self.tmp_path = scratch(self)

    def test_an_unparseable_module_is_skipped_rather_than_crashing_the_scan(self) -> None:
        module = write_module(self.tmp_path, 'test_broken.py', """
            @unittest.skipUnless(HAS_FURO,
            class Tests(:
            """)
        self.assertEqual(_dependency_gates.module_gates(module), ())
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {})

    def test_a_missing_module_is_skipped_too(self) -> None:
        absent = self.tmp_path / 'test_absent.py'
        self.assertEqual(_dependency_gates.module_gates(absent), ())
        self.assertEqual(_dependency_gates.module_flag_requirements(absent), {})

    def test_an_unrecognised_flag_shape_resolves_to_nothing(self) -> None:
        """Which :meth:`DependencyGateCoverageTests.test_every_gated_flag_is_classified` makes a failure."""
        module = write_module(self.tmp_path, 'test_odd.py', """
            HAS_ODD = (lambda name: True)('furo')
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_ODD': frozenset()})

    def test_a_requirement_string_that_cannot_be_split_matches_nothing(self) -> None:
        for text in ('', '  ', '[weird]'):
            with self.subTest(requirement=text):
                self.assertFalse(_dependency_gates.provided_by((_dependency_gates.requirement_key(text),), 'furo'))

    def test_a_pyproject_without_the_table_being_read_fails_loudly(self) -> None:
        for text, table in (('[build-system]\nrequires = [ "setuptools" ]\n', 'project'),
                            ('[project]\nname = "x"\n\n[project.optional-dependencies]\n', 'dependencies')):
            with self.subTest(table=table):
                fresh(self)
                broken = self.tmp_path / 'pyproject.toml'
                broken.write_text(text, encoding='utf-8')
                with mock.patch.object(_dependency_gates, 'PYPROJECT', broken):
                    with self.assertRaisesRegex(AssertionError, table):
                        _dependency_gates.declared_requirements()

    def test_a_workflow_with_no_jobs_block_fails_loudly(self) -> None:
        with self.assertRaisesRegex(AssertionError, 'jobs'):
            _dependency_gates.job_sections('name: Unit Tests\non:\n  push:\n')

    def test_a_flag_no_extra_could_satisfy_is_not_reported_as_a_gap(self) -> None:
        """:data:`~tests._dependency_gates.NON_DISTRIBUTION_FLAGS`, with a real gap standing in."""
        workflow()
        self.assertIn('HAS_JINJA2', {gap.flag for gap in _dependency_gates.dependency_gate_gaps()})
        with mock.patch.dict(_dependency_gates.NON_DISTRIBUTION_FLAGS, {'HAS_JINJA2': 'stood in for this test'}):
            self.assertNotIn('HAS_JINJA2', {gap.flag for gap in _dependency_gates.dependency_gate_gaps()})

    def test_an_unmapped_module_names_itself_and_the_table_to_add_it_to(self) -> None:
        for resolve in (_dependency_gates.extras_providing,
                        _dependency_gates._top_level_providers):  # pylint: disable=protected-access
            with self.subTest(resolve=resolve.__name__):
                with self.assertRaises(AssertionError) as caught:
                    resolve('nosuchtheme.templates')
                message = str(caught.exception)
                for part in ("'nosuchtheme.templates'", "'nosuchtheme'", 'MODULE_PROVIDERS',
                             'DEPENDENCY_GATE_EXCLUSIONS', 'NON_DISTRIBUTION_FLAGS'):
                    self.assertIn(part, message)

    def test_a_dotted_module_resolves_through_its_top_level_package(self) -> None:
        self.assertEqual(_dependency_gates.extras_providing('yaml.cyaml'), frozenset({'test'}))
        self.assertEqual(_dependency_gates.extras_providing('jinja2.sandbox'), frozenset({'docs'}))


if __name__ == '__main__':
    unittest.main()
