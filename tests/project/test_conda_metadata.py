# -*- coding: utf-8 -*-
"""#129: the conda recipe's summary and license are :file:`pyproject.toml`'s.

The recipe's ``about.summary`` and ``about.license`` are ``project.description``
and ``project.license``, compared as written. The source distribution ships no
:file:`conda/`, so the test skips there.

"""

from __future__ import annotations

import tomllib
import unittest

from tests.project.test_conda_links import RECIPE, ROOT, about


class AboutMetadataTests(unittest.TestCase):
    """``about.summary`` and ``about.license`` in :file:`conda/dictdumper/meta.yaml`."""

    def setUp(self) -> None:
        if not RECIPE.is_file():
            self.skipTest(f'{RECIPE.relative_to(ROOT).as_posix()} is not shipped in the source distribution')

    def test_summary_and_license_are_the_project_metadata(self) -> None:
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        found = about()
        # Quoted, since YAML reads a bare ': ' as a mapping.
        self.assertEqual({key: found.get(key) for key in ('summary', 'license')},
                         {'summary': f'"{project["description"]}"', 'license': project['license']})


if __name__ == '__main__':
    unittest.main()
