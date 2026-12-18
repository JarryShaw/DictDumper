# -*- coding: utf-8 -*-
"""#227: every version directive names a final or post release.

A ``versionadded``, ``versionchanged``, ``versionremoved`` or ``deprecated``
directive, or its alias ``version-added``, ``version-changed``, ``version-removed``
or ``version-deprecated``, in a :mod:`dictdumper` docstring or doc-comment, or on a
page under :file:`docs/source/`, names a final or post release, or the release in
progress; pip skips a pre-release unless asked for one.
``sphinx.domains.changeset.setup()`` registers each alias as the same directive from
Sphinx 9.0 on, so the ``docs`` extra's ``Sphinx>=7.3`` floor lacks them. CI checks
out without tags, so the releases come from the changelog under
:file:`docs/source/changelog/`:

* each page there, which is a final release;
* each post-release a page's lead names with its date, as in ``0.5.0.post1``
  (2018-06-29); one named without a date was never published, and a pre-release
  it dates is left out;
* the release ``dictdumper.__version__`` leads up to.

A directive is read where reST runs one: opening its line, past any indent, so not in
an inline literal, and not in a literal block's body, after a paragraph ending in
``::`` or a ``code-block``, ``code`` or ``sourcecode`` directive, where a page shows an
example. One indented in another directive, a docstring or a ``#:`` doc-comment is
read. A directive's name matches in any case, as reST matches it (PyPCAPKit#3901).

* :class:`ReleaseTests` -- how a page's lead gives its pre- and post-releases.
* :class:`ReadingTests` -- which lines are read as directives.
* :class:`DirectiveTests` -- every directive names one of the releases.

The source distribution ships no :file:`docs/`, so there the checks reading it skip.

"""

from __future__ import annotations

import pathlib
import re
import tempfile
import unittest

from packaging.version import Version

from tests import _workflows
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'
CHANGELOG = SOURCE_DIR / 'changelog'

#: A version directive opening its line, capturing its name and the version it names. The name may be
#: a hyphenated alias, such as ``version-added``, that ``sphinx.domains.changeset.setup()`` registers
#: as the same directive; reST matches a name in any case and allows any whitespace after the ``..``,
#: and an empty version is captured to be refused.
DIRECTIVE = re.compile(r'^\s*\.\.\s+(?P<name>version(?:added|changed|removed)|deprecated'
                       r'|version-(?:added|changed|deprecated|removed))::[ \t]*(?P<version>\S*)', re.IGNORECASE)
#: A directive whose body is a literal block, shown as code rather than run as reST; its name matches in any case.
CODE = re.compile(r'^\s*\.\.\s+(?:code-block|code|sourcecode)::', re.IGNORECASE)
#: Explicit markup, such as a directive, which may end in ``::`` without opening a literal block.
MARKUP = re.compile(r'^\s*\.\.\s')
#: A doc-comment's ``#:`` and the space after it, which Sphinx drops from its text.
COMMENT = re.compile(r'^(?P<indent>\s*)#: ?')
#: A version in double backquotes, capturing the version.
VERSION = re.compile(r'``(\d+(?:\.\d+)+(?:\.(?:dev|post)\d+)?)``')
#: A run of versions in double backquotes followed by the date they share in
#: parentheses: ```A`` (date)``, or ```A`` and ``B`` (both date)``.
DATED = re.compile(r'(?P<run>(?:``[^`\s]+``(?:,\s+and\s+|,\s+|\s+and\s+))*``[^`\s]+``)'
                   r'\s+\((?:both\s+)?\d{4}-\d{2}-\d{2}\)')
#: ``__version__`` as :file:`dictdumper/__init__.py` assigns it.
DUNDER = re.compile(r"^__version__ = '(?P<version>[^']+)'$", re.MULTILINE)


def lead(text: 'str') -> 'str':
    """A changelog page's text before its first bullet, where it names the pre- and post-releases it includes."""
    return text.split('\n* ', 1)[0]


def dated(text: 'str') -> 'set[str]':
    """Each version ``text`` gives a date, alone or in a run sharing one."""
    return {version for match in DATED.finditer(text) for version in VERSION.findall(match['run'])}


def releases() -> 'set[str]':
    """Every final and post release the changelog records, and the release in progress."""
    found = set()  # type: set[str]
    for page in CHANGELOG.glob('*.rst'):
        found.add(page.stem)
        found.update(dated(lead(page.read_text(encoding='utf-8'))))
    match = DUNDER.search((PACKAGE / '__init__.py').read_text(encoding='utf-8'))
    if match is not None:
        found.add(Version(match['version']).base_version)
    return {version for version in found if not Version(version).is_prerelease}


def directives(path: 'pathlib.Path') -> 'list[tuple[str, str]]':
    """Each version directive in ``path``, as where it is and the version it names.

    A literal block's body runs to the last line indented past the line opening it, a paragraph
    ending in ``::`` or a :data:`CODE` directive, and is skipped. A ``.py`` file's ``#:`` doc-comment
    is read without its marker.

    """
    where = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    found = []  # type: list[tuple[str, str]]
    literal = None  # type: int | None  # the indent a literal block's body is past, while one is open
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
        if path.suffix == '.py':
            line = COMMENT.sub(r'\g<indent>', line, count=1)
        indent = len(line) - len(line.lstrip())
        if literal is not None and (not line.strip() or indent > literal):
            continue
        literal = None
        match = DIRECTIVE.match(line)
        if match is not None:
            found.append((f'{where}:{number}: {match["name"]}', match['version']))
        if CODE.match(line) or (line.rstrip().endswith('::') and not MARKUP.match(line)):
            literal = indent
    return found


def unreleased(paths: 'list[pathlib.Path]', known: 'set[str]') -> 'list[str]':
    """Each directive in ``paths`` naming a version outside ``known``."""
    return [f'{where} names {version or "no version"}, which is no final or post release'
            for path in paths for where, version in directives(path) if version not in known]


def sources() -> 'list[pathlib.Path]':
    """The files whose directives are checked: every module of the package, and every page."""
    return sorted(PACKAGE.rglob('*.py')) + sorted(SOURCE_DIR.rglob('*.rst'))


class ReleaseTests(unittest.TestCase):
    """The releases a changelog page names, and those the changelog records."""

    def test_a_dated_version_counts_and_an_undated_one_does_not(self) -> 'None':
        """Each run sharing a date counts, wrapped or not; a version with no date was never published."""
        text = ('Includes ``1.2.3.post1`` and ``1.2.3.post2`` (both 2020-01-01), ``1.2.3.post3``\n'
                '(2020-02-02), and ``1.2.3.post4``, ``1.2.3.post5`` and\n``1.2.3.post6`` (both 2020-03-03);'
                ' ``1.2.3.post7`` was never published. Preceded by ``1.2.2.dev1`` (2019-12-31).')
        self.assertEqual(dated(text), {'1.2.3.post1', '1.2.3.post2', '1.2.3.post3', '1.2.3.post4', '1.2.3.post5',
                                       '1.2.3.post6', '1.2.2.dev1'})

    def test_a_version_in_a_bullet_is_not_in_the_lead(self) -> 'None':
        """A bullet's parenthesised version names where a change shipped, not a release the page includes."""
        self.assertEqual(lead('Lead ``1.2.3.post1`` (2020-01-01).\n\n* **Fixed** -- ``1.2.3.post2`` (2020-02-02).\n'),
                         'Lead ``1.2.3.post1`` (2020-01-01).\n')

    def test_the_changelog_gives_every_kind_of_release(self) -> 'None':
        """A parse missing the pages, their post-releases or ``__version__`` refuses valid directives, and one
        keeping a dated pre-release accepts a version pip skips."""
        docs()
        known = releases()
        self.assertTrue({page.stem for page in CHANGELOG.glob('*.rst')} <= known)
        self.assertTrue(any(Version(version).is_prerelease
                            for page in CHANGELOG.glob('*.rst')
                            for version in dated(lead(page.read_text(encoding='utf-8')))), 'no pre-release dated')
        self.assertFalse([version for version in known if Version(version).is_prerelease])
        self.assertTrue(any(Version(version).is_postrelease for version in known), 'no post-release found')
        version = DUNDER.search((PACKAGE / '__init__.py').read_text(encoding='utf-8'))
        assert version is not None
        self.assertIn(Version(version['version']).base_version, known)


class ReadingTests(unittest.TestCase):
    """A directive is read where reST runs one, and not where a page shows one as an example."""

    def read(self, name: 'str', *lines: 'str') -> 'list[tuple[str, str]]':
        """The directives :func:`directives` reads in a file called ``name`` holding ``lines``."""
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / name
            path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            return directives(path)

    def test_a_literal_block_is_not_read(self) -> 'None':
        """A literal block's body, after a paragraph ending in ``::``, expanded or alone and with a space after it
        or not, or a ``code-block``, ``code`` or ``sourcecode`` directive, is skipped to its last line indented past
        the one opening it, by a space or more."""
        self.assertEqual(self.read(
            'page.rst',
            '.. code-block:: rst', '', '   .. versionadded:: 1.0.0rc1', '',            # 1
            'For example::', '', '   .. versionchanged:: 9.9.9', '',                   # 5
            '::', '', '   .. deprecated:: 9.9.9', '',                                   # 9
            '.. code:: rst', '', '   .. versionremoved:: 9.9.9', '',                    # 13
            '.. sourcecode:: rst', '', '   .. versionadded:: 9.9.9', '',                # 17
            '.. note::', '', '   Example::', '', '      .. versionadded:: 9.9.9', '',   # 21
            '   .. versionchanged:: 9.9.8',                                            # 27
        ), [('page.rst:27: versionchanged', '9.9.8')])
        self.assertEqual(self.read(
            'page.rst',
            'For example:: ', '', '   .. versionadded:: 1.0.0rc1', '',                 # 1
            'For example::', '', ' .. versionchanged:: 9.9.9', '',                     # 5
            '.. deprecated:: 9.9.8',                                                   # 9
        ), [('page.rst:9: deprecated', '9.9.8')])

    def test_an_inline_literal_is_not_read(self) -> 'None':
        """An inline literal showing a directive is no directive, within a line or opening it."""
        self.assertEqual(self.read('page.rst', 'Write ``.. versionadded:: 9.9.9`` in the docstring.',
                                   '``.. versionchanged:: 1.0.0rc1`` names a release candidate.'), [])

    def test_a_plain_comment_is_not_read(self) -> 'None':
        """Only a module's ``#:`` doc-comment is read: not a plain ``#`` comment beside it, nor a ``#:`` on a page,
        which reST reads as a paragraph."""
        self.assertEqual(self.read('module.py', '# .. versionadded:: 1.0.0rc1', '#: .. versionchanged:: 9.9.9'),
                         [('module.py:2: versionchanged', '9.9.9')])
        self.assertEqual(self.read('page.rst', '#: .. versionadded:: 1.0.0rc1'), [])

    def test_a_directive_inside_another_is_read(self) -> 'None':
        """One indented in a note or a list item, in a docstring or in a ``#:`` doc-comment is read."""
        self.assertEqual(self.read('page.rst', '.. note::', '', '   .. versionadded:: 9.9.9', '',
                                   '*  Text.', '', '   .. versionchanged:: 9.9.8'),
                         [('page.rst:3: versionadded', '9.9.9'), ('page.rst:7: versionchanged', '9.9.8')])
        self.assertEqual(self.read('module.py', 'class A:', '    """Doc.', '', '    .. versionadded:: 9.9.9',
                                   '    """', '', '    #: .. versionchanged:: 9.9.8', '    x = 1'),
                         [('module.py:4: versionadded', '9.9.9'), ('module.py:7: versionchanged', '9.9.8')])

    def test_a_directive_name_is_matched_in_any_case(self) -> 'None':
        """reST matches a directive's name in any case, so a ``Code-Block``'s body is skipped and a ``VersionAdded``
        is read."""
        self.assertEqual(self.read('page.rst', '.. Code-Block:: rst', '', '   .. versionadded:: 1.0.0rc1', '',
                                   '.. VersionAdded:: 9.9.9'), [('page.rst:5: VersionAdded', '9.9.9')])

    def test_a_hyphenated_alias_is_read(self) -> 'None':
        """Sphinx runs each hyphenated alias as the directive it stands for, so each is read, in any case as reST
        matches it and with its name as written, and one naming a pre-release is reported; ``versiondeprecated``,
        which Sphinx does not register, is not read."""
        self.assertEqual(self.read('page.rst', '.. version-added:: 9.9.9', '.. version-changed:: 9.9.8',
                                   '.. version-removed:: 9.9.7', '.. Version-Deprecated:: 9.9.6',
                                   '.. versiondeprecated:: 9.9.5'),
                         [('page.rst:1: version-added', '9.9.9'), ('page.rst:2: version-changed', '9.9.8'),
                          ('page.rst:3: version-removed', '9.9.7'), ('page.rst:4: Version-Deprecated', '9.9.6')])
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / 'page.rst'
            path.write_text('.. version-added:: 1.0.0rc1\n', encoding='utf-8')
            self.assertEqual(unreleased([path], {'1.0.0'}),
                             ['page.rst:1: version-added names 1.0.0rc1, which is no final or post release'])


class DirectiveTests(unittest.TestCase):
    """Each version directive in the package and on the pages names a release."""

    def setUp(self) -> 'None':
        docs()
        self.known = releases()

    def test_the_sources_hold_directives(self) -> 'None':
        """A pattern that missed every directive would leave the check below passing vacuously."""
        self.assertTrue([path for path in sources() if path.suffix == '.py' and directives(path)])
        self.assertTrue([path for path in sources() if path.suffix == '.rst' and directives(path)])

    def test_every_directive_names_a_release(self) -> 'None':
        """A version no one could install sends a reader looking for a release that does not exist."""
        self.assertEqual(unreleased(sources(), self.known), [])

    def test_the_check_reports_an_unreleased_version(self) -> 'None':
        """A pre-release, an unreleased version, an unpublished one, a missing one and one spaced after the ``..`` are
        each named; a final and a post release pass."""
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / 'module.py'
            path.write_text('"""Doc.\n'
                            '\n'
                            '.. versionadded:: 0.0.1.dev1\n'
                            '.. versionadded:: 0.4.9\n'
                            '.. versionchanged::\n'
                            '..  deprecated:: 0.8.5\n'
                            '..  deprecated:: 9.9.9\n'
                            '.. versionchanged:: 0.7.0.post1\n'
                            '.. versionchanged:: 1.0.0a1\n'
                            '\n'
                            '"""\n'
                            '#: .. versionremoved:: 0.8.4.post5\n', encoding='utf-8')
            self.assertEqual(unreleased([path], self.known), [
                'module.py:3: versionadded names 0.0.1.dev1, which is no final or post release',
                'module.py:4: versionadded names 0.4.9, which is no final or post release',
                'module.py:5: versionchanged names no version, which is no final or post release',
                'module.py:7: deprecated names 9.9.9, which is no final or post release',
                'module.py:9: versionchanged names 1.0.0a1, which is no final or post release',
                'module.py:12: versionremoved names 0.8.4.post5, which is no final or post release',
            ])
