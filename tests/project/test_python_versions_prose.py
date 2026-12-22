# -*- coding: utf-8 -*-
"""#162: the prose that restates :file:`.github/python-versions.toml` agrees with it.

:file:`util/update_python_versions.py` regenerates each sentence and list in
its ``CLAIMS`` and ``REWRITERS`` from the file. Regenerating them from the file
as it stands must change nothing and leave nothing to edit by hand, so a hand
edit to either side that the other does not follow fails here. Python Versions'
``detect`` job runs this module in its audit, on the tree it rewrote.

"""

from __future__ import annotations

import importlib.util
import unittest
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from types import ModuleType

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'update_python_versions.py'


def load_script() -> 'ModuleType':
    """:file:`util/update_python_versions.py`, which is a script and not a package."""
    spec = importlib.util.spec_from_file_location('update_python_versions', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestTheProseStatesTheFile(unittest.TestCase):
    """Each file the script regenerates already says what the version file says."""

    def setUp(self) -> None:
        if not (ROOT / '.github').is_dir():
            self.skipTest('.github/ is not shipped in the source distribution')
        self.script = load_script()
        self.facts = self.script.make_facts(self.script.pv.load())

    def test_regenerating_the_prose_changes_nothing(self) -> None:
        paths = [path for path in self.script.TARGETS if path != self.script.TIER_FILE]
        self.assertTrue(paths)
        for path in paths:
            text = (ROOT / path).read_bytes().decode('utf-8')
            with self.subTest(path=path):
                self.assertEqual(self.script.regenerate(path, text, self.facts), (text, []))

    def test_every_claim_and_list_is_found(self) -> None:
        """Each claim and list is found in its live file, so none is left to edit by hand.

        :class:`tests.project.test_update_python_versions.TestTheProse` holds that
        one reworded out of its pattern is a problem, not a silent skip.

        """
        for path, claims in self.script.CLAIMS.items():
            text = (ROOT / path).read_text(encoding='utf-8')
            for claim in claims:
                with self.subTest(path=path, claim=claim.pattern):
                    _, problems = self.script.apply_claims(text, [claim], self.facts)
                    self.assertEqual(problems, [])
        for path, rewriters in self.script.REWRITERS.items():
            text = (ROOT / path).read_text(encoding='utf-8')
            for rewrite in rewriters:
                with self.subTest(path=path, rewrite=rewrite.__name__):
                    self.assertEqual(rewrite(text, self.facts)[1], [])


if __name__ == '__main__':
    unittest.main()
