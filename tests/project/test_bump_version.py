"""#129: :file:`util/bump_version.py` reads the tree, and moves :file:`CITATION.cff`.

Every test but :class:`RepositoryCitationTests` works on scratch files:
:func:`~bump_version.main` is given ``--init`` and ``--citation``, or a copy of
the script runs in a scratch tree, so no test rewrites the checkout running it.
:class:`RepositoryCitationTests` reads the real files and fails when the citation
drifts from ``__version__`` or dates it otherwise than its changelog entry, or when
:file:`SECURITY.md`'s ``current stable`` row names another line, as a hand-made
bump leaves them.

"""

from __future__ import annotations

import ast
import contextlib
import datetime
import importlib.util
import io
import os
import pathlib
import re
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from packaging.version import Version

from tests._util_floors import skip_unless_util_latest
from tests._workflows import HAS_YAML, NO_YAML

if TYPE_CHECKING:
    from types import ModuleType

ROOT = pathlib.Path(__file__).resolve().parents[2]

#: :file:`util/bump_version.py`.
SCRIPT = ROOT / 'util' / 'bump_version.py'

#: A minimal Citation File Format 1.2.0 document, with two traps: ``cff-version``
#: at column zero, which must never move, and an indented ``version`` belonging to
#: a reference.
FIXTURE = """\
# A comment that has to survive the rewrite.
cff-version: 1.2.0
message: If you use this software, please cite it as below.
title: Fixture
type: software
authors:
  - given-names: Ada
    family-names: Lovelace
license: BSD-3-Clause
version: 0.8.5
date-released: '2026-10-30'
references:
  - type: software
    title: Some Dependency
    version: 9.9.9
"""

#: A module whose ``__version__`` assignment has statements after it, so a
#: rewrite that drops the assignment's terminator joins the next line onto it.
INIT_TAIL = """\
__all__ = ['JSON', 'PLIST', 'Tree']

# version string
__version__ = '0.8.5'

# A statement after the assignment.
__all__.sort()
"""


def load_source(path: pathlib.Path, name: str) -> ModuleType:
    """Load the script at ``path`` as module ``name``, with its directory on :data:`sys.path`."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


skip_unless_util_latest('util/bump_version.py')
#: Its bump runs under a ``__main__`` guard, so loading it writes nothing.
bump_version = load_source(SCRIPT, 'bump_version')


def utc_today() -> datetime.date:
    return datetime.datetime.now(datetime.timezone.utc).date()


class ScratchMixin:
    """Gives each test a scratch directory."""

    def setUp(self) -> None:
        self.tmp_path = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-bump-version-')))

    def write(self, text: str, name: str) -> pathlib.Path:
        path = self.tmp_path / name
        path.write_bytes(text.encode('utf-8'))
        return path


class CitationVersionTests(unittest.TestCase):
    """The ``version`` field."""

    def test_the_version_field_moves(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14')

        self.assertIn('\nversion: 0.8.5.post1\n', rewritten)
        self.assertNotIn('\nversion: 0.8.5\n', rewritten)

    def test_the_format_version_does_not_move(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14')

        self.assertIn('\ncff-version: 1.2.0\n', rewritten)

    def test_an_indented_version_belongs_to_its_reference(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14')

        self.assertIn('\n    version: 9.9.9\n', rewritten)

    def test_a_file_with_no_version_field_is_refused(self) -> None:
        # A space before the colon is valid YAML this rewrite does not read, so it
        # is refused rather than passed over.
        for text in (FIXTURE.replace('version: 0.8.5\n', ''), FIXTURE.replace('version: 0.8.5', 'version : 0.8.5')):
            with self.subTest(text=text):
                with self.assertRaises(bump_version.CitationFieldError) as error:
                    bump_version.plan_citation(text, '0.8.5.post1', '2026-12-14')
                self.assertIn('version:', str(error.exception))

    def test_the_refusal_is_a_runtime_error(self) -> None:
        self.assertTrue(issubclass(bump_version.CitationFieldError, RuntimeError))


class CitationDateTests(unittest.TestCase):
    """The ``date-released`` field."""

    def test_the_release_date_moves_with_the_version(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14')

        self.assertIn("\ndate-released: '2026-12-14'\n", rewritten)

    def test_the_release_date_defaults_to_today_in_utc(self) -> None:
        opened = utc_today()
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1')
        closed = utc_today()

        # Both bounds, so a run straddling UTC midnight does not flake.
        self.assertTrue(any(f"\ndate-released: '{day.isoformat()}'\n" in rewritten for day in (opened, closed)),
                        rewritten)

    def test_a_file_without_a_release_date_does_not_gain_one(self) -> None:
        without = FIXTURE.replace("date-released: '2026-10-30'\n", '')

        rewritten = bump_version.plan_citation(without, '0.8.5.post1', '2026-12-14')

        self.assertNotIn('date-released', rewritten)

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_the_rewritten_fields_load_as_strings(self) -> None:
        import yaml  # pylint: disable=import-outside-toplevel

        loaded = yaml.safe_load(bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14'))

        self.assertEqual(loaded['version'], '0.8.5.post1')
        self.assertEqual(loaded['date-released'], '2026-12-14')
        self.assertEqual(loaded['cff-version'], '1.2.0')


class CitationFormattingTests(unittest.TestCase):
    """Everything the rewrite leaves as it found it."""

    def test_only_the_two_fields_change(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE, '0.8.5.post1', '2026-12-14')

        moved = [(a, b) for a, b in zip(FIXTURE.splitlines(), rewritten.splitlines(), strict=True) if a != b]
        self.assertEqual(moved, [
            ('version: 0.8.5', 'version: 0.8.5.post1'),
            ("date-released: '2026-10-30'", "date-released: '2026-12-14'"),
        ])

    def test_each_field_keeps_its_quoting(self) -> None:
        quoted = FIXTURE.replace('version: 0.8.5', "version: '0.8.5'").replace(
            "date-released: '2026-10-30'", 'date-released: "2026-10-30"')

        rewritten = bump_version.plan_citation(quoted, '0.8.5.post1', '2026-12-14')

        self.assertIn("\nversion: '0.8.5.post1'\n", rewritten)
        self.assertIn('\ndate-released: "2026-12-14"\n', rewritten)
        # Unquoted, as CITATION.cff writes its version, a value that starts and ends alike, such as 1.0.0a1,
        # is no quoted one.
        bare = FIXTURE.replace('version: 0.8.5', 'version: 1.0.0a1')
        self.assertIn('\nversion: 1.0.0\n', bump_version.plan_citation(bare, '1.0.0', '2026-12-14'))

    def test_a_trailing_comment_after_a_quoted_value_is_lost_and_the_quoting_kept(self) -> None:
        commented = FIXTURE.replace('version: 0.8.5', 'version: "0.8.5"  # the release').replace(
            "date-released: '2026-10-30'", "date-released: '2026-10-30'  # the day")

        rewritten = bump_version.plan_citation(commented, '0.8.5.post1', '2026-12-14')

        self.assertIn('\nversion: "0.8.5.post1"\ndate-released: \'2026-12-14\'\nreferences:\n', rewritten)

    def test_a_quoted_value_holding_its_own_quote_keeps_its_quotes(self) -> None:
        # YAML doubles a single quote inside a single-quoted scalar and escapes a
        # double one, so the quote can recur before the closing one.
        rows = (
            ("version: '0.8''5'", "\nversion: '0.8.5.post1'\n"),
            ("version: '0.8''5'  # it's quoted", "\nversion: '0.8.5.post1'\n"),
            ('version: "0.8\\"5"  # say "quoted"', '\nversion: "0.8.5.post1"\n'),
        )
        for spelling, wanted in rows:
            with self.subTest(spelling=spelling):
                rewritten = bump_version.plan_citation(
                    FIXTURE.replace('version: 0.8.5', spelling), '0.8.5.post1', '2026-12-14')

                self.assertIn(wanted, rewritten)

    def test_a_bare_value_with_a_quote_in_its_comment_stays_bare(self) -> None:
        # Only a quote opening the value makes it quoted, not one in a comment.
        commented = FIXTURE.replace('version: 0.8.5', 'version: 0.8.5  # "bare"')

        rewritten = bump_version.plan_citation(commented, '0.8.5.post1', '2026-12-14')

        self.assertIn('\nversion: 0.8.5.post1\n', rewritten)

    def test_a_trailing_comment_is_lost(self) -> None:
        # An acknowledged limit: telling it from a ``#`` in a quoted scalar needs
        # the YAML round trip this rewrite avoids.
        commented = FIXTURE.replace('version: 0.8.5', 'version: 0.8.5  # a comment')

        rewritten = bump_version.plan_citation(commented, '0.8.5.post1', '2026-12-14')

        self.assertIn('\nversion: 0.8.5.post1\n', rewritten)

    def test_crlf_endings_and_a_missing_final_newline_survive(self) -> None:
        rewritten = bump_version.plan_citation(FIXTURE.replace('\n', '\r\n'), '0.8.5.post1', '2026-12-14')
        self.assertIn('\r\nversion: 0.8.5.post1\r\n', rewritten)
        self.assertEqual(rewritten.count('\r\n'), rewritten.count('\n'))

        rewritten = bump_version.plan_citation('cff-version: 1.2.0\nversion: 0.8.5', '0.8.5.post1', '2026-12-14')
        self.assertEqual(rewritten, 'cff-version: 1.2.0\nversion: 0.8.5.post1')


class ReadCitationTests(ScratchMixin, unittest.TestCase):
    """What :func:`~bump_version.read_citation` reports."""

    def read(self, path: pathlib.Path) -> tuple[str | None, str]:
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            text = bump_version.read_citation(path)
        return text, stderr.getvalue()

    def test_an_absent_file_is_reported_and_skipped(self) -> None:
        missing = self.tmp_path / 'CITATION.cff'

        text, stderr = self.read(missing)

        self.assertIsNone(text)
        self.assertIn(f'{missing} is absent', stderr)

    def test_a_present_file_is_returned_verbatim(self) -> None:
        text = FIXTURE.replace('\n', '\r\n')

        self.assertEqual(self.read(self.write(text, 'CITATION.cff')), (text, ''))

    def test_a_file_without_a_release_date_is_reported(self) -> None:
        without = FIXTURE.replace("date-released: '2026-10-30'\n", '')

        text, stderr = self.read(self.write(without, 'CITATION.cff'))

        self.assertEqual(text, without)
        self.assertIn("'date-released:'", stderr)


class VersionBumpTests(unittest.TestCase):
    """:func:`~bump_version.bump`, the version arithmetic."""

    def test_each_counter_goes_up_by_one(self) -> None:
        for current, bumped in (('1.0.0b4', '1.0.0b5'), ('1.0.0a1', '1.0.0a2'), ('1.0.0rc1', '1.0.0rc2'),
                                ('1.0.0.dev1', '1.0.0.dev2'), ('0.8.5.post42', '0.8.5.post43'),
                                ('0.8.5', '0.8.5.post1')):
            with self.subTest(current=current):
                self.assertEqual(bump_version.bump(current), bumped)

    def test_a_development_release_keeps_its_pre_and_post_segments(self) -> None:
        self.assertEqual(bump_version.bump('1.0.0rc1.dev2'), '1.0.0rc1.dev3')
        self.assertEqual(bump_version.bump('1.0.0.post1.dev0'), '1.0.0.post1.dev1')
        self.assertEqual(bump_version.bump('1.0.0rc1.post1.dev2'), '1.0.0rc1.post1.dev3')

    def test_every_dev_bump_sorts_after_its_input(self) -> None:
        for epoch in ('', '1!'):
            for pre in ('', 'a1', 'b2', 'rc1'):
                for post in ('', '.post1'):
                    current = f'{epoch}1.0.0{pre}{post}.dev2'
                    with self.subTest(current=current):
                        self.assertGreater(Version(bump_version.bump(current)), Version(current))

    def test_every_bumped_version_carries_a_non_numeric_suffix(self) -> None:
        # Which is what lets ``version`` stay unquoted in YAML.
        for current in ('1.0.0b4', '1.0.0.dev1', '0.8.5.post42', '0.8.5', '2.0', '3'):
            with self.subTest(current=current):
                self.assertRegex(bump_version.bump(current), r'[a-z]')


class InitRewriteTests(ScratchMixin, unittest.TestCase):
    """:func:`~bump_version.rewrite_init`, which keeps every other line."""

    def bump_tail(self, ending: str) -> tuple[bytes, bytes]:
        """Bump :data:`INIT_TAIL`, with ``ending`` terminators, three times."""
        path = self.write(INIT_TAIL.replace('\n', ending), 'init.py')
        before = path.read_bytes()
        for version in ('0.8.5.post1', '0.8.5.post2', '0.8.5.post3'):
            bump_version.rewrite_init(path, version)
        return before, path.read_bytes()

    def test_only_the_assignment_moves(self) -> None:
        for ending in ('\n', '\r\n'):
            with self.subTest(ending=ending):
                before, after = self.bump_tail(ending)

                expected = [f"__version__ = '0.8.5.post3'{ending}".encode('utf-8')
                            if line.startswith(b'__version__') else line
                            for line in before.splitlines(keepends=True)]
                self.assertEqual(after.splitlines(keepends=True), expected)
                ast.parse(after)

    def test_a_missing_final_newline_is_not_added(self) -> None:
        path = self.write("# version string\n__version__ = '0.8.5'", 'init.py')

        bump_version.rewrite_init(path, '0.8.5.post1')

        self.assertEqual(path.read_bytes(), b"# version string\n__version__ = '0.8.5.post1'")

    def assertRefused(self, text: str, fragment: str) -> None:
        """Bumping a file holding ``text`` raises naming ``fragment``, and leaves it as it was."""
        path = self.write(text, 'init.py')

        with self.assertRaises(RuntimeError) as error:
            bump_version.rewrite_init(path, '0.8.5.post1')

        self.assertIn(fragment, str(error.exception))
        self.assertEqual(path.read_bytes(), text.encode('utf-8'))

    def test_a_rewrite_that_would_not_parse_is_refused(self) -> None:
        # The line rewrite keeps only the first line of a value spanning lines.
        self.assertRefused("__version__ = (\n    '0.8.5'\n)\n", 'would not read back')

    def test_a_rewrite_that_would_not_hold_the_version_is_refused(self) -> None:
        # Not at the start of its line, so the rewrite never reaches it.
        self.assertRefused("__all__ = []; __version__ = '0.8.5'\n", "would assign '0.8.5'")


class VersionReadTests(ScratchMixin, unittest.TestCase):
    """:func:`~bump_version.current_version`, which reads the file through :mod:`ast`."""

    def read(self, text: str) -> str:
        return bump_version.current_version(self.write(text, 'init.py'))

    def test_a_plain_assignment_is_read(self) -> None:
        self.assertEqual(self.read(INIT_TAIL), '0.8.5')
        # Beside assignments to an attribute, an item and several names, which assign no __version__.
        self.assertEqual(self.read("import os\nos.sep = '/'\nos.environ['X'] = '1'\nfirst, second = 1, 2\n"
                                   "__version__ = '0.8.5'\n"), '0.8.5')
        # And one naming it among other names.
        self.assertEqual(self.read("__version__ = VERSION = '0.8.5'\n"), '0.8.5')

    def test_the_last_assignment_counts(self) -> None:
        """As on import, so a later one is read, and refused if it is no string literal."""
        self.assertEqual(self.read("__version__ = '0.8.4'\n__version__ = '0.8.5'\n"), '0.8.5')
        with self.assertRaisesRegex(RuntimeError, 'assigns __version__ VERSION, not a string literal'):
            self.read("__version__ = '0.8.5'\n__version__ = VERSION\n")

    def test_a_trailing_comment_is_not_read_as_the_version(self) -> None:
        self.assertEqual(self.read("__version__ = '0.8.5.post2'# a comment\n"), '0.8.5.post2')

    def test_a_file_without_the_assignment_is_refused(self) -> None:
        for text in ('# nothing here\n', "def f():\n    __version__ = '0.8.5'\n", '__version_info__ = (0, 8, 5)\n'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(RuntimeError, 'no module-level __version__ assignment'):
                    self.read(text)

    def test_a_value_that_is_not_a_string_is_refused(self) -> None:
        for text in ('__version__ = VERSION\n', '__version__ = 0.8\n'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(RuntimeError, 'not a string literal'):
                    self.read(text)

    def test_a_file_that_does_not_parse_is_refused(self) -> None:
        with self.assertRaises(SyntaxError):
            self.read("__version__ = '0.8.5'__all__ = []\n")

    def test_the_tree_is_read_not_the_installed_package(self) -> None:
        # An installed dictdumper elsewhere on sys.path must not answer for the tree.
        init = ROOT / 'dictdumper' / '__init__.py'
        declared = re.search(r"^__version__ = '([^']+)'", init.read_text(encoding='utf-8'), re.MULTILINE)
        assert declared is not None
        installed = type(sys)('dictdumper')
        installed.__version__ = '0.0.0'  # type: ignore[attr-defined]
        with mock.patch.dict(sys.modules, {'dictdumper': installed}):
            self.assertEqual(bump_version.current_version(), declared.group(1))
        self.assertEqual(bump_version.INIT, init)
        self.assertEqual(bump_version.CITATION, ROOT / 'CITATION.cff')


class BumpRunTests(ScratchMixin, unittest.TestCase):
    """:func:`~bump_version.main` over a scratch tree."""

    def setUp(self) -> None:
        super().setUp()
        self.citation = self.write(FIXTURE, 'CITATION.cff')
        self.init = self.write(INIT_TAIL, 'init.py')
        self.output = self.write('', 'github-output')

    def args(self, *extra: str) -> list[str]:
        return ['--init', str(self.init), '--citation', str(self.citation), *extra]

    def main(self, *extra: str) -> int:
        with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(self.output)}):
            return bump_version.main(self.args(*extra))

    def assertUntouched(self, init: str = INIT_TAIL) -> None:
        self.assertEqual(self.init.read_text(encoding='utf-8'), init)
        self.assertEqual(self.citation.read_text(encoding='utf-8'), FIXTURE)
        self.assertEqual(self.output.read_text(encoding='utf-8'), '')

    def test_a_bump_moves_the_version_and_the_citation(self) -> None:
        opened = utc_today()
        self.assertEqual(self.main(), 0)
        closed = utc_today()

        self.assertEqual(bump_version.current_version(self.init), '0.8.5.post1')
        written = self.citation.read_text(encoding='utf-8')
        self.assertIn('\nversion: 0.8.5.post1\n', written)
        self.assertTrue(any(f"\ndate-released: '{day.isoformat()}'\n" in written for day in (opened, closed)),
                        written)
        self.assertEqual(self.output.read_text(encoding='utf-8'), '', 'an output was written unasked')

    def test_an_absent_citation_does_not_stop_the_bump(self) -> None:
        self.citation.unlink()

        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(self.main(), 0)

        self.assertIn('is absent', stderr.getvalue())
        self.assertEqual(bump_version.current_version(self.init), '0.8.5.post1')
        self.assertFalse(self.citation.exists())

    def test_the_new_version_is_a_step_output(self) -> None:
        self.assertEqual(self.main('--github-output'), 0)

        self.assertEqual(self.output.read_text(encoding='utf-8'), 'version=0.8.5.post1\n')

    def test_print_version_prints_and_writes_nothing(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(self.main('--print-version'), 0)

        self.assertEqual(stdout.getvalue(), '0.8.5\n')
        self.assertUntouched()

    def test_github_output_outside_a_workflow_is_refused_before_any_write(self) -> None:
        with mock.patch.dict(os.environ), contextlib.redirect_stderr(io.StringIO()) as stderr:
            os.environ.pop('GITHUB_OUTPUT', None)
            with self.assertRaises(SystemExit):
                bump_version.main(self.args('--github-output'))

        self.assertIn('GITHUB_OUTPUT', stderr.getvalue())
        self.assertUntouched()

    def test_a_refused_bump_writes_nothing(self) -> None:
        for init, citation in (("__version__ = (\n    '0.8.5'\n)\n", FIXTURE),
                               (INIT_TAIL, FIXTURE.replace('version: 0.8.5\n', ''))):
            with self.subTest(init=init, citation=citation):
                self.init.write_text(init, encoding='utf-8')
                self.citation.write_text(citation, encoding='utf-8')

                with self.assertRaises(RuntimeError):
                    self.main('--github-output')

                self.assertEqual(self.init.read_text(encoding='utf-8'), init)
                self.assertEqual(self.citation.read_text(encoding='utf-8'), citation)

    def test_the_script_runs_from_outside_the_checkout(self) -> None:
        env = dict(os.environ, GITHUB_OUTPUT=str(self.output))
        result = subprocess.run(  # nosec: B603
            [sys.executable, '-B', str(SCRIPT), *self.args('--github-output')],
            cwd=self.tmp_path, env=env, capture_output=True, text=True, check=False, timeout=60)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_text(encoding='utf-8'), 'version=0.8.5.post1\n')

    def test_a_bump_writes_no_conda_build(self) -> None:
        # #378: Create Release sets the conda build number, so the bump writes none. A copy
        # of the script runs on its defaults in a scratch tree holding a conda recipe.
        (self.tmp_path / 'util').mkdir()
        for name in ('bump_version.py', '_actions.py'):
            shutil.copy(SCRIPT.parent / name, self.tmp_path / 'util' / name)
        (self.tmp_path / 'dictdumper').mkdir()
        init = self.write(INIT_TAIL, 'dictdumper/__init__.py')
        (self.tmp_path / 'conda' / 'dictdumper').mkdir(parents=True)

        result = subprocess.run(  # nosec: B603
            [sys.executable, '-B', str(self.tmp_path / 'util' / 'bump_version.py')],
            cwd=self.tmp_path, capture_output=True, text=True, check=False, timeout=60)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(bump_version.current_version(init), '0.8.5.post1')
        self.assertEqual(sorted(path.name for path in (self.tmp_path / 'conda').iterdir()), ['dictdumper'])


class RepositoryCitationTests(unittest.TestCase):
    """The committed :file:`CITATION.cff` names and dates the packaged version, and :file:`SECURITY.md` its line."""

    def test_the_citation_file_names_the_packaged_version(self) -> None:
        citation = ROOT / 'CITATION.cff'
        init = ROOT / 'dictdumper' / '__init__.py'

        declared = re.search(r"^__version__ = '([^']+)'", init.read_text(encoding='utf-8'), re.MULTILINE)
        cited = re.search(r'^version:[ \t]*[\'"]?([^\'"\s]+)', citation.read_text(encoding='utf-8'), re.MULTILINE)
        self.assertIsNotNone(declared, f'no __version__ assignment in {init}')
        self.assertIsNotNone(cited, f'no top-level version field in {citation}')
        assert declared is not None and cited is not None

        self.assertEqual(cited.group(1), declared.group(1),
                         f'CITATION.cff cites {cited.group(1)} but dictdumper/__init__.py declares '
                         f'{declared.group(1)}; util/bump_version.py moves both, and a hand-made bump has to too')

    def test_the_citation_dates_its_version_as_the_changelog_does(self) -> None:
        """The commit naming a final release dates its changelog entry with the ``date-released`` it gives."""
        text = (ROOT / 'CITATION.cff').read_text(encoding='utf-8')
        cited = re.search(r'^version:[ \t]*[\'"]?([^\'"\s]+)', text, re.MULTILINE)
        released = re.search(r'^date-released:[ \t]*[\'"]?([^\'"\s]+)', text, re.MULTILINE)
        self.assertIsNotNone(cited, 'no top-level version field in CITATION.cff')
        self.assertIsNotNone(released, 'no top-level date-released field in CITATION.cff')
        assert cited is not None and released is not None
        entry = ROOT / 'docs' / 'source' / 'changelog' / f'{cited.group(1)}.rst'
        if not entry.is_file():
            self.skipTest(f'{cited.group(1)} has no changelog page, so there is no entry to compare the date with')
        title = entry.read_text(encoding='utf-8').partition('\n')[0]
        self.assertEqual(title, f'{cited.group(1)} -- {released.group(1)}',
                         f'CITATION.cff dates {cited.group(1)} {released.group(1)}, and its changelog entry otherwise')

    def test_security_names_the_packaged_line_current_stable(self) -> None:
        """SECURITY.md's ``current stable`` row names the ``X.Y.x`` line of ``__version__``."""
        security = ROOT / 'SECURITY.md'
        if not security.is_file():
            self.skipTest('SECURITY.md is not shipped in the source distribution')
        init = (ROOT / 'dictdumper' / '__init__.py').read_text(encoding='utf-8')
        declared = re.search(r"^__version__ = '([^']+)'", init, re.MULTILINE)
        assert declared is not None
        version = Version(declared.group(1))
        if version.is_prerelease:
            self.skipTest(f'{version} is a pre-release, whose line is stable only from its final release')
        rows = re.findall(r'^\|\s*(\S+)\s*\|[^|\n]*\|\s*current stable\s*\|$', security.read_text(encoding='utf-8'),
                          re.MULTILINE)
        self.assertEqual(rows, [f'{version.major}.{version.minor}.x'], 'SECURITY.md names another current stable line')


if __name__ == '__main__':
    unittest.main()
