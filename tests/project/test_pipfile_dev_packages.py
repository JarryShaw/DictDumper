"""#196: :file:`Pipfile`'s ``[dev-packages]`` carries the ``test`` extra.

CI installs :file:`pyproject.toml`'s ``test`` extra, and ``make``'s ``pipenv run``
targets resolve against ``[dev-packages]``. A package in the extra alone leaves a
``pipenv`` environment skipping tests CI runs: without PyYAML, the tests that
parse the workflows, the repository's other YAML files or the YAML format's
output skip. So every ``test`` extra entry is in ``[dev-packages]``, under the
extra's marker. The sdist ships no :file:`Pipfile`, so there the check skips.

"""

from __future__ import annotations

import pathlib
import tomllib
import unittest

from tests.project.test_docs_config import NAME, canonical

ROOT = pathlib.Path(__file__).resolve().parents[2]


def the_test_extra() -> dict[str, str | None]:
    """The ``test`` extra: each distribution's marker as written, or :data:`None`."""
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
    return {canonical(NAME.match(line).group(1)): line.partition(';')[2].strip() or None  # type: ignore[union-attr]
            for line in project['optional-dependencies']['test']}


def dev_packages() -> dict[str, str | None]:
    """:file:`Pipfile`'s ``[dev-packages]``: each distribution's marker as written, or :data:`None`."""
    pipfile = tomllib.loads((ROOT / 'Pipfile').read_text(encoding='utf-8'))
    return {canonical(name): spec.get('markers') if isinstance(spec, dict) else None
            for name, spec in pipfile['dev-packages'].items()}


class TestPipfileDevPackages(unittest.TestCase):
    """Every ``test`` extra entry is in ``[dev-packages]``, with the extra's marker."""

    def test_they_carry_the_test_extra(self) -> None:
        test = the_test_extra()
        self.assertTrue(test, 'the test extra names nothing')
        if not (ROOT / 'Pipfile').is_file():  # pragma: no cover
            self.skipTest('Pipfile is not present')
        pipfile = dev_packages()
        for name, marker in test.items():
            with self.subTest(name=name):
                self.assertIn(name, pipfile, f"the Pipfile's [dev-packages] does not carry {name}")
                self.assertEqual(pipfile[name], marker)


if __name__ == '__main__':
    unittest.main()
