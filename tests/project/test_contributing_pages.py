"""#148: the *Contributing* pages' structure, and the tables they share with a script.

* :class:`TestConventionPages` -- each page under
  :file:`docs/source/contributing/conventions/` defines the ``.. _label:`` of its own
  name, alone of the pages, and both the index's toctree and its list of what each
  page governs name it.
* :class:`TestRootToctree` -- the root document's *Contributing* toctree lists every
  page under :file:`docs/source/contributing/` that no other toctree lists.
* :class:`TestStatusTables` -- the status tables on :file:`process.rst` are the ones
  :file:`util/project_status.py`'s docstring holds, which its own tests hold to the
  code, so neither copy goes stale alone.
* :class:`TestDependabotDefaults` -- :file:`.github/dependabot.yml` sets neither
  ``commit-message`` nor ``labels``, which :file:`process.rst` says leaves
  Dependabot's subjects' prefixes and its pull requests' labels to Dependabot.
* :class:`TestSweepRounds` -- :file:`releasing.rst`'s docs-sweep step holds the
  ``sweep-rounds`` label, alone of the pages, and says over what the rounds run,
  when they end and what a nit is; :file:`maintenance.rst`'s nit bullet links it.

The Docs build runs ``-W -n``, which already fails a dangling reference; these
check what a build does not. The source distribution ships none of these pages,
nor :file:`.github/`, so there every check skips.

"""

from __future__ import annotations

import ast
import pathlib
import re
import unittest

from tests import _workflows

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'docs' / 'source'
PAGES = SOURCE / 'contributing'
CONVENTIONS = PAGES / 'conventions'
DEPENDABOT = ROOT / '.github' / 'dependabot.yml'
#: The prefixes Dependabot's subjects take, as :file:`process.rst` names them.
PREFIXES = ('chore(deps):', 'chore(deps-dev):')
#: :file:`releasing.rst`'s docs-sweep step and the step after it, as each opens.
SWEEP_STEP, AUDIT_STEP = '#. **A docs sweep**', '#. **At a minor or major release, a test-suite audit**'
#: The label :file:`maintenance.rst`'s nit bullet links, at any indent.
SWEEP_ROUNDS = re.compile(r'^[ \t]*\.\. _sweep-rounds:[ \t]*$', re.MULTILINE)


def toctree(path: pathlib.Path, caption: str | None = None) -> list[str]:
    """The entries of the toctree in ``path``, the one with ``caption`` where given."""
    text = path.read_text(encoding='utf-8')
    for block in re.finditer(r'^\.\. toctree::\n((?:   .*\n|\n)+)', text, re.MULTILINE):
        body = block.group(1)
        if caption is not None and f'   :caption: {caption}\n' not in body:
            continue
        return [line.strip() for line in body.splitlines() if line.strip() and not line.strip().startswith(':')]
    raise AssertionError(f'{path.relative_to(ROOT)} has no toctree' + (f' captioned {caption!r}' if caption else ''))


def shipped() -> None:
    """Skip the caller where :file:`docs/source/contributing` is missing, as in the source distribution."""
    if not PAGES.is_dir():
        raise unittest.SkipTest(f'{PAGES.relative_to(ROOT).as_posix()} is not shipped in the source distribution')


def labels(path: pathlib.Path) -> list[str]:
    return re.findall(r'^\.\. _([\w-]+):$', path.read_text(encoding='utf-8'), re.MULTILINE)


class TestConventionPages(unittest.TestCase):

    def setUp(self) -> None:
        shipped()
        self.assertTrue(CONVENTIONS.is_dir(), f'{CONVENTIONS.relative_to(ROOT)} is missing')
        self.pages = sorted(path.stem for path in CONVENTIONS.glob('*.rst') if path.stem != 'index')
        self.assertGreaterEqual(len(self.pages), 5, self.pages)

    def test_each_page_defines_its_own_label_alone(self) -> None:
        for page in self.pages:
            with self.subTest(page=page):
                owners = [path.stem for path in sorted(PAGES.rglob('*.rst')) if page in labels(path)]
                self.assertEqual(owners, [page])

    def test_the_index_lists_each_page(self) -> None:
        index = CONVENTIONS / 'index.rst'
        self.assertEqual(sorted(toctree(index)), self.pages)
        governs = re.findall(r'^   \* :ref:`([\w-]+)` -- ', index.read_text(encoding='utf-8'), re.MULTILINE)
        self.assertEqual(sorted(governs), self.pages)


class TestRootToctree(unittest.TestCase):

    def test_it_lists_every_contributing_page(self) -> None:
        shipped()
        entries = toctree(SOURCE / 'index.rst', 'Contributing')
        nested = {f'contributing/conventions/{entry}' for entry in toctree(CONVENTIONS / 'index.rst')}
        pages = {path.relative_to(SOURCE).with_suffix('').as_posix() for path in PAGES.rglob('*.rst')}
        self.assertEqual(sorted(entries), sorted(pages - nested))


def tables(text: str) -> list[list[tuple[str, str]]]:
    """Every two-column simple table in ``text``, each as its ``(cell, cell)`` rows, the header included."""
    found = []
    lines = text.splitlines()
    rules = [index for index, line in enumerate(lines) if re.fullmatch(r'\s*=+\s+=+\s*', line)]
    for top, mid, bottom in zip(rules[::3], rules[1::3], rules[2::3]):
        rows = [lines[top + 1]] + lines[mid + 1:bottom]
        found.append([tuple(re.split(r'\s{2,}', row.strip(), maxsplit=1)) for row in rows])
    return found


class TestStatusTables(unittest.TestCase):

    def test_process_repeats_the_scripts_tables(self) -> None:
        shipped()
        script = ast.get_docstring(ast.parse((ROOT / 'util' / 'project_status.py').read_text(encoding='utf-8')))
        page = (CONVENTIONS / 'process.rst').read_text(encoding='utf-8')
        documented = tables(script or '')
        self.assertEqual([table[0] for table in documented], [('Status', 'When'), ('Issue status', 'When')])
        self.assertEqual(tables(page), documented)


class TestDependabotDefaults(unittest.TestCase):
    """What :file:`process.rst` says Dependabot picks, :file:`.github/dependabot.yml` leaves to it.

    A ``commit-message`` key on an update entry fixes its subjects' prefix, and a
    ``labels`` key its pull requests' labels, so the page is then wrong.

    """

    def setUp(self) -> None:
        shipped()
        if not DEPENDABOT.parent.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        # Backticks dropped, so a literal reads as its text. The checks below use
        # assertTrue, as assertIn would print the whole page.
        text = (CONVENTIONS / 'process.rst').read_text(encoding='utf-8').replace('`', '')
        self.page = ' '.join(text.split())
        self.entries = _workflows.loads(DEPENDABOT.read_text(encoding='utf-8'))['updates']

    def keyed(self, key: str) -> list[str]:
        """The ecosystem of each update entry that sets ``key``."""
        return [entry.get('package-ecosystem') for entry in self.entries if key in entry]

    def test_the_prefixes_are_dependabots_own(self) -> None:
        self.assertEqual(self.keyed('commit-message'), [],
                         'dependabot.yml sets commit-message there, so process.rst is wrong to say it sets none '
                         "and that the prefixes are Dependabot's own")
        self.assertTrue('dependabot.yml sets no commit-message' in self.page,
                        'process.rst does not say dependabot.yml sets no commit-message')
        for prefix in PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertTrue(prefix in self.page, f'process.rst does not name {prefix}')

    def test_the_labels_are_dependabots_defaults(self) -> None:
        self.assertEqual(self.keyed('labels'), [],
                         'dependabot.yml sets labels there, so process.rst is wrong to say it sets none '
                         "and that each update takes Dependabot's default labels")
        self.assertTrue('no labels: key' in self.page, 'process.rst does not say dependabot.yml sets no labels key')


class TestSweepRounds(unittest.TestCase):
    """The docs sweep's rounds, as :file:`releasing.rst` states them under the label only it defines, which
    :file:`maintenance.rst`'s nit bullet links, as JarryShaw/PyPCAPKit@330f21d pins its own."""

    def setUp(self) -> None:
        shipped()
        self.text = (PAGES / 'releasing.rst').read_text(encoding='utf-8')
        for opening in (SWEEP_STEP, AUDIT_STEP):
            self.assertEqual(self.text.count(opening), 1, f'releasing.rst has no one step opening {opening!r}')
        self.step = self.text.split(SWEEP_STEP, 1)[1].split(AUDIT_STEP, 1)[0]

    def test_the_docs_sweep_step_holds_the_label(self) -> None:
        self.assertEqual(self.step.count('\n   .. _sweep-rounds:\n'), 1,
                         'the docs-sweep step holds no sweep-rounds label indented to its text')

    def test_only_the_releasing_page_defines_the_label(self) -> None:
        defined = [path.relative_to(SOURCE).as_posix() for path in sorted(SOURCE.rglob('*.rst'))
                   for _ in SWEEP_ROUNDS.finditer(path.read_text(encoding='utf-8'))]
        self.assertEqual(defined, ['contributing/releasing.rst'])

    def test_the_paragraph_says_when_the_rounds_end_and_what_a_nit_is(self) -> None:
        paragraph = ' '.join(self.step.partition('.. _sweep-rounds:')[2].split())
        for phrase in ("It runs in rounds over the scope the release's scope issue sets",
                       "each on ``develop``'s tip, ``main``'s for a patch release, once the previous round's fixes "
                       'have landed',
                       'The rounds end at the first one that finds nothing, or once two rounds in a row find only '
                       'nits, whose nits are fixed before the release goes on (:issue:`550`)',
                       'A finding is **substantive** when the package, CI, a workflow, a bot or the release does the '
                       'wrong thing',
                       'when a user page, docstring or changelog entry states wrongly what a typical call does',
                       'when it is a security exposure',
                       "or when its fix needs the owner's decision or a change to the repository's settings",
                       'Any other finding, such as an edge case worded loosely, a comment, help text or a missing '
                       'test pin, is a **nit**'):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in paragraph, f'the sweep-rounds paragraph does not say {phrase!r}')

    def test_the_nit_bullet_links_the_label(self) -> None:
        page = ' '.join((PAGES / 'maintenance.rst').read_text(encoding='utf-8').split())
        self.assertTrue('* **A nit is fixed where it is found** (:ref:`what counts as one <sweep-rounds>`), in the '
                        'same round' in page, "maintenance.rst's nit bullet does not link the sweep-rounds label")


if __name__ == '__main__':
    unittest.main()
