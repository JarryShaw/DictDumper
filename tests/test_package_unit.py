"""The ``dictdumper`` package as a whole: what it exports, how it imports, its signatures, and that it ships typed."""

from __future__ import annotations

import ast
import functools
import importlib
import importlib.metadata
import importlib.resources
import inspect
import pathlib
import pkgutil
import subprocess  # nosec: B404
import sys
import types
import unittest
from collections.abc import Callable
from typing import Any

import dictdumper
import dictdumper.dumper
import dictdumper.utilities.registry
from tests._support import DISTRIBUTION, NO_DISTRIBUTION


def package_files(package: str) -> Any:
    """The directory of ``package``, from :func:`importlib.resources.files` on Python 3.9 and later, and from the
    package's ``__file__`` before it (#639)."""
    if sys.version_info >= (3, 9):
        return importlib.resources.files(package)
    return pathlib.Path(importlib.import_module(package).__file__).parent


def module_stem(name: str) -> str:
    """``name``, a file name ending ``.py``, without its suffix, as :meth:`str.removesuffix` cuts it from Python 3.9."""
    return name.removesuffix('.py') if sys.version_info >= (3, 9) else name[:-len('.py')]


class TestVueJSRemoved(unittest.TestCase):
    """``VueJS``, deprecated since 0.8.0, is gone along with its ``deprecated`` helper (#134)."""

    def test_module_is_gone(self) -> None:
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module('dictdumper.vuejs')

    def test_names_are_gone(self) -> None:
        self.assertFalse(hasattr(dictdumper, 'VueJS'))
        self.assertFalse(hasattr(dictdumper.dumper, 'deprecated'))


class TestLayout(unittest.TestCase):
    """The dumpers live in ``dictdumper.formats``, their encoders in ``dictdumper.toolkit``, and what they share in
    ``dictdumper.utilities`` (#151, #183)."""

    #: The packages holding public helpers alone, and the ``dictdumper`` modules each may import.
    HELPERS = {
        'dictdumper.toolkit': ('dictdumper.toolkit.', 'dictdumper.utilities.'),
        'dictdumper.utilities': ('dictdumper.utilities.',),
    }

    #: Where each class and helper is defined, by module.
    HOMES = {
        'dictdumper.dumper': ('Dumper',),
        'dictdumper.formats.json': ('JSON',),
        'dictdumper.formats.jsonl': ('JSONL',),
        'dictdumper.formats.plist': ('PLIST',),
        'dictdumper.formats.toml': ('TOML',),
        'dictdumper.formats.tree': ('Tree',),
        'dictdumper.formats.xml': ('XML',),
        'dictdumper.formats.yaml': ('YAML',),
        'dictdumper.toolkit.dumper': ('encode_array', 'encode_complex', 'encode_deque', 'encode_enum', 'encode_items',
                                      'encode_namespace', 'encode_span', 'encode_text', 'encode_timedelta',
                                      'encode_timezone', 'encode_zone'),
        'dictdumper.toolkit.json': ('encode_bytes',),
        'dictdumper.toolkit.plist': ('encode_buffer', 'encode_none'),
        'dictdumper.toolkit.tree': ('encode_buffer',),
        'dictdumper.utilities.compat': ('add_note', 'entry_points', 'exact_bytes', 'member_name', 'union'),
        'dictdumper.utilities.datetime': ('format_date',),
        'dictdumper.utilities.encoding': ('format_chain', 'make_object'),
        'dictdumper.utilities.escape': ('encode_string', 'encode_xml', 'escape_key'),
        'dictdumper.utilities.exceptions': ('DumperError', 'FormatError'),
        'dictdumper.utilities.io': ('Record',),
        'dictdumper.utilities.registry': ('hold',),
        'dictdumper.utilities.spelling': ('spell',),
        'dictdumper.utilities.textwrap': ('indent',),
        'dictdumper.utilities.warnings': ('RegistryWarning', 'warn'),
    }

    def test_each_name_is_defined_in_its_home(self) -> None:
        for module, names in self.HOMES.items():
            for name in names:
                with self.subTest(name=f'{module}.{name}'):
                    self.assertEqual(getattr(importlib.import_module(module), name).__module__, module)
                    self.assertIn(name, importlib.import_module(module).__all__)

    @classmethod
    def bound(cls, body: list[ast.stmt], *, imports: bool = False) -> set[str]:
        """The names ``body`` binds by a class, a function or an assignment, and by an import too with ``imports``, as
        inside a module-level ``if`` or ``try`` a module picks each name by the Python running it (#639)."""
        names = set()
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names.update(target.id for target in targets if isinstance(target, ast.Name))
            elif imports and isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update((alias.asname or alias.name).partition('.')[0] for alias in node.names)
            elif isinstance(node, ast.If):
                names.update(cls.bound(node.body + node.orelse, imports=True))
            elif isinstance(node, ast.Try):
                handlers = [stmt for handler in node.handlers for stmt in handler.body]
                names.update(cls.bound(node.body + handlers + node.orelse + node.finalbody, imports=True))
        return names

    def test_helpers_export_every_name_they_define(self) -> None:
        """A ``dictdumper.toolkit`` or ``dictdumper.utilities`` module defines public names only, and lists each in
        ``__all__`` (#151, #183). A dunder, such as ``__all__`` or ``__lazy_modules__``, exports nothing (#581)."""
        for package in self.HELPERS:
            for path in sorted(package_files(package).iterdir()):
                if path.name.endswith('.py') and path.name != '__init__.py':
                    defined = self.bound(ast.parse(path.read_text(encoding='utf-8')).body)
                    defined = {name for name in defined if not (name.startswith('__') and name.endswith('__'))}
                    module = importlib.import_module(f'{package}.{module_stem(path.name)}')
                    with self.subTest(module=module.__name__):
                        self.assertEqual(sorted(module.__all__), sorted(defined))

    def test_toolkit_exports_each_encoder(self) -> None:
        """``dictdumper.toolkit`` re-exports each encoder, a format's under that format's name (#151)."""
        package = importlib.import_module('dictdumper.toolkit')
        expected = {}
        for module, names in self.HOMES.items():
            prefix, _, fmt = module.rpartition('.')
            if prefix == 'dictdumper.toolkit':
                for name in names:
                    alias = name if fmt == 'dumper' else f'{fmt}_{name}'
                    expected[alias] = getattr(importlib.import_module(module), name)
        self.assertEqual(sorted(package.__all__), sorted(expected))
        for name, func in expected.items():
            with self.subTest(name=name):
                self.assertIs(getattr(package, name), func)

    def test_toolkit_exports_each_format_encoder_under_its_prefix(self) -> None:
        """``dictdumper.toolkit`` re-exports each name of a format module's ``__all__`` as ``<format>_<name>``, and
        lists no other name but ``toolkit.dumper``'s, each found from the modules rather than ``HOMES`` (#637)."""
        package = importlib.import_module('dictdumper.toolkit')
        expected: dict[str, Any] = {}
        for info in pkgutil.iter_modules(package.__path__, f'{package.__name__}.'):
            fmt = info.name.rpartition('.')[2]
            if fmt != 'dumper':
                module = importlib.import_module(info.name)
                expected.update({f'{fmt}_{name}': getattr(module, name) for name in module.__all__})
        self.assertTrue(expected, 'found no format module under dictdumper.toolkit')
        listed = set(package.__all__) - set(importlib.import_module('dictdumper.toolkit.dumper').__all__)
        self.assertEqual(sorted(set(expected) - listed), [], 'a format encoder with no prefixed re-export')
        self.assertEqual(sorted(listed - set(expected)), [], 'a re-export no format module lists')
        self.assertEqual(sorted(name for name, func in expected.items() if getattr(package, name, None) is not func),
                         [], 'a re-export bound to another object')

    def test_flat_modules_are_gone(self) -> None:
        """The modules 0.8.5 shipped the dumpers in are removed, with no alias (#183)."""
        for name in ('json', 'plist', 'tree', 'xml'):
            with self.subTest(module=f'dictdumper.{name}'):
                with self.assertRaises(ModuleNotFoundError):
                    importlib.import_module(f'dictdumper.{name}')
                self.assertFalse(hasattr(dictdumper, name))

    def test_each_module_imports_first_in_a_fresh_interpreter(self) -> None:
        """No import cycle, whichever module a program imports first."""
        found = sorted(info.name for info in pkgutil.walk_packages(dictdumper.__path__, 'dictdumper.'))
        self.assertEqual(found, sorted({*self.HOMES, *self.HELPERS, 'dictdumper.formats'}))
        for name in ('dictdumper', *found):
            with self.subTest(module=name):
                result = subprocess.run([sys.executable, '-W', 'error', '-c', f'import {name}'],  # nosec
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_helpers_import_only_what_sits_below(self) -> None:
        """``dictdumper.utilities`` imports only itself from ``dictdumper``, and ``dictdumper.toolkit`` only itself and
        the utilities, so neither imports a dumper (#151, #183)."""
        for package, allowed in self.HELPERS.items():
            for path in sorted(package_files(package).iterdir()):
                if path.name.endswith('.py'):
                    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                        names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                                 else [node.module or ''] if isinstance(node, ast.ImportFrom) else [])
                        for name in names:
                            if name.partition('.')[0] == 'dictdumper':
                                with self.subTest(package=package, file=path.name, line=node.lineno):
                                    self.assertTrue(name.startswith(allowed), name)


class TestImport(unittest.TestCase):
    """Importing the package is clean (#134)."""

    def test_import_raises_no_warning(self) -> None:
        """A fresh interpreter imports the package with every warning an error."""
        code = 'import dictdumper; print(dictdumper.__file__)'
        result = subprocess.run([sys.executable, '-W', 'error', '-c', code],  # nosec
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), dictdumper.__file__)

    def test_exports(self) -> None:
        self.assertEqual(dictdumper.__all__, ['JSON', 'JSONL', 'PLIST', 'TOML', 'Tree', 'YAML'])
        for name in ('Dumper', 'XML', 'JSON', 'JSONL', 'PLIST', 'TOML', 'Tree', 'YAML', 'get_dumper',
                     'register_dumper'):
            with self.subTest(name=name):
                self.assertTrue(hasattr(dictdumper, name))

    def test_formats_exports(self) -> None:
        """``dictdumper.formats`` exports ``get_dumper`` and ``register_dumper``, and a star import gives those alone
        (#165, #348)."""
        package = importlib.import_module('dictdumper.formats')
        self.assertEqual(package.__all__, ['get_dumper', 'register_dumper'])
        for name in package.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(package, name))
        namespace: dict[str, Any] = {}
        exec('from dictdumper.formats import *', namespace)  # pylint: disable=exec-used  # nosec: B102
        del namespace['__builtins__']
        self.assertEqual(namespace, {'get_dumper': package.get_dumper, 'register_dumper': package.register_dumper})

    def test_loads_no_sax_utilities(self) -> None:
        """The XML escape is the package's own, so the import loads neither ``xml.sax.saxutils`` nor the
        ``urllib.request`` it imports (#581)."""
        code = ('import sys, dictdumper; print(dictdumper.__file__); '
                "print([name for name in ('xml.sax.saxutils', 'urllib.request') if name in sys.modules])")
        result = subprocess.run([sys.executable, '-c', code],  # nosec
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [dictdumper.__file__, '[]'])


class TestLazyImports(unittest.TestCase):
    """``inspect`` and ``importlib.metadata`` load on first use on Python 3.15, through ``__lazy_modules__`` (PEP 810),
    which earlier Pythons ignore (#581)."""

    #: The modules a ``dictdumper`` module imports lazily wherever it imports them at module level.
    LAZY = ('importlib.metadata', 'inspect')

    def test_each_module_lists_them_before_its_imports(self) -> None:
        """A module importing one at module level lists it in ``__lazy_modules__``, assigned above its first import
        but ``from __future__``, which must come first (#639), and lists nothing it does not import."""
        found = sorted(info.name for info in pkgutil.walk_packages(dictdumper.__path__, 'dictdumper.'))
        users = []
        for name in ('dictdumper', *found):
            body = ast.parse(inspect.getsource(importlib.import_module(name))).body
            imported = {alias.name for node in body if isinstance(node, ast.Import) for alias in node.names}
            listed = [node for node in body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == '__lazy_modules__'
                              for target in node.targets)]
            with self.subTest(module=name):
                wanted = sorted(imported.intersection(self.LAZY))
                if not wanted and not listed:
                    continue
                users.append(name)
                self.assertEqual(len(listed), 1)
                self.assertEqual(sorted(ast.literal_eval(listed[0].value)), wanted)
                first = min(node.lineno for node in body if isinstance(node, (ast.Import, ast.ImportFrom))
                            and not (isinstance(node, ast.ImportFrom) and node.module == '__future__'))
                self.assertLess(listed[0].lineno, first)
        self.assertEqual(users, ['dictdumper.utilities.compat', 'dictdumper.utilities.warnings'])

    @unittest.skipIf(sys.version_info < (3, 15), 'Python 3.15 implements PEP 810')
    def test_loaded_on_first_use(self) -> None:
        """Importing the package loads neither; finding a format by entry point loads ``importlib.metadata``, and a
        warning ``inspect``."""
        code = '\n'.join((
            'import sys, warnings, dictdumper',
            'from dictdumper.utilities.exceptions import FormatError',
            'from dictdumper.utilities.warnings import warn',
            'print(dictdumper.__file__)',
            f'lazy = {self.LAZY!r}',
            'print([name in sys.modules for name in lazy])',
            'try:',
            "    dictdumper.get_dumper('no such format')",
            'except FormatError:',
            '    pass',
            'print([name in sys.modules for name in lazy])',
            'with warnings.catch_warnings():',
            "    warnings.simplefilter('ignore')",
            "    warn('message')",
            'print([name in sys.modules for name in lazy])',
        ))
        result = subprocess.run([sys.executable, '-c', code],  # nosec
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         [dictdumper.__file__, '[False, False]', '[True, False]', '[True, True]'])


class TestSignatures(unittest.TestCase):
    """Each public signature takes its input positionally and a closed keyword set after it (#136)."""

    CLASSES = (dictdumper.Dumper, dictdumper.XML, dictdumper.JSON, dictdumper.JSONL, dictdumper.PLIST, dictdumper.TOML,
               dictdumper.Tree, dictdumper.YAML)

    @staticmethod
    def params(func: Callable[..., Any], skip: int = 1) -> list[tuple[str, object]]:
        """Name and kind of each parameter of ``func``, past the first ``skip``."""
        return [(param.name, param.kind) for param in list(inspect.signature(func).parameters.values())[skip:]]

    def test_constructors_take_fname_then_keywords(self) -> None:
        """Each constructor takes ``fname``, and Tree its ``width`` after it, keyword-only (#355)."""
        fname = [('fname', inspect.Parameter.POSITIONAL_OR_KEYWORD)]
        for cls in self.CLASSES:
            want = fname + [('width', inspect.Parameter.KEYWORD_ONLY)] * (cls is dictdumper.Tree)
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls, skip=0), want)
                self.assertIs(cls.__new__, object.__new__)  # so `__init__` alone holds the keyword set
                self.assertEqual(self.params(cls.__init__), want)
                self.assertEqual(self.params(cls._dump_header), [])  # pylint: disable=protected-access

    def test_name_is_keyword_only(self) -> None:
        for cls in self.CLASSES:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls.__call__), [
                    ('value', inspect.Parameter.POSITIONAL_OR_KEYWORD),
                    ('name', inspect.Parameter.KEYWORD_ONLY),
                ])
                self.assertIsNone(inspect.signature(cls.__call__).parameters['name'].default)

    def test_format_hooks(self) -> None:
        """A format's hooks take inputs positionally, and ``write_block`` takes ``name`` as ``__call__`` does (#165)."""
        positional = inspect.Parameter.POSITIONAL_OR_KEYWORD
        for cls in self.CLASSES:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls.write_block), [
                    ('value', positional),
                    ('file', positional),
                    ('name', inspect.Parameter.KEYWORD_ONLY),
                ])
                self.assertEqual(self.params(cls.write), [('o', positional), ('file', positional)])
                self.assertEqual(self.params(cls.encode), [('o', positional)])

    def test_instance_hooks(self) -> None:
        """``object_hook`` and ``default`` stay, as instance methods a subclass overrides (#165)."""
        for cls in self.CLASSES:
            for name in ('object_hook', 'default'):
                with self.subTest(cls=cls.__name__, name=name):
                    self.assertIsInstance(inspect.getattr_static(cls, name), types.FunctionType)
                    self.assertEqual(self.params(getattr(cls, name)), [('o', inspect.Parameter.POSITIONAL_OR_KEYWORD)])

    def test_registry_signatures(self) -> None:
        """``register`` takes a type and its entry, ``get_dumper`` a format's name (#165), and ``register_dumper`` a
        format's name and its dumper (#348)."""
        positional = inspect.Parameter.POSITIONAL_OR_KEYWORD
        for cls in self.CLASSES:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls.register, skip=0), [('type_', positional), ('encoder', positional)])
                self.assertIsNone(inspect.signature(cls.register).parameters['encoder'].default)
        self.assertEqual(self.params(dictdumper.get_dumper, skip=0), [('format', positional)])
        self.assertEqual(self.params(dictdumper.register_dumper, skip=0),
                         [('format', positional), ('dumper', positional)])

    def test_old_hooks_are_gone(self) -> None:
        """The registry replaces the private dispatch helpers (#165)."""
        for cls in self.CLASSES:
            for name in ('_encode_value', '_encode_func', '_append_value'):
                with self.subTest(cls=cls.__name__, name=name):
                    self.assertFalse(hasattr(cls, name))

    def test_make_object_takes_any_field(self) -> None:
        """Its keywords are the record's fields rather than options, so they stay open."""
        self.assertEqual(self.params(dictdumper.Dumper.make_object, skip=0), [
            ('o', inspect.Parameter.POSITIONAL_OR_KEYWORD),
            ('value', inspect.Parameter.POSITIONAL_OR_KEYWORD),
            ('fields', inspect.Parameter.VAR_KEYWORD),
        ])

    def test_check_newline_and_hold_take_their_options_keyword_only(self) -> None:
        """``check_newline`` takes its ``width`` (#355), and ``hold`` its ``stacklevel``, after a ``*``."""
        positional, keyword = inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY
        self.assertEqual(self.params(dictdumper.Tree.check_newline, skip=0),
                         [('value', positional), ('width', keyword)])
        self.assertEqual(self.params(dictdumper.utilities.registry.hold, skip=0),
                         [('format', positional), ('dumper', positional), ('stacklevel', keyword)])


class TestTyped(unittest.TestCase):
    """The package carries the PEP 561 marker, so type checkers read its annotations (#133)."""

    def test_py_typed_marker(self) -> None:
        self.assertTrue(package_files('dictdumper').joinpath('py.typed').is_file())

    @unittest.skipIf(DISTRIBUTION is None, NO_DISTRIBUTION)
    def test_classified_as_typed(self) -> None:
        """The distribution's classifiers include ``Typing :: Typed``, which PyPI's search filters on (#383)."""
        self.assertIn('Typing :: Typed', importlib.metadata.metadata('dictdumper').get_all('Classifier', []))

    def test_blocks_take_any_key_and_name(self) -> None:
        """``__call__`` and ``write_block`` take keys and a block name of any type, as the formats write them (#333).

        The dict writer a format hands the block to takes its keys likewise. An annotation is text (#639), which
        ``inspect.signature`` evaluates from Python 3.10; before it, the text is what is compared.
        """
        if sys.version_info >= (3, 10):
            signature, mapping, anything = functools.partial(inspect.signature, eval_str=True), dict[Any, Any], object
        else:
            signature, mapping, anything = inspect.signature, 'dict[Any, Any]', 'object'
        for cls in TestSignatures.CLASSES:
            for func in (cls.__call__, cls.write_block):
                with self.subTest(cls=cls.__name__, func=func.__name__):
                    params = signature(func).parameters
                    self.assertEqual(params['value'].annotation, mapping)
                    self.assertEqual(params['name'].annotation, anything)
            if (writer := vars(cls)['__type__'].get(dict)) is not None:
                with self.subTest(cls=cls.__name__, func=writer):
                    self.assertEqual(signature(getattr(cls, writer)).parameters['value'].annotation, mapping)


if __name__ == '__main__':
    unittest.main()
