"""#297: the README's dumper table lists each dumper class once, linked to its module's page.

The README's *Documentation* section links each dumper's API page from a table, which
nothing else checks: a dumper left out, or a link to a page the docs do not build,
would pass. PyPCAPKit checks its README's protocol list against its docs (PyPCAPKit#3710).

* :class:`TableTests` -- the table has one row for each class
  :func:`~tests.project.test_docs_family_table_unit.hierarchy` finds and for nothing
  else, each linking the page on the docs site of the module defining it, at the path
  :func:`docname` gives, and :file:`docs/source` has the page each row links; the
  *About* table of :file:`docs/source/index.rst` lists the same classes, each once.
* :class:`LinkTests` -- each other link into the docs site from the README or
  :file:`SECURITY.md` names a page with a source under :file:`docs/source`, and its
  anchor a section title or an explicit target on that page, as docutils gives its
  ``id``: Sphinx builds neither file, so it follows none of their links.
* :class:`FaultTests` -- each check names its fault on a README written for it.

It imports :mod:`dictdumper` to walk the classes. The source distribution ships the
README but, of :file:`docs/`, only the changelog pages, and not :file:`SECURITY.md`,
so there the page, index and link checks skip.

"""

from __future__ import annotations

import pathlib
import re
import tempfile
import unittest

from tests.project import test_docs_config
from tests.project.test_docs_diagram_sources_unit import README, ROOT, SOURCE_DIR, docs
from tests.project.test_docs_family_table_unit import hierarchy
from tests.project.test_pages_versions import SITE

#: The heading of the section holding the table.
SECTION = '\n## Documentation\n'
#: A row of the table, capturing the class its first cell names and the page it links.
ROW = re.compile(r'\|\s*\[`(?P<name>[^`]+)`\]\((?P<url>[^)\s]+)\)\s*\|.*')
#: A row of the dumper table in docs/source/index.rst, capturing the module and the class its first cell names.
INDEX_ROW = re.compile(r'^   \* - :class:`~(?P<module>dictdumper\.[\w.]+)\.(?P<name>\w+)`$', re.MULTILINE)

#: The files at the repository root whose links into the docs site :class:`LinkTests` follows.
LINKED = ('README.md', 'SECURITY.md')
#: A link into the docs site, up to the first character that ends one in Markdown or prose.
DOCS_LINK = re.compile(re.escape(SITE) + r'[^\s()<>\[\]"\'`|]*')
#: A section title over its underline in a reST page, capturing the title.
TITLE = re.compile(r'^(?P<title>\S.*)\n([=\-~^"\'`#*+<>])\2+$', re.MULTILINE)
#: An explicit target in a reST page, capturing its name.
TARGET = re.compile(r'^\.\. _(?P<name>[^:\n]+):$', re.MULTILINE)

#: The classes of a fixture, as :func:`dumpers` maps them: a base and its formats.
CLASSES = {'Base': 'dictdumper.base', 'Alpha': 'dictdumper.formats.alpha', 'Beta': 'dictdumper.formats.beta'}


def rows(text: str) -> list[str]:
    """The body rows of the table in the *Documentation* section of the README ``text``."""
    _, found, rest = text.partition(SECTION)
    if not found:
        raise AssertionError(f'README.md has no {SECTION.strip()!r} section')
    table = [line for line in rest.split('\n## ', 1)[0].splitlines() if line.startswith('|')]
    return table[2:]  # past the header and the rule under it


def docname(module: str) -> str:
    """The path of the page of ``module`` from the docs site's root, whose source
    :func:`~tests.project.test_docs_config.page` finds."""
    return test_docs_config.page(module).relative_to(test_docs_config.SOURCE).with_suffix('').as_posix()


def dumpers() -> dict[str, str]:
    """The module defining each class of the dumper hierarchy, by the class's name, which its row gives."""
    return {cls.__qualname__: cls.__module__ for cls in hierarchy()}


def faults(text: str, classes: dict[str, str]) -> list[str]:
    """Each way the table in ``text`` is not one row per class of ``classes``, linked to its module's page.

    ``classes`` maps each class's name to the module defining it, as :func:`dumpers` does.

    """
    found: list[str] = []
    listed: list[str] = []
    for line in rows(text):
        match = ROW.fullmatch(line)
        if match is None:
            found.append(f'{line}: its first cell is no link [`<class>`](<page>)')
            continue
        name, url = match['name'], match['url']
        page = f'{SITE}{docname(classes[name])}.html' if name in classes else None
        if name in listed:
            found.append(f'{name}: a second row')
        elif page is None:
            found.append(f'{name}: no class of the dumper hierarchy')
        elif url != page:
            found.append(f'{name}: links {url}, not {page}')
        listed.append(name)
    return found + [f'{name}: no row' for name in classes if name not in listed]


def unbuilt(text: str, source: pathlib.Path) -> list[str]:
    """Each row of the table in ``text`` whose link names no page with a source under ``source``."""
    found: list[str] = []
    for line in rows(text):
        match = ROW.fullmatch(line)
        if match is None:
            continue  # faults() names it
        url = match['url']
        page = url[len(SITE):-len('.html')]
        if not (url.startswith(SITE) and url.endswith('.html') and (source / f'{page}.rst').is_file()):
            found.append(f'{match["name"]}: {url} names no page under {source.name}/')
    return found


def section_id(title: str) -> str:
    """The ``id`` docutils gives a section titled ``title`` in ASCII, as ``docutils.nodes.make_id`` derives it."""
    return re.sub(r'^[-0-9]+|-+$', '', re.sub(r'[^a-z0-9]+', '-', ' '.join(title.lower().split())))


def dead(text: str, source: pathlib.Path) -> list[str]:
    """Each link into the docs site in ``text`` whose page has no source under ``source``, or whose anchor
    is not the ``id`` of a section title or explicit target on that page. A folder's page is its
    ``index.rst``, and punctuation closing a link is no part of it."""
    found: list[str] = []
    for match in DOCS_LINK.finditer(text):
        url = match[0].rstrip('.,;:!?*')
        name, _, anchor = url[len(SITE):].partition('#')  # DOCS_LINK opens with SITE
        stem = name[:-len('.html')] if name.endswith('.html') else name
        page = source / (f'{stem}index.rst' if not stem or stem.endswith('/') else f'{stem}.rst')
        if not page.is_file():
            found.append(f'{url}: names no page under {source.name}/')
            continue
        body = page.read_text(encoding='utf-8')
        names = [title['title'] for title in TITLE.finditer(body)] + TARGET.findall(body)
        ids = {section_id(each) for each in names}
        if anchor and anchor not in ids:
            found.append(f'{url}: names no section or target on {page.relative_to(source).as_posix()}')
    return found


def row(name: str, module: str) -> str:
    """A row of the table linking ``name`` to the page of ``module``."""
    return f'| [`{name}`]({SITE}{docname(module)}.html) | Text |'


def readme(*body: str) -> str:
    """A README whose table has the rows ``body``, and whose sections around it hold a row each."""
    stray = row('Stray', 'dictdumper.stray')
    table = '\n'.join(('| Dumper | Writes |', '|---|---|', *body))
    return f'# Title\n\n## Usage\n\n{stray}\n\n## Documentation\n\nPages:\n\n{table}\n\nMore.\n\n## After\n\n{stray}\n'


class TableTests(unittest.TestCase):
    """The README's dumper table, against the dumper classes and the docs pages."""

    def setUp(self) -> None:
        self.text = README.read_text(encoding='utf-8')

    def test_the_check_compares_rows_and_classes(self) -> None:
        """A table the parse missed, against a walk that found nothing, would pass on nothing; and a row
        names its class, so two dumpers of one name would share its check."""
        self.assertTrue(rows(self.text), 'README.md has no dumper table under "## Documentation"')
        classes = hierarchy()
        self.assertTrue(classes)
        self.assertEqual(len({cls.__qualname__ for cls in classes}), len(classes),
                         'two dumpers share a name, which a row cannot tell apart')

    def test_each_dumper_has_one_row_linking_its_page(self) -> None:
        """A dumper left out, a row for none or for one twice, or a link to another module's page,
        leaves the table behind the code."""
        self.assertEqual(faults(self.text, dumpers()), [], 'fix the dumper table in README.md')

    def test_each_row_links_a_page_the_docs_build(self) -> None:
        """A page with no source is a dead link, which Sphinx, building no README, never follows."""
        docs()
        self.assertEqual(unbuilt(self.text, SOURCE_DIR), [])

    def test_the_docs_index_lists_each_dumper_once(self) -> None:
        """The About table of docs/source/index.rst repeats this one, so a dumper added to one is owed to the other."""
        index = SOURCE_DIR / 'index.rst'
        if not index.is_file():
            self.skipTest('docs/source/index.rst is not shipped in the source distribution')
        listed = [(m['name'], m['module']) for m in INDEX_ROW.finditer(index.read_text(encoding='utf-8'))]
        self.assertEqual(len(listed), len(dict(listed)), 'a dumper with two rows')
        self.assertEqual(dict(listed), dumpers())


class LinkTests(unittest.TestCase):
    """The README's and SECURITY.md's other links into the docs site, against the pages and their anchors."""

    def setUp(self) -> None:
        docs()
        self.texts = {name: (ROOT / name).read_text(encoding='utf-8') for name in LINKED}

    def test_the_check_reads_the_links(self) -> None:
        """A pattern that missed every link would pass on nothing."""
        self.assertEqual([name for name, text in self.texts.items() if not DOCS_LINK.search(text)], [])

    def test_each_link_reaches_its_page_and_anchor(self) -> None:
        """A renamed heading or target, or a mistyped page or anchor, leaves a link no build reports."""
        self.assertEqual([f'{name}: {fault}' for name, text in self.texts.items() for fault in dead(text, SOURCE_DIR)],
                         [])


class FaultTests(unittest.TestCase):
    """Each check names its fault on a README written for it, right but for that fault."""

    def setUp(self) -> None:
        self.base, self.alpha, self.beta = (row(name, module) for name, module in CLASSES.items())

    def test_a_missing_row(self) -> None:
        self.assertEqual(faults(readme(self.base, self.beta), CLASSES), ['Alpha: no row'])

    def test_an_extra_row(self) -> None:
        extra = row('Gamma', 'dictdumper.formats.gamma')
        self.assertEqual(faults(readme(self.base, self.alpha, extra, self.beta), CLASSES),
                         ['Gamma: no class of the dumper hierarchy'])

    def test_a_second_row(self) -> None:
        self.assertEqual(faults(readme(self.base, self.alpha, self.beta, self.alpha), CLASSES),
                         ['Alpha: a second row'])

    def test_a_row_without_its_link(self) -> None:
        """A row the pattern misses would otherwise drop out of every check."""
        self.assertEqual(faults(readme(self.base, self.alpha, self.beta, '| Gamma | Text |'), CLASSES),
                         ['| Gamma | Text |: its first cell is no link [`<class>`](<page>)'])

    def test_a_wrong_module(self) -> None:
        wrong = row('Beta', 'dictdumper.formats.alpha')
        self.assertEqual(faults(readme(self.base, self.alpha, wrong), CLASSES),
                         [f'Beta: links {SITE}dictdumper/formats/alpha.html, not {SITE}dictdumper/formats/beta.html'])

    def test_a_page_that_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            source = pathlib.Path(scratch) / 'source'
            source.mkdir()
            for module in ('dictdumper.base', 'dictdumper.formats.alpha'):
                path = source / f'{docname(module)}.rst'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('', encoding='utf-8')
            self.assertEqual(unbuilt(readme(self.base, self.alpha, self.beta), source),
                             [f'Beta: {SITE}dictdumper/formats/beta.html names no page under source/'])

    def test_a_row_links_the_page_by_its_path(self) -> None:
        """A package's page is its folder's index, and a module's is named after it in its package's folder."""
        modules = ('dictdumper', 'dictdumper.formats', 'dictdumper.formats.beta')
        self.assertEqual([docname(module) for module in modules],
                         ['dictdumper/index', 'dictdumper/formats/index', 'dictdumper/formats/beta'])

    def test_a_dead_page_or_anchor(self) -> None:
        """A heading's ``id`` and a target's, each as docutils spells it, are anchors; another anchor, or a
        page with no source, is not, and punctuation closing a link hides neither."""
        with tempfile.TemporaryDirectory() as scratch:
            source = pathlib.Path(scratch) / 'source'
            source.mkdir()
            (source / 'sub').mkdir()
            (source / 'sub' / 'index.rst').write_text('Sub\n===\n', encoding='utf-8')
            (source / 'usage.rst').write_text('.. _My_Label:\n\nUsage\n=====\n\nAppending Blocks & More\n'
                                              '-----------------------\n', encoding='utf-8')
            links = ('usage.html', 'usage.html#usage', 'usage.html#my-label', 'usage.html#appending-blocks-more',
                     'usage.html#appending-blocks', 'ext.html#usage', '#label', 'usage.html#My_Label',
                     'usage.html#usage.x', 'sub/usage.html', 'sub/', 'sub/#sub', 'sub/index.html#sub')
            self.assertEqual(dead(' '.join(f'({SITE}{link})' for link in links), source),
                             [f'{SITE}usage.html#appending-blocks: names no section or target on usage.rst',
                              f'{SITE}ext.html#usage: names no page under source/',
                              f'{SITE}#label: names no page under source/',
                              f'{SITE}usage.html#My_Label: names no section or target on usage.rst',
                              f'{SITE}usage.html#usage.x: names no section or target on usage.rst',
                              f'{SITE}sub/usage.html: names no page under source/'])
            self.assertEqual(dead(f'See {SITE}usage.html#usage, {SITE}usage.html. Not {SITE}usage.html#gone.', source),
                             [f'{SITE}usage.html#gone: names no section or target on usage.rst'])


if __name__ == '__main__':
    unittest.main()
