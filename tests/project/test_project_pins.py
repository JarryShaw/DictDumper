"""#252: the project pins, by :mod:`tests._pins`, PyPCAPKit's rule.

A :file:`tests/project` module that imports :mod:`dictdumper`, or compares
``sys.version_info``, ``sys.implementation`` or the like, may answer differently on
another interpreter, so it is no pin and ``test`` runs it on every leg; ``project-tests``
runs the pins once. A test reading :file:`.github/` or the workflows page skips in the
sdist, which ships neither.

"""

from __future__ import annotations

import ast
import contextlib
import os
import pathlib
import shlex
import subprocess  # nosec: B404
import sys
import tempfile
import textwrap
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _pins, _workflows
from tests._bash import bash_argv

if TYPE_CHECKING:
    from collections.abc import Iterator

#: The arguments the ``test`` step gives pytest before it leaves out each pin.
TESTS = ['tests', '-p', 'no:cacheprovider']
#: How both steps run ``python``: under :file:`util/cap_file_size.py` (#435).
CAP = ['util/cap_file_size.py', 'python']
#: The page whose *Project Pins* section says what the rule counts.
PAGE = _pins.ROOT / 'docs' / 'source' / 'contributing' / 'workflows.rst'


def scratch(case: unittest.TestCase) -> pathlib.Path:
    return pathlib.Path(case.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-252-'))).resolve()


@contextlib.contextmanager
def classifying(root: pathlib.Path) -> Iterator[None]:
    """:mod:`tests._pins` classifying ``root`` in place of the repository, its caches of what a path or module
    resolves to emptied on the way in and out, so that neither tree's files answer for the other's."""
    caches = (_pins._loadable_files, _pins._loadable_names, _pins._paths_named,  # pylint: disable=protected-access
              _pins._module_file, _pins._region_reach, _pins.varies_by_interpreter)  # pylint: disable=protected-access
    for cache in caches:
        cache.cache_clear()
    try:
        with mock.patch.object(_pins, 'ROOT', root):
            yield
    finally:
        for cache in caches:
            cache.cache_clear()


class TestTheRule(unittest.TestCase):
    """:func:`~tests._pins.varies_by_interpreter` on a module written for each case, and the
    :func:`~tests._pins.name_bindings` it reads a call by another name through."""

    def varies(self, source: str) -> bool:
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
            # A target passed by keyword names it as one passed first does.
            'mock.patch target by keyword': 'from unittest import mock\n'
                                            '@mock.patch(target="dictdumper.dumper.Dumper")\ndef test(_):\n    pass\n',
            'find_spec by keyword': 'import importlib.util\n'
                                    'SPEC = importlib.util.find_spec(name="dictdumper.formats")\n',
            'import_module by keyword': 'import importlib\nimportlib.import_module(name="dictdumper")\n',
            'run_module by keyword': 'import runpy\nrunpy.run_module(mod_name="dictdumper")\n',
            # -m with the module a name holds, and the module runpy runs.
            '-m held by a name': 'import subprocess, sys\nMODULE = "dictdumper"\n'
                                 'subprocess.run([sys.executable, "-m", MODULE])\n',
            'run_module': 'import runpy\nrunpy.run_module("dictdumper")\n',
            '-m in a child': 'import subprocess, sys\nsubprocess.run([sys.executable, "-m", "dictdumper"])\n',
            '-c through a call given it by keyword': 'import subprocess, sys\ndef argv(code):\n'
                                                     '    return [sys.executable, "-c", code]\n'
                                                     'subprocess.run(argv(code="import dictdumper"))\n',
            '-c in a child': 'import subprocess, sys\nSCRIPT = "import dictdumper"\n'
                             'subprocess.run([sys.executable, "-c", SCRIPT])\n',
            '-c in an f-string of names': 'import subprocess, sys\nSCRIPT = "import dictdumper"\n'
                                          'subprocess.run(f"{sys.executable} -c \'{SCRIPT}\'", shell=True)\n',
            '-c in a concatenation': 'import subprocess, sys\n'
                                     'subprocess.run([sys.executable, "-c", "import dictdumper" + "\\n"])\n',
            '-c beside an f-string of literals': 'import subprocess, sys\n'
                                                 'subprocess.run([sys.executable, "-c", "import dictdumper", f"x"])\n',
            'version branch': 'import sys, unittest\n@unittest.skipIf(sys.version_info < (3, 13), "")\n'
                              'def test():\n    pass\n',
            'version branch, imported bare': 'from sys import version_info\nNEW = version_info >= (3, 13)\n',
            'implementation branch': 'import sys\nPYPY = sys.implementation.name == "pypy"\n',
            'platform branch': 'import platform\nPYPY = platform.python_implementation() == "PyPy"\n',
            'hexversion branch': 'import sys\nNEW = sys.hexversion >= 0x030D0000\n',
            'hexversion branch, imported bare': 'from sys import hexversion\nNEW = hexversion >= 0x030D0000\n',
            'python_version branch': 'import platform\nNEW = platform.python_version() >= "3.13"\n',
            'python_version_tuple branch': 'import platform\n'
                                           'NEW = platform.python_version_tuple() >= ("3", "13", "0")\n',
            '__import__, computed': 'def f(name):\n    __import__(name)\n',
            'a file that imports it, by path': 'import importlib.util\nfrom tests._pins import ROOT\n'
                                               'importlib.util.spec_from_file_location('
                                               '"s", ROOT / "tests" / "_support.py")\n',
            'a computed script name': 'import importlib.util\ndef load(name):\n'
                                      '    importlib.util.spec_from_file_location(name, f"util/{name}.py")\n',
            'a module that imports it on import': 'from tests._support import ROUND_TRIP\n',
            **{f'-c in a child through {call}': f'import asyncio, subprocess, sys\nSCRIPT = "import dictdumper"\n'
               f'{call}([sys.executable, "-c", SCRIPT])\n'
               for call in ('subprocess.Popen', 'subprocess.call', 'subprocess.check_call',
                            'subprocess.check_output', 'asyncio.create_subprocess_exec')},
            **{f'a script through {call}': f'import asyncio, os\nSCRIPT = "import dictdumper"\n{call}(SCRIPT)\n'
               for call in ('exec', 'eval', 'os.system', 'asyncio.create_subprocess_shell')},
            **{f'a file that imports it, through {call}': 'import imp, runpy\n'
               f'from importlib.machinery import SourceFileLoader\n{call}("tests/_support.py")\n'
               for call in ('runpy.run_path', 'SourceFileLoader', 'imp.load_source')},
            'a test directory a child collects': 'import subprocess, sys\n'
                                                 'subprocess.run([sys.executable, "-m", "pytest", "tests/project"])\n',
            'a module a child runs by name': 'import subprocess, sys\n'
                                             'subprocess.run([sys.executable, "-m", "unittest", "tests._support"])\n',
            'a file a child runs by a ./ path': 'import subprocess, sys\n'
                                                'subprocess.run([sys.executable, "./tests/_support.py"])\n',
            # A script string bound each way _bindings follows, then run with -c; launch is no running call.
            'an annotated assignment': 'import subprocess, sys\nSCRIPT: str = "import dictdumper"\n'
                                       'subprocess.run([sys.executable, "-c", SCRIPT])\n',
            'an assignment expression': 'import subprocess, sys\nif (script := "import dictdumper"):\n'
                                        '    subprocess.run([sys.executable, "-c", script])\n',
            'a loop variable': 'import subprocess, sys\nfor script in ("import dictdumper",):\n'
                               '    subprocess.run([sys.executable, "-c", script])\n',
            'a comprehension variable': 'import subprocess, sys\n[subprocess.run([sys.executable, "-c", script])'
                                        ' for script in ["import dictdumper"]]\n',
            'a default': 'import subprocess, sys\ndef launch(script="import dictdumper"):\n'
                         '    subprocess.run([sys.executable, "-c", script])\n',
            'an argument': 'import subprocess, sys\ndef launch(script):\n'
                           '    subprocess.run([sys.executable, "-c", script])\nlaunch("import dictdumper")\n',
            'a keyword argument': 'import subprocess, sys\ndef launch(script):\n'
                                  '    subprocess.run([sys.executable, "-c", script])\n'
                                  'launch(script="import dictdumper")\n',
            'a *args argument': 'import subprocess, sys\ndef launch(*scripts):\n'
                                '    subprocess.run([sys.executable, "-c", *scripts])\nlaunch("import dictdumper")\n',
            'an attribute of self': 'import subprocess, sys\nclass Test:\n    def setUp(self):\n'
                                    '        self.script = "import dictdumper"\n    def test(self):\n'
                                    '        subprocess.run([sys.executable, "-c", self.script])\n',
            'a method argument': 'import subprocess, sys\nclass Test:\n    def launch(self, script):\n'
                                 '        subprocess.run([sys.executable, "-c", script])\n    def test(self):\n'
                                 '        self.launch("import dictdumper")\n',
            'a path a call builds': 'import importlib.util, os\nfrom tests._pins import ROOT\n'
                                    'importlib.util.spec_from_file_location("s", os.path.join(ROOT, "tests", '
                                    '"_support.py"))\n',
            'a constant a function reads': 'import subprocess, sys\nSCRIPT = "import dictdumper"\ndef test():\n'
                                           '    subprocess.run([sys.executable, "-c", SCRIPT])\n',
            'a function called off an object': 'import subprocess, sys, types\ndef launch(script):\n'
                                               '    subprocess.run([sys.executable, "-c", script])\n'
                                               'NS = types.SimpleNamespace(launch=launch)\n'
                                               'NS.launch("import dictdumper")\n',
            'a first parameter named self, called bare': 'import subprocess, sys\ndef launch(self, script):\n'
                                                         '    subprocess.run([sys.executable, "-c", script])\n'
                                                         'launch(None, "import dictdumper")\n',
            'a method of a literal': 'import subprocess, sys\n'
                                     'subprocess.run([sys.executable, "-c", "import dictdumper ".strip()])\n',
            'a version on the right': 'import sys\nNEW = (3, 13) <= sys.version_info\n',
            'unparsable': 'def broken(:\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), True)

    def test_a_relative_import_outside_the_repository_reads_nothing(self) -> None:
        """A module a test writes outside the repository resolves a relative import from no package, rather than
        failing."""
        self.assertFalse(self.varies('from . import helper\n'))

    def test_a_cls_attribute_a_classmethod_argument_and_each_binding_are_read(self) -> None:
        """``cls.`` attributes are read as ``self.`` ones, a classmethod called through ``cls`` binds its arguments past
        ``cls``, and ``-m`` with a name holding either of two modules varies if either is the package."""
        head = 'import subprocess, sys, unittest\nclass T(unittest.TestCase):\n    @classmethod\n'
        cases = {
            'a cls attribute': head + '    def setUpClass(cls):\n        cls.CODE = "import dictdumper"\n'
                                      '    @classmethod\n    def tearDownClass(cls):\n'
                                      '        subprocess.run([sys.executable, "-c", cls.CODE])\n',
            'a classmethod argument': head + '    def run_code(cls, code):\n'
                                             '        subprocess.run([sys.executable, "-c", code])\n'
                                             '    @classmethod\n    def setUpClass(cls):\n'
                                             '        cls.run_code("import dictdumper")\n',
            '-m with one of two': 'import subprocess, sys\nMODULE = "json"\nif sys.argv:\n    MODULE = "dictdumper"\n'
                                  'subprocess.run([sys.executable, "-m", MODULE])\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertTrue(self.varies(source))

    def test_a_call_through_another_name_is_read_as_the_call(self) -> None:
        """A call that imports or runs, made by a name bound only to one, by an import under another name, an
        assignment or ``:=``, or through ``getattr``, reaches the package as the call itself does; a name rebound to
        anything else is no such call (#319)."""
        child = '[sys.executable, "-c", "import dictdumper"]'
        cases = {
            'import_module as im': 'from importlib import import_module as im\nim("dictdumper")\n',
            'import_module as im, computed': 'from importlib import import_module as im\ndef f(name):\n    im(name)\n',
            'im = importlib.import_module': 'import importlib\nim = importlib.import_module\nim("dictdumper")\n',
            'getattr(importlib, "import_module")': 'import importlib\n'
                                                   'getattr(importlib, "import_module")("dictdumper")\n',
            '__import__ assigned': 'load = __import__\nload("dictdumper")\n',
            'find_spec as fs, dotted': 'from importlib.util import find_spec as fs\nfs("dictdumper.formats")\n',
            'patch as p': 'from unittest.mock import patch as p\n@p("dictdumper.dumper.Dumper")\n'
                          'def test(_):\n    pass\n',
            'p = mock.patch, in a with': 'from unittest import mock\np = mock.patch\ndef test():\n'
                                         '    with p("dictdumper.dumper.Dumper"):\n        pass\n',
            'run as r': f'import sys\nfrom subprocess import run as r\nr({child})\n',
            'x = subprocess.run': f'import subprocess, sys\nx = subprocess.run\nx({child})\n',
            'a chain of names': f'import subprocess, sys\nx = subprocess.run\ny = x\ny({child})\n',
            'getattr(subprocess, "run")': f'import subprocess, sys\ngetattr(subprocess, "run")({child})\n',
            'run with :=': f'import subprocess, sys\n(r := subprocess.run)({child})\n',
            'run as r, a file by path': 'import sys\nfrom subprocess import run as r\n'
                                        'r([sys.executable, "tests/_support.py"])\n',
            'spec_from_file_location as locate': 'from importlib.util import spec_from_file_location as locate\n'
                                                 'from tests._pins import ROOT\n'
                                                 'locate("s", ROOT / "tests" / "_support.py")\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), True)

        independent = {
            'run as r, naming nothing': 'from subprocess import run as r\nr(["make", "docs"])\n',
            'r rebound to print': f'import subprocess, sys\nr = subprocess.run\nr = print\nr({child})\n',
            'r rebound by a loop': f'import subprocess, sys\nr = subprocess.run\nfor r in (print,):\n    r({child})\n',
            **{f'r also bound by {kind}': f'import subprocess, sys\nr = subprocess.run\n{other}\nr({child})\n'
               for kind, other in (('a parameter', 'def f(r):\n    pass'), ('a def', 'def r(*args):\n    pass'),
                                   ('a class', 'class r:\n    pass'),
                                   ('an except', 'try:\n    pass\nexcept OSError as r:\n    pass'),
                                   ('a case', 'match 0:\n    case r:\n        pass'),
                                   ('a case star', 'match []:\n    case [*r]:\n        pass'),
                                   ('a case rest', 'match {}:\n    case {**r}:\n        pass'))},
            'r unpacked beside a star': f'import subprocess, sys\nr, *rest = subprocess.run, 1\nr({child})\n',
            'getattr of another name': f'import subprocess, sys\ngetattr(subprocess, "getoutput")({child})\n',
            'a call other than getattr': f'import subprocess, sys\nr = hasattr(subprocess, "run")\nr({child})\n',
            'getattr given one argument': f'import subprocess, sys\nr = getattr(subprocess)\nr({child})\n',
        }
        for label, source in independent.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), False)

    def test_name_bindings_reads_what_each_binding_binds(self) -> None:
        """An assignment, plain or chained, annotated, unpacked as long or with ``:=``, binds its value, and
        ``from m import n as a`` binds ``m.n``; every other binding binds :data:`None`, a starred unpack or one of
        another length too, and ``case _`` or ``*_`` binds nothing (#319)."""
        tree = ast.parse(textwrap.dedent("""
            import os.path
            from subprocess import run as r
            a = 1
            b: int = 2
            c, [d] = 3, [4]
            e, f = 5, *[6]
            (g := 7)
            for h in ():
                pass
            del a
            def i(j, *k, l=8, **m):
                pass
            class n:
                pass
            try:
                pass
            except OSError as o:
                pass
            with open('x') as p:
                pass
            import os.path as q
            s = t = 9
            u, v = 10, 11, 12
            *w, x = 13, 14
            async def y(z, /):
                pass
            """))

        def shown(value: ast.expr | None) -> object:
            if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
                return f'{value.value.id}.{value.attr}'
            return value.value if isinstance(value, ast.Constant) else value

        found = {name: [shown(value) for value in bound] for name, bound in _pins.name_bindings(tree).items()}
        self.assertEqual(found, {
            'os': [None], 'r': ['subprocess.run'], 'a': [1, None], 'b': [2], 'c': [3], 'd': [4], 'e': [None],
            'f': [None], 'g': [7], 'h': [None], 'i': [None], 'j': [None], 'k': [None], 'l': [None], 'm': [None],
            'n': [None], 'o': [None], 'p': [None], 'q': [None], 's': [9], 't': [9], 'u': [None], 'v': [None],
            'w': [None], 'x': [None], 'y': [None], 'z': [None],
        })
        tree = ast.parse('match 0:\n    case [q, *s] | {"k": q, **s}:\n        pass\n    case [_, *_]:\n        pass\n'
                         '    case t:\n        pass\n')
        self.assertEqual(_pins.name_bindings(tree), {'q': (None, None), 's': (None, None), 't': (None,)})

    def test_call_aliases_has_each_function_hold_itself(self) -> None:
        """Each of the functions holds itself, even one the module binds to another, and a name bound to one
        holds it (#319)."""
        tree = ast.parse('from subprocess import run as r\nrun = check_call\n')
        self.assertEqual(_pins.call_aliases(tree, frozenset({'run', 'check_call'})),
                         {'run': frozenset({'run'}), 'check_call': frozenset({'check_call'}), 'r': frozenset({'run'})})

    def test_name_bindings_reads_a_type_parameter_as_binding_none(self) -> None:
        """On a tree built by hand, so 3.11, which has no type parameter syntax, checks it too (#319)."""
        class Param(ast.AST):
            _fields = ('name',)

        tree = ast.Module(body=[Param(name='T')], type_ignores=[])
        with mock.patch.object(_pins, '_TYPE_PARAMS', (Param,)):
            self.assertEqual(_pins.name_bindings(tree), {'T': (None,)})

    @unittest.skipUnless(hasattr(ast, 'TypeVar'), 'type parameter syntax is from Python 3.12')
    def test_name_bindings_reads_each_kind_of_type_parameter_as_binding_none(self) -> None:
        """Parsed, so each kind :data:`tests._pins._TYPE_PARAMS` lists is checked against the real syntax (#319)."""
        tree = ast.parse('def generic[T, *Ts, **P](value: T) -> T:\n    return value\n'
                         'class Box[U, *Us, **Q]:\n    pass\n'
                         'type Alias[V, *Vs, **R] = list[V]\n')
        names = ('generic', 'value', 'T', 'Ts', 'P', 'Box', 'U', 'Us', 'Q', 'Alias', 'V', 'Vs', 'R')
        self.assertEqual(_pins.name_bindings(tree), dict.fromkeys(names, (None,)))

    def test_text_and_scripts_that_import_nothing_are_independent(self) -> None:
        cases = {
            'reads text': 'from tests._pins import ROOT\nTEXT = (ROOT / "dictdumper" / "__init__.py").read_text()\n',
            'names it in prose': 'MESSAGE = "run python -c \'import dictdumper\' to check"\n'
                                 'PATH = "util/bump_version.py"\n',
            'a dotted name, not imported': 'NAME = "dictdumper.formats.json"\n',
            # A name taken from a module outside the repository is not followed there.
            'a name another library binds': 'import subprocess, sys\nfrom os import devnull\n'
                                            'subprocess.run([sys.executable, devnull])\n',
            'a script that imports nothing, by path': 'import importlib.util\nfrom tests._pins import ROOT\n'
                                                      'importlib.util.spec_from_file_location('
                                                      '"m", ROOT / "util" / "milestone.py")\n',
            'an attribute of a helper module': 'from tests import _workflows as workflows\nROOT = workflows.ROOT\n',
            'a version only assigned': 'import types\nFAKE = types.SimpleNamespace()\nFAKE.version_info = (3, 5)\n',
            'a single word, no directory': 'import subprocess\nsubprocess.run(["make", "docs"])\n',
            'another fact of sys or platform compared': 'import platform, sys\nMANY = len(sys.argv) > 1\n'
                                                        'LINUX = platform.system() == "Linux"\n',
            'a version read off no module': 'import types\nFAKE = types.SimpleNamespace(a=types.SimpleNamespace())\n'
                                            'OLD = FAKE.a.version_info < FAKE.version_info\n',
            'an attribute set on another object': 'import subprocess, sys, types\nOTHER = types.SimpleNamespace()\n'
                                                  'OTHER.script = "import dictdumper"\nclass Test:\n'
                                                  '    def test(self):\n'
                                                  '        subprocess.run([sys.executable, "-c", self.script])\n',
            'an annotation without a value': 'import subprocess, sys\nscript: str\nscript = "pass"\n'
                                             'subprocess.run([sys.executable, "-c", script])\n',
            'an attribute read off another object': 'import subprocess, sys, types\nclass Test:\n'
                                                    '    def setUp(self):\n        self.script = "import dictdumper"\n'
                                                    '    def test(self):\n        subprocess.run([sys.executable, "-c",'
                                                    ' OTHER.script])\nOTHER = types.SimpleNamespace(script="pass")\n',
            'an f-string naming no file': 'import subprocess, sys\n'
                                          'subprocess.run([sys.executable, "-c", f"print({sys.argv!r})"])\n',
            # A computed patch, find_spec or run_module target imports nothing here, as _COMPUTED_IMPORTS says.
            'a computed patch target': 'from unittest import mock\nTARGET = "os." + "getcwd"\n'
                                       'PATCH = mock.patch(TARGET)\n',
            'a computed find_spec target': 'import importlib.util\nNAME = "j" + "son"\n'
                                           'SPEC = importlib.util.find_spec(NAME)\n',
            'a computed run_module target': 'import runpy\nNAME = "j" + "son"\nrunpy.run_module(NAME)\n',
            'another module run with -m': 'import subprocess, sys\nsubprocess.run([sys.executable, "-m", "pip"])\n',
            'the package named in a list': 'ARGS = ["--name", "dictdumper"]\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                self.assertIs(self.varies(source), False)

    def test_a_relative_import_resolves_against_its_package(self) -> None:
        """In :file:`tests/project`, ``from .. import _parent_helper`` and ``from .._from_helper import VALUE`` run
        a helper in :file:`tests/`, and ``from . import _sibling_helper`` one in :file:`tests/project`."""
        cases = {
            '_parent_helper': ('tests', 'from .. import _parent_helper\n'),
            '_sibling_helper': (f'tests/{_pins.PROJECT_PINS_DIR}', 'from . import _sibling_helper\n'),
            '_from_helper': ('tests', 'from .._from_helper import VALUE\n'),
        }
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        probes: dict[str, pathlib.Path] = {}
        for name, (directory, source) in cases.items():
            (root / directory / f'{name}.py').write_text('VALUE = 1\nimport dictdumper\n', encoding='utf-8')
            probes[name] = root / 'tests' / _pins.PROJECT_PINS_DIR / f'test_probe{name}.py'
            probes[name].write_text(source, encoding='utf-8')
        with classifying(root):
            for name, probe in probes.items():
                with self.subTest(case=name):
                    self.assertIs(_pins.varies_by_interpreter(probe), True)

    def test_a_relative_path_is_read_from_the_root(self) -> None:
        """A path relative to :data:`~tests._pins.ROOT` names the file there, not under the working directory,
        here an empty one."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        probe = f'tests/{_pins.PROJECT_PINS_DIR}/test_probe.py'
        (root / probe).write_text('VALUE = 1\n', encoding='utf-8')
        with (classifying(root), mock.patch.object(_pins, 'TESTS_ROOT', root / 'tests'),
              contextlib.chdir(scratch(self))):
            with self.subTest(call='varies_by_interpreter'):
                self.assertIs(_pins.varies_by_interpreter(probe), False)
            with self.subTest(call='is_project_pin'):
                self.assertIs(_pins.is_project_pin(probe), True)

    def test_a_directory_names_the_files_under_it_alone(self) -> None:
        """A module running a directory reads the files under it, not one beside it that imports the package."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        (root / 'util' / 'sub').mkdir(parents=True)
        (root / 'util' / 'sub' / 'plain.py').write_text('VALUE = 1\n', encoding='utf-8')
        (root / 'util' / 'varying.py').write_text('import dictdumper\n', encoding='utf-8')
        probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
        probe.write_text("import runpy\nrunpy.run_path('util/sub')\n", encoding='utf-8')
        with classifying(root):
            self.assertIs(_pins.varies_by_interpreter(probe), False)

    def test_a_util_script_imported_as_a_module_is_followed(self) -> None:
        """A test with :file:`util/` on :data:`sys.path` imports a script there by its name, so ``import varying``
        reads :file:`util/varying.py`."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        (root / 'util').mkdir()
        (root / 'util' / 'varying.py').write_text('import dictdumper\n', encoding='utf-8')
        probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
        probe.write_text('import varying\n', encoding='utf-8')
        with classifying(root):
            self.assertIs(_pins.varies_by_interpreter(probe), True)

    def test_the_files_a_module_may_run_by_path_are_followed(self) -> None:
        """A file a module runs by path under :file:`tests/`, :file:`util/` or :file:`docs/`, or at the root, is read,
        so one that imports the package makes the module vary; one under :file:`dictdumper/` is not."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        cases = {'tests/varying.py': True, 'util/varying.py': True, 'docs/source/varying.py': True,
                 'root_varying.py': True, 'dictdumper/varying.py': False}
        probes = {}
        for number, name in enumerate(cases):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text('import dictdumper\n', encoding='utf-8')
            probes[name] = root / 'tests' / _pins.PROJECT_PINS_DIR / f'test_probe{number}.py'
            probes[name].write_text(f'import runpy\nrunpy.run_path({name!r})\n', encoding='utf-8')
        with classifying(root):
            self.assertEqual({name: _pins.varies_by_interpreter(probe) for name, probe in probes.items()}, cases)

    def test_a_block_a_package_and_a_computed_path_are_read(self) -> None:
        """A name a helper binds in an ``if``, ``else`` or ``finally`` block is defined by that block,
        ``import os.path`` binding ``os``; a package's ``__init__.py`` runs when it is imported; and a path built past
        a computed part names the file by what follows that part."""
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        newer = 'import sys\nif sys.version_info >= (3, 13):\n'
        cases = {
            'a name an if binds': ({'tests/_block_if.py': newer + '    X = 1\n'}, 'from tests._block_if import X\n'),
            'a name an else binds': ({'tests/_block_else.py': newer + '    pass\nelse:\n    X = 1\n'},
                                     'from tests._block_else import X\n'),
            'a name a finally binds': ({'tests/_block_finally.py': 'import sys\ntry:\n    pass\nfinally:\n'
                                                                   '    X = sys.version_info >= (3, 13)\n'},
                                       'from tests._block_finally import X\n'),
            'import os.path in an if': ({'tests/_block_os.py': newer + '    import os.path\n'
                                                                       'def X():\n    return os.path.sep\n'},
                                        'from tests._block_os import X\n'),
            "a package's __init__.py": ({'tests/_package/__init__.py': 'import dictdumper\n'},
                                        'import tests._package\n'),
            'a path past a computed part': ({'tests/some/varying.py': 'import dictdumper\n'},
                                            'import pathlib, runpy\nROOT = pathlib.Path(__file__).parents[2]\n'
                                            'def run(sub):\n    runpy.run_path(ROOT / "tests" / sub / "varying.py")\n'),
        }
        probes = {}
        for number, (label, (files, source)) in enumerate(cases.items()):
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding='utf-8')
            probes[label] = root / 'tests' / _pins.PROJECT_PINS_DIR / f'test_probe{number}.py'
            probes[label].write_text(source, encoding='utf-8')
        with classifying(root):
            self.assertEqual({label: _pins.varies_by_interpreter(probe) for label, probe in probes.items()},
                             dict.fromkeys(cases, True))

    def test_helpers_that_import_each_other_are_each_read_once(self) -> None:
        """The walk reads each region once, so two helpers importing each other end it, and it passes over one it has
        read rather than stopping there: two helpers that each import such a pair are both read, whichever the walk
        takes first. Each read is checked as it happens, so a walk that loops fails at its first repeat rather than
        hanging."""
        pair = {'_ping_helper': '_pong_helper', '_pong_helper': '_ping_helper'}
        cases = {
            'a pair': ('_ping_helper', pair),
            'two importers of a pair': ('_left_helper, _right_helper',
                                        {**pair, '_left_helper': '_ping_helper, _pong_helper',
                                         '_right_helper': '_ping_helper, _pong_helper'}),
        }
        reach = _pins._region_reach  # pylint: disable=protected-access
        read: list[tuple[pathlib.Path, frozenset[str] | None]] = []

        def read_once(path: pathlib.Path, names: frozenset[str] | None
                      ) -> tuple[bool, frozenset[tuple[pathlib.Path, frozenset[str] | None]]]:
            self.assertNotIn((path, names), read)
            read.append((path, names))
            return reach(path, names)

        for label, (imported, helpers) in cases.items():
            with self.subTest(case=label):
                root = scratch(self)
                (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
                for name, imports in helpers.items():
                    (root / 'tests' / f'{name}.py').write_text(f'from tests import {imports}\n', encoding='utf-8')
                probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
                probe.write_text(f'from tests import {imported}\n', encoding='utf-8')
                read.clear()
                with classifying(root), mock.patch.object(_pins, '_region_reach', side_effect=read_once):
                    self.assertIs(_pins.varies_by_interpreter(probe), False)
                self.assertEqual(sorted(path.stem for path, _ in read), sorted([*helpers, probe.stem]))

    def test_what_another_file_holds_is_followed_as_far_as_it_runs(self) -> None:
        """A script string a helper binds, a helper bound to a name of its own, a definition calling another and a
        comparison in the block that binds a name reach what the helper runs; a comparison that merely runs on import
        does not, nor does what a helper bound to a name holds beyond the attributes read off it. Each helper is named
        for its case alone, as the classifier caches what a module name resolves to."""
        cases = {
            '_script_helper': ('SCRIPT = "import dictdumper"\n', 'import subprocess, sys\n'
                               'from tests._script_helper import SCRIPT\n'
                               'subprocess.run([sys.executable, "-c", SCRIPT])\n', True),
            '_bound_helper': ('def check():\n    import dictdumper\n',
                              'from tests import _bound_helper as helper\nhelper.check()\n', True),
            '_chain_helper': ('def check():\n    load()\n\n\ndef load():\n    import dictdumper\n',
                              'from tests._chain_helper import check\ncheck()\n', True),
            '_skip_helper': ('import sys, unittest\n@unittest.skipIf(sys.version_info < (3, 13), "")\n'
                             'class Old(unittest.TestCase):\n    pass\nVALUE = 1\n',
                             'from tests._skip_helper import VALUE\n', False),
            '_block_helper': ('import sys\nif sys.version_info >= (3, 13):\n    import json as VALUE\n'
                              'else:\n    import pickle as VALUE\n', 'from tests._block_helper import VALUE\n', True),
            '_attribute_helper': ('VALUE = 1\ndef check():\n    import dictdumper\n',
                                  'from tests import _attribute_helper as helper\nVALUE = helper.VALUE\n', False),
            # A statement that binds no name is passed over, not the end of the definitions read.
            '_docstring_helper': ('"""A docstring binds no name."""\nimport sys\nVALUE = sys.version_info >= (3, 13)\n',
                                  'from tests._docstring_helper import VALUE\n', True),
            # A name read twice is passed over, not the end of the names a definition reads.
            '_reread_helper': ('import sys\nWIDTH = 40\nNEW = sys.version_info >= (3, 13)\n'
                               'VALUE = {"new": NEW, "width": WIDTH, "height": WIDTH}\n',
                               'from tests._reread_helper import VALUE\n', True),
            # CPython's names share one context node: one already read is passed over, not the end of the walk.
            '_shared_context_helper': ('import sys\nNEW = bool(sys.version_info >= (3, 13))\nVALUE = NEW\n',
                                       'from tests._shared_context_helper import VALUE\n', True),
            # A name an except clause binds, or an annotated assignment, is defined there too.
            '_except_helper': ('import sys\ntry:\n    pass\nexcept ImportError:\n'
                               '    VALUE = sys.version_info >= (3, 13)\n',
                               'from tests._except_helper import VALUE\n', True),
            '_annotated_helper': ('import sys\nVALUE: bool = sys.version_info >= (3, 13)\n',
                                  'from tests._annotated_helper import VALUE\n', True),
            # A name a definition stores is not one it reads.
            '_stored_helper': ('import sys\nwith open(__file__) as NEW:\n    VALUE = 1\n'
                               'NEW = sys.version_info >= (3, 13)\n',
                               'from tests._stored_helper import VALUE\n', False),
            # The name a statement imports among others is the one followed.
            '_two_names_helper': ('OTHER = "pass"\nSCRIPT = "import dictdumper"\n',
                                  'import subprocess, sys\nfrom tests._two_names_helper import OTHER, SCRIPT\n'
                                  'subprocess.run([sys.executable, "-c", SCRIPT])\n', True),
            # A name the module also assigns holds what the helper binds too, since which binding runs is not read.
            '_reassigned_helper': ('SCRIPT = "import dictdumper"\n',
                                   'import os, subprocess, sys\nfrom tests._reassigned_helper import SCRIPT\n'
                                   'if os.name == "nt":\n    SCRIPT = "pass"\n'
                                   'subprocess.run([sys.executable, "-c", SCRIPT])\n', True),
            '_renamed_helper': ('SCRIPT = "import dictdumper"\n',
                                'import subprocess, sys\nfrom tests._renamed_helper import SCRIPT as S\n'
                                'subprocess.run([sys.executable, "-c", S])\n', True),
            # A module used bare is read whole; one imported under a name of its own, for what is read off it.
            '_bare_helper': ('def check():\n    import dictdumper\n',
                             'from tests import _bare_helper as helper\nCHECKS = [helper]\n', True),
            '_import_as_helper': ('VALUE = 1\ndef check():\n    import dictdumper\n',
                                  'import tests._import_as_helper as helper\nVALUE = helper.VALUE\n', False),
            '_plain_import_helper': ('def check():\n    import dictdumper\n',
                                     'import tests._plain_import_helper\ntests._plain_import_helper.check()\n', True),
            '_unaliased_helper': ('def check():\n    import dictdumper\n',
                                  'from tests import _unaliased_helper\n_unaliased_helper.check()\n', True),
            '_star_helper': ('import sys\nNEW = sys.version_info >= (3, 13)\n', 'from tests._star_helper import *\n',
                             True),
            # A name taken from a helper that cannot be parsed counts as importing the package.
            '_unparsable_helper': ('def broken(:\n',
                                   'import subprocess, sys\nfrom tests._unparsable_helper import SCRIPT\n'
                                   'subprocess.run([sys.executable, "-c", SCRIPT])\n', True),
        }
        for name, (helper, source, varies) in cases.items():
            with self.subTest(case=name):
                root = scratch(self)
                (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
                (root / 'tests' / f'{name}.py').write_text(helper, encoding='utf-8')
                probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
                probe.write_text(source, encoding='utf-8')
                with mock.patch.object(_pins, 'ROOT', root):
                    self.assertIs(_pins.varies_by_interpreter(probe), varies)

    def test_a_function_a_module_calls_on_import_runs_with_the_literals_the_call_passes(self) -> None:
        """A function a helper calls by name on import runs, onwards from call to call and as a bare decorator,
        each string literal the call passes bound to its parameter; one it only defines does not run, and a
        parameter it assigns is not bound. The helpers and the :file:`util/` scripts they load live in a tree
        of their own, which :func:`classifying` keeps apart."""
        load = ('import importlib.util, pathlib\nROOT = pathlib.Path(__file__).resolve().parents[1]\n'
                'def load(name):\n'
                '    return importlib.util.spec_from_file_location(name, ROOT / "util" / f"{name}.py")\nVALUE = 1\n')
        launch = 'import subprocess, sys\ndef launch(script):\n'
        cases = {
            '_call_helper': ('def check():\n    import dictdumper\nVALUE = 1\ncheck()\n', True),
            '_uncalled_helper': ('def check():\n    import dictdumper\nVALUE = 1\n', False),
            '_onward_helper': ('def check():\n    load()\ndef load():\n    import dictdumper\n'
                               'VALUE = 1\ncheck()\n', True),
            '_recursive_helper': ('def check(name):\n    check(name)\n    import dictdumper\n'
                                  'VALUE = 1\ncheck("a")\n', True),
            '_decorator_helper': ('def register(function):\n    import dictdumper\n    return function\n'
                                  '@register\ndef test():\n    pass\nVALUE = 1\n', True),
            '_plain_script_helper': (load + 'load("plain")\n', False),
            '_varying_script_helper': (load + 'load("varying")\n', True),
            '_import_helper': ('import importlib\ndef load(name):\n    importlib.import_module(name)\n'
                               'VALUE = 1\nload("plain")\n', False),
            '_module_helper': (launch + '    subprocess.run([sys.executable, "-m", script])\n'
                               'VALUE = 1\nlaunch("dictdumper")\n', True),
            '_assigned_helper': (launch + '    script = "import dictdumper"\n'
                                 '    subprocess.run([sys.executable, "-c", script])\n'
                                 'VALUE = 1\nlaunch("pass")\n', True),
            # A parameter a function nested in it assigns is bound all the same.
            '_nested_assigned_helper': (launch + '    def inner():\n        script = "pass"\n'
                                        '    subprocess.run([sys.executable, "-c", script])\n'
                                        'def later():\n    launch("import dictdumper")\n'
                                        'VALUE = 1\nlaunch("pass")\n', False),
            # A method is no function the module calls.
            '_method_helper': ('class Helper:\n    def check(self):\n        import dictdumper\n'
                               'def check():\n    pass\nVALUE = 1\ncheck()\n', False),
            # A function's own decorator runs only when the function does.
            '_nested_decorator_helper': ('def register(function):\n    import dictdumper\n    return function\n'
                                         'def outer():\n    @register\n    def inner():\n        pass\n'
                                         'VALUE = 1\n', False),
            # A default runs.
            '_default_helper': ('def load():\n    import dictdumper\ndef check(value=load()):\n    pass\n'
                                'VALUE = 1\n', True),
            # Bound to what this call passes, not to every argument the module passes it.
            '_rebound_helper': (launch + '    subprocess.run([sys.executable, "-c", script])\n'
                                'def later():\n    launch("import dictdumper")\nVALUE = 1\nlaunch("pass")\n', False),
            # A lambda in it reads the parameter from the function around it, so it too holds what this call
            # passes, unless the lambda binds the name itself.
            '_lambda_helper': (launch + '    (lambda: subprocess.run([sys.executable, "-c", script]))()\n'
                               'def later():\n    launch("import dictdumper")\nVALUE = 1\nlaunch("pass")\n', False),
            '_lambda_walrus_helper': (launch + '    (lambda: [script := "import dictdumper",'
                                      ' subprocess.run([sys.executable, "-c", script])])()\n'
                                      'VALUE = 1\nlaunch("pass")\n', True),
            '_fstring_helper': ('import importlib.util\ndef load(name):\n'
                                '    importlib.util.spec_from_file_location(name, f"util/{name}.py")\n'
                                'VALUE = 1\nload("plain")\n', False),
            '_varying_fstring_helper': ('import importlib.util\ndef load(name):\n'
                                        '    importlib.util.spec_from_file_location(name, f"util/{name}.py")\n'
                                        'VALUE = 1\nload("varying")\n', True),
            '_directory_helper': (launch.replace('script', 'name') + '    from tests._pins import ROOT\n'
                                  '    subprocess.run([sys.executable, "-m", "pytest", ROOT / "util" / name])\n'
                                  'VALUE = 1\nlaunch("deep")\n', True),
            '_guarded_helper': ('try:\n    def check():\n        import dictdumper\nexcept ImportError:\n    pass\n'
                                'VALUE = 1\ncheck()\n', True),
            '_keyword_helper': (launch + '    subprocess.run([sys.executable, "-m", script])\n'
                                'VALUE = 1\nlaunch(script="dictdumper")\n', True),
            # Each call is followed into every definition of its name, past one it already followed.
            '_redefined_helper': ('import subprocess, sys\nif sys.platform == "win32":\n    def launch(script):\n'
                                  '        subprocess.run([sys.executable, "-m", script])\nelse:\n'
                                  '    def launch():\n        pass\nVALUE = 1\nlaunch("dictdumper")\n'
                                  'launch("pytest")\n', True),
            # No position is known past ``*args``, and ``!r`` quotes the text.
            '_starred_helper': (load.replace('load(name)', 'load(first, name)') + 'load(*["a"], "plain")\n', True),
            '_repr_helper': ('import importlib.util\ndef load(name):\n'
                             '    importlib.util.spec_from_file_location(name, f"util/{name!r}.py")\n'
                             'VALUE = 1\nload("plain")\n', True),
            # A number is no literal name, nor is one formatted with a spec.
            '_number_helper': (load + 'load(1)\n', True),
            '_format_spec_helper': ('import importlib.util\ndef load(name):\n'
                                    '    importlib.util.spec_from_file_location(name, f"util/{name:>5}.py")\n'
                                    'VALUE = 1\nload("plain")\n', True),
        }
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        (root / 'util').mkdir()
        (root / 'util' / 'plain.py').write_text('VALUE = 1\n', encoding='utf-8')
        (root / 'util' / 'varying.py').write_text('import dictdumper\n', encoding='utf-8')
        (root / 'util' / 'deep').mkdir()
        (root / 'util' / 'deep' / 'varying.py').write_text('import dictdumper\n', encoding='utf-8')
        probes: dict[str, pathlib.Path] = {}
        for name, (helper, _) in cases.items():
            (root / 'tests' / f'{name}.py').write_text(helper, encoding='utf-8')
            probes[name] = root / 'tests' / _pins.PROJECT_PINS_DIR / f'test_probe{name}.py'
            probes[name].write_text(f'from tests.{name} import VALUE\n', encoding='utf-8')
        with classifying(root):
            for name, (_, varies) in cases.items():
                with self.subTest(case=name):
                    self.assertIs(_pins.varies_by_interpreter(probes[name]), varies)

    def test_a_skip_below_latest_alone_decides_nothing(self) -> None:
        """#586: the ``sys.version_info`` comparison in :func:`tests._util_floors.skip_unless_util_latest`, which skips
        only below the ``latest`` the pins run on, does not count, by name or through its module; the same comparison
        in another function or file does, and so does any other the skip makes, or anything else it reaches."""
        cases = {
            'the skip': ('_util_floors', 'skip_unless_util_latest', '', '', False),
            'the skip, through its module': ('_util_floors', 'skip_unless_util_latest', '', 'module', False),
            'the skip, reaching the package': ('_util_floors', 'skip_unless_util_latest', '    import dictdumper\n',
                                               '', True),
            'the skip, comparing the implementation': (
                '_util_floors', 'skip_unless_util_latest',
                '    if sys.implementation.name != "cpython":\n        raise unittest.SkipTest("")\n', '', True),
            'the skip, comparing the version with the implementation': (
                '_util_floors', 'skip_unless_util_latest',
                '    if (sys.version_info[:2], sys.implementation.name) < (LATEST, "cpython"):\n'
                '        raise unittest.SkipTest("")\n', '', True),
            'another function': ('_util_floors', 'skip_unless_newer', '', '', True),
            'another file': ('_other_latest', 'skip_unless_util_latest', '', '', True),
        }
        for case, (helper, function, extra, through, varies) in cases.items():
            with self.subTest(case=case):
                root = scratch(self)
                (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
                (root / 'tests' / f'{helper}.py').write_text(
                    f'import sys, unittest\nLATEST = (3, 15)\ndef {function}(*scripts):\n'
                    f'    if sys.version_info[:2] < LATEST:\n        raise unittest.SkipTest("")\n{extra}',
                    encoding='utf-8')
                probe = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_probe.py'
                probe.write_text(f'from tests import {helper}\n{helper}.{function}("util/x.py")\n' if through else
                                 f'from tests.{helper} import {function}\n{function}("util/x.py")\n', encoding='utf-8')
                with classifying(root):
                    self.assertIs(_pins.varies_by_interpreter(probe), varies)

    def test_a_pin_is_a_test_module_under_tests_project(self) -> None:
        for module in ('tests/test_json_unit.py', 'tests/project/__init__.py', 'tests/_pins.py',
                       'util/milestone.py', 'tests/project/test_absent.py'):
            with self.subTest(module=module):
                self.assertIs(_pins.is_project_pin(module), False)
        # A file there that is not Python is no test module, whatever it holds.
        root = scratch(self)
        (root / 'tests' / _pins.PROJECT_PINS_DIR).mkdir(parents=True)
        notes = root / 'tests' / _pins.PROJECT_PINS_DIR / 'test_notes.txt'
        notes.write_text('VALUE = 1\n', encoding='utf-8')
        with classifying(root), mock.patch.object(_pins, 'TESTS_ROOT', root / 'tests'):
            self.assertIs(_pins.is_project_pin(notes), False)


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


class TestTheDocsSayIt(unittest.TestCase):
    """The workflows page's *Project Pins* section, against :mod:`tests._pins` and :file:`unit-tests.yml`."""

    def setUp(self) -> None:
        if not PAGE.exists():
            self.skipTest(f'{PAGE.relative_to(_pins.ROOT).as_posix()} is not shipped in the source distribution')
        text = PAGE.read_text(encoding='utf-8')
        self.section = ' '.join(text.split('\nProject Pins\n------------\n', 1)[1].split('\n----', 1)[0].split())

    def assert_says(self, phrase: str) -> None:
        """Fail naming ``phrase``, rather than printing the section, unless the section says it."""
        if phrase not in self.section:
            self.fail(f'the Project Pins section does not say {phrase!r}')

    def test_the_workflows_page_has_the_rule_and_the_job(self) -> None:
        """As :mod:`tests._pins` and the Unit Tests jobs the section names hold (#252)."""
        jobs = _workflows.load('unit-tests.yml')['jobs']
        for phrase in ('The *project pins* run on ``latest`` alone', ':issue:`252`',
                       '``is_project_pin()`` in :file:`tests/_pins.py` decides',
                       '``project-tests`` runs the pins on ``latest``',
                       'where ``test`` skips and it runs all of :file:`tests/project/`', '``required-checks`` needs it',
                       'Each ``test`` leg passes each pin as an ``--ignore``',
                       'Both ask ``project_pin_paths()`` at run time, so no workflow lists the pins',
                       'runs the ``gate`` job alone: the full suite, the pins included, on ``latest``',
                       '``sdist-tests`` runs the pins again, as it runs all of :file:`tests/` from the sdist'):
            with self.subTest(phrase=phrase):
                self.assert_says(phrase)
        for name in ('is_project_pin', 'project_pin_paths'):
            with self.subTest(name=name):
                self.assertIn(name, _pins.__all__)
        self.assertIn('project_pin_paths()', _pins.PROJECT_PINS_SELECTOR)
        self.assertIn('Run the project pins', [step.get('name') for step in jobs['project-tests']['steps']])
        self.assertIn('project-tests', jobs['required-checks']['needs'])
        sdist = {step.get('name'): step for step in jobs['sdist-tests']['steps']}
        self.assertIn('Run the tests from the sdist', list(sdist))
        for job_id, run in (('gate', jobs['gate']['steps'][-1]['run']),
                            ('sdist-tests', sdist['Run the tests from the sdist']['run'])):
            with self.subTest(job=job_id):
                self.assertIn(' -m pytest tests ', run)
                self.assertNotIn('--ignore', run)

    def test_the_workflows_page_says_which_computed_targets_import(self) -> None:
        """As ``_COMPUTED_IMPORTS`` in :file:`tests/_pins.py` holds."""
        self.assertEqual(_pins._COMPUTED_IMPORTS,  # pylint: disable=protected-access
                         frozenset({'import_module', '__import__'}))
        for phrase in ('A computed ``importlib.import_module`` or ``__import__`` argument',
                       'a computed ``patch``, ``find_spec`` or ``runpy.run_module`` target does not'):
            with self.subTest(phrase=phrase):
                self.assert_says(phrase)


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

    def run_step(self, step: dict[str, str], selector: str | None = None,
                 **env: str) -> tuple[int, str, list[str] | None]:
        """``step``'s script under ``bash -e``, its ``python -c`` running ``selector``, the
        real classifier by default; its status, output, and what it ran ``python`` with."""
        bin_dir = self.tmp / 'bin'
        bin_dir.mkdir(exist_ok=True)
        record = self.tmp / 'argv'
        record.unlink(missing_ok=True)
        selected = f'exec {shlex.quote(sys.executable)} -B "$@"' if selector is None else selector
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
        # `test`'s job env sets ANNOTATION_LEVEL, `warning` on a KTLO leg (#638).
        for step, env in ((self.tests, {'COVERAGE': '', 'ANNOTATION_LEVEL': 'error'}), (self.pins, {'CODE': 'true'})):
            with self.subTest(step=step['name']):
                status, output, argv = self.run_step(step, 'exit 1', **env)
                self.assertEqual((status, argv), (1, None), output)
                self.assertIn('::error title=Could not compute the project pins::', output)

    def test_no_pins_is_refused_rather_than_running_the_whole_suite(self) -> None:
        status, output, argv = self.run_step(self.pins, 'echo; exit 0', CODE='true')
        self.assertEqual((status, argv), (1, None), output)
        self.assertIn('::error title=No project pins::', output)

    def test_project_tests_keeps_at_least_pypcapkit_s_cap(self) -> None:
        """#545: PyPCAPKit's 20 minutes, since one tree's pins ran from 5m37s to past a 10-minute cap."""
        cap = _workflows.job('unit-tests.yml', 'project-tests')['timeout-minutes']
        self.assertIsInstance(cap, int)
        self.assertGreaterEqual(cap, 20)

    def test_sdist_tests_keeps_at_least_project_tests_cap(self) -> None:
        """#607: Project tests' 20 minutes, since the suite from the sdist passed in up to 7m57s and ran past 10."""
        cap = _workflows.job('unit-tests.yml', 'sdist-tests')['timeout-minutes']
        self.assertIsInstance(cap, int)
        self.assertGreaterEqual(cap, _workflows.job('unit-tests.yml', 'project-tests')['timeout-minutes'])


if __name__ == '__main__':
    unittest.main()
