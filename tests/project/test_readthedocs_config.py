# -*- coding: utf-8 -*-
"""#145: :file:`.readthedocs.yaml`, which Read the Docs builds each version from.

It builds :file:`docs/source/conf.py`, on a supported CPython, and installs what
the GitHub Pages build installs. Which versions the project builds is a setting
of the Read the Docs project that no test here can read.

"""

from __future__ import annotations

import unittest

from tests import _workflows
from tests.project.test_python_versions import checkout, python_versions

ROOT = _workflows.ROOT
CONFIG = ROOT / '.readthedocs.yaml'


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

    def test_it_installs_what_the_pages_build_does(self) -> None:
        requirements, package = self.config['python']['install']
        self.assertEqual(requirements, {'requirements': 'docs/requirements.txt'})
        self.assertIn(f"pip install -r {requirements['requirements']}\n", self.pages)
        self.assertEqual(package, {'method': 'pip', 'path': '.'})
        self.assertIn('pip install -e .\n', self.pages)


if __name__ == '__main__':
    unittest.main()
