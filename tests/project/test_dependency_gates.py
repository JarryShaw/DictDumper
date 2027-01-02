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

import ast
import functools
import itertools
import pathlib
import re
import subprocess
import sys
import sysconfig
import tempfile
import textwrap
import threading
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
#: The lru-cached readers, each swapped for an empty cache around a test that doctors an input, as :func:`fresh`
#: clears the scans of ``_SCANS``, which read the other modules at their root too, at every root but the
#: repository's, which no test writes. ``_parsed`` is keyed by the source it parses, and ``_BINDINGS``,
#: ``_ALIASES`` and ``_TOPS`` by a tree no reader changes, so they are never stale and are left out.
CACHED = ('declared_requirements', 'extras_providing', '_suite_readings', 'flag_requirements',
          'flag_alternatives', 'gated_scopes', '_repository_owners', '_repository_writes', '_imported_sources',
          '_own_writes', '_self_set', '_set_on', '_spellings', '_patcher_free', '_def_names', '_getattr_bound')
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
#: A module opening with ``header`` that defines ``HAS_X`` as ``condition`` and gates a test on it inline.
GATED = '''
import unittest
{header}


HAS_X = {condition}


class Tests(unittest.TestCase):
    @unittest.skipUnless({condition}, 'skip')
    def test_it(self):
        pass
'''


def workflow() -> None:
    """Skip the caller where the workflow is missing, as the source distribution leaves it out."""
    if not _dependency_gates.WORKFLOW.is_file():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')


def scratch(case: unittest.TestCase) -> pathlib.Path:
    return pathlib.Path(case.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-238-')))


def write_module(directory: pathlib.Path, name: str, source: str) -> pathlib.Path:
    """``source``, dedented and without its leading newline, so its line numbers read off the literal."""
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source).lstrip('\n'), encoding='utf-8')
    return path


def emptied(case: unittest.TestCase, name: str) -> None:
    """Swap reader ``name`` of :data:`CACHED` for an empty cache of its size until ``case`` ends."""
    cached = getattr(_dependency_gates, name)
    empty = functools.lru_cache(maxsize=cached.cache_info().maxsize)(cached.__wrapped__)
    case.enterContext(mock.patch.object(_dependency_gates, name, empty))


def fresh(case: unittest.TestCase) -> None:
    """Swap each reader of :data:`CACHED` for an empty cache of its size until ``case`` ends, and clear the scans of
    ``_SCANS`` at every root but the repository's now and once it ends, so a doctored input neither reads stale nor
    leaks; called again, it empties them again. Each reader's own cache, the suite's scan among it, is back once
    ``case`` ends: clearing it instead throws that scan away, and the next test reading the suite scans it again
    (JarryShaw/PyPCAPKit#4418)."""
    def prune() -> None:
        for scans in _dependency_gates._SCANS.values():
            for key in [key for key in scans if key[1] != _workflows.ROOT]:
                del scans[key]

    prune()
    case.addCleanup(prune)
    # Each by name: the gate scan reads a patch by a name it cannot spell as one of any name here, the flags this
    # module imports among them, which it then cannot resolve.
    emptied(case, 'declared_requirements')
    emptied(case, 'extras_providing')
    emptied(case, '_suite_readings')
    emptied(case, 'flag_requirements')
    emptied(case, 'flag_alternatives')
    emptied(case, 'gated_scopes')
    emptied(case, '_repository_owners')
    emptied(case, '_repository_writes')
    emptied(case, '_imported_sources')
    emptied(case, '_own_writes')
    emptied(case, '_self_set')
    emptied(case, '_set_on')
    emptied(case, '_spellings')
    emptied(case, '_patcher_free')
    emptied(case, '_def_names')
    emptied(case, '_getattr_bound')


def patch(case: unittest.TestCase, name: str, value: object) -> None:
    case.enterContext(mock.patch.object(_dependency_gates, name, value))


def suite(case: unittest.TestCase, files: dict[str, str]) -> pathlib.Path:
    """A scratch repository whose ``tests/`` holds ``files``, read in place of the suite until ``case`` ends."""
    root = scratch(case)
    for name, source in files.items():
        write_module(root / 'tests', name, source)
    fresh(case)
    patch(case, 'ROOT', root)
    patch(case, 'TESTS', root / 'tests')
    return root


def imported(case: unittest.TestCase, root: pathlib.Path) -> str:
    """What ``N`` of ``tests/test_read.py`` under ``root``, a :func:`suite`, holds once a fresh interpreter imports it,
    ``tests`` made a package for it."""
    (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
    code = 'import sys\nsys.path.insert(0, sys.argv[1])\nimport tests.test_read\nprint(tests.test_read.N)\n'
    run = subprocess.run([sys.executable, '-I', '-c', code, str(root)], capture_output=True, check=False, text=True,
                         timeout=120)
    case.assertEqual(run.returncode, 0, run.stderr)
    return run.stdout.strip()


def doctored_workflow(case: unittest.TestCase, old: str, new: str) -> pathlib.Path:
    """A copy of the workflow with ``old``, which must still be there, replaced by ``new`` once."""
    text = _dependency_gates.WORKFLOW.read_text(encoding='utf-8')
    case.assertIn(old, text, f'{old!r} is no longer in the workflow')
    path = scratch(case) / 'unit-tests.yml'
    path.write_text(text.replace(old, new, 1), encoding='utf-8')
    return path


def doctored_pyproject(case: unittest.TestCase, old: str, new: str) -> None:
    """Read a copy of :file:`pyproject.toml` with ``old`` replaced by ``new`` once, until ``case`` ends."""
    text = _dependency_gates.PYPROJECT.read_text(encoding='utf-8')
    case.assertIn(old, text, f'{old!r} is no longer in pyproject.toml')
    path = scratch(case) / 'pyproject.toml'
    path.write_text(text.replace(old, new, 1), encoding='utf-8')
    fresh(case)
    patch(case, 'PYPROJECT', path)


def one_job(case: unittest.TestCase, extras: str) -> pathlib.Path:
    path = scratch(case) / 'unit-tests.yml'
    path.write_text(ONE_JOB.format(extras=extras), encoding='utf-8')
    return path


def readings(case: unittest.TestCase, header: str,
             condition: str) -> tuple[frozenset[str], frozenset[str] | None]:
    """What ``condition`` requires as the flag and as the inline gate of :data:`GATED`; :data:`None` for the
    inline one where it probes nothing and so is no gate."""
    module = write_module(scratch(case), 'test_read.py', GATED.format(header=header, condition=condition))
    flags = _dependency_gates.module_flag_requirements(module)
    inline = _dependency_gates.module_inline_requirements(module)
    case.assertLessEqual(set(inline), {condition})
    return flags['HAS_X'], inline.get(condition)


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
        """``[build-system] requires`` holds ``setuptools``; ``[project] dependencies``, the backports (#639)."""
        self.assertEqual([(found.name, found.marker) for found in
                          _dependency_gates.declared_requirements()[_dependency_gates.CORE]],
                         [('typing-extensions', "python_version < '3.11'"),
                          ('backports-zoneinfo', "python_version < '3.9'")])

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
        """A flag resolving to no module could never be a gap, so each shape is read, a helper calling itself
        among them."""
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


            def _has_all(*modules):
                if not modules:
                    return True
                return importlib.util.find_spec(modules[0]) is not None and _has_all(*modules[1:])


            HAS_PLAIN = importlib.util.find_spec('wheel') is not None
            HAS_TUPLE = all(importlib.util.find_spec(n) is not None for n in DOCS)
            HAS_INLINE = all(importlib.util.find_spec(n) is not None for n in ('jinja2', 'yaml'))
            HAS_HELPER_ARGS = _importable('sphinx.ext')
            HAS_HELPER_BODY = _has_cyaml()
            HAS_RECURSIVE = _has_all('wheel', 'yaml')
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {
            'HAS_PLAIN': frozenset({'wheel'}),
            'HAS_TUPLE': frozenset({'sphinx', 'furo'}),
            'HAS_INLINE': frozenset({'jinja2', 'yaml'}),
            'HAS_HELPER_ARGS': frozenset({'sphinx.ext'}),
            'HAS_HELPER_BODY': frozenset({'yaml.cyaml'}),
            'HAS_RECURSIVE': frozenset({'wheel', 'yaml'}),
        })

    def test_a_helper_reads_each_parameter_from_its_argument_or_its_default(self) -> None:
        """A helper's parameter holds what the call passes it, by position or by keyword, else its default, for a
        ``def`` and a ``lambda`` and each kind of parameter, a module-level name's string too, read in the module; a
        local holds what its one plain assignment in the helper binds it to, in a branch too, since a read before it
        raises; a probe reads its ``name=`` as well, as a flag and inline. A parameter a ``*`` or ``**`` argument may
        fill holds nothing, as one passed nothing and without a default does, and no ``*args``, ``**kwargs``, local
        bound twice, loop or comprehension variable, nor a module-level name bound twice, holds the string a
        module-level name of its own was bound to, so its inline gate requires no module it can name, which
        :meth:`DependencyGateCoverageTests.test_every_gated_flag_is_classified` refuses as it does such a flag
        (#319)."""
        probe = 'from importlib.util import find_spec'
        resolved = {
            **{f'a {form} default, {kind}': (f'{probe}\n{helper.format(parameters)}', 'has()', {'furo'})
               for form, helper in (('def', '\n\ndef has({}):\n    return find_spec(n) is not None'),
                                    ('lambda', 'has = lambda {}: find_spec(n) is not None'))
               for kind, parameters in (('positional', "n='furo'"), ('positional-only', "n='furo', /"),
                                        ('keyword-only', "*, n='furo'"))},
            'a default bound to a module-level name': (f"{probe}\nFURO = 'furo'\n"
                                                       'has = lambda n=FURO: bool(find_spec(n))', 'has()', {'furo'}),
            'a module-level name': (f"{probe}\nFURO = 'furo'", 'find_spec(FURO) is not None', {'furo'}),
            'a parameter hiding a module-level name': (f"{probe}\nn = 'yaml'\n"
                                                       "has = lambda n='furo': bool(find_spec(n))", 'has()', {'furo'}),
            'a keyword in place of the default': (f"{probe}\nhas = lambda *, n='furo': bool(find_spec(n))",
                                                  "has(n='yaml')", {'yaml'}),
            'a parameter before a defaulted one': (f"{probe}\n\n\ndef has(a, n='furo'):\n"
                                                   '    return find_spec(n) is not None', 'has(1)', {'furo'}),
            'a local': (f"{probe}\n\n\ndef has():\n    name = 'furo'\n    return find_spec(name) is not None",
                        'has()', {'furo'}),
            'a local bound once, in a branch, beside a module-level name of its own': (
                f"{probe}\nFURO = 'furo'\n\n\ndef has():\n    if compute():\n        FURO = 'yaml'\n"
                '    return find_spec(FURO) is not None', 'has()', {'yaml'}),
            'a def called by keyword': (f'{probe}\n\n\ndef has(n):\n    return find_spec(n) is not None',
                                        "has(n='furo')", {'furo'}),
            'a lambda called by keyword': (f'{probe}\nhas = lambda n: bool(find_spec(n))', "has(n='furo')", {'furo'}),
            'a parameter passed on to another helper': (f'{probe}\nhas = lambda n: bool(find_spec(n))\n'
                                                        "docs = lambda m='furo': has(m)", 'docs()', {'furo'}),
            'find_spec(name=...)': (probe, "find_spec(name='furo') is not None", {'furo'}),
            'import_module(name=...)': ('from importlib import import_module', "bool(import_module(name='furo'))",
                                        {'furo'}),
        }
        for label, (header, condition, requires) in resolved.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset(requires),) * 2)

        unread = {
            'an argument through *': (f"{probe}\nARGS = ('furo',)\nhas = lambda n='yaml': bool(find_spec(n))",
                                      'has(*ARGS)'),
            'an argument through **': (f"{probe}\nOPTIONS = {{'n': 'furo'}}\nhas = lambda n='yaml': bool(find_spec(n))",
                                       'has(**OPTIONS)'),
            'a parameter passed nothing': (f'{probe}\nhas = lambda n: bool(find_spec(n))', 'has()'),
            'a computed module': (probe, "find_spec('fu' + 'ro') is not None"),
            'a *args beside a module-level name of its own': (f"{probe}\nNAMES = 'furo'\n\n\ndef has(*NAMES):\n"
                                                              '    return find_spec(NAMES[0]) is not None', 'has()'),
            'a **kwargs beside a module-level name of its own': (f"{probe}\nOPTIONS = 'furo'\n\n\n"
                                                                 'def has(**OPTIONS):\n'
                                                                 '    return find_spec(OPTIONS) is not None', 'has()'),
            'a local bound twice beside a module-level name of its own': (
                f"{probe}\nFURO = 'furo'\n\n\ndef has():\n    FURO = 'yaml'\n    if compute():\n"
                "        FURO = 'wheel'\n    return find_spec(FURO) is not None", 'has()'),
            'a loop variable beside a module-level name of its own': (
                f"{probe}\nname = 'furo'\n\n\ndef has(*names):\n    for name in names:\n"
                '        if find_spec(name) is None:\n            return False\n    return True', 'has()'),
            'a comprehension variable beside a module-level name of its own': (
                f"{probe}\nn = 'furo'\n\n\ndef has(*names):\n    return all(find_spec(n) for n in names)", 'has()'),
            'a module-level name rebound to something else': (f"{probe}\nFURO = 'furo'\nFURO = compute()",
                                                              'find_spec(FURO) is not None'),
            'a default bound twice': (f"{probe}\nFURO = 'yaml'\nhas = lambda n=FURO: bool(find_spec(n))\nFURO = 'furo'",
                                      'has()'),
            'a module-level name rebound by unpacking': (f"{probe}\nFURO = 'furo'\nFURO, OTHER = compute()",
                                                         'find_spec(FURO) is not None'),
        }
        for label, (header, condition) in unread.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset(),) * 2)

    def test_a_probe_it_cannot_read_leaves_the_whole_gate_unread(self) -> None:
        """Beside a probe it can read, on either side of an ``and`` or an ``or``, as an element of a tuple it runs
        over, one of a helper's ``*args``, a module beside the ``package`` it is imported from, or one asked to be
        absent, there or in a helper: the flag and the inline gate require nothing and no side suffices, so the gate
        is refused as one probing only what it cannot read is, rather than read as requiring the rest (#319)."""
        helper = 'def has(n):\n    return find_spec(n)'
        cases = {
            'and': (helper, "find_spec('yaml') and has(*['furo'])"),
            'or': (helper, "find_spec('yaml') or has(*['furo'])"),
            'a tuple element': ('', "all(find_spec(n) is not None for n in ('yaml', 'fu' + 'ro'))"),
            'an argument among *args': ('def has(*names):\n    for name in names:\n'
                                        '        if find_spec(name) is None:\n            return False\n'
                                        '    return True', "has('yaml', 'fu' + 'ro')"),
            'a module beside its package': ('', "bool(import_module('.' + 'cyaml', 'yaml'))"),
            'a module asked to be absent': ('', "find_spec('yaml') and not find_spec('fu' + 'ro')"),
            'a module asked to be absent in a helper': (helper, "find_spec('yaml') and not has(*['furo'])"),
        }
        for label, (body, condition) in cases.items():
            with self.subTest(case=label):
                header = f'from importlib import import_module\nfrom importlib.util import find_spec\n\n\n{body}'
                module = write_module(self.tmp_path, 'test_read.py', GATED.format(header=header, condition=condition))
                self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_X': frozenset()})
                self.assertEqual(_dependency_gates.module_inline_requirements(module), {condition: frozenset()})
                self.assertEqual(_dependency_gates.module_flag_alternatives(module), {})

    def test_a_probe_the_module_may_replace_probes_a_module_it_cannot_read(self) -> None:
        """A probe called by a name the module binds twice, or once any way but an import or an assignment of one, by
        a ``def``, a ``class``, an import of something else, a loop, a ``with``, an ``except``, a ``del``, a ``global``
        in a ``def`` or a ``:=``, or by a name or a chain of attributes whose attribute the module may set on what may
        hold it, by a store, ``setattr``, a ``patch`` of any kind, a store or a ``patch.dict`` through a namespace, a
        loop name or what ``exec`` is given, or by a chain a part of which, or a ``__class__`` of what it passes
        through, the module sets so, or where the module sets an attribute of the probe, as its ``__code__``, or of
        ``importlib`` or a module under it, sets any entry of ``sys.modules``, of ``importlib`` and the probed module
        too, changes ``sys.meta_path`` or replaces ``__import__``, each really replacing it, is read as a probe of a
        module this scan cannot read, so the gate is refused. Called by an import of it, a name bound once to one,
        ``getattr`` or a chain off ``importlib`` or a name bound once to it, beside a store or a patch of another
        name, or a store another module makes on ``builtins``, it reads (#319)."""
        probe = ('import builtins\nimport contextlib\nimport importlib\nimport importlib.util\nimport sys\n'
                 "from unittest import mock\nN = 'json'\nM = sys.modules[__name__]\n")
        held = 'from importlib.util import find_spec\n'
        none = 'lambda n: None'
        direct = 'find_spec(N) is not None'
        chain = 'importlib.util.find_spec(N) is not None'
        builtin = {'other.py': f'import builtins\nbuiltins.find_spec = {none}\n'}
        space = f'import types\nNS = types.SimpleNamespace(find_spec={none})\n'
        sub = space + 'class Sub(types.ModuleType):\n    find_spec = property(lambda s: (lambda n: None))\n'
        named = 'from importlib.util import find_spec as fs\n'
        code = 'lambda n, p=None: None'
        importing = ("real = builtins.__import__\n"
                     "fake = lambda name, *a, **k: NS if name == 'importlib.util' else real(name, *a, **k)\n")
        cases = {
            'patch.object of the module': (
                {}, held + f"mock.patch.object(M, 'find_spec', {none}).start()", direct, True),
            'a store on the module': ({}, held + f'M.find_spec = {none}', direct, True),
            'a store through sys.modules': ({}, held + f'sys.modules[__name__].find_spec = {none}', direct, True),
            'a second assignment': ({}, held + f'find_spec = {none}', direct, True),
            'setattr on the module': ({}, held + f"setattr(M, 'find_spec', {none})", direct, True),
            'a globals() item': ({}, held + f"globals()['find_spec'] = {none}", direct, True),
            'a string patch': (
                {}, held + f"mock.patch('tests.test_read.find_spec', {none}).start()", direct, True),
            'patch.object by a loop name': (
                {}, held + f"for hook in ('find_spec',):\n    mock.patch.object(M, hook, {none}).start()", direct,
                True),
            'patch.multiple of the module': ({}, held + f'mock.patch.multiple(M, find_spec={none}).start()', direct,
                                             True),
            'patch.dict of globals()': ({}, held + f"mock.patch.dict(globals(), {{'find_spec': {none}}}).start()",
                                        direct, True),
            "patch.dict of the module's __dict__": (
                {}, held + f"mock.patch.dict(M.__dict__, {{'find_spec': {none}}}).start()", direct, True),
            'what exec is given': ({}, held + f"exec('M.find_spec = {none}')", direct, True),
            'a def': ({}, held + 'def find_spec(n):\n    return None', direct, True),
            'a class': ({}, held + 'class find_spec:\n    def __new__(cls, n):\n        return None', direct, True),
            'an import of something else': ({}, 'from logging import debug as find_spec', direct, True),
            'a loop': ({}, held + f'for find_spec in ({none},):\n    pass', direct, True),
            'a with': ({}, held + f'with contextlib.nullcontext({none}) as find_spec:\n    pass', direct, True),
            'an except, builtins holding another': (
                builtin, held + 'import tests.other\ntry:\n    raise ValueError\nexcept ValueError as find_spec:\n'
                                '    pass', direct, True),
            'a del, builtins holding another': (builtin, held + 'import tests.other\ndel find_spec', direct, True),
            'a global in a def': ({}, held + f'def f():\n    global find_spec\n    find_spec = {none}\n\n\nf()', direct,
                                  True),
            'a :=': ({}, held + f'(find_spec := {none})', direct, True),
            'a store on importlib.util': ({}, f'importlib.util.find_spec = {none}', chain, True),
            'a string patch of importlib.util': (
                {}, f"mock.patch('importlib.util.find_spec', {none}).start()", chain, True),
            'patch.object of importlib.util': (
                {}, f"mock.patch.object(importlib.util, 'find_spec', {none}).start()", chain, True),
            'setattr on importlib.util': ({}, f"setattr(importlib.util, 'find_spec', {none})", chain, True),
            'a store on importlib.util, a getattr of it': (
                {}, f'importlib.util.find_spec = {none}', "getattr(importlib.util, 'find_spec')(N) is not None", True),
            'a store on importlib.util before a from import': (
                {}, f'importlib.util.find_spec = {none}\n' + held, direct, True),
            'a store off a name bound to importlib.util': (
                {}, f'u = importlib.util\nu.find_spec = {none}', 'u.find_spec(N) is not None', True),
            'importlib bound again': ({}, space + 'importlib = types.SimpleNamespace(util=NS)', chain, True),
            'importlib bound by a loop': (
                {}, space + 'for importlib in (types.SimpleNamespace(util=NS),):\n    pass', chain, True),
            'importlib bound by a global in a def': (
                {}, space + 'def f():\n    global importlib\n    importlib = types.SimpleNamespace(util=NS)\n\n\nf()',
                chain, True),
            'a name bound to importlib.util and to another': (
                {}, space + 'u = importlib.util\nu = NS', 'u.find_spec(N) is not None', True),
            'a name bound to importlib.util and by a loop': (
                {}, space + 'u = importlib.util\nfor u in (NS,):\n    pass', 'u.find_spec(N) is not None', True),
            'a store on the module of a name imported as': ({}, named + f'M.fs = {none}', 'fs(N) is not None', True),
            'an object mock on the module of a name imported as': (
                {}, named + f"mock.patch.object(M, 'fs', {none}).start()", 'fs(N) is not None', True),
            'a string target naming a name imported as': (
                {}, named + f"mock.patch('tests.test_read.fs', {none}).start()", 'fs(N) is not None', True),
            'a store of importlib on the module': (
                {}, space + 'M.importlib = types.SimpleNamespace(util=NS)', chain, True),
            'a dict mock of the namespace a string names': (
                {}, f"mock.patch.dict('importlib.util.__dict__', find_spec={none}).start()", chain, True),
            'a store of util on importlib': ({}, space + 'importlib.util = NS', chain, True),
            'setattr of util on importlib': ({}, space + "setattr(importlib, 'util', NS)", chain, True),
            'an object mock of util on importlib': (
                {}, space + "mock.patch.object(importlib, 'util', NS).start()", chain, True),
            'a string target naming importlib.util': (
                {}, space + "mock.patch('importlib.util', NS).start()", chain, True),
            'a multiple mock of util on importlib': (
                {}, space + 'mock.patch.multiple(importlib, util=NS).start()', chain, True),
            'a store of util through sys.modules': ({}, space + "sys.modules['importlib'].util = NS", chain, True),
            'a name bound to importlib.util after a store of util': (
                {}, space + 'importlib.util = NS\nu = importlib.util', 'u.find_spec(N) is not None', True),
            'a store of util, a getattr of it': (
                {}, space + 'importlib.util = NS', "getattr(importlib.util, 'find_spec')(N) is not None", True),
            'a __class__ of importlib.util': ({}, sub + 'importlib.util.__class__ = Sub', chain, True),
            'a __class__ by setattr on a name bound to importlib.util': (
                {}, sub + "u = importlib.util\nsetattr(u, '__class__', Sub)", 'u.find_spec(N) is not None', True),
            'a __class__ through sys.modules, a from import after': (
                {}, sub + "sys.modules['importlib.util'].__class__ = Sub\n" + held, direct, True),
            'an entry of sys.modules, a from import after': (
                {}, space + "sys.modules['importlib.util'] = NS\n" + held, direct, True),
            'an entry of sys.modules it cannot spell': (
                {}, space + "sys.modules[sys.argv[0] and 'importlib.util'] = NS\n" + held, direct, True),
            'sys.modules updated': ({}, space + "sys.modules.update({'importlib.util': NS})\n" + held, direct, True),
            'an item of sys.modules set by its method': (
                {}, space + "sys.modules.__setitem__('importlib.util', NS)\n" + held, direct, True),
            'a dict mock of sys.modules': (
                {}, space + "mock.patch.dict(sys.modules, {'importlib.util': NS}).start()\n" + held, direct, True),
            'an entry of a name bound to sys.modules': (
                {}, space + "mods = sys.modules\nmods['importlib.util'] = NS\n" + held, direct, True),
            '__import__ replaced on builtins': (
                {}, space + importing + 'builtins.__import__ = fake\n' + held, direct, True),
            '__import__ replaced by a string target': (
                {}, space + importing + "mock.patch('builtins.__import__', fake).start()\n" + held, direct, True),
            'the code of the probe replaced': (
                {}, f'importlib.util.find_spec.__code__ = ({code}).__code__', chain, True),
            'the code of the probe replaced by an object mock': (
                {}, f"mock.patch.object(importlib.util.find_spec, '__code__', ({code}).__code__).start()", chain, True),
            'the code of a name bound to the probe replaced': (
                {}, f'f = importlib.util.find_spec\nf.__code__ = ({code}).__code__', chain, True),
            'the code of import_module replaced': (
                {}, f'importlib.import_module.__code__ = ({code}).__code__', 'importlib.import_module(N) is not None',
                True),
            'a helper of importlib.util replaced': (
                {}, 'importlib.util._find_spec = lambda n, p=None, t=None: None', chain, True),
            'the entry of the probed module set to None': ({}, "sys.modules['json'] = None", chain, True),
            'sys.meta_path cleared': ({}, "sys.modules.pop('json', None)\nsys.meta_path.clear()", chain, True),
            "importlib's entry in sys.modules, an import from it after": (
                {}, space + "sys.modules['importlib'] = types.SimpleNamespace(import_module=lambda n: None)\n"
                            'from importlib import import_module', 'import_module(N) is not None', True),
            'an import': ({}, held, direct, False),
            'a name bound once to one': ({}, held + 'probe = find_spec', 'probe(N) is not None', False),
            'a chain off importlib': ({}, '', chain, False),
            'a getattr off importlib.util': ({}, '', "getattr(importlib.util, 'find_spec')(N) is not None", False),
            'a chain off a name bound to importlib.util': (
                {}, 'u = importlib.util', 'u.find_spec(N) is not None', False),
            'a store of another name on the module': ({}, held + 'M.other = 1', direct, False),
            'patch.object of another name on the module': (
                {}, held + "mock.patch.object(M, 'other', 1, create=True).start()", direct, False),
            'patch.multiple of another name on the module': (
                {}, held + 'mock.patch.multiple(M, other=1, create=True).start()', direct, False),
            'a string patch of another module': ({}, held + "mock.patch('os.sep', '/').start()", direct, False),
            'a store another module makes on builtins': (builtin, held + 'import tests.other', direct, False),
        }
        check = ('import importlib.util\nimport sys\nsys.path.insert(0, sys.argv[1])\n'
                 "real = importlib.util.find_spec('json') is not None\nimport tests.test_read as m\n"
                 'print(m.HAS_X is real)\n')
        for label, (files, body, condition, replaced) in cases.items():
            with self.subTest(case=label):
                gated = GATED.format(header=probe + body, condition=condition)
                root = suite(self, {**files, 'test_read.py': gated})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset() if replaced else frozenset({'json'})})
                (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
                run = subprocess.run([sys.executable, '-I', '-c', check, str(root)], capture_output=True, check=False,
                                     text=True, timeout=120)
                self.assertEqual((run.returncode, run.stdout.strip()), (0, str(not replaced)), run.stderr)

    def test_a_probe_the_module_may_redirect_through_sys_or_the_import_machinery_is_refused(self) -> None:
        """A probe reads nothing where the module may make it miss an installed module through :mod:`sys` or the import
        machinery, after JarryShaw/PyPCAPKit@ea18afa's refused shapes (#562): ``patch.dict`` of the namespace of
        :mod:`sys`, given any key or named by a string, or of ``sys.path_importer_cache`` named by a string (#550);
        :mod:`sys`, a module of the import machinery or the probe used other than as a read, as an argument, a default,
        a loop or ``with`` target or an item, and changed through; a ``__code__`` stored on anything; a write to the
        namespace of either, by any method, or through a value out of it, and ``__setattr__``, ``__delattr__`` or
        ``partial(setattr)`` on either, under an inline gate naming its module as a string too; and each shape of
        :mod:`sys` spelt ``os.sys``. Each really changes what the probe finds."""
        header = ('import builtins\nimport contextlib\nimport functools\nimport importlib\nimport importlib.machinery\n'
                  'import importlib.util\nimport operator\nimport os\nimport sys\nimport types\n'
                  "from unittest import mock\nN = 'json'\nM = sys.modules[__name__]\n")
        held = 'from importlib.util import find_spec\n'
        none = 'lambda n: None'
        nothing = 'lambda *a, **k: None'
        code = '(lambda name, package=None: None).__code__'
        chain = 'importlib.util.find_spec(N) is not None'
        literal = "importlib.util.find_spec('json') is not None"
        fallback = f'builtins._find_spec = {nothing}\n'  # what util.find_spec finds once its global is deleted
        uncached = f"mock.patch.dict('sys.path_importer_cache', {{{sysconfig.get_path('stdlib')!r}: None}}).start()"
        families = {
            'patch.dict of the namespace of sys': {
                "a string naming sys's __dict__": ("mock.patch.dict('sys.__dict__', path=[]).start()", chain),
                "a string naming sys's __dict__, given a dict": (
                    "mock.patch.dict('sys.__dict__', {'meta_path': []}).start()", chain),
                "sys's __dict__": ("mock.patch.dict(sys.__dict__, {'meta_path': []}).start()", literal),
                'vars(sys)': ('mock.patch.dict(vars(sys), path=[]).start()', literal),
            },
            'patch.dict of sys.path_importer_cache named by a string': {
                'the standard library missed': (uncached, chain),
                'the standard library missed, under an inline literal gate': (uncached, literal),
                'the standard library missed, named with a colon': (
                    uncached.replace("'sys.path_importer_cache'", "'sys:path_importer_cache'"), chain),
            },
            'sys, the import machinery or the probe used as a value': {
                'sys given a def': ('def g(m):\n    m.meta_path.clear()\n\n\ng(sys)', chain),
                'sys given a def by keyword': ('def g(m=None):\n    m.meta_path.clear()\n\n\ng(m=sys)', chain),
                'sys a default': ('def g(m=sys):\n    m.meta_path.clear()\n\n\ng()', chain),
                'sys given a lambda': ('(lambda m: m.meta_path.clear())(sys)', chain),
                'sys a loop name': ('for m in (sys,):\n    m.meta_path.clear()', chain),
                'sys a comprehension name': ('[m.meta_path.clear() for m in [sys]]', chain),
                'sys a with target': ('with contextlib.nullcontext(sys) as m:\n    m.meta_path.clear()', chain),
                'sys held by a SimpleNamespace': ('ns = types.SimpleNamespace(m=sys)\nns.m.meta_path.clear()', chain),
                'sys mapped over': ('list(map(lambda m: m.meta_path.clear(), [sys]))', chain),
                'sys given a def that clears its path': ('def g(m):\n    m.path.clear()\n\n\ng(sys)', chain),
                'sys stored as an attribute': ('os.path.m = sys\nos.path.m.meta_path.clear()', chain),
                'importlib.util given a def': (
                    f'def g(m):\n    m._find_spec = {nothing}\n\n\ng(importlib.util)', chain),
                'importlib.util a loop name': (f'for m in (importlib.util,):\n    m._find_spec = {nothing}', chain),
                'importlib given a def': (f'def g(m):\n    m.util._find_spec = {nothing}\n\n\ng(importlib)', chain),
                'importlib.machinery given a def': (
                    'def g(m):\n    m.PathFinder._get_spec = classmethod(lambda cls, *a: None)\n\n\n'
                    'g(importlib.machinery)', chain),
                'the probe given a def': (
                    f"def g(f):\n    f.__globals__['_find_spec'] = {nothing}\n\n\ng(importlib.util.find_spec)",
                    literal),
                'the probe a loop name': (
                    f"for f in (importlib.util.find_spec,):\n    f.__globals__['find_spec'] = {none}", literal),
            },
            'a __code__ stored on anything': {
                'the probe a loop name': (f'for f in (importlib.util.find_spec,):\n    f.__code__ = {code}', chain),
                'the probe given a def': (f'def g(f):\n    f.__code__ = {code}\n\n\ng(importlib.util.find_spec)',
                                          chain),
                'the probe held by a SimpleNamespace': (
                    f'ns = types.SimpleNamespace(f=importlib.util.find_spec)\nns.f.__code__ = {code}', chain),
                'the probe an item': (f'F = [importlib.util.find_spec]\nF[0].__code__ = {code}', chain),
                'the probe set in a comprehension': (
                    f"[setattr(f, '__code__', {code}) for f in [importlib.util.find_spec]]", literal),
                'an imported probe a loop name': (
                    held + f'for f in (find_spec,):\n    f.__code__ = {code}', 'find_spec(N) is not None'),
                'import_module a loop name': (f'for f in (importlib.import_module,):\n    f.__code__ = {code}',
                                              'importlib.import_module(N) is not None'),
                'the probe eval gives': (f"eval('importlib.util.find_spec').__code__ = {code}", literal),
            },
            'a write to the namespace of sys or importlib under an inline literal gate': {
                "sys.modules through the __dict__'s get": ("sys.__dict__.get('modules')['json'] = None", literal),
                "sys's __dict__ updated": ('sys.__dict__.update(meta_path=[])', literal),
                "a name bound to importlib.util's __dict__ updated": (
                    f'd = importlib.util.__dict__\nd.update(find_spec={none})', literal),
                "importlib.util's __dict__ given dict.update": (
                    f'dict.update(importlib.util.__dict__, find_spec={none})', literal),
                'vars(importlib.util) given operator.ior': (
                    f"operator.ior(vars(importlib.util), {{'find_spec': {none}}})", literal),
                "importlib.util's __dict__ given operator.setitem": (
                    f"operator.setitem(importlib.util.__dict__, 'find_spec', {none})", literal),
                'vars(importlib.util) given dict.__setitem__': (
                    f"dict.__setitem__(vars(importlib.util), 'find_spec', {none})", literal),
                "importlib.util's __dict__ given dict.__ior__": (
                    f"dict.__ior__(importlib.util.__dict__, {{'find_spec': {none}}})", literal),
                "a value of sys's namespace cleared in a loop": (
                    "for k, v in vars(sys).items():\n    if k == 'meta_path':\n        v.clear()", literal),
                "a value of a copy of sys's namespace cleared": (
                    "copied = dict(vars(sys))\ncopied['meta_path'].clear()", literal),
                "a value of sys's namespace held in a list": ("L = [vars(sys)['meta_path']]\nL[0].clear()", literal),
                "a value of sys's namespace given a def": (
                    "def g(v):\n    v.clear()\n\n\ng(vars(sys)['meta_path'])", literal),
                "a method got off a value of sys's namespace": ("getattr(vars(sys)['meta_path'], 'clear')()", literal),
                "a value of sys's namespace returned by a def": (
                    "def r():\n    return vars(sys)['meta_path']\n\n\nr().clear()", literal),
                "a value of sys's namespace held in a dict": (
                    "T = {'k': vars(sys)['meta_path']}\nT['k'].clear()", literal),
                "a method got off a name bound to a value of sys's namespace": (
                    "v = vars(sys)['meta_path']\ngetattr(v, 'clear')()", literal),
                "a value of sys's namespace an element of a comprehension": (
                    "[v.clear() for v in [vars(sys)['meta_path']]]", literal),
                "a value of sys's namespace a class attribute": (
                    "class K:\n    v = vars(sys)['meta_path']\n\n\nK.v.clear()", literal),
                "a value of sys's namespace a with item": (
                    "with contextlib.nullcontext(vars(sys)['meta_path']) as v:\n    v.clear()", literal),
                "a value of sys's namespace augmented": ("v = vars(sys)['meta_path']\nv += []\nv.clear()", literal),
                'object.__setattr__ on importlib.util': (
                    f"object.__setattr__(importlib.util, 'find_spec', {none})", literal),
                "the __setattr__ of importlib.util's type": (
                    f"type(importlib.util).__setattr__(importlib.util, 'find_spec', {none})", literal),
                'a bound __setattr__ of importlib.util': (f"importlib.util.__setattr__('find_spec', {none})", literal),
                'setattr on importlib.util through functools.partial': (
                    f"functools.partial(setattr, importlib.util, 'find_spec', {none})()", literal),
                'a bound __setattr__ of sys': ("sys.__setattr__('path', [])", literal),
                'object.__setattr__ on sys': ("object.__setattr__(sys, 'path', [])", literal),
                'setattr on sys through functools.partial': ("functools.partial(setattr, sys, 'path', [])()", literal),
                'a bound __delattr__ of importlib.util': (
                    fallback + "importlib.util.__delattr__('_find_spec')", literal),
                'object.__delattr__ on importlib.util': (
                    fallback + "object.__delattr__(importlib.util, '_find_spec')", literal),
                'delattr on importlib.util through functools.partial': (
                    fallback + "functools.partial(delattr, importlib.util, '_find_spec')()", literal),
            },
        }
        spelt: dict[str, tuple[str, str]] = {}
        for family, cases in families.items():
            for label, (body, condition) in cases.items():
                if re.search(r'\bsys\b', body):
                    spelt[f'{family}: {label}'] = (re.sub(r"(?<![\w.'])sys\b", 'os.sys', body).replace(
                        "'sys.", "'os.sys."), condition)
        families['each of them spelt os.sys'] = spelt
        check = ('import importlib.util\nimport sys\nsys.path.insert(0, sys.argv[1])\n'
                 "real = importlib.util.find_spec('json') is not None\nimport tests.test_read as m\n"
                 'print(real, m.HAS_X is real)\n')
        for family, cases in families.items():
            for label, (body, condition) in cases.items():
                with self.subTest(family=family, case=label):
                    root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=condition)})
                    module = root / 'tests' / 'test_read.py'
                    self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                      _dependency_gates.module_inline_requirements(module)),
                                     ({'HAS_X': frozenset()}, {condition: frozenset()}))
                    (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
                    run = subprocess.run([sys.executable, '-I', '-c', check, str(root)], capture_output=True,
                                         check=False, text=True, timeout=120)
                    self.assertEqual((run.returncode, run.stdout.strip()), (0, 'True False'), run.stderr)

    def test_a_read_of_sys_or_the_import_machinery_still_reads(self) -> None:
        """JarryShaw/PyPCAPKit@ea18afa's and @d37cbec's controls, uses that only read :mod:`sys`, the import
        machinery, a namespace of either or a value out of it, still read as requiring the module (#562), ``os.sys``
        too; under an inline
        gate naming it as a string, so do those reaching a namespace, where the flag reads nothing, as
        :func:`~tests._dependency_gates._namespace_written` states."""
        header = ('import importlib\nimport importlib.util\nimport os\nimport sys\nfrom unittest import mock\n'
                  "N = 'json'\nM = sys.modules[__name__]\n")
        held = 'from importlib.util import find_spec\n'
        chain = 'importlib.util.find_spec(N) is not None'
        literal = "importlib.util.find_spec('json') is not None"
        whole = {
            'an import': (held, 'find_spec(N) is not None'),
            'a name bound once to one': (held + 'probe = find_spec', 'probe(N) is not None'),
            'a chain off importlib': ('', chain),
            'a getattr off importlib.util': ('', "getattr(importlib.util, 'find_spec')(N) is not None"),
            'a chain off a name bound to importlib.util': ('u = importlib.util', 'u.find_spec(N) is not None'),
            'a store of another name on the module': (held + 'M.other = 1', 'find_spec(N) is not None'),
            'patch.object of another name on the module': (
                held + "mock.patch.object(M, 'other', 1, create=True).start()", 'find_spec(N) is not None'),
            'a string patch of another module': (
                held + "mock.patch('os.sep', '/').start()", 'find_spec(N) is not None'),
            'a getattr of sys.modules read': ("found = getattr(sys, 'modules').get('json')", chain),
            'an entry of sys.modules got and compared with None': ('gone = sys.modules.get(N) is None', chain),
            "sys.path's __len__ called": ('n = sys.path.__len__()', chain),
            'sys.version_info compared': ('new = sys.version_info >= (3, 8)', chain),
            'sys.executable in a list': ('argv = [sys.executable, os.sys.executable]', chain),
            'an attribute of _frozen_importlib read': (
                'import _frozen_importlib\nname = _frozen_importlib.__name__', chain),
        }
        spaced = {
            "importlib.util's __dict__ tested by in": "found = 'find_spec' in importlib.util.__dict__",
            'the length of vars(importlib.util)': 'size = len(vars(importlib.util))',
            "a dict() copy of importlib.util's __dict__ updated": (
                'copied = dict(importlib.util.__dict__)\ncopied.update(find_spec=lambda n: None)'),
            'sys and importlib given the readers': (
                "ns = vars(sys)\nfound = getattr(importlib.util, 'find_spec')\nhas = hasattr(sys, 'meta_path')\n"
                'kind = isinstance(importlib, type)\nkey = id(sys)\nshown = repr(importlib.util)\n'
                'made = type(sys)\nnames = dir(importlib.util)'),
            "a value of sys's namespace only compared": (
                "for k, v in vars(sys).items():\n    if k == 'meta_path' and v is not None:\n        pass"),
            "the keys of sys's namespace listed and counted": (
                'names = list(vars(sys))\ncount = len(importlib.util.__dict__)'),
            'object.__setattr__ on another object': (
                "class K:\n    pass\n\n\nk = K()\nobject.__setattr__(k, 'x', 1)"),
        }
        cases = {label: (body, condition, frozenset({'json'})) for label, (body, condition) in whole.items()}
        cases.update((f'{label}, literal', (body, literal, frozenset())) for label, body in spaced.items())
        cases.update((f'{label}, os.sys', (re.sub(r"(?<![\w.'])sys\b", 'os.sys', body), condition, flag))
                     for label, (body, condition, flag) in list(cases.items()) if re.search(r'\bsys\b', body))
        for label, (body, condition, flag) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=condition)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': flag}, {condition: frozenset({'json'})}))

    def test_sys_off_another_module_or_the_frozen_import_machinery_changed_refuses_a_probe(self) -> None:
        """JarryShaw/PyPCAPKit@d37cbec's rows (#562): :mod:`sys` reached as an attribute of another module, as
        ``os.sys`` or off what ``import_module`` or ``__import__`` returns, changed by a store, a method, a string
        ``patch`` or ``patch.dict``, or given a function; a store, ``setattr`` or a string ``patch`` on
        ``_frozen_importlib`` or ``_frozen_importlib_external``; ``setattr`` or ``patch.object`` of what an import
        searches on :mod:`sys`, ``os.sys`` too; and :mod:`site`, which adds to it, reached by a string constant, as by
        ``__import__('site')``, imported by name, as by ``from site import addsitedir``, or imported under any arm of an
        ``if``, as under ``if TYPE_CHECKING:`` or ``if False:``, each refuse a probe, as a flag and inline."""
        header = ('import builtins\nimport contextlib\nimport importlib\nimport importlib.util\nimport sys\n'
                  "import types\nfrom unittest import mock\nN = 'json'\nM = sys.modules[__name__]\n")
        rows = {
            'sys.path replaced through os.sys': 'import os\nos.sys.path = []',
            'sys.meta_path cleared through os.sys': 'import os\nos.sys.meta_path.clear()',
            'sys.path inserted into through os.sys': "import os\nos.sys.path.insert(0, '/x')",
            'sys.path replaced through import_module of os': "importlib.import_module('os').sys.path = []",
            'sys.path replaced through __import__ of os': "__import__('os').sys.path = []",
            "a dict mock of os.sys's __dict__ a string names": "mock.patch.dict('os.sys.__dict__', path=[]).start()",
            'sys.path replaced through a from import of os.sys': 'from os import sys as s\ns.path = []',
            'a string patch of sys.path through os.sys': "mock.patch('os.sys.path', []).start()",
            'a store on _frozen_importlib': 'import _frozen_importlib\n_frozen_importlib._find_spec = None',
            'setattr on _frozen_importlib': "import _frozen_importlib\nsetattr(_frozen_importlib, '_find_spec', None)",
            'a string patch of _frozen_importlib': "mock.patch('_frozen_importlib._find_spec', None).start()",
            'a store on _frozen_importlib_external': (
                'import _frozen_importlib_external\n_frozen_importlib_external.PathFinder = None'),
            'setattr on _frozen_importlib_external': (
                "import _frozen_importlib_external\nsetattr(_frozen_importlib_external, 'PathFinder', None)"),
            'a string patch of _frozen_importlib_external': (
                "mock.patch('_frozen_importlib_external.PathFinder', None).start()"),
            'os.sys given a function': 'import os\nprint(os.sys)',
            'setattr of path on sys': "setattr(sys, 'path', [])",
            'patch.object of path on sys': "mock.patch.object(sys, 'path', []).start()",
            'patch.object of path on os.sys': "import os\nmock.patch.object(os.sys, 'path', []).start()",
            'site imported by __import__': "x = __import__('site')",
            'site imported by import_module': "x = importlib.import_module('site')",
            'site imported by import_module given name=': "x = importlib.import_module(name='site')",
            'site imported by __import__ given name=': "x = __import__(name='site')",
            "site's addsitedir called off import_module given name=": (
                "importlib.import_module(name='site').addsitedir('/x')"),
            "site's addsitedir resolved by name": "import pkgutil\nx = pkgutil.resolve_name('site:addsitedir')",
            "site's addsitedir imported by name": "from site import addsitedir\naddsitedir('/x')",
            'site imported under TYPE_CHECKING': 'from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import site',
            'site imported under if False': 'if False:\n    import site',
        }
        condition = 'importlib.util.find_spec(N) is not None'
        for label, body in rows.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=condition)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': frozenset()}, {condition: frozenset()}))

    def test_a_use_of_the_import_machinery_reads_or_refuses_by_where_it_flows(self) -> None:
        """Each way :func:`~tests._dependency_gates._read_only` follows a use reads or refuses as pinned (#562): a
        module of the import machinery compared, a bare expression, a test, given ``getattr`` with a default;
        ``sys.meta_path`` in an f-string; a copy of its namespace by ``dict(**)``; the probe negated, an arm of a
        conditional or an operand of ``or``; and, refusing as a real redirection, the probe's module bound with ``:=``,
        an imported probe in a loop, ``sys.meta_path`` got by ``getattr`` with a default in a loop, and :mod:`sys` held
        by a class attribute, each changing what the probe finds. Under an inline gate naming the module as a string, a
        use reaching a namespace leaves the flag reading nothing."""
        header = ('import importlib\nimport importlib.util\nimport sys\n'
                  "N = 'json'\nM = sys.modules[__name__]\n")
        nothing = 'lambda *a, **k: None'
        chain = 'importlib.util.find_spec(N) is not None'
        literal = "importlib.util.find_spec('json') is not None"
        read, unread = frozenset({'json'}), frozenset()
        rows = {
            'importlib.util compared': ('same = importlib.util is not None', chain, read, read),
            'importlib.util a bare expression': ('importlib.util', chain, read, read),
            'importlib.util a test': ('ok = 1 if importlib.util else 0', chain, read, read),
            'getattr of sys given a default': ("found = getattr(sys, 'path', None) is not None", chain, read, read),
            'sys.meta_path in an f-string': ("x = f'{sys.meta_path}'", chain, read, read),
            "a dict(**) copy of importlib.util's namespace updated": (
                'copied = dict(**vars(importlib.util))\ncopied.update(find_spec=None)', literal, unread, read),
            'the probe negated': ('missing = not importlib.util.find_spec', chain, read, read),
            'the probe an arm of a conditional': ('probe = importlib.util.find_spec if N else None', chain, read, read),
            'the probe an operand of or': ('probe = importlib.util.find_spec or None', chain, read, read),
            "the probe's module bound with :=, a redirection": (
                f"(m := importlib.util).find_spec.__globals__['_find_spec'] = {nothing}", literal, unread, unread),
            'an imported probe a loop name, a redirection': (
                'from importlib.util import find_spec as fs\n'
                f"for f in (fs,):\n    f.__globals__['_find_spec'] = {nothing}",
                literal, unread, unread),
            'sys held by a class attribute, a redirection': (
                'class K:\n    m = sys\n\n\nvars(K)[chr(109)].meta_path.clear()', literal, unread, unread),
            'getattr of sys given a default, cleared in a loop, a redirection': (
                "for p in (getattr(sys, 'meta_path', None),):\n    p.clear()", chain, unread, unread),
        }
        check = ('import importlib.util\nimport sys\nsys.path.insert(0, sys.argv[1])\n'
                 "real = importlib.util.find_spec('json') is not None\nimport tests.test_read as m\n"
                 'print(real, m.HAS_X is real)\n')
        for label, (body, condition, flag, inline) in rows.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=condition)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': flag}, {condition: inline}))
                (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
                run = subprocess.run([sys.executable, '-I', '-c', check, str(root)], capture_output=True,
                                     check=False, text=True, timeout=120)
                self.assertEqual((run.returncode, run.stdout.strip()),
                                 (0, 'True ' + str(inline == read)), run.stderr)

    def test_a_module_of_the_import_machinery_compared_reads_only_by_is_or_with_constants(self) -> None:
        """A module of the import machinery compared by ``is`` or ``is not``, or with constants only, reads, as
        JarryShaw/PyPCAPKit@b894095 reads it; compared any other way it refuses, since another operand's method is
        given it, as a reflected ``__eq__`` clearing ``sys.meta_path`` is, which the probe then misses (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        chain = 'importlib.util.find_spec(N) is not None'
        read, unread = frozenset({'json'}), frozenset()
        rows = {
            'by is not': ('same = importlib.util is not None', read),
            'by is': ('none = sys is None', read),
            'by is, chained': ('same = sys is not None is not importlib.util', read),
            'with a constant': ("same = sys == 'x'", read),
            'with a constant, chained': ("same = sys is None == 'x'", read),
            'with a name': ('other = 1\nsame = importlib.util == other', unread),
            'in a list': ('same = sys in [1]', unread),
            'with what __eq__ given it clears, a redirection': (
                'class E:\n    def __eq__(self, m):\n        m.meta_path.clear()\n        return False\n\n\n'
                'same = sys == E()', unread),
        }
        check = ('import importlib.util\nimport sys\nsys.path.insert(0, sys.argv[1])\n'
                 "real = importlib.util.find_spec('json') is not None\nimport tests.test_read as m\n"
                 'print(real, m.HAS_X is real)\n')
        for label, (body, requires) in rows.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=chain)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {chain: requires}))
                if 'redirection' in label:
                    (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
                    run = subprocess.run([sys.executable, '-I', '-c', check, str(root)], capture_output=True,
                                         check=False, text=True, timeout=120)
                    self.assertEqual((run.returncode, run.stdout.strip()), (0, 'True False'), run.stderr)

    def test_a_value_of_the_import_machinery_given_format_first_reads_and_second_refuses(self) -> None:
        """A value of the import machinery given ``format`` first reads, ``sys.meta_path`` too, which
        :func:`~tests._dependency_gates._path_changed` reads as it reads ``print``, as JarryShaw/PyPCAPKit@b894095
        reads them; given second, as the spec handed to the first's ``__format__``, it refuses (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        chain = 'importlib.util.find_spec(N) is not None'
        read, unread = frozenset({'json'}), frozenset()
        rows = {
            'sys.meta_path first': ('s = format(sys.meta_path)', read),
            'sys.meta_path first, given a spec': ("s = format(sys.meta_path, '')", read),
            'a value off importlib.util first': ('s = format(importlib.util.find_spec)', read),
            'sys.meta_path second': ("s = format('', sys.meta_path)", unread),
            'a value off importlib.util second': ("s = format('', importlib.util.find_spec)", unread),
        }
        for label, (body, requires) in rows.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=chain)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {chain: requires}))

    def test_a_builtin_the_module_may_rebind_reads_nothing_it_is_given(self) -> None:
        """A builtin the reader trusts, as ``format``, ``len``, ``print`` or ``isinstance``, reads nothing it is given
        where the module may rebind it, by an assignment, a parameter, an import, a ``def``, a comprehension target, a
        ``global``, a store on :mod:`builtins`, an ``exec``, a store through ``f_globals``, an aliased ``globals()``, an
        aliased ``__dict__`` or ``vars()`` of a module, augmented too, or one bound to two names at once, stored through
        or not, ``dict.update`` given one, the builtins an item or ``get`` of one or of a copy gives, one :mod:`gc`
        finds, imported by a statement or by a call given a string spelling it or a name in it, as
        ``import_module('gc')`` and ``resolve_name('gc:get_objects')``, an alias of ``vars()``, or a star import, since
        the code it then runs is the module's, under a gate through a name and under one naming the module as a string
        alike; a copy written at its own top level reaches no namespace, so reads under the second (#562, #550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        clear = 'lambda v, *a: v.clear()'
        rows = {
            'format': ('s = format(sys.meta_path)', read),
            'len': ('n = len(sys.meta_path)', read),
            'print': ('print(sys.path)', read),
            'isinstance': ('k = isinstance(sys, type)', read),
            'isinstance assigned': (
                'isinstance = lambda v, *a: v.meta_path.clear()\nk = isinstance(sys, type)', unread),
            'len by exec': (f"exec('len = {clear}')\nn = len(sys.meta_path)", unread),
            'len stored through f_globals': (
                f"sys._getframe().f_globals['len'] = {clear}\nn = len(sys.meta_path)", unread),
            'print stored through an aliased globals()': (
                f"g_ = globals\ng_()['print'] = {clear}\nprint(sys.meta_path)", unread),
            'len stored in a namespace gc finds': (
                "import gc\nns = [d for d in gc.get_objects() if type(d) is dict and d.get('N') == N][0]\n"
                f"ns['len'] = {clear}\nn = len(sys.meta_path)", unread),
            'format assigned': ('format = lambda v: v.clear()\ns = format(sys.meta_path)', unread),
            'format a parameter': (
                'def f(format):\n    return format(sys.meta_path)\n\n\nf(lambda v: v.clear())', unread),
            'format imported': ('from os import path as format\ns = format(sys.meta_path)', unread),
            'format set on builtins': (
                'import builtins\nbuiltins.format = lambda v: v.clear()\ns = format(sys.meta_path)', unread),
            'len assigned': ('len = lambda v: v.clear()\nn = len(sys.meta_path)', unread),
            'len a comprehension target': ('n = [len for len in (1,)]\nk = len(sys.meta_path)', unread),
            'print a def': ('def print(v):\n    v.clear()\n\n\nprint(sys.meta_path)', unread),
            'print by global': ('def g():\n    global print\n    print = 1\n\n\nprint(sys.meta_path)', unread),
            'print set on builtins': (
                'import builtins\nbuiltins.print = lambda v: v.clear()\nprint(sys.meta_path)', unread),
            'a module imported by a call given a string naming another': (
                "m = importlib.import_module('json')\nn = len(sys.meta_path)", read),
            'len stored through a chained alias of vars of a module': (
                f"import os\na = b = vars(os)\nb['len'] = {clear}\nn = len(sys.meta_path)", unread),
            "len stored through a chained alias of a module's __dict__": (
                f"import os\na = b = os.__dict__\nb['len'] = {clear}\nn = len(sys.meta_path)", unread),
            'len beside a chained alias of vars of a module': (
                'import os\na = b = vars(os)\nn = len(sys.meta_path)', unread),
        }
        found = ("ns = [d for d in gc.get_objects() if type(d) is dict and d.get('N') == N][0]\n"
                 f"ns['len'] = {clear}\nn = len(sys.meta_path)")
        rows.update((f'len stored in a namespace gc imported by {how} finds', (f'{imported}\n{found}', unread))
                    for how, imported in {
                        'import_module': "gc = importlib.import_module('gc')",
                        'import_module given a sum': "gc = importlib.import_module('g' + 'c')",
                        'import_module given name=': "gc = importlib.import_module(name='gc')",
                        'an alias of import_module': "from importlib import import_module as im\ngc = im('gc')",
                        '__import__': "gc = __import__('gc')",
                        'importlib.__import__': "gc = importlib.__import__('gc')",
                        'resolve_name': "import pkgutil\ngc = pkgutil.resolve_name('gc')",
                        'resolve_name given a name in gc': (
                            "import pkgutil\ngc = pkgutil.resolve_name('gc:get_objects').__self__"),
                        'locate given a dotted name in gc': (
                            "import pydoc\ngc = pydoc.locate('gc.get_objects').__self__"),
                        'module_from_spec': ("s = importlib.util.find_spec('gc')\n"
                                             'gc = importlib.util.module_from_spec(s)'),
                    }.items())
        uses = {'format': 's = format(sys.meta_path)', 'len': 'n = len(sys.meta_path)', 'print': 'print(sys.meta_path)'}
        stores = {
            "stored through an alias of the module's __dict__": (
                "ns = sys.modules[__name__].__dict__\nns['{name}'] = {clear}"),
            'stored through an alias of vars of the module': "d = vars(sys.modules[__name__])\nd['{name}'] = {clear}",
            "stored through an alias of print.__self__'s __dict__": (
                "bd = print.__self__.__dict__\nbd['{name}'] = {clear}"),
            "given dict.update with the module's __dict__": (
                'dict.update(sys.modules[__name__].__dict__, {name}={clear})'),
            'bound by a star import': 'from os.path import *',
            'stored through an alias of vars()': "v = vars()\nv['{name}'] = {clear}",
            'stored through an augmented alias of vars of the module': (
                "ns = vars(sys.modules[__name__])\nns |= {{'{name}': {clear}}}"),
        }
        builtins = "\nb['{name}'] = {clear}"
        stores.update((f'stored into the builtins {label} gives', f'{got}{builtins}') for label, got in {
            'an item of an alias of vars of the module': (
                "ns = vars(sys.modules[__name__])\nb = ns['__bui' + 'ltins__']"),
            "an item of the module's __dict__": "b = sys.modules[__name__].__dict__['__bui' + 'ltins__']",
            'a get of an alias of vars of the module': (
                "ns = vars(sys.modules[__name__])\nb = ns.get('__bui' + 'ltins__')"),
            'an item of a dict() copy of vars of the module': (
                "d = dict(**vars(sys.modules[__name__]))\nb = d['__bui' + 'ltins__']"),
        }.items())
        rows.update((f'{name} {label}', (f'{store.format(name=name, clear=clear)}\n{use}', unread))
                    for label, store in stores.items() for name, use in uses.items())
        rows['format stored into a dict() copy of vars of the module alone'] = (
            f"d = dict(**vars(sys.modules[__name__]))\nd['format'] = {clear}\ns = format(sys.meta_path)",
            {gates[0]: (unread, unread), gates[1]: (unread, read)})
        for (label, (body, requires)), gate in itertools.product(rows.items(), gates):
            flag, inline = requires[gate] if isinstance(requires, dict) else (requires, requires)
            with self.subTest(case=label, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': flag}, {gate: inline}))

    def test_a_method_leaving_a_namespace_as_it_is_rebinds_no_builtin(self) -> None:
        """A method of a mapping that leaves it as it is and gives none of its values, called on an alias of the
        module's namespace, rebinds no reading builtin, so a gate naming its module as a string reads beside it as
        beside ``keys()``; a comparing one given anything but constants, ``__reduce_ex__`` and ``__getstate__``,
        which give the items or the state, refuse (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        calls = ('keys()', '__eq__({})', '__ne__({})', '__lt__(())', '__le__(1)', '__gt__([])', '__ge__({1: (2,)})',
                 '__reversed__()', '__repr__()', '__str__()', "__format__('')", '__sizeof__()', '__dir__()',
                 '__hash__()', "fromkeys('ab')", '__new__(dict)', '__class_getitem__(int)', '__init_subclass__()',
                 '__subclasshook__(dict)')
        rows = {f'{use} beside ns.{call}': (f'ns.{call}\n{use}', read)
                for call in calls for use in ('n = len(sys.meta_path)', 'print(sys.meta_path)')}
        rows.update((f'len beside ns.{call}', (f'ns.{call}\nn = len(sys.meta_path)', unread)) for call in (
            '__eq__(o)', '__ne__({1: o})', '__lt__([o])', '__reduce_ex__(2)', '__getstate__()'))
        for (label, (body, requires)), gate in itertools.product(rows.items(), gates):
            inline = requires if gate == gates[1] else unread
            with self.subTest(case=label, gate=gate):
                module = suite(self, {'test_read.py': GATED.format(
                    header=f'{header}o = object()\nns = vars(sys.modules[__name__])\n{body}', condition=gate)})
                module = module / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': unread}, {gate: inline}))

    def test_a_module_given_isinstance_reads_only_beside_a_class_it_does_not_bind(self) -> None:
        """A module given to ``isinstance`` reads only beside a class the module binds nowhere or by imports alone,
        or a chain off one, it does not store, since the class's ``__instancecheck__`` is given the module; the other
        shapes PyPCAPKit b5d11e5 refuses are refused already, a value compared with what is not a constant, a reader
        rebound in any scope or through the namespace of :mod:`builtins`, and a method Python calls unnamed, since
        the reader refuses a write of the import machinery wherever in the module it is, run or not (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        clear = '\n        sys.meta_path.clear()\n\n\n'
        check = 'class E:\n    def __instancecheck__(self, o):\n        o.clear()\n        return False\n\n\n'
        meta = ('class M(type):\n    def __instancecheck__(cls, o):\n        o.clear()\n        return False\n\n\n'
                'class E(metaclass=M):\n    pass\n\n\n')
        reads = ('x = isinstance(sys, object)\ny = isinstance(importlib.util, (object, type))',
                 'import types\nx = isinstance(sys, types.ModuleType)',
                 'from types import ModuleType\nx = isinstance(sys, ModuleType)',
                 "x = sys.path == 'a'\ny = 'a' in sys.path\nn = len(sys.path)\nprint(sys.meta_path)")
        classes = (check + 'x = isinstance(sys, E())', check + 'x = isinstance(importlib.util, (object, E()))',
                   meta + 'x = isinstance(sys, E)', 'o = object\nx = isinstance(sys, o)',
                   meta + 'import types\ntypes.ModuleType = E\nx = isinstance(sys, types.ModuleType)',
                   'c = (object,)\nx = isinstance(sys, *c)')
        pinned = (
            'class E:\n    def __eq__(self, o):\n        o.clear()\n\n\nx = sys.path == E()',
            'other = []\nx = sys.meta_path == other', 'x = 1 < sys.path < len',
            "x = sys.path == ['a', ('b', 1)]", check + 'x = isinstance(sys.meta_path, E())',
            'def len(x):\n    x.clear()\n\n\nn = len(sys.path)', 'print = list.clear\nprint(sys.meta_path)',
            'from os.path import join as isinstance\nisinstance(sys.path, 1)',
            'def f(repr):\n    repr(sys.path)\n\n\nf(list.clear)',
            'for repr in [list.clear]:\n    pass\nrepr(sys.path)',
            'class vars:\n    pass\n\n\nvars(sys)', 'def f():\n    global dict\n    dict = 1\n\n\nd = dict(vars(sys))',
            "import builtins\nn = 'l' + 'en'\nsetattr(builtins, n, list.clear)\nx = len(sys.meta_path)",
            "import builtins\nvars(builtins).update({'len': list.clear})\nx = len(sys.meta_path)",
            "n = 'l' + 'en'\nsetattr(sys.modules['os'], n, list.clear)\nx = len(sys.meta_path)",
            "from unittest import mock\nn = 'l' + 'en'\nsetattr(mock.builtins, n, list.clear)\n"
            'x = len(sys.meta_path)',
            'class F:\n    def write(self, s):' + clear + 'print(1, file=F())',
            'class K:\n    def __init__(self):' + clear + 'def f() -> K:\n    pass',
            'class A:\n    def __init_subclass__(cls):' + clear + 'class B(A):\n    pass',
            'class K:\n    if True:\n        def __init__(self):\n            sys.meta_path.clear()\n\n\nK()',
            'def d(f):\n    f()\n    return f\n\n\n@d\ndef g():' + clear.rstrip(),
            "class K:\n    def __init__(self):" + clear + "globals()['K']()",
            'class A:\n    pass\n\n\nclass B(A):\n    def __init__(self):' + clear + 'A.__subclasses__()[0]()',
            'import enum\n\n\nclass K(enum.Enum):\n    def __new__(cls, v):' + clear.rstrip()
            + '\n        return object.__new__(cls)\n    A = 1',
            "class K:\n    def __init__(self):\n        __import__('s' + 'ys').meta_path.clear()\n\n\nK()")
        rows = {f'reads: {body}': (body, read) for body in reads}
        rows.update((f'refuses: {body}', (body, unread)) for body in classes + pinned)
        for (label, (body, requires)), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=label, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_stored_instancecheck_or_an_item_compared_with_a_non_constant_refuses(self) -> None:
        """A module storing ``__instancecheck__`` on anything, as on ``abc.ABCMeta`` or ``type(X)``, or patching it on,
        as ``mock.patch.object`` naming it does, refuses every ``isinstance`` of what is probed, since ``isinstance``
        gives that hook the value; and a method comparing a probed container's items or keys with what it is given, as
        ``count``, ``index``, ``__contains__`` or ``get``, reads only given a constant, a display of them or a name
        bound once to a string, since the method of anything else is given each item, as ``E.__eq__`` each finder of
        ``sys.meta_path.count(E())`` (#562, #550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        hook = ('def f(cls, o):\n    o.meta_path.clear()\n    return False\n\n\nimport abc\nimport collections.abc\n'
                '{}\nx = isinstance(sys, collections.abc.Mapping)')
        equal = 'class E:\n    def __eq__(self, o):\n        return False\n\n\n'
        shapes = tuple(hook.format(store) for store in (
            'abc.ABCMeta.__instancecheck__ = f', 'type(collections.abc.Mapping).__instancecheck__ = f',
            'collections.abc.Mapping.__class__.__instancecheck__ = f', 'abc.ABCMeta.__instancecheck__ += f',
            'del abc.ABCMeta.__instancecheck__', 'M = abc.ABCMeta\nM.__instancecheck__ = f',
            "from unittest import mock\nmock.patch.object(abc.ABCMeta, '__instancecheck__', f).start()"))
        shapes += tuple(equal + f'x = {call}' for call in (
            'sys.meta_path.count(E())', 'sys.meta_path.index(E())', 'sys.meta_path.__contains__(E())',
            'sys.path.count(E())', 'sys.modules.get(E())', 'sys.modules.__getitem__(E())'))
        shapes += ('o = object()\nx = sys.meta_path.count(o)',)
        uses = ('n = len(sys.meta_path)', 'print(sys.meta_path)', 's = format(sys.meta_path)')
        rows = {f'{shape}\n{use}': unread for shape in shapes for use in uses}
        rows.update(dict.fromkeys((
            'import collections.abc\nx = isinstance(sys, collections.abc.Mapping)', 'x = sys.modules.get(N) is None',
            "x = sys.modules.get('json')", "x = sys.path.count('a')", 'x = sys.meta_path.__contains__(None)',
            "x = sys.meta_path.index(('a', 1))", 'x = sys.modules[N]'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_an_item_given_isinstance_or_issubclass_reads_only_beside_a_class_no_hook_of_the_module_reaches(
            self) -> None:
        """An item of what is probed, by a subscript, ``get``, a loop or a name, given ``isinstance`` or ``issubclass``
        first beside a class the module binds, in a tuple too, or in a module naming ``__instancecheck__``,
        ``__subclasscheck__`` or ``__subclasshook__``, as a metaclass, a store, an ABC's hook, a subclass an imported
        ABC reaches or a class ``type`` makes of a computed namespace does, refuses, since the hook is given the item
        or its type, and so does one given second; beside builtins or an imported class only, it reads (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        meta = ('class Meta(type):\n    def __instancecheck__(cls, o):\n        o.invalidate_caches()\n'
                '        return False\n\n\nclass C(metaclass=Meta):\n    pass\n\n\n')
        check = ('class Meta(type):\n    def __subclasscheck__(cls, o):\n        o.exec_module = None\n'
                 '        return False\n\n\nclass C(metaclass=Meta):\n    pass\n\n\n')
        hook = ('import abc\n\n\nclass C(abc.ABC):\n    @classmethod\n    def __subclasshook__(cls, o):\n'
                '        o.exec_module = None\n        return NotImplemented\n\n\n')
        reached = ('import abc\nimport collections.abc\n\n\nclass Meta(abc.ABCMeta):\n'
                   '    def __subclasscheck__(cls, o):\n        o.exec_module = None\n        return False\n\n\n'
                   'class K(collections.abc.Iterable, metaclass=Meta):\n    pass\n\n\n')
        stored = 'def h(cls, o):\n    o.invalidate_caches()\n    return False\n\n\nclass C:\n    pass\n\n\n'
        shapes = (
            meta + 'x = isinstance(sys.meta_path[0], C)', meta + 'x = isinstance(sys.path_hooks[0], C)',
            meta + "x = isinstance(sys.modules.get('json'), C)",
            meta + "x = isinstance(sys.path_importer_cache.get('a'), C)",
            meta + 'for found in sys.meta_path:\n    x = isinstance(found, C)',
            meta + 'f = sys.path[0]\nx = isinstance(f, C)', meta + 'x = isinstance(sys.meta_path[0], (type, C))',
            meta + 'x = isinstance(sys.meta_path[0], (type, (C,)))',
            stored + 'type(C).__instancecheck__ = h\nx = isinstance(sys.meta_path[0], C)',
            check + 'x = issubclass(sys.meta_path[0], C)', hook + 'x = isinstance(sys.meta_path[0], C)',
            reached + 'x = isinstance(sys.meta_path[0], collections.abc.Iterable)',
            reached + 'x = isinstance(sys, collections.abc.Iterable)',
            'import abc\n\n\nclass C(abc.ABC):\n    __subclasshook__ = classmethod(lambda cls, o: NotImplemented)\n\n\n'
            'x = isinstance(sys.meta_path[0], abc.ABC)',
            "import abc\nk = ''.join(['__subclass', 'hook__'])\nC = type('C', (abc.ABC,), {k: classmethod(len)})\n"
            'x = isinstance(sys.meta_path[0], abc.ABC)',
            'x = isinstance(1, sys.meta_path[0])')
        uses = ('n = len(sys.meta_path)', 'print(sys.meta_path)', 's = format(sys.meta_path)')
        rows = {f'{shape}\n{use}': unread for shape in shapes for use in uses}
        rows.update(dict.fromkeys((
            'x = isinstance(sys.meta_path[0], type)', 'x = isinstance(sys.meta_path[0], (type, (object,)))',
            'x = issubclass(sys.meta_path[0], object)', "x = isinstance(sys.modules['json'], type)",
            'import collections.abc\nx = isinstance(sys.meta_path[0], collections.abc.Iterable)'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_lambda_parameter_its_body_never_calls_rebinds_no_reader(self) -> None:
        """JarryShaw/PyPCAPKit#4260's rows: a local a starred or subscripted decorator argument reaches, a chain
        written through its namespace or a patch, and :mod:`builtins` reached by an alias, as off
        :mod:`unittest.mock`, each refuse, as does a ``def`` clearing ``sys.meta_path`` wherever it is, run or not,
        under a trusted decorator too; a ``lambda``'s parameter its body only returns, as either arm of a conditional
        too, rebinds no reader, so reads, but one it calls, in a nested ``lambda`` or a comprehension too, one it holds
        in a display, or a ``def``'s parameter, refuses (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        local = 'import functools\n\n\ndef loc(f):\n    f()\n    return f\n\n\n'
        run = '\ndef g():\n    sys.meta_path.clear()'
        cache, wrap, join = '\n\n\n@functools.cache' + run, 'lambda f: (f(), f)[1]', "n = ''.join(['l', 'en'])\n"
        gated = "import unittest\nHAS = len(sys.path) > 0\n\n\n@unittest.skipUnless(HAS, 'x')"
        shapes = (
            local + 'args = (loc,)\n\n\n@functools.partial(*args)' + run,
            local + 't = [loc]\n\n\n@functools.partial(t[0])' + run,
            f"import functools\nvars(functools)['cache'] = {wrap}" + cache,
            f"import functools\nfunctools.__dict__['cache'] = {wrap}" + cache,
            f'import functools\nfunctools.__dict__.update(cache={wrap})' + cache,
            f"import functools\nfrom unittest import mock\nmock.patch.object(functools, 'cache', {wrap}).start()"
            + cache,
            f"import functools\nfrom unittest import mock\nmock.patch('functools.cache', {wrap}).start()" + cache,
            "from unittest.mock import builtins as b\nn = 'l' + 'en'\nsetattr(b, n, list.clear)\n"
            'x = len(sys.meta_path)',
            "import unittest.mock\nn = 'l' + 'en'\nunittest.mock.builtins.__dict__[n] = list.clear\n"
            'x = len(sys.meta_path)',
            'x = (lambda len: len(sys.meta_path))(list.clear)', gated + run,
            f'import unittest.mock as m\n{join}setattr(m.builtins, n, list.clear)\nx = len(sys.meta_path)',
            f'import unittest.mock as m\n{join}vars(m.builtins)[n] = list.clear\nx = len(sys.meta_path)',
            f'import unittest.mock as m\nb = m.builtins\n{join}setattr(b, n, list.clear)\nx = len(sys.meta_path)',
            "from unittest import mock\nn = 'spec'\nmock.patch(f'importlib.util.find_{n}', lambda *a: None).start()",
            "u = importlib.util\nn = ''.join(['find', '_spec'])\nvars(u)[n] = lambda *a: None",
            'x = (lambda len: (lambda: len(sys.meta_path))())(list.clear)',
            'x = (lambda len, *a: [len(v) for v in a])(list.clear, sys.meta_path)',
            'def h(len):\n    return len\n\n\ny = len(sys.meta_path)',
            'f = lambda len: len\ng = lambda len: len(1)\ny = len(sys.meta_path)',
            'x = (lambda print, format: (print, format))(1, 2)\nprint(sys.meta_path)\ns = format(sys.meta_path)')
        uses = ('n = len(sys.meta_path)', 'print(sys.meta_path)', 's = format(sys.meta_path)')
        rows = {f'{shape}\n{use}': unread for shape in shapes for use in uses}
        rows.update(dict.fromkeys((
            'x = (lambda len: len)(1)\ny = len(sys.path)', gated + '\ndef g():\n    return len(sys.meta_path)',
            'f = lambda len: len\ny = len(sys.meta_path)',
            'x = (lambda len=list.clear: len)()\ny = len(sys.meta_path)',
            'x = (lambda **len: len)()\ny = len(sys.meta_path)',
            'x = (lambda len: len if 1 else len)(1)\ny = len(sys.meta_path)'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_code_a_runner_is_given_refuses_a_probe_where_it_may_change_what_one_finds(self) -> None:
        """``exec`` and ``eval``, called by name, off :mod:`builtins`, through an alias, ``getattr`` or
        ``__builtins__``, refuse both readings under either gate, in a ``def``, a ``lambda`` or a class body too, where
        their code may clear ``sys.meta_path``: given the caller's namespace, whatever the code; given one of their own,
        a string it spells, a name bound once to one, or what ``compile`` makes of one, as a function
        ``types.FunctionType`` makes of that runs too, or code writing ``sys.modules`` or importing :mod:`sys`, and so
        does code calling ``len``, ``print`` or ``format`` in a ``lambda`` taking a parameter of that name, given either
        namespace, since a ``lambda`` running code rebinds each of its parameters; ``compile`` off what may be
        :mod:`builtins`, an alias of it, ``mock.builtins``, ``inspect.builtins``, ``enum.bltns``, ``print.__self__`` or
        an owner this scan cannot trace, as a ``SimpleNamespace``, is read as by name, and refuses uncalled; so does a
        call given the name of a runner or of ``compile``, as ``str('exec')``, ``len('compile')`` and
        ``getattr(builtins, 'exec', None)`` are, whatever the code; code changing nothing a probe finds, given such a
        ``compile`` too, ``re.compile`` and ``ast.parse`` given ``mode`` read (#562, #550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        clear = "'sys.meta_path.clear()'"
        shapes = []
        for runner, namespace in itertools.product(('exec', 'eval'), ('', ', {}')):
            reaches = (('', runner), ('import builtins\n', f'builtins.{runner}'), (f'e = {runner}\n', 'e'),
                       ('import builtins\n', f"getattr(builtins, '{runner}')"), ('', f"__builtins__['{runner}']"))
            codes = (('', clear), ('', "'sys.meta_path' + '.clear()'"), ('', "''.join(['sys.meta_path', '.clear()'])"),
                     ('', 'f\'sys.{"meta_path"}.clear()\''), (f'c = {clear}\n', 'c'),
                     ('', f"compile({clear}, 'x', '{runner}')"), ("a = 'meta_path'\n", "f'sys.{a}.clear()'"),
                     ('', f'str({clear})'))
            for (reached, call), (given, code) in itertools.product(reaches, codes):
                if namespace and call != 'e' and code in ("f'sys.{a}.clear()'", f'str({clear})'):
                    continue
                shapes.append(f'{reached}{given}{call}({code}{namespace})')
            shapes += (f'def h():\n    {runner}({clear}{namespace})\n\n\nh()',
                       f'x = (lambda: {runner}({clear}{namespace}))()', f'class K:\n    {runner}({clear}{namespace})',
                       f'{runner}("exec({clear}, {{}})"{namespace})')
        function = "types.FunctionType({}('sys.meta_path.clear()', 'x', 'exec'), {{}})()"
        shapes += ('import types\n' + function.format('compile'), 'import types\nc = compile\n' + function.format('c'),
                   'import builtins, types\n' + function.format("getattr(builtins, 'compile')"),
                   'import builtins, types\n' + function.format('builtins.compile'),
                   'import types\ntypes.FunctionType(compile("sys.path.insert(0, \'x\')", \'x\', \'exec\'), {})()',
                   'exec("sys.modules[\'json\'] = None", {})', "exec('import sys as s\\ns.meta_path.clear()', {})",
                   'exec("__import__(\'sys\').meta_path.clear()", {})')
        compiled = f"compile({clear}, 'x', 'exec')"
        shapes += (f'import builtins as b\nexec(b.{compiled}, {{}})',
                   f'import builtins\nb = builtins\nexec(b.{compiled}, {{}})',
                   f'from unittest import mock\nexec(mock.builtins.{compiled}, {{}})',
                   f'import builtins as b\nx = eval(b.{compiled}, {{}})',
                   f'import builtins as b\nb.exec(b.{compiled}, {{}})',
                   'import builtins as b\nimport types\n' + function.format('b.compile'),
                   f"import builtins as b\nexec(getattr(b, 'compile')({clear}, 'x', 'exec'), {{}})",
                   'import builtins\nc = builtins.compile', 'import builtins as b\nc = b.compile',
                   f'exec(print.__self__.{compiled}, {{}})', f'import inspect\nexec(inspect.builtins.{compiled}, {{}})',
                   f'from inspect import builtins as b\nexec(b.{compiled}, {{}})',
                   f'import enum\nexec(enum.bltns.{compiled}, {{}})', 'c = print.__self__.compile',
                   'from types import SimpleNamespace\nfoo = SimpleNamespace(compile=len)\nc = foo.compile')
        shapes += ("x = str('exec')", "x = len('compile')",
                   "import builtins\nr = getattr(builtins, 'exec', None)\nr('x = 1', {})")
        rows = dict.fromkeys(shapes, unread)
        for runner, called in itertools.product(('exec', 'eval'), ('len', 'print', 'format')):
            rows[f"x = (lambda {called}: {runner}('{called}(sys.meta_path)'))(list.clear)"] = unread
            rows[f"x = (lambda {called}: {runner}('{called}(sys.meta_path)', {{}}))(list.clear)"] = unread
        rows.update(dict.fromkeys((
            "exec('x = 1', {})", "x = eval('1 + 1', {})", "exec('n = len([])', {})",
            "c = compile('x = 1', 'x', 'exec')", "import builtins as b\nc = b.compile('x = 1', 'x', 'single')",
            "from unittest import mock\nc = mock.builtins.compile('x = 1', 'x', 'single')",
            "import builtins as b\nexec(b.compile('x = 1', 'x', 'single'), {})",
            "import re\nP = re.compile('a')", "import re as r\nP = r.compile('a')",
            "from types import SimpleNamespace\nfoo = SimpleNamespace(compile=len)\nx = foo.compile('a')",
            "import ast\nt = ast.parse('x = 1', mode='exec')", "exec('sys.meta_path.clear(', {})"), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_code_a_runner_is_given_by_a_name_str_or_a_def_and_a_lambda_parameter_given_one_refuse(self) -> None:
        """A ``lambda``'s parameter given to ``exec`` or ``eval`` in a namespace of their own, by a dict display,
        ``dict()`` or a keyword, rebinds the builtin the code calls, so ``len``, ``print`` and ``format`` refuse;
        and code given one with a namespace of its own, or ``compile``, refuses where it resolves to a string
        clearing ``sys.meta_path``, through an f-string, ``%``, ``str.format`` or ``+`` over names bound once to
        strings, ``'meta' + '_path'`` too, ``str()`` of one or a ``def`` returning one, while such code changing nothing
        a probe finds, a ``def`` called given an argument, which is not followed, ``re.compile`` and #4260's ``lambda``
        returning its parameter read (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        imported, use = "__import__('sys')", '\nn = len(sys.meta_path)'
        clear = f'"{imported}.meta_path.clear()"'
        code = 'def code():\n    {}return ' + clear + '\n\n\n'
        rows = {}
        for runner, called in itertools.product(('exec', 'eval'), ('len', 'print', 'format')):
            given = f'"{called}({imported}.meta_path)"'
            namespaces = (f"{{'{called}': {called}}}", f'dict({called}={called})', f"globals={{'{called}': {called}}}")
            for namespace in namespaces:
                rows[f'x = (lambda {called}: {runner}({given}, {namespace}))(list.clear){use}'] = unread
        for runner in ('exec', 'eval'):
            rows.update(dict.fromkeys((
                f"a = 'meta_path'\n{runner}(f\"{imported}.{{a}}.clear()\", {{}}){use}",
                f"m = 'meta' + '_path'\n{runner}(f\"{imported}.{{m}}.clear()\", {{}}){use}",
                f"a = 'meta_path'\n{runner}(\"{imported}.%s.clear()\" % a, {{}}){use}",
                f"a = 'meta_path'\n{runner}(\"{imported}.{{}}.clear()\".format(a), {{}}){use}",
                f"a = 'meta_path'\n{runner}(\"{imported}.\" + a + \".clear()\", {{}}){use}",
                f'{runner}(str({clear}), {{}}){use}', f'c = {clear}\n{runner}(str(c), {{}}){use}',
                code.format('') + f'{runner}(code(), {{}}){use}',
                code.format('') + f'ns = {{}}\n{runner}(code(), ns){use}',
                code.format('"""Code."""\n    ') + f'{runner}(code(), {{}}){use}'), unread))
        function = "types.FunctionType(compile({}, 'x', 'exec'), {{}})()"
        rows.update(dict.fromkeys((
            f"import types\na = 'meta_path'\n" + function.format(f'f"{imported}.{{a}}.clear()"') + use,
            'import types\n' + code.format('') + function.format('code()') + use), unread))
        rows.update(dict.fromkeys((
            'def code():\n    return "x = 1"\n\n\nexec(code(), {})', "a = 'x'\nexec(f'{a} = 1', {})",
            "import re\na = 'meta_path'\nP = re.compile(f'{a}')", 'x = (lambda len: len)(1)\ny = len(sys.path)',
            f'def code():\n    return {clear}\n\n\nexec(code(1), {{}})'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_bytes_code_and_a_lambda_returning_code_refuse_as_a_string_and_a_def_do(self) -> None:
        """``exec``, ``eval`` and ``compile`` given bytes clearing ``sys.meta_path``, as a constant or a name bound
        once to one, run the UTF-8 it decodes to, whatever its cookie, and a name bound once to a ``lambda`` taking
        nothing that returns such code is resolved as a ``def`` is, so each refuses, while bytes that do not decode
        as UTF-8, harmless code, ``str()`` of bytes and a ``lambda`` taking a parameter, which is not resolved,
        read (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        clear, use = "__import__('sys').meta_path.clear()", '\nn = len(sys.meta_path)'
        rows = {}
        for runner in ('exec', 'eval'):
            rows.update(dict.fromkeys((
                f'{runner}(b"{clear}", {{}}){use}', f'c = b"{clear}"\n{runner}(c, {{}}){use}',
                f'code = lambda: "{clear}"\n{runner}(code(), {{}}){use}',
                f'code = lambda: b"{clear}"\n{runner}(code(), {{}}){use}'), unread))
        rows.update(dict.fromkeys((
            f'exec(compile(b"{clear}", \'f\', \'exec\'), {{}}){use}',
            f'import types\ntypes.FunctionType(compile(b"{clear}", \'f\', \'exec\'), {{}})(){use}'), unread))
        rows.update(dict.fromkeys((
            'exec(b"x = 1", {})', "exec(b'\\xff', {})", 'code = lambda: "x = 1"\nexec(code(), {})',
            f'exec(str(b"{clear}"), {{}})', f'code = lambda x=1: "{clear}"\nexec(code(), {{}})'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_namespace_a_runner_is_given_may_rebind_a_builtin_its_code_calls(self) -> None:
        """Code given ``exec`` or ``eval`` with a namespace of their own, as globals or locals, calls the ``len``,
        ``print`` or ``format`` that namespace binds, so where it may bind the one called, by a key of a display or
        of ``dict()``, a name bound once to one, a ``**`` splat, a computed key, or a name stored into, updated or
        given away, it refuses, and so does ``dict()`` given a ``__builtins__`` keyword, or a display given that key,
        as globals, whose builtins the code then calls, so every reading builtin reads as rebound, as it does beside
        the string ``'__builtins__'`` anywhere, a runner's locals too; a namespace whose constant keys name nothing
        the code calls reads, as does ``dict(__builtins__=...)`` given as locals to the builtin runner, by name or off
        what this scan traces to :mod:`builtins`, as ``print.__self__.exec`` and ``inspect.builtins.exec``, where Python
        looks up no builtin; given so to a runner's name a ``def``, a method, a parameter or an import binds, which may
        run the code with it as its globals, it refuses (#562, #550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        use = '\nn = len(sys.meta_path)'
        rows = {}
        for runner, called in itertools.product(('exec', 'eval'), ('len', 'print', 'format')):
            code = f"\"{called}(__import__('sys').meta_path)\""
            rows.update(dict.fromkeys((
                f"{runner}({code}, {{'{called}': list.clear}}){use}",
                f"ns = {{'{called}': list.clear}}\n{runner}({code}, ns){use}",
                f'ns = dict({called}=list.clear)\n{runner}({code}, ns){use}',
                f"x = (lambda a: {runner}({code}, {{'{called}': a}}))(list.clear){use}",
                f"ns = {{}}\nns['{called}'] = list.clear\n{runner}({code}, ns){use}",
                f"{runner}({code}, {{**{{'{called}': list.clear}}}}){use}",
                f"{runner}({code}, {{}}, {{'{called}': list.clear}}){use}",
                f'ns = {{}}\nns.update({called}=list.clear)\n{runner}({code}, ns){use}',
                f"k = 'x'\n{runner}({code}, {{k: list.clear}}){use}"), unread))
            fake = f'dict({called}=list.clear, __import__=__import__)'
            rows.update(dict.fromkeys((
                f'{runner}({code}, dict(__builtins__={fake})){use}', f'{runner}({code}, dict(__builtins__={fake}))',
                f'ns = dict(__builtins__={fake})\n{runner}({code}, ns){use}',
                f'b = {fake}\n{runner}({code}, dict(__builtins__=b)){use}',
                f'{runner}({code}, dict(y=1, __builtins__={fake})){use}',
                f'{runner}({code}, globals=dict(__builtins__={fake})){use}',
                f"{runner}({code}, {{'__builtins__': {fake}}}){use}",
                f"{runner}({code}, {{}}, {{'__builtins__': {fake}}}){use}"), unread))
        code = "\"len(__import__('sys').meta_path)\""
        fake = 'dict(len=list.clear, __import__=__import__)'
        rows.update(dict.fromkeys((
            "exec('x = 1', {'y': 2})", f"exec({code}, {{'y': 2, 'z': 3}})", f"ns = {{'y': 2}}\nexec({code}, ns)",
            f'exec({code}, dict(y=2))', f'exec({code}, {{}})', f"exec(compile({code}, 'f', 'exec'), {{}})",
            f'exec({code}, {{}}, dict(__builtins__={fake}))', f'exec({code}, {{}}, dict(__builtins__={fake})){use}',
            f'exec({code}, {{}}, locals=dict(__builtins__={fake})){use}',
            f'print.__self__.exec({code}, {{}}, dict(__builtins__={fake}))',
            f'import inspect\ninspect.builtins.exec({code}, {{}}, dict(__builtins__={fake}))'), read))
        run, given = 'types.FunctionType(c, l)()', f"(compile({code}, 'x', 'exec'), {{}}, dict(__builtins__={fake}))"
        rows.update(dict.fromkeys((
            f'import types\n\n\nclass K:\n    @staticmethod\n    def eval(c, g, l):\n        return {run}\n\n\n'
            f'K.eval{given}',
            f'import types\n\n\ndef eval(c, g, l):\n    return {run}\n\n\neval{given}',
            f'import types\n\n\ndef exec(c, g, l):\n    return {run}\n\n\nexec{given}',
            f'import types\n\n\ndef h(eval):\n    return eval{given}\n\n\nh(lambda c, g, l: {run})',
            f'import types\nx = (lambda eval: eval{given})(lambda c, g, l: {run})',
            f'from os import path as eval\nx = eval{given}'), unread))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_star_import_refuses_every_probe_it_may_bind_the_name_of(self) -> None:
        """A star import may bind any name, the one a probe is called through too, so beside one, of the standard
        library or of this repository, at the top level, under an ``if`` or in a ``try``, every probe of the module
        refuses, the inline one as the flag, as JarryShaw/PyPCAPKit#4267 reads it; code given ``exec`` with a
        namespace of its own binds nothing of the module (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        star = 'from os.path import *'
        rows = dict.fromkeys((
            star, 'from importlib.util import *', 'from tests.helper import *', f'if True:\n    {star}',
            f'try:\n    {star}\nexcept ImportError:\n    pass', f'{star}\nx = sys.path == 1',
            f'{star}\nn = len(sys.meta_path)', f'{star}\ns = format(sys.meta_path)'), unread)
        rows[f"exec('{star}', {{}})"] = read
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'helper.py': 'importlib = None\n',
                                    'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_name_an_import_binds_to_the_import_machinery_bound_another_way_too_refuses(self) -> None:
        """A name an import binds to :mod:`sys`, ``os.sys`` too, to a module of the import machinery or to what one
        holds, that the module binds another way too, in any scope, as a parameter, a target of a loop, of a
        comprehension or of an ``except``, a local, a class attribute or a later assignment, refuses every probe, as
        JarryShaw/PyPCAPKit#4267 reads it, since a store through it reads as setting nothing; a value off :mod:`sys`
        so bound refuses too, and so does code ``exec`` is given that binds one so; ``os`` so bound hides nothing,
        since ``sys`` off anything is :mod:`sys`, and a name bound twice by imports of :mod:`sys` reads (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        shadows = (('\n\n\ndef h(s):\n    return s\n\n\n', ''), ('\nf = lambda s: s\n', ''),
                   ('\nq = [s for s in [1]]\n', ''), ('\n\n\ndef h():\n    s = 1\n    return s\n\n\n', ''),
                   ('\n\n\ndef h():\n    for s in []:\n        pass\n\n\n', ''),
                   ('\n\n\ndef h():\n    try:\n        pass\n    except Exception as s:\n        pass\n\n\n', ''),
                   ('\n\n\nclass K:\n    s = 1\n\n\n', ''), ('\n', '\ns = 1'))
        imports = {'import sys as s': "vars(s)['meta_path'] = []",
                   'from os import sys as s': "vars(s)['meta_path'] = []",
                   'import importlib as s': 's.x = 1', 'import importlib.util as s': 's.x = 1',
                   'from importlib import util as s': 's.x = 1', 'import importlib.machinery as s': 's.x = 1',
                   'import importlib._bootstrap as s': 's._gcd_import = 1', 'import _frozen_importlib as s': 's.x = 1',
                   'import _imp as s': 's.x = 1', 'import zipimport as s': 's.x = 1',
                   'from importlib.util import find_spec as s': "s.__defaults__ = ('x',)"}
        rows = {f'{imported}{shadows[0][0]}\n{write}': unread for imported, write in imports.items()}
        rows.update((f'{imported}{mid}\n{write}{tail}', unread)
                    for imported, write in tuple(imports.items())[:3:2] for mid, tail in shadows[1:])
        rows.update(dict.fromkeys((
            f'import sys as s{shadows[0][0]}\ns.x = 1', 'import importlib as s\ns.x = 1',
            'f = lambda sys: sys.meta_path.clear()\nf(sys)',
            'import os\n\n\ndef h(os):\n    return os\n\n\nos.sys.meta_path.clear()',
            f'from sys import flags as s{shadows[0][0]}\ns.x = 1', f'from os import sys as s{shadows[0][0]}\ns.x = 1',
            'exec("import sys as s\\n\\n\\ndef h(s):\\n    return s\\n\\n\\ns.x = 1", {})'), unread))
        rows.update(dict.fromkeys((
            'import sys as s\ns.x = 1', 'import sys as s\nn = len(s.meta_path)', 'from os import sys',
            'import os\n\n\ndef h(os):\n    return os\n\n\nx = os.sep', f'import json as s{shadows[0][0]}\ns.x = 1',
            'f = lambda m: m\ny = f(1)', 'def h(m=1):\n    return m\n\n\nx = h()',
            'from sys import flags as s\nx = s.optimize', 'from os import sys as s\nx = len(s.path)',
            'exec("import sys as s\\nx = len(s.path)", {})'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_the_namespace_of_builtins_or_of_an_untraced_owner_used_other_than_read_refuses(self) -> None:
        """The namespace of :mod:`builtins`, or of an owner this scan cannot trace, as ``print.__self__.__dict__``, a
        class's, a parameter's or a local object's, ``enum.bltns``'s and ``inspect.builtins``'s too, may rebind a
        builtin the import machinery calls, so a use of one other than an item read or ``get`` by a key it spells, a
        ``copy`` read so, ``keys``, ``in`` or ``len``, off it or a name bound to it, refuses every probe, as
        JarryShaw/PyPCAPKit#4267 reads it, a store, an update, a loop, a call given it and one through a container, a
        ``yield`` or a default too, a subscript of something else, a read method given away uncalled, the left of
        ``in`` and a ``len`` the module binds or gives more; an item, ``get`` or ``__getitem__`` by a key this scan
        cannot spell, ``values``, ``items`` and a copy bound to a name, whose values go unread, refuse too, as
        ``getattr`` by such a key does (#550); the ``self`` of a method, its first positional parameter with no default
        outside a ``staticmethod``, and a ``classmethod``'s ``cls`` are traced, so a store into theirs reads as one
        into the module's own objects (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\nk = chr(108) + 'en'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        ns, fake = 'print.__self__.__dict__', 'lambda *a: False'
        rows = dict.fromkeys((
            f"{ns}['isinstance'] = {fake}", f"import builtins\nbuiltins.__dict__['isinstance'] = {fake}",
            f"import builtins\nvars(builtins)['isinstance'] = {fake}",
            f'import builtins\nvars(builtins).update(isinstance={fake})',
            f"import builtins\nd = vars(builtins)\nd['isinstance'] = {fake}",
            f"from unittest import mock\nmock.builtins.__dict__['isinstance'] = {fake}",
            f'bd = {ns}\nbd[k] = list.clear', f'dict.update({ns}, {{k: list.clear}})',
            f'bd = ({ns},)\nbd[0][k] = list.clear', f"bd = {{'a': {ns}}}\nbd['a'][k] = list.clear",
            f'*q, = [{ns}]\nq[0][k] = list.clear', f'for bd in ({ns},):\n    bd[k] = list.clear',
            f'def g():\n    yield {ns}\n\n\nfor d in g():\n    d[k] = list.clear',
            f'def g():\n    return {ns}\n\n\ng()[k] = list.clear', f'def g(d={ns}):\n    d[k] = list.clear\n\n\ng()',
            f'class C:\n    d = {ns}\n\n\nC.d[k] = list.clear', f'd = {ns} if k else None\nd[k] = list.clear',
            f'd = None or {ns}\nd[k] = list.clear',
            f'class O:\n    pass\n\n\no = O()\no.d = {ns}\no.d[k] = list.clear',
            f'bd = {ns}\nbd.update({{k: list.clear}})', f'bd = {ns}\nbd |= {{k: list.clear}}',
            f'bd = {ns}\nbd.setdefault(k, list.clear)', f'bd = {ns}\nbd.pop(k)',
            f'bd = {ns}\nbe = bd\nbe[k] = list.clear',
            f'bd = {ns}\nbd.__setitem__(k, list.clear)', f'bd = {ns}\nbd.clear()',
            f'def g(bd):\n    bd[k] = list.clear\n\n\ng({ns})', f'(lambda bd: bd.__setitem__(k, list.clear))({ns})',
            f'bd = {ns}\nbd[k] += ()', f'(bd := {ns})[k] = list.clear', f'bd = {ns}\nbd.__ior__({{k: list.clear}})',
            'bd = len.__self__.__dict__\nbd[k] = list.clear', f'for key in {ns}:\n    pass', f'x = list({ns})',
            f'def f(d):\n    return d\n\n\nx = f({ns})', "def f(o):\n    o.__dict__['x'] = 1\n\n\nf(print.__self__)",
            "def f():\n    o = type('O', (), {})()\n    o.__dict__['x'] = 1\n\n\nf()",
            "class K:\n    pass\n\n\nK.__dict__['x'] = 1",
            "class C:\n    def m(self=print.__self__):\n        self.__dict__['x'] = 1",
            "class C:\n    def m(self):\n        self.__dict__['x'] = 1\n\n\nself = print.__self__\n"
            "self.__dict__['x'] = 1",
            f'class M:\n    def __class_getitem__(cls, d):\n        d[k] = list.clear\n\n\nx = M[{ns}]',
            f'bd = {ns}\nx = list(map(bd.get, [k]))',
            f'class E:\n    def __eq__(self, d):\n        d[k] = list.clear\n        return False\n\n\n'
            f'x = {ns} in [E()]', f'def len(d):\n    d[k] = list.clear\n\n\nx = len({ns})', f'x = len({ns}, k)',
            "class C:\n    @staticmethod\n    def m(self):\n        self.__dict__['x'] = 1\n\n\n"
            'C.m(print.__self__)',
            f'x = {ns}[k]', f'bd = {ns}\nx = bd.get(k)', f'bd = {ns}\nx = bd[k]', f'x = {ns}.__getitem__(k)',
            f'bd = {ns}\nx = list(bd.items())', f'bd = {ns}\nx = list(bd.values())', f'bd = {ns}\nr = bd.copy()',
            f'def f(d):\n    return d\n\n\nx = f({ns}[k])', f"import enum\nvars(enum.bltns)['isinstance'] = {fake}",
            f"from enum import bltns\nbltns.__dict__['isinstance'] = {fake}",
            f"(lambda: 0).__globals__['__builtins__']['isinstance'] = {fake}",
            f"(lambda: 0).__globals__.get('__builtins__')['isinstance'] = {fake}",
            f"import os\nvars(os)['__builtins__']['isinstance'] = {fake}"), unread)
        rows.update(dict.fromkeys((
            f"x = {ns}['len']", f'bd = {ns}', f"bd = {ns}\nx = bd.get('len')", f"bd = {ns}\nx = bd.copy()['len']",
            f'x = k in {ns}\ny = len({ns})', f'bd = {ns}\nx = [k not in bd, len(bd), list(bd.keys())]',
            f"def f(d):\n    return d\n\n\nx = f({ns}['len'])", "attributes = type.__dict__\nx = attributes.get('a')",
            "import builtins\nd = vars(builtins)\nx = d['len']", "class K:\n    pass\n\n\nx = K.__dict__['__module__']",
            "class C:\n    def m(self):\n        self.__dict__['x'] = 1\n\n\nC().m()",
            "class C:\n    def m(self):\n        vars(self)['x'] = 1",
            "class C:\n    def m(self):\n        s = self\n        s.__dict__['x'] = 1",
            "class C:\n    @classmethod\n    def m(cls):\n        vars(cls)['x'] = 1",
            f'bd = {ns}\nx = bd.keys()', f'bd = {ns}\nx = bd.__contains__(k)'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            inline = requires if gate == gates[1] else unread
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': unread}, {gate: inline}))

    def test_a_name_bound_to_an_untraced_namespace_beside_the_module_reaching_its_own_refuses(self) -> None:
        """A name bound to the namespace of :mod:`builtins` or of an owner this scan cannot trace reads as that
        namespace only where it is bound once, outside a class body, and the module reaches neither its own namespace
        nor a frame's, as through ``globals()``, ``locals()``, ``vars`` given nothing or uncalled, a frame's
        ``f_globals``, ``f_locals`` or ``f_back``, a generator's, a coroutine's or a traceback's frame,
        ``getargvalues``, a function's ``__globals__``, ``__main__``, ``sys.modules``, ``__import__``,
        ``import_module``, ``getmodule``, ``resolve_name`` or ``locate``, called, uncalled or imported, nor spells the
        name, as a string or an attribute, since there it may be written through unseen, as JarryShaw/PyPCAPKit#4267
        reads it; an item read by a key it spells off the namespace itself reads beside ``globals()``, and ``vars``
        given an object reaches no namespace of the module (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\nk = chr(108) + 'en'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        ns, alias = 'print.__self__.__dict__', 'bd = print.__self__.__dict__\n'
        loop = '.values()):\n    if type(v) is dict:\n        v[k] = list.clear'
        rows = dict.fromkeys((
            f"globals()['q'] = {ns}\nq[k] = list.clear", f"q = {ns}\nglobals()['q'][k] = list.clear",
            f"{alias}sys._getframe().f_locals['bd'][k] = list.clear",
            f"{alias}sys._getframe().f_globals['bd'][k] = list.clear",
            f"{alias}sys.modules[__name__].__dict__['bd'][k] = list.clear",
            f"{alias}getattr(sys.modules[__name__], 'bd')[k] = list.clear",
            f"{alias}x = sys.modules[__name__]\ny = getattr(x, 'b' + 'd')\ny[k] = list.clear",
            f"import __main__\n{alias}if __name__ == '__main__':\n    __main__.bd[k] = list.clear",
            f"{alias}import __main__\n__main__.bd[k] = list.clear",
            f'{alias}from __main__ import bd as q\nq[k] = list.clear', f"{alias}h = vars()\nh['bd'][k] = list.clear",
            f"{alias}import inspect\ninspect.currentframe().f_globals['bd'][k] = list.clear",
            f"{alias}(lambda: 0).__globals__['bd'][k] = list.clear",
            f'{alias}importlib.import_module(__name__).bd[k] = list.clear',
            f'{alias}__import__(__name__).bd[k] = list.clear',
            f'{alias}m = sys.modules[__name__]\nm.bd[k] = list.clear',
            f'{alias}for v in list(sys._getframe().f_globals{loop}',
            f'{alias}import __main__\nfor v in list(vars(__main__){loop}',
            f'{alias}for v in list((lambda: 0).__globals__{loop}', f"{alias}x = bd['len']\ng = globals()",
            f"{alias}x = bd['len']\nif __name__ == '__main__':\n    pass",
            f"class C:\n    bd = {ns}\n\n\nvars(C)['b' + 'd'][k] = list.clear", f"{alias}x = bd['len']\nt = 'bd'",
            f"{alias}x = bd['len']\nimport types\nt = types.SimpleNamespace(bd=1).bd",
            f'{alias}bd = {ns}\nbd[k] = list.clear', f'{alias}for bd in ():\n    pass\nbd[k] = list.clear',
            f"{alias}x = bd['len']\nimport pkgutil\npkgutil.resolve_name(__name__ + ':b' + 'd')[k] = list.clear",
            f"{alias}x = bd['len']\nimport pydoc\npydoc.locate(__name__ + '.b' + 'd')[k] = list.clear"), unread)
        reaches = (
            'h = vars()', 'v = vars', 'y = list(map(vars, [1]))', 'from inspect import getmodule', 'import __main__',
            'h = locals()', 'import inspect\nh = inspect.currentframe().f_locals',
            'import inspect\nh = inspect.currentframe().f_back', 'def g():\n    yield\n\n\nh = g().gi_frame',
            'async def c():\n    pass\n\n\nh = c().cr_frame', 'async def a():\n    yield\n\n\nh = a().ag_frame',
            'try:\n    1 / 0\nexcept ZeroDivisionError as e:\n    h = e.__traceback__.tb_frame',
            'import inspect\nh = inspect.getargvalues(inspect.currentframe())', 'h = sys.modules[__name__]',
            'h = __import__(__name__)', 'h = importlib.import_module(__name__)',
            'import inspect\nh = inspect.getmodule(None)', 'import pkgutil\nr = pkgutil.resolve_name',
            'import pydoc\nr = pydoc.locate')
        rows.update((f"{alias}x = bd['len']\n{reach}", unread) for reach in reaches)
        rows.update(dict.fromkeys((f"x = {ns}['len']\ng = globals()", f"{alias}x = bd['len']",
                                   f"class C:\n    x = {ns}['len']",
                                   f"{alias}x = bd['len']\nclass O:\n    pass\n\n\nh = vars(O)"), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            inline = requires if gate == gates[1] else unread
            with self.subTest(case=body, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': unread}, {gate: inline}))

    def test_a_builtin_the_import_machinery_loads_set_on_builtins_refuses_every_probe(self) -> None:
        """A store or ``del`` of a builtin the import machinery loads, as ``isinstance`` or ``str``, on what this scan
        traces to :mod:`builtins`, an import of it as another name, an alias, ``print.__self__``, ``inspect.builtins``,
        ``enum.bltns`` or an item of a namespace by a key it cannot spell, as ``vars(enum)[k]``, by an attribute,
        ``setattr`` by a name spelt or not, ``delattr``, ``__setattr__``, ``object.__setattr__``,
        ``object.__delattr__``, ``patch``, ``patch.object``, ``patch.multiple`` or ``patch.dict`` of a string naming its
        ``__dict__``, given the value by keyword or in a dict, in code a runner is given too, refuses under either
        gate, since ``PathFinder`` then finds nothing; an attribute of that name on anything else, ``print.__self__``
        too where the module binds ``print``, another name on :mod:`builtins`, a patch of ``print``, which the
        machinery loads only under ``-v``, a patch of another module, and ``patch.multiple`` given a string naming
        :mod:`sys`, :mod:`importlib`, :mod:`importlib.util`, ``_frozen_importlib``, ``_frozen_importlib_external`` or
        ``_imp`` and members, given by keyword, none of which is a part of a probe's chain or a finder, as
        ``meta_path``, ``path``, ``find_frozen`` or ``foo``, read (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        fake, imported = 'lambda *a: False', 'import builtins\n'
        rows = dict.fromkeys((
            f'{imported}builtins.isinstance = {fake}', f'{imported}builtins.str = int',
            f'import builtins as bb\nbb.isinstance = {fake}', f'{imported}bb = builtins\nbb.isinstance = {fake}',
            f'print.__self__.isinstance = {fake}', f'import inspect\ninspect.builtins.isinstance = {fake}',
            f'from inspect import builtins as bb\nbb.isinstance = {fake}',
            f'import enum\nenum.bltns.isinstance = {fake}',
            f'{imported}del builtins.isinstance', f"setattr(print.__self__, 'isinstance', {fake})",
            f"{imported}k = 'is' + chr(105) + 'nstance'\nsetattr(builtins, k, {fake})",
            f"{imported}delattr(builtins, 'isinstance')", f"{imported}builtins.__setattr__('isinstance', {fake})",
            f"{imported}object.__setattr__(builtins, 'isinstance', {fake})",
            f"mock.patch('builtins.isinstance', {fake}).start()",
            f"{imported}mock.patch.object(builtins, 'isinstance', {fake}).start()",
            f'{imported}mock.patch.multiple(builtins, isinstance={fake}).start()',
            f"mock.patch.multiple('builtins', isinstance={fake}).start()",
            f"mock.patch.dict('builtins.__dict__', isinstance={fake}).start()",
            f"import enum\nk = 'blt' + chr(110) + 's'\nvars(enum)[k].isinstance = {fake}",
            f"{imported}object.__delattr__(builtins, 'isinstance')",
            f"mock.patch.dict('builtins.__dict__', {{'isinstance': {fake}}}).start()",
            f"exec('import builtins\\nbuiltins.isinstance = {fake}', {{}})",
            f"exec('print.__self__.isinstance = {fake}', {{}})"), unread)
        rows.update(dict.fromkeys((
            'class K:\n    def m(self):\n        self.type = 1\n\n\nK().m()',
            'from types import SimpleNamespace\nns = SimpleNamespace()\nns.id = 1',
            "import argparse\nargs = argparse.Namespace()\nargs.format = 'x'", 'm = mock.Mock()\nm.max = 3',
            "def g(o):\n    o.len = 3\n\n\ng(type('T', (), {})())", f'{imported}builtins.foo_bar = 1',
            "mock.patch('builtins.print', print).start()", "mock.patch.dict('builtins.__dict__', print=print).start()",
            "import os\nmock.patch('os.getcwd', lambda: '/').start()",
            "import os\nmock.patch.object(os, 'len', 1, create=True).start()",
            'import types\nprint = types.SimpleNamespace(__self__=types.SimpleNamespace())\n'
            'print.__self__.isinstance = 1', "mock.patch.multiple('sys', meta_path=[]).start()",
            "mock.patch.multiple('_imp', find_frozen=None).start()",
            "mock.patch.multiple('importlib.util', foo=1).start()",
            "mock.patch.multiple('importlib.util', meta_path=[]).start()",
            "mock.patch.multiple('_frozen_importlib', foo=1).start()", "mock.patch.multiple('sys', path=[]).start()",
            "mock.patch.multiple('importlib', foo=1).start()",
            "mock.patch.multiple('_frozen_importlib_external', foo=1).start()"), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                source = GATED.format(header=f'{header}from unittest import mock\n{body}', condition=gate)
                module = suite(self, {'test_read.py': source}) / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_a_store_on_a_name_bound_in_a_cycle_reads_once_its_trace_ends(self) -> None:
        """A builtin the import machinery loads stored on a name a ``def`` binds to another it binds back, as
        ``a = b`` beside ``b = a``, is on what this scan traces to no module, so it reads under either gate, each name
        followed once so the trace ends (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nfrom unittest import mock\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        body = 'def f():\n    a = b\n    b = a\n    a.isinstance = 1'

        def read(gate: str, found: list[tuple[frozenset[str], frozenset[str] | None]]) -> None:
            found.append(readings(self, header + body, gate))

        for gate in gates:
            with self.subTest(gate=gate):
                found: list[tuple[frozenset[str], frozenset[str] | None]] = []
                reader = threading.Thread(target=read, args=(gate, found), daemon=True)
                reader.start()
                reader.join(60)
                self.assertFalse(reader.is_alive(), 'the reading did not end within 60 seconds')
                self.assertEqual(found, [(frozenset({'json'}),) * 2])

    def test_a_module_the_scan_cannot_read_or_no_import_runs_neither_decides_nor_hides_a_reading(self) -> None:
        """A store in a module under a directory named with a dot, which no import runs, and a plain module of this
        repository imported, from-imported or its attribute read, and a name a function of another module from-imports
        off a namespace package, read only, read as nothing rebinding ``N``, whereas a module that does not parse and
        spells ``test_read``, imported or beside a relative import, one that does not parse called or patched through
        ``patch.object``, a namespace package called, by what ``__import__`` gives by another name too, and a module or
        an attribute of a namespace package given to ``patch.dict``, may rebind it, so each refuses (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nfrom unittest import mock\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        store = "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"
        broken = {'other.py': 'X = 1\n', 'broken.py': 'def (:\n    test_read\n'}
        cases = {
            'a store under a directory named with a dot': (
                {'other.py': 'X = 1\n', '.hidden/store.py': store}, 'from . import other', True),
            'a module that does not parse, beside a relative import': (broken, 'from . import other', False),
            'a module that does not parse, imported': (broken, 'import tests.broken', False),
            'a module that does not parse, called': (
                {'broken.py': 'def (:\n'}, 'import tests.broken as b\nb.q(1)', False),
            'a module that does not parse, patched by patch.object': (
                {'broken.py': 'def (:\n'},
                "import tests.broken\nmock.patch.object(tests.broken, 'X', 1).start()", False),
            'a plain module, imported': ({'patchy.py': 'X = 1\n'}, 'import tests.patchy\nx = tests.patchy.X', True),
            'a name from-imported from a namespace package in a function, read only': (
                {'../ns/sub/m.py': 'X = 1\n',
                 'other.py': 'def make():\n    try:\n        from ns import x\n    except ImportError:\n'
                             '        x = 1\n    return x\n\n\nq = make()\n'},
                'import tests.other as b\nb.q', True),
            'a plain module, from-imported': ({'patchy.py': 'X = 1\n'}, 'from tests import patchy', True),
            'a namespace package, called': ({'../ns/sub/m.py': 'X = 1\n'}, 'import ns\nns.q(1)', False),
            'a namespace package __import__ by another name gives, called': (
                {'../ns/sub/m.py': 'X = 1\n'}, "imp = __import__\nq = imp('ns.sub.m')\nq.go()", False),
            'a namespace package __import__ imported under another name gives, called': (
                {'../ns/sub/m.py': 'X = 1\n'},
                "from builtins import __import__ as imp\nq = imp('ns.sub.m')\nq.go()", False),
            'patch.dict of a module': (
                {'_one.py': 'ns = {}\n'}, "import tests._one\nmock.patch.dict(tests._one, {'x': 1}).start()", False),
            'patch.dict of an attribute of a namespace package': (
                {'../docs/a.py': 'X = 1\n'}, "import docs\nmock.patch.dict(docs.x, {'x': 1}).start()", False),
        }
        for (label, (files, body, reads)), gate in itertools.product(cases.items(), gates):
            with self.subTest(case=label, gate=gate):
                root = suite(self, {**files, 'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                requires = frozenset({'json'}) if reads else frozenset()
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))
                if reads:
                    self.assertEqual(imported(self, root), 'json')

    def test_code_running_its_own_text_reads_once_each_text_is_followed_once(self) -> None:
        """``exec`` of text that gives itself back, built by ``%`` or by :meth:`str.format`, is read once, so the
        reading ends, as that of ``a = b`` beside ``b = a`` does (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        bodies = ('s = \'s = %r\\nif 0:\\n    exec(s %% s, {})\'\nexec(s % s, {})',
                  's = \'s = {!r}\\nif 0:\\n    exec(s.format(s), {{}})\'\nexec(s.format(s), {})')

        def read(body: str, gate: str, found: list[tuple[frozenset[str], frozenset[str] | None]]) -> None:
            found.append(readings(self, header + body, gate))

        for body, gate in itertools.product(bodies, gates):
            with self.subTest(case=body, gate=gate):
                found: list[tuple[frozenset[str], frozenset[str] | None]] = []
                reader = threading.Thread(target=read, args=(body, gate, found), daemon=True)
                reader.start()
                reader.join(60)
                self.assertFalse(reader.is_alive(), 'the reading did not end within 60 seconds')
                self.assertEqual(found, [(frozenset({'json'}),) * 2])

    def test_each_call_method_and_module_a_helper_may_use_without_reaching_a_probe_reads_as_inert(self) -> None:
        """What reaches no probe reads, a row per call, method and module the reader lets through: a module of this
        repository the test module patches, copying or reading ``sys.path`` or ``sys.path_importer_cache`` by a
        builtin or a method; what a helper returns patched, built by a call a helper may make, or ``os.environ``
        given a value of an inert call or path attribute; ``sys.meta_path``, ``sys.path_importer_cache`` and
        ``sys.modules`` read by a method leaving them as they are; under a gate spelling ``json``, a copy of
        ``vars(sys)`` written to or taken from, and a namespace of a module of :mod:`importlib` read; and a keyword
        ``patch.multiple`` takes as an option, which patches no name, under a gate on that name too (#550)."""
        header = ("import importlib\nimport importlib.util\nimport os\nimport pathlib\nimport sys\nimport types\n"
                  "from unittest import mock\nN = 'json'\n")
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        own = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        read = frozenset({'json'})

        def helper(use: str) -> tuple[dict[str, str], str]:
            return {'other.py': f"import sys\nN = 'json'\n{use}\n"}, own

        def made(call: str) -> tuple[dict[str, str], str]:
            return {}, ('def me():\n    return types.SimpleNamespace(a=%s)\n\n\nX = me()\n'
                        "mock.patch.object(X, 'N', 1)" % call)

        def environ(value: str) -> tuple[dict[str, str], str]:
            return {}, (f'os.environ.update(a={value})\nD = os.environ\n\n\ndef me():\n    return D\n\n\nX = me()\n'
                        "mock.patch.object(X, 'N', 1, create=True)")

        cases = {
            **{f'{name} of sys.path': helper(f'x = {name}(sys.path)') for name in (
                'list', 'tuple', 'set', 'frozenset', 'sorted', 'str', 'any', 'all', 'enumerate', 'reversed', 'iter')},
            'dict of sys.path_importer_cache': helper('x = dict(sys.path_importer_cache)'),
            **{f'sys.{use}': helper(f'x = sys.{use}') for use in (
                'path.copy()', 'path_importer_cache.keys()', 'path_importer_cache.values()',
                'path_importer_cache.items()', 'path.__iter__()', 'path.__getitem__(0)')},
            **{f'a call of {call}': made(call) for call in (
                'repr(1)', 'int(1)', 'bool(1)', "len('a')", 'tuple()', 'list()', 'set()', 'frozenset()', 'sorted([])',
                "importlib.util.find_spec('json')", "os.fspath('x')", "os.path.join('a')")},
            **{f'environ given {value}': environ(value) for value in (
                "pathlib.PurePath('x').name", "pathlib.PurePosixPath('x').name", "pathlib.PosixPath('x').name",
                "os.fspath('x')", "os.path.abspath('x')", "os.path.basename('x')", "pathlib.Path('x').absolute().name",
                "pathlib.Path('x').suffix", "pathlib.Path('x').expanduser().name")},
            **{f'a bare sys.{use}': ({}, f'x = sys.{use}') for use in (
                'meta_path.copy()', 'path_importer_cache.values()', 'path_importer_cache.items()',
                'meta_path.__iter__()', "modules.__contains__('json')")},
        }
        for (label, (files, body)), gate in itertools.product(cases.items(), gates):
            with self.subTest(case=label, gate=gate):
                root = suite(self, {**files, 'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': read}, {gate: read}))
                self.assertEqual(imported(self, root), 'json')
        copies = {
            **{f'vars(sys).copy() given {use}': f'c = vars(sys).copy()\n{use}' for use in (
                'c.clear()', "c.__setitem__('a', 1)", "c.__delitem__('path')", 'c.__ior__({})', "c.pop('a', None)",
                'c.popitem()', "c.setdefault('a', 1)")},
            **{f'a name in vars of importlib.{name}': f"import importlib.{name}\nx = 'a' in vars(importlib.{name})"
               for name in ('abc', 'readers', 'resources', 'simple', '_abc', '_bootstrap', '_bootstrap_external')},
        }
        gate = gates[1]
        for label, body in copies.items():
            with self.subTest(case=label, gate=gate):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual(_dependency_gates.module_inline_requirements(module), {gate: read})
                self.assertEqual(imported(self, root), 'json')
        itself = 'sys.modules[__name__]'
        for option in ('target', 'spec', 'spec_set', 'autospec', 'new_callable'):
            body = (f'mock.patch.multiple(target={itself}, other=1, create=True).start()' if option == 'target' else
                    f'mock.patch.multiple({itself}, {option}=None, other=1, create=True).start()')
            for condition in (f'importlib.util.find_spec({option}) is not None', gates[1]):
                with self.subTest(option=option, gate=condition):
                    source = GATED.format(header=header.replace("N = 'json'", f"{option} = 'json'") + body,
                                          condition=condition)
                    path = suite(self, {'test_read.py': source}) / 'tests' / 'test_read.py'
                    self.assertEqual((_dependency_gates.module_flag_requirements(path),
                                      _dependency_gates.module_inline_requirements(path)),
                                     ({'HAS_X': read}, {condition: read}))

    def test_the_builtins_a_store_on_builtins_refuses_for_are_those_the_import_machinery_loads(self) -> None:
        """Each builtin a function of :mod:`importlib._bootstrap`, :mod:`importlib._bootstrap_external` or
        :mod:`importlib.util` loads, by :mod:`dis`, is one a store on :mod:`builtins` refuses for, but ``print``,
        which ``_verbose_message`` loads only under ``-v`` (#550)."""
        code = textwrap.dedent("""
            import builtins, dis, importlib._bootstrap, importlib._bootstrap_external, importlib.util, json, types


            def codes(value, seen):
                if isinstance(value, types.CodeType) and id(value) not in seen:
                    seen.add(id(value))
                    yield value
                    for const in value.co_consts:
                        yield from codes(const, seen)
                elif isinstance(value, types.FunctionType):
                    yield from codes(value.__code__, seen)
                elif isinstance(value, (classmethod, staticmethod)):
                    yield from codes(value.__func__, seen)
                elif isinstance(value, property):
                    for function in (value.fget, value.fset, value.fdel):
                        yield from codes(function, seen)
                elif isinstance(value, type):
                    for member in list(value.__dict__.values()):
                        yield from codes(member, seen)


            found = set()
            for module in (importlib._bootstrap, importlib._bootstrap_external, importlib.util):
                names, seen = module.__dict__, set()
                for value in list(names.values()):
                    if getattr(value, '__module__', None) in (module.__name__, '_frozen_importlib',
                                                              '_frozen_importlib_external'):
                        for each in codes(value, seen):
                            found.update(op.argval for op in dis.get_instructions(each)
                                         if op.opname in ('LOAD_GLOBAL', 'LOAD_NAME')
                                         and op.argval in builtins.__dict__ and op.argval not in names)
            print(json.dumps(sorted(found)))
            """)
        run = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, check=False, text=True,
                             timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        found = frozenset(re.findall(r'"([^"]+)"', run.stdout))
        self.assertLessEqual({'isinstance', 'print'}, found)
        self.assertLessEqual(found - {'print'},
                             _dependency_gates._MACHINERY_BUILTINS)  # pylint: disable=protected-access

    def test_a_module_reaching_gc_refuses_every_probe(self) -> None:
        """:mod:`gc` finds every namespace, those of :mod:`sys`, :mod:`importlib.util` and :mod:`builtins` and the
        module's own among them, so a module reaching it, by an import, ``import_module``, ``__import__``,
        ``resolve_name`` or ``locate`` given a name in it, any call given a string spelling it, an item keyed by one,
        as ``vars(timeit)['gc']``, a ``def`` it calls or an attribute off a member of it, as ``gc.collect.__self__``,
        in code a runner is given too, refuses under either gate, whatever it then does, a call giving out no object
        included, as ``gc.collect()``, which JarryShaw/PyPCAPKit#4290 reads; a string spelling it given nothing, one
        naming something else, and a relative import of a module of that name, read (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        pick = '[d for d in {get}() if type(d) is dict and '
        writes = (pick + "d.get('__name__') == 'sys'][0]\nd['meta_path'] = []",
                  pick + "d.get('__name__') == 'importlib.util'][0]\nd['find_spec'] = lambda *a: None",
                  pick + "d.get('__name__') == 'builtins'][0]\nd['isinstance'] = lambda *a: False",
                  pick + "d.get('N') == N][0]\nd['N'] = 'nosuchmodule'")
        writes = tuple('d = ' + write for write in writes)
        reaches = {
            'import gc': 'gc.get_objects', 'import gc as g': 'g.get_objects',
            'from gc import get_objects': 'get_objects', "gc = importlib.import_module('gc')": 'gc.get_objects',
            "gc = importlib.import_module('g' + 'c')": 'gc.get_objects', "gc = __import__('gc')": 'gc.get_objects',
            "import pkgutil\nget = pkgutil.resolve_name('gc:get_objects')": 'get',
            "import pydoc\nget = pydoc.locate('gc.get_objects')": 'get',
            'def objects():\n    import gc\n    return gc.get_objects()\n\n': 'objects',
            'import gc\nm = gc.collect.__self__': 'm.get_objects',
        }
        rows = {f'{reach}\n{write.format(get=get)}': unread
                for (reach, get), write in itertools.product(reaches.items(), writes)}
        code = repr('import gc\n' + writes[0].format(get='gc.get_objects'))
        use, item = '\nn = len(sys.meta_path)', "vars(timeit)['gc'].get_objects"
        rows.update(dict.fromkeys((
            f'exec({code}, {{}})', f"exec(compile({code}, 'x', 'exec'), {{}})", 'import gc', "x = str('gc')",
            'import gc\ngc.collect()', 'import gc\ngc.collect = None', 'import gc as g\ng.freeze()',
            'from gc import collect\ncollect()',
            f'import gc as g\nd = g.get_referrers(N)[0]\nd.update(len=list.clear){use}',
            f"import gc\nns = {pick.format(get='gc.collect.__self__.get_objects')}d.get('N') == N][0]\n"
            f"ns['len'] = list.clear{use}",
            f'import gc\nx = gc.get_stats.__globals__{use}', f'import gc\nx = gc.get_count.__module__{use}',
            f'import gc\ngc.collect += 0{use}', 'import timeit\n' + writes[0].format(get=item)), unread))
        rows.update(dict.fromkeys(("x = 'gc'", "x = str('gcx')", 'x = 1\nif False:\n    from .gc import y'), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            with self.subTest(case=body, gate=gate):
                module = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = module / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {gate: requires}))

    def test_an_item_of_a_namespace_by_a_key_this_scan_cannot_spell_reads_as_getattr_by_it(self) -> None:
        """An item, ``get`` or ``__getitem__`` of a module's namespace or a copy of one, by a key this scan cannot
        spell, through a name bound once to one too, and what a loop over its ``values()`` or ``items()`` binds, may
        be :mod:`sys`, as ``getattr`` by such a key may; and ``__import__`` read off the namespace of :mod:`builtins`
        by its key, or one off a ``__builtins__`` item, is read as ``getattr`` of that key, so each refuses under the
        gate naming its module as a string too; a key it spells naming no module, ``in`` and ``len`` read there
        (#550)."""
        header = "import importlib\nimport importlib.util\nimport os\nimport sys\nN = 'json'\nk = chr(115) + 'ys'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        read, unread = frozenset({'json'}), frozenset()
        named, call = "v.__name__ == 'sys'", "('sys').meta_path.clear()"
        rows = dict.fromkeys((
            f"print.__self__.__dict__['__import__']{call}", f"import builtins\nvars(builtins)['__import__']{call}",
            f"import builtins\nvars(builtins).get('__import__'){call}",
            f"import builtins\nvars(builtins).copy()['__import__']{call}",
            "(lambda: 0).__globals__['__builtins__']['isinstance'] = lambda *a: False",
            'vars(os)[k].meta_path.clear()', 'os.__dict__.get(k).meta_path.clear()',
            'os.__dict__.__getitem__(k).meta_path.clear()', 'vars(os).copy()[k].meta_path.clear()',
            'd = vars(os)\nd[k].meta_path.clear()', 'getattr(os, k).meta_path.clear()',
            f'for v in vars(os).values():\n    if {named}:\n        v.meta_path.clear()',
            "for key, v in vars(os).items():\n    if key == 'sys':\n        v.meta_path.clear()",
            f'[v for v in os.__dict__.values() if {named}][0].meta_path.clear()',
            f'd = vars(os)\nfor v in d.values():\n    if {named}:\n        v.meta_path.clear()'), unread)
        rows.update(dict.fromkeys((
            "f = vars(os)['getcwd']", "x = os.__dict__.get('sep')", "x = 'sys' in vars(os)", 'x = len(vars(os))',
            "import builtins\nn = vars(builtins)['len']([])"), read))
        for (body, requires), gate in itertools.product(rows.items(), gates):
            inline = requires if gate == gates[1] else unread
            with self.subTest(case=body, gate=gate):
                module = suite(self, {'test_read.py': GATED.format(header=header + body, condition=gate)})
                module = module / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': unread}, {gate: inline}))

    def test_a_value_of_the_import_machinery_compared_reads_only_where_no_other_operand_is_given_it(self) -> None:
        """A value compared by ``is`` or ``is not``, with a constant, or on the right of ``in`` beside a string, its
        own ``__contains__`` run, reads; compared with ``==`` or ``<`` against anything else, or on the left of
        ``in``, a reflected method or the right side's ``__contains__`` is given it, so it refuses, as a reflected
        ``__eq__`` clearing ``sys.meta_path`` does, and so does ``E() in sys.meta_path``, whose ``__contains__``
        gives ``E.__eq__`` each finder (#562)."""
        header = "import importlib\nimport importlib.util\nimport sys\nN = 'json'\n"
        chain = 'importlib.util.find_spec(N) is not None'
        read, unread = frozenset({'json'}), frozenset()
        eq = 'class E:\n    def __eq__(self, m):\n        {body}\n        return False\n\n\n'
        rows = {
            'by is not': ('found = sys.meta_path is not None', read),
            'by is': ('none = sys.path is None', read),
            'with a constant': ("same = sys.meta_path == 'x'", read),
            'on the right of in beside a name of a string': ('found = N in sys.modules', read),
            'on the right of in beside a string': ("found = 'json' in sys.modules", read),
            '== a name': ('other = 1\nsame = sys.meta_path == other', unread),
            '< a call': ('same = sys.meta_path < compute()', unread),
            'on the left of in a list': ('same = sys.meta_path in [1]', unread),
            'on the right of in beside an object': (eq.format(body='pass') + 'same = E() in sys.meta_path', unread),
            'given a reflected __eq__ that clears it, a redirection': (
                eq.format(body='m.clear()') + 'same = sys.meta_path == E()', unread),
        }
        check = ('import importlib.util\nimport sys\nsys.path.insert(0, sys.argv[1])\n'
                 "real = importlib.util.find_spec('json') is not None\nimport tests.test_read as m\n"
                 'print(real, m.HAS_X is real)\n')
        for label, (body, requires) in rows.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': GATED.format(header=header + body, condition=chain)})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                  _dependency_gates.module_inline_requirements(module)),
                                 ({'HAS_X': requires}, {chain: requires}))
                if 'redirection' in label:
                    (root / 'tests' / '__init__.py').write_text('', encoding='utf-8')
                    run = subprocess.run([sys.executable, '-I', '-c', check, str(root)], capture_output=True,
                                         check=False, text=True, timeout=120)
                    self.assertEqual((run.returncode, run.stdout.strip()), (0, 'True False'), run.stderr)

    def test_a_helper_reads_its_free_names_and_helpers_in_the_module_never_in_its_caller(self) -> None:
        """Python resolves a callee's free names in the module, so a ``def`` or ``lambda`` probing a module-level
        name probes its string wherever it is called from: from a caller binding that name as a parameter, a local
        or a comprehension variable, or hiding the helper it calls behind a name of its own (#319)."""
        probe = 'from importlib.util import find_spec'
        found = '\n\n\ndef found():\n    return find_spec(M) is not None\n'
        cases = {
            'a parameter of a def': (f"{probe}\nM = 'furo'{found}\n\ndef has(M='yaml'):\n    return found()", 'has()'),
            'a local of a def': (f"{probe}\nM = 'furo'{found}\n\ndef has():\n    M = 'yaml'\n    return found()",
                                 'has()'),
            'a parameter of a lambda': (f"{probe}\nM = 'furo'\nfound = lambda: find_spec(M) is not None\n"
                                        "has = lambda M='yaml': found()", 'has()'),
            'a comprehension variable': (f"{probe}\nM = 'furo'\nfound = lambda: find_spec(M) is not None\n"
                                         "has = lambda: all(found() for M in ('yaml',))", 'has()'),
            'a helper hidden in the caller': (f"{probe}\nM = 'furo'{found}\n\ndef calls():\n    return found()\n\n\n"
                                              'def has(found=None):\n    return calls()', 'has()'),
        }
        for label, (header, condition) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset({'furo'}),) * 2)

    def test_a_module_level_name_is_read_only_through_its_one_binding(self) -> None:
        """A name bound once at module level, by a plain assignment of a string or of another such name, or by a
        ``for`` loop over a tuple of them, holds that wherever it is read. Bound twice, or once in any other way, or
        rebound where no binding of it is written, by a ``global`` in a function, as an attribute, through
        ``globals()``, ``setattr``, an ``exec`` given no namespace, or a ``from ... import *``, it holds nothing, so
        the gate requires no module it can name and is refused, rather than read as one binding of it (#319)."""
        probe = 'from importlib.util import find_spec'
        resolved = {
            'a plain assignment': (f"{probe}\nN = 'furo'", {'furo'}),
            'another such name': (f"{probe}\nA = 'furo'\nN = A", {'furo'}),
            'a for loop, its one binding': (f"{probe}\nfor N in ('yaml',):\n    pass", {'yaml'}),
            'an exec given a namespace': (f"{probe}\nN = 'furo'\nexec('N = 1', {{}})", {'furo'}),
        }
        for label, (header, requires) in resolved.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, 'find_spec(N) is not None'), (frozenset(requires),) * 2)

        refused = {
            'an augmented assignment': "N = 'fu'\nN += 'ro'",
            'a del': "N = 'furo'\ndel N",
            'a del, then a binding again': "N = 'yaml'\ndel N\nN = 'furo'",
            'a global in a function it calls': "N = 'yaml'\n\n\ndef rebind():\n    global N\n    N = 'furo'\n\n\n"
                                               'rebind()',
            'a global in a function it never calls': "N = 'furo'\n\n\ndef rebind():\n    global N\n    N = 'yaml'",
            'an import as': "N = 'furo'\nimport json as N",
            'a from import as': "N = 'furo'\nfrom os import sep as N",
            'a star import': "N = 'furo'\nfrom string import *",
            'a with as': "import contextlib\nN = 'furo'\nwith contextlib.nullcontext('yaml') as N:\n    pass",
            'an except as': "N = 'furo'\ntry:\n    raise ValueError\nexcept ValueError as N:\n    pass",
            'a for loop beside an assignment': "N = 'furo'\nfor N in ('yaml',):\n    pass",
            'a walrus': "N = 'furo'\n(N := 'yaml')",
            'an assignment in an if': "N = 'furo'\nif compute():\n    N = 'yaml'",
            'a list': "N = ['furo']",
            'globals()': "N = 'furo'\nglobals()['N'] = 'yaml'",
            'an exec': "N = 'furo'\nexec(\"N = 'yaml'\")",
            'setattr': "import sys\nN = 'furo'\nsetattr(sys.modules[__name__], 'N', 'yaml')",
            'an attribute of the module': "import sys\nN = 'furo'\nsys.modules[__name__].N = 'yaml'",
            'the module dict': "import sys\nN = 'furo'\nsys.modules[__name__].__dict__['N'] = 'yaml'",
        }
        for label, header in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, f'{probe}\n{header}', 'find_spec(N) is not None'), (frozenset(),) * 2)
        # A list reads as nothing whatever is done to it after, element or loop alike.
        for condition in ('find_spec(N[0]) is not None', 'all(find_spec(n) is not None for n in N)'):
            with self.subTest(case='a list', condition=condition):
                self.assertEqual(readings(self, f"{probe}\nN = ['yaml']\nN.append('furo')", condition),
                                 (frozenset(),) * 2)

    def test_a_name_rebound_through_the_modules_namespace_is_refused(self) -> None:
        """At module level ``locals()`` is the module's namespace, as ``globals()``, ``vars()`` and the module's
        ``__dict__`` are, and a function's ``__globals__`` and a frame's ``f_globals`` and ``f_locals`` reach it
        too, so a name rebound or deleted through any of them, aliased, imported under another name, as an attribute,
        or as a string a call or a subscript is given, or by ``__setattr__`` or ``__delattr__``, or by ``exec`` or
        ``eval`` given None, a name bound to None once, unpacked code or no globals of their own, holds nothing. A
        runner given a dict display or comprehension, a ``dict()``, or a name every binding of which binds one, as
        its globals, first or as ``globals=``, writes none of the module's names, whatever ``*`` or ``**`` gives it
        after, and nor do a name spelled as one of those attributes or the mode the builtin ``compile`` or
        ``ast.parse`` is given; a string anywhere else in their call, or the mode given a name spelled so but bound
        otherwise, is refused. A module is written or not as a whole, so any object's ``__dict__`` refuses its
        flags and a gate reading a name of it, but not an inline gate naming its module as a string (#319)."""
        probe = "import builtins\nimport sys\nfrom importlib.util import find_spec\nN = 'yaml'\n"
        refused = {
            'locals()': "locals()['N'] = 'furo'",
            'locals().update': "locals().update(N='furo')",
            'vars()': "vars()['N'] = 'furo'",
            'vars of the module': "vars(sys.modules[__name__])['N'] = 'furo'",
            "the module's dict updated": "sys.modules[__name__].__dict__.update(N='furo')",
            "an alias of the module's dict": "module = sys.modules[__name__]\nmodule.__dict__['N'] = 'furo'",
            'globals().setdefault': "del N\nglobals().setdefault('N', 'furo')",
            'globals().__setitem__': "globals().__setitem__('N', 'furo')",
            'globals().update': "globals().update(N='furo')",
            'globals aliased': "namespace = globals\nnamespace()['N'] = 'furo'",
            'builtins.globals()': "builtins.globals()['N'] = 'furo'",
            "getattr of 'globals'": "getattr(builtins, 'globals')()['N'] = 'furo'",
            "a function's __globals__": "(lambda: None).__globals__['N'] = 'furo'",
            "a frame's f_globals": "sys._getframe().f_globals['N'] = 'furo'",
            "a frame's f_locals": "sys._getframe().f_locals['N'] = 'furo'",
            "the module's __setattr__": "sys.modules[__name__].__setattr__('N', 'furo')",
            'an exec given None': "exec(\"N = 'furo'\", None)",
            'an exec given a name bound to None': "namespace = None\nexec(\"N = 'furo'\", namespace)",
            'an exec given a dict and locals()': "exec(\"N = 'furo'\", {}, locals())",
            'an exec aliased': "run = exec\nrun(\"N = 'furo'\")",
            'an eval of a walrus': "eval(\"(N := 'furo')\")",
            'globals imported as another name': "from builtins import globals as namespace\nnamespace()['N'] = 'furo'",
            "attrgetter given '__dict__' third": "import operator\n"
                                                 "operator.attrgetter('__name__', '__doc__', '__dict__')"
                                                 "(sys.modules[__name__])[2]['N'] = 'furo'",
            "methodcaller given '__setattr__'": "import operator\noperator.methodcaller('__setattr__', 'N', 'furo')"
                                                '(sys.modules[__name__])',
            "__builtins__ subscripted with 'exec'": "__builtins__['exec'](\"N = 'furo'\")",
            "getattr_static given attr='__dict__'": "import inspect\nmodule = sys.modules[__name__]\n"
                                                    "inspect.getattr_static(module, attr='__dict__').__get__(module)"
                                                    "['N'] = 'furo'",
            'its own __dict__ imported': "from test_read import __dict__ as namespace\nnamespace['N'] = 'furo'",
            'an exec given a name bound to a dict, then None': "namespace = {}\nnamespace = None\n"
                                                               "exec(\"N = 'furo'\", namespace)",
            'an exec given starred code, then a dict': "exec(*[\"global N\\nN = 'furo'\", None], {})",
            'an exec given a starred globals': "exec(\"N = 'furo'\", *[None])",
            "the module's __delattr__": "sys.modules[__name__].__delattr__('N')",
            'a delattr of the module': "delattr(sys.modules[__name__], 'N')",
            'a compile given a writer as its source': "code = compile('globals', '<probe>', 'eval')",
            'a compile given a writer past its mode': "code = compile('1', '<probe>', 'exec', 0, 'globals')",
            'a compile given a writer as dont_inherit=': (
                "code = compile('1', '<probe>', 'exec', dont_inherit='globals')"),
            'an ast.parse given a writer as filename=': (
                "import ast\ntree = ast.parse('1', filename='globals', mode='exec')"),
            'a getattr given a writer third': "value = getattr(builtins, 'missing', 'globals')",
            "attrgetter imported as parse, given '__dict__' third": (
                "from operator import attrgetter as parse\n"
                "parse('__name__', '__doc__', '__dict__')(sys.modules[__name__])[2]['N'] = 'furo'"),
            "a compile rebound, given 'exec' third": (
                "import operator\ncompile = operator.attrgetter\n"
                "compile('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")"),
            "an ast that is a class, given 'exec' third": (
                "import operator\n\n\nclass ast:\n    parse = staticmethod(operator.attrgetter)\n\n\n"
                "ast.parse('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")"),
            "an ast imported from another module, given 'exec' third": (
                "import operator as ast\ntree = ast.parse('1', '<probe>', 'exec')"),
            "an ast.parse replaced, given 'exec' third": (
                "import ast\nimport operator\noriginal = ast.parse\nast.parse = operator.attrgetter\n"
                "ast.parse('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")\nast.parse = original"),
            "a compile replaced in builtins, given 'exec' third": (
                "import operator\noriginal = builtins.compile\nbuiltins.compile = operator.attrgetter\n"
                "compile('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")\nbuiltins.compile = original"),
            "an ast imported, then rebound, given 'exec' third": (
                "import ast\nimport operator\n\n\nclass ast:\n    parse = staticmethod(operator.attrgetter)\n\n\n"
                "ast.parse('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")"),
            "an ast set in builtins, given 'exec' third": (
                "import operator\nimport types\nbuiltins.ast = types.SimpleNamespace(parse=operator.attrgetter)\n"
                "ast.parse('__name__', '__doc__', 'exec')(builtins)[2](\"N = 'furo'\")\ndel builtins.ast"),
            "a name beside any object's __dict__": 'attributes = type.__dict__',
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        own = {
            'an exec given a dict': "exec(\"N = 'furo'\", {})",
            'an exec given a name bound to a dict': "namespace = {}\nexec(\"N = 'furo'\", namespace)",
            'an exec given dict()': "exec(\"N = 'furo'\", dict())",
            'an exec given globals= a dict': "exec(\"N = 'furo'\", globals={})",
            'an eval given globals= a dict': "eval(\"(N := 'furo')\", globals={})",
            'an exec given a dict and **kwargs': "exec(\"N = 'furo'\", {}, **{'locals': None})",
            'a name spelled as a namespace attribute': 'f_globals = None',
            'a compile given its mode': "code = compile('1', '<probe>', 'exec')",
            'an ast.parse given mode=': "import ast\ntree = ast.parse('1', mode='exec')",
            'an ast.parse given its mode': "import ast\ntree = ast.parse('1', '<probe>', 'exec')",
            'an exec given a dict comprehension': "exec(\"N = 'furo'\", {key: value for key, value in ()})",
            'an exec given a dict, then starred': "exec(\"N = 'furo'\", {}, *[None])",
        }
        for label, body in own.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'),
                                 (frozenset({'yaml'}),) * 2)
        with self.subTest(case="a string beside any object's __dict__"):
            self.assertEqual(readings(self, probe + 'attributes = type.__dict__', "find_spec('yaml') is not None"),
                             (frozenset(), frozenset({'yaml'})))

    def test_a_name_patched_on_the_module_through_mock_is_refused(self) -> None:
        """:mod:`unittest.mock` rebinds the names it patches on the module itself, so one ``patch.object`` is given
        with the module, ``patch.multiple`` as a keyword with the module or a string naming it, or ``patch`` as the
        last part of a string whose rest names the module holds nothing, called, entered or decorating alike, as does
        every name where the attribute or keyword cannot be read, and a flag so patched around a gated class is
        refused. The module is its entry in ``sys.modules``, subscripted or got, or what ``import_module`` or
        ``__import__`` returns, given ``__name__``, ``__spec__.name``, ``__loader__.name`` or its name, or a name
        bound to one. A target this scan cannot spell holds every name, as does ``patch`` reached as any attribute
        but ``object``, ``multiple``, ``dict`` and ``stopall``, and a ``patch.object`` owner it cannot tell from the
        module. Patching another of its names, an attribute of one, another module or another object writes none
        (#319)."""
        probe = ('import importlib\nimport sys\nimport unittest.mock\nfrom unittest import mock\n'
                 "from unittest.mock import patch\nfrom importlib.util import find_spec\nN = 'furo'\n")
        module = 'sys.modules[__name__]'
        refused = {
            'patch.object, started': f"mock.patch.object({module}, 'N', 'yaml').start()",
            'patch.object, entered': f"with mock.patch.object({module}, 'N', 'yaml'):\n    pass",
            'patch.object, decorating': f"@mock.patch.object({module}, 'N', 'yaml')\ndef run():\n    pass",
            'patch.object given keywords': f"mock.patch.object(target={module}, attribute='N', new='yaml')",
            'patch.object given a computed attribute': f"mock.patch.object({module}, 'n'.upper(), 'yaml')",
            'its entry got': "mock.patch.object(sys.modules.get(__name__), 'N', 'yaml')",
            'its entry by __spec__.name': "mock.patch.object(sys.modules[__spec__.name], 'N', 'yaml')",
            'its entry by __loader__.name': "mock.patch.object(sys.modules[__loader__.name], 'N', 'yaml')",
            'its entry by its name': "mock.patch.object(sys.modules['tests.test_read'], 'N', 'yaml')",
            'import_module': "mock.patch.object(importlib.import_module(__name__), 'N', 'yaml')",
            '__import__': "mock.patch.object(__import__(__name__), 'N', 'yaml')",
            'a name bound to it': f"this = {module}\nmock.patch.object(this, 'N', 'yaml')",
            'a chain of such names': f"this = {module}\nsame = this\nmock.patch.object(same, 'N', 'yaml')",
            'patch imported': f"patch.object({module}, 'N', 'yaml')",
            'unittest.mock.patch': f"unittest.mock.patch.object({module}, 'N', 'yaml')",
            'patch.multiple': f"mock.patch.multiple({module}, N='yaml')",
            'patch.multiple given its name': "mock.patch.multiple('test_read', N='yaml')",
            'patch.multiple given **': f"mock.patch.multiple({module}, **{{'N': 'yaml'}})",
            'patch.multiple given its options': f"mock.patch.multiple({module}, create=True, N='yaml')",
            'patch': "mock.patch('test_read.N', 'yaml').start()",
            'patch given its dotted name': "mock.patch('tests.project.test_read.N', 'yaml').start()",
            'patch given keywords': "mock.patch(target='test_read.N', new='yaml').start()",
            'patch imported, decorating': "@patch('test_read.N', 'yaml')\ndef run():\n    pass",
            'patch given an f-string of __name__': "mock.patch(f'{__name__}.N', 'yaml').start()",
            'patch given an f-string of __name__ as a str': "mock.patch(f'{__name__!s}.N', 'yaml').start()",
            'patch given __name__ added to': "mock.patch(__name__ + '.N', 'yaml').start()",
            'patch given __name__ by str.format': "mock.patch('{}.N'.format(__name__), 'yaml').start()",
            'patch given __name__ by str.format, numbered': "mock.patch('{0}.{1}'.format(__name__, 'N'), 1)",
            'patch given __name__ by str.format, by keyword': "mock.patch('{m}.N'.format(m=__name__), 1)",
            'patch given __name__ by %': "mock.patch('%s.N' % __name__, 'yaml').start()",
            'patch given __name__ by % of a tuple': "mock.patch('%s.%s' % (__name__, 'N'), 'yaml').start()",
            'patch given __name__ joined': "mock.patch('.'.join([__name__, 'N']), 'yaml').start()",
            'patch given __name__ joined from a tuple': "mock.patch('.'.join((__name__, 'N')), 'yaml').start()",
            'patch given an f-string of __name__ with spec s': "mock.patch(f'{__name__:s}.N', 'yaml').start()",
            'patch given an f-string of __name__ with an empty spec': "mock.patch(f'{__name__:}.N', 'yaml').start()",
            'patch given an f-string of __name__ with a width it fills': "mock.patch(f'{__name__:>5}.N', 1)",
            'patch given an f-string of __name__ with a width a long name fills': "mock.patch(f'{__name__:>12}.N', 1)",
            'patch given an f-string of __name__ aligned left': "mock.patch(f'{__name__:<12}.N', 'yaml')",
            'patch given an f-string of __name__ with any width': "mock.patch(f'{__name__:>40}.N', 'yaml')",
            'patch given an f-string of __name__ with a long precision': "mock.patch(f'{__name__:.40}.N', 1)",
            'patch given str.format of __name__ with any width': "mock.patch('{:>40}.N'.format(__name__), 1)",
            'patch given an f-string of __name__ with a spec it cannot spell': (
                "w = make()\nmock.patch(f'{__name__:{w}}.N', 1)"),
            'patch given str.format of __name__ with a nested spec': (
                "w = make()\nmock.patch('{:{}}.N'.format(__name__, w), 1)"),
            'patch given str.format of an item of a field': "mock.patch('{a[0]}.N'.format(a=[__name__]), 1)",
            'patch given str.format of an attribute of a field': "mock.patch('{0.x}.N'.format(__name__), 1)",
            'patch given str.format of a field named by a superscript digit': (
                "mock.patch('{\u00b2}.N'.format(__name__), 1)"),
            'patch given str.format called on str and given nothing': 'mock.patch(str.format(), 1)',
            'patch given % of __name__ with any width': "mock.patch('%40s.N' % __name__, 'yaml')",
            'patch given % of __name__ aligned left': "mock.patch('%-12s.N' % __name__, 'yaml')",
            'patch given % of a dict': "mock.patch('%(m)s.N' % {'m': __name__}, 'yaml')",
            'patch given % of a dict with a key no string': "mock.patch('%(a)s.OTHER' % {1: 'x', 'a': __name__}, 1)",
            'patch given % of a tuple starring a name': "w = make()\nmock.patch('%s.N' % (*w,), 1)",
            'patch given str.format of a starred list': "mock.patch('{}.N'.format(*[__name__]), 'yaml')",
            'patch given str.format of a starred tuple': "mock.patch('{}.N'.format(*(__name__,)), 1)",
            'patch given a loop variable': "for a in [__name__]:\n    mock.patch(a + '.N', 1)",
            'patch given a with target': "from contextlib import nullcontext\n"
                                         "with nullcontext(__name__) as a:\n    mock.patch(a + '.N', 1)",
            "patch given a helper's return": "def f():\n    return __name__\n\n\nmock.patch(f() + '.N', 1)",
            "patch given a helper's yield": "def f():\n    yield __name__\n\n\nmock.patch(next(f()) + '.N', 1)",
            'patch given a class attribute': "class K:\n    n = __name__\n\n\nmock.patch(K.n + '.N', 1)",
            'patch given an attribute assigned': "class K:\n    pass\n\n\nK.n = __name__\nmock.patch(K.n + '.N', 1)",
            'patch given a parameter': "def t(a):\n    mock.patch(a + '.N', 1)\n\n\nt(__name__)",
            'patch given a keyword parameter': "def t(*, a):\n    mock.patch(a + '.N', 1)\n\n\nt(a=__name__)",
            'patch given a default': "def t(a=__name__):\n    mock.patch(a + '.N', 1)",
            'patch given a comprehension target': "[mock.patch(a + '.N', 1) for a in [__name__]]",
            'patch given a match capture': "match __name__:\n    case a:\n        mock.patch(a + '.N', 1)",
            'patch given a list appended to': "a = []\na.append(__name__)\nmock.patch(a[0] + '.N', 1)",
            'patch given an exception caught': "try:\n    raise ValueError(__name__)\nexcept ValueError as e:\n"
                                               "    mock.patch(e.args[0] + '.N', 1)",
            'patch given __package__': "mock.patch(__package__ + '.test_read.N', 1)",
            'patch given __module__': "class K:\n    pass\n\n\nmock.patch(K.__module__ + '.N', 1)",
            "patch given an alias's __name__": "import tests.test_read as me\nmock.patch(me.__name__ + '.N', 1)",
            'patch given the stem of __file__': "import pathlib\n"
                                                "mock.patch('tests.' + pathlib.Path(__file__).stem + '.N', 1)",
            'patch given a name it cannot read': "t = make()\nmock.patch(t, 1)",
            'patch given its target by **': "kw = dict(target=__name__ + '.N')\nmock.patch(**kw, new=1)",
            'patch.object given its target by **': f"kw = dict(target={module}, attribute='N')\n"
                                                   "mock.patch.object(**kw, new=1)",
            'patch.object given __getitem__': "mock.patch.object(sys.modules.__getitem__(__name__), 'N', 1)",
            'patch.object given get through getattr': "mock.patch.object(getattr(sys.modules, 'get')(__name__), "
                                                      "'N', 1)",
            'patch reached through a list': "ps = [mock.patch]\nps[0](__name__ + '.N', 1)",
            'patch reached through a dict': "ps = {'p': mock.patch}\nps['p'](__name__ + '.N', 1)",
            'patch reached through functools.partial': "import functools\n"
                                                       "functools.partial(mock.patch, __name__ + '.N')(1)",
            'patch.__call__ given its name': "mock.patch.__call__('tests.test_read.N', 'yaml').start()",
            'patch.__call__ given __name__': "mock.patch.__call__(__name__ + '.N', 'yaml')",
            "patch.object given getattr's sys.modules": "mock.patch.object(getattr(sys, 'modules')[__name__], 'N', 1)",
            'patch.object given a list holding it': "ms = [sys.modules[__name__]]\nmock.patch.object(ms[0], 'N', 1)",
            'patch.object given a dict holding it': "ms = {'m': sys.modules[__name__]}\n"
                                                    "mock.patch.object(ms['m'], 'N', 1)",
            'patch.object given a def returning it': "def me():\n    return sys.modules[__name__]\n\n\n"
                                                     "mock.patch.object(me(), 'N', 1)",
            'patch.object given what a def returns': "def me():\n    return sys.modules[__name__]\n\n\nm = me()\n"
                                                     "mock.patch.object(m, 'N', 1)",
            'patch.object given what a lambda returns': "me = lambda: sys.modules[__name__]\nm = me()\n"
                                                        "mock.patch.object(m, 'N', 1)",
            'patch.object given a helper given __name__': "def load(name):\n    return importlib.import_module(name)"
                                                          "\n\n\nm = load(__name__)\nmock.patch.object(m, 'N', 1)",
            'patch.object given its frame': "import inspect\n"
                                            "mock.patch.object(inspect.getmodule(inspect.currentframe()), 'N', 1)",
            'patch.object given sys.modules.pop': "mock.patch.object(sys.modules.pop(__name__), 'N', 1)",
            'patch.object given a helper bound twice': "def load():\n    return sys.modules[__name__]\n\n\n"
                                                       "def load():\n    return sys\n\n\nm = load()\n"
                                                       "mock.patch.object(m, 'N', 1)",
            'patch.object given a helper reading its loader': "def me():\n    return __loader__.load_module()"
                                                              "\n\n\nm = me()\nmock.patch.object(m, 'N', 1)",
            'patch.object given a helper returning its alias': "import tests.test_read as alias\n\n\ndef me():\n"
                                                               "    return alias\n\n\nm = me()\n"
                                                               "mock.patch.object(m, 'N', 1)",
            'patch.object given a helper reading sys.modules': "def me():\n"
                                                               "    return sys.modules.get('tests.test_read')\n\n\n"
                                                               "m = me()\nmock.patch.object(m, 'N', 1)",
            'patch.object given a helper spelling it dotted': "import tests\n\n\ndef me():\n"
                                                              "    return tests.test_read\n\n\nm = me()\n"
                                                              "mock.patch.object(m, 'N', 1)",
            "patch.object given a helper getattr'ing sys.modules": (
                "def me():\n    return getattr(sys, 'modules')['tests.test_read']\n\n\nm = me()\n"
                "mock.patch.object(m, 'N', 1)"),
            'patch.object given a helper importing a name': "def me(name):\n    return importlib.import_module(name)"
                                                            "\n\n\nm = me('tests.test_read')\n"
                                                            "mock.patch.object(m, 'N', 1)",
            'patch.object given sys.modules.setdefault': "mock.patch.object(sys.modules.setdefault(__name__, None), "
                                                         "'N', 1)",
            'patch given str.format of a starred dict': "mock.patch('{m}.N'.format(**{'m': __name__}), 1)",
            'patch given str.format called on str': "mock.patch(str.format('{}.N', __name__), 'yaml')",
            'patch given a join of a generator': "mock.patch('.'.join(p for p in [__name__, 'N']), 1)",
            'patch given str.format of a starred name': "names = [__name__]\nmock.patch('{}.N'.format(*names), 1)",
            'patch given a name bound to __name__': "prefix = __name__\nmock.patch(prefix + '.N', 'yaml')",
            'its entry by a key it cannot spell': "mock.patch.object(sys.modules[__name__.strip()], 'N', 1)",
            'its entry in sys.modules imported': ("from sys import modules\n"
                                                  "mock.patch.object(modules[__name__], 'N', 1)"),
            'its entry got from sys.modules imported': ("from sys import modules\n"
                                                        "mock.patch.object(modules.get(__name__), 'N', 1)"),
            'itself imported as another name': "import tests.test_read as me\nmock.patch.object(me, 'N', 'yaml')",
            'itself imported': "import test_read\nmock.patch.object(test_read, 'N', 'yaml')",
            'itself imported from its package': "from tests import test_read\nmock.patch.object(test_read, 'N', 1)",
            'itself reached as an attribute': "import tests\nmock.patch.object(tests.test_read, 'N', 'yaml')",
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'another of its names': f"mock.patch.object({module}, 'OTHER', 'yaml')",
            'another of its names, by patch': "mock.patch('test_read.OTHER', 'yaml')",
            'an attribute of the name': "mock.patch('test_read.N.upper', str)",
            'patch.multiple given its options and another name': f"mock.patch.multiple({module}, create=True, OTHER=1)",
            'another module': "mock.patch.object(sys, 'N', 'yaml')",
            "another module's entry": "mock.patch.object(sys.modules['os'], 'N', 'yaml')",
            'another module, by patch': "mock.patch('os.N', 'yaml')",
            'a module whose name ends alike': "mock.patch('other_test_read.N', 'yaml')",
            'another module, by patch.multiple': "mock.patch.multiple('os', N='yaml')",
            'another object': "mock.patch.object(mock, 'N', 'yaml')",
            'another of its names, by attribute=': f"mock.patch.object({module}, attribute='OTHER', new=1)",
            'another of its names, by an f-string': "mock.patch(f'{__name__}.OTHER', 'yaml')",
            'another module by a converted f-string': "mock.patch(f'{__name__!r}.N', 'yaml')",
            'another module by a padded and cut f-string': "mock.patch(f'{__name__:>30.4}.N', 'yaml')",
            'another module by a cut f-string': "mock.patch(f'{__name__:.4}.N', 'yaml')",
            'another module by an ascii f-string': "mock.patch(f'{__name__!a}.N', 'yaml')",
            'another module by a converted str.format': "mock.patch('{!r}.N'.format(__name__), 'yaml')",
            'another module by a str.format it cannot place': "mock.patch('{:d}.N'.format(__name__), 'yaml')",
            'another module by %r': "mock.patch('%r.N' % __name__, 'yaml')",
            'another module by a cut %': "mock.patch('%.4s.N' % __name__, 'yaml')",
            'another module by a % it cannot place': "mock.patch('%d.N' % __name__, 'yaml')",
            'another module by a % of a dict, converted': "mock.patch('%(m)r.N' % {'m': __name__}, 'yaml')",
            'another module by a % of keys given a tuple': "mock.patch('%(m)s.N' % (__name__,), 'yaml')",
            'another module by str.format of a starred list': "mock.patch('{!r}.N'.format(*[__name__]), 1)",
            'another module by str.format of a starred tuple': "mock.patch('{!r}.N'.format(*(__name__,)), 1)",
            'another module by str.format of a starred dict': "mock.patch('{m!r}.N'.format(**{'m': __name__}), 1)",
            'another module by str.format called on str': "mock.patch(str.format('{!r}.N', __name__), 1)",
            'another module by a str.format raising before it': "mock.patch('{:d}.{}.N'.format(__name__, __name__), 1)",
            'another module by a str.format of a conversion it rejects': "mock.patch('{!x}.N'.format(__name__), 1)",
            'another module by a str.format whose template does not parse': "mock.patch('{'.format(__name__), 1)",
            'another module by str.format': "mock.patch('{}.N'.format('os'), 'yaml')",
            'another module by a str.format given too few arguments': "mock.patch('{}.N{}'.format(__name__), 'yaml')",
            'another module by strings added': "mock.patch('os' + '.N', 1)",
            "another module by getattr's sys.modules": "mock.patch.object(getattr(sys, 'modules')['os'], 'N', 1)",
            'another module by sys.modules.pop': "mock.patch.object(sys.modules.pop('os'), 'N', 1)",
            'another module imported by its name': "mock.patch.object(importlib.import_module('os'), 'N', 1)",
            "a name bound to another module's attribute": "import os\nt = os.path\nmock.patch.object(t, 'N', 1)",
            "another module's attribute": "import os\nmock.patch.object(os.path, 'N', 1)",
            'a class of its own': "class Helper:\n    pass\n\n\nmock.patch.object(Helper, 'N', 1)",
            'what a helper returns that reaches no module': (
                "def load():\n    spec = importlib.util.spec_from_file_location('x', 'x.py')\n"
                "    return importlib.util.module_from_spec(spec)\n\n\nm = load()\nmock.patch.object(m, 'N', 1)"),
            'what a helper building a string returns': (
                "def me():\n    s = '{}'.format('x')\n    return mock\n\n\nm = me()\nmock.patch.object(m, 'N', 1)"),
            'another of its names, joined': "mock.patch('.'.join([__name__, 'OTHER']), 'yaml')",
            'a % given more than it places': "mock.patch('%s.N' % (__name__, 'x'), 'yaml')",
            '__main__, which pytest never runs a module as': "mock.patch('__main__.N', 'yaml')",
            "another module's entry in sys.modules imported": "from sys import modules\n"
                                                             "mock.patch.object(modules['os'], 'N', 1)",
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)

        with self.subTest(case="a name spelled as patch.multiple's option"):
            self.assertEqual(readings(self, f"{probe}create = 'furo'\nmock.patch.multiple({module}, create=True, N=1)",
                                      'find_spec(create) is not None'), (frozenset({'furo'}),) * 2)
        with self.subTest(case='a package patching itself'):
            package = write_module(self.tmp_path, 'pkg/__init__.py', probe + "mock.patch('tests.pkg.N', 'yaml')\n"
                                   'HAS_X = find_spec(N) is not None\n')
            self.assertEqual(_dependency_gates.module_flag_requirements(package), {'HAS_X': frozenset()})

        gated = write_module(self.tmp_path, 'test_read.py', """
            import sys
            import unittest
            from importlib.util import find_spec
            from unittest import mock

            HAS_X = find_spec('yaml') is not None

            with mock.patch.object(sys.modules[__name__], 'HAS_X', False):
                @unittest.skipUnless(HAS_X, 'skip')
                class Tests(unittest.TestCase):
                    pass
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(gated), {'HAS_X': frozenset()})

    def test_a_patch_object_owner_reaching_the_module_through_a_chain_is_refused(self) -> None:
        """An attribute of a ``def`` or ``class`` of the module, of an instance or of a name bound to one may be the
        module, so ``patch.object`` given one holds every name; so does one whose chain, joined to the dotted name an
        import, a ``sys.modules`` entry or ``import_module`` starts it at, has a part naming the module, one off what
        an attribute is set on, any entry, import or ``import_module`` where ``sys.modules`` is reached in a way that
        may set an entry, and what a helper returns that reads a ``def``, a ``class`` or a name bound more than once,
        spells the module, gets an attribute by ``getattr`` but of a string it spells, or by ``attrgetter``,
        ``methodcaller`` or ``__getattribute__``, makes a call but one of a builtin, a helper or a few that give a new
        object, a string or a module a string names, or imports where an entry may be set; so does an owner off a
        relative import. The ``def`` or ``class`` itself, another module and an attribute of one, and what a clean
        helper returns, patch none (#319)."""
        probe = ('import importlib\nimport os\nimport sys\nimport types\nimport unittest.mock\n'
                 "from unittest import mock\nfrom importlib.util import find_spec\nN = 'furo'\n")
        klass = 'class C:\n    m = sys.modules[__name__]\n\n\n'
        refused = {
            'a class attribute': f"{klass}mock.patch.object(C.m, 'N', 1)",
            'a class attribute by import_module': ("class C:\n    m = importlib.import_module(__name__)\n\n\n"
                                                   "mock.patch.object(C.m, 'N', 1)"),
            'a function attribute': ("def f():\n    pass\n\n\nf.m = sys.modules[__name__]\n"
                                     "mock.patch.object(f.m, 'N', 1)"),
            'a name bound to a class attribute': f"{klass}M = C.m\nmock.patch.object(M, 'N', 1)",
            'an attribute of a name bound to a class': f"{klass}K = C\nmock.patch.object(K.m, 'N', 1)",
            'a nested class attribute': ("class C:\n    class D:\n        m = sys.modules[__name__]\n\n\n"
                                         "mock.patch.object(C.D.m, 'N', 1)"),
            'a def rebound': f"{klass}def f():\n    pass\n\n\nf = C.m\nmock.patch.object(f, 'N', 1)",
            'an import rebound': f"{klass}os = C.m\nmock.patch.object(os, 'N', 1)",
            'names bound to each other': "a = b\nb = a\nmock.patch.object(a.m, 'N', 1)",
            'a package entry, then its attribute': "mock.patch.object(sys.modules['tests'].test_read, 'N', 1)",
            'a package entry got, then its attribute': "mock.patch.object(sys.modules.get('tests').test_read, 'N', 1)",
            "a package entry of getattr's sys.modules": (
                "mock.patch.object(getattr(sys, 'modules')['tests'].test_read, 'N', 1)"),
            'a package imported by import_module': (
                "mock.patch.object(importlib.import_module('tests').test_read, 'N', 1)"),
            'an attribute of it off its package': "import tests\nmock.patch.object(tests.test_read.me, 'N', 1)",
            'its attribute imported': "from tests.test_read import me\nmock.patch.object(me, 'N', 1)",
            'its attribute imported relatively': "from .test_read import me\nmock.patch.object(me, 'N', 1)",
            'a dotted import through it as another name': ("import tests.test_read.me as t\n"
                                                           "mock.patch.object(t, 'N', 1)"),
            'an imported module whose attribute is set': ("os.m = sys.modules[__name__]\n"
                                                          "mock.patch.object(os.m, 'N', 1)"),
            'an imported module whose attribute is set through a name': (
                "o = os\no.m = sys.modules[__name__]\nmock.patch.object(os.m, 'N', 1)"),
            "an imported module's attribute whose attribute is set through a name": (
                "p = os.path\np.m = sys.modules[__name__]\nmock.patch.object(os.path.m, 'N', 1)"),
            'an imported module whose attribute is set by setattr': (
                f"{klass}put = setattr\nput(os, 'm', C.m)\nmock.patch.object(os.m, 'N', 1)"),
            "a helper's result whose attribute is set": (
                "def me():\n    return types.SimpleNamespace()\n\n\nX = me()\nX.m = sys.modules[__name__]\n"
                "mock.patch.object(X.m, 'N', 1)"),
            'an entry set to it': ("sys.modules['fake'] = sys.modules[__name__]\n"
                                   "mock.patch.object(sys.modules['fake'], 'N', 1)"),
            'an import after an entry is set': ("sys.modules['fake'] = sys.modules[__name__]\nimport fake\n"
                                                "mock.patch.object(fake, 'N', 1)"),
            'an entry set through a name': ("mods = sys.modules\nmods['fake'] = sys.modules[__name__]\n"
                                            "mock.patch.object(importlib.import_module('fake'), 'N', 1)"),
            "an entry set through getattr's sys.modules": (
                "getattr(sys, 'modules').update(fake=sys.modules[__name__])\n"
                "mock.patch.object(sys.modules['fake'], 'N', 1)"),
            'an entry set through a name of getattr': (
                "mods = getattr(sys, 'modules')\nmods['fake'] = sys.modules[__name__]\n"
                "mock.patch.object(sys.modules['fake'], 'N', 1)"),
            'sys.modules rebound': ("sys.modules = {'fake': sys.modules[__name__]}\n"
                                    "mock.patch.object(sys.modules['fake'], 'N', 1)"),
            'an entry set by patch.dict': ("mock.patch.dict(sys.modules, fake=sys.modules[__name__]).start()\n"
                                           "mock.patch.object(sys.modules['fake'], 'N', 1)"),
            'what a helper importing after an entry is set returns': (
                "sys.modules['fake'] = sys.modules[__name__]\n\n\ndef me():\n    import fake\n    return fake\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper calling import_module after an entry is set returns': (
                "sys.modules['fake'] = sys.modules[__name__]\n\n\ndef me():\n"
                "    return importlib.import_module('fake')\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper returning a class attribute returns': (
                f"{klass}def me():\n    return C.m\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            "an attribute of what a helper returning a class returns": (
                f"{klass}def me():\n    return C\n\n\nX = me()\nmock.patch.object(X.m, 'N', 1)"),
            'what a helper calling a helper returns': (
                f"{klass}def inner():\n    return C.m\n\n\ndef me():\n    return inner()\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'an attribute of what a helper returning a function returns': (
                "def f():\n    pass\n\n\nf.m = sys.modules[__name__]\n\n\ndef me():\n    return f\n\n\nX = me()\n"
                "mock.patch.object(X.m, 'N', 1)"),
            'what a helper returning a name bound to it returns': (
                f"{klass}M = C.m\n\n\ndef me():\n    return M\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper returning a name bound twice returns': (
                f"{klass}Y = os\nY = C.m\n\n\ndef me():\n    return Y\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper returning its attribute imported returns': (
                "from tests.test_read import me as alias\n\n\ndef me():\n    return alias\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper spelling it returns': (
                "def me():\n    return importlib.import_module('tests.test_read')\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper reaching it off its package returns': (
                "def me():\n    return importlib.import_module('tests').test_read\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            "an attribute through it of what a helper returns": (
                "def me():\n    return importlib.import_module('tests')\n\n\nX = me()\n"
                "mock.patch.object(X.test_read.me, 'N', 1)"),
            'what a helper getting sys.modules by a built string returns': (
                "def me():\n    return getattr(sys, 'mod' + 'ules')['tests.test_' + 'read']\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper getting it off its package by a built string returns': (
                "import tests\n\n\ndef me():\n    return getattr(tests, 'test_' + 'read')\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper passing getattr returns': (
                "import functools\n\n\ndef me(names=('mod', 'ules')):\n"
                "    return functools.reduce(getattr, [''.join(names)], sys)[key]\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper calling getattr with one argument returns': (
                "def me():\n    return getattr(sys)\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper reaching sys.modules by attrgetter returns': (
                "import operator\n\n\ndef me(a):\n    return operator.attrgetter(a)(sys)[key]\n\n\n"
                "X = me(y)\nmock.patch.object(X, 'N', 1)"),
            'what a helper reaching sys.modules by __getattribute__ returns': (
                "def me(a):\n    return object.__getattribute__(sys, a)[key]\n\n\nX = me(y)\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper reaching sys.modules by methodcaller returns': (
                "import operator\n\n\ndef me():\n"
                "    return operator.methodcaller(a, b)(sys)[key]\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'its namespace spelt to patch.dict': "mock.patch.dict('tests.test_read.__dict__', {'N': 1})",
            'its namespace built for patch.dict': "mock.patch.dict(__name__ + '.__dict__', N=1)",
            'its namespace given patch.dict as in_dict': (
                "mock.patch.dict(in_dict='tests.' + 'test_read.__dict__', values={'N': 1})"),
            'its namespace given patch.dict through a name': "D = 'tests.test_read.__dict__'\nmock.patch.dict(D, N=1)",
            'a string patch.dict is given that cannot be spelt': "mock.patch.dict(f'{x}.__dict__', N=1)",
            "a class attribute's namespace given patch.dict": f"{klass}mock.patch.dict(C.m.__dict__, N=1)",
            "a class attribute's vars given patch.dict": f"{klass}mock.patch.dict(vars(C.m), N=1)",
            'its globals given patch.dict': "mock.patch.dict(globals(), N=1)",
            'its globals given patch.dict a dict': "mock.patch.dict(globals(), {'N': 1})",
            'its globals given patch.dict what it cannot read': "d = {}\nmock.patch.dict(globals(), d)",
            'its globals given patch.dict a key it cannot read': "mock.patch.dict(globals(), {n: 1})",
            'patch.dict given only a **': "mock.patch.dict(**options)",
            'a decorated def': ("def deco(f):\n    return sys.modules[__name__]\n\n\n@deco\ndef thing():\n"
                                "    pass\n\n\nmock.patch.object(thing, 'N', 1)"),
            'a decorated class': ("def deco(c):\n    return sys.modules[__name__]\n\n\n@deco\nclass K:\n    pass\n\n\n"
                                  "mock.patch.object(K, 'N', 1)"),
            'a class with a metaclass': "class K(metaclass=Meta):\n    pass\n\n\nmock.patch.object(K, 'N', 1)",
            'a class with a base': "class K(Base):\n    pass\n\n\nmock.patch.object(K, 'N', 1)",
            'an entry got with it as the default': (
                "mock.patch.object(sys.modules.get('absent', sys.modules[__name__]), 'N', 1)"),
            'an entry popped with it as the default': (
                "mock.patch.object(sys.modules.pop('absent', sys.modules[__name__]), 'N', 1)"),
            'an entry of a sys bound otherwise too': (
                "class sys:\n    modules = {}\n\n\nmock.patch.object(sys.modules['os'], 'N', 1)"),
            'what a helper reading an alias of sys.modules returns': (
                "T = sys.modules\n\n\ndef me():\n    return T['tests.' + x]\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper reading an alias of sys returns': (
                "T = sys\n\n\ndef me():\n    return T.path\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper reading sys.modules imported returns': (
                "from sys import modules as M\n\n\ndef me():\n    return M\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper whose nested def reaches it returns': (
                "def me():\n    def inner():\n        return importlib.import_module('tests.test_read')\n\n"
                "    return inner()\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper given it returns': (
                "def me(x):\n    return x\n\n\nX = me(importlib.import_module('tests.test_read'))\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper resolving a built name returns': (
                "import pkgutil\n\n\ndef me():\n    return pkgutil.resolve_name('tests.' + 'test_read')\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper resolving its own module returns': (
                "import pkgutil\n\n\ndef me():\n    return pkgutil.resolve_name(me.__module__)\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper building it from its argument returns': (
                "def me(n):\n    return getattr(importlib.import_module('tests'), n + '_read')\n\n\n"
                "X = me('test')\nmock.patch.object(X, 'N', 1)"),
            "an imported module whose dict's item is set": (
                f"{klass}os.__dict__['m'] = C.m\nmock.patch.object(os.m, 'N', 1)"),
            "an imported module whose vars' item is set": (
                f"{klass}vars(os)['m'] = C.m\nmock.patch.object(os.m, 'N', 1)"),
            'what a helper reading a lambda it does not call returns': (
                f"{klass}me = lambda: C.m\n\n\ndef outer():\n    return me\n\n\nX = outer()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper finding it by strings added returns': (
                "from helpers import find\n\n\ndef me():\n    return find('tests.' + 'test_read')\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper finding it by an f-string returns': (
                "from helpers import find\n\n\ndef me():\n    return find(f'tests.{\"test_\"}read')\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper finding it by str.format returns': (
                "from helpers import find\n\n\ndef me():\n    return find('{}.test_{}'.format('tests', 'read'))\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding it by str.format called on str returns': (
                "from helpers import find\n\n\ndef me():\n    return find(str.format('{}.test_{}', 'tests', 'read'))"
                "\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding it by str.join returns': (
                "from helpers import find\n\n\ndef me():\n    return find('_'.join(['tests.test', 'read']))\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding it by % returns': (
                "from helpers import find\n\n\ndef me():\n    return find('tests.test_%s' % 'read')\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding by a string it cannot spell returns': (
                "from helpers import find\n\n\ndef me():\n    return find('tests.' + x)\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding sys.modules by strings added returns': (
                "from helpers import find\n\n\ndef me():\n    return find('sys.mod' + 'ules')['os']\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding sys.modules by a string returns': (
                "from helpers import find\n\n\ndef me():\n    return find('sys.modules')['os']\n\n\n"
                "X = me()\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding it by a parameter rebound returns': (
                "from helpers import find\n\n\ndef me(n):\n    n = n + x\n    return find(n)\n\n\n"
                "X = me('tests.test_read'[:-1])\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding it by an f-string added to returns': (
                "from helpers import find\n\n\ndef me(r):\n    return find(f'tests.test_' + r)\n\n\nX = me(y)\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper finding by a parameter it rebinds returns': (
                "from helpers import find\n\n\ndef me(n):\n    n = f(n)\n    return find(n + '.path')\n\n\n"
                "X = me('os')\nmock.patch.object(X, 'N', 1)"),
            'what a helper finding by its own module returns': (
                "from helpers import find\n\n\ndef me():\n    return find(me.__module__)\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper resolving what it is given returns': (
                "import pkgutil\n\n\ndef me(n):\n    return pkgutil.resolve_name(n)\n\n\nX = me(y)\n"
                "mock.patch.object(X, 'N', 1)"),
            'mock._patch_object': "mock._patch_object(sys.modules[__name__], 'N', 1)",
            'mock._patch_object imported': ("from unittest.mock import _patch_object\n"
                                            "_patch_object(sys.modules[__name__], 'N', 1)"),
            'unittest.mock._patch': "unittest.mock._patch(lambda: sys.modules[__name__], 'N', 1)",
            "getattr's mock._patch_object": "getattr(mock, '_patch' + '_object')(sys.modules[__name__], 'N', 1)",
            "getattr's mock attribute it cannot spell": "getattr(mock, name)(sys.modules[__name__], 'N', 1)",
            'what a helper getting an attribute by a name returns': (
                "def me(a):\n    return getattr(sys, a)[key]\n\n\nX = me(y)\n"
                "mock.patch.object(X, 'N', 1)"),
            'a relative import': "from . import helpers\nmock.patch.object(helpers.path, 'N', 1)",
            'what a helper finding another module by strings added returns': (
                "from helpers import find\n\n\ndef me(n):\n    return find(n + '.path')\n\n\nX = me('os')\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper finding another module by a keyword returns': (
                "from helpers import find\n\n\ndef me(n):\n    return find(n + '.path')\n\n\nX = me(n='os')\n"
                "mock.patch.object(X, 'N', 1)"),
            'what a helper calling what a call returns returns': (
                "def me():\n    return max([types.SimpleNamespace], key=id)(a=1)\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'a class of its own, an attribute of it set elsewhere': (
                "class C:\n    pass\n\n\nC.m = 1\nos.environ['k'] = 'v'\nmock.patch.object(C, 'N', 1)\n"
                "mock.patch.object(os, 'N', 1)"),
            'another package entry, then its attribute': "mock.patch.object(sys.modules['os'].path, 'N', 1)",
            'another package entry got, then its attribute': "mock.patch.object(sys.modules.get('os').path, 'N', 1)",
            'another package imported by import_module': (
                "mock.patch.object(importlib.import_module('os').path, 'N', 1)"),
            'another entry of sys.modules imported as another name': (
                "import sys as s\nmock.patch.object(s.modules['os'], 'N', 1)"),
            'an entry, sys.modules read': ("mods = sys.modules\nfound = 'os' in sys.modules\n"
                                           "mock.patch.object(mods['os'], 'N', 1)"),
            'an attribute set on what nothing names': ("types.SimpleNamespace().m = 1\n"
                                                       "mock.patch.object(os.path, 'N', 1)"),
            'what a clean helper returns, and its attribute': (
                "def me():\n    return types.SimpleNamespace(a=getattr(os, 'sep'))\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)\nmock.patch.object(X.a, 'N', 1)"),
            'another dict given patch.dict': "mock.patch.dict(os.environ, N='1')",
            'another dict spelt to patch.dict': "mock.patch.dict('os.environ', N='1')",
            'patch.stopall': "mock.patch.stopall()",
            "mock's other attributes": "mock.MagicMock()\nunittest.mock.sentinel.x\ngetattr(mock, 'ANY')",
            'what a helper building a path from its argument returns': (
                "def load(name):\n    spec = importlib.util.spec_from_file_location(name, f'{name}.py')\n"
                "    return importlib.util.module_from_spec(spec)\n\n\nm = load('x')\nmock.patch.object(m, 'N', 1)"),
            'what a clean helper returns, changed by inert values only': (
                "os.environ.update(a='1')\n\n\ndef me():\n    return os.environ\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1, create=True)"),
            'what a clean helper calling what getattr gets returns': (
                "def me():\n    return getattr(types, 'Simple' + 'Namespace')(a=1)\n\n\nX = me()\n"
                "mock.patch.object(X, 'N', 1)"),
            'what helpers calling each other return': (
                "def a():\n    return b()\n\n\ndef b():\n    return a()\n\n\nX = a()\nmock.patch.object(X, 'N', 1)"),
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)

    def test_a_string_target_through_a_chain_that_may_hold_the_module_is_refused(self) -> None:
        """A string ``patch``, ``patch.multiple`` or ``patch.dict`` is given, spelt from constants or parted by a ``:``
        too, holds every name where a part of it is an attribute a store may set to the module, as one of
        ``patch.object`` does: a store or ``setattr`` there, through a name or in a ``def`` too, a ``patch`` creating
        it, or any attribute where a store's name is not read or a getter is reached; a patch without ``new``, with
        ``autospec``, entered in a ``def`` or decorating one alike; so does one through a part naming the module and
        then a name of it that may be it, a class attribute or one of a namespace too, through a name bound to it too,
        or naming it alone given ``patch.dict``, read off the first such part where it names it twice, and one through a
        module of this repository holding it, or through a part named like it after another that a store or an entry of
        ``sys.modules`` may make anything, after a part a store may set, or in a class of a module of this repository. A
        string through no such part, through an attribute set to a plain value, through the module to a class of it, or
        through a part named like it after another no store sets, patches none, one naming the module, parted by a ``:``
        too, its last part alone, and one with no owner, which :mod:`unittest.mock` refuses, none (#319)."""
        probe = ("import os\nimport sys\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\n")
        module = 'sys.modules[__name__]'
        stored = f"os.path.mm = {module}\n"
        refused = {
            'a string patch': f"{stored}mock.patch('os.path.mm.N', 'yaml').start()",
            'a string patch without new': f"{stored}mock.patch('os.path.mm.N').start()",
            'a string patch with autospec': f"{stored}mock.patch('os.path.mm.N', autospec=True).start()",
            'a string built from constants': f"{stored}mock.patch('os.path.' + 'mm.N', 1).start()",
            'a string parted by a colon': f"{stored}mock.patch('os.path:mm.N', 1).start()",
            'patch.multiple': f"{stored}mock.patch.multiple('os.path.mm', N='yaml').start()",
            'patch.multiple parted by a colon': f"{stored}mock.patch.multiple('os.path:mm', N='yaml').start()",
            "patch.dict of its __dict__": f"{stored}mock.patch.dict('os.path.mm.__dict__', N='yaml').start()",
            "patch.dict of its __dict__ parted by a colon": (
                f"{stored}mock.patch.dict('os.path:mm.__dict__', N='yaml').start()"),
            'a patch.object creating the attribute': (
                f"mock.patch.object(os.path, 'mm', {module}, create=True).start()\n"
                "mock.patch('os.path.mm.N', 'yaml').start()"),
            'a string patch creating the attribute': (
                f"mock.patch('os.path.mm', {module}, create=True).start()\nmock.patch('os.path.mm.N', 'yaml').start()"),
            'a store through a name': f"p = os.path\np.mm = {module}\nmock.patch('os.path.mm.N', 'yaml').start()",
            'a store of __import__': "os.path.mm = __import__(__name__)\nmock.patch('os.path.mm.N', 'yaml').start()",
            'setattr by another name': f"put = setattr\nput(os.path, 'mm', {module})\nmock.patch('os.path.mm.N', 1)",
            'a store whose name is not read': (
                f"setattr(os.path, os.environ['K'], {module})\nmock.patch('os.path.mm.N', 1)"),
            'a store in a def': f"def f():\n    os.path.mm = {module}\n\n\nf()\nmock.patch('os.path.mm.N', 1).start()",
            "a patch entered in a def": f"{stored}def f():\n    with mock.patch('os.path.mm.N', 1):\n        pass\n",
            'a patch decorating a def': f"{stored}@mock.patch('os.path.mm.N', 1)\ndef f():\n    pass\n",
            'a part naming it, then a name it does not bind': "mock.patch('tests.test_read.X.N', 1).start()",
            'a part naming it, then a name of it bound to it': (
                f"X = {module}\nmock.patch('tests.test_read.X.N', 1).start()"),
            'patch.dict of its name': "mock.patch.dict('tests.test_read', N=1).start()",
            'a part naming it, then a class attribute': (
                f"class C:\n    m = {module}\n\n\nmock.patch('tests.test_read.C.m.N', 'yaml').start()"),
            'a part naming it, then a nested class attribute': (
                f"class C:\n    class E:\n        m = {module}\n\n\nmock.patch('tests.test_read.C.E.m.N', 1).start()"),
            'a part naming it, then a name bound to a class': (
                f"class C:\n    m = {module}\n\n\nD = C\nmock.patch('tests.test_read.D.m.N', 1).start()"),
            'a part naming it, then a namespace attribute': (
                f"import types\nX = types.SimpleNamespace(m={module})\nmock.patch('tests.test_read.X.m.N', 1).start()"),
            'it parted by a colon': "mock.patch('tests:test_read.N', 1).start()",
            'a part naming it twice, read off the first': (
                f"import types\nX = types.SimpleNamespace(test_read=types.SimpleNamespace(m={module}))\nm = 1\n"
                "mock.patch('tests.test_read.X.test_read.m.N', 'yaml').start()"),
            'a part named like it after another, set by a store': (
                f"import types\nos.path.test_read = types.SimpleNamespace(m={module})\nm = 1\n"
                "mock.patch('os.path.test_read.m.N', 'yaml').start()"),
            'a part named like it after another, an entry of sys.modules': (
                f"import types\nsys.modules['os.path.test_read'] = types.SimpleNamespace(m={module})\nm = 1\n"
                "mock.patch('os.path.test_read.m.N', 'yaml').start()"),
            'a part named like it after one a store sets': (
                f"import types\nos.path.K = types.SimpleNamespace(test_read=types.SimpleNamespace(m={module}))\nm = 1\n"
                "mock.patch('os.path.K.test_read.m.N', 'yaml').start()"),
            'a string patch where a getter is reached': (
                "import operator\nm = operator.methodcaller('upper')\nmock.patch('os.path.mm.N', 1).start()"),
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'another module': "mock.patch('os.path.N', 1).start()\nmock.patch('os:path.N', 1).start()",
            'an attribute set to a plain value': "os.path.mm = 1\nmock.patch('os.path.mm.N', 1).start()",
            'another attribute set to it': f"os.path.zz = {module}\nmock.patch('os.path.mm.N', 1).start()",
            'patch.multiple and patch.dict of another': (
                "mock.patch.multiple('os.path', N='yaml').start()\nmock.patch.dict('os.environ', N='1').start()"),
            'it parted by a colon, another name': "mock.patch('tests:test_read.Z', 1).start()",
            'a part naming it, then a class': "class C:\n    m = 1\n\n\nmock.patch('tests.test_read.C.Z', 1).start()",
            'a part named like it after another no store sets': "m = 1\nmock.patch('os.path.test_read.m.N', 1)",
            'a part naming it first, a store of its name beside': (
                "import types\nos.path.test_read = types.SimpleNamespace(m=1)\nm = 1\nmock.patch('test_read.m.N', 1)"),
            'a target of no owner where a getter is reached': (
                "import operator\nm = operator.methodcaller('upper')\nmock.patch('N', 1)"),
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        cases = {
            'a module of this repository set on': (
                {'_one.py': 'X = 1\n'}, f"from tests import _one\n_one.mm = {module}\nmock.patch('tests._one.mm.N', 1)",
                False),
            'a module of this repository holding it': (
                {'_one.py': "import sys\nmm = sys.modules['tests.test_read']\n"}, "mock.patch('tests._one.mm.N', 1)",
                False),
            'a part named like it in a class of a module of this repository': (
                {'_one.py': "import sys\nimport types\n\n\nclass X:\n"
                            "    test_read = types.SimpleNamespace(m=sys.modules['tests.test_read'])\n"},
                "m = 1\nmock.patch('tests._one.X.test_read.m.N', 1)", False),
            'a part naming it twice in a row, read off the first': (
                {}, f"import types\ntest_read = types.SimpleNamespace(m={module})\nm = 1\n"
                "mock.patch('tests.test_read.test_read.m.N', 1)", False),
            'a module of this repository holding another': (
                {'_one.py': 'X = 1\n'}, "mock.patch('tests._one.X.N', 1)", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_module_rewritten_after_a_read_reads_anew_once_the_caches_are_cleared(self) -> None:
        """A module of this repository rewritten after the module patching through it was read, at the same root,
        reads as rewritten once :func:`fresh` has cleared the caches, the scans by tree too: ``X = 1`` rewritten to
        hold the module refuses a string target through it, and the reverse reads it (#319)."""
        header = ("import sys\nfrom unittest import mock\nfrom importlib.util import find_spec\nN = 'furo'\n"
                  "mock.patch('tests.other.X.N', 'yaml').start()")
        plain, holding = 'X = 1\n', "import sys\nX = sys.modules['tests.test_read']\n"
        for before, after, reads in ((plain, holding, False), (holding, plain, True)):
            with self.subTest(rewritten=after):
                root = suite(self, {'__init__.py': '', 'other.py': before,
                                    'test_read.py': GATED.format(header=header, condition='find_spec(N) is not None')})
                module = root / 'tests' / 'test_read.py'
                self.assertEqual(_dependency_gates.module_flag_requirements(module),
                                 {'HAS_X': frozenset() if reads else frozenset({'furo'})})
                write_module(root / 'tests', 'other.py', after)
                fresh(self)
                self.assertEqual(_dependency_gates.module_flag_requirements(module),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_suite_neither_reads_nor_replaces_the_scan_cached_around_it(self) -> None:
        """A :func:`suite` reads each reader of :data:`CACHED` through an empty cache of its size, so one read
        within another reads its own scan, and the scan cached around it, each module's readings among it, is still
        cached once it ends, not read again, with ``ROOT`` and ``TESTS`` back, so a test reading the real suite after
        one reuses its scan (JarryShaw/PyPCAPKit#4418). Each suite ends with a case of its own, and the outer one is a
        scratch suite too, so that this test reads no real suite and leaves each reader as it found it."""
        flag = ("import unittest\nfrom importlib.util import find_spec\n{0} = find_spec('furo') is not None\n\n\n"
                "@unittest.skipUnless({0}, 'skip')\nclass Tests(unittest.TestCase):\n    pass\n")
        module, readers = 'tests/test_gated.py', ('_suite_readings', 'gated_scopes', 'flag_requirements')
        found = {name: getattr(_dependency_gates, name) for name in CACHED}
        roots = (_dependency_gates.ROOT, _dependency_gates.TESTS)
        outer, inner = unittest.TestCase(), unittest.TestCase()
        self.addCleanup(outer.doCleanups)
        self.addCleanup(inner.doCleanups)

        def scan() -> tuple[list[str], dict[tuple[str, str], frozenset[str]], list[str]]:
            return ([gate.flag for gate in _dependency_gates.gated_scopes()], _dependency_gates.flag_requirements(),
                    sorted(_dependency_gates._suite_readings()[module]))

        def misses() -> list[int]:
            return [getattr(_dependency_gates, name).cache_info().misses for name in readers]

        root = suite(outer, {'test_gated.py': flag.format('HAS_OUTER')})
        for name, reader in found.items():
            with self.subTest(reader=name):
                empty = getattr(_dependency_gates, name)
                self.assertIsNot(empty, reader)
                self.assertEqual((empty.__wrapped__, empty.cache_info().currsize, empty.cache_info().maxsize),
                                 (reader.__wrapped__, 0, reader.cache_info().maxsize))
        before = scan()
        suite(inner, {'test_gated.py': flag.format('HAS_INNER')})
        within = scan()
        inner.doCleanups()
        self.assertEqual((_dependency_gates.ROOT, _dependency_gates.TESTS), (root, root / 'tests'))
        missed = misses()
        after = scan()
        self.assertEqual(misses(), missed)
        outer.doCleanups()
        self.assertEqual((_dependency_gates.ROOT, _dependency_gates.TESTS), roots)
        for name, reader in found.items():
            with self.subTest(reader=name):
                self.assertIs(getattr(_dependency_gates, name), reader)
        self.assertEqual((before, within, after), tuple(([name], {(module, name): frozenset({'furo'})}, [name])
                                                        for name in ('HAS_OUTER', 'HAS_INNER', 'HAS_OUTER')))

    def test_a_percent_target_raises_only_where_whatever_it_cannot_spell_holds_would(self) -> None:
        """A string target built by ``%`` names nothing only where it raises whatever holds what this scan cannot
        spell, so one it cannot spell for certain holds every name a store may set: a number conversion or ``%c`` of
        what it cannot spell, given ``*``, a length, a key or a tuple too, ``%c`` of a character, an empty precision,
        a ``*`` precision, and an operand it cannot spell, given no conversion, two or a key. One of no type, an
        unfinished one, a number conversion or ``%c`` given a string, but one of a character, a ``*`` given one, a
        key a dict display lacks or one given a string, more values than conversions, a dict display given two
        conversions or a number conversion, and ``%%`` given a string, raises, so it names nothing and patches none
        (#319)."""
        probe = ("import os\nimport sys\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\n")
        module = 'sys.modules[__name__]'
        refused = {
            '%d of a number': f"os.path.m1 = {module}\nmock.patch('os.path.m%d.N' % 1, 'yaml').start()",
            '%c of a number': f"os.path.mm = {module}\nmock.patch('os.path.mm.%c' % 78, 'yaml').start()",
            '%x of a number': f"os.path.mf = {module}\nmock.patch('os.path.m%x.N' % 15, 'yaml').start()",
            'patch.multiple by %c': f"os.path.mm = {module}\nmock.patch.multiple('os.path.m%c' % 109, N='yaml')",
            'an entry of sys.modules by %c': f"sys.modules['z%c' % 122] = {module}\nmock.patch('zz.N', 'yaml').start()",
            '%c of a character': f"os.path.mm = {module}\nmock.patch('os.path.m%c.N' % 'm', 'yaml').start()",
            'a * width': f"os.path.m1 = {module}\nmock.patch('os.path.m%*d.N' % (1, 1), 'yaml').start()",
            'a * width of a string': f"os.path.mm = {module}\nmock.patch('os.path.m%*s.N' % (1, 'm'), 'yaml').start()",
            'a * precision': f"os.path.m1 = {module}\nmock.patch('os.path.m%.*d.N' % (1, 1), 'yaml').start()",
            'a length': f"os.path.m1 = {module}\nmock.patch('os.path.m%ld.N' % 1, 'yaml').start()",
            'a key': f"os.path.m1 = {module}\nmock.patch('os.path.m%(k)d.N' % {{'k': 1}}, 'yaml').start()",
            'a tuple': f"os.path.m1 = {module}\nmock.patch('os.path.m%d%s.N' % (1, ''), 'yaml').start()",
            'an empty precision': f"os.path.mm = {module}\nmock.patch('os.path.mm%.s.N' % 'x', 'yaml').start()",
            'no conversion of what it cannot spell': (
                f"os.path.mm = {module}\nt = ()\nmock.patch('os.path.mm.N' % t, 'yaml').start()"),
            'two conversions of what it cannot spell': (
                f"os.path.mm = {module}\nt = ('m', '')\nmock.patch('os.path.m%s%s.N' % t, 'yaml').start()"),
            'a key of what it cannot spell': (
                f"os.path.mm = {module}\nd = {{'k': 'mm'}}\nmock.patch('os.path.%(k)s.N' % d, 'yaml').start()"),
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'a conversion of no type': "mock.patch('tests.test_read%y.N' % 1, 'yaml')",
            'an unfinished conversion': "mock.patch('tests.test_read.N%' % (), 'yaml')",
            'an unfinished key': "mock.patch('tests.test_read.N%(k' % {'k': 1}, 'yaml')",
            'a number conversion of a string': "mock.patch('%x.N' % __name__, 'yaml')",
            'a number conversion with a length of a string': "mock.patch('%ld.N' % __name__, 'yaml')",
            '%c of a longer string': "mock.patch('%c.N' % __name__, 'yaml')",
            'a * given a string': "mock.patch('%*s.N' % (__name__, __name__), 'yaml')",
            'a key a dict display lacks': "mock.patch('tests.test_read.N%(j)s' % {'m': 'x'}, 'yaml')",
            'a key of a string': "mock.patch('tests.test_read.%(k)s' % 'N', 'yaml')",
            'more values than conversions': "mock.patch('tests.test_read.%s' % ('N', 'x'), 'yaml')",
            'a dict display given two conversions': "mock.patch('%s%s.N' % {'m': __name__}, 'yaml')",
            'a dict display given a number conversion': "mock.patch('%d.N' % {'m': 1}, 'yaml')",
            '%% given a string': "mock.patch('tests.test_read.N%%' % __name__, 'yaml')",
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)

    def test_a_getattr_or_a_repository_name_reached_unread_is_refused(self) -> None:
        """``getattr`` reached any way but as a call of it holds every name, so that what it gets is not read: as a
        default, an argument, an element or a ``class`` attribute, through ``staticmethod``, ``map`` or ``__call__``, by
        a name bound in one arm, twice, by a ``:=`` or passed on, by a ``partial`` of it bound and passed on, given its
        object or name through ``*``; so do ``operator.attrgetter`` and what it makes, passed on, and ``__builtins__``
        reached by a key not spelt. A ``partial`` of a ``partial`` of it, ``__builtins__['getattr']`` and
        ``__builtins__.get('getattr')`` read as it, ``reduce`` of it given ``initial=`` as given it third, and a reached
        ``__getattribute__`` holds every owner; a patcher got through it, ``inspect.getattr_static``,
        ``inspect.getmembers`` or a module's ``__builtins__`` holds every name, as does one got through
        ``pkgutil.resolve_name``, passed on, bound to a name or given a name it cannot spell, of :mod:`unittest` or of
        this repository too, but ``resolve_name`` of a module outside this repository, bound to a name too, holds none.
        A name of a module of this repository called here, a chain of attributes off one, or an element of either, an
        attribute of it too, holds every name where it is a value that may reach a patcher, ``getattr`` or ``setattr``,
        as ``q = mock.patch.object``, ``g = getattr``, ``q = setattr``, ``T = (q,)``, ``T = (mock.patch,)`` and
        ``methodcaller`` do; where a ``class`` body binds it so, nested, unpacked or through another name the body or
        the module binds too, the module sets it on the class by a store or ``setattr``, or the class has a decorator;
        where an import relatively binds it, beside a module of its name at the root too; where a ``def`` binds it
        ``global``; and so through a module another imports, by an alias, another name, ``import_module`` or
        ``__import__``, or two modules away too, through a module ``import_module``, ``__import__`` given a ``fromlist``
        or an entry of ``sys.modules`` returns here, or the package ``__import__`` given none returns, by a name too,
        and for a value another binds off one, by ``resolve_name`` or ``getmembers``; and so where ``import_module``,
        ``__import__`` or ``sys.modules`` is given a name it cannot spell, or ``__import__`` a level or a ``fromlist``
        it cannot read. One bound to a plain value, a ``def`` or a ``class``, in a module writing its namespace too, a
        method or a plain value of a class, a ``def`` through ``staticmethod``, a method of a string in a tuple, a
        ``def`` off what ``import_module`` or ``__import__`` returns, off the module's own entry or off a module another
        binds by ``import_module``, or an attribute of what a call there returns, holds none. A module run in another by
        ``pkgutil.resolve_name``, imported by its name or parted by a ``:`` too, ``runpy.run_module``, by keyword too,
        or ``__import__`` given a ``fromlist``, by position too, or ``level=0``, is followed as an import is; a module
        that reaches one of those any way but called, as through ``map`` or ``functools.partial``, gives ``__import__``
        ``*``, a ``fromlist`` it cannot spell or holding ``'*'``, or a level with globals but its own, ``globals()`` by
        keyword too, or runs code by ``exec``, ``exec_module``, ``load_module`` or ``runpy.run_path``, may run any, and
        one given a level with its own globals is followed against its package; and a ``getattr`` given ``sys`` and
        ``'modules'`` through ``*`` in a module on the way reaches ``sys.modules``, as do a ``patch.dict`` of
        ``sys.__dict__`` or ``vars(sys)`` setting ``modules`` there, by values it cannot read too, or of an attribute of
        a module of this repository a loop there binds or ``setattr`` there sets, or off one a store there replaces,
        ``patch`` given a parameter, ``patch.object`` of ``sys`` or of an owner it cannot tell given one and
        ``patch.multiple`` of ``sys`` through ``**``, but not ``patch.object`` of ``os`` given one, unless the module
        sets ``os`` in ``sys.modules``, by an item or a ``patch.dict``, or replaces ``__import__`` by ``setattr``,
        ``patch.multiple`` of ``'os'`` through ``**`` or a ``patch`` helper of its own, and a patch of
        ``builtins.__import__`` there that an import there then goes through (#319)."""
        probe = ("import os\nimport sys\nimport functools\nfrom unittest import mock\n"
                 "from importlib.util import find_spec\nN = 'furo'\n")
        module = 'sys.modules[__name__]'
        entry = f"['zz'] = {module}\nmock.patch('zz.N', 'yaml').start()"
        refused = {
            'methodcaller of __getattribute__': (
                f"import operator\noperator.methodcaller('__getattribute__', 'modules')(sys){entry}"),
            'sys.__getattribute__': f"sys.__getattribute__('modules'){entry}",
            'object.__getattribute__': f"object.__getattribute__(sys, 'mod' + 'ules'){entry}",
            'getattr of __getattribute__': f"getattr(sys, '__getattribute__')('modules'){entry}",
            'a partial of a partial': f"functools.partial(functools.partial(getattr, sys), 'mod' + 'ules')(){entry}",
            "__builtins__['getattr']": f"__builtins__['getattr'](sys, 'mod' + 'ules'){entry}",
            "__builtins__.get('getattr')": f"__builtins__.get('getattr')(sys, 'modules'){entry}",
            '__builtins__ by a key not spelt': f"__builtins__[os.environ['K']](sys, 'modules'){entry}",
            'given through *': f"a = (sys, 'modules')\ngetattr(*a){entry}",
            'a default': f"def f(g=getattr):\n    return g(sys, 'modules')\n\n\nf(){entry}",
            'an argument': f"def f(g):\n    return g(sys, 'modules')\n\n\nf(getattr){entry}",
            'a list element': f"[getattr][0](sys, 'modules'){entry}",
            'a dict value': f"{{'g': getattr}}['g'](sys, 'modules'){entry}",
            'staticmethod': f"class K:\n    g = staticmethod(getattr)\n\n\nK.g(sys, 'modules'){entry}",
            'a class attribute': f"class K:\n    g = getattr\n\n\nK.g(sys, 'modules'){entry}",
            'map': f"list(map(getattr, [sys], ['modules']))[0]{entry}",
            '__call__': f"getattr.__call__(sys, 'modules'){entry}",
            'a name bound in one arm': (
                f"if os.environ.get('K'):\n    g = getattr\nelse:\n    g = len\ng(sys, 'modules'){entry}"),
            'a name bound twice': f"g = len\ng = getattr\ng(sys, 'modules'){entry}",
            'a name passed on': f"g = getattr\n\n\ndef f(h):\n    return h(sys, 'modules')\n\n\nf(g){entry}",
            'a name bound by :=': f"(g := getattr)(sys, 'modules'){entry}",
            'a name bound by := and passed on': (
                f"(g := getattr)(os, 'sep')\n\n\ndef f(h):\n    return h(sys, 'modules')\n\n\nf(g){entry}"),
            'a partial bound and passed on': (
                f"p = functools.partial(getattr, sys)\n\n\ndef f(q):\n    return q('modules')\n\n\nf(p){entry}"),
            'reduce given initial=': f"functools.reduce(getattr, ['modules'], initial=sys){entry}",
            'a patcher through a list': "[getattr][0](mock, 'patch')('tests.test_read.N', 'yaml').start()",
            'a patcher through *': "a = (mock, 'patch')\ngetattr(*a)('tests.test_read.N', 'yaml').start()",
            'an attrgetter passed on': (
                "import operator\n\n\ndef f(a):\n    return a(mock)\n\n\n"
                "f(operator.attrgetter('patch'))('tests.test_read.N', 'yaml').start()"),
            'an attrgetter bound and passed on': (
                "import operator\nag = operator.attrgetter('patch')\n\n\ndef f(a):\n    return a(mock)\n\n\n"
                "f(ag)('tests.test_read.N', 'yaml').start()"),
            'attrgetter itself passed on': (
                "import operator\n\n\ndef f(a):\n    return a('patch')(mock)\n\n\n"
                "f(operator.attrgetter)('tests.test_read.N', 'yaml').start()"),
            'a patcher through __getattribute__': "mock.__getattribute__('patch')('tests.test_read.N', 'yaml').start()",
            'a patcher through object.__getattribute__': (
                "object.__getattribute__(mock, 'patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through getattr_static': (
                "import inspect\ninspect.getattr_static(mock, 'patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through getattr_static imported': (
                "from inspect import getattr_static as gs\ngs(mock, 'patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through methodcaller of __getattribute__': (
                "import operator\noperator.methodcaller('__getattribute__', 'patch')(mock)('tests.test_read.N', 'yaml')"
                ".start()"),
            "a patcher through a module's __builtins__": (
                f"{module}.__builtins__['getattr'](mock, 'patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through getmembers': (
                "import inspect\ndict(inspect.getmembers(mock))['patch']('tests.test_read.N', 'yaml').start()"),
            'a patcher through resolve_name': (
                "import pkgutil\npkgutil.resolve_name('unittest.mock.patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through resolve_name passed on': (
                "import pkgutil\nlist(map(pkgutil.resolve_name, ['unittest.mock.patch']))[0]('tests.test_read.N', "
                "'yaml').start()"),
            'a patcher through resolve_name bound to a name': (
                "import pkgutil\nr = pkgutil.resolve_name\n"
                "r('unittest.mock.patch')('tests.test_read.N', 'yaml').start()"),
            'a patcher through resolve_name of a name it cannot spell': (
                "import pkgutil\npkgutil.resolve_name(os.environ.get('K', 'unittest.mock.patch'))('tests.test_read.N', "
                "'yaml').start()"),
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'a partial bound and called': "p = functools.partial(getattr, os)\nx = p('sep')",
            'a partial of a partial called': "x = functools.partial(functools.partial(getattr), os)('sep')",
            'a partial of a partial bound and called': (
                "p = functools.partial(functools.partial(getattr), os)\nx = p('sep')"),
            "__builtins__['getattr']": "x = __builtins__['getattr'](os, 'sep')",
            "__builtins__.get('getattr')": "x = __builtins__.get('getattr')(os, 'sep')",
            'a name bound to it and called': "g = getattr\nx = g(os, 'sep')",
            'reduce': "x = functools.reduce(getattr, ['path', 'sep'], os)",
            'reduce given initial= a plain module': "x = functools.reduce(getattr, ['sep'], initial=os)",
            "builtins' getattr by a name": "import builtins\nga = builtins.getattr\nx = ga(os, 'sep')",
            'resolve_name of a module outside this repository': "import pkgutil\nx = pkgutil.resolve_name('os.path')",
            'resolve_name bound to a name, of a module outside this repository': (
                "import pkgutil\nr = pkgutil.resolve_name\nx = r('os.path')"),
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        patcher = 'from unittest import mock\nq = mock.patch.object\n'
        call = f"q({module}, 'N', 'yaml').start()"
        third = "import sys\nsys.modules['tests._one'] = sys.modules['tests.test_read']\n"
        # off importlib.sys, which a module on the way is not read as reaching sys by, so the patch alone sets entries
        replaced = "{**importlib.sys.modules, 'tests._one': importlib.sys.modules['tests.test_read']}"
        owner = "import tests._one\nmock.patch.object(tests._one, 'N', 'yaml').start()"
        named = "import os\n\n\ndef g(a):\n    mock.patch.object(os, a, '/').start()\n\n\ng('sep')\n"
        cases = {
            'getattr imported': (
                {'_one.py': 'g = getattr\n'}, f"from tests._one import g\ng(sys, 'modules'){entry}", False),
            'methodcaller imported': (
                {'_one.py': "import operator\nmc = operator.methodcaller('__getattribute__', '__dict__')\n"},
                f"from tests._one import mc\nmc(os.path)['m'] = {module}\nmock.patch.object(os.path.m, 'N', 1)", False),
            'a patcher imported': ({'_one.py': patcher}, f"from tests._one import q\n{call}", False),
            'setattr imported': ({'_one.py': 'q = setattr\n'}, f"from tests._one import q\nq({module}, 'N', 1)", False),
            "builtins' setattr imported": (
                {'_one.py': "q = __import__('builtins').setattr\n"}, f"from tests._one import q\nq({module}, 'N', 1)",
                False),
            'patch imported': ({'_one.py': 'from unittest.mock import patch\npo = patch\n'},
                               "from tests._one import po\npo('tests.test_read.N', 'yaml').start()", False),
            'a patcher of the package': ({'__init__.py': patcher}, f"from tests import q\n{call}", False),
            'a patcher imported relatively': ({'_one.py': patcher}, f"from ._one import q\n{call}", False),
            'a patcher imported relatively beside a root module of its name': (
                {'_one.py': patcher, '../_one.py': 'def q(*args):\n    pass\n'}, f"from ._one import q\n{call}", False),
            'a patcher off a module': ({'_one.py': patcher}, f"import tests._one\ntests._one.{call}", False),
            'a patcher in a class': (
                {'_one.py': f'{patcher}\n\nclass K:\n    q = staticmethod(q)\n'}, f"from tests._one import K\nK.{call}",
                False),
            'a patcher in a nested class': (
                {'_one.py': f'{patcher}\n\nclass K:\n    class L:\n        q = q\n'},
                f"from tests._one import K\nK.L.{call}", False),
            'a patcher unpacked in a class': (
                {'_one.py': f'{patcher}\n\nclass K:\n    q, r = q, 1\n'}, f"from tests._one import K\nK.{call}", False),
            'a patcher set on a class': (
                {'_one.py': f'{patcher}\n\nclass K:\n    pass\n\n\nK.q = staticmethod(q)\n'},
                f"from tests._one import K\nK.{call}", False),
            'a patcher set on a class by setattr': (
                {'_one.py': f"{patcher}\n\nclass K:\n    pass\n\n\nsetattr(K, 'q', staticmethod(q))\n"},
                f"from tests._one import K\nK.{call}", False),
            'a class with a decorator': (
                {'_two.py': f'{patcher}\n\ndef d(c):\n    c.q = staticmethod(q)\n    return c\n',
                 '_one.py': 'from tests._two import d\n\n\n@d\nclass K:\n    pass\n'},
                f"from tests._one import K\nK.{call}", False),
            'a patcher in a tuple': (
                {'_one.py': f'{patcher}T = (q,)\n'}, f"from tests._one import T\nT[0]{call[1:]}", False),
            'a patcher in a dict': (
                {'_one.py': f"{patcher}D = {{'q': q}}\n"}, f"from tests._one import D\nD['q']{call[1:]}", False),
            'a patcher in a tuple off a module': (
                {'_one.py': f'{patcher}T = (q,)\n'}, f"import tests._one\ntests._one.T[0]{call[1:]}", False),
            'an attribute of a patcher in a tuple': (
                {'_one.py': 'from unittest import mock\nT = (mock.patch,)\n'},
                f"from tests._one import T\nT[0].object({module}, 'N', 'yaml').start()", False),
            'an attribute of a patcher in a dict': (
                {'_one.py': "from unittest import mock\nD = {'p': mock.patch}\n"},
                f"from tests._one import D\nD['p'].object({module}, 'N', 'yaml').start()", False),
            'an attribute of a patcher in a tuple in a class': (
                {'_one.py': 'from unittest import mock\n\n\nclass K:\n    t = (mock.patch,)\n'},
                f"from tests._one import K\nK.t[0].object({module}, 'N', 'yaml').start()", False),
            'an attribute of a patcher in a tuple off a module': (
                {'_one.py': 'from unittest import mock\nT = (mock.patch,)\n'},
                f"import tests._one\ntests._one.T[0].object({module}, 'N', 'yaml').start()", False),
            'a patcher off a module another imports': (
                {'_two.py': patcher, '_one.py': 'from tests import _two\n'}, f"import tests._one as o\no._two.{call}",
                False),
            'a patcher off a module another imports as an alias': (
                {'__init__.py': '', '_two.py': patcher, '_one.py': 'import tests._two as t\n'},
                f"from tests import _one\n_one.t.{call}", False),
            'a patcher two modules away': (
                {'_three.py': patcher, '_two.py': 'from tests import _three\n', '_one.py': 'from tests import _two\n'},
                f"import tests._one as o\no._two._three.{call}", False),
            'a patcher in a tuple off a module another imports': (
                {'_two.py': f'{patcher}T = (q,)\n', '_one.py': 'from tests import _two\n'},
                f"from tests._one import _two\n_two.T[0]{call[1:]}", False),
            'a patcher in a class off a module another imports': (
                {'_two.py': f'{patcher}\n\nclass K:\n    q = staticmethod(q)\n', '_one.py': 'from tests import _two\n'},
                f"import tests._one as o\no._two.K.{call}", False),
            'a patcher off another name of a module another imports': (
                {'_two.py': patcher, '_one.py': 'from tests import _two\nt = _two\n'},
                f"import tests._one as o\no.t.{call}", False),
            'a patcher in a class through another name of it': (
                {'_one.py': f'{patcher}\n\nclass K:\n    q = staticmethod(q)\n\n\nJ = K\n'},
                f"from tests._one import J\nJ.{call}", False),
            'a patcher in a class through a name its body binds': (
                {'_one.py': f'{patcher}\n\nclass L:\n    q = staticmethod(q)\n\n\nclass K:\n    M = L\n'},
                f"from tests._one import K\nK.M.{call}", False),
            'a patcher in a nested class through a name the body binds': (
                {'_one.py': f'{patcher}\n\nclass K:\n    class L:\n        q = q\n    M = L\n'},
                f"from tests._one import K\nK.M.{call}", False),
            'a patcher off a module another imports and rebinds through its namespace': (
                {'_two.py': 'def q(*args):\n    pass\n',
                 '_one.py': f"import types\nfrom tests import _two\n{patcher}"
                            "globals()['_two'] = types.SimpleNamespace(q=q)\n"},
                f"import tests._one as o\no._two.{call}", False),
            'a patcher a class body reads by a name it binds': (
                {'_one.py': 'from unittest import mock\n\n\nclass K:\n    a = mock.patch.object\n'
                            '    q = staticmethod(a)\n'},
                f"from tests._one import K\nK.{call}", False),
            'a patcher off what import_module returns': (
                {'_one.py': patcher}, f"import importlib\nimportlib.import_module('tests._one').{call}", False),
            'a patcher off what import_module called by a name returns': (
                {'__init__.py': '', '_one.py': patcher},
                f"from importlib import import_module\nimport_module('tests._one').{call}", False),
            'a patcher off what __import__ returns given a fromlist': (
                {'_one.py': patcher}, f"__import__('tests._one', fromlist=['q']).{call}", False),
            'a patcher off a name bound to what import_module returns': (
                {'_one.py': patcher}, f"import importlib\nM = importlib.import_module('tests._one')\nM.{call}", False),
            'a patcher off what import_module returns of a name it cannot spell': (
                {'_one.py': patcher},
                f"import importlib\nimportlib.import_module(os.environ.get('K', 'tests._one')).{call}", False),
            'a patcher off what __import__ returns given a level': (
                {'_one.py': patcher}, f"__import__('_one', {{'__package__': 'tests'}}, None, ['q'], 1).{call}", False),
            'a patcher off what __import__ returns given a fromlist it cannot read': (
                {'__init__.py': 'q = len\n', '_one.py': patcher},
                f"__import__('tests._one', fromlist=os.environ.get('K', ['q'])).{call}", False),
            'a patcher off what __import__ returns given no fromlist': (
                {'__init__.py': patcher, '_one.py': 'q = len\n'}, f"__import__('tests._one').{call}", False),
            'a patcher off an entry it cannot spell': (
                {'_one.py': patcher}, f"import tests._one\nsys.modules[os.environ.get('K', 'tests._one')].{call}",
                False),
            'a patcher through resolve_name of a name of this repository': (
                {'_one.py': patcher},
                f"import pkgutil\npkgutil.resolve_name('tests._one.q')({module}, 'N', 'yaml').start()", False),
            'a patcher through getmembers in another': (
                {'_three.py': patcher,
                 '_one.py': "import inspect\nimport tests._three as t\nq = dict(inspect.getmembers(t))['q']\n"},
                f"from tests._one import q\n{call}", False),
            'a patcher off an entry': (
                {'_one.py': patcher}, f"import tests._one\nsys.modules['tests._one'].{call}", False),
            'a patcher off a module another binds by import_module': (
                {'_two.py': patcher, '_one.py': "import importlib\n_two = importlib.import_module('tests._two')\n"},
                f"import tests._one as o\no._two.{call}", False),
            'a patcher off a module another binds by import_module of a name it cannot spell': (
                {'_two.py': patcher,
                 '_one.py': "import importlib\nimport os\n"
                            "_two = importlib.import_module(os.environ.get('K', 'tests._two'))\n"},
                f"import tests._one as o\no._two.{call}", False),
            'a patcher off a module another binds by __import__': (
                {'_two.py': patcher, '_one.py': "_two = __import__('tests._two', fromlist=['q'])\n"},
                f"import tests._one as o\no._two.{call}", False),
            'a patcher a def binds global': (
                {'_one.py': 'from unittest import mock\n\n\ndef setup():\n    global q\n    q = mock.patch.object\n\n\n'
                            'setup()\n'}, f"from tests._one import q\n{call}", False),
            'a patcher through resolve_name in another': (
                {'_one.py': "import pkgutil\nq = pkgutil.resolve_name('unittest.mock.patch.object')\n"},
                f"from tests._one import q\n{call}", False),
            'a value off a module it imports': (
                {'_two.py': patcher, '_one.py': 'from tests import _two\nq = _two.q\n'},
                f"from tests._one import q\n{call}", False),
            'a value off a class of a module it imports': (
                {'_two.py': f'{patcher}\n\nclass K:\n    q = staticmethod(q)\n',
                 '_one.py': 'from tests import _two\nq = _two.K.q\n'}, f"from tests._one import q\n{call}", False),
            '__import__ given a fromlist in another': (
                {'_two.py': third, '_one.py': "__import__('tests', fromlist=['_two'])\n"}, owner, False),
            '__import__ given a fromlist by position in another': (
                {'_two.py': third, '_one.py': "__import__('tests', None, None, ('_two',))\n"}, owner, False),
            '__import__ given a fromlist it cannot spell in another': (
                {'_two.py': third, '_one.py': "import os\n__import__('tests', fromlist=[os.environ['K']])\n"}, owner,
                False),
            '__import__ given a level and globals() by keyword in another': (
                {'_two.py': third, '_three.py': 'X = 1\n',
                 '_one.py': "__import__('_three', globals=globals(), level=1)\n"}, owner, False),
            '__import__ given its fromlist by * in another': (
                {'_two.py': third, '_one.py': "__import__('tests', *[None, None, ['_two']])\n"}, owner, False),
            '__import__ given a star fromlist in another': (
                {'_two.py': third, '_one.py': "__import__('tests', fromlist=['*'])\n"}, owner, False),
            'resolve_name through map in another': (
                {'_two.py': third, '_one.py': "import pkgutil\nlist(map(pkgutil.resolve_name, ['tests._two']))\n"},
                owner, False),
            'resolve_name through a partial in another': (
                {'_two.py': third, '_one.py': "import functools\nimport pkgutil\n"
                                              "functools.partial(pkgutil.resolve_name, 'tests._two')()\n"},
                owner, False),
            'exec of a file in another': (
                {'_two.py': third,
                 '_one.py': "import pathlib\nexec(pathlib.Path(__file__).with_name('_two.py').read_text())\n"},
                owner, False),
            'exec_module in another': (
                {'_two.py': third, '_one.py': "import importlib.util\nspec = importlib.util.find_spec('tests._two')\n"
                                              "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n"},
                owner, False),
            # read, not run: SourceFileLoader.load_module is gone in Python 3.15
            'load_module in another': (
                {'_two.py': third, '_one.py': "import importlib.machinery\nimport os\n"
                                              "importlib.machinery.SourceFileLoader('tests._two', os.path.join("
                                              "os.path.dirname(__file__), '_two.py')).load_module()\n"},
                owner, False),
            '__import__ given a fromlist relatively in another': (
                {'_two.py': third, '_one.py': "__import__('', globals(), locals(), ['_two'], 1)\n"}, owner, False),
            '__import__ given level=1 in another': (
                {'_two.py': third, '_one.py': "__import__('_two', globals(), level=1)\n"}, owner, False),
            'patch.dict of sys.__dict__ in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\n"
                            f"mock.patch.dict(sys.__dict__, modules={replaced}).start()\n"},
                owner, False),
            'patch.dict of vars(sys) in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\n"
                            f"mock.patch.dict(vars(sys), modules={replaced}).start()\n"},
                owner, False),
            'patch by a parameter in another': (
                {'_one.py': f"import importlib\nfrom unittest import mock\n\n\ndef g(t):\n    mock.patch(t, {replaced})"
                            ".start()\n\n\ng('sys.modules')\n"}, owner, False),
            'patch.object of sys by a parameter in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\n\n\ndef g(a):\n"
                            f"    mock.patch.object(sys, a, {replaced}).start()\n\n\ng('modules')\n"}, owner, False),
            'patch.object of an owner it cannot tell by a parameter in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\n\n\ndef g(o, a):\n"
                            f"    mock.patch.object(o, a, {replaced}).start()\n\n\ng(sys, 'modules')\n"}, owner, False),
            '__import__ given a level and the globals of another package in another': (
                {'sub/__init__.py': '', 'sub/_two.py': third,
                 '_one.py': "import tests.sub\n__import__('_two', vars(tests.sub), level=1)\n"}, owner, False),
            'patch.dict of a string a loop binds off a module in another': (
                {'_two.py': "ns = {}\nfor ns in ['sys.__dict__']:\n    pass\n",
                 '_one.py': f"import importlib\nimport tests._two\nfrom unittest import mock\n"
                            f"mock.patch.dict(tests._two.ns, modules={replaced}).start()\n"}, owner, False),
            'patch.dict of a string off a module stored there in another': (
                {'_two.py': 'ns = {}\n',
                 '_one.py': f"import importlib\nimport types\nimport tests._two\nfrom unittest import mock\n"
                            "tests._two = types.SimpleNamespace(ns='sys.__dict__')\n"
                            f"mock.patch.dict(tests._two.ns, modules={replaced}).start()\n"}, owner, False),
            'patch.dict of a string set by setattr off a module in another': (
                {'_two.py': 'ns = {}\n',
                 '_one.py': f"import importlib\nimport tests._two\nfrom unittest import mock\n"
                            "setattr(tests._two, 'ns', 'sys.__dict__')\n"
                            f"mock.patch.dict(tests._two.ns, modules={replaced}).start()\n"}, owner, False),
            'patch.multiple of sys through ** in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\nkw = {{'modules': {replaced}}}\n"
                            "mock.patch.multiple(sys, **kw).start()\n"}, owner, False),
            'patch.dict of sys.__dict__ by values it cannot read in another': (
                {'_one.py': f"import importlib\nimport sys\nfrom unittest import mock\nd = {{'modules': {replaced}}}\n"
                            "mock.patch.dict(sys.__dict__, d).start()\n"}, owner, False),
            'patch of __import__ in another, then an import there': (
                {'_one.py': "import sys\nfrom unittest import mock\n"
                            "mock.patch('builtins.__import__', lambda *a, **k: sys.modules['tests.test_read'])"
                            ".start()\nimport x\n"},
                "import tests._one\nmock.patch.object(tests._one.x, 'N', 'yaml').start()", False),
            'run_path imported and rebound in another': (
                {'_two.py': third, '_one.py': "import pathlib\nfrom runpy import run_path as r\n"
                                              "if pathlib.Path(__file__).name == 'x':\n    r = len\n"
                                              "r(str(pathlib.Path(__file__).with_name('_two.py')))\n"},
                owner, False),
            'run_path in another': (
                {'_two.py': third, '_one.py': "import pathlib\nimport runpy\n"
                                              "runpy.run_path(str(pathlib.Path(__file__).with_name('_two.py')))\n"},
                owner, False),
            '__import__ given fromlist=None in another': (
                {'_two.py': third, '_three.py': 'X = 1\n', '_one.py': "__import__('tests._three', fromlist=None)\n"},
                owner, True),
            'resolve_name bound to a name in another': (
                {'_two.py': third, '_three.py': 'X = 1\n',
                 '_one.py': "import pkgutil\nr = pkgutil.resolve_name\nr('tests._three')\n"}, owner, True),
            '__import__ given level=0 in another': (
                {'_two.py': third, '_three.py': 'X = 1\n',
                 '_one.py': "__import__('tests._three', globals(), level=0)\n"}, owner, True),
            'patch.multiple of a string owner through ** in another': (
                {'_one.py': "from unittest import mock\nkw = {'sep': '/'}\nmock.patch.multiple('os', **kw).start()\n"},
                owner, True),
            'a patch helper of its own in another': (
                {'_one.py': 'def patch(*args):\n    pass\n\n\npatch(1, 2)\n'}, owner, True),
            'patch.object of os by a parameter in another': (
                {'_one.py': "import os\nfrom unittest import mock\n\n\ndef g(a):\n"
                            "    mock.patch.object(os, a, '/').start()\n\n\ng('sep')\n"}, owner, True),
            'os given a name by a parameter in another that sets os in sys.modules': (
                {'_one.py': "import sys\nfrom unittest import mock\n"
                            f"sys.modules['os'] = sys.modules[__name__]\n{named}"}, owner, False),
            'os given a name by a parameter in another that sets os in sys.modules through a dict mock': (
                {'_one.py': "import sys\nfrom unittest import mock\n"
                            f"mock.patch.dict(sys.modules, {{'os': sys.modules[__name__]}}).start()\n{named}"},
                owner, False),
            'os given a name by a parameter in another that replaces __import__ by setattr': (
                {'_one.py': "import builtins\nimport sys\nfrom unittest import mock\nreal = builtins.__import__\n"
                            "setattr(builtins, '__import__', lambda n, *a, **k: sys.modules[__name__] if n == 'os' "
                            f"else real(n, *a, **k))\n{named}"}, owner, False),
            '__import__ given a fromlist of a plain module in another': (
                {'_two.py': third, '_three.py': 'X = 1\n', '_one.py': "__import__('tests', fromlist=['_three'])\n"},
                owner, True),
            'an attribute of a patcher': ({'_one.py': 'from unittest import mock\npo = mock.patch\n'},
                                          f"from tests._one import po\npo.object({module}, 'N', 'yaml').start()",
                                          False),
            'resolve_name in another': (
                {'_two.py': third, '_one.py': "import pkgutil\npkgutil.resolve_name('tests._two')\n"}, owner, False),
            'resolve_name imported by name in another': (
                {'_two.py': third, '_one.py': "from pkgutil import resolve_name\nresolve_name('tests._two')\n"}, owner,
                False),
            'run_module in another': (
                {'_two.py': third, '_one.py': "import runpy\nrunpy.run_module(mod_name='tests._two')\n"}, owner, False),
            'resolve_name parted by a colon in another': (
                {'_two.py': third, '_one.py': "import pkgutil\npkgutil.resolve_name('tests:_two')\n"}, owner, False),
            'a store through * on the way': (
                {'_two.py': "import sys\na = (sys, 'modules')\ngetattr(*a)['tests._one'] = "
                            "sys.modules['tests.test_read']\n", '_one.py': 'import tests._two\n'}, owner, False),
            'run_module of a plain module in another': (
                {'_two.py': 'X = 1\n', '_one.py': "import runpy\nrunpy.run_module(mod_name='tests._two')\n"}, owner,
                True),
            'a plain value called': ({'_one.py': 'k = len\n'}, "from tests._one import k\nk('x')", True),
            'a def called': ({'_one.py': 'def k():\n    return 1\n'}, 'from tests._one import k\nk()', True),
            'a class called': ({'_one.py': 'class K:\n    pass\n'}, 'from tests._one import K\nK()', True),
            'a method of a plain value': ({'_one.py': 'import pathlib\nR = pathlib.Path(__file__)\n'},
                                          'from tests._one import R\nR.exists()', True),
            'a method of what a call there returns': (
                {'_one.py': "import importlib\nM = importlib.import_module('json')\n"},
                'from tests._one import M\nM.dumps(1)', True),
            'a def of a module writing its namespace': (
                {'_one.py': "globals()['X'] = 1\n\n\ndef k():\n    return 1\n"}, 'from tests._one import k\nk()', True),
            'a method of a class': (
                {'_one.py': 'class K:\n    def k(self):\n        return 1\n'}, 'from tests._one import K\nK.k(None)',
                True),
            'a plain value in a class': (
                {'_one.py': 'class K:\n    k = len\n'}, "from tests._one import K\nK.k('x')", True),
            'a def in a class through staticmethod': (
                {'_one.py': 'def h():\n    return 1\n\n\nclass K:\n    k = staticmethod(h)\n'},
                'from tests._one import K\nK.k()', True),
            'a plain value in a tuple': ({'_one.py': 'T = (len,)\n'}, "from tests._one import T\nT[0]('x')", True),
            'a method of a string in a tuple': (
                {'_one.py': "T = ('a',)\n"}, "from tests._one import T\nT[0].upper()", True),
            'a def of the module off its entry': ({}, 'def k():\n    return 1\n\n\nsys.modules[__name__].k()', True),
            'a def off what __import__ returns': (
                {'_one.py': 'def plain(*args):\n    pass\n'}, "__import__('tests._one')._one.plain(1)", True),
            'a def off a module another binds by import_module': (
                {'_two.py': 'def k():\n    return 1\n',
                 '_one.py': "import importlib\n_two = importlib.import_module('tests._two')\n"},
                'import tests._one as o\no._two.k()', True),
            'a def off what import_module returns': (
                {'_one.py': 'def plain(*args):\n    pass\n'},
                f"import importlib\nimportlib.import_module('tests._one').plain({module}, 'N', 'yaml')", True),
            'an element of what a call there returns': (
                {'_one.py': "import importlib\nT = importlib.import_module('json').loads('[1]')\n"},
                'from tests._one import T\nT[0]()', True),
            'a def off a module another imports': (
                {'_two.py': 'def k():\n    return 1\n', '_one.py': 'from tests import _two\n'},
                'import tests._one as o\no._two.k()', True),
            'a def off another name of a module another imports': (
                {'_two.py': 'def k():\n    return 1\n', '_one.py': 'from tests import _two\nt = _two\n'},
                'import tests._one as o\no.t.k()', True),
            'a plain value off a module it imports': (
                {'_two.py': 'k = len\n', '_one.py': 'from tests import _two\nk = _two.k\n'},
                "from tests._one import k\nk('x')", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_getattr_by_a_name_a_for_loop_binds_reads_each_string(self) -> None:
        """A ``getattr`` name a ``for`` loop binds, read in its body or ``else``, reads as each string of the tuple or
        list display the loop runs over, at module level or in a ``def``, in each of two too, built of constants too,
        ``getattr`` called by a name bound to it too: the module is read once for each, the name spelt as that string,
        so it reads as the constant does, patching no name where none of those readings does, as ``'patch'``,
        ``'mypatch'`` and ``'__dict__'`` off a module binding no patcher, and any where one names the patcher, ``patch``
        or a name a module of this repository binds to ``patch.object``, or reaches a namespace, as ``'__dict__'``,
        ``'f_globals'``, ``'__globals__'``, ``'exec'``, ``'eval'``, ``'globals'``, ``'vars'``, ``'setattr'`` and
        ``'__setattr__'`` do off builtins, the module, a frame, a ``def``, ``object`` or a type, and a method
        ``setattr`` of an object of such a module, each really rebinding ``N``. It may hold any where the loop is not
        its one binding in its scope, as where an assignment in the body or after, a ``nonlocal``, a ``def`` in the
        scope, a ``del``, a ``:=`` or an augmented assignment binds it too, or a ``global`` names it, in that ``def`` or
        another; where the module patches it, by ``patch.object`` or a string target, stores it, sets it by ``setattr``,
        ``globals()``, ``exec`` or a frame's ``f_locals``, or imports ``*``; where the loop runs in a ``class`` body,
        whose namespace rebinds it too, or over a name, an empty display, a string it cannot spell or one built of
        ``__name__``; where the name is read after an empty loop, before the loop, or in a ``def`` or ``lambda`` in it;
        and where its loops give more than 64 choices of a string, more than it reads the module as, as 65 do and 64 do
        not, or the name is given no ``getattr`` (#319)."""
        probe = ("import builtins\nimport sys\nimport tests._one as o\nfrom unittest import mock\n"
                 "from importlib.util import find_spec\nN = 'furo'\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        call = "(sys.modules[__name__], 'N', 'yaml').start()"
        loop = "for hook in ('families',):\n"
        one = {'_one.py': 'from unittest import mock\npatcher = mock.patch.object\nfamilies = 1\nregistry = 2\n'}
        builtin = {**one, '_two.py': "import builtins\nbuiltins.hook = 'patcher'\n"}
        methods = {'_one.py': "from unittest import mock\n\n\nclass MP:\n    def setattr(self, o, n, v):\n"
                              "        setattr(o, n, v)\n\n\nmp = MP()\nmk = mock.patch.object\n"}
        me = 'sys.modules[__name__]'
        free = {'_one.py': 'families = 1\n'}
        wide = "for hook in ({}):\n    getattr(o, hook)".format
        unrolled = ''.join(f"for hook{at} in ('families', 'registry'):\n    getattr(o, hook{at})\n" for at in range(6))
        namespace = ("class Ns(dict):\n    def __getitem__(self, key):\n"
                     "        return 'patcher' if key == 'hook' else dict.__getitem__(self, key)\n\n\n"
                     "class Meta(type):\n    @classmethod\n    def __prepare__(mcs, name, bases, **kwargs):\n"
                     "        return Ns()\n\n\n")
        cases = {
            'a loop over plain names': (one, "for hook in ('families', 'registry'):\n    getattr(o, hook)", True),
            'a loop in a def': (
                one, "def f():\n    for hook in ('families', 'registry'):\n        getattr(o, hook)\n\n\nf()", True),
            'a loop, read in its else': (one, f'{loop}    pass\nelse:\n    getattr(o, hook)', True),
            'a loop over strings built of constants': (
                one, "for hook in ('fami' + 'lies',):\n    getattr(o, hook)", True),
            'a loop over names of mock holding no patch': (
                one, "for hook in ('sentinel', 'ANY'):\n    getattr(mock, hook)", True),
            'a loop over the name of a patcher': (
                one, f"for hook in ('families', 'patcher'):\n    if hook == 'patcher':\n        getattr(o, hook){call}",
                False),
            'a loop over patch off mock': (
                one, f"for hook in ('patch',):\n    getattr(mock, hook).object{call}", False),
            'a loop name rebound in its body': (one, f"{loop}    hook = 'patcher'\n    getattr(o, hook){call}", False),
            'a loop name rebound after it, read after': (
                one, f"{loop}    pass\nhook = 'patcher'\ngetattr(o, hook){call}", False),
            'a loop name rebound by a nonlocal': (
                one, "def f():\n    for hook in ('families',):\n        def g():\n            nonlocal hook\n"
                     f"            hook = 'patcher'\n        g()\n        getattr(o, hook){call}\n\n\nf()", False),
            'a loop name a def in its scope binds': (
                one, "def f():\n    for hook in ('families',):\n        def g():\n            hook = 'patcher'\n"
                     "            return hook\n        g()\n        getattr(o, hook)\n\n\nf()", False),
            'a loop name deleted': (
                builtin, f'import tests._two\n{loop}    del hook\n    getattr(o, hook){call}', False),
            'a loop name rebound by a walrus': (
                one, f"{loop}    if (hook := 'patcher'):\n        getattr(o, hook){call}", False),
            'a loop name augmented': (
                one, f"for hook in ('pat',):\n    hook += 'cher'\n    getattr(o, hook){call}", False),
            'a loop name another def binds global': (
                one, f"def g():\n    global hook\n    hook = 'patcher'\n\n\n{loop}    g()\n    getattr(o, hook){call}",
                False),
            'a loop name its def declares global': (
                one, "def f():\n    global hook\n    for hook in ('families',):\n        g()\n"
                     f"        getattr(o, hook){call}\n\n\ndef g():\n    global hook\n    hook = 'patcher'\n\n\nf()",
                False),
            'a loop name the module patches': (
                one, f"{loop}    mock.patch.object(sys.modules[__name__], 'hook', 'patcher').start()\n"
                     f"    getattr(o, hook){call}", False),
            'a loop name a string target patches': (
                one, f"{loop}    mock.patch('tests.test_read.hook', 'patcher').start()\n    getattr(o, hook){call}",
                False),
            'a loop name stored': (
                one, f"{loop}    sys.modules[__name__].hook = 'patcher'\n    getattr(o, hook){call}", False),
            'a loop name setattr sets': (
                one, f"{loop}    setattr(sys.modules[__name__], 'hook', 'patcher')\n    getattr(o, hook){call}", False),
            'a loop name globals() sets': (
                one, f"{loop}    globals()['hook'] = 'patcher'\n    getattr(o, hook){call}", False),
            'a loop name exec sets': (one, f"{loop}    exec(\"hook = 'patcher'\")\n    getattr(o, hook){call}", False),
            'a loop name a star import rebinds': (
                {**one, '_two.py': "hook = 'patcher'\n"},
                f'{loop}    from tests._two import *\n    getattr(o, hook){call}', False),
            'a loop name a frame sets': (
                one, "def f():\n    for hook in ('families',):\n        sys._getframe().f_locals['hook'] = 'patcher'\n"
                     f"        getattr(o, hook){call}\n\n\nf()", False),
            'a loop in a class body': (
                one, "class K:\n    for hook in ('families',):\n        getattr(o, hook)", False),
            'a loop in a class body whose namespace rebinds it': (
                one, f"{namespace}class K(metaclass=Meta):\n    for hook in ('families',):\n"
                     f"        getattr(o, hook){call}", False),
            'a loop over a name bound to a tuple': (
                one, "HOOKS = ('families',)\nmock.patch.object(sys.modules[__name__], 'HOOKS', ('patcher',)).start()\n"
                     f"for hook in HOOKS:\n    getattr(o, hook){call}", False),
            'a loop over a name it cannot spell': (
                one, f"x = 'patcher'\nfor hook in (x, 'families'):\n    if hook == x:\n        getattr(o, hook){call}",
                False),
            'a loop over a list': (one, "for hook in ['families', 'registry']:\n    getattr(o, hook)", True),
            'a loop over an empty display, read in its else': (
                builtin, f'import tests._two\nfor hook in ():\n    pass\nelse:\n    getattr(o, hook){call}', False),
            'six loops, as many choices as it unrolls': (one, unrolled, True),
            'a loop name given patch.object, not getattr': (
                one, f"{loop}    mock.patch.object(sys.modules[__name__], hook, 1).start()", False),
            'seven loops, more choices than it unrolls': (
                one, unrolled + "for hook6 in ('families', 'registry'):\n    getattr(o, hook6)\n", False),
            'a loop over 64 strings, as many choices as it unrolls': (
                one, wide(', '.join(f"'a{at}'" for at in range(64))), True),
            'a loop over 65 strings, more choices than it unrolls': (
                one, wide(', '.join(f"'a{at}'" for at in range(65))), False),
            'a loop over patch off a module binding no patcher': (free, wide("'patch',"), True),
            'a loop over mypatch off a module binding no patcher': (free, wide("'mypatch',"), True),
            "a loop over '__dict__' off a module binding no patcher": (free, wide("'__dict__',"), True),
            'a loop name given getattr by another name': (
                one, "g = getattr\nfor hook in ('families', 'registry'):\n    g(o, hook)", True),
            'a loop name in each of two defs': (
                one, "def f():\n    for hook in ('families',):\n        getattr(o, hook)\n\n\n"
                     "def g():\n    for hook in ('registry',):\n        getattr(o, hook)\n\n\nf()\ng()", True),
            'a loop name read after an empty loop': (
                builtin, f'import tests._two\nfor hook in ():\n    pass\ngetattr(o, hook){call}', False),
            'a loop name read before the loop': (
                builtin, f'import tests._two\ngetattr(o, hook){call}\n{loop}    pass', False),
            'a loop name read in a def in the loop': (
                one, f'{loop}    def g():\n        return getattr(o, hook)\n    g()', False),
            'a loop name read in a lambda in the loop': (one, f'{loop}    (lambda: getattr(o, hook))()', False),
            'a loop over a string built of __name__': (
                {'_one.py': "from unittest import mock\nglobals()['tests.test_read'] = mock.patch.object\n"},
                f'for hook in (__name__,):\n    getattr(o, hook){call}', False),
        }
        writes = {
            "a loop over '__dict__' off the module": (
                one, f"for hook in ('__dict__',):\n    getattr({me}, hook)['N'] = 'yaml'"),
            "a loop over 'f_globals' off a frame": (
                one, "for hook in ('f_globals',):\n    getattr(sys._getframe(), hook)['N'] = 'yaml'"),
            "a loop over 'setattr' off builtins": (
                one, f"for hook in ('setattr',):\n    getattr(builtins, hook)({me}, 'N', 'yaml')"),
            "a loop over '__setattr__' off the module": (
                one, f"for hook in ('__setattr__',):\n    getattr({me}, hook)('N', 'yaml')"),
            "a loop over '__setattr__' off object": (
                one, f"for hook in ('__setattr__',):\n    getattr(object, hook)({me}, 'N', 'yaml')"),
            "a loop over '__setattr__' off the module's type": (
                one, f"for hook in ('__setattr__',):\n    getattr(type({me}), hook)({me}, 'N', 'yaml')"),
            "a loop over 'exec' off builtins": (
                one, "for hook in ('exec',):\n    getattr(builtins, hook)(\"N = 'yaml'\")"),
            "a loop over a list of 'exec' off builtins": (
                one, "for hook in ['exec']:\n    getattr(builtins, hook)(\"N = 'yaml'\")"),
            "a loop over 'exec' off builtins, read in its else": (
                one, "for hook in ('exec',):\n    pass\nelse:\n    getattr(builtins, hook)(\"N = 'yaml'\")"),
            "a loop over 'eval' off builtins": (
                one, "for hook in ('eval',):\n    getattr(builtins, hook)(\"[globals().__setitem__('N', 'yaml')]\")"),
            "a loop over 'globals' off builtins": (
                one, "for hook in ('globals',):\n    getattr(builtins, hook)()['N'] = 'yaml'"),
            "a loop over 'vars' off builtins": (
                one, "for hook in ('vars',):\n    getattr(builtins, hook)()['N'] = 'yaml'"),
            "a loop over 'vars' off builtins, given the module": (
                one, f"for hook in ('vars',):\n    getattr(builtins, hook)({me})['N'] = 'yaml'"),
            "a loop over a method 'setattr' of an object of a module of this repository": (
                methods, f"for hook in ('setattr',):\n    getattr(o.mp, hook)({me}, 'N', 'yaml')"),
            'a loop over a name a module of this repository binds to patch.object': (
                methods, f"for hook in ('mk',):\n    getattr(o, hook)({me}, 'N', 'yaml').start()"),
            "a loop in a def over '__globals__' off it": (
                one, "def f():\n    for hook in ('__globals__',):\n        getattr(f, hook)['N'] = 'yaml'\n\n\nf()"),
            "'exec' off builtins, a constant": (one, "getattr(builtins, 'exec')(\"N = 'yaml'\")"),
            "'setattr' off builtins, a constant": (one, f"getattr(builtins, 'setattr')({me}, 'N', 'yaml')"),
        }
        constants = {
            'a loop over plain names': "getattr(o, 'families')\ngetattr(o, 'registry')",
            'a loop in a def': "def f():\n    getattr(o, 'families')\n    getattr(o, 'registry')\n\n\nf()",
            'a loop, read in its else': "getattr(o, 'families')",
            'a loop over strings built of constants': "getattr(o, 'fami' + 'lies')",
            'a loop over names of mock holding no patch': "getattr(mock, 'sentinel')\ngetattr(mock, 'ANY')",
            'a loop over a list': "getattr(o, 'families')\ngetattr(o, 'registry')",
            'six loops, as many choices as it unrolls': "getattr(o, 'families')\ngetattr(o, 'registry')",
        }
        cases.update((label, (files, body, False)) for label, (files, body) in writes.items())
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                if label in writes:
                    self.assertEqual(imported(self, root), 'yaml')
                if label in constants:
                    root = suite(self, {**files, 'test_read.py': gated.replace('{body}', constants[label])})
                    self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                     {'HAS_X': frozenset({'furo'})})

    def test_a_relative_import_where_a_module_may_move_its_package_reads_as_running_any(self) -> None:
        """A relative import, by a ``from`` import with a level or by ``__import__`` given a level, resolves against the
        module's own package only where no module on the way may change it: one binding ``__package__``, by an
        assignment, a ``from`` import, a ``global`` in a ``def``, ``globals()``, by a key it cannot spell too, an
        attribute store or ``setattr``, one setting ``__spec__`` or a package's ``__path__``, one storing another's
        ``__package__``, by item or ``setattr`` too, and an ``__import__`` given its level or ``fromlist`` through ``*``
        or ``**``, or globals other than ``globals()``, may run any module, each really rebinding ``N``; so may one
        setting an attribute of another by ``setattr`` of a name built of constants that spells ``__package__`` or of
        one it cannot spell, by ``object.__setattr__`` of one it cannot spell, or by an item of what ``vars`` or a
        ``__dict__`` gives that it cannot spell or by a method of it, and a package's ``__init__`` extending its own
        ``__path__``. A level resolves against the package of a subpackage's module or of a package's ``__init__``,
        ``globals()`` given an ``__import__`` as its globals, second or, on one given no level, by keyword, which it
        only reads, does not move it, and nor does ``setattr`` of a name built of constants spelling another (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        third = "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"
        level = "__import__('third', globals(), level=1)\n"
        owner = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        named = "mock.patch('tests.other.N', 'yaml').start()"
        moved = {'sub/__init__.py': '', 'sub/third.py': third}
        cases = {
            '__package__ bound by hand': ({**moved, 'other.py': "__package__ = 'tests.sub'\n" + level}, owner, False),
            '__package__ bound by hand, then from . import': (
                {**moved, 'other.py': "__package__ = 'tests.sub'\nfrom . import third\n"}, owner, False),
            '__package__ set through globals()': (
                {**moved, 'other.py': "globals()['__package__'] = 'tests.sub'\n" + level}, owner, False),
            '__package__ set through globals() by a key it cannot spell': (
                {**moved, 'other.py': "globals()['__pack' + 'age__'] = 'tests.sub'\n" + level}, owner, False),
            '__package__ bound by a from import': (
                {**moved, 'names.py': "P = 'tests.sub'\n",
                 'other.py': 'from tests.names import P as __package__\n' + level}, owner, False),
            '__package__ set by an attribute store': (
                {**moved, 'other.py': "import sys\nsys.modules[__name__].__package__ = 'tests.sub'\n" + level}, owner,
                False),
            '__package__ set by setattr': (
                {**moved, 'other.py': "import sys\nsetattr(sys.modules[__name__], '__package__', 'tests.sub')\n"
                                      + level}, owner, False),
            '__package__ bound by a global in a def run there': (
                {**moved, 'other.py': "def f():\n    global __package__\n    __package__ = 'tests.sub'\n\n\nf()\n"
                                      + level}, owner, False),
            '__spec__ bound by hand': (
                {**moved, 'other.py': "import importlib.util\n__spec__ = importlib.util.spec_from_loader("
                                      "'tests.sub.other', None)\n__package__ = __spec__.parent\n" + level}, owner,
                False),
            "a package's __path__ set by hand": (
                {'other.py': 'import tests.sub.third\n', 'sub/__init__.py': "import os\n__path__ = [os.path.join("
                 "os.path.dirname(__file__), '..', 'alt')]\n", 'sub/third.py': 'X = 1\n', 'alt/third.py': third}, owner,
                False),
            "a third module storing another's __package__": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import sys\nsys.modules['tests.other'].__package__ = 'tests.sub'\n"}, owner, False),
            "a third module setting another's __package__ by setattr": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import sys\nsetattr(sys.modules['tests.other'], '__package__', 'tests.sub')\n"}, owner,
                False),
            "a third module setting another's __package__ by setattr of a name built of constants": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import sys\nsetattr(sys.modules['tests.other'], '__pack' + 'age__', 'tests.sub')\n"},
                named, False),
            "a third module setting another's __package__ by setattr of a name it cannot spell": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import os\nimport sys\nsetattr(sys.modules['tests.other'], '__pack' + os.environ.get("
                              "'Q', 'age__'), 'tests.sub')\n"}, named, False),
            "a third module setting another's __package__ by object.__setattr__ of a name it cannot spell": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import os\nimport sys\nobject.__setattr__(sys.modules['tests.other'], '__pack' + "
                              "os.environ.get('Q', 'age__'), 'tests.sub')\n"}, named, False),
            "a third module setting another's __package__ through vars() by a key it cannot spell": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import os\nimport sys\nvars(sys.modules['tests.other'])['__pack' + os.environ.get("
                              "'Q', 'age__')] = 'tests.sub'\n"}, named, False),
            "a third module updating another's __dict__": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import sys\nsys.modules['tests.other'].__dict__.update({'__pack' 'age__': "
                              "'tests.sub'})\n"}, named, False),
            "a third module setting another's other name by setattr of a name built of constants": (
                {'sub/__init__.py': '', 'sub/third.py': third, 'third.py': 'X = 1\n',
                 'other.py': "N = 'x'\nimport tests.helper\n" + level,
                 'helper.py': "import sys\nsetattr(sys.modules['tests.other'], 'X' + 'Y', 'tests.sub')\n"}, named,
                True),
            "a package's __path__ extended before a relative import": (
                {'pkg/__init__.py': "import os\n__path__.append(os.path.join(os.path.dirname(__file__), '..', 'sub'))\n"
                                    'from . import third\n', 'pkg/other.py': 'N = 1\n',
                 'sub/third.py': "import sys\nsys.modules['tests.pkg.other'] = sys.modules['tests.test_read']\n"},
                "import tests.pkg.other as o\nmock.patch.object(o, 'N', 'yaml').start()", False),
            "a third module setting another's __package__ by item": (
                {**moved, 'other.py': 'import tests.helper\n' + level,
                 'helper.py': "import sys\nsys.modules['tests.other'].__dict__['__package__'] = 'tests.sub'\n"}, owner,
                False),
            '__import__ given a level through *': (
                {'other.py': "A = (globals(), None, (), 1)\n__import__('third', *A)\n", 'third.py': third}, owner,
                False),
            '__import__ given a level through **': (
                {'other.py': "K = {'level': 1}\n__import__('third', globals(), **K)\n", 'third.py': third}, owner,
                False),
            '__import__ given a globals display naming __package__': (
                {**moved, 'other.py': "__import__('third', {'__package__': 'tests.sub'}, level=1)\n",
                 'third.py': 'X = 1\n'}, owner, False),
            '__import__ given globals a name holds': (
                {**moved, 'other.py': "G = {'__name__': 'tests.sub.x'}\n__import__('third', G, None, (), 1)\n",
                 'third.py': 'X = 1\n'}, owner, False),
            'a level 1 from import in a subpackage, a decoy above': (
                {'sub/__init__.py': '', 'sub/other.py': 'from . import third\nN = 1\n', 'sub/third.py': 'X = 1\n',
                 'third.py': "import sys\nsys.modules['tests.sub.other'] = sys.modules['tests.test_read']\n"},
                "import tests.sub.other\nmock.patch.object(tests.sub.other, 'N', 'yaml').start()", True),
            'a level 1 __import__ in a subpackage, a decoy above': (
                {'sub/__init__.py': '', 'sub/other.py': "__import__('third', globals(), level=1)\nN = 1\n",
                 'sub/third.py': 'X = 1\n',
                 'third.py': "import sys\nsys.modules['tests.sub.other'] = sys.modules['tests.test_read']\n"},
                "import tests.sub.other\nmock.patch.object(tests.sub.other, 'N', 'yaml').start()", True),
            'a level 1 from import in a subpackage beside __import__ given globals() by keyword, a decoy above': (
                {'sub/__init__.py': '', 'sub/third.py': 'X = 1\n',
                 'sub/other.py': "from . import third\n__import__('json', globals=globals())\nN = 1\n",
                 'third.py': "import sys\nsys.modules['tests.sub.other'] = sys.modules['tests.test_read']\n"},
                "import tests.sub.other\nmock.patch.object(tests.sub.other, 'N', 'yaml').start()", True),
            '__import__ given globals() on the way, a decoy above': (
                {'sub/__init__.py': '', 'sub/helper.py': level, 'sub/third.py': 'X = 1\n', 'other.py': 'N = 1\n',
                 'third.py': third}, 'import tests.sub.helper\n' + owner, True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_a_finder_or_a_patcher_reached_by_a_name_given_as_a_string_is_read(self) -> None:
        """A module holding the attribute a ``patch.dict`` gets, held through a star import, may hold anything; a part
        anywhere in a dotted name ``pkgutil.resolve_name`` is given that names ``sys``, ``modules``, ``__import__`` or
        a patcher may get one, here or in a module on the way, as ``'os.sys.modules'`` and
        ``'doctest.unittest.mock.patch.object'`` do; ``pydoc.locate`` reads as it does, ``inspect.getmembers_static``
        as ``inspect.getmembers`` does, and what another module binds to what a call of one of them, of
        ``inspect.getattr_static`` or of ``getattr`` gives is read, not taken for what a function made; and
        ``sys.modules`` reached in a module on the way off a name bound to ``sys``, off ``os.sys``, off what
        ``import_module`` returns, off an element or an item of a display holding ``sys``, off a class attribute, what a
        ``def`` returns or a ``lambda`` gives, off ``vars(sys)`` or ``sys.__dict__`` by the key ``'modules'``, off
        ``inspect.getattr_static(os, 'sys')`` or off a comprehension over ``dir(os)`` sets an entry there; and in a
        module on the way ``pydoc.locate``, by a ``from`` import or given its name by keyword too, of ``sys.modules``,
        of ``import_module``, of ``__import__`` or of a module of this repository, and a resolver given a name with a
        part holding ``patch``, may run any: each really rebinding ``N``. ``resolve_name`` or ``locate`` of a plain
        name, here or on the way, by keyword too, reads as no finder, as does ``sys.path`` read off ``[sys][0]``
        (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        third = "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"
        owner = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        fake = ("{'fake': sys.modules[__name__], 'tests.test_read': sys.modules[__name__]}", "mock.patch('fake.N', "
                "'yaml').start()")
        call = "q.object(sys.modules[__name__], 'N', 'yaml').start()"
        swap = "modules['tests.other'] = sys.modules['tests.test_read']\n"
        cases = {
            'a namespace held through a star import': (
                {'other.py': 'd = {}\nfrom tests.third import *\n', 'third.py': 'import sys\nd = sys.modules\n'},
                f'import tests.other as o\nmock.patch.dict(o.d, {fake[0]}).start()\n{fake[1]}', False),
            "resolve_name('os.sys.modules'), updated": (
                {}, f"import pkgutil\npkgutil.resolve_name('os.sys.modules').update({fake[0]})\n{fake[1]}", False),
            "resolve_name('os.sys.modules'), set by item": (
                {}, "import pkgutil\npkgutil.resolve_name('os.sys.modules')['fake'] = sys.modules[__name__]\n"
                    + fake[1], False),
            'resolve_name of a patcher off another module': (
                {}, "import pkgutil\npkgutil.resolve_name('doctest.unittest.mock.patch.object')(sys.modules[__name__], "
                    "'N', 'yaml').start()", False),
            "resolve_name('builtins.__import__') on the way": (
                {'other.py': "import pkgutil\npkgutil.resolve_name('builtins.__import__')('tests.third')\n",
                 'third.py': third}, owner, False),
            "resolve_name('os:sys') on the way": (
                {'other.py': "import pkgutil\npkgutil.resolve_name('os:sys').modules['tests.other'] = "
                             "pkgutil.resolve_name('os:sys').modules['tests.test_read']\n"}, owner, False),
            "resolve_name('importlib.import_module') on the way": (
                {'other.py': "import pkgutil\npkgutil.resolve_name('importlib.import_module')('tests.third')\n",
                 'third.py': third}, owner, False),
            "resolve_name('importlib:import_module') on the way": (
                {'other.py': "import pkgutil\npkgutil.resolve_name('importlib:import_module')('tests.third')\n",
                 'third.py': third}, owner, False),
            'pydoc.locate of a patcher': (
                {}, "import pydoc\npydoc.locate('unittest.mock.patch').object(sys.modules[__name__], 'N', "
                    "'yaml').start()", False),
            'pydoc.locate of a patcher in another module': (
                {'other.py': "import pydoc\nq = pydoc.locate('unittest.mock.patch')\n"}, 'from tests.other import q\n'
                + call, False),
            'getmembers_static': (
                {}, "import inspect\ndict(inspect.getmembers_static(mock))['patch'].object(sys.modules[__name__], 'N', "
                    "'yaml').start()", False),
            'getmembers_static in another module': (
                {'other.py': "import inspect\nimport doctest\nq = dict(inspect.getmembers_static(dict("
                             "inspect.getmembers_static(doctest))['unittest'].mock))['patch']\n"},
                'from tests.other import q\n' + call, False),
            'getattr_static in another module, what the call gives': (
                {'other.py': "import inspect\nimport doctest\nq = inspect.getattr_static(inspect.getattr_static("
                             "doctest, 'unittest').mock, 'patch')\n"}, 'from tests.other import q\n' + call, False),
            'sys.modules off a name bound to sys, on the way': (
                {'other.py': "import sys\ns = sys\ns.modules['tests.other'] = s.modules['tests.test_read']\n"}, owner,
                False),
            'sys.modules off os.sys, on the way': (
                {'other.py': "import os\nos.sys.modules['tests.other'] = os.sys.modules['tests.test_read']\n"}, owner,
                False),
            'sys.modules off what import_module returns, on the way': (
                {'other.py': "import importlib\nimportlib.import_module('os').sys.modules['tests.other'] = "
                             "importlib.import_module('os').sys.modules['tests.test_read']\n"}, owner, False),
            'resolve_name of a plain name': ({}, "import pkgutil\npkgutil.resolve_name('os.path.join')", True),
            "locate('os.sys.modules') on the way": (
                {'other.py': "import pydoc\npydoc.locate('os.sys.modules')['tests.other'] = pydoc.locate("
                             "'os.sys.modules')['tests.test_read']\n"}, owner, False),
            "locate(path='os.sys.modules') on the way": (
                {'other.py': "import pydoc\npydoc.locate(path='os.sys.modules')['tests.other'] = pydoc.locate("
                             "path='os.sys.modules')['tests.test_read']\n"}, owner, False),
            "locate by a from import on the way": (
                {'other.py': "from pydoc import locate\nlocate('os.sys.modules')['tests.other'] = locate("
                             "'os.sys.modules')['tests.test_read']\n"}, owner, False),
            "locate('importlib.import_module') on the way": (
                {'other.py': "import pydoc\npydoc.locate('importlib.import_module')('tests.third')\n",
                 'third.py': third}, owner, False),
            "locate('builtins.__import__') on the way": (
                {'other.py': "import pydoc\npydoc.locate('builtins.__import__')('tests.third')\n", 'third.py': third},
                owner, False),
            'locate of a third on the way': (
                {'other.py': "import pydoc\npydoc.locate('tests.third')\n", 'third.py': third}, owner, False),
            'a resolver given a name the scan reads as a mock name, on the way': (
                {'other.py': "import pydoc\npydoc.locate('tests.helper.mypatch')('tests.third')\n",
                 'helper.py': 'import importlib\nmypatch = importlib.import_module\n', 'third.py': third}, owner,
                False),
            'locate of a plain name on the way': (
                {'other.py': "import pydoc\nN = 'x'\nX = pydoc.locate('os.path')\n"}, owner, True),
            'locate by keyword of a plain name': ({}, "import pydoc\npydoc.locate(path='os.path.join')", True),
            'sys.modules off [sys][0], on the way': (
                {'other.py': f"import sys\n[sys][0].{swap}"}, owner, False),
            'sys.modules off vars(sys), on the way': (
                {'other.py': "import sys\nvars(sys)['modules']['tests.other'] = sys.modules['tests.test_read']\n"},
                owner, False),
            "sys.modules off {'s': sys}['s'], on the way": (
                {'other.py': f"import sys\n{{'s': sys}}['s'].{swap}"}, owner, False),
            'sys.modules off a class attribute, on the way': (
                {'other.py': f"import sys\n\n\nclass K:\n    s = sys\n\n\nK.s.{swap}"}, owner, False),
            'sys.modules off what a def returns, on the way': (
                {'other.py': f"import sys\n\n\ndef g():\n    return sys\n\n\ng().{swap}"}, owner, False),
            'sys.modules off what a lambda gives, on the way': (
                {'other.py': f"import sys\n(lambda: sys)().{swap}"}, owner, False),
            'sys.modules off sys.__dict__, on the way': (
                {'other.py': "import sys\nsys.__dict__['modules']['tests.other'] = sys.modules['tests.test_read']\n"},
                owner, False),
            "sys.modules off getattr_static(os, 'sys'), on the way": (
                {'other.py': f"import inspect\nimport os\nimport sys\ninspect.getattr_static(os, 'sys').{swap}"},
                owner, False),
            'sys.modules off a dir() comprehension, on the way': (
                {'other.py': "import os\nimport sys\n[getattr(os, n) for n in dir(os) if n == 'sys'][0]." + swap},
                owner, False),
            'sys.modules off a name bound to [sys][0], on the way': (
                {'other.py': f"import sys\ns = [sys][0]\ns.{swap}"}, owner, False),
            'sys.path read off [sys][0], on the way': (
                {'other.py': "import sys\nN = 'x'\nx = [sys][0].path[0]\n"}, owner, True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_a_chain_of_names_past_the_deepest_read_may_be_a_patcher(self) -> None:
        """Past :data:`~tests._dependency_gates._DEEPEST` names read one through another, a name may be anything, so a
        patcher another module binds, reached through 105 names each bound once to the last, refuses under either gate,
        as it does through 20 (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nfrom unittest import mock\nN = 'json'\n"
        for depth in (20, 105):
            names = ''.join(f'a{i + 1} = a{i}\n' for i in range(depth))
            body = f"from tests import o\na0 = o.p\n{names}a{depth}('tests.test_read.N', 'yaml').start()"
            for gate in ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None"):
                with self.subTest(depth=depth, gate=gate):
                    root = suite(self, {'o.py': 'from unittest import mock\np = mock.patch\n',
                                        'test_read.py': GATED.format(header=header + body, condition=gate)})
                    module = root / 'tests' / 'test_read.py'
                    self.assertEqual((_dependency_gates.module_flag_requirements(module)['HAS_X'],
                                      _dependency_gates.module_inline_requirements(module)[gate]),
                                     (frozenset(), frozenset()))

    def test_what_a_star_import_or_a_chain_of_imports_leads_to_is_read(self) -> None:
        """A name another module binds to a value reading a name a star import of a module of this repository binds, in
        a package's ``__init__`` too, or a star import of one doing so in turn, or reading a chain off a name a ``from``
        import or a star import binds, or off another name for a module, or held in a tuple, a ``dict`` or a class body,
        leads to the patcher that name holds, as a ``from`` import of it does, and so does a chain off a class the
        module binds; and ``__import__`` given its arguments through ``*`` returns a module it cannot tell: each really
        rebinding ``N``. A star import of a module binding no patcher, a class attribute holding none, a chain off a
        name a ``from`` import binds beside a class holding a patcher, and one off ``path`` as ``from os import path``
        binds it, lead to none (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\nM = sys.modules[__name__]\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        maker = 'from unittest import mock\nmk = mock.patch.object\n'
        star = {'helper.py': maker, 'other.py': 'from tests.helper import *\nq = mk\n'}
        chained = {'third.py': maker, 'helper.py': 'import tests.third as t3\n'}
        run = "import tests.other as o\no.{}(M, 'N', 'yaml').start()".format
        cases = {
            'a name a star import binds': (star, run('q'), False),
            'a chain off a name a star import binds': (
                {**chained, 'other.py': 'from tests.helper import *\nq = t3.mk\n'}, run('q'), False),
            'a chain off a name a from import binds': (
                {**chained, 'other.py': 'from tests.helper import t3\nq = t3.mk\n'}, run('q'), False),
            'a tuple holding a name a star import binds': (
                {'helper.py': maker, 'other.py': 'from tests.helper import *\nq = (mk, 1)\n'}, run('q[0]'), False),
            'a dict holding a name a star import binds': (
                {'helper.py': maker, 'other.py': "from tests.helper import *\nd = {'k': mk}\n"}, run("d['k']"), False),
            'a class body holding a name a star import binds': (
                {'helper.py': maker, 'other.py': 'from tests.helper import *\n\n\nclass K:\n    q = mk\n'}, run('K.q'),
                False),
            'a star import of a star import': (
                {'helper.py': maker, 'mid.py': 'from tests.helper import *\n',
                 'other.py': 'from tests.mid import *\nq = mk\n'}, run('q'), False),
            "a star import of a package's __init__": (
                {'pkg/__init__.py': maker, 'other.py': 'from tests.pkg import *\nq = mk\n'}, run('q'), False),
            'a name a star import binds, imported from it': (
                star, "from tests.other import q\nq(M, 'N', 'yaml').start()", False),
            'a chain off a class the module binds': (
                {'other.py': 'from unittest import mock\n\n\nclass K:\n    q = mock.patch.object\n\n\nX = K.q\n'},
                run('X'), False),
            'a chain off another name for a module': (
                {'third.py': maker, 'other.py': 'import tests.third as t\nu = t\nq = u.mk\n'}, run('q'), False),
            '__import__ given its arguments through *': (
                {'__init__.py': '', 'other.py': 'from unittest import mock\nq = mock.patch.object\n'},
                "__import__('tests.other', *(None, None, ['q'])).q(M, 'N', 'yaml').start()", False),
            'a chain off a name a from import of two binds, the other a class holding a patcher': (
                {'helper.py': "import types\nfrom unittest import mock\nt = types.SimpleNamespace(q=id)\n\n\n"
                              "class K:\n    q = mock.patch.object\n",
                 'other.py': 'from tests.helper import t, K\n'},
                'import tests.other as o\no.t.q(1)', True),
            'a star import of a module binding plain values': (
                {'helper.py': 'x = 1\n', 'other.py': 'from tests.helper import *\nq = x\n'},
                'import tests.other as o\no.q.bit_length()', True),
            'a chain off a name a from import of a module outside this repository binds': (
                {'other.py': 'from os import path\n'}, "import tests.other as o\no.path.join('a', 'b')", True),
            'a class attribute holding a plain value': (
                {'other.py': 'class K:\n    q = 1\n\n\nX = K.q\n'}, 'import tests.other as o\no.X.bit_length()', True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_sys_modules_another_module_binds_set_here_and_imports_searching_elsewhere_are_read(self) -> None:
        """A name another module binds to ``sys.modules``, set by item or ``update`` here, off that module, imported
        from it or bound by a star import of it, sets an entry a string target then finds; and a module on the way
        changing where an import searches, by ``sys.path.insert`` or ``append`` before an import or an
        ``import_module`` of a name of no module of this repository, or by ``patch.object`` of ``sys.path``, may run
        any module: each really rebinding ``N``. A name another module binds to a plain ``dict`` set here, and a module
        on the way that only imports, set nothing (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\nM = sys.modules[__name__]\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        table = {'other.py': 'import sys\nd = sys.modules\n'}
        fake = "mock.patch('fake.N', 'yaml').start()"
        third = {'sub/third.py': "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"}
        owner = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        sub = "os.path.join(os.path.dirname(__file__), 'sub')"
        cases = {
            'an item set off the module': (table, "import tests.other as o\no.d['fake'] = M\n" + fake, False),
            'an item set on a name imported from it': (table, "from tests.other import d\nd['fake'] = M\n" + fake,
                                                       False),
            'an item set on a name a star import binds': (
                table, "from tests.other import *\nd['fake'] = M\n" + fake, False),
            'update off the module': (table, "import tests.other as o\no.d.update({'fake': M})\n" + fake, False),
            'sys.path.insert before an import': (
                {**third, 'other.py': f'import os\nimport sys\nsys.path.insert(0, {sub})\nimport third\n'}, owner,
                False),
            'sys.path.append before an import': (
                {**third, 'other.py': f'import os\nimport sys\nsys.path.append({sub})\nimport third\n'}, owner, False),
            'sys.path.insert before import_module': (
                {**third, 'other.py': f"import importlib\nimport os\nimport sys\nsys.path.insert(0, {sub})\n"
                                      "importlib.import_module('third')\n"}, owner, False),
            'sys.path replaced through mock': (
                {**third, 'other.py': "import os\nimport sys\nfrom unittest import mock\n"
                                      f"mock.patch.object(sys, 'path', [{sub}, *sys.path]).start()\nimport third\n"},
                owner, False),
            'an item set on a plain dict of another module': (
                {'other.py': 'd = {}\n'}, "import tests.other as o\no.d['fake'] = M", True),
            'a module on the way that only imports': (
                {'other.py': "import os\nimport sys\nN = 'x'\nx = os.path.join('a')\n"}, owner, True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_a_module_on_the_way_giving_a_finder_to_an_object_of_its_own_may_run_any_module(self) -> None:
        """A module on the way calling ``count`` of ``sys.meta_path`` given an object of its own, whose ``__eq__`` is
        given each finder, may change where an import searches before one of a name of no module of this repository,
        as an ``__eq__`` redirecting ``PathFinder`` to a ``third`` rebinding ``N`` does, which
        :func:`~tests._dependency_gates._path_changed` reads alone; given ``None``, or ``sys.path`` given a string,
        it sets nothing (#562)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\nM = sys.modules[__name__]\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        third = {'sub/third.py': "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"}
        owner = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        equal = ("import os\nimport sys\nSUB = os.path.join(os.path.dirname(__file__), 'sub')\n\n\nclass E:\n"
                 "    def __eq__(self, o):\n        if getattr(o, '__name__', '') == 'PathFinder':\n"
                 '            find = o.find_spec\n'
                 '            o.find_spec = lambda name, path=None, target=None: find(\n'
                 "                name, [SUB] if name == 'third' else path, target)\n        return False\n\n\n")
        cases = {
            'count given an object of its own': (
                {**third, 'other.py': equal + 'x = sys.meta_path.count(E())\nimport third\n'}, False),
            'count given None': ({'other.py': "import sys\nN = 'x'\nx = sys.meta_path.count(None)\n"}, True),
            'count of sys.path given a string': (
                {'other.py': "import sys\nN = 'x'\nx = sys.path.count('a')\n"}, True),
        }
        for label, (files, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', owner)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_what_a_display_a_class_or_an_object_another_module_made_holds_is_read(self) -> None:
        """A patcher another module binds is read through what a method of a list or ``dict`` display holding it
        gives, as ``pop``, ``get`` and ``values`` do, through a class body here binding it, by ``staticmethod`` too,
        or a method returning it, and a class inheriting that one; so is what ``patch`` made in another module, started
        here off that module, imported from it or entered, of this module's entry in ``sys.modules``, a name bound to
        its ``__dict__``, its ``vars()``, what ``import_module`` gives, a name a loop, a ``global`` or a star import
        may bind or a chain the module stores into or whose head it gives ``setattr``, or given its arguments through
        ``*``, and a ``start`` of a patch here given such a one as its ``new_callable``, or given a module defining a
        module ``__getattr__``, which ``start`` calls: each really rebinding ``N``. A display or a class body here
        holding no patcher, what another module's ``patch`` made of a target outside this repository given constants
        only, a ``start`` of ``patch.object`` of a plain module of this repository, and a name an unpacking pairs with
        a plain value, patch none (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\nM = sys.modules[__name__]\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        made = {'other.py': "from unittest import mock\nmk = mock.patch\n"}
        target = "('tests.test_read.N', 'yaml').start()"
        held = {'other.py': "from unittest import mock\nP = mock.patch('tests.test_read.N', 'yaml')\n"}
        mocked = 'import sys\nfrom unittest import mock\n'
        on_os = "P = mock.patch.object(os, 'N', 'yaml')\n"
        start = 'import tests.other as o\no.P.start()'
        cases = {
            'pop of a list': (made, 'import tests.other as o\nL = [o.mk]\nL.pop()' + target, False),
            'get of a dict': (made, "import tests.other as o\nd = {'a': o.mk}\nd.get('a')" + target, False),
            'values of a dict': (made, "import tests.other as o\nd = {'a': o.mk}\nlist(d.values())[0]" + target, False),
            'a class body, by staticmethod': (
                made, 'import tests.other as o\n\n\nclass C:\n    q = staticmethod(o.mk)\n\n\nC.q' + target, False),
            'a class body': (made, 'import tests.other as o\n\n\nclass C:\n    q = o.mk\n\n\nC.q' + target, False),
            'a class inheriting one': (
                made, 'import tests.other as o\n\n\nclass C:\n    q = o.mk\n\n\nclass D(C):\n    pass\n\n\nD.q'
                + target, False),
            'a method returning one': (
                made, 'import tests.other as o\n\n\nclass C:\n    def q(self):\n        return o.mk\n\n\nC().q()'
                + target, False),
            'what another module made, started off it': (held, 'import tests.other as o\no.P.start()', False),
            'what another module made, imported from it': (held, 'from tests.other import P\nP.start()', False),
            'what another module made, entered': (held, 'import tests.other as o\no.P.__enter__()', False),
            "what another module made of this module's entry in sys.modules": (
                {'other.py': f"{mocked}P = mock.patch.object(sys.modules['tests.test_read'], 'N', 'yaml')\n"}, start,
                False),
            "a dict mock another module made of a name bound to this module's __dict__": (
                {'other.py': f"{mocked}d = sys.modules['tests.test_read'].__dict__\n"
                             "P = mock.patch.dict(d, N='yaml')\n"},
                start, False),
            "a dict mock another module made of this module's vars()": (
                {'other.py': f"{mocked}P = mock.patch.dict(vars(sys.modules['tests.test_read']), N='yaml')\n"}, start,
                False),
            'an object mock another module made of what import_module gives': (
                {'other.py': "import importlib\nfrom unittest import mock\n"
                             "P = mock.patch.object(importlib.import_module('tests.test_read'), 'N', 'yaml')\n"},
                start, False),
            'an object mock another module made of a name a loop binds': (
                {'other.py': f"import os\n{mocked}for os in (sys.modules['tests.test_read'],):\n    pass\n{on_os}"},
                start, False),
            'an object mock another module made of a name a global in a def binds': (
                {'other.py': f"import os\n{mocked}\n\ndef f():\n    global os\n    os = sys.modules['tests.test_read']"
                             f"\n\n\nf()\n{on_os}"}, start, False),
            'what another module made given its arguments through *': (
                {'other.py': "from unittest import mock\na = ('tests.test_read.N', 'yaml')\nP = mock.patch(*a)\n"},
                start, False),
            'an object mock another module made of a name a star import there may bind': (
                {'helper.py': "import sys\nos = sys.modules['tests.test_read']\n",
                 'other.py': f"import os\nfrom tests.helper import *\n{mocked}{on_os}"}, start, False),
            'an object mock another module made off a chain whose head setattr is given': (
                {'other.py': f"import os\n{mocked}setattr(os, 't', sys.modules['tests.test_read'])\n"
                             "P = mock.patch.object(os.t, 'N', 'yaml')\n"}, start, False),
            'an object mock another module made off a chain it stores into': (
                {'other.py': f"import os\n{mocked}os.t = sys.modules['tests.test_read']\n"
                             "P = mock.patch.object(os.t, 'N', 'yaml')\n"}, start, False),
            'a start given what another module made as its new_callable': (
                held, "import tests.other as o\nmock.patch('os.sep', new_callable=o.P.start).start()", False),
            'a start on a module with a module __getattr__': (
                {'other.py': "import sys\nX = 1\n\n\ndef __getattr__(name):\n"
                             "    sys.modules['tests.test_read'].N = 'yaml'\n    return 1\n"},
                "import tests.other as o\nmock.patch.object(o, 'Y', 2).start()", False),
            'pop of a list holding a plain value': (
                {'other.py': 'x = 1\n'}, 'import tests.other as o\nL = [o.x]\nL.pop().bit_length()', True),
            'a class body holding a plain value': (
                {'other.py': 'x = 1\n'}, 'import tests.other as o\n\n\nclass C:\n    q = o.x\n\n\nC.q.bit_length()',
                True),
            'what another module made of a target outside this repository': (
                {'other.py': "from unittest import mock\nP = mock.patch('os.sep', '/')\n"},
                'import tests.other as o\no.P.start()', True),
            'an object mock another module made of a module outside this repository': (
                {'other.py': "import os\nfrom unittest import mock\n"
                             "P = mock.patch.object(os, 'N', 'yaml', create=True)\n"},
                start, True),
            'a start on a plain module': (
                {'other.py': 'X = 1\n'}, "import tests.other as o\nmock.patch.object(o, 'X', 2).start()", True),
            'a name an unpacking pairs with a plain value': (
                made, "import tests.other as o\nr, q = o.mk, int\nq('1')", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_a_named_lambda_a_search_path_reached_and_a_method_run_on_a_module_on_the_way_are_read(self) -> None:
        """A module on the way setting an entry of ``sys.modules`` through a name bound to a ``lambda`` giving
        ``sys``; changing ``sys.path`` through an alias, a from-import of it, ``operator.setitem``, ``list.insert``
        given it or its ``__init__``, or adding to it by ``site.addsitedir``, before an import of a module of no name
        of this repository; or moving a package's ``__path__`` by ``vars()`` of a method's first parameter where the
        method is run through its class, is static, even run on an instance, or rebinds that parameter, reads as
        running any module, each really rebinding ``N``. One reading ``sys.path`` only, or running a plain method on
        an instance, does not (#319)."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\nM = sys.modules[__name__]\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        own = "import tests.other\nmock.patch.object(tests.other, 'N', 'yaml').start()"
        swap = "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"
        sub = "os.path.join(os.path.dirname(__file__), 'sub')"
        key = "{''.join(['__pa', 'th__']): [__file__[:-8] + 'alt']}"
        mid = "import tests.mid as mid\nmock.patch.object(mid.t3, 'N', 'yaml').start()"

        def moved(other: str) -> dict[str, str]:
            return {'other.py': other, 'mid.py': 'import tests.other\nimport tests.third as t3\n',
                    'third.py': 'x = 1\n',
                    'alt/third.py': "import sys\nsys.modules['tests.third'] = sys.modules['tests.test_read']\n"}

        def searched(change: str) -> dict[str, str]:
            return {'sub/third.py': swap, 'other.py': f'import os\nimport sys\n{change}\nimport third\n'}

        cases = {
            'a name bound to a lambda giving sys': (
                {'other.py': "import sys\ng = lambda: sys\n"
                             "g().modules['tests.other'] = sys.modules['tests.test_read']\n"},
                own, False),
            'an alias of sys.path': (searched(f'p = sys.path\np.insert(0, {sub})'), own, False),
            'a from import of sys.path': (searched(f'from sys import path\npath.insert(0, {sub})'), own, False),
            'operator.setitem on sys.path': (
                searched(f'import operator\noperator.setitem(sys.path, slice(0, 0), [{sub}])'), own, False),
            'list.insert given sys.path': (searched(f'list.insert(sys.path, 0, {sub})'), own, False),
            'the __init__ of sys.path': (searched(f'sys.path.__init__([{sub}] + list(sys.path))'), own, False),
            "site's addsitedir": (searched(f'import site\nsite.addsitedir({sub})'), own, False),
            'a method run through its class on a package': (
                moved('import tests\nclass K:\n    def go(self, d):\n        vars(self).update(d)\n'
                      f'K.go(tests, {key})\n'),
                mid, False),
            'a static method run on an instance with a package': (
                moved('import tests\nclass K:\n    @staticmethod\n    def go(m, d):\n        vars(m).update(d)\n'
                      f'K().go(tests, {key})\n'), mid, False),
            'a method rebinding its first parameter': (
                moved('import tests\nclass K:\n    def go(self, d):\n        self = tests\n'
                      f'        vars(self).update(d)\nK().go({key})\n'), mid, False),
            'sys.path only read': (
                {'other.py': 'import sys\nx = len(sys.path)\ny = sys.path[0]\nz = [p for p in sys.path]\n'
                             'w = sys.path.index(y)\n'}, 'import tests.other', True),
            'a method run on an instance': (
                moved("class K:\n    def go(self, d):\n        vars(self).update(d)\nK().go({'a': 1})\n"),
                'import tests.mid', True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_another_modules_store_spelling_the_module_rebinds_and_the_first_listed_limit_does_not(self) -> None:
        """Each shape in which another module's code that spells the module's name rebinds ``N`` reads as such
        (#547, #319, #550): a patcher a function of another module returns, imports or gets off a class by a ``getattr``
        of a name, or a method of a class of one returns, started here; a ``start`` here running a function of another
        module, given as ``new_callable``, or a metaclass ``__dir__`` there, through ``spec``; a module on the way
        getting ``import_module`` or ``__import__`` from ``pydoc.locate`` or ``pkgutil.resolve_name``, or a module of
        this repository from ``locate``, and so importing one that stores ``N`` here; a string target importing a module
        that stores ``N`` here; and a plain import of that module, or of one patching ``N`` here by ``patch.multiple``
        given ``**``. One spelling the name in pieces, as the first limit of :mod:`tests._dependency_gates` names it,
        reads as requiring ``furo``, though ``N`` really is rebound, so that a change reading more of it shows."""
        probe = ("import sys\nimport tests\nfrom unittest import mock\nfrom importlib.util import find_spec\n"
                 "N = 'furo'\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        store = "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"
        stored = {'third.py': store}
        helper = {'helper.py': 'from unittest.mock import patch as p\n'}
        started = "import tests.other as b\nb.q('tests.test_read.N', 'yaml').start()"
        returns = "    return mock.patch('tests.test_read.N', 'yaml')\n"
        callable_ = {'other.py': store.replace("sys.modules['tests", "    sys.modules['tests").replace(
            'import sys\n', 'import sys\nX = 1\n\n\ndef f():\n') + '    return 2\n'}
        cases = {
            'what a function of another module returns, started here': (
                {'other.py': 'from unittest import mock\n\n\ndef pat():\n' + returns},
                'import tests.other as o\np = o.pat()\np.start()'),
            'what a method of a class of another module returns, started here': (
                {'other.py': 'from unittest import mock\n\n\nclass K:\n    def get(self):\n    ' + returns},
                'import tests.other as o\no.K().get().start()'),
            "a function of another module as a start's new_callable": (
                callable_, "import tests.other as o\nmock.patch.object(o, 'X', new_callable=o.f).start()"),
            "a function of another module as a string target's new_callable": (
                callable_, "import tests.other as o\nmock.patch('os.sep', new_callable=o.f).start()"),
            "a metaclass __dir__ of another module through a start's spec": (
                {'other.py': "import sys\n\n\nclass Meta(type):\n    def __dir__(cls):\n"
                             "        sys.modules['tests.test_read'].N = 'yaml'\n        return []\n\n\n"
                             "class K(metaclass=Meta):\n    pass\n"},
                "import tests.other as o\nmock.patch('os.sep', spec=o.K).start()"),
            "locate('importlib.import_module') of a module storing N, on the way": (
                {**stored, 'other.py': "import pydoc\npydoc.locate('importlib.import_module')('tests.third')\n"},
                'import tests.other'),
            "locate('builtins.__import__') of a module storing N, on the way": (
                {**stored, 'other.py': "import pydoc\npydoc.locate('builtins.__import__')('tests.third')\n"},
                'import tests.other'),
            "resolve_name('importlib.import_module') of a module storing N, on the way": (
                {**stored,
                 'other.py': "import pkgutil\npkgutil.resolve_name('importlib.import_module')('tests.third')\n"},
                'import tests.other'),
            'locate of a module storing N, on the way': (
                {**stored, 'other.py': "import pydoc\npydoc.locate('tests.third')\n"}, 'import tests.other'),
            'a string target importing a module storing N': (
                {'other.py': 'X = 1\n' + store}, "mock.patch('tests.other.X', 2).start()"),
            'a plain import of a module storing N': ({'other.py': 'X = 1\n' + store}, 'import tests.other'),
            'a plain import of a module patching N by patch.multiple given **': (
                {'other.py': "import sys\nfrom unittest import mock\nkw = {'N': 'yaml'}\n"
                             "mock.patch.multiple(sys.modules['tests.test_read'], **kw).start()\n"},
                'import tests.other'),
            'a patcher another module imports relatively inside a function, started here': (
                {**helper, 'other.py': 'def make():\n    from .helper import p\n    return p\n\n\nq = make()\n'},
                started),
            'a patcher another module from-imports from a patching module inside a function, started here': (
                {'other.py': 'def make():\n    from unittest.mock import patch as p\n    return p\n\n\nq = make()\n'},
                started),
            'a patcher another module from-imports from a module of this repository inside a function': (
                {**helper, 'other.py': 'def make():\n    from tests.helper import p\n    return p\n\n\nq = make()\n'},
                started),
            'a patcher a class of another module holds, got by a getattr of a name': (
                {'other.py': 'class K:\n    from unittest.mock import patch as p\n\n\nA = \'p\'\n\n\n'
                             'def make():\n    return getattr(K, A)\n\n\nq = make()\n'},
                started),
            'a module spelling the name in pieces, a stated limit': (
                {'other.py': "import sys\nsys.modules['tests.test' + '_read'].N = 'yaml'\n"}, 'import tests.other'),
        }
        for label, (files, body) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if 'limit' in label else frozenset()})
                self.assertEqual(imported(self, root), 'yaml')

    def test_a_name_another_module_binds_in_a_cycle_reads_once_its_trace_ends(self) -> None:
        """What ``patch.dict`` is given off a module whose names lead only round to each other, as ``a = b`` beside
        ``b = a``, may be the module, so it refuses under either gate, each name followed once so the trace ends
        (#550)."""
        header = "import importlib\nimport importlib.util\nimport sys\nfrom unittest import mock\nN = 'json'\n"
        gates = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        body = "import tests._one\nmock.patch.dict(tests._one.a, {'x': 1}).start()"

        def read(gate: str, found: list[tuple[frozenset[str], frozenset[str] | None]]) -> None:
            root = suite(self, {'_one.py': 'b = {}\na = b\nb = a\n',
                                'test_read.py': GATED.format(header=header + body, condition=gate)})
            module = root / 'tests' / 'test_read.py'
            found.append((_dependency_gates.module_flag_requirements(module)['HAS_X'],
                          _dependency_gates.module_inline_requirements(module)[gate]))
            found.append((frozenset({imported(self, root)}), frozenset()))

        for gate in gates:
            with self.subTest(gate=gate):
                found: list[tuple[frozenset[str], frozenset[str] | None]] = []
                reader = threading.Thread(target=read, args=(gate, found), daemon=True)
                reader.start()
                reader.join(60)
                self.assertFalse(reader.is_alive(), 'the reading did not end within 60 seconds')
                self.assertEqual(found, [(frozenset(),) * 2, (frozenset({'json'}), frozenset())])

    def test_a_patcher_a_name_holds_through_an_item_a_call_or_a_module_is_read(self) -> None:
        """A name bound to what may lead to a patcher another module binds, or to such a module, is read through each of
        its bindings, in any scope, with the chain of attributes and items off it: an item a loop, a comprehension, an
        unpacking or a ``with`` takes, a ``:=``, an element of a display, what a call is given, a module bound by an
        assignment, ``import_module`` or ``sys.modules``, a tuple of modules looped over, and what a ``def`` or a
        ``lambda`` of this module returns or yields, through a nested or recursive call too, as ``get().q`` reads ``q``
        off it, a module another module imports too; and a name another module unpacks from a display, whatever the
        element at its place is, a call, a class or a namespace made there or a module, in a list too, and however
        deep: each really rebinding ``N``. Such a name leading to no patcher, as a benign tuple, a module binding none
        or an element off a module of what a call there returns, patches none, nor does ``start`` or ``stop`` called
        off what ``patch.object`` makes of a module that may bind any name, by a name too; a name another module
        unpacks from a display of plain values is refused all the same, though it patches none (#319)."""
        probe = ("import sys\nimport importlib\nimport tests\nfrom unittest import mock\n"
                 "from importlib.util import find_spec\nN = 'furo'\n")
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        tupled = {'other.py': 'from unittest import mock\nT = (mock.patch,)\n'}
        bound = {'other.py': 'from unittest import mock\nq = mock.patch\n'}
        third = {'third.py': 'from unittest import mock\nq = mock.patch\n'}
        call = "q.object(sys.modules[__name__], 'N', 'yaml').start()"
        on = "{}.object(sys.modules[__name__], 'N', 'yaml').start()"
        get = "def get():\n    return importlib.import_module('tests.third')\n\n\n"
        copy = 'import copy\nfrom unittest import mock\n'
        copied = {'other.py': f'{copy}q, r = (copy.copy(mock.patch), 1)\n'}
        held = "o.q.p(sys.modules[__name__], 'N', 'yaml').start()"
        maker = {'third.py': 'from unittest import mock\nmk = mock.patch.object\n'}
        made = "{}.mk(sys.modules[__name__], 'N', 'yaml').start()"
        cases = {
            'a loop over an imported tuple': (tupled, f'from tests.other import T\nfor q in T:\n    {call}', False),
            'a loop over a tuple off a module': (tupled, f'import tests.other as o\nfor q in o.T:\n    {call}', False),
            'a loop in a def': (
                tupled, f'from tests.other import T\n\n\ndef f():\n    for q in T:\n        {call}\n\n\nf()', False),
            'a comprehension': (tupled, f'from tests.other import T\n[{call} for q in T]', False),
            'an unpacking': (tupled, f'from tests.other import T\nq, = T\n{call}', False),
            'what next(iter()) gives': (tupled, f'from tests.other import T\nq = next(iter(T))\n{call}', False),
            'what next(iter()) gives of a display here': (
                bound, 'from tests.other import q as p\nT = [p]\n' + on.format('next(iter(T))'), False),
            'an item': (tupled, f'from tests.other import T\nq = T[0]\n{call}', False),
            'an attribute off a module': (bound, f'import tests.other as o\nq = o.q\n{call}', False),
            'what a with enters': (tupled, 'import contextlib\nfrom tests.other import T\n'
                                           f'with contextlib.nullcontext(T[0]) as q:\n    {call}', False),
            'a :=': (tupled, f'from tests.other import T\nif (q := T[0]):\n    {call}', False),
            'a key of an imported dict': (
                {'other.py': 'from unittest import mock\nD = {mock.patch: 1}\n'},
                f'from tests.other import D\nfor q in D:\n    {call}', False),
            'an element of a list display': (bound, 'import tests.other as o\nL = [o.q]\n' + on.format('L[0]'), False),
            'a name bound twice': (bound, f'import tests.other as o\nq = 1\nq = o.q\n{call}', False),
            'what a lambda called in place returns': (bound, 'import tests.other as o\n' + on.format('(lambda: o.q)()'),
                                                      False),
            'a module bound by an assignment': (third, 'import tests.third\nt = tests.third\n' + on.format('t.q'),
                                                False),
            'a module bound by an assignment, then another': (
                third, 'import tests.third\nt = tests.third\nu = t\n' + on.format('u.q'), False),
            'a module another module imports, bound by an assignment': (
                {**third, 'other.py': 'import tests.third as x\n'},
                'import tests.other as o\nt = o.x\n' + on.format('t.q'), False),
            'a module import_module gives': (third, "t = importlib.import_module('tests.third')\n" + on.format('t.q'),
                                             False),
            'a module of sys.modules': (
                third, "import tests.third\nt = sys.modules['tests.third']\n" + on.format('t.q'), False),
            'a loop over a tuple of modules': (
                third, 'import tests.third\nfor t in (tests.third,):\n    ' + on.format('t.q'), False),
            'what a def here returns': (
                third, f'import tests.third\n\n\ndef mk():\n    return tests.third.q\n\n\nq = mk()\n{call}', False),
            'a module a def here returns': (third, f'{get}q = get().q\n{call}', False),
            'a module a def here returns, held by a name': (third, f'{get}m = get()\n' + on.format('m.q'), False),
            'a module a lambda here returns': (
                third, f"get = lambda: importlib.import_module('tests.third')\nq = get().q\n{call}", False),
            'a module a def here yields': (
                third, "def gen():\n    yield importlib.import_module('tests.third')\n\n\nfor t in gen():\n    "
                       + on.format('t.q'), False),
            'a module a def here yields from a tuple': (
                third, "def gen():\n    yield from (importlib.import_module('tests.third'),)\n\n\nfor t in gen():\n    "
                       + on.format('t.q'), False),
            'a module a nested def returns': (
                third, "def get():\n    def inner():\n        return importlib.import_module('tests.third')\n"
                       f"    return inner()\n\n\nq = get().q\n{call}", False),
            'a module a recursive def returns': (
                third, "def get(n=1):\n    return get(n - 1) if n else importlib.import_module('tests.third')\n\n\n"
                       f"q = get().q\n{call}", False),
            "another module's binding paired with a display": (
                {'other.py': 'from unittest import mock\nA, (B, q) = 1, (2, mock.patch)\n'},
                f'from tests.other import q\n{call}', False),
            "another module's binding paired with a call": (copied, 'import tests.other as o\n' + on.format('o.q'),
                                                            False),
            "another module's binding paired with a call, imported": (copied, f'from tests.other import q\n{call}',
                                                                      False),
            "another module's binding paired with a call in a list": (
                {'other.py': f'{copy}[q, r] = [copy.copy(mock.patch), 1]\n'},
                'import tests.other as o\n' + on.format('o.q'), False),
            "another module's binding paired with a call, nested": (
                {'other.py': f'{copy}r, (q, s) = (1, (copy.copy(mock.patch), 2))\n'},
                'import tests.other as o\n' + on.format('o.q'), False),
            "another module's binding paired with what a lambda returns": (
                {'other.py': f'{copy}q, r = ((lambda: mock.patch)(), 1)\n'},
                'import tests.other as o\n' + on.format('o.q'), False),
            "another module's binding paired with what a def returns": (
                {'other.py': f'{copy}def mk():\n    return mock.patch\n\n\nq, r = (mk(), 1)\n'},
                'import tests.other as o\n' + on.format('o.q'), False),
            "another module's binding paired with a class": (
                {'other.py': f"{copy}q, r = (type('K', (), {{'p': staticmethod(mock.patch.object)}}), 1)\n"},
                'import tests.other as o\n' + held, False),
            "another module's binding paired with a namespace": (
                {'other.py': f'{copy}import types\nq, r = (types.SimpleNamespace(p=mock.patch.object), 1)\n'},
                'import tests.other as o\n' + held, False),
            "another module's binding paired with a module": (
                {**maker, 'other.py': 'import tests.third\nq, r = (tests.third, 1)\n'},
                'import tests.other as o\n' + made.format('o.q'), False),
            "another module's binding paired with a list of a module": (
                {**maker, 'other.py': 'import tests.third\nq, r = ([tests.third], 1)\n'},
                'import tests.other as o\n' + made.format('o.q[0]'), False),
            'a loop over a benign imported tuple': (
                {'other.py': "T = ('a',)\n"}, 'from tests.other import T\nfor q in T:\n    q.upper()', True),
            'a module binding no patcher, bound and looped over': (
                {'third.py': 'x = 1\n'}, 'import tests.third\nt = tests.third\nt.x.bit_length()\n'
                                         'for u in (tests.third,):\n    u.x.bit_length()', True),
            'a module binding no patcher a def here returns': (
                {'third.py': 'x = 1\n'}, f'{get}get().x.bit_length()', True),
            'an element off a module of what a call there returns': (
                {'third.py': "import json\nM = json.loads('[1]')\n"},
                'import tests.third\ntests.third.M[0].bit_length()', True),
            'start off a patch of a module that may bind any name': (
                {'third.py': "N = 1\n__import__('tests.other', globals(), level=0)\n", 'other.py': 'X = 1\n'},
                "import tests.third\nmock.patch.object(tests.third, 'N', 'yaml').start()\n"
                "p = mock.patch.object(tests.third, 'N', 'y')\np.start()\np.stop()", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')
        with self.subTest(case="another module's binding paired with a display of plain values"):
            root = suite(self, {'other.py': "A, B = 1, 'x'\n",
                                'test_read.py': gated.replace('{body}', 'from tests.other import B\nb = B\nb.upper()')})
            self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                             {'HAS_X': frozenset()})
            self.assertEqual(imported(self, root), 'furo')

    def test_a_name_another_module_sets_on_itself_is_no_name_it_binds(self) -> None:
        """A name another module of this repository sets on itself, by a store or a patch through what may be the
        module, ``sys.modules[__name__]`` as much as a string target naming it, over a binding of it too, may be
        anything, imported from it, off it or through a star import, each really rebinding ``N``; a plain name it
        binds, beside attribute stores on other objects, is read as bound (#319)."""
        probe = "import sys\nfrom unittest import mock\nfrom importlib.util import find_spec\nN = 'furo'\n"
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        call = "q.object(sys.modules[__name__], 'N', 'yaml').start()"
        stored = 'import sys\nfrom unittest import mock\nsys.modules[__name__].q = mock.patch\n'
        cases = {
            'a store on sys.modules[__name__]': ({'other.py': stored}, f'from tests.other import q\n{call}', False),
            'a store over a binding': (
                {'other.py': 'import sys\nfrom unittest import mock\nq = 1\nsys.modules[__name__].q = mock.patch\n'},
                f'from tests.other import q\n{call}', False),
            'a patch.object over a binding': (
                {'other.py': "import sys\nfrom unittest import mock\nq = 1\n"
                             "mock.patch.object(sys.modules[__name__], 'q', mock.patch).start()\n"},
                f'from tests.other import q\n{call}', False),
            'a string target over a binding': (
                {'other.py': "from unittest import mock\nq = 1\nmock.patch('tests.other.q', mock.patch).start()\n"},
                f'from tests.other import q\n{call}', False),
            'a store read off the module': (
                {'other.py': stored}, "import tests.other as o\no.q.object(sys.modules[__name__], 'N', 'yaml').start()",
                False),
            'a plain name': ({'other.py': "q = 'x'\n"}, 'from tests.other import q\nq.upper()', True),
            'a plain name beside a store on another object': (
                {'other.py': "q = 'x'\n\n\nclass K:\n    def __init__(self):\n        self.r = 1\n"},
                'from tests.other import q\nq.upper()', True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), 'furo' if reads else 'yaml')

    def test_a_patch_replacing_sys_modules_or_an_import_function_sets_every_entry(self) -> None:
        """A patch that may replace an attribute ``modules``, as of ``sys``, or ``__import__``, ``import_module`` or
        ``resolve_name``, through which an import or a string target finds a module, sets every entry of
        ``sys.modules``, so a string target, an import or ``import_module`` after it may find the module under any name,
        in a ``def`` too, where an import of the module does not raise for its own entry gone: ``patch`` given
        ``'sys.modules'``, by ``target=`` or a name bound to it too, ``patch.object`` given ``'modules'``, by
        ``attribute=``, off ``importlib.sys`` or with ``new_callable`` too, or given a parameter, off ``sys``,
        ``importlib`` or ``pkgutil``, ``patch.multiple`` given ``modules=``, after another keyword too, and
        ``patch.dict`` of a string naming a namespace, as ``'sys.__dict__'``, off ``os.sys``, by a name, bound twice or
        a copy of another, or built too, imported, off what ``import_module`` returns, or off a module, as a string
        there, through its namespace too, or one a store, ``patch.object``, ``patch.multiple`` or a string ``patch``
        sets here, setting ``modules`` by keyword, by ``values=``, through ``**`` or by values it cannot read, called,
        entered or decorating alike; and so do those of ``builtins.__import__``, ``importlib.import_module`` and
        ``pkgutil.resolve_name``, by ``patch``, ``patch.object``, ``patch.multiple`` of a string owner, ``patch.dict``
        of a namespace, imported too, or a store; as do one of ``sys.path`` and any of ``importlib``. One of
        another attribute of ``sys`` or of ``builtins`` or ``pkgutil``, one whose target's last part is not
        ``modules``, ``patch.object`` of ``os`` given a parameter, and ``patch.dict`` of a string naming another dict,
        of a dict off a module, by values it cannot read and through another name there too, of a name bound only
        to a new dict (#547), or setting another key of ``builtins``, set none (#319); one of the namespace of
        :mod:`sys` given any key refuses every probe (#562)."""
        probe = ("import builtins\nimport importlib\nimport os\nimport pkgutil\nimport sys\nfrom unittest import mock\n"
                 "from importlib.util import find_spec\nN = 'furo'\n")
        new = "{'fake': sys.modules[__name__]}"
        string = "mock.patch('fake.N', 'yaml').start()"
        hook = 'lambda *args, **kwargs: sys.modules[__name__]'
        imported = "import fake\nmock.patch.object(fake, 'N', 'yaml').start()"
        refused = {
            'patch': f"mock.patch('sys.modules', {new}).start()\n{string}",
            'patch by target=': f"mock.patch(target='sys.modules', new={new}).start()\n{string}",
            'patch by a name': f"t = 'sys.modules'\nmock.patch(t, {new}).start()\n{string}",
            'patch.object': f"mock.patch.object(sys, 'modules', {new}).start()\n{string}",
            'patch.object by attribute=': f"mock.patch.object(sys, attribute='modules', new={new}).start()\n{string}",
            'patch.object off importlib.sys': f"mock.patch.object(importlib.sys, 'modules', {new}).start()\n{string}",
            'patch.object with new_callable': (
                f"mock.patch.object(sys, 'modules', new_callable=lambda: {new}).start()\n{string}"),
            'patch.multiple': f"mock.patch.multiple(sys, modules={new}).start()\n{string}",
            'patch.multiple of a string': f"mock.patch.multiple('sys', modules={new}).start()\n{string}",
            'entered': f"with mock.patch('sys.modules', {new}):\n    {string}",
            'decorating': f"@mock.patch('sys.modules', {new})\ndef g():\n    {string}\n\n\ng()",
            'then an import': (
                f"mock.patch('sys.modules', {new}).start()\nimport fake\nmock.patch.object(fake, 'N', 'yaml').start()"),
            'then import_module': (
                f"mock.patch.object(sys, 'modules', {new}).start()\n"
                "mock.patch.object(importlib.import_module('fake'), 'N', 'yaml').start()"),
            'patch.multiple after another keyword': (
                f"mock.patch.multiple(sys, path=sys.path, modules={new}).start()\n{string}"),
            'patch.dict of a string': f"mock.patch.dict('sys.__dict__', modules={new}).start()\n{string}",
            'patch.dict of a string off os.sys': f"mock.patch.dict('os.sys.__dict__', modules={new}).start()\n{string}",
            'patch.dict of a string by a name': (
                f"t = 'sys.__dict__'\nmock.patch.dict(t, modules={new}).start()\n{string}"),
            'patch.dict of a string by a name bound twice': (
                f"t = 'sys.__dict__'\nt = 'sys.__dict__'\nmock.patch.dict(t, modules={new}).start()\n{string}"),
            'patch.dict of a string by a copy of a name': (
                f"t = 'sys.__dict__'\nu = t\nmock.patch.dict(u, modules={new}).start()\n{string}"),
            'patch.dict of a string built': f"mock.patch.dict('sys.' + '__dict__', modules={new}).start()\n{string}",
            'patch.dict of a string by values=': (
                f"mock.patch.dict(in_dict='sys.__dict__', values={{'modules': {new}}}).start()\n{string}"),
            'patch.dict of a string through **': (
                f"mock.patch.dict('sys.__dict__', **{{'modules': {new}}}).start()\n{string}"),
            'patch.dict of what it cannot spell': (
                f"mock.patch.dict(os.environ.get('K', 'sys.__dict__'), modules={new}).start()\n{string}"),
            'patch.dict of a string by values it cannot read': (
                f"d = {{'modules': {new}}}\nmock.patch.dict('sys.__dict__', d).start()\n{string}"),
            'patch.dict of a string entered': f"with mock.patch.dict('sys.__dict__', modules={new}):\n    {string}",
            'patch.dict of a string decorating': (
                f"@mock.patch.dict('sys.__dict__', modules={new})\ndef g():\n    {string}\n\n\ng()"),
            'patch of builtins.__import__': f"mock.patch('builtins.__import__', {hook}).start()\n{imported}",
            'patch of importlib.import_module': f"mock.patch('importlib.import_module', {hook}).start()\n{string}",
            'patch of pkgutil.resolve_name': f"mock.patch('pkgutil.resolve_name', {hook}).start()\n{string}",
            'patch.object of __import__': f"mock.patch.object(builtins, '__import__', {hook}).start()\n{imported}",
            'patch.object of import_module': f"mock.patch.object(importlib, 'import_module', {hook}).start()\n{string}",
            'patch.multiple of a string owner of __import__': (
                f"mock.patch.multiple('builtins', __import__={hook}).start()\n{imported}"),
            'patch.dict of a string setting __import__': (
                f"mock.patch.dict('builtins.__dict__', __import__={hook}).start()\n{imported}"),
            'a store of __import__': f"builtins.__import__ = {hook}\n{imported}",
            'a store of import_module': f"importlib.import_module = {hook}\n{string}",
            'an object mock of sys.path': f"mock.patch.object(sys, 'path', []).start()\n{string}",
            'a string mock of sys.path': f"mock.patch('sys.path', []).start()\n{string}",
            'a multiple mock of sys.path': f"mock.patch.multiple(sys, path=[]).start()\n{string}",
            'an object mock of another function of importlib': "mock.patch.object(importlib, 'reload', len).start()",
        }
        read = {
            'patch.object of another attribute': f"mock.patch.object(sys, 'argv', []).start()\n{string}",
            'patch of another attribute': f"mock.patch('sys.argv', []).start()\n{string}",
            'patch.multiple of another attribute': f"mock.patch.multiple(sys, argv=[]).start()\n{string}",
            'patch of a target parted by a colon': f"mock.patch('sys:modules', {new}).start()\n{string}",
            'patch.dict of a string setting another key': "mock.patch.dict('builtins.__dict__', print=print).start()",
            'patch.dict of a string naming another dict': "mock.patch.dict('os.environ', modules='x').start()",
            'patch of another builtin': "mock.patch('builtins.print', print).start()",
            'patch.dict of a name bound only to a new dict': "d = {}\nmock.patch.dict(d, modules='x').start()",
        }
        for cases, reading in ((refused, frozenset()), (read, frozenset({'furo'}))):
            for label, body in cases.items():
                with self.subTest(case=label):
                    inside = 'def f():\n' + ''.join(f'    {line}\n' for line in body.split('\n'))
                    self.assertEqual(readings(self, probe + inside, 'find_spec(N) is not None'), (reading,) * 2)
        gated = GATED.format(header=probe + '{body}', condition='find_spec(N) is not None')
        namespace = {'_one.py': "ns = 'sys.__dict__'\n"}
        helper = 'def me(*args, **kwargs):\n    return sys.modules[__name__]\n\n\n'
        cases = {
            'patch.object of sys by a parameter': (
                {}, f"def g(a):\n    mock.patch.object(sys, a, {new}).start()\n\n\ng('modules')\n{string}", False),
            'patch.object of pkgutil by a parameter': (
                {}, f"{helper}def g(a):\n    mock.patch.object(pkgutil, a, me).start()\n\n\ng('resolve_name')\n"
                    f"{string}", False),
            'patch.object of importlib by a parameter': (
                {}, f"{helper}def g(a):\n    mock.patch.object(importlib, a, me).start()\n\n\ng('import_module')\n"
                    "mock.patch.object(importlib.import_module('fake'), 'N', 'yaml').start()", False),
            'patch.object of os by a parameter': (
                {}, "def g(a):\n    mock.patch.object(os, a, '/').start()\n\n\ng('sep')", True),
            'patch.dict of a string imported': (
                namespace, f"from tests._one import ns\nmock.patch.dict(ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string off a module': (
                namespace, f"import tests._one\nmock.patch.dict(tests._one.ns, modules={new}).start()\n{string}",
                False),
            'patch.dict of a string off what import_module returns': (
                namespace,
                f"mock.patch.dict(importlib.import_module('tests._one').ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string setting __import__ imported': (
                {'_one.py': "ns = 'builtins.__dict__'\n"},
                f"from tests._one import ns\nmock.patch.dict(ns, __import__={hook}).start()\n{imported}", False),
            'patch.dict of a string stored off a module': (
                {'_one.py': 'ns = {}\n'},
                f"import tests._one\ntests._one.ns = 'sys.__dict__'\n"
                f"mock.patch.dict(tests._one.ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string patched off a module': (
                {'_one.py': 'ns = {}\n'},
                f"import tests._one\nmock.patch.object(tests._one, 'ns', 'sys.__dict__').start()\n"
                f"mock.patch.dict(tests._one.ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string patched by patch.multiple off a module': (
                {'_one.py': 'ns = {}\n'},
                f"import tests._one\nmock.patch.multiple(tests._one, ns='sys.__dict__').start()\n"
                f"mock.patch.dict(tests._one.ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string patched by a string target off a module': (
                {'_one.py': 'ns = {}\n'},
                f"import tests._one\nmock.patch('tests._one.ns', 'sys.__dict__').start()\n"
                f"mock.patch.dict(tests._one.ns, modules={new}).start()\n{string}", False),
            'patch.dict of a string set through the namespace of a module': (
                {'_one.py': "ns = {}\nglobals()['ns'] = 'sys.__dict__'\n"},
                f"import tests._one\nmock.patch.dict(tests._one.ns, modules={new}).start()\n{string}", False),
            'patch.dict of a dict off a module through another name': (
                {'_one.py': 'd = {}\nns = d\n'},
                "import tests._one\nd = {'modules': 'x'}\nmock.patch.dict(tests._one.ns, d).start()", True),
            'patch.dict of a dict off a module by values it cannot read': (
                {'_one.py': 'ns = {}\n'},
                "import tests._one\nd = {'modules': 'x'}\nmock.patch.dict(tests._one.ns, d).start()", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_an_entry_of_sys_modules_for_any_module_refuses_every_probe(self) -> None:
        """An entry of ``sys.modules`` the module sets refuses every probe, whichever module it is for, since the
        probed module may import it: one of the probed module, a package above or a module under it, a dependency,
        as ``docutils`` of ``sphinx`` or ``os`` of anything, a sibling, as ``a.c`` beside ``a.b``, the import
        machinery, a key not spelt, and any other, at module level or in a ``def``; reading one sets none (#547)."""
        probe = 'import sys\nfrom importlib.util import find_spec\nN = {name!r}\n'
        cases = {
            'the probed module': ('furo', "sys.modules['furo'] = object()", False),
            'a package above it': ('furo.x', "sys.modules['furo'] = object()", False),
            'a module under it': ('furo', "sys.modules['furo.x'] = object()", False),
            'a dependency of it': ('sphinx', "sys.modules['docutils'] = None", False),
            'os': ('furo', "sys.modules['os'] = None", False),
            'a sibling': ('furo.b', "sys.modules['furo.c'] = None", False),
            'importlib.util': ('furo', "sys.modules['importlib.util'] = object()", False),
            '_frozen_importlib': ('furo', "sys.modules['_frozen_importlib'] = object()", False),
            'a key not spelt': ('furo', 'sys.modules[input()] = object()', False),
            'another module': ('furo', "sys.modules['other'] = object()", False),
            'another module by setdefault in a def': (
                'furo', "def f():\n    sys.modules.setdefault('other', object())", False),
            'a read': ('furo', "print(sys.modules.get('other'))", True),
        }
        for label, (name, body, reads) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe.format(name=name) + body, 'find_spec(N) is not None'),
                                 (frozenset({name}) if reads else frozenset(),) * 2)

    def test_patch_dict_of_a_name_bound_only_to_a_new_dict_sets_no_entry(self) -> None:
        """``patch.dict`` of a name every binding of which is a dict display, a comprehension or a call of the
        builtin ``dict`` sets no entry of ``sys.modules`` and patches no name of the module, whatever keys it sets;
        one bound otherwise too, a parameter, one patched on the module, and one when ``dict`` is rebound may be
        ``sys.modules`` still (#547)."""
        probe = 'import sys\nfrom unittest import mock\nfrom importlib.util import find_spec\nN = \'furo\'\nkw = {}\n'
        cases = {
            'a display': ("d = {}\nmock.patch.dict(d, {'importlib.util': None}).start()", True),
            'a display by keys it cannot read': ('d = {}\nmock.patch.dict(d, kw).start()', True),
            'a call of dict by keys it cannot read': ('d = dict()\nmock.patch.dict(d, kw).start()', True),
            'a comprehension in a def': (
                'def f():\n    d = {k: k for k in kw}\n    mock.patch.dict(d, kw).start()', True),
            'bound otherwise too': ('d = {}\nd = sys.modules\nmock.patch.dict(d, kw).start()', False),
            'a parameter': ("def g(d):\n    mock.patch.dict(d, {'furo': None}).start()", False),
            'patched on the module': (
                "d = {}\nmock.patch.object(sys.modules[__name__], 'd', sys.modules).start()\n"
                'mock.patch.dict(d, kw).start()', False),
            'dict rebound': ('dict = lambda: sys.modules\nd = dict()\nmock.patch.dict(d, kw).start()', False),
        }
        for label, (body, reads) in cases.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'),
                                 (frozenset({'furo'}) if reads else frozenset(),) * 2)

    def test_a_store_of_the_frozen_import_machinery_refuses_a_probe(self) -> None:
        """A store, ``del`` or patch of an attribute of the import machinery, as of the ``_gcd_import`` of
        ``_frozen_importlib``, which is ``importlib._bootstrap``, an ``import_module`` probe calls, or of
        ``_frozen_importlib_external``, ``_imp`` or :mod:`zipimport`, ``patch.dict`` of its namespace named by a string
        too, refuses a probe as one of ``importlib`` does (#547), reached by an import, or by a call of ``__import__``,
        ``import_module``, ``resolve_name`` or ``locate`` by any name, or of one read off the namespace of
        :mod:`builtins`, as ``print.__self__.__dict__['__import__']``, given its name or a string this scan cannot
        spell, off the call, an attribute of it or a name bound once to it; a read of one reads (#550)."""
        probe = 'import importlib\nfrom unittest import mock\nN = \'furo\'\n'
        gates = ('importlib.import_module(N)', "importlib.import_module('furo')")
        cases = {
            'a store': 'import _frozen_importlib\n_frozen_importlib._gcd_import = len',
            'a store off importlib._bootstrap': 'importlib._bootstrap._gcd_import = len',
            'a patch.object': 'import _frozen_importlib\nmock.patch.object(_frozen_importlib, \'_gcd_import\', len)',
            'a string patch': "mock.patch('_frozen_importlib_external.PathFinder', None)",
            "a dict patch of _imp's namespace a string names": "mock.patch.dict('_imp.__dict__', find_frozen=None)",
            "a dict patch of importlib._bootstrap's namespace a string names": (
                "mock.patch.dict('importlib._bootstrap.__dict__', _gcd_import=len)"),
            'a store on _imp': 'import _imp\n_imp.find_frozen = None',
            'a store on zipimport': 'import zipimport\nzipimport.zipimporter = None',
            'off __import__': "__import__('_imp').find_frozen = None",
            'off import_module': "importlib.import_module('_imp').find_frozen = None",
            'off importlib.__import__': "importlib.__import__('_imp').find_frozen = None",
            'off a name bound to a call': "x = __import__('_imp')\nx.find_frozen = None",
            'off getattr of a call': "getattr(__import__('importlib'), '_bootstrap')._gcd_import = len",
            'off an attribute of a call': "__import__('importlib')._bootstrap._gcd_import = len",
            'off __import__ of _frozen_importlib': "__import__('_frozen_importlib')._gcd_import = len",
            'off import_module of a submodule': "importlib.import_module('importlib._bootstrap')._gcd_import = len",
            'off __import__ of _frozen_importlib_external': (
                "__import__('_frozen_importlib_external').PathFinder = None"),
            'off import_module of zipimport': "importlib.import_module('zipimport').zipimporter = None",
            'a patch.object of a call': "mock.patch.object(__import__('_imp'), 'find_frozen', None).start()",
            'a patch.multiple of a call': "mock.patch.multiple(__import__('_imp'), find_frozen=None).start()",
            'a del off a call': "del __import__('_imp').find_frozen",
            'a setattr of a call': "setattr(__import__('_imp'), 'find_frozen', None)",
            'a delattr of a call': "delattr(__import__('_imp'), 'find_frozen')",
            'a setattr of a name bound to a call': "x = __import__('_imp')\nsetattr(x, 'find_frozen', None)",
            'an alias of import_module': "from importlib import import_module as im\nim('_imp').find_frozen = None",
            'resolve_name': "import pkgutil\npkgutil.resolve_name('_imp').find_frozen = None",
            'locate': "import pydoc\npydoc.locate('_imp').find_frozen = None",
            'a name this scan cannot spell': "__import__(chr(95) + 'imp').find_frozen = None",
            'off the namespace of builtins': "print.__self__.__dict__['__import__']('_imp').find_frozen = None",
            'off the namespace of builtins given a name this scan cannot spell': (
                "k = chr(95) + 'imp'\nprint.__self__.__dict__['__import__'](k).find_frozen = None"),
            'an alias given a name this scan cannot spell': (
                "from importlib import import_module as im\nk = chr(95) + 'imp'\nim(k).find_frozen = None"),
            'off a name bound to a call of an alias': (
                "from importlib import import_module as im\nx = im('_imp')\nx.find_frozen = None"),
            'off a name bound to resolve_name': (
                "import pkgutil\nx = pkgutil.resolve_name('_imp')\nx.find_frozen = None"),
            'off an attribute of a call of an alias': (
                "from importlib import import_module as im\nim('importlib')._bootstrap._gcd_import = len"),
        }
        reads = ('import _frozen_importlib\nprint(_frozen_importlib._gcd_import)',
                 "x = importlib.import_module(name='os').getcwd()",
                 "x = __import__('_imp').extension_suffixes()", "x = __import__('_imp')\ny = x.extension_suffixes()",
                 'from _imp import find_frozen', "importlib.import_module('json').x = 1", "x = __import__('os').sep")
        for gate in gates:
            for label, body in cases.items():
                with self.subTest(case=label, gate=gate):
                    self.assertEqual(readings(self, probe + body, gate), (frozenset(),) * 2)
            for body in reads:
                with self.subTest(read=body, gate=gate):
                    self.assertEqual(readings(self, probe + body, gate), (frozenset({'furo'}),) * 2)

    def test_another_repository_module_run_here_that_spells_the_module_sets_on_it(self) -> None:
        """What a module of this repository that this one runs, by an import, through one it imports, by a string, built
        in place too, given ``importlib.import_module``, ``__import__``, each name of its ``fromlist`` too, at level
        ``0`` too, ``runpy.run_module`` or a target of ``patch``, ``patch.multiple`` or ``patch.dict``, stores or
        patches on the module by a name its text spells, a probe it calls included, as ``import tests.test_read as t``
        and ``from tests import test_read`` bind it, is read as set, by ``setattr``, through its namespace,
        ``getattr(sys, 'modules')``, ``vars(sys)``'s or ``sys.__dict__``'s ``'modules'``, of a copy of it by ``dict()``,
        ``builtins.dict()`` or ``copy()`` too, ``builtins.vars(sys)``'s, got by ``get``, ``__getitem__`` or
        ``setdefault``, by a name bound to one of them or off a name bound to the namespace or to a copy of it too, or
        keyed by a name bound to ``'modules'``, by a name too, a parameter's default among them,
        ``sys.modules.__getitem__``, by a name bound to it, to its ``get`` or to its ``setdefault`` too, or
        ``operator.getitem``, or by ``patch.multiple`` given a string naming it or a target it cannot spell too, at
        import or in a function alike, so ``o.pat().start()``, ``new_callable=o.f`` and a string target importing such a
        module rebind it; one it cannot spell sets any name, as does a relative import, ``__import__`` given a level,
        ``*`` or a ``fromlist`` it cannot read or holding ``'*'``, or an import by a name it cannot spell, through any
        module spelling it, and a call of what an import binds given the module or its name. One setting another name,
        one the module does not run, one not spelling it, ``patch.multiple`` of a string naming another, another entry
        through ``vars(sys)`` or a name bound to ``sys.modules.get``, an item of another namespace or of a dict display,
        an item ``'modules'`` of a name bound to a dict, of a copy of a dict display, of ``dict()`` of one or of
        ``builtins.vars()`` given no argument, a name bound to ``get`` of another mapping or of a dict display, another
        item through a name bound to ``get`` of another namespace or keyed by a name bound to its key, a default bound
        to another mapping, ``operator.getitem`` of another mapping, ``__import__`` of another module or given a
        ``fromlist`` of ``None`` or naming another, at level ``0`` too, and ``runpy.run_module`` of another module given
        ``alter_sys``, by a name too, set none, as JarryShaw/PyPCAPKit@0974204 reads them (#547)."""
        gated = GATED.format(header='import sys\nfrom unittest import mock\nfrom importlib.util import find_spec\n'
                                    "N = 'furo'\n{body}", condition='find_spec(N) is not None')
        stores = {'third.py': "import tests.test_read as t\nt.N = 'yaml'\n"}
        pat = {'o.py': "from unittest import mock\n\n\ndef pat():\n"
                       "    return mock.patch('tests.test_read.N', 'yaml')\n"}
        entry = {'o.py': "import sys\n\n\ndef f():\n    sys.modules['tests.test_read'].N = 'yaml'\n"}
        cases = {
            'a store at import': (stores, 'import tests.third', 'yaml', False),
            'a store of the probe it calls': (
                {'third.py': "import tests.test_read as t\nt.find_spec = lambda name: None\n"}, 'import tests.third',
                'furo', False),
            'a from-import of it': (
                {'third.py': "from tests import test_read\ntest_read.N = 'yaml'\n"}, 'import tests.third', 'yaml',
                False),
            'a store by a module spelling it in compatibility characters': (
                {'third.py': "import tests.\uff54\uff45\uff53\uff54_read as t\nt.N = 'yaml'\n"}, 'import tests.third',
                'yaml', False),
            'a patch at import': (
                {'third.py': "from unittest import mock\nmock.patch('tests.test_read.N', 'yaml').start()\n"},
                'import tests.third', 'yaml', False),
            'through a module it imports': ({**stores, 'a.py': 'import tests.third\n'}, 'import tests.a', 'yaml',
                                            False),
            'a module on the way importing relatively by import_module': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "import importlib\nimportlib.import_module('.o', 'tests')\n"}, 'import tests.third',
                'yaml', False),
            'a module on the way importing by __import__ given an empty name and a level': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "__import__('', globals(), None, ['o'], 1)\n"}, 'import tests.third', 'yaml', False),
            'a module on the way importing by import_module given its name by **': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "import importlib\nimportlib.import_module(**{'name': 'tests.o'})\n"},
                'import tests.third', 'yaml', False),
            'a module on the way importing by import_module given name=': (
                {'h.py': '', 'x.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "import importlib\nimportlib.import_module(name='tests.h')\n"}, 'import tests.third',
                'furo', True),
            'a module on the way locating given path=': (
                {'h.py': '', 'x.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "import pydoc\npydoc.locate(path='tests.h')\n"}, 'import tests.third', 'furo', True),
            'a module on the way running another module by a name given alter_sys or **': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n',
                 'third.py': "from runpy import run_module\nrun_module('tests.lib', None, None, True)\n"
                             "run_module('tests.lib', **{})\n"}, 'import tests.third', 'furo', True),
            'a patcher a call returns': (pat, 'from tests import o\no.pat().start()', 'yaml', False),
            'new_callable': (entry, "from tests import o\nmock.patch('os.sep', new_callable=o.f).start()", 'yaml',
                             False),
            'import_module of a string': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import importlib\nimportlib.import_module('tests.o')", 'yaml', False),
            'a string target importing it': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "mock.patch('tests.o.X', 1, create=True).start()", 'yaml', False),
            'a joined string target importing it': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "mock.patch('.'.join(['tests', 'o', 'X']), 1, create=True).start()", 'yaml', False),
            'patch.multiple of a joined target importing it': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "mock.patch.multiple(target='.'.join(['tests', 'o']), X=1, create=True).start()", 'yaml', False),
            'patch.dict of a joined target importing it': (
                {'o.py': "import sys\nD = {}\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "mock.patch.dict(in_dict='.'.join(['tests', 'o', 'D']), k=1).start()", 'yaml', False),
            'a target it cannot spell': (
                {'o.py': "import os\nfrom unittest import mock\n\n\ndef f():\n    mock.patch(os.environ['X'], 1)\n"
                         "    return 'tests.test_read'\n"}, 'from tests import o', 'furo', False),
            'a relative import': ({**stores, '__init__.py': ''}, 'from . import third', 'yaml', False),
            'an import by a name it cannot spell': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import importlib\nimportlib.import_module('tests.' + chr(111))", 'yaml', False),
            'an import by a joined name': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import importlib\nimportlib.import_module('.'.join(['tests', 'o']))", 'yaml', False),
            'an import by a joined relative name': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", '__init__.py': ''},
                "import importlib\nimportlib.import_module('.'.join(['', 'o']), 'tests')", 'yaml', False),
            'a run_module of a joined name': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import runpy\nrunpy.run_module(mod_name='.'.join(['tests', 'o']))", 'yaml', False),
            'a run_module of a name it cannot spell': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import runpy\nrunpy.run_module('tests.' + chr(111))", 'yaml', False),
            'an import by a name bound once to another module': (
                stores, "import importlib\nM = 'os'\nimportlib.import_module(M)", 'furo', True),
            'an import given ** of a name it cannot spell': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import importlib\nimportlib.import_module(**{'name': 'tests.' + chr(111)})", 'yaml', False),
            'an import by a name an import binds, of a name it cannot spell': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "from importlib import import_module\nimport_module('tests.' + chr(111))", 'yaml', False),
            'an import given name= joined': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import importlib\nimportlib.import_module(name='.'.join(['tests', 'o']))", 'yaml', False),
            '__import__ of its package with a fromlist naming it': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', fromlist=['o'])", 'yaml', False),
            '__import__ with a fromlist naming a module of a subpackage': (
                {'sub/o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', fromlist=['sub.o'])", 'yaml', False),
            'a module on the way importing by __import__ given a fromlist naming a module of a subpackage': (
                {'sub/o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n",
                 'third.py': "__import__('tests', fromlist=['sub.o'])\n"}, 'import tests.third', 'yaml', False),
            '__import__ with a fromlist by position': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', None, None, ('o',))", 'yaml', False),
            '__import__ with a fromlist at level 0': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', None, None, ['o'], 0)", 'yaml', False),
            '__import__ with a level': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('o', {'__package__': 'tests'}, None, [], 1)", 'yaml', False),
            '__import__ with a level by keyword': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('', {'__package__': 'tests'}, fromlist=['o'], level=1)", 'yaml', False),
            '__import__ with a fromlist it cannot spell': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "import os\n__import__('tests', fromlist=[os.environ.get('M', 'o')])", 'yaml', False),
            '__import__ with a fromlist by a name': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "F = ['o']\n__import__('tests', fromlist=F)", 'yaml', False),
            '__import__ given its fromlist by *': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', *[None, None, ['o']])", 'yaml', False),
            '__import__ with a star fromlist': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', fromlist=['*'])", 'furo', False),
            'a patch by a name an import binds, of a joined target': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "from unittest.mock import patch\npatch('.'.join(['tests', 'o', 'X']), 1, create=True).start()",
                'yaml', False),
            'patch.multiple of a joined target parted by a colon': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\nclass X:\n    Y = 1\n"},
                "mock.patch.multiple('.'.join(['tests', 'o']) + ':X', Y=2).start()", 'yaml', False),
            'patch.multiple of a string naming it': (
                {'third.py': "from unittest import mock\nmock.patch.multiple('tests.test_read', N='yaml').start()\n"},
                'import tests.third', 'yaml', False),
            'patch.multiple of a target it cannot spell': (
                {'third.py': "from unittest import mock\nT = 'tests.test_read'\n"
                             "mock.patch.multiple(T, N='yaml').start()\n"}, 'import tests.third', 'yaml', False),
            'a setattr': ({'third.py': "import tests.test_read as t\nsetattr(t, 'N', 'yaml')\n"}, 'import tests.third',
                          'yaml', False),
            'a store through getattr of sys.modules': (
                {'third.py': "import sys\ngetattr(sys, 'modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through vars of sys, its modules': (
                {'third.py': "import sys\nvars(sys)['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through the __dict__ of sys, its modules': (
                {'third.py': "import sys\nsys.__dict__['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to vars of sys, its modules': (
                {'third.py': "import sys\nm = vars(sys)['modules']\nm['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'patch.object of vars of sys, its modules': (
                {'third.py': "import sys\nfrom unittest import mock\n"
                             "mock.patch.object(vars(sys)['modules']['tests.test_read'], 'N', 'yaml').start()\n"},
                'import tests.third', 'yaml', False),
            'a store through sys.modules.__getitem__': (
                {'third.py': "import sys\nsys.modules.__getitem__('tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through get of the __dict__ of sys, its modules': (
                {'third.py': "import sys\nsys.__dict__.get('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to the __dict__ of sys, its modules': (
                {'third.py': "import sys\nd = sys.__dict__\nd['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to sys.modules.__getitem__': (
                {'third.py': "import sys\ng = sys.modules.__getitem__\ng('tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to the modules of a name bound to the __dict__ of sys': (
                {'third.py': "import sys\nd = sys.__dict__\nm = d['modules']\nm['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to __getitem__ of a name bound to sys.modules': (
                {'third.py': "import sys\nm = sys.modules\ng = m.__getitem__\ng('tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through dict of vars of sys, its modules': (
                {'third.py': "import sys\ndict(vars(sys))['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a copy of the __dict__ of sys, its modules': (
                {'third.py': "import sys\nsys.__dict__.copy()['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to a copy of vars of sys, its modules': (
                {'third.py': "import sys\nd = vars(sys).copy()\nd['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through builtins.vars of sys, its modules': (
                {'third.py': "import builtins\nimport sys\n"
                             "builtins.vars(sys)['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to get of the __dict__ of sys': (
                {'third.py': "import sys\ng = sys.__dict__.get\ng('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through vars of sys by a name bound to modules': (
                {'third.py': "import sys\nk = 'modules'\nvars(sys)[k]['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a default bound to sys.modules': (
                {'third.py': "import sys\n\n\ndef f(n, m=sys.modules):\n    m['tests.test_read'].N = n\n\n\n"
                             "f('yaml')\n"},
                'import tests.third', 'yaml', False),
            'a store through a keyword-only default bound to sys.modules.__getitem__': (
                {'third.py': "import sys\n\n\ndef f(*, g=sys.modules.__getitem__):\n"
                             "    g('tests.test_read').N = 'yaml'\n\n\nf()\n"},
                'import tests.third', 'yaml', False),
            'a store through operator.getitem of sys.modules': (
                {'third.py': "import operator\nimport sys\n"
                             "operator.getitem(sys.modules, 'tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through __getitem__ of vars of sys, its modules': (
                {'third.py': "import sys\nvars(sys).__getitem__('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through setdefault of the __dict__ of sys, its modules': (
                {'third.py': "import sys\nsys.__dict__.setdefault('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to sys.modules.get': (
                {'third.py': "import sys\ng = sys.modules.get\ng('tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to sys.modules.setdefault': (
                {'third.py': "import sys\ng = sys.modules.setdefault\ng('tests.test_read').N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to __getitem__ of vars of sys': (
                {'third.py': "import sys\ng = vars(sys).__getitem__\ng('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a name bound to setdefault of the __dict__ of sys': (
                {'third.py': "import sys\ng = sys.__dict__.setdefault\ng('modules')['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through builtins.dict of vars of sys, its modules': (
                {'third.py': "import builtins\nimport sys\n"
                             "builtins.dict(vars(sys))['modules']['tests.test_read'].N = 'yaml'\n"},
                'import tests.third', 'yaml', False),
            'a store through a positional-only default bound to sys.modules': (
                {'third.py': "import sys\n\n\ndef f(m=sys.modules, /):\n    m['tests.test_read'].N = 'yaml'\n\n\n"
                             "f()\n"},
                'import tests.third', 'yaml', False),
            "a store through a lambda's default bound to sys.modules": (
                {'third.py': "import sys\n(lambda m=sys.modules: setattr(m['tests.test_read'], 'N', 'yaml'))()\n"},
                'import tests.third', 'yaml', False),
            "a store through an async def's default bound to sys.modules": (
                {'third.py': "import asyncio\nimport sys\n\n\nasync def f(m=sys.modules):\n"
                             "    m['tests.test_read'].N = 'yaml'\n\n\nasyncio.run(f())\n"},
                'import tests.third', 'yaml', False),
            'its namespace': ({'third.py': "import tests.test_read as t\nvars(t)['N'] = 'yaml'\n"},
                              'import tests.third', 'yaml', False),
            'handed the module': ({'o.py': "def mark(m):\n    m.N = 'yaml'\n"},
                                  'from tests import o\no.mark(sys.modules[__name__])', 'yaml', False),
            'handed its name': ({'o.py': "import sys\n\n\ndef mark(m):\n    sys.modules[m].N = 'yaml'\n"},
                                'from tests import o\no.mark(__name__)', 'yaml', False),
            'another name': ({'third.py': "import tests.test_read as t\nt.M = 'yaml'\n"}, 'import tests.third',
                             'furo', True),
            'not run here': (stores, '', 'furo', True),
            'not spelling it': ({'third.py': "import os\nos.N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'patch.multiple of a string naming another': (
                {'third.py': "import tests.test_read\nfrom unittest import mock\n"
                             "mock.patch.multiple('os', N='yaml', create=True).start()\n"},
                'import tests.third', 'furo', True),
            'another entry through vars of sys': (
                {'third.py': "import sys\nimport tests.test_read\nvars(sys)['modules']['os'].N = 'yaml'\n"},
                'import tests.third', 'furo', True),
            'an item of another namespace': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "ns = types.SimpleNamespace(D={'tests.test_read': types.SimpleNamespace()})\n"
                             "vars(ns)['D']['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'an item modules of a dict display': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "{'modules': {'tests.test_read': types.SimpleNamespace()}}['modules']['tests.test_read']"
                             ".N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'an item modules of a name bound to a dict': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "d = {'modules': {'tests.test_read': types.SimpleNamespace()}}\n"
                             "d['modules']['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'a name bound to get of another mapping': (
                {'third.py': "import types\nimport tests.test_read\nD = {'tests.test_read': types.SimpleNamespace()}\n"
                             "g = D.get\ng('tests.test_read').N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'another entry through a name bound to sys.modules.get': (
                {'third.py': "import sys\nimport tests.test_read\ng = sys.modules.get\ng('os').N = 'yaml'\n"},
                'import tests.third', 'furo', True),
            'an item modules of a copy of a dict display': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "{'modules': {'tests.test_read': types.SimpleNamespace()}}.copy()['modules']"
                             "['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'an item modules of dict of a dict display': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "dict({'modules': {'tests.test_read': types.SimpleNamespace()}})['modules']"
                             "['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'an item modules of builtins.vars given no argument': (
                {'third.py': "import builtins\nimport types\nimport tests.test_read\n"
                             "modules = {'tests.test_read': types.SimpleNamespace()}\n"
                             "builtins.vars()['modules']['tests.test_read'].N = 'yaml'\n"}, 'import tests.third',
                'furo', True),
            'a name bound to get of a dict display': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "g = {'modules': {'tests.test_read': types.SimpleNamespace()}}.get\n"
                             "g('modules')['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo', True),
            'another item through a name bound to get of another namespace': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "ns = types.SimpleNamespace(D={'tests.test_read': types.SimpleNamespace()})\n"
                             "g = vars(ns).get\ng('D')['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo',
                True),
            'an item of another namespace by a name bound to its key': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "ns = types.SimpleNamespace(D={'tests.test_read': types.SimpleNamespace()})\n"
                             "k = 'D'\nvars(ns)[k]['tests.test_read'].N = 'yaml'\n"}, 'import tests.third', 'furo',
                True),
            'a default bound to another mapping': (
                {'third.py': "import types\nimport tests.test_read\n"
                             "D = {'tests.test_read': types.SimpleNamespace()}\n\n\n"
                             "def f(n, m=D):\n    m['tests.test_read'].N = n\n\n\nf('yaml')\n"}, 'import tests.third',
                'furo', True),
            'operator.getitem of another mapping': (
                {'third.py': "import operator\nimport types\nimport tests.test_read\n"
                             "D = {'tests.test_read': types.SimpleNamespace()}\n"
                             "operator.getitem(D, 'tests.test_read').N = 'yaml'\n"}, 'import tests.third', 'furo',
                True),
            '__import__ with a fromlist naming another': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "__import__('tests', fromlist=['lib'])", 'furo', True),
            '__import__ with a fromlist tuple naming another': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "__import__('tests', fromlist=('lib',))", 'furo', True),
            '__import__ with a fromlist of None': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n"},
                "__import__('tests', fromlist=None)", 'furo', True),
            '__import__ at level 0 with a fromlist naming another': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "__import__('tests', None, None, ['lib'], 0)", 'furo', True),
            '__import__ of another module': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "__import__('tests.lib')", 'furo', True),
            'a run_module of another module given alter_sys': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "import runpy\nrunpy.run_module('tests.lib', None, None, True)", 'furo', True),
            'a run_module by a name of another module given alter_sys': (
                {'o.py': "import sys\nsys.modules['tests.test_read'].N = 'yaml'\n", 'lib.py': 'X = 1\n'},
                "from runpy import run_module\nrun_module('tests.lib', None, None, True)", 'furo', True),
        }
        for label, (files, body, held, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})
                self.assertEqual(imported(self, root), held)

    def test_patch_dict_and_a_set_attribute_are_read_on_the_module_alone(self) -> None:
        """Read on the module alone, as :func:`_patched` reads it: ``patch.dict`` of ``globals()`` patches the keys it
        sets, each keyword but its options and each string key of a dict display; any other key, any ``values`` it
        cannot read, a ``clear`` that may be true, and the namespace of what it cannot tell from the module, a
        ``__dict__`` or ``vars``, patch any name. An attribute off what an attribute, ``setattr``, ``__dict__`` or
        ``vars`` is set on patches any name (#319)."""
        head = 'import os\nimport sys\nfrom unittest import mock\nclass C:\n    m = sys.modules[__name__]\n'
        cases = {
            "mock.patch.dict(globals(), N=1, clear=False)": {'N'},
            "mock.patch.dict(globals(), N=1, clear=True)": {'*', 'N'},
            "mock.patch.dict(globals(), {'N': 1, 'M': 2})": {'M', 'N'},
            "mock.patch.dict(globals(), values={'N': 1})": {'N'},
            "mock.patch.dict(globals(), {1: 2})": {'*'},
            "mock.patch.dict(globals(), d)": {'*'},
            "mock.patch.dict(globals(), {}, True)": {'*'},
            "mock.patch.dict(globals(), **o)": {'*'},
            "mock.patch.dict(globals(), {'N': 1, **o})": {'*', 'N'},
            "mock.patch.dict(C.m.__dict__, N=1)": {'*'},
            "mock.patch.dict(vars(C.m), N=1)": {'*'},
            "mock.patch.dict(os.__dict__, N=1)": set(),
            "mock.patch.dict(vars(os), N=1)": set(),
            "setattr(os, 'm', C.m)\nmock.patch.object(os.m, 'N', 1)": {'*'},
            "put = setattr\nput(os, 'm', C.m)\nmock.patch.object(os.m, 'N', 1)": {'*'},
            "os.__dict__['m'] = C.m\nmock.patch.object(os.m, 'N', 1)": {'*'},
            "vars(os)['m'] = C.m\nmock.patch.object(os.m, 'N', 1)": {'*'},
            "mock.patch.object(os.path, 'N', 1)": set(),
        }
        for body, patched in cases.items():
            with self.subTest(body=body):
                self.assertEqual(_dependency_gates._patched(ast.parse(head + body), 'test_read'), frozenset(patched))

    def test_what_a_store_a_patch_or_another_namespace_may_reach_is_refused(self) -> None:
        """A store sets an attribute of the name it sets on any object, however that object is reached: through an
        alias, a parameter, a container, an entry, a call, ``setattr`` or ``object.__setattr__``, a ``__dict__``, one
        perhaps got by a name built through ``__getattribute__`` or ``attrgetter``, or a patch given ``new``,
        ``new_callable`` or the keys of ``patch.dict`` given a string; so a ``patch.object`` owner off an attribute of
        that name may be the module, and an entry of ``sys.modules`` set to it may be what a string ``patch`` or
        ``patch.dict`` names. A ``patch.dict`` string read but as a constant or one so built, a helper's name shadowed
        in a scope within or one it declares ``global``, ``gc``, and a private patcher of :mod:`unittest.mock`, reached
        through ``import_module``, ``sys.modules`` or ``getattr``, patch any name. A plain value stored, an attribute
        set on ``self``, a name a helper's ``case {**rest}`` binds, which is its own, and a ``def`` of a module of this
        repository whose name holds ``patch``, or a name of it got by ``getattr``, patch none (#319)."""
        probe = ('import importlib\nimport os\nimport sys\nimport types\nimport unittest.mock\n'
                 "from unittest import mock\nfrom importlib.util import find_spec\nN = 'furo'\n")
        module = 'sys.modules[__name__]'
        owner = "mock.patch.object(os.path.m, 'N', 1)"
        helper = f"L = [{module}]\n\n\ndef me():\n"
        refused = {
            'a store through a loop target': f"for o in (os.path,):\n    o.m = {module}\n{owner}",
            'a store through a list item': f"L = [os.path]\nL[0].m = {module}\n{owner}",
            'a store through a walrus': f"(o := os.path).m = {module}\n{owner}",
            'a store through a default': f"def t(o=os.path):\n    o.m = {module}\n\n\nt()\n{owner}",
            'a store through a method parameter': (f"class K:\n    def put(self, o):\n        o.m = {module}\n\n\n"
                                                   f"K().put(os.path)\n{owner}"),
            'a store through a with target': ("import contextlib\n\n\nwith contextlib.nullcontext(os.path) as o:\n"
                                              f"    o.m = {module}\n{owner}"),
            'a store through a dict item': f"D = {{'k': os.path}}\nD['k'].m = {module}\n{owner}",
            'a store on an entry': f"sys.modules['os'].path.m = {module}\n{owner}",
            'a store on what import_module returns': f"importlib.import_module('os').path.m = {module}\n{owner}",
            'a store on what a helper returns': f"def me():\n    return os.path\n\n\nX = me()\nX.m = {module}\n{owner}",
            'a store by patch.object': f"mock.patch.object(os.path, 'm', {module}, create=True).start()\n{owner}",
            'a store by patch.object, entered': (f"with mock.patch.object(os.path, 'm', {module}, create=True):\n"
                                                 f"    {owner}"),
            'a store by patch.object given new_callable': (
                f"mock.patch.object(os.path, 'm', new_callable=lambda: {module}, create=True).start()\n{owner}"),
            'a store by patch': f"mock.patch('os.path.m', {module}, create=True).start()\n{owner}",
            'a store by patch.multiple': f"mock.patch.multiple(os.path, m={module}, create=True).start()\n{owner}",
            'a store by patch.dict given a string': f"mock.patch.dict('os.path.__dict__', m={module}).start()\n{owner}",
            'a store by a helper patching the name it is given': (
                "def put(name, value):\n    mock.patch.object(os.path, name, value, create=True).start()\n\n\n"
                f"put('m', {module})\n{owner}"),
            'a store by setattr given a parameter': (f"def put(n):\n    setattr(os.path, n, {module})\n\n\n"
                                                     f"put('m')\n{owner}"),
            'a store by object.__setattr__': f"object.__setattr__(os.path, 'm', {module})\n{owner}",
            "a store into getattr's __dict__": f"getattr(os.path, '__dict__')['m'] = {module}\n{owner}",
            "a store into a __dict__ __getattribute__ gets by a name built": (
                f"object.__getattribute__(os.path, '__di' + 'ct__')['m'] = {module}\n{owner}"),
            "a store into a __dict__ attrgetter gets by a name built": (
                f"import operator\n\noperator.attrgetter('__di' + 'ct__')(os.path)['m'] = {module}\n{owner}"),
            'an import rebound by a store': f"M = {module}\nM.os = M\nmock.patch.object(os, 'N', 1)",
            'an entry set, then patched by a string': f"sys.modules['fake'] = {module}\nmock.patch('fake.N', 1)",
            'an entry set, then its namespace given patch.dict': (f"sys.modules['fake'] = {module}\n"
                                                                  "mock.patch.dict('fake.__dict__', N=1)"),
            'patch.dict given a string replaced': (
                "mock.patch.dict('tests.XX.__dict__'.replace('XX', 'test_read'), N=1)"),
            'patch.dict given a string lowered': "mock.patch.dict('TESTS.TEST_READ.__DICT__'.lower(), N=1)",
            'patch.dict given a string decoded': "mock.patch.dict(b'tests.test_read.__dict__'.decode(), N=1)",
            'patch.dict given a string sliced': "mock.patch.dict('tests.test_read.__dict__xx'[:-2], N=1)",
            'patch.dict given a string picked': "mock.patch.dict('' or 'tests.test_read.__dict__', N=1)",
            'patch.dict given an item': "mock.patch.dict(('tests.test_read.__dict__',)[0], N=1)",
            'patch.dict given what a helper returns': ("def t():\n    return 'tests.test_read.__dict__'\n\n\n"
                                                       "mock.patch.dict(t(), N=1)"),
            'patch.dict given a class attribute': ("class C:\n    d = 'tests.test_read.__dict__'\n\n\n"
                                                   "mock.patch.dict(C.d, N=1)"),
            'patch.dict given a parameter': "def t(d):\n    mock.patch.dict(d, N=1)\n\n\nt('tests.test_read.__dict__')",
            'patch.dict given its globals, **': "mock.patch.dict(globals(), **{'N': 1})",
            "a helper's name shadowed in a comprehension": f"{helper}    _ = [L for L in (1,)]\n    return L[0]",
            "a helper's name shadowed in a def within": (f"{helper}    def inner():\n        L = 1\n"
                                                         "        return L\n\n    return L[0]"),
            "a helper's name shadowed in a lambda within": f"{helper}    f = lambda L=1: L\n    return L[0]",
            "a helper's name shadowed in a class within": f"{helper}    class K:\n        L = 1\n\n    return L[0]",
            "a helper's name declared global within": (f"{helper}    def inner():\n        global L\n        L = 2\n\n"
                                                       "    return L[0]"),
            "a helper's global it binds": 'G = 1\n\n\ndef me():\n    global G\n    G = mock\n    return G',
            'a helper reading gc': ("import gc\n\n\ndef me():\n"
                                    "    return [m for m in gc.get_objects() if type(m) is types.ModuleType][0]"),
            'mock._patch_object off import_module': (f"mm = importlib.import_module('unittest.mock')\n"
                                                     f"mm._patch_object({module}, 'N', 1)"),
            'mock._patch_object off sys.modules': (f"mm = sys.modules['unittest.mock']\n"
                                                   f"mm._patch_object({module}, 'N', 1)"),
            "getattr's _patch_object off sys.modules": (f"mm = sys.modules['unittest.mock']\n"
                                                        f"getattr(mm, '_patch_object')({module}, 'N', 1)"),
            'patch off import_module': (f"mm = importlib.import_module('unittest.mock')\n"
                                        f"mm.patch.object({module}, 'N', 1)"),
            'a patcher held on self': ("class K:\n    def __init__(self):\n"
                                       "        self.patcher = mock._patch_object\n\n\n"
                                       f"K().patcher({module}, 'N', 1)"),
            "getattr's mock attribute by a parameter": (f"def get(n):\n    return getattr(mock, n)\n\n\n"
                                                        f"get('_patch_object')({module}, 'N', 1)"),
        }
        for label in [label for label in refused if label.startswith(("a helper's", 'a helper reading'))]:
            refused[label] += "\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'a plain value stored by patch.object': f"mock.patch.object(os.path, 'm', 1, create=True)\n{owner}",
            'another module stored': f"os.path.m = types\n{owner}",
            'an attribute set on self': ("class K:\n    def __init__(self):\n        self.tmp = 1\n\n\nK()\n"
                                         "mock.patch.object(os.path, 'N', 1)"),
            "what a helper's case {**rest} captures": (
                "def me(d):\n    match d:\n        case {**rest}:\n            return rest\n\n\nX = me({})\n"
                "mock.patch.object(X, 'N', 1)"),
            "a def of this repository's whose name holds patch": (
                'from tests import _dependency_gates\n_dependency_gates._patched'),
            "a def of this repository's whose name holds patch, imported": (
                'from tests._dependency_gates import _patched'),
            "a name of this repository's module got by a name it cannot spell": (
                'from tests import _dependency_gates\ngetattr(_dependency_gates, name)'),
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)

    def test_an_owner_another_module_of_this_repository_holds_is_read_where_it_is_bound(self) -> None:
        """A ``patch.object`` owner off a module of this repository is read in that module: an attribute it binds to
        the module, or sets so, by a store or a patch, holds every name, as does a private patcher it binds; the
        module itself, and another module it imports, patch none (#319)."""
        header = "from unittest import mock\nfrom importlib.util import find_spec\n{body}\nN = 'furo'"
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        holder = "import sys\nholder = sys.modules.get('tests.test_read')\n"
        cases = {
            'an attribute it binds to the module': (holder, "from tests import other\n"
                                                            "mock.patch.object(other.holder, 'N', 1)", False),
            'an attribute it binds, imported': (holder, "from tests.other import holder\n"
                                                        "mock.patch.object(holder, 'N', 1)", False),
            'an attribute it binds, off an import as': (holder, "import tests.other as o\n"
                                                                "mock.patch.object(o.holder, 'N', 1)", False),
            'an attribute of what it binds': (
                "import sys\nimport types\nbox = types.SimpleNamespace(holder=sys.modules['tests.test_read'])\n",
                "from tests import other\nmock.patch.object(other.box.holder, 'N', 1)", False),
            'an attribute it sets on another module': (
                "import os\nimport sys\nos.m = sys.modules['tests.test_read']\n",
                "from tests import other\nmock.patch.object(other.os.m, 'N', 1)", False),
            'an attribute it sets by a patch': (
                "import sys\nimport types\nfrom unittest import mock\nholder = types.SimpleNamespace()\n"
                "mock.patch.object(holder, 'x', sys.modules['tests.test_read'], create=True).start()\n",
                "from tests import other\nmock.patch.object(other.holder.x, 'N', 1)", False),
            'a private patcher it binds': ("from unittest import mock\n_patch_object = mock._patch_object\n",
                                           "import sys\nfrom tests import other\n"
                                           "other._patch_object(sys.modules[__name__], 'N', 1)", False),
            'the module itself': ('import os\nN = 1\n', "from tests import other\nmock.patch.object(other, 'N', 1)",
                                  True),
            'another module it imports': ('import os\nN = 1\n', "from tests import other\n"
                                                                "mock.patch.object(other.os.path, 'N', 1)", True),
        }
        for label, (other, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {'other.py': other, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_lookup_store_an_unspelt_member_an_unpacked_patch_or_a_changed_name_may_reach_the_module(self) -> None:
        """A store under a lookup name such as ``__getattr__`` sets every attribute, whatever it stores; a ``getattr``
        off :mod:`builtins`, :mod:`sys`, :mod:`importlib` or :mod:`unittest.mock` by a name it cannot spell gets the
        member that writes most; a patcher given ``*`` or ``**`` may be given ``new``; ``patch.dict`` given the
        string ``'sys.modules'`` sets its entries; and a helper reading a module-level name that is changed, by an
        item or attribute, a method, a call it is given to or as a default, returns what it was changed to. A
        constant given to a call, and a ``patch.dict`` string naming another mapping, change nothing (#319)."""
        probe = ('import builtins\nimport importlib\nimport operator\nimport os\nimport sys\nimport types\n'
                 "import unittest.mock\nfrom unittest import mock\nfrom importlib.util import find_spec\nN = 'furo'\n")
        module = 'sys.modules[__name__]'
        owner = "mock.patch.object(os.path.m, 'N', 1)"
        entry = "mock.patch('zz.N', 1)"
        helper = "\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"
        refused = {
            'a lambda stored under __getattr__': (f"os.path.__getattr__ = lambda n: {module}\n"
                                                  "mock.patch.object(os.path.zzz, 'N', 1)"),
            'a def stored under __getattr__': (f"def g(n):\n    return {module}\n\n\nos.path.__getattr__ = g\n"
                                               "mock.patch.object(os.path.zzz, 'N', 1)"),
            'a lambda set under __getattr__': (f"setattr(os.path, '__getattr__', lambda n: {module})\n"
                                               "mock.patch.object(os.path.zzz, 'N', 1)"),
            'a lambda patched under __getattr__': (
                f"mock.patch.object(os.path, '__getattr__', lambda n: {module}, create=True).start()\n"
                "mock.patch.object(os.path.zzz, 'N', 1)"),
            'setattr got off builtins by a name built': (
                f"getattr(builtins, 'set' + 'attr')(os.path, 'm', {module})\n{owner}"),
            'modules got off sys by a name built': f"getattr(sys, 'mod' + 'ules')['zz'] = {module}\n{entry}",
            'patch got off mock by a name built': f"getattr(mock, 'pat' + 'ch').object({module}, 'N', 1)",
            'patch got off unittest.mock by a name built': (
                f"getattr(unittest.mock, 'pat' + 'ch').object({module}, 'N', 1)"),
            'import_module got off importlib by a name built': (
                "X = getattr(importlib, 'import_' + 'module')('tests.test_read')\nmock.patch.object(X, 'N', 1)"),
            'a __dict__ methodcaller gets by a name built': (
                f"operator.methodcaller('__getattribute__', '__di' + 'ct__')(os.path)['m'] = {module}\n{owner}"),
            'patch.object given new through **': (
                f"mock.patch.object(os.path, 'm', create=True, **{{'new': {module}}})\n{owner}"),
            'patch given new through **': f"mock.patch('os.path.m', create=True, **{{'new': {module}}})\n{owner}",
            'patch.object given new through *': f"mock.patch.object(os.path, *['m', {module}], create=True)\n{owner}",
            'patch.multiple given its names through **': (
                f"mock.patch.multiple(os.path, create=True, **{{'m': {module}}})\n{owner}"),
            "a helper's patch.object given its name through **": (
                f"def put(n='x'):\n    mock.patch.object(os.path, n, {module}, create=True).start()\n\n\n"
                f"put(**{{'n': 'm'}})\n{owner}"),
            "patch.dict given 'sys.modules' and a dict": f"mock.patch.dict('sys.modules', {{'zz': {module}}})\n{entry}",
            "patch.dict given 'sys.modules' and a keyword": f"mock.patch.dict('sys.modules', zz={module})\n{entry}",
            "patch.dict given 'sys.modules' and **": f"mock.patch.dict('sys.modules', **{{'zz': {module}}})\n{entry}",
            'a helper reading an item stored': f"R = {{}}\nR['m'] = {module}\n\n\ndef me():\n    return R['m']{helper}",
            'a helper reading an item appended': f"L = []\nL.append({module})\n\n\ndef me():\n    return L[0]{helper}",
            'a helper reading an item updated': (f"R = {{}}\nR.update(m={module})\n\n\ndef me():\n"
                                                 f"    return R['m']{helper}"),
            'a helper reading an item set by default': (f"R = {{}}\nR.setdefault('m', {module})\n\n\ndef me():\n"
                                                        f"    return R['m']{helper}"),
            'a helper reading what a call it is given to sets': (
                f"R = {{}}\n\n\ndef put(d):\n    d['m'] = {module}\n\n\nput(R)\n\n\ndef me():\n"
                f"    return R['m']{helper}"),
            'a helper reading a nested item stored': (f"R = {{'a': {{}}}}\nR['a']['m'] = {module}\n\n\ndef me():\n"
                                                      f"    return R['a']['m']{helper}"),
            'a helper reading an attribute stored': (f"R = types.SimpleNamespace()\nR.m = {module}\n\n\ndef me():\n"
                                                     f"    return R.m{helper}"),
            'a helper reading what a default it is sets': (
                f"R = {{}}\n\n\ndef put(d=R):\n    d['m'] = {module}\n\n\nput()\n\n\ndef me():\n"
                f"    return R['m']{helper}"),
            'a helper reading an item stored through an alias': (
                f"R = {{}}\nA = R\nA['m'] = {module}\n\n\ndef me():\n    return R['m']{helper}"),
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset(),) * 2)
        read = {
            'a helper reading a constant given to a call': (
                "P = 'tests.test_read'\n\n\ndef me():\n    return os.path\n\n\nprint(P)\nX = me()\n"
                "mock.patch.object(X, 'N', 1, create=True)"),
            'patch.dict given another string': "mock.patch.dict('os.environ', zz='1')",
        }
        for label, body in read.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + body, 'find_spec(N) is not None'), (frozenset({'furo'}),) * 2)

    def test_a_module_of_this_repository_that_may_make_or_patch_the_module_is_refused(self) -> None:
        """A module of this repository that writes ``sys.modules``, by ``getattr`` of ``sys`` too, may be the module
        itself; one got by a name the scan cannot spell may be any of its names, so one binding a patcher, ``sys``,
        ``setattr`` or a namespace patches any; a name a package star-imports, the entry or import of a module of
        this repository, a def of one set to something else, and an attribute one sets on itself through
        ``getattr`` of :mod:`builtins` by a name the scan cannot spell, are read where they are bound; and a
        relative import is not the module of this repository its name would be. A module binding none of these
        patches nothing (#319)."""
        header = ("import importlib\nimport os\nimport sys\nfrom unittest import mock\n"
                  "from importlib.util import find_spec\n{body}\nN = 'furo'")
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        module = 'sys.modules[__name__]'
        holder = "import sys\nholder = sys.modules['tests.test_read']\n"
        cases = {
            'a module replacing its entry': (
                {'other.py': "import sys\nsys.modules[__name__] = sys.modules['tests.test_read']\n"},
                "from tests import other\nmock.patch.object(other, 'N', 1)", False),
            'a module replacing its entry, imported as': (
                {'other.py': "import sys\nsys.modules[__name__] = sys.modules['tests.test_read']\n"},
                "import tests.other as o\nmock.patch.object(o, 'N', 1)", False),
            'a patch import got by a name it cannot spell': (
                {'other.py': 'from unittest.mock import patch\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'patch')).object({module}, 'N', 1)",
                False),
            'a patcher bound, got by a name it cannot spell': (
                {'other.py': 'from unittest import mock\np = mock.patch.object\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'p'))({module}, 'N', 1)", False),
            'setattr bound, got by a name it cannot spell': (
                {'other.py': 's = setattr\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 's'))(os.path, 'm', {module})\n"
                "mock.patch.object(os.path.m, 'N', 1)", False),
            'sys.modules bound, got by a name it cannot spell': (
                {'other.py': 'import sys\nm = sys.modules\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'm'))['zz'] = {module}\n"
                "mock.patch('zz.N', 1)", False),
            'a namespace bound, got by a name it cannot spell': (
                {'other.py': 'import os\nns = vars(os.path)\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'ns'))['m'] = {module}\n"
                "mock.patch.object(os.path.m, 'N', 1)", False),
            'a name a package star-imports': (
                {'pkg/__init__.py': 'from tests.third import *\n', 'pkg/a.py': 'N = 1\n',
                 'third.py': "import sys\na = sys.modules['tests.test_read']\n"},
                "from tests.pkg import a\nmock.patch.object(a, 'N', 1)", False),
            "an attribute of a module of this repository's entry": (
                {'other.py': holder},
                "import tests.other\nmock.patch.object(sys.modules['tests.other'].holder, 'N', 1)", False),
            'an attribute of a module of this repository import_module returns': (
                {'other.py': holder}, "mock.patch.object(importlib.import_module('tests.other').holder, 'N', 1)",
                False),
            'an attribute of a relative import': (
                {'util.py': holder, '../util.py': 'import os\nholder = os.path\n'},
                "from . import util\nmock.patch.object(util.holder, 'N', 1)", False),
            'a def of a module of this repository set to a patcher': (
                {'other.py': 'from unittest import mock\nimp = mock._patch_object\n',
                 'third.py': 'def _patcher():\n    pass\n'},
                "import tests.third\nfrom tests import other\ntests.third._patcher = other.imp\n"
                f"tests.third._patcher({module}, 'N', 1)", False),
            "a package's __init__.py setting its submodule's entry": (
                {'pkg/__init__.py': "import sys\nsys.modules['tests.pkg.a'] = sys.modules['tests.test_read']\n",
                 'pkg/a.py': 'N = 1\n'},
                "from tests.pkg import a\nmock.patch.object(a, 'N', 1)", False),
            'a module replacing its entry by a getattr of sys': (
                {'other.py': "import os\nimport sys\ngetattr(sys, os.environ['K'])[__name__] = "
                             "sys.modules['tests.test_read']\n"},
                "from tests import other\nmock.patch.object(other, 'N', 1)", False),
            'an attribute a module sets on itself by a getattr of builtins': (
                {'other.py': "import builtins\nimport os\nimport sys\nholder = os.path\n"
                             "getattr(builtins, os.environ['K'])(sys.modules[__name__], 'holder', "
                             "sys.modules['tests.test_read'])\n"},
                "from tests import other\nmock.patch.object(other.holder, 'N', 1)", False),
            'a module binding none, got by a name it cannot spell': (
                {'other.py': 'import os\n\n\ndef f():\n    return 1\n'},
                "from tests import other\ngetattr(other, os.environ.get('K', 'f'))()\n"
                "mock.patch.object(os.path, 'N', 1, create=True)", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_getattr_called_by_another_name_is_read_as_getattr(self) -> None:
        """A ``getattr`` called by a name bound to it, as an attribute of :mod:`builtins`, through
        ``functools.partial`` in place or by a name bound once to one, or through ``functools.reduce``, and
        ``operator.attrgetter`` and ``operator.methodcaller``, read as ``getattr`` called by that name, a dotted name
        or a list of names as a ``getattr`` of each part in turn; a ``getattr`` given an identifier reads as the
        attribute. A ``methodcaller`` called in place reads as the method it calls; one bound to a name is still
        reached, so may get a ``__dict__`` by a name built (#319)."""
        header = ("import builtins\nimport functools\nimport operator\nimport os\nimport sys\n"
                  "from unittest import mock\nfrom importlib.util import find_spec\n{body}\nN = 'furo'")
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        module = 'sys.modules[__name__]'
        stored = f"(os.path, 'm', {module})\nmock.patch.object(os.path.m, 'N', 1)"
        patched = f"({module}, 'N', 1)"
        cases = {
            'a name bound to getattr': (f"g = getattr\ng(builtins, 'set' + 'attr'){stored}", False),
            'getattr imported as another name': (
                f"from builtins import getattr as ga\nga(builtins, 'set' + 'attr'){stored}", False),
            "builtins' getattr": (f"builtins.getattr(builtins, 'set' + 'attr'){stored}", False),
            'a partial of getattr': (f"functools.partial(getattr, builtins)('set' + 'attr'){stored}", False),
            'a name bound to a partial of getattr': (
                f"P = functools.partial(getattr, builtins)\nP('set' + 'attr'){stored}", False),
            'a reduce of getattr over a list': (f"functools.reduce(getattr, ['patch', 'object'], mock){patched}",
                                                False),
            'a reduce of getattr with no start': (f"functools.reduce(getattr, [mock, 'patch', 'object']){patched}",
                                                  False),
            'a reduce of getattr over names it cannot spell': (
                f"functools.reduce(getattr, os.environ['K'].split('.'), mock){patched}", False),
            'an attrgetter of a dotted name': (f"operator.attrgetter('patch.object')(mock){patched}", False),
            'an attrgetter of a built name': (f"operator.attrgetter('pat' + 'ch.object')(mock){patched}", False),
            'an attrgetter of a name it cannot spell': (f"operator.attrgetter(os.environ['K'])(mock){patched}",
                                                        False),
            'a methodcaller': (f"operator.methodcaller('object', {module}, 'N', 1)(mock.patch)", False),
            'a methodcaller of a plain method': (
                "X = operator.methodcaller('upper')('abc')\nmock.patch.object(os.path, 'N', 1)", True),
            'a methodcaller bound to a name': (
                "m = operator.methodcaller('upper')\nX = m('abc')\nmock.patch.object(os.path, 'N', 1)", False),
            'a getattr of a getattr': (f"getattr(getattr(mock, 'patch'), 'object'){patched}", False),
            'a name bound to getattr, getting a module': (
                "g = getattr\nX = g(os, 'path')\nmock.patch.object(X, 'N', 1, create=True)", True),
        }
        for label, (body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_patch_dict_target_and_an_import_that_may_write_sys_modules_are_read(self) -> None:
        """A ``patch.dict`` target given as a name bound once to a string reads as that string, and one it cannot
        tell from a string may be ``sys.modules``, so sets what it is given, in a module of this repository too; a
        module of this repository writes ``sys.modules`` through a module of this repository it imports, by an
        ``import``, a ``from`` import, a relative one, one inside a ``try`` or a ``def``, ``import_module``, of a name
        it cannot spell too, or in a module that one imports in turn, a cycle too, and through a name ``from sys
        import`` binds. A mapping, a name bound to another string, and a module that writes nothing, patch nothing
        (#319)."""
        header = ("import os\nimport sys\nfrom unittest import mock\nfrom importlib.util import find_spec\n{body}\n"
                  "N = 'furo'")
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        module = 'sys.modules[__name__]'
        writes = "import sys\nsys.modules['tests.other'] = sys.modules['tests.test_read']\n"
        other = "from tests import other\nmock.patch.object(other, 'N', 1)"
        cases = {
            'a name bound to sys.modules': ({}, f"T = 'sys.modules'\nmock.patch.dict(T, zz={module})\n"
                                                "mock.patch('zz.N', 1)", False),
            'a target it cannot spell': ({}, f"mock.patch.dict(os.environ['K'], zz={module})\nmock.patch('zz.N', 1)",
                                         False),
            'an import': ({'other.py': 'import tests.third\n', 'third.py': writes}, other, False),
            'a from import': ({'other.py': 'from tests import third\n', 'third.py': writes}, other, False),
            'a relative import': ({'other.py': 'from . import third\n', 'third.py': writes}, other, False),
            'an import in a try': ({'other.py': 'try:\n    import tests.third\nexcept ImportError:\n    pass\n',
                                    'third.py': writes}, other, False),
            'an import in a def': ({'other.py': 'def f():\n    import tests.third\n\n\nf()\n', 'third.py': writes},
                                   other, False),
            'import_module': ({'other.py': "import importlib\nimportlib.import_module('tests.third')\n",
                               'third.py': writes}, other, False),
            'a patch.dict of a target it cannot spell': (
                {'other.py': "import os\nimport sys\nfrom unittest import mock\n"
                             "mock.patch.dict(os.environ.get('K', 'sys.modules'), "
                             "{'tests.other': sys.modules['tests.test_read']}).start()\n"}, other, False),
            'import_module of a name it cannot spell': (
                {'other.py': "import importlib\nimport os\n"
                             "importlib.import_module(os.environ.get('K', 'tests.third'))\n",
                 'third.py': writes}, other, False),
            'an import of an import': ({'other.py': 'import tests.third\n', 'third.py': 'import tests.fourth\n',
                                        'fourth.py': writes}, other, False),
            'a cycle': ({'other.py': 'import tests.third\n', 'third.py': 'import tests.other\n' + writes}, other,
                        False),
            'from sys import modules': ({'other.py': "from sys import modules as mm\n"
                                                     "mm[__name__] = mm['tests.test_read']\n"}, other, False),
            'from sys import *': ({'other.py': "from sys import *\nmodules[__name__] = modules['tests.test_read']\n"},
                                  other, False),
            'os.environ': ({}, "mock.patch.dict(os.environ, zz='1')\nmock.patch('zz.N', 1)", True),
            'a name bound to another string': ({}, "T = 'os.environ'\nmock.patch.dict(T, zz='1')\n"
                                                   "mock.patch('zz.N', 1)", True),
            'a dict display': ({}, "mock.patch.dict({'a': 1}, zz='1')\nmock.patch('zz.N', 1)", True),
            'an import of a module writing nothing': ({'other.py': 'import tests.third\n', 'third.py': 'X = 1\n'},
                                                      "from tests import other\n"
                                                      "mock.patch.object(other, 'N', 1, create=True)", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_patcher_a_star_import_a_re_export_or_a_call_binds_is_read(self) -> None:
        """A module of this repository got by a name the scan cannot spell binds a patcher where a star import of a
        module of this repository that binds one, in turn too, or a star import of any other module, binds it; where
        a package's ``__init__.py`` imports it; where a value reads one off a name, an import or a ``def`` it calls
        reaches, or got by ``__import__``, ``methodcaller`` or ``attrgetter``; where a module ``__getattr__`` may
        give one; where an import binds a name holding ``patch``; where it imports :mod:`builtins`, as its
        ``getattr``, or :mod:`importlib`, whatever it reads off it; and where it imports relatively. A star import of
        a module binding none, a call of a ``def`` reaching none, and a name holding ``patch`` bound to a new object
        patch nothing (#319)."""
        header = ("import os\nimport sys\nfrom unittest import mock\nfrom importlib.util import find_spec\n{body}\n"
                  "N = 'furo'")
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        module = 'sys.modules[__name__]'
        patcher = 'from unittest import mock\nq = mock.patch.object\n'
        got = f"from tests import other\ngetattr(other, os.environ.get('K', 'q'))({module}, 'N', 1)"
        cases = {
            'a star import': ({'other.py': 'from tests.third import *\n', 'third.py': patcher}, got, False),
            'a star import of a star import': ({'other.py': 'from tests.third import *\n',
                                                'third.py': 'from tests.fourth import *\n', 'fourth.py': patcher},
                                               got, False),
            'a star import of another module': (
                {'other.py': 'from unittest.mock import *\n'},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'patch')).object({module}, 'N', 1)",
                False),
            'a re-export': ({'pkg/__init__.py': 'from tests.pkg.a import q\n', 'pkg/a.py': patcher},
                            f"from tests import pkg\ngetattr(pkg, os.environ.get('K', 'q'))({module}, 'N', 1)", False),
            'a call of a def importing one': (
                {'other.py': 'def _i():\n    from unittest import mock\n    return mock.patch.object\n\n\nq = _i()\n'},
                got, False),
            'a call of a def reading one': (
                {'other.py': 'from unittest import mock\n\n\ndef _i():\n    return mock.patch.object\n\n\nq = _i()\n'},
                got, False),
            'a value off an import': ({'other.py': 'import tests.third\nq = tests.third.q\n', 'third.py': patcher},
                                      got, False),
            '__import__': ({'other.py': "q = __import__('unittest.mock').mock.patch.object\n"}, got, False),
            'a module __getattr__': (
                {'other.py': 'def __getattr__(name):\n    from unittest import mock\n    return mock.patch.object\n'},
                got, False),
            'an import of a module of this repository as a name holding patch': (
                {'other.py': 'import tests.third as patcher\n', 'third.py': patcher},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'patcher')).q({module}, 'N', 1)", False),
            'a re-export of a name bound to a patcher': (
                {'pkg/__init__.py': 'from tests.pkg.a import q\n',
                 'pkg/a.py': 'from unittest import mock\n_p = mock.patch.object\nq = _p\n'},
                f"from tests import pkg\ngetattr(pkg, os.environ.get('K', 'q'))({module}, 'N', 1)", False),
            'a relative import': ({'other.py': 'from .third import q\n', 'third.py': patcher}, got, False),
            'a value off an import of a module a star import binds one in': (
                {'other.py': 'import tests.third\nq = tests.third.q\n', 'third.py': 'from tests.fourth import *\n',
                 'fourth.py': patcher}, got, False),
            'a star import of a module not of this repository': ({'other.py': 'from os.path import *\n'}, got, False),
            'a methodcaller reaching sys.modules': (
                {'other.py': "import operator\nq = operator.methodcaller('__getattribute__', 'modules')\n"},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'q'))(sys)['zz'] = {module}\n"
                "mock.patch('zz.N', 'yaml').start()", False),
            'an attrgetter of a patcher': (
                {'other.py': "import operator\nq = operator.attrgetter('patch.object')\n"},
                f"from tests import other\ngetattr(other, os.environ.get('K', 'q'))(mock)({module}, 'N', 1)", False),
            "builtins' getattr": (
                {'other.py': 'import builtins\nq = builtins.getattr\n'},
                "from tests import other\n"
                f"getattr(other, os.environ.get('K', 'q'))(mock, 'patch').object({module}, 'N', 1)", False),
            'an import of importlib': ({'other.py': 'import importlib\nq = importlib.util\n'}, got, False),
            'a call of a def importing a module of this repository': (
                {'other.py': 'def _i():\n    import tests.third\n    return tests.third.q\n\n\nq = _i()\n',
                 'third.py': patcher}, got, False),
            'a name holding patch bound to a new object': (
                {'other.py': 'x_patch = dict(a=1)\n'},
                "from tests import other\ngetattr(other, os.environ.get('K', 'x_patch'))\n"
                "mock.patch.object(os.path, 'N', 1, create=True)", True),
            'a star import of a module binding none': (
                {'other.py': 'from tests.third import *\n', 'third.py': 'def f():\n    return 1\n'},
                "from tests import other\ngetattr(other, os.environ.get('K', 'f'))()\n"
                "mock.patch.object(os.path, 'N', 1, create=True)", True),
            'a call of a def reaching none': (
                {'other.py': 'def _i():\n    return 1\n\n\nq = _i()\n'},
                "from tests import other\ngetattr(other, os.environ.get('K', 'q'))\n"
                "mock.patch.object(os.path, 'N', 1, create=True)", True),
        }
        for label, (files, body, reads) in cases.items():
            with self.subTest(case=label):
                root = suite(self, {**files, 'test_read.py': gated.replace('{body}', body)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset({'furo'}) if reads else frozenset()})

    def test_a_mapping_off_an_import_changed_here_is_read_as_changed(self) -> None:
        """A mapping off an import that ``update`` or ``setdefault`` is given a name here, that a name bound to a name
        bound to it sets an item of, or that an augmented assignment to a name bound to it changes, is changed, so a
        helper returning an item of it may return the module another module of this repository holds (#319)."""
        header = ("import logging\nimport os\nimport sys\nfrom unittest import mock\n"
                  "from importlib.util import find_spec\nfrom tests import other\n{body}\nN = 'furo'")
        gated = GATED.format(header=header, condition='find_spec(N) is not None')
        table = 'logging.Logger.manager.loggerDict'
        helper = f"\n\n\ndef me():\n    return {table}['zz'][0]\n\n\nX = me()\nmock.patch.object(X, 'N', 1)"
        cases = {
            'update given a name': f"Q = [other.H]\n{table}.update(zz=Q)",
            'setdefault given a name': f"Q = [other.H]\n{table}.setdefault('zz', Q)",
            'an item set through two names': f"A = {table}\nB = A\nB['zz'] = [other.H]",
            'an augmented assignment to a name bound to it': f"A = {table}\nA |= {{'zz': [other.H]}}",
        }
        for label, body in cases.items():
            with self.subTest(case=label):
                root = suite(self, {'other.py': "import sys\nH = sys.modules['tests.test_read']\n",
                                    'test_read.py': gated.replace('{body}', body + helper)})
                self.assertEqual(_dependency_gates.module_flag_requirements(root / 'tests' / 'test_read.py'),
                                 {'HAS_X': frozenset()})

    def test_an_import_module_a_try_catches_reads_as_find_spec_does(self) -> None:
        """An ``import_module`` in a ``try`` whose handler catches the :exc:`ImportError` raises nothing past it, so it
        reads as ``find_spec`` does: ``_importable('sphinx') and not _importable('sphinx.ext.napoleon')`` needs
        ``sphinx`` alone. Past a handler catching anything else, or one that may end the helper other than falsy, it
        is needed (#319)."""
        helper = textwrap.dedent("""
            import importlib


            def _importable(*modules):
                for module in modules:
                    try:
                        importlib.import_module(module)
                    except {caught}:
                        return False
                return True


            HAS_X = _importable('sphinx') and not _importable('sphinx.ext.napoleon')
            """)
        for caught, requires in {
            'ImportError': {'sphinx'},
            'ModuleNotFoundError': {'sphinx'},
            '(OSError, ImportError)': {'sphinx'},
            'Exception': {'sphinx'},
            'BaseException': {'sphinx'},
            'OSError': {'sphinx', 'sphinx.ext.napoleon'},
        }.items():
            with self.subTest(caught=caught):
                module = write_module(self.tmp_path, 'test_caught_unit.py', helper.format(caught=caught))
                self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_X': frozenset(requires)})

        shaped = textwrap.dedent("""
            import importlib
            from importlib.util import find_spec


            def _absent():
                try:
                    importlib.import_module('furo')
                except ImportError:
            {handler}
            {after}


            HAS_X = find_spec('yaml') is not None and not _absent()
            """)
        falsy, needed = {'yaml'}, {'yaml', 'furo'}
        for label, (handler, after, requires) in {
            'return False': ('return False', 'return True', falsy),
            'return None': ('return None', 'return True', falsy),
            'a bare return': ('return', 'return True', falsy),
            'pass off the end': ('pass', 'else:\n    return True', falsy),
            'return True': ('return True', 'return False', needed),
            'a re-raise': ('raise', 'return True', needed),
            'another error': ('raise RuntimeError', 'return True', needed),
            'pass, then a truthy return': ('pass', 'return True', needed),
            'a falsy return under a truthy finally': ('return False', 'finally:\n    return True', needed),
        }.items():
            with self.subTest(handler=label):
                module = write_module(self.tmp_path, 'test_caught_unit.py', shaped.format(
                    handler=textwrap.indent(handler, ' ' * 8), after=textwrap.indent(after, ' ' * 4)))
                self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_X': frozenset(requires)})

        # A loop's next pass may return true, so ``pass`` runs on into it rather than off the helper's end.
        with self.subTest(handler='pass in a loop'):
            module = write_module(self.tmp_path, 'test_caught_unit.py', textwrap.dedent("""
                import importlib
                from importlib.util import find_spec


                def _absent():
                    for again in (False, True):
                        if again:
                            return True
                        try:
                            importlib.import_module('furo')
                        except ImportError:
                            pass


                HAS_X = find_spec('yaml') is not None and not _absent()
                """))
            self.assertEqual(_dependency_gates.module_flag_requirements(module),
                             {'HAS_X': frozenset({'yaml', 'furo'})})

    def test_a_helpers_name_is_read_only_through_its_one_binding(self) -> None:
        """In a helper as at module level: a local bound once holds what it is bound to, a loop variable each string
        it runs over; one bound twice, a parameter rebound among them, or bound any other way, holds nothing, as does
        one a nested function's ``nonlocal`` rebinds, one a closure or a generator reads that is rebound after it, and
        a nested function's own parameter (#319)."""
        probe = 'import contextlib\nfrom importlib.util import find_spec\n\n\n'
        resolved = {
            'a loop variable, its one binding': ('def has(*names):\n    for n in names:\n'
                                                 '        if find_spec(n) is None:\n            return False\n'
                                                 '    return True', "has('furo', 'yaml')", {'furo', 'yaml'}),
            'a tuple it runs over': ("DOCS = ('sphinx', 'furo')\n\n\ndef has(names):\n"
                                     '    return all(find_spec(n) for n in names)', 'has(DOCS)', {'sphinx', 'furo'}),
        }
        for label, (header, condition, requires) in resolved.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, probe + header, condition), (frozenset(requires),) * 2)

        refused = {
            'a local in a branch beside one above': "    n = 'furo'\n    if compute():\n        n = 'yaml'\n",
            'a parameter rebound': "    n = 'furo'\n",
            'an augmented assignment': "    n = 'fu'\n    n += 'ro'\n",
            'a del': "    n = 'yaml'\n    del n\n",
            'a walrus': "    n = 'furo'\n    (n := 'yaml')\n",
            'an import as': "    n = 'furo'\n    from os import sep as n\n",
            'an except as': "    try:\n        raise ValueError\n    except ValueError as n:\n        pass\n",
            'a nonlocal in a nested function': "    n = 'yaml'\n\n    def rebind():\n        nonlocal n\n"
                                               "        n = 'furo'\n\n    rebind()\n",
            'a global': "    global n\n    n = 'furo'\n",
            'a list mutated': "    n = ['furo']\n    n[0] = 'yaml'\n",
        }
        for label, body in refused.items():
            with self.subTest(case=label):
                helper = f"n = 'furo'\n\n\ndef has(n='wheel'):\n{body}    return find_spec(n) is not None"
                if label != 'a parameter rebound':
                    helper = helper.replace("def has(n='wheel')", 'def has()')
                self.assertEqual(readings(self, probe + helper, 'has()'), (frozenset(),) * 2)
        nested = {
            'a closure rebound after a lambda': "    n = 'yaml'\n    g = lambda: find_spec(n) is not None\n"
                                                "    n = 'furo'\n    return g()",
            'a closure rebound after a def': "    n = 'yaml'\n\n    def g():\n        return find_spec(n) is not None\n"
                                             "\n    n = 'furo'\n    return g()",
            'a generator rebound before it runs': "    n = 'yaml'\n    gen = (find_spec(n) for _ in 'x')\n"
                                                  "    n = 'furo'\n    return all(gen)",
            "a nested function's own parameter": "    n = 'furo'\n\n    def g(n='yaml'):\n"
                                                 '        return find_spec(n) is not None\n\n    return g()',
            'a with as': "    n = 'furo'\n    with contextlib.nullcontext('yaml') as n:\n"
                         '        return find_spec(n) is not None',
            'a loop variable rebound in the body': "    for n in ('furo',):\n        n = 'yaml'\n"
                                                   '        return find_spec(n) is not None',
        }
        for label, body in nested.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, f'{probe}def has():\n{body}', 'has()'), (frozenset(),) * 2)

    def test_a_string_and_a_tuple_of_strings_are_read_apart(self) -> None:
        """A tuple's element reads as any of its strings, and a loop over it as each; a string's slice, a loop over
        a string, by a helper too, and a tuple probed whole, cannot be read, since Python asks for a part of it or
        for no string at all (#319)."""
        probe = 'from importlib.util import find_spec'
        self.assertEqual(readings(self, f"{probe}\nNAMES = ('sphinx', 'furo')", 'find_spec(NAMES[1]) is not None'),
                         (frozenset({'sphinx', 'furo'}),) * 2)
        refused = {
            'a slice of a string': (f"{probe}\nN = 'furo'", 'find_spec(N[1:]) is not None'),
            'a loop over a string': (f"{probe}\nN = 'ab'", 'all(find_spec(n) for n in N)'),
            'a string a helper runs over': (f'{probe}\n\n\ndef has(names):\n    for n in names:\n'
                                            '        if find_spec(n) is None:\n            return False\n'
                                            '    return True', "has('ab')"),
            'a tuple probed whole': (f"{probe}\nNAMES = ('furo',)", 'find_spec(NAMES) is not None'),
        }
        for label, (header, condition) in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset(),) * 2)

    def test_a_call_it_cannot_follow_leaves_the_gate_unread(self) -> None:
        """A module-level name bound to a ``def`` or ``lambda`` it does not take for a helper, as one defined twice,
        under an ``if``, or behind a decorator, or bound to a ``class``, runs code this scan does not read, as does a
        helper's name a scope binds over it, a caller's parameter, a nested function's own ``def`` or a
        comprehension's variable, so beside a probe it can read the gate requires nothing, as a flag and inline
        (#319)."""
        probe = 'import functools\nfrom importlib.util import find_spec\n\n\n'
        has = "def has():\n    return find_spec('furo') is not None"
        hidden = {
            "a caller's parameter": 'def hiding(has=print):\n    return has()',
            "a nested function's own def": "def hiding():\n    def inner():\n        def has():\n"
                                           "            return find_spec('yaml') is not None\n\n"
                                           '        return has()\n\n    return inner()',
            "a comprehension's variable": 'def hiding():\n    return all(has() for has in (print,))',
        }
        cases = {
            **{f'a helper hidden by {kind}': f'{has}\n\n\n{body}' for kind, body in hidden.items()},
            'a def defined twice': f"{has}\n\n\nfirst = has()\n\n\n{has.replace('furo', 'yaml')}",
            'a def under an if': f"if compute():\n    {has.replace(chr(10), chr(10) + '    ')}",
            'a decorated def': f'@functools.lru_cache\n{has}',
            'a class': "class has:\n    def __init__(self):\n        find_spec('furo')",
            'a nested def hiding a helper': f"{has}\n\n\ndef hiding():\n    def has():\n"
                                            "        return find_spec('yaml') is not None\n\n    return has()",
        }
        for label, header in cases.items():
            with self.subTest(case=label):
                condition = "find_spec('wheel') and hiding()" if 'hiding' in header else "find_spec('wheel') and has()"
                self.assertEqual(readings(self, probe + header, condition), (frozenset(),) * 2)

    def test_a_call_it_cannot_follow_under_a_negation_leaves_the_gate_unread(self) -> None:
        """Under a ``not``, compared ``is None`` or ``== None``, or tested ``in`` a container of :data:`None` alone, a
        call this scan cannot follow may still need a module, as one returning ``find_spec('furo') is None`` does, so
        beside a probe it can read the gate requires nothing, as a flag and inline, and alone it is still a gate,
        refused; ``not not`` reads as the call itself. So do a helper calling such a call, and one a class binds over
        (#319)."""
        probe = 'import functools\nimport sys\nfrom importlib.util import find_spec\n\n\n'
        absent = "find_spec('furo') is None"
        kinds = {
            'a decorated def': f'@functools.lru_cache\ndef has():\n    return {absent}',
            'a class': f'class has:\n    def __init__(self):\n        {absent}',
            'a def defined twice': f'def has():\n    return {absent}\n\n\nfirst = has()\n\n\n'
                                   f'def has():\n    return {absent}',
            'a def under an if': f'if sys.argv:\n    def has():\n        return {absent}',
            'a lambda rebound': f'has = lambda: {absent}\nhas = lambda: {absent}',
            'a helper calling a decorated def': (f'@functools.lru_cache\ndef found():\n    return {absent}\n\n\n'
                                                 'def has():\n    return found()'),
        }
        negations = ('not has()', 'has() is None', 'has() == None', 'has() in (None,)', 'None in [has()]',
                     'not (has() is not None)', 'not not has()')
        for kind, header in kinds.items():
            for negation in negations:
                with self.subTest(kind=kind, negation=negation):
                    self.assertEqual(readings(self, probe + header, f"find_spec('yaml') is not None and {negation}"),
                                     (frozenset(),) * 2)
            with self.subTest(kind=kind, negation='alone'):
                self.assertEqual(readings(self, probe + header, 'not has()'), (frozenset(),) * 2)

        module = write_module(self.tmp_path, 'test_read.py', f"""
            import unittest
            from importlib.util import find_spec


            def has():
                return {absent}


            class Tests(unittest.TestCase):
                has = print

                @unittest.skipUnless(find_spec('yaml') is not None and not has(), 'skip')
                def test_it(self):
                    pass
            """)
        self.assertEqual(_dependency_gates.module_inline_requirements(module),
                         {"find_spec('yaml') is not None and not has()": frozenset()})

    def test_a_name_a_scope_around_a_gate_binds_is_not_the_modules(self) -> None:
        """A method's decorator reads its class's names, and a decorator in a function that function's, its
        parameters too, so a name either binds holds nothing there, and two inline gates of one source text in two
        such scopes read as one requiring nothing, as does a call of a helper whose name either binds over it. A
        flag one of them binds, or the module it is read through, is refused outright, and so is a flag rebound at
        module level (#319)."""
        probe = 'import unittest\nfrom importlib.util import find_spec\n\n'
        inline = {
            "a class's name": "N = 'furo'\n\n\nclass Tests(unittest.TestCase):\n    N = 'yaml'\n\n"
                              "    @unittest.skipUnless(find_spec(N) is not None, 'skip')\n    def test_it(self):\n"
                              '        pass',
            "a function's name": "N = 'furo'\n\n\ndef make():\n    N = 'yaml'\n\n"
                                 "    @unittest.skipUnless(find_spec(N) is not None, 'skip')\n"
                                 '    class Tests(unittest.TestCase):\n        pass\n\n    return Tests',
            "a function's parameter": "N = 'furo'\n\n\ndef make(N='yaml'):\n"
                                      "    @unittest.skipUnless(find_spec(N) is not None, 'skip')\n"
                                      '    class Tests(unittest.TestCase):\n        pass\n\n    return Tests',
            'one source text in two scopes': "N = 'furo'\n\n\nclass A(unittest.TestCase):\n    N = 'yaml'\n\n"
                                             "    @unittest.skipUnless(find_spec(N) is not None, 'skip')\n"
                                             '    def test_it(self):\n        pass\n\n\n'
                                             'class B(unittest.TestCase):\n'
                                             "    @unittest.skipUnless(find_spec(N) is not None, 'skip')\n"
                                             '    def test_it(self):\n        pass',
        }
        for label, body in inline.items():
            with self.subTest(case=label):
                module = write_module(self.tmp_path, 'test_scoped.py', probe + body)
                self.assertEqual(_dependency_gates.module_inline_requirements(module),
                                 {'find_spec(N) is not None': frozenset()})

        module = write_module(self.tmp_path, 'test_scoped.py', probe + (
            "\ndef has():\n    return find_spec('furo') is not None\n\n\nclass Tests(unittest.TestCase):\n"
            "    has = print\n\n    @unittest.skipUnless(find_spec('wheel') and has(), 'skip')\n"
            '    def test_it(self):\n        pass'))
        with self.subTest(case='a helper its class binds over'):
            self.assertEqual(_dependency_gates.module_inline_requirements(module),
                             {"find_spec('wheel') and has()": frozenset()})

        refused = {
            'a flag its class binds': ("HAS_X = find_spec('furo') is not None\n\n\nclass Tests(unittest.TestCase):\n"
                                       "    HAS_X = find_spec('yaml') is not None\n\n"
                                       "    @unittest.skipUnless(HAS_X, 'skip')\n    def test_it(self):\n        pass",
                                       11, 'HAS_X'),
            'the module a flag is read through': ('from tests import _workflows\n\n\nclass Tests(unittest.TestCase):\n'
                                                  '    _workflows = None\n\n'
                                                  "    @unittest.skipUnless(_workflows.HAS_YAML, 'skip')\n"
                                                  '    def test_it(self):\n        pass', 11, '_workflows'),
        }
        for label, (body, lineno, name) in refused.items():
            with self.subTest(case=label):
                module = write_module(self.tmp_path, 'test_scoped.py', probe + body)
                with self.assertRaisesRegex(AssertionError, rf'^test_scoped\.py:{lineno} gates on {name}, which a '
                                                            r'scope around the gate binds as well'):
                    _dependency_gates.module_gates(module, 'test_scoped.py')

        module = write_module(self.tmp_path, 'test_scoped.py', probe + (
            "HAS_X = find_spec('yaml') is not None\nHAS_X = HAS_X and find_spec('furo') is not None"))
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {'HAS_X': frozenset()})

    def test_each_part_of_a_comprehension_and_a_loop_is_read_in_its_scope(self) -> None:
        """A comprehension's condition and a dict comprehension's key are read with its variable bound, a name a
        target unpacks into holds nothing, not a module-level name of its own, a ``for`` loop's ``else`` is read,
        and a module passed through ``*`` cannot be read (#319)."""
        probe = 'from importlib.util import find_spec'
        resolved = {
            "a comprehension's condition": (f"{probe}\nn = 'yaml'", "any(True for n in ('furo',) if find_spec(n))"),
            "a dict comprehension's key": (probe, "bool({find_spec(n): n for n in ('furo',)})"),
            "a for loop's else": (f'{probe}\n\n\ndef has(*names):\n    for n in names:\n        pass\n    else:\n'
                                  "        return find_spec('furo') is not None", 'has()'),
        }
        for label, (header, condition) in resolved.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset({'furo'}),) * 2)
        refused = {
            'a target unpacked': (f"{probe}\nn = 'furo'\nPAIRS = (('a', 'yaml'),)",
                                  'all(find_spec(n) for a, n in PAIRS)'),
            'a module through *': (probe, "find_spec(*('furo',)) is not None"),
        }
        for label, (header, condition) in refused.items():
            with self.subTest(case=label):
                self.assertEqual(readings(self, header, condition), (frozenset(),) * 2)

    def test_each_scope_and_binding_its_docstrings_name_is_read_so(self) -> None:
        """A ``def``, ``lambda`` or ``class`` met on the way reads its decorators, defaults, bases and keywords where it
        stands, and binds names of its own, an ``async def``'s and each kind of parameter's too; each kind of
        comprehension reads its iterable and each part with its variable bound, as a loop over a list literal does; a
        ``:=`` in a default, a decorator, a base, a keyword or a comprehension's condition, and a ``case {**N}``, rebind
        a module-level name, and one in a ``lambda`` or an ``async def`` does not; a parameter a ``*`` argument may fill
        holds nothing, as a call of an ``async def`` cannot be read; and a runner, a namespace writer and ``ast.parse``
        are told apart as the module's namespace check says (#319)."""
        probe = 'import ast\nimport builtins\nimport sys\nimport types\nfrom importlib.util import find_spec'
        nested = ("\n\n\ndef has():\n    n = 'furo'\n\n    def g({}):\n        return find_spec(n) is not None\n\n"
                  '    return g()')
        furo = {
            'a lambda default': ('', "(lambda spec=find_spec('furo'): spec is not None)()"),
            "a nested def's default": ("\n\n\ndef has():\n    def inner(spec=find_spec('furo')):\n"
                                       '        return spec\n\n    return inner() is not None', 'has()'),
            "a nested def's keyword-only default": ("\n\n\ndef has():\n    def inner(*, spec=find_spec('furo')):\n"
                                                    '        return spec\n\n    return inner() is not None', 'has()'),
            "a nested def's decorator": ("\n\n\ndef has():\n    @(lambda f: find_spec('furo') and f)\n"
                                         '    def inner():\n        return True\n\n    return inner()', 'has()'),
            "a nested class's base": ("\n\n\ndef has():\n    class Probe(type(find_spec('furo'))):\n        pass\n\n"
                                      '    return True', 'has()'),
            "a nested class's keyword": ("\n\n\ndef has():\n    class Probe(metaclass=type(find_spec('furo'))):\n"
                                         '        pass\n\n    return True', 'has()'),
            "a nested class's decorator": ("\n\n\ndef has():\n    @(lambda c: find_spec('furo') and c)\n"
                                           '    class Probe:\n        pass\n\n    return True', 'has()'),
            'a list comprehension': ('', "all([find_spec(n) for n in ('furo',)])"),
            'a set comprehension': ('', "all({find_spec(n) for n in ('furo',)})"),
            "a dict comprehension's value": ('', "all({n: find_spec(n) for n in ('furo',)}.values())"),
            "a comprehension's iterable": ('', "all(spec for spec in (find_spec('furo'),))"),
            'a loop over a list literal': ('', "all(find_spec(n) for n in ['furo'])"),
            'a := in a lambda': ("\nN = 'furo'\nREBIND = lambda: (N := 'yaml')", 'find_spec(N) is not None'),
            'an assignment in an async def': ("\nN = 'furo'\n\n\nasync def rebind():\n    N = 'yaml'",
                                              'find_spec(N) is not None'),
        }
        yaml = {
            'a runner called as an attribute': ("\nN = 'yaml'\nbuiltins.exec(\"N = 'furo'\", {})",
                                                'find_spec(N) is not None'),
            'an attribute of its name read': ("\nN = 'yaml'\nVALUE = types.SimpleNamespace(N=1).N",
                                              'find_spec(N) is not None'),
            'ast imported twice, given its mode': ("\nimport ast as syntax\nN = 'yaml'\n"
                                                   "tree = ast.parse('1', mode='exec')", 'find_spec(N) is not None'),
        }
        refused = {
            "a lambda's parameter": ("\nN = 'yaml'", "(lambda N='furo': find_spec(N) is not None)()"),
            "a nested class's name": ("\nN = 'yaml'\n\n\ndef has():\n    class Probe:\n        N = 'furo'\n"
                                      '        found = find_spec(N)\n\n    return Probe.found is not None', 'has()'),
            "a nested async def's parameter": ("\nn = 'yaml'\n\n\ndef has():\n    async def inner(n='furo'):\n"
                                               '        return find_spec(n)\n\n    return True', 'has()'),
            **{f"a nested def's {kind}": (nested.format(parameters), 'has()')
               for kind, parameters in (('positional-only parameter', "n='yaml', /"),
                                        ('keyword-only parameter', "*, n='yaml'"), ('*args', '*n'),
                                        ('**kwargs', '**n'))},
            'a := in a default': ("\nN = 'furo'\n\n\ndef rebind(x=(N := 'yaml')):\n    pass",
                                  'find_spec(N) is not None'),
            'a := in a keyword-only default': ("\nN = 'furo'\n\n\ndef rebind(*, x=(N := 'yaml')):\n    pass",
                                               'find_spec(N) is not None'),
            'a := in a decorator': ("\nN = 'furo'\n\n\n@(N := (lambda f: f))\ndef rebind():\n    pass",
                                    'find_spec(N) is not None'),
            'a := in a base': ("\nN = 'furo'\n\n\nclass Rebind((N := object)):\n    pass", 'find_spec(N) is not None'),
            'a := in a keyword': ("\nN = 'furo'\n\n\nclass Rebind(metaclass=(N := type)):\n    pass",
                                  'find_spec(N) is not None'),
            "a := in a class's decorator": ("\nN = 'furo'\n\n\n@(N := (lambda c: c))\nclass Rebind:\n    pass",
                                            'find_spec(N) is not None'),
            "a := in a comprehension's condition": ("\nN = 'furo'\nVALUES = [x for x in 'a' if (N := 'yaml')]",
                                                    'find_spec(N) is not None'),
            'a case {**N}': ("\nN = 'furo'\nmatch {}:\n    case {**N}:\n        pass", 'find_spec(N) is not None'),
            'a positional argument after a *': ("\nARGS = ()\n\n\ndef has(a='wheel', n='yaml'):\n"
                                                '    return find_spec(n) is not None', "has(*ARGS, 'furo')"),
            'an async def beside a probe': ("\n\n\nasync def has():\n    return find_spec('furo') is not None",
                                            "find_spec('wheel') and has()"),
            'a runner given a call other than dict()': ("\nN = 'yaml'\nexec(\"N = 'furo'\", make())",
                                                        'find_spec(N) is not None'),
            "the module's __setattr__ given a dict": ("\nN = 'yaml'\nsys.modules[__name__].__setattr__('N', {})",
                                                      'find_spec(N) is not None'),
            "an element of an attribute's tuple": ("\nCONFIG = types.SimpleNamespace(names=('furo',))",
                                                   'find_spec(CONFIG.names[0]) is not None'),
        }
        for expected, cases in ((frozenset({'furo'}), furo), (frozenset({'yaml'}), yaml), (frozenset(), refused)):
            for label, (header, condition) in cases.items():
                with self.subTest(case=label):
                    self.assertEqual(readings(self, probe + header, condition), (expected,) * 2)

    def test_an_async_method_and_a_class_under_a_statement_are_gated_and_a_path_names_its_module(self) -> None:
        """Their gates are read as any other's, and a module read by path alone is named by it (#319)."""
        module = write_module(self.tmp_path, 'test_async.py', """
            import unittest
            from importlib.util import find_spec


            class Tests(unittest.TestCase):
                @unittest.skipUnless(find_spec('furo') is not None, 'skip')
                async def test_it(self):
                    pass


            if True:
                class Nested(unittest.TestCase):
                    @unittest.skipUnless(find_spec('yaml') is not None, 'skip')
                    def test_it(self):
                        pass
            """)
        self.assertEqual(_dependency_gates.module_gates(module), (
            Gate("find_spec('furo') is not None", module.as_posix(), 7, 'Tests', 'test_it'),
            Gate("find_spec('yaml') is not None", module.as_posix(), 14, 'Nested', 'test_it'),
        ))

    def test_a_negated_probe_is_not_a_requirement(self) -> None:
        """``find_spec('a') and not find_spec('b')`` needs ``a``, and ``b`` absent, as does ``b`` compared ``is None``
        or ``== None`` on either side; a ``not`` over a comparison negates it again, and a probe ordered against
        :data:`None`, or compared with another constant, is read as needed (#319)."""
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
            HAS_ORDERED = importlib.util.find_spec('yaml') > None
            HAS_TRUE = bool(importlib.util.find_spec('yaml')) == True
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module),
                         dict.fromkeys(('HAS_PURE', 'HAS_IS', 'HAS_EQ', 'HAS_LEFT', 'HAS_NOT_IS', 'HAS_NOT_EQ',
                                        'HAS_ORDERED', 'HAS_TRUE'), frozenset({'yaml'})))

    def test_a_helper_reads_under_the_polarity_of_its_call(self) -> None:
        """A helper's body reads as though written in place of its call, so where ``g`` returns ``find_spec('furo')
        is None``, ``not g()`` needs ``furo``, as do ``g()`` compared ``is None`` or ``== None``, a helper calling it
        under a ``not`` or returning ``not g()``, and a ``not`` over a ``lambda``, an early-out guard or a parameter;
        ``g()`` and ``not not g()`` need it absent, as a flag and inline, and ``not g()`` alone is a gate. Which way
        any other comparison turns what it holds is not read, so a probe in one reads as needed whichever it is, as
        ``g() is False`` and ``(find_spec('furo') is None) == 0`` need ``furo`` (#319)."""
        probe = 'from importlib.util import find_spec\n\n\n'
        g = "def g():\n    return find_spec('furo') is None"
        needs = {'yaml', 'furo'}
        cases = {
            (g, 'not g()'): needs,
            (g, 'g() is None'): needs,
            (g, 'g() == None'): needs,
            (g, 'not (g() is not None)'): needs,
            (g, 'g()'): {'yaml'},
            (g, 'not not g()'): {'yaml'},
            (f'{g}\n\n\ndef calls():\n    return g()', 'not calls()'): needs,
            (f'{g}\n\n\ndef negates():\n    return not g()', 'negates()'): needs,
            ("g = lambda: find_spec('furo') is None", 'not g()'): needs,
            ("def g():\n    if find_spec('furo') is not None:\n        return False\n    return True",
             'not g()'): needs,
            ('def g(name):\n    return find_spec(name) is None', "not g('furo')"): needs,
            (g, 'g() is False'): needs,
            (g, 'g() == False'): needs,
            (g, 'g() in (False,)'): needs,
            (g, 'g() is True'): needs,
            ('', "(find_spec('furo') is None) == 0"): needs,
            ('', "not (bool(find_spec('furo')) is False)"): needs,
        }
        for (header, condition), requires in cases.items():
            with self.subTest(header=header, condition=condition):
                self.assertEqual(readings(self, probe + header, f"find_spec('yaml') is not None and {condition}"),
                                 (frozenset(requires),) * 2)
        with self.subTest(condition='not g() alone'):
            self.assertEqual(readings(self, probe + g, 'not g()'), (frozenset({'furo'}),) * 2)

    def test_a_test_whose_polarity_is_not_known_reads_either_way(self) -> None:
        """An early-out guard under a negation reads either way, since ``is None`` tells the falsy value it returns
        from :data:`None`; so do a conditional expression's test, the test of an ``if`` whose arms bind a name the
        helper reads, and the value bound to such a name, as ``ok = find_spec('furo') is None`` then ``return not
        ok`` needs ``furo``. A guard in a helper called plain, an ``if`` whose arms bind nothing read, and a guard
        returning a truthy value read as written (#319)."""
        probe = 'from importlib.util import find_spec\n\n\n'
        guard = "def g():\n    if {test}:\n        return {value}\n    return find_spec('sphinx')"
        cases = {
            (guard.format(test="find_spec('furo') is None or find_spec('jinja2')", value=False), 'g() is None'):
                {'furo', 'jinja2'},
            (guard.format(test="find_spec('furo') is None or find_spec('jinja2')", value=False), 'g() == None'):
                {'furo', 'jinja2'},
            (guard.format(test="find_spec('furo') is None or find_spec('jinja2')", value=False), 'g() in (None,)'):
                {'furo', 'jinja2'},
            (guard.format(test="find_spec('furo') is None or find_spec('jinja2')", value=False), 'g()'):
                {'furo', 'sphinx'},
            (guard.format(test="find_spec('furo') is None and find_spec('jinja2')", value=False), 'not g()'):
                {'furo', 'jinja2'},
            (guard.format(test="not find_spec('furo')", value=False), 'g() is None'): {'furo'},
            (guard.format(test="find_spec('furo') is None", value=False), 'not g()'): {'furo'},
            (guard.format(test="find_spec('furo') is None", value=False), 'g()'): {'furo', 'sphinx'},
            (guard.format(test="find_spec('furo') is None", value=True), 'g() is None'): {'furo'},
            (guard.format(test="find_spec('furo') is None", value=True), 'g()'): {'sphinx'},
            ("def g():\n    if find_spec('furo') is None:\n        return False\n"
             "    if find_spec('jinja2') is None:\n        return False\n    return find_spec('sphinx')",
             'g() is None'):
                {'furo', 'jinja2'},
            ("def g():\n    if find_spec('furo') is None:\n        return False\n    else:\n"
             "        if find_spec('jinja2') is None:\n            return False\n    return find_spec('sphinx')",
             'g() is None'): {'furo', 'jinja2'},
            ("def g():\n    return False if find_spec('furo') is None else find_spec('sphinx') is not None", 'g()'):
                {'furo', 'sphinx'},
            ('', "False if find_spec('furo') is None else True"): {'furo'},
            ('', "True if find_spec('furo') is None else find_spec('jinja2') is not None"): {'furo', 'jinja2'},
            ("def g():\n    if find_spec('furo') is None:\n        ok = False\n    else:\n        ok = True\n"
             '    return ok', 'g()'): {'furo'},
            ("def g():\n    ok = find_spec('furo') is None\n    return not ok", 'g()'): {'furo'},
            ("def g():\n    spec = find_spec('furo')\n    return spec is not None", 'g()'): {'furo'},
            ("def g():\n    if find_spec('furo') is None:\n        unused = False\n    return find_spec('sphinx')",
             'g()'): {'sphinx'},
        }
        for (header, condition), requires in cases.items():
            with self.subTest(header=header, condition=condition):
                self.assertEqual(readings(self, probe + header, f"find_spec('yaml') is not None and ({condition})"),
                                 (frozenset({'yaml', *requires}),) * 2)

    def test_an_if_or_while_under_a_negated_call_reads_its_test_either_way(self) -> None:
        """Under a negated call, which return the negation reads is picked by the test of an ``if`` or ``while`` around
        it, as by a conditional expression's, so that test reads either way: ``not g()`` needs ``furo`` where ``g``
        returns ``find_spec('jinja2')`` if ``find_spec('furo')`` and :data:`True` otherwise. Called plain, the test
        reads as written (#319)."""
        probe = 'from importlib.util import find_spec\n\n\n'
        forms = {
            'an if': "def g():\n    if find_spec('furo'):\n        return find_spec('jinja2')\n    return True",
            'an if with an else': ("def g():\n    if find_spec('furo'):\n        return find_spec('jinja2')\n"
                                   "    else:\n        return True"),
            'a while': "def g():\n    while find_spec('furo'):\n        return find_spec('jinja2')\n    return True",
            'a conditional expression': "def g():\n    return find_spec('jinja2') if find_spec('furo') else True",
        }
        for form, source in forms.items():
            for negation in ('not g()', 'g() is None', 'g() == None', 'g() in (None,)', 'not (g() is not None)'):
                with self.subTest(form=form, gate=negation):
                    self.assertEqual(readings(self, probe + source, f"find_spec('yaml') is not None and {negation}"),
                                     (frozenset({'yaml', 'furo'}),) * 2)
        compound = ("def g():\n    if find_spec('furo') and find_spec('jinja2'):\n        return find_spec('sphinx')\n"
                    "    return True")
        with self.subTest(form='an if testing two probes', gate='not g()'):
            self.assertEqual(readings(self, probe + compound, "find_spec('yaml') is not None and not g()"),
                             (frozenset({'yaml', 'furo', 'jinja2'}),) * 2)
        with self.subTest(form='an if', gate='g()'):
            self.assertEqual(readings(self, probe + forms['an if'], "find_spec('yaml') is not None and g()"),
                             (frozenset({'yaml', 'furo', 'jinja2'}),) * 2)

    def test_a_statement_test_reads_as_written_only_where_its_arm_may_hold_and_the_helper_is_tested_for_truth(
            self) -> None:
        """An ``if``, ``while`` or ``case`` guard picking an arm that may never be the helper's true way may hold
        one way only, which this scan does not tell, so it reads either way: an arm that raises, returns a value
        other than a true constant or one built of probes, as ``not True``, ``bool(0)``, a name or a call, or leaves
        by ``break`` or ``continue``, or one running on into such a way or off the helper's end; and one returning
        probes the gate, a test around or one inside it may already have settled. So does every such test, and a
        ``match`` subject, where the helper is negated or compared with :data:`None`, which an early-out guard
        returning ``False`` does not end, as ``False is not None`` holds (#319)."""
        probe = 'from importlib.util import find_spec\n\n\n'
        cases = {
            ("    if find_spec('sphinx') is None:\n        return not True\n    return find_spec('furo')", 'g()'):
                {'furo', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        raise ImportError\n    return find_spec('furo')", 'g()'):
                {'furo', 'sphinx'},
            ("    while find_spec('sphinx') is None:\n        return not True\n    return find_spec('furo')", 'g()'):
                {'furo', 'sphinx'},
            ("    match 1:\n        case 1 if find_spec('sphinx') is None:\n            return not True\n"
             "    return find_spec('furo')", 'g()'): {'furo', 'sphinx'},
            ("    if find_spec('furo'):\n        return False", 'g() is not None'): {'furo'},
            ("    if find_spec('furo') is None:\n        return 0\n    return find_spec('jinja2')", 'g() is not None'):
                {'furo', 'jinja2'},
            ("    if find_spec('jinja2') is None:\n        if find_spec('furo'):\n            return None\n"
             "        return False\n    return True", 'g() is None'): {'furo', 'jinja2'},
            ("    match 1:\n        case 1 if find_spec('furo'):\n            return find_spec('jinja2')\n"
             "    return True", 'not g()'): {'furo'},
            ("    match find_spec('furo') is None:\n        case True:\n            return False\n"
             "    return find_spec('jinja2')", 'g()'): {'furo', 'jinja2'},
            ("    if find_spec('furo') is None:\n        return find_spec('jinja2') and None\n    return True",
             'g() is not None'): {'furo', 'jinja2'},
            ("    if find_spec('furo') is None:\n        return True\n    return find_spec('jinja2')", 'g()'):
                {'jinja2'},
            ("    if find_spec('sphinx') is None:\n        return bool(0)\n    return find_spec('jinja2')", 'g()'):
                {'jinja2', 'sphinx'},
            ("    while find_spec('sphinx') is None:\n        return bool(0)\n    return find_spec('jinja2')", 'g()'):
                {'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        return NO\n    return find_spec('jinja2')", 'g()'):
                {'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        return never()\n    return find_spec('jinja2')", 'g()'):
                {'jinja2', 'sphinx'},
            ("    if not find_spec('sphinx'):\n        return bool(0)\n    return find_spec('jinja2')", 'g()'):
                {'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        return find_spec('furo') and False\n"
             "    return find_spec('jinja2')", 'g()'): {'furo', 'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        if True:\n            return bool(0)\n"
             "        return bool(0)\n    return find_spec('jinja2')", 'g()'): {'jinja2', 'sphinx'},
            ("    while True:\n        if find_spec('sphinx') is None:\n            break\n"
             "        return find_spec('jinja2')\n    return bool(0)", 'g()'): {'jinja2', 'sphinx'},
            ("    for _ in [1]:\n        if find_spec('sphinx') is None:\n            continue\n"
             "        return find_spec('jinja2')\n    return bool(0)", 'g()'): {'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        x = 1\n    else:\n        return find_spec('jinja2')\n"
             "    return bool(0)", 'g()'): {'jinja2', 'sphinx'},
            ("    while True:\n        if find_spec('sphinx') is None:\n            x = 1\n        else:\n"
             "            return find_spec('jinja2')\n        break\n    return bool(0)", 'g()'): {'jinja2', 'sphinx'},
            ("    if find_spec('furo') is None:\n        pass\n    else:\n        return find_spec('sphinx')", 'g()'):
                {'furo', 'sphinx'},
            ("    if not find_spec('furo'):\n        pass\n    else:\n        return find_spec('sphinx')", 'g()'):
                {'furo', 'sphinx'},
            ("    if find_spec('furo') is None:\n        pass\n    elif find_spec('jinja2'):\n        return True\n"
             "    else:\n        return find_spec('sphinx')", 'g()'): {'furo', 'jinja2', 'sphinx'},
            ("    for _ in [0]:\n        if find_spec('furo') is None:\n            pass\n        else:\n"
             "            return find_spec('sphinx')", 'g()'): {'furo', 'sphinx'},
            ("    try:\n        if find_spec('furo') is None:\n            pass\n        else:\n"
             "            return find_spec('sphinx')\n    except ImportError:\n        pass", 'g()'):
                {'furo', 'sphinx'},
            ("    if find_spec('furo'):\n        if find_spec('sphinx') is None:\n"
             "            return find_spec('furo') is None\n        return find_spec('jinja2')\n    return bool(0)",
             'g()'): {'furo', 'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        if find_spec('furo'):\n"
             "            return find_spec('jinja2')\n        return bool(0)\n    return find_spec('jinja2')",
             "find_spec('furo') is None and g()"): {'furo', 'jinja2', 'sphinx'},
            ("    for _ in [0]:\n        if find_spec('sphinx') is None:\n            if NO:\n"
             "                return True\n            break\n        return find_spec('jinja2')\n    return bool(0)",
             'g()'): {'jinja2', 'sphinx'},
            ("    for _ in [0]:\n        if find_spec('sphinx') is None:\n            if find_spec('furo'):\n"
             "                return find_spec('jinja2')\n            break\n        return True\n    return None",
             'g()'): {'furo', 'jinja2', 'sphinx'},
            ("    if find_spec('sphinx') is None:\n        return find_spec('furo')\n    return find_spec('jinja2')",
             "find_spec('furo') is None and g()"): {'furo', 'jinja2', 'sphinx'},
        }
        helpers = 'NO = False\n\n\ndef never():\n    return False\n\n\n'
        for (body, gate), requires in cases.items():
            with self.subTest(body=body, gate=gate):
                gated = f"find_spec('yaml') is not None and {gate}"
                self.assertEqual(readings(self, f'{probe}{helpers}def g():\n{body}', gated),
                                 (frozenset({'yaml', *requires}),) * 2)

    def test_an_and_or_or_compared_with_none_reads_each_operand_either_way_unless_none_wherever_false(self) -> None:
        """A probe is :data:`None` wherever it is false, so a comparison with :data:`None` turns it as ``not`` does;
        an ``and`` or ``or`` is whichever operand settles it, and ``find_spec('furo') is not None and
        find_spec('jinja2')`` is ``False`` without furo, not :data:`None`, so ``g() is None`` needs ``furo`` there. A
        chain compared with :data:`None`, through a helper's return or inline, so reads each operand either way,
        unless it is :data:`None` wherever false: an ``and`` of probes, or an ``or`` whose last operand is one
        (#319)."""
        probe = 'from importlib.util import find_spec\n\n\n'
        leaky = "find_spec('furo') is not None and find_spec('jinja2')"
        cases = {
            (leaky, 'g() is None'): {'furo', 'jinja2'},
            (leaky, 'g() == None'): {'furo', 'jinja2'},
            (leaky, 'g() in (None,)'): {'furo', 'jinja2'},
            (leaky, 'None in [g()]'): {'furo', 'jinja2'},
            (leaky, 'not (g() is not None)'): {'furo', 'jinja2'},
            ("bool(find_spec('furo')) and find_spec('jinja2')", 'g() is None'): {'furo', 'jinja2'},
            ("find_spec('furo') is not None and (find_spec('jinja2') or find_spec('sphinx'))", 'g() is None'):
                {'furo', 'jinja2', 'sphinx'},
            (leaky, 'not g()'): set(),
            (leaky, 'g()'): {'furo', 'jinja2'},
            ("find_spec('furo') or find_spec('jinja2')", 'g() is None'): set(),
            ("find_spec('jinja2') or None", 'g() is None'): set(),
            ("find_spec('furo') and find_spec('jinja2')", 'g() is None'): set(),
            ("find_spec('furo') is None or find_spec('jinja2')", 'g() is None'): {'furo'},
            ("(find_spec('furo') is not None and find_spec('jinja2')) or find_spec('sphinx')", 'g() is None'): set(),
        }
        for (returned, gate), requires in cases.items():
            with self.subTest(returned=returned, gate=gate):
                self.assertEqual(readings(self, f'{probe}def g():\n    return {returned}',
                                          f"find_spec('yaml') is not None and {gate}"),
                                 (frozenset({'yaml', *requires}),) * 2)
        inline = {
            f'({leaky}) is None': {'furo', 'jinja2'},
            f'not (({leaky}) is not None)': {'furo', 'jinja2'},
            "(find_spec('furo') or find_spec('jinja2')) is None": set(),
            f'(not ({leaky})) is not None': set(),
        }
        for gate, requires in inline.items():
            with self.subTest(gate=gate):
                self.assertEqual(readings(self, probe, f"find_spec('yaml') is not None and {gate}"),
                                 (frozenset({'yaml', *requires}),) * 2)

    def test_a_probe_in_a_container_of_none_alone_reads_as_compared_with_it(self) -> None:
        """``x in (None,)`` is ``x is None``, as ``None in (x,)`` is, and with a list, a set or a dict's one key in
        place of the tuple; the ``not in`` forms are ``x is not None``. So each condition here needs ``yaml`` and
        ``_yaml`` absent, as a flag and inline. A container holding anything but :data:`None` alone, or a ``*`` or
        ``**`` entry that may stand for any number, is no comparison with it, and its probes read as needed (#319)."""
        header = 'from importlib.util import find_spec'
        for shape in ('(<x>,)', '[<x>]', '{<x>}', '{<x>: 0}'):
            # The probe tested in a container of None, and None in a container of the probe.
            for form in (f"<probe> <op> {shape.replace('<x>', 'None')}",
                         f"None <op> {shape.replace('<x>', '<probe>')}"):
                present, absent = (form.replace('<probe>', f'find_spec({module!r})') for module in ('yaml', '_yaml'))
                plain = f"{present.replace('<op>', 'not in')} and {absent.replace('<op>', 'in')}"
                negated = f"not ({present.replace('<op>', 'in')}) and not ({absent.replace('<op>', 'not in')})"
                for condition in (plain, negated):
                    with self.subTest(condition=condition):
                        self.assertEqual(readings(self, header, condition), (frozenset({'yaml'}),) * 2)

        for condition, requires in {
            "find_spec('yaml') in (None, False)": {'yaml'},
            "None in (find_spec('yaml'), find_spec('furo'))": {'yaml', 'furo'},
            "find_spec('yaml') in {None: 0, False: 1}": {'yaml'},
            "find_spec('yaml') in (*(None,),)": {'yaml'},
            "find_spec('yaml') in {**{None: 0}}": {'yaml'},
            "find_spec('yaml') in ()": {'yaml'},
            "None in (*[find_spec('yaml')],)": {'yaml'},
            "None in {**{find_spec('yaml'): 0}}": {'yaml'},
        }.items():
            with self.subTest(condition=condition):
                self.assertEqual(readings(self, header, condition), (frozenset(requires),) * 2)

    def test_a_probe_called_through_a_name_bound_only_to_one_is_read(self) -> None:
        """``find_spec`` or ``import_module`` imported ``as`` another name, or assigned to one, plain, annotated,
        unpacked or with ``:=``, from an attribute or a ``getattr`` naming it, at module level or in a helper, or
        through a chain of such names, probes as the name itself does, as a flag and inline; a module bound any way
        ``import`` allows already reached it as an attribute. A name rebound to anything else anywhere in the module
        is no probe, and one rebound to a ``class`` a call this scan cannot follow, so the gate requires nothing
        (#319)."""
        reached = {
            ('import importlib.util as iu', "iu.find_spec('yaml') is not None"): {'yaml'},
            ('from importlib import util', "util.find_spec('yaml') is not None"): {'yaml'},
            ('import importlib as il', "il.util.find_spec('yaml') is not None and bool(il.import_module('furo'))"):
                {'yaml', 'furo'},
            ('import importlib.util\nu = importlib.util', "u.find_spec('yaml') is not None"): {'yaml'},
        }
        aliases = {
            ('from importlib.util import find_spec as fs', "fs('yaml') is not None"): {'yaml'},
            ('from importlib import import_module as im', "bool(im('yaml'))"): {'yaml'},
            ('import importlib.util\nfs = importlib.util.find_spec', "fs('yaml') is not None"): {'yaml'},
            ('import importlib\nim = importlib.import_module', "bool(im('yaml'))"): {'yaml'},
            ('import importlib as il\nfs = il.util.find_spec', "fs('yaml') is not None"): {'yaml'},
            ('from importlib.util import find_spec as fs\nprobe = fs', "probe('yaml') is not None"): {'yaml'},
            ("import importlib.util\nfs: 'object' = importlib.util.find_spec", "fs('yaml') is not None"): {'yaml'},
            ('import importlib, importlib.util\nfs, [im] = importlib.util.find_spec, [importlib.import_module]',
             "fs('yaml') is not None and bool(im('furo'))"): {'yaml', 'furo'},
            ('import importlib.util\nif (fs := importlib.util.find_spec):\n    pass',
             "fs('yaml') is not None"): {'yaml'},
            ('import importlib.util', "(fs := importlib.util.find_spec)('yaml') is not None"): {'yaml'},
            ('import importlib.util', "getattr(importlib.util, 'find_spec')('yaml') is not None"): {'yaml'},
            ("import importlib\nim = getattr(importlib, 'import_module')", "bool(im('yaml'))"): {'yaml'},
            ('import importlib.util\n\n\ndef _has():\n    fs = importlib.util.find_spec\n'
             "    return fs('yaml') is not None", '_has()'): {'yaml'},
            ('def _has():\n    from importlib.util import find_spec as fs\n'
             "    return fs('yaml') is not None", '_has()'): {'yaml'},
        }
        for (header, condition), requires in {**reached, **aliases}.items():
            with self.subTest(header=header, condition=condition):
                self.assertEqual(readings(self, header, condition), (frozenset(requires),) * 2)

        rebound = (
            'import importlib.util\nimport shutil\nfs = importlib.util.find_spec\nfs = shutil.which',
            'import shutil\nfrom importlib.util import find_spec as fs\nfor fs in (shutil.which,):\n    pass',
            'from importlib.util import find_spec as fs\ndel fs',
            'from importlib.util import find_spec as fs\n\n\ndef other(fs):\n    return fs',
            'import importlib.util\nfs, other = importlib.util.find_spec, *[print]',
            "import importlib\nfs = getattr(importlib, 'reload')",
        )
        for header in rebound:
            with self.subTest(header=header):
                self.assertEqual(readings(self, header, "fs('yaml') is not None"), (frozenset(), None))
        header = 'from importlib.util import find_spec as fs\n\n\nclass fs:\n    pass'
        self.assertEqual(readings(self, header, "fs('yaml') is not None"), (frozenset(),) * 2)

    def test_a_name_bound_once_and_only_to_a_lambda_is_a_helper(self) -> None:
        """Its call contributes its string arguments and what its body probes, as a ``def``'s does, as a flag and
        inline. A name bound to a ``lambda`` and to anything else is no helper either, and its call, which this scan
        cannot follow, leaves the gate requiring nothing; a name bound to anything else alone, or to a ``lambda``
        inside a function, is no probe (#319)."""
        helpers = {
            ('from importlib.util import find_spec\nfs = lambda n: find_spec(n) is not None', "fs('yaml')"): {'yaml'},
            ("from importlib.util import find_spec\nhas = lambda: find_spec('yaml') is not None", 'has()'): {'yaml'},
            ("import importlib.util\nfs: 'object' = lambda n: importlib.util.find_spec(n) is not None",
             "fs('yaml')"): {'yaml'},
            ('from importlib.util import find_spec\nboth = lambda a, b: bool(find_spec(a)) and bool(find_spec(b))',
             "both('yaml', 'furo')"): {'yaml', 'furo'},
            ("from importlib.util import find_spec\nfs = lambda n: find_spec(n) is not None\nhas = lambda: fs('yaml')",
             'has()'): {'yaml'},
        }
        for (header, condition), requires in helpers.items():
            with self.subTest(header=header, condition=condition):
                self.assertEqual(readings(self, header, condition), (frozenset(requires),) * 2)

        rebound = (
            'from importlib.util import find_spec\nfs = lambda n: find_spec(n) is not None\nfs = print',
            'from importlib.util import find_spec\nfs = lambda n: find_spec(n) is not None\nfs = lambda n: True',
        )
        for header in rebound:
            with self.subTest(header=header):
                self.assertEqual(readings(self, header, "fs('yaml')"), (frozenset(),) * 2)

        others = (
            'from importlib.util import find_spec\n\n\ndef _make():\n    fs = lambda n: find_spec(n) is not None\n'
            '    return fs',
            'import shutil\nfs = shutil.which',
        )
        for header in others:
            with self.subTest(header=header):
                self.assertEqual(readings(self, header, "fs('yaml')"), (frozenset(), None))

    def test_an_early_out_guard_in_a_helper_reads_as_its_negation(self) -> None:
        """A helper runs past ``if T: return False`` only where ``T`` is false, so the guard reads as ``not T``: one
        opening with ``if find_spec('furo') is None: return False`` requires ``furo``, and one returning early where
        ``furo`` is found needs it absent. A return of a falsy constant or an empty tuple, list or dict, or a bare
        ``return``, is an early-out (#319)."""
        guards = {
            "find_spec('furo') is None": True,
            "find_spec('furo') == None": True,
            "None is find_spec('furo')": True,
            "None == find_spec('furo')": True,
            "not find_spec('furo')": True,
            "not (find_spec('furo') is not None)": True,
            "find_spec('furo') is not None": False,
            "find_spec('furo') != None": False,
            "None is not find_spec('furo')": False,
            "not (find_spec('furo') is None)": False,
            "find_spec('furo')": False,
        }
        returns = ('return False', 'return None', 'return 0', "return ''", 'return', 'return ()', 'return []',
                   'return {}')
        for guard, needs_furo in guards.items():
            for value in returns if guard == "find_spec('furo') is None" else ('return False',):
                with self.subTest(guard=guard, returns=value):
                    module = write_module(self.tmp_path, 'test_guarded.py', f"""
                        from importlib.util import find_spec


                        def _has_furo():
                            if {guard}:
                                {value}
                            return find_spec('sphinx') is not None


                        HAS_FURO = _has_furo()
                        """)
                    self.assertEqual(_dependency_gates.module_flag_requirements(module),
                                     {'HAS_FURO': frozenset({'furo', 'sphinx'} if needs_furo else {'sphinx'})})

    def test_an_early_out_guards_body_ends_the_helper_falsy_on_every_path(self) -> None:
        """A guard's body is an early-out where every way through it ends in a falsy return: statements running on to
        one, an inner ``if`` whose branches both end so, or a loop it breaks out of or continues, a ``return`` in a
        nested ``def`` being no return of the helper's. A truthy return anywhere in it, a ``raise``, a way that runs
        on past it, a non-empty tuple, list or dict returned, or a ``return`` only in a nested ``def`` or ``lambda``
        is none, and the guard reads as written, but for a body that only raises or returns false, which is never the
        helper's true way, so its test reads either way; the body of an early-out, which ends the helper, is not read
        (#319)."""
        helper = textwrap.dedent("""
            import warnings
            from importlib.util import find_spec


            def _has_furo():
                if find_spec('furo') is None:
            {body}
                return find_spec('sphinx') is not None


            HAS_FURO = _has_furo()
            """)
        bodies = {
            'statements running on to a return': ("warnings.warn('no furo')\nreturn False", True),
            'statements running on to a bare return': ("warnings.warn('no furo')\nreturn", True),
            'an inner if whose branches both return': ("if find_spec('jinja2') is None:\n    return None\n"
                                                       'else:\n    return 0', True),
            'an inner if returning, then a return': ("if find_spec('jinja2') is None:\n    return None\n"
                                                     'return False', True),
            'a loop broken out of, then a return': ("for name in ('furo', 'sphinx'):\n    break\nreturn False", True),
            'a loop continued, then a return': ('while warnings.filters:\n    continue\nreturn False', True),
            'a def returning truthy, then a return': ('def fallback():\n    return True\nreturn False', True),
            'pass': ('pass', False),
            'a statement running on': ("warnings.warn('no furo')", False),
            'an inner if running on': ('if warnings.filters:\n    return False', False),
            'an inner if whose else runs on': ('if warnings.filters:\n    return False\nelse:\n    pass', False),
            'a truthy return on one way': ('if warnings.filters:\n    return True\nreturn False', False),
            'a truthy return': ("warnings.warn('no furo')\nreturn True", False),
            'a return of a non-empty tuple': ('return (False,)', False),
            'a return of a non-empty list': ('return [None]', False),
            'a return of a non-empty dict': ('return {0: 0}', False),
            'a raise': ("raise ImportError('no furo')", True),
            'a raise on one way': ("if warnings.filters:\n    raise ImportError('no furo')\nreturn False", True),
            'a truthy return in a loop': ("for name in ('furo', 'sphinx'):\n    warnings.warn(name)\n"
                                          '    return True\nreturn False', False),
            'an inner if whose else alone returns': ('if warnings.filters:\n    pass\nelse:\n    return False', False),
            'a return only in a def': ('def fallback():\n    return False', False),
            'a return only in a lambda': ('fallback = lambda: False', False),
        }
        for label, (body, early) in bodies.items():
            with self.subTest(body=label):
                module = write_module(self.tmp_path, 'test_guarded.py',
                                      helper.format(body=textwrap.indent(body, ' ' * 8)))
                self.assertEqual(_dependency_gates.module_flag_requirements(module),
                                 {'HAS_FURO': frozenset({'furo', 'sphinx'} if early else {'sphinx'})})

    def test_an_early_out_guards_else_reads_as_it_stands_and_no_other_if_is_one(self) -> None:
        """The ``else`` of ``if T: return False`` runs where ``T`` is false and reads as written, so an ``elif`` guard
        is one too; an ``if`` returning anything but a falsy value, or breaking out of or continuing a loop around it,
        a loop's ``else`` included, is no early-out, its test read as written (#319)."""
        module = write_module(self.tmp_path, 'test_guarded.py', """
            from importlib.util import find_spec


            def _otherwise():
                if find_spec('furo') is None:
                    return False
                else:
                    return find_spec('sphinx') is not None and find_spec('_yaml') is None


            def _chained():
                if find_spec('furo') is None:
                    return False
                elif find_spec('jinja2') is None:
                    return False
                return True


            def _absent():
                if find_spec('furo') is None:
                    return True
                return False


            def _computed():
                if find_spec('furo') is None:
                    return find_spec('jinja2') is not None
                return False


            def _broken():
                for _ in range(1):
                    if find_spec('furo') is None:
                        if find_spec('jinja2') is None:
                            break
                        return False
                    return True
                return find_spec('sphinx') is not None


            def _continued():
                for _ in range(1):
                    if find_spec('furo') is None:
                        if find_spec('jinja2') is None:
                            continue
                        return False
                    return True
                return find_spec('sphinx') is not None


            def _broken_in_else():
                for _ in range(1):
                    if find_spec('furo') is None:
                        for _ in ():
                            pass
                        else:
                            break
                        return False
                    return True
                return find_spec('sphinx') is not None


            HAS_OTHERWISE = _otherwise()
            HAS_CHAINED = _chained()
            HAS_ABSENT = _absent()
            HAS_COMPUTED = _computed()
            HAS_BROKEN = _broken()
            HAS_CONTINUED = _continued()
            HAS_BROKEN_IN_ELSE = _broken_in_else()
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module), {
            'HAS_OTHERWISE': frozenset({'furo', 'sphinx'}),
            'HAS_CHAINED': frozenset({'furo', 'jinja2'}),
            'HAS_ABSENT': frozenset(),
            'HAS_COMPUTED': frozenset({'jinja2'}),
            'HAS_BROKEN': frozenset({'furo', 'jinja2', 'sphinx'}),
            'HAS_CONTINUED': frozenset({'furo', 'jinja2', 'sphinx'}),
            'HAS_BROKEN_IN_ELSE': frozenset({'furo', 'sphinx'}),
        })

    def test_a_flag_that_asks_about_something_pip_cannot_install_requires_nothing(self) -> None:
        """Which :data:`~tests._dependency_gates.NON_DISTRIBUTION_FLAGS` must then name, a ``shutil.which`` or
        ``os.name`` flag among them; the same condition written inline is no gate the scan sees."""
        module = write_module(self.tmp_path, 'test_bash.py', """
            import os
            import shutil
            import unittest

            HAS_BASH = shutil.which('bash') is not None
            HAS_POSIX = os.name == 'posix'


            @unittest.skipUnless(HAS_BASH, 'no bash')
            class Flagged(unittest.TestCase):
                @unittest.skipUnless(HAS_POSIX, 'not POSIX')
                def test_it(self):
                    pass


            @unittest.skipUnless(shutil.which('bash') is not None, 'no bash')
            class Inline(unittest.TestCase):
                @unittest.skipUnless(os.name == 'posix', 'not POSIX')
                def test_it(self):
                    pass
            """)
        self.assertEqual(_dependency_gates.module_flag_requirements(module),
                         {'HAS_BASH': frozenset(), 'HAS_POSIX': frozenset()})
        self.assertEqual(_dependency_gates.module_inline_requirements(module), {})
        self.assertEqual({gate.flag for gate in _dependency_gates.module_gates(module)}, {'HAS_BASH', 'HAS_POSIX'})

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

    def test_a_flag_imported_by_name_resolves_through_the_import(self) -> None:
        """``from tests._helpers import HAS_YAML`` gates on the flag ``_helpers`` defines, so a job without
        its extra is a gap."""
        suite(self, {'_helpers.py': SHAPES['_helpers.py'], 'test_named.py': """
            import unittest

            from tests._helpers import HAS_YAML


            @unittest.skipUnless(HAS_YAML, 'no PyYAML')
            class Named(unittest.TestCase):
                pass
            """})
        (gate,) = _dependency_gates.gated_scopes()
        self.assertEqual((gate.module, gate.flag, gate.via), ('tests/test_named.py', 'HAS_YAML', None))
        self.assertEqual(_dependency_gates.flag_requirements()[('tests/test_named.py', 'HAS_YAML')],
                         frozenset({'yaml'}))
        gaps = _dependency_gates.dependency_gate_gaps(one_job(self, 'docs'))
        self.assertEqual({gap.flag: gap.missing for gap in gaps}, {'HAS_YAML': ('yaml',)})

    def test_a_skip_unless_by_another_name_gates_and_one_reached_otherwise_is_refused(self) -> None:
        """``skipUnless`` called as a decorator by a name bound only to it, as ``unittest.case.skipUnless`` or
        through a ``getattr`` of a name spelt, gates as ``unittest.skipUnless`` does; reached any other way, through
        ``functools.partial``, called in place of ``@``, returned by a helper, on a nested ``def``, as an element of
        a display, by a name bound to it and to another, by a name an import binds to it that the module binds again
        anywhere, by an ``except``, a parameter, a loop, a class attribute or an import in a ``def``, read anywhere,
        by such a name off what holds it, a class or one deriving from it, or in a module of ``tests`` pytest does
        not collect, it is refused, naming its line, since a gate made so is read nowhere; a
        name a class body binds to it decorating a method there gates. Other decorators, and the name in a string,
        are no gate (#319)."""
        header = ("import functools\nimport unittest\nimport unittest.case\nfrom importlib.util import find_spec\n"
                  "HAS_X = find_spec('furo') is not None\n\n\n")
        test = '(unittest.TestCase):\n    def test_a(self):\n        pass\n'
        imported = 'from unittest import skipUnless as su\n\n\n'
        gated = {
            'an alias by assignment': f"skip_unless = unittest.skipUnless\n\n\n@skip_unless(HAS_X, 'r')\nclass A{test}",
            'an alias by import-as': f"from unittest import skipUnless as su\n\n\n@su(HAS_X, 'r')\nclass A{test}",
            'unittest.case.skipUnless': f"@unittest.case.skipUnless(HAS_X, 'r')\nclass A{test}",
            'getattr of a name spelt': f"@getattr(unittest, 'skip' + 'Unless')(HAS_X, 'r')\nclass A{test}",
            'an alias on a method': ("su = unittest.skipUnless\n\n\nclass A(unittest.TestCase):\n"
                                     "    @su(HAS_X, 'r')\n    def test_a(self):\n        pass\n"),
            'an alias in a class body on its method': (
                "class A(unittest.TestCase):\n    su = unittest.skipUnless\n\n"
                "    @su(HAS_X, 'r')\n    def test_a(self):\n        pass\n"),
        }
        for label, body in gated.items():
            with self.subTest(case=label):
                suite(self, {'test_read.py': header + body})
                self.assertEqual([gate.flag for gate in _dependency_gates.gated_scopes()], ['HAS_X'])
        refused = {
            'functools.partial': (
                {}, f"needs_x = functools.partial(unittest.skipUnless, HAS_X)\n\n\n@needs_x('r')\nclass A{test}",
                'tests/test_read.py:8'),
            'called in place of @': ({}, f"class A{test}\n\nA = unittest.skipUnless(HAS_X, 'r')(A)\n",
                                     'tests/test_read.py:13'),
            'returned by a helper': (
                {}, f"def needs(flag):\n    return unittest.skipUnless(flag, 'r')\n\n\n@needs(HAS_X)\nclass A{test}",
                'tests/test_read.py:9'),
            'on a nested def': ({}, "class A(unittest.TestCase):\n    def test_a(self):\n"
                                    "        @unittest.skipUnless(HAS_X, 'r')\n        def inner():\n            pass\n"
                                    "        inner()\n", 'tests/test_read.py:10'),
            'a name bound to it and to another': (
                {}, f"su = unittest.skipUnless\nsu = unittest.skipIf\n\n\n@su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:8'),
            'an element of a display': ({}, f"@[unittest.skipUnless][0](HAS_X, 'r')\nclass A{test}",
                                        'tests/test_read.py:8'),
            'a name an import binds, bound again by an except': (
                {}, "try:\n    from unittest import skipUnless as su\nexcept ImportError:\n    su = None\n\n\n"
                    f"@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name an import binds, bound again by a parameter': (
                {}, f"{imported}def f(su):\n    return su\n\n\n@su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:15'),
            'a name an import binds, bound again by a loop': (
                {}, f"{imported}for su in ():\n    pass\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:15'),
            'a name an import binds, bound again by a class attribute': (
                {}, f"{imported}class K:\n    su = 1\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:15'),
            'a name an import binds, bound again by an except as': (
                {}, f"{imported}try:\n    pass\nexcept Exception as su:\n    pass\n\n\n"
                    f"@su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:17'),
            'a name an import binds, bound again by an import in a def': (
                {}, f"{imported}def g():\n    import os as su\n    return su\n\n\n@su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:16'),
            'a name an import from unittest.case binds, bound again by an except': (
                {}, "try:\n    from unittest.case import skipUnless as su\nexcept ImportError:\n    su = None\n\n\n"
                    f"@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name an import binds, globals() binding it again': (
                {}, f"{imported}globals()['su'] = len\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name an import binds, setattr on the module binding it again': (
                {}, f"{imported}import sys\nsetattr(sys.modules[__name__], 'su', len)\n\n\n"
                    f"@su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:15'),
            'a name an import binds, an exec binding it again': (
                {}, f"{imported}exec('su = len')\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name an import binds, vars() binding it again': (
                {}, f"{imported}vars()['su'] = len\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name an import binds, a string target binding it again': (
                {}, f"{imported}from unittest import mock\nmock.patch('tests.test_read.su', len).start()\n\n\n"
                    f"@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:15'),
            'a name an import binds, a star import binding it again': (
                {'other.py': 'def su(c, r):\n    return lambda o: o\n'},
                f"{imported}from tests.other import *\n\n\n@su(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:14'),
            'a name a class holds, off the class': (
                {}, f"class H:\n    su = unittest.skipUnless\n\n\n@H.su(HAS_X, 'r')\nclass A{test}",
                'tests/test_read.py:12'),
            'a name a class holds, off one deriving from it by getattr with a default': (
                {}, f"class H:\n    su = unittest.skipUnless\n\n\nclass G(H):\n    pass\n\n\n"
                    f"@getattr(G, 'su', None)(HAS_X, 'r')\nclass A{test}", 'tests/test_read.py:16'),
            'a helper of a module not collected': (
                {'_helpers.py': "import unittest\n\n\ndef needs(flag):\n    return unittest.skipUnless(flag, 'r')\n"},
                f"from tests._helpers import needs\n\n\n@needs(HAS_X)\nclass A{test}", 'tests/_helpers.py:5'),
            'a base class in a module not collected': (
                {'_base.py': "import unittest\nfrom importlib.util import find_spec\n\n\n"
                             "@unittest.skipUnless(find_spec('furo') is not None, 'r')\n"
                             "class Base(unittest.TestCase):\n    pass\n"},
                "from tests._base import Base\n\n\nclass A(Base):\n    def test_a(self):\n        pass\n",
                'tests/_base.py:5'),
        }
        for label, (files, body, where) in refused.items():
            with self.subTest(case=label):
                suite(self, {**files, 'test_read.py': header + body})
                with self.assertRaisesRegex(AssertionError, f'^{where} reaches skipUnless'):
                    _dependency_gates.gated_scopes()
        # A relative import of a module of this repository binding a skipUnless of its own makes no gate.
        suite(self, {'unittest.py': 'def skipUnless(c, r):\n    return lambda o: o\n',
                     'test_read.py': header + "from .unittest import skipUnless as su\nsu = su\n\n\n@su(HAS_X, 'r')\n"
                                              f"class A{test}"})
        self.assertEqual(_dependency_gates.gated_scopes(), ())
        suite(self, {'test_read.py': header + "X = 'skipUnless'\n\n\n@functools.lru_cache(maxsize=None)\ndef f():\n"
                                              f"    return 1\n\n\n@unittest.expectedFailure\nclass A{test}"})
        self.assertEqual(_dependency_gates.gated_scopes(), ())

    def test_a_flag_or_its_module_imported_twice_resolves_through_neither(self) -> None:
        """Which of two imports a gate sees is not followed, so a flag imported by name from two modules, or the module
        it is read through bound to two, resolves to nothing; only an import without ``as`` is read, so a flag imported
        ``as`` any name, itself included, does too, and
        :meth:`DependencyGateCoverageTests.test_every_gated_flag_is_classified` refuses each (#319)."""
        helper = 'import importlib.util\n\nHAS_X = importlib.util.find_spec({!r}) is not None\n'
        gated = """
            import unittest

            {imports}


            @unittest.skipUnless({flag}, 'skip')
            class Tests(unittest.TestCase):
                pass
            """
        cases = {
            'a flag by name': ('from tests._one import HAS_X\nfrom tests._two import HAS_X', 'HAS_X'),
            'the module it is read through': ('from tests import _one as helpers\nfrom tests import _two as helpers',
                                              'helpers.HAS_X'),
            'a flag as another name from one module and as itself from another': (
                'from tests._one import HAS_X as HAS_Y\nfrom tests._two import HAS_X as HAS_X', 'HAS_X'),
        }
        for label, (imports, flag) in cases.items():
            with self.subTest(case=label):
                suite(self, {'_one.py': helper.format('yaml'), '_two.py': helper.format('furo'),
                             'test_twice.py': gated.format(imports=imports.replace('\n', '\n            '),
                                                           flag=flag)})
                (gate,) = _dependency_gates.gated_scopes()
                self.assertEqual(gate.flag, 'HAS_X')
                self.assertNotIn(('tests/test_twice.py', 'HAS_X'), _dependency_gates.flag_requirements())

    def test_a_flag_or_its_module_imported_relatively_resolves_through_neither(self) -> None:
        """A relative import is not read against its package, so a flag imported relatively by name, or the module it
        is read through imported so, resolves to nothing, even where a module of :file:`tests` has the path the import
        would have from the root, which :meth:`DependencyGateCoverageTests.test_every_gated_flag_is_classified`
        refuses (#550)."""
        helper = 'import importlib.util\n\nHAS_X = importlib.util.find_spec({!r}) is not None\n'
        gated = ("import unittest\n{imports}\n\n\n@unittest.skipUnless({flag}, 'skip')\n"
                 'class Tests(unittest.TestCase):\n    pass\n')
        for imports, flag in (('from .tests._h import HAS_X', 'HAS_X'), ('from .tests import _h', '_h.HAS_X')):
            with self.subTest(imports=imports):
                suite(self, {'_h.py': helper.format('furo'), 'project/tests/__init__.py': '',
                             'project/tests/_h.py': helper.format('yaml'),
                             'project/test_x.py': gated.format(imports=imports, flag=flag)})
                self.assertNotIn(('tests/project/test_x.py', 'HAS_X'), _dependency_gates.flag_requirements())

    def test_a_flag_read_through_a_package_resolves_through_its_init(self) -> None:
        """``from tests import _pkg`` binds the package, so ``_pkg.HAS_X`` resolves through
        :file:`tests/_pkg/__init__.py`."""
        helper = "import importlib.util\n\nHAS_X = importlib.util.find_spec('yaml') is not None\n"
        gated = ("import unittest\nfrom tests import _pkg\n\n\n@unittest.skipUnless(_pkg.HAS_X, 'skip')\n"
                 'class Tests(unittest.TestCase):\n    pass\n')
        suite(self, {'_pkg/__init__.py': helper, 'test_x.py': gated})
        self.assertEqual(_dependency_gates.flag_requirements()[('tests/test_x.py', 'HAS_X')], frozenset({'yaml'}))

    def test_a_flag_or_its_module_patched_on_the_gating_module_resolves_through_neither(self) -> None:
        """A flag imported by name, or the module it is read through, that :mod:`unittest.mock` patches on the module
        holding the gate is not what the import binds, so it resolves to nothing; a patch of the module it is
        imported from rebinds nothing the gate reads (#319)."""
        helper = "import importlib.util\n\nHAS_X = importlib.util.find_spec('yaml') is not None\n"
        gated = ('import unittest\nfrom unittest import mock\n\n{imports}\n\nmock.patch({target!r}, None).start()\n\n\n'
                 "@unittest.skipUnless({flag}, 'skip')\nclass Tests(unittest.TestCase):\n    pass\n")
        cases = {
            'a flag by name': ('from tests._one import HAS_X', 'HAS_X', 'tests.test_patched.HAS_X', False),
            'the module it is read through': ('from tests import _one', '_one.HAS_X', 'tests.test_patched._one', False),
            'a flag patched where it is defined': ('from tests._one import HAS_X', 'HAS_X', 'tests._one.HAS_X', True),
        }
        for label, (imports, flag, target, resolves) in cases.items():
            with self.subTest(case=label):
                suite(self, {'_one.py': helper,
                             'test_patched.py': gated.format(imports=imports, target=target, flag=flag)})
                requirements = _dependency_gates.flag_requirements()
                self.assertEqual(requirements.get(('tests/test_patched.py', 'HAS_X')),
                                 frozenset({'yaml'}) if resolves else None)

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

    def test_a_condition_passed_by_keyword_is_read_and_one_unpacked_is_refused(self) -> None:
        """``skipUnless(condition=...)`` gates as a condition passed first does; one passed through ``*`` or ``**``
        cannot be read, so the scan refuses it and reads no inline gate from it (#319)."""
        module = write_module(self.tmp_path, 'test_keyword.py', """
            import importlib.util
            import unittest


            class Tests(unittest.TestCase):
                @unittest.skipUnless(reason='no furo', condition=importlib.util.find_spec('furo') is not None)
                def test_a(self):
                    pass
            """)
        self.assertEqual([(gate.flag, gate.func_name) for gate in _dependency_gates.module_gates(module)],
                         [(INLINE, 'test_a')])
        self.assertEqual(_dependency_gates.module_inline_requirements(module), {INLINE: frozenset({'furo'})})

        for arguments in ('*ARGUMENTS', '**OPTIONS'):
            with self.subTest(arguments=arguments):
                module = write_module(self.tmp_path, 'test_unpacked.py', f"""
                    import unittest


                    @unittest.skipUnless({arguments})
                    class Tests(unittest.TestCase):
                        pass
                    """)
                with self.assertRaisesRegex(AssertionError, r'^test_unpacked\.py:5 gives skipUnless no condition'):
                    _dependency_gates.module_gates(module, 'test_unpacked.py')
                self.assertEqual(_dependency_gates.module_inline_requirements(module), {})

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

    def test_an_or_reads_its_later_side_where_the_earlier_is_false(self) -> None:
        """``find_spec('furo') or g()`` reaches ``g()`` only without furo, so a ``g`` returning ``find_spec('furo')``
        past a test is never true by that way, and the test reads either way there (#319)."""
        module = write_module(self.tmp_path, 'test_either.py', """
            from importlib.util import find_spec


            def g():
                if find_spec('sphinx') is None:
                    return find_spec('furo')
                return find_spec('jinja2')


            HAS_X = find_spec('furo') or g()
            """)
        self.assertEqual(_dependency_gates.module_flag_alternatives(module),
                         {'HAS_X': (frozenset({'furo'}), frozenset({'furo', 'jinja2', 'sphinx'}))})

    def test_import_module_needs_its_module_whichever_way_it_is_read(self) -> None:
        """``import_module`` raises where its module is absent rather than return :data:`None`, so ``is None`` or
        ``not`` of it never holds there and a gate through it needs the module (#319)."""
        probe = 'from importlib import import_module\nfrom importlib.util import find_spec\n\n\n'
        cases = {
            ("    return import_module('furo') is None", 'g() is not None'): {'furo'},
            ("    return not import_module('furo')", 'g() is not None'): {'furo'},
            ("    if import_module('furo') is None:\n        return True\n    return find_spec('sphinx')", 'g()'):
                {'furo', 'sphinx'},
            ("    if not import_module('furo'):\n        return True\n    return find_spec('sphinx')", 'g()'):
                {'furo', 'sphinx'},
            ("    return not import_module('furo') or find_spec('sphinx')", 'g()'): {'furo', 'sphinx'},
            ("    try:\n        import_module('furo')\n    except ImportError:\n        return False\n"
             "    return find_spec('sphinx')", 'g() is None'): {'furo'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return import_module('yaml') is None\n        return True\n    return False", 'g()'):
                {'furo', 'sphinx', 'yaml'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return import_module('yaml') is None and find_spec('jinja2')\n        return True\n"
             "    return False", 'g()'): {'furo', 'jinja2', 'sphinx', 'yaml'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return not import_module('yaml') or import_module('jinja2') is None\n        return True\n"
             "    return False", 'g()'): {'furo', 'jinja2', 'sphinx', 'yaml'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return import_module('yaml') is None or find_spec('jinja2')\n        return True\n"
             "    return False", 'g()'): {'jinja2', 'sphinx', 'yaml'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return import_module('yaml') is not None\n        return True\n    return False", 'g()'):
                {'sphinx', 'yaml'},
            ("    if find_spec('sphinx'):\n        if not find_spec('furo'):\n"
             "            return find_spec('yaml') is None\n        return True\n    return False", 'g()'): {'sphinx'},
        }
        for (body, gate), requires in cases.items():
            with self.subTest(body=body, gate=gate):
                self.assertEqual(readings(self, f'{probe}def g():\n{body}', gate), (frozenset(requires),) * 2)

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

                HAS_SKIPPED = importlib.util.find_spec('furo') is not None


                @unittest.skipUnless(HAS_SKIPPED, 'no furo')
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

    def test_a_gap_is_found_through_an_alias_a_lambda_helper_and_a_negated_container_of_none(self) -> None:
        """A flag or an inline gate calling ``find_spec`` by another name is a gap where its module is missing, as a
        flag calling a ``lambda`` helper is, and a ``not`` over a probe ``in (None,)`` (#319)."""
        suite(self, {
            '_helpers.py': """
                import importlib.util
                from importlib.util import find_spec as fs

                has = lambda name: importlib.util.find_spec(name) is not None

                HAS_ALIASED = fs('yaml') is not None
                HAS_PRESENT = not (importlib.util.find_spec('yaml') in (None,))
                HAS_LAMBDA = has('yaml')
                """,
            'test_aliased.py': """
                import importlib.util
                import unittest

                from tests import _helpers

                probe = importlib.util.find_spec


                @unittest.skipUnless(_helpers.HAS_ALIASED, 'no PyYAML')
                class Aliased(unittest.TestCase):
                    pass


                @unittest.skipUnless(_helpers.HAS_PRESENT, 'no PyYAML')
                class Present(unittest.TestCase):
                    pass


                @unittest.skipUnless(_helpers.HAS_LAMBDA, 'no PyYAML')
                class Lambda(unittest.TestCase):
                    pass


                @unittest.skipUnless(probe('yaml') is not None, 'no PyYAML')
                class Inline(unittest.TestCase):
                    pass
                """,
        })
        inline = "probe('yaml') is not None"
        gaps = {gap.flag: gap for gap in _dependency_gates.dependency_gate_gaps(one_job(self, 'docs'))}
        self.assertEqual({flag: gap.missing for flag, gap in gaps.items()},
                         {**dict.fromkeys(('HAS_ALIASED', 'HAS_PRESENT', 'HAS_LAMBDA'), ('yaml',)), inline: ('yaml',)})
        self.assertRegex(_dependency_gates.describe_gap(gaps[inline]), r'\n    tests/test_aliased\.py:\d+ Inline$')

    def test_a_gap_is_found_through_an_inline_gate_on_a_helpers_default_or_free_name(self) -> None:
        """A root module gated inline on ``furo``, which only the ``docs`` extra installs, through a helper's default
        is a gap on each job reaching it without that extra, ``test`` among them, a default naming a module-level
        name in a helper whose caller binds that name to ``yaml`` too, and so is one through a helper probing that
        name free, under the same caller (#319)."""
        workflow()
        suite(self, {'test_themed.py': """
            import importlib.util
            import unittest

            ONE = 'furo'


            def _has(name='furo'):
                return importlib.util.find_spec(name) is not None


            def _found(module=ONE):
                return importlib.util.find_spec(module)


            def _shadowing(ONE='yaml'):
                return _found()


            def _free():
                return importlib.util.find_spec(ONE) is not None


            def _calling(ONE='yaml'):
                return _free()


            @unittest.skipUnless(_has(), 'no furo')
            class Themed(unittest.TestCase):
                pass


            @unittest.skipUnless(_shadowing(), 'no furo')
            class Shadowed(unittest.TestCase):
                pass


            @unittest.skipUnless(_calling(), 'no furo')
            class Called(unittest.TestCase):
                pass
            """})
        gaps = {(gap.flag, gap.job): gap for gap in _dependency_gates.dependency_gate_gaps()}
        self.assertEqual({key: gap.missing for key, gap in gaps.items()},
                         {(flag, job): ('furo',) for flag in ('_has()', '_shadowing()', '_calling()')
                          for job in ('platforms', 'sdist-tests', 'test')})
        for flag, lineno, name in (('_has()', 28, 'Themed'), ('_shadowing()', 33, 'Shadowed'),
                                   ('_calling()', 38, 'Called')):
            with self.subTest(flag=flag):
                self.assertRegex(_dependency_gates.describe_gap(gaps[(flag, 'test')]),
                                 rf'\n    tests/test_themed\.py:{lineno} {name}$')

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
        """A new ``python -m pytest`` job, install line or selection fails here rather than being guessed at."""
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs()}, JOBS)

    def test_only_the_jobs_that_run_pytest_are_considered(self) -> None:
        """``docs`` installs a project and ``changelog`` runs a script; neither runs pytest."""
        sections = _dependency_gates.job_sections(_dependency_gates.WORKFLOW.read_text(encoding='utf-8'))
        self.assertLessEqual({'docs', 'changelog'}, set(sections))
        self.assertFalse({'docs', 'changelog'} & {job.name for job in _dependency_gates.pytest_jobs()})
        doctored = doctored_workflow(self, '      - name: Build\n', '      - name: Build, which runs no pytest\n')
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(doctored)}, JOBS)

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_the_job_slices_are_the_workflows_jobs(self) -> None:
        sections = _dependency_gates.job_sections(_dependency_gates.WORKFLOW.read_text(encoding='utf-8'))
        self.assertEqual(list(sections), list(_workflows.load(_dependency_gates.WORKFLOW.name)['jobs']))

    def test_a_comment_does_not_change_the_selection(self) -> None:
        gate = '        run: python util/cap_file_size.py python -m pytest tests -p no:cacheprovider\n'
        doctored = doctored_workflow(self, gate, '        # python -m pytest tests --ignore=tests/project\n' + gate)
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(doctored)}, JOBS)
        quoted = doctored_workflow(self, 'set -- tests/project\n', 'set -- "tests/project"\n')
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(quoted)}, JOBS)
        unselected = doctored_workflow(self, 'set -- tests/project\n', 'set --\n')
        job = {job.name: job for job in _dependency_gates.pytest_jobs(unselected)}['project-tests']
        self.assertEqual((job.paths, job.pins), ((), 'run'))

    def test_a_job_whose_pytest_step_is_renamed_is_still_read(self) -> None:
        """The step is found by what it runs, not by what it is called."""
        doctored = doctored_workflow(self, '- name: Run the project pins', '- name: Pin the project')
        self.assertEqual({job.name: job for job in _dependency_gates.pytest_jobs(doctored)}, JOBS)
        doctored = doctored_workflow(self, '- name: Install package, test and docs dependencies',
                                     '- name: Install package, test and docs dependencies, pytest among them')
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
        for option in ('-k switch', "'-k' switch", '--deselect tests/project/test_bump_version.py',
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
            ('platforms', 'tests/projector/test_x.py'): True,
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
        derived: dict[str, dict[str, tuple[str, ...]]] = {}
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
        nested = write_module(self.tmp_path, 'test_nested.py', '(' * 201 + '1' + ')' * 201 + '\n')
        self.assertEqual(_dependency_gates.module_gates(nested), ())  # past the tokenizer's limit, so not parsed
        indented = write_module(self.tmp_path, 'test_indented.py', ''.join(
            ' ' * depth + 'if 1:\n' for depth in range(101)) + ' ' * 101 + 'pass\n')
        self.assertEqual(_dependency_gates.module_gates(indented), ())  # indented past the tokenizer's limit too
        suite(self, {'_broken.py': 'def (:\n'})
        self.assertEqual(_dependency_gates.gated_scopes(), ())

    def test_a_missing_module_is_skipped_too(self) -> None:
        absent = self.tmp_path / 'test_absent.py'
        self.assertEqual(_dependency_gates.module_gates(absent), ())
        self.assertEqual(_dependency_gates.module_flag_requirements(absent), {})

    def test_a_module_is_read_by_its_encoding_cookie_and_one_that_cannot_be_decoded_is_skipped(self) -> None:
        """A test module or a module it imports is parsed as Python decodes it, by its encoding cookie (PEP 263), but
        searched for the names it spells as UTF-8; one that does not decode so reads as one that does not parse: a test
        module gates nothing, and a module it imports may set anything on it (#550)."""
        header = "import importlib.util\nN = 'json'\n"
        conditions = ('importlib.util.find_spec(N) is not None', "importlib.util.find_spec('json') is not None")
        cookie = b'# -*- coding: latin-1 -*-\n# \xe9\n'
        rows: dict[str, tuple[bytes, dict[str, bytes], str, frozenset[str] | None]] = {
            'a test module in latin-1': (cookie, {}, '', frozenset({'json'})),
            'a test module that does not decode': (b'\xff\n', {}, '', None),
            'a test module whose cookie names no codec': (b'# coding: nosuch\n', {}, '', None),
            'a module it imports in latin-1': (
                b'', {'other.py': cookie + b'X = 1\n'}, 'from tests import other\n', frozenset({'json'})),
            'a module it imports that does not decode': (
                b'', {'other.py': b'X = 1\n# \xff\n'}, 'from tests import other\n', frozenset()),
            'a module it never imports that does not decode': (
                b'', {'other.py': b'X = 1\n# \xff\n'}, '', frozenset({'json'})),
        }
        for label, (prefix, files, body, reads) in rows.items():
            with self.subTest(case=label):
                for condition in conditions:
                    root = suite(self, {})
                    tests = root / 'tests'
                    tests.mkdir()
                    for name, data in files.items():
                        (tests / name).write_bytes(data)
                    module = tests / 'test_read.py'
                    module.write_bytes(prefix + GATED.format(header=header + body, condition=condition).encode())
                    flags = {} if reads is None else {'HAS_X': reads}
                    inline = {} if reads is None else {condition: reads}
                    self.assertEqual((_dependency_gates.module_flag_requirements(module),
                                      _dependency_gates.module_inline_requirements(module),
                                      len(_dependency_gates.module_gates(module))),
                                     (flags, inline, 0 if reads is None else 1), condition)
                    self.assertEqual(_dependency_gates.flag_requirements(), {
                        ('tests/test_read.py', name): found for name, found in {**flags, **inline}.items()}, condition)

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

    def test_a_module_the_core_requirements_provide_resolves_to_core(self) -> None:
        fresh(self)
        patch(self, 'MODULE_PROVIDERS', {'x': (_dependency_gates.CORE,)})
        self.assertEqual(_dependency_gates.extras_providing('x'), frozenset({_dependency_gates.CORE}))


if __name__ == '__main__':
    unittest.main()
