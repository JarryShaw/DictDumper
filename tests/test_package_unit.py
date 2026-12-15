"""The ``dictdumper`` package as a whole: what it exports, how it imports, its signatures, and that it ships typed."""

import ast
import importlib
import importlib.resources
import inspect
import pkgutil
import subprocess  # nosec: B404
import sys
import types
import unittest
from typing import Any, Callable

import dictdumper
import dictdumper.dumper


class TestVueJSRemoved(unittest.TestCase):
    """``VueJS``, deprecated since 0.8.0, is gone along with its ``deprecated`` helper (#134)."""

    def test_module_is_gone(self) -> None:
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module('dictdumper.vuejs')

    def test_names_are_gone(self) -> None:
        self.assertFalse(hasattr(dictdumper, 'VueJS'))
        self.assertFalse(hasattr(dictdumper.dumper, 'deprecated'))


class TestLayout(unittest.TestCase):
    """The dumpers live in ``dictdumper.formats``, and what they share in ``dictdumper.utilities`` (#183)."""

    #: Where each class and helper is defined, by module.
    HOMES = {
        'dictdumper.dumper': ('Dumper',),
        'dictdumper.formats.json': ('JSON',),
        'dictdumper.formats.plist': ('PLIST',),
        'dictdumper.formats.tree': ('Tree',),
        'dictdumper.formats.xml': ('XML',),
        'dictdumper.utilities.datetime': ('format_date',),
        'dictdumper.utilities.escape': ('encode_string', 'encode_xml', 'escape_key'),
        'dictdumper.utilities.exceptions': ('DumperError', 'FormatError'),
        'dictdumper.utilities.io': ('Record',),
        'dictdumper.utilities.textwrap': ('indent',),
        'dictdumper.utilities.warnings': ('RegistryWarning', 'warn'),
    }

    def test_each_name_is_defined_in_its_home(self) -> None:
        for module, names in self.HOMES.items():
            for name in names:
                with self.subTest(name=f'{module}.{name}'):
                    self.assertEqual(getattr(importlib.import_module(module), name).__module__, module)
                    self.assertIn(name, importlib.import_module(module).__all__)

    def test_utilities_export_every_name_they_define(self) -> None:
        """A ``dictdumper.utilities`` module defines public names only, and lists each in ``__all__`` (#183)."""
        for path in sorted(importlib.resources.files('dictdumper.utilities').iterdir()):
            if path.name.endswith('.py') and path.name != '__init__.py':
                defined = set()
                for node in ast.parse(path.read_text(encoding='utf-8')).body:
                    if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                        defined.add(node.name)
                    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                        defined.update(target.id for target in targets if isinstance(target, ast.Name))
                defined.discard('__all__')
                module = importlib.import_module(f'dictdumper.utilities.{path.name.removesuffix(".py")}')
                with self.subTest(module=module.__name__):
                    self.assertEqual(sorted(module.__all__), sorted(defined))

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
        self.assertEqual(found, sorted({*self.HOMES, 'dictdumper.formats', 'dictdumper.utilities'}))
        for name in ('dictdumper', *found):
            with self.subTest(module=name):
                result = subprocess.run([sys.executable, '-W', 'error', '-c', f'import {name}'],  # nosec
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_utilities_import_nothing_else_of_the_package(self) -> None:
        """``dictdumper.utilities`` sits below the dumpers, so it imports only itself from ``dictdumper``."""
        for path in sorted(importlib.resources.files('dictdumper.utilities').iterdir()):
            if path.name.endswith('.py'):
                for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                    names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                             else [node.module or ''] if isinstance(node, ast.ImportFrom) else [])
                    for name in names:
                        if name.partition('.')[0] == 'dictdumper':
                            with self.subTest(file=path.name, line=node.lineno):
                                self.assertTrue(name.startswith('dictdumper.utilities.'), name)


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
        self.assertEqual(dictdumper.__all__, ['JSON', 'PLIST', 'Tree'])
        for name in ('Dumper', 'XML', 'JSON', 'PLIST', 'Tree', 'get_dumper'):
            with self.subTest(name=name):
                self.assertTrue(hasattr(dictdumper, name))


class TestSignatures(unittest.TestCase):
    """Each public signature takes its input positionally and a closed keyword set after it (#136)."""

    CLASSES = (dictdumper.Dumper, dictdumper.XML, dictdumper.JSON, dictdumper.PLIST, dictdumper.Tree)

    @staticmethod
    def params(func: Callable[..., Any], skip: int = 1) -> list[tuple[str, object]]:
        """Name and kind of each parameter of ``func``, past the first ``skip``."""
        return [(param.name, param.kind) for param in list(inspect.signature(func).parameters.values())[skip:]]

    def test_constructors_take_fname_alone(self) -> None:
        fname = [('fname', inspect.Parameter.POSITIONAL_OR_KEYWORD)]
        for cls in self.CLASSES:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls, skip=0), fname)
                self.assertIs(cls.__new__, object.__new__)  # so `__init__` alone holds the keyword set
                self.assertEqual(self.params(cls.__init__), fname)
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
        """``register`` takes a type and its entry, and ``get_dumper`` a format's name (#165)."""
        positional = inspect.Parameter.POSITIONAL_OR_KEYWORD
        for cls in self.CLASSES:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(self.params(cls.register, skip=0), [('type_', positional), ('encoder', positional)])
                self.assertIsNone(inspect.signature(cls.register).parameters['encoder'].default)
        self.assertEqual(self.params(dictdumper.get_dumper, skip=0), [('format', positional)])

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


class TestTyped(unittest.TestCase):
    """The package carries the PEP 561 marker, so type checkers read its annotations (#133)."""

    def test_py_typed_marker(self) -> None:
        self.assertTrue(importlib.resources.files('dictdumper').joinpath('py.typed').is_file())


if __name__ == '__main__':
    unittest.main()
