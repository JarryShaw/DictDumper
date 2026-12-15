# -*- coding: utf-8 -*-
"""#259: the conda recipe refuses a pypcapkit up to 1.11.2.

pypcapkit's conda builds up to 1.11.2 declare no dictdumper, so an installed 1.0
shadows the one they vendor. The recipe's ``run_constrained`` keeps 1.0 out of an
environment holding one; later builds constrain ``dictdumper <1`` themselves
(PyPCAPKit#3732).

"""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]

RECIPE = ROOT / 'conda' / 'dictdumper' / 'meta.yaml'

#: The newest pypcapkit whose conda build carries no ``dictdumper <1`` of its own.
LAST_UNCONSTRAINED = '1.11.2'


def requirements(key: str) -> list[str]:
    """The entries of the recipe's ``requirements.<key>`` list, in order."""
    # The recipe is Jinja-templated, so it is read as lines rather than as YAML.
    section = re.search(r'(?m)^requirements:\n((?:(?:  .*)?\n)*)', RECIPE.read_text(encoding='utf-8'))
    entries = section and re.search(rf'(?m)^  {re.escape(key)}:\n((?:    - .*\n)+)', section.group(1))
    return [line.strip()[2:] for line in entries.group(1).splitlines()] if entries else []


class RunConstrainedTests(unittest.TestCase):
    """``requirements.run_constrained`` in :file:`conda/dictdumper/meta.yaml`."""

    def setUp(self) -> None:
        if not RECIPE.is_file():
            self.skipTest('conda/ is not shipped in the source distribution')

    def test_pypcapkit_is_constrained_past_its_last_unconstrained_build(self) -> None:
        pypcapkit = [entry for entry in requirements('run_constrained') if entry.split()[0] == 'pypcapkit']
        self.assertEqual(pypcapkit, [f'pypcapkit >{LAST_UNCONSTRAINED}'])


if __name__ == '__main__':
    unittest.main()
