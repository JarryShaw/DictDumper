# -*- coding: utf-8 -*-
"""#167: every draw.io diagram is committed as its source beside its SVG export, and embedded.

PyPCAPKit's *Diagrams* convention commits a draw.io diagram as
:file:`docs/source/_static/diagrams/<name>.drawio` beside its SVG export
:file:`<name>.svg`, which a page embeds with an ``:alt:`` and which is re-exported after
every edit to the source.

* :class:`DiagramSourceTests` -- each ``.svg`` there has its ``.drawio``, and each
  ``.drawio`` its ``.svg``. An empty or absent directory passes.
* :class:`DiagramEmbedTests` -- each export is embedded, and a page embeds one with an
  ``:alt:``.
* :class:`ReadmeImageTests` -- each README image has alt text and is an absolute raw URL
  on ``develop`` naming a file in the tree. PyPI renders the README and resolves no
  relative path, and ``main``, the released line, gains a file only at a release. The
  source distribution ships the README but not :file:`docs/`, so there the file goes
  unchecked.

The checks read file names and text, and import nothing of the package.

"""

from __future__ import annotations

import pathlib
import re
import tempfile
import unittest

from tests import _workflows

ROOT = _workflows.ROOT
README = ROOT / 'README.md'
SOURCE_DIR = ROOT / 'docs' / 'source'

#: The directory holding each diagram's source beside its export.
DIAGRAMS = SOURCE_DIR / '_static' / 'diagrams'

#: The suffix of a diagram's source, and that of the export a page embeds.
SOURCE, EXPORT = '.drawio', '.svg'

#: Where a README image is served from: this repository's ``develop``, raw.
RAW = 'https://raw.githubusercontent.com/JarryShaw/DictDumper/develop/'

#: A Markdown image, capturing its alt text and its URL.
IMAGE = re.compile(r'!\[(?P<alt>[^\]]*)\]\((?P<url>[^)\s]+)\)')
#: A reST ``figure`` or ``image`` directive, capturing its indent and its target.
DIRECTIVE = re.compile(r'^(?P<indent>\s*)\.\. +(?:figure|image):: +(?P<target>\S+)\s*$')


def docs() -> 'None':
    """Skip the caller where :file:`docs/` is missing, as in the source distribution."""
    if not SOURCE_DIR.is_dir():
        raise unittest.SkipTest('docs/ is not shipped in the source distribution')


def _unpaired(directory: 'pathlib.Path') -> 'tuple[list[str], list[str]]':
    """The names in ``directory`` of each export without its source, and the reverse."""
    if not directory.is_dir():
        return [], []
    sources = {path.stem for path in directory.glob(f'*{SOURCE}') if path.is_file()}
    exports = {path.stem for path in directory.glob(f'*{EXPORT}') if path.is_file()}
    return sorted(exports - sources), sorted(sources - exports)


def _embeds(text: 'str') -> 'list[tuple[str, str]]':
    """The target and the ``:alt:`` text, empty if none, of each directive in ``text``.

    A directive's options are its more-indented lines up to the first blank one, and an
    ``:alt:`` runs on over the lines indented past it.

    """
    found = []  # type: list[tuple[str, str]]
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = DIRECTIVE.match(line)
        if match is None:
            continue
        indent, alt, inside = len(match['indent']), [], False
        for option in lines[index + 1:]:
            if not option.strip() or len(option) - len(option.lstrip()) <= indent:
                break
            stripped = option.strip()
            if stripped.startswith(':'):
                inside = stripped.startswith(':alt:')
                stripped = stripped[len(':alt:'):] if inside else ''
            if inside:
                alt.append(stripped.strip())
        found.append((match['target'], ' '.join(part for part in alt if part)))
    return found


def _readme_faults(text: 'str', root: 'pathlib.Path', *, tree: 'bool' = True) -> 'list[str]':
    """Each image in ``text`` without alt text, off :data:`RAW`, or, with ``tree``, naming no file under ``root``."""
    faults = []
    for match in IMAGE.finditer(text):
        alt, url = match['alt'].strip(), match['url']
        if not alt:
            faults.append(f'{url}: no alt text')
        if not url.startswith(RAW):
            faults.append(f'{url}: not an absolute raw URL on develop ({RAW})')
        elif tree and not (root / url[len(RAW):]).is_file():
            faults.append(f'{url}: names no file in the tree')
    return faults


def _resolve(target: 'str', page: 'pathlib.Path') -> 'pathlib.Path':
    """The file a directive on ``page`` names, a leading ``/`` being the source directory."""
    if target.startswith('/'):
        return (SOURCE_DIR / target.lstrip('/')).resolve()
    return (page.parent / target).resolve()


class DiagramSourceTests(unittest.TestCase):
    """Each diagram's ``.drawio`` and ``.svg`` sit side by side."""

    def setUp(self) -> 'None':
        docs()

    def test_the_static_directory_exists(self) -> 'None':
        """A moved ``_static`` would leave the pairing below passing vacuously."""
        self.assertTrue(DIAGRAMS.parent.is_dir(), f'{DIAGRAMS.parent} does not exist')

    def test_every_export_has_its_source(self) -> 'None':
        """An SVG without its ``.drawio`` cannot be edited and re-exported."""
        self.assertEqual(_unpaired(DIAGRAMS)[0], [],
                         f'commit the {SOURCE} source beside each of these {EXPORT} exports')

    def test_every_source_has_its_export(self) -> 'None':
        """A ``.drawio`` without its SVG is a diagram no page can embed."""
        self.assertEqual(_unpaired(DIAGRAMS)[1], [],
                         f'export each of these {SOURCE} sources to {EXPORT} beside it')

    def test_the_pairing_reports_each_side(self) -> 'None':
        """Absent and empty directories pass, and an unpaired file is named."""
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch) / 'diagrams'
            self.assertEqual(_unpaired(directory), ([], []))
            directory.mkdir()
            self.assertEqual(_unpaired(directory), ([], []))
            for name in ('paired.drawio', 'paired.svg', 'export.svg', 'source.drawio'):
                (directory / name).write_text('', encoding='utf-8')
            self.assertEqual(_unpaired(directory), (['export'], ['source']))


class DiagramEmbedTests(unittest.TestCase):
    """Each export is shown somewhere, and a page shows it with an ``:alt:``."""

    def setUp(self) -> 'None':
        docs()
        #: Each page's diagram embeds, as (page, file named, alt text).
        self.embeds = [(page, _resolve(target, page), alt)
                       for page in sorted(SOURCE_DIR.rglob('*.rst'))
                       for target, alt in _embeds(page.read_text(encoding='utf-8'))]

    def test_every_page_embed_has_alt_text(self) -> 'None':
        """Without an ``:alt:``, a reader who cannot see the diagram gets nothing."""
        missing = [f'{page.relative_to(ROOT)}: {path.name}'
                   for page, path, alt in self.embeds if path.parent == DIAGRAMS.resolve() and not alt]
        self.assertEqual(missing, [], 'give each of these figures an :alt: saying what it shows')

    def test_every_export_is_embedded(self) -> 'None':
        """An export nothing embeds is a diagram nobody sees, left to go stale."""
        readme = README.read_text(encoding='utf-8')
        shown = {path for _, path, _ in self.embeds}
        unshown = [path.name for path in sorted(DIAGRAMS.glob(f'*{EXPORT}'))
                   if path.resolve() not in shown and f'{RAW}{path.relative_to(ROOT).as_posix()}' not in readme]
        self.assertEqual(unshown, [], 'embed each of these exports on a page or in the README')

    def test_the_parser_reads_each_option_form(self) -> 'None':
        """An ``:alt:`` is found among other options and over its continuation lines."""
        text = ('.. figure:: /_static/diagrams/a.svg\n'
                '   :width: 50%\n'
                '   :alt: first line\n'
                '         second line\n'
                '   :align: center\n'
                '\n'
                '   Caption, not an option.\n'
                '\n'
                '.. image:: b.svg\n'
                '\n'
                '   .. figure:: c.svg\n'
                '      :alt: nested\n')
        self.assertEqual(_embeds(text), [('/_static/diagrams/a.svg', 'first line second line'),
                                         ('b.svg', ''), ('c.svg', 'nested')])


class ReadmeImageTests(unittest.TestCase):
    """Each README image renders on GitHub and on PyPI alike."""

    def test_the_readme_has_an_image(self) -> 'None':
        """A README whose images the pattern misses would pass the check below vacuously."""
        self.assertTrue(IMAGE.search(README.read_text(encoding='utf-8')), 'README.md has no Markdown image')

    def test_every_readme_image_is_a_raw_url_on_develop(self) -> 'None':
        """``main`` lacks a file until it is released, and PyPI resolves no relative path."""
        text = README.read_text(encoding='utf-8')
        self.assertEqual(_readme_faults(text, ROOT, tree=SOURCE_DIR.is_dir()), [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A missing alt, a ``main`` URL, a relative path and a missing file are each named."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'docs').mkdir()
            (root / 'docs' / 'here.svg').write_text('', encoding='utf-8')
            main = RAW.replace('/develop/', '/main/')
            text = (f'![Here]({RAW}docs/here.svg) ![]({RAW}docs/here.svg) '
                    f'![Main]({main}docs/here.svg) ![Relative](docs/here.svg) ![Gone]({RAW}docs/gone.svg)')
            self.assertEqual(_readme_faults(text, root), [
                f'{RAW}docs/here.svg: no alt text',
                f'{main}docs/here.svg: not an absolute raw URL on develop ({RAW})',
                f'docs/here.svg: not an absolute raw URL on develop ({RAW})',
                f'{RAW}docs/gone.svg: names no file in the tree',
            ])

    def test_the_check_without_the_tree_skips_only_the_file(self) -> 'None':
        """As in the source distribution: the alt and URL faults stand, a missing file does not."""
        with tempfile.TemporaryDirectory() as scratch:
            main = RAW.replace('/develop/', '/main/')
            text = f'![Gone]({RAW}docs/gone.svg) ![]({main}docs/gone.svg)'
            self.assertEqual(_readme_faults(text, pathlib.Path(scratch), tree=False), [
                f'{main}docs/gone.svg: no alt text',
                f'{main}docs/gone.svg: not an absolute raw URL on develop ({RAW})',
            ])


if __name__ == '__main__':
    unittest.main()
