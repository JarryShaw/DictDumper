"""The ``dictdumper`` package as a whole: what it exports, how it imports, and that it ships typed."""

import importlib
import importlib.resources
import subprocess  # nosec: B404
import sys
import unittest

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
        for name in ('Dumper', 'XML', 'JSON', 'PLIST', 'Tree'):
            with self.subTest(name=name):
                self.assertTrue(hasattr(dictdumper, name))


class TestTyped(unittest.TestCase):
    """The package carries the PEP 561 marker, so type checkers read its annotations (#133)."""

    def test_py_typed_marker(self) -> None:
        self.assertTrue(importlib.resources.files('dictdumper').joinpath('py.typed').is_file())


if __name__ == '__main__':
    unittest.main()
