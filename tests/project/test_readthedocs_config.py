# -*- coding: utf-8 -*-
"""#145: :file:`.readthedocs.yaml`, which Read the Docs builds each version from.

It builds :file:`docs/source/conf.py`, on a supported CPython that the Sphinx
:file:`docs/requirements.txt` pins supports, and installs what the GitHub Pages
build installs. That Sphinx's ``Requires-Python`` comes from its installed
metadata, so the check runs where that release is installed and skips elsewhere,
saying why. Which versions the project builds is a setting of the Read the Docs
project that no test here can read.

"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import re
import unittest

from tests import _workflows
from tests.project.test_python_versions import checkout, python_versions

ROOT = _workflows.ROOT
CONFIG = ROOT / '.readthedocs.yaml'
#: The requirements Read the Docs installs, whose Sphinx pin bounds its Python.
REQUIREMENTS = ROOT / 'docs' / 'requirements.txt'
#: Sphinx, whose installed metadata gives the ``Requires-Python`` of the release it is.
HAS_SPHINX = importlib.util.find_spec('sphinx') is not None
NO_SPHINX = 'Sphinx is not installed, so the Requires-Python of the release docs/requirements.txt pins is unknown'


class TestTheConfig(unittest.TestCase):

    def setUp(self) -> None:
        checkout()
        self.assertTrue(CONFIG.is_file(), f'{CONFIG.name} is missing, so Read the Docs cannot build a version')
        self.config = _workflows.load(CONFIG)
        # The Pages build's step that builds the documentation.
        (self.pages,) = [step['run'] for step in _workflows.steps('deploy-pages.yml', 'deploy-pages')
                         if 'make -C docs html' in step.get('run', '')]

    def test_it_is_a_version_2_sphinx_build(self) -> None:
        self.assertEqual(self.config['version'], 2)
        self.assertRegex(self.config['build']['os'], r'^ubuntu-\d\d\.04$')
        configuration = self.config['sphinx']['configuration']
        self.assertEqual(configuration, 'docs/source/conf.py')
        self.assertTrue((ROOT / configuration).is_file())

    def test_its_python_is_a_supported_cpython(self) -> None:
        version = self.config['build']['tools']['python']
        self.assertIsInstance(version, str, 'quote the version, or YAML reads 3.10 as 3.1')
        self.assertIn(version, python_versions.tier(python_versions.load(), 'cpython', 'supported'))

    @unittest.skipUnless(HAS_SPHINX, NO_SPHINX)
    def test_its_python_satisfies_the_pinned_sphinx(self) -> None:
        # Read the Docs installs the pinned release on this Python, and only its metadata gives its bound.
        pin = re.search(r'(?im)^sphinx==(\S+)\s*$', REQUIREMENTS.read_text(encoding='utf-8'))
        if pin is None:
            self.fail(f'{REQUIREMENTS.relative_to(ROOT).as_posix()} pins no Sphinx release')
        sphinx = importlib.metadata.metadata('Sphinx')
        # Not a skipUnless: #238's check reads whether an extra installs Sphinx, never which release.
        if sphinx['Version'] != pin[1]:
            self.skipTest(f"Sphinx {sphinx['Version']} is installed, not the {pin[1]} docs/requirements.txt pins")
        # A dependency of Sphinx, so installed wherever it is.
        from packaging.specifiers import SpecifierSet  # pylint: disable=import-outside-toplevel
        version = self.config['build']['tools']['python']
        self.assertIn(version, SpecifierSet(sphinx['Requires-Python']),
                      f'Read the Docs cannot install Sphinx {pin[1]} on Python {version}')

    def test_it_installs_what_the_pages_build_does(self) -> None:
        requirements, package = self.config['python']['install']
        self.assertEqual(requirements, {'requirements': 'docs/requirements.txt'})
        self.assertIn(f"pip install -r {requirements['requirements']}\n", self.pages)
        self.assertEqual(package, {'method': 'pip', 'path': '.'})
        self.assertIn('pip install -e .\n', self.pages)


if __name__ == '__main__':
    unittest.main()
