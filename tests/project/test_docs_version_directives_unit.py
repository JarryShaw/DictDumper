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

A directive is read where reST runs one: opening its line, past any indent and any
bullet, enumerator or field marker, so not in an inline literal, and not in a literal
block's body, after a paragraph ending in ``::`` or a ``code-block``, ``code`` or
``sourcecode`` directive, where a page shows an example. That body is the lines
indented past where its opening line's text starts, or in a field past the least
indent of the field's lines after its marker, as docutils indents a list item's body
and a field's. One indented in another directive, a docstring or a ``#:`` doc-comment
is read, and so is a ``#:`` doc-comment after an assignment, on its last line, as
Sphinx's ``AfterCommentParser`` takes it. A directive's name matches in any case, as
reST matches it (PyPCAPKit#3901). Its ``::`` may follow one space and is followed by a
space or the line's end, as docutils' directive pattern in
``docutils.parsers.rst.states.Body.explicit.constructs`` has it; docutils reads any
other such line as a comment. A tab expands to the next multiple of 8 columns before a
line is matched: on a page as docutils' ``string2lines`` expands it, in a docstring by
its source line, as Sphinx's ``prepare_docstring`` does, and in a ``#:`` doc-comment
before an assignment by its text after the marker, as
``sphinx.pycode.parser.dedent_docstring`` does through ``inspect.cleandoc``. One after
an assignment keeps its tabs, as Sphinx does.

* :class:`ReleaseTests` -- how a page's lead gives its pre- and post-releases.
* :class:`ReadingTests` -- which lines are read as directives.
* :class:`DirectiveTests` -- every directive names one of the releases.

The source distribution ships no :file:`docs/`, so there the checks reading it skip.

"""

from __future__ import annotations

import ast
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

#: A version directive, matched where a line's reST starts (:func:`opening`), capturing its name and the
#: version it names. The name may be a hyphenated alias, such as ``version-added``, that
#: ``sphinx.domains.changeset.setup()`` registers as the same directive; reST matches a name in any case and
#: allows any whitespace after the ``..``. Around the ``::`` it takes one optional space before and a space or
#: the line's end after, as docutils' directive pattern ``\.\.[ ]+ (name) [ ]? :: ([ ]+|$)`` does; any other
#: such line is a comment. An empty version is captured to be refused.
DIRECTIVE = re.compile(r'\.\.\s+(?P<name>version(?:added|changed|removed)|deprecated'
                       r'|version-(?:added|changed|deprecated|removed))[ ]?::(?:[ ]+|$)(?P<version>\S*)',
                       re.IGNORECASE)
#: A directive whose body is a literal block, shown as code rather than run as reST; its name matches in any case
#: and may take the one space before the ``::`` that docutils' directive pattern allows (``[ ]?``). Nothing need
#: follow the ``::``: a line docutils reads as a comment, such as ``.. code::rst``, runs no body either.
CODE = re.compile(r'\.\.\s+(?:code-block|code|sourcecode)[ ]?::', re.IGNORECASE)
#: Explicit markup, such as a directive, which may end in ``::`` without opening a literal block.
MARKUP = re.compile(r'\.\.\s')
#: A bullet or an enumerator opening a list item, before the item's text, as in docutils' ``Body.patterns``; one
#: may follow another, nesting an item in an item.
ITEM = re.compile(r'(?:[-+*\u2022\u2023\u2043]|\(?(?:[0-9]+|[a-z]|[A-Z]|[ivxlcdm]+|[IVXLCDM]+|#)\)'
                  r'|(?:[0-9]+|[a-z]|[A-Z]|[ivxlcdm]+|[IVXLCDM]+|#)\.)(?: +|$)')
#: A field marker, before its body's first line, as in docutils' ``Body.patterns``.
FIELD = re.compile(r':(?![: ])(?:[^:\\]|\\.|:(?![ `]|$))*(?<! ):(?: +|$)')
#: A doc-comment's ``#:`` and the space after it, which Sphinx drops from its text.
COMMENT = re.compile(r'^(?P<indent>\s*)#: ?')
#: What follows an assignment on its last line when that is a doc-comment, capturing the comment and its text
#: as ``sphinx.pycode.parser``'s ``comment_re`` takes it.
AFTER = re.compile(r'[ \t\f]*(?P<comment>#: ?(?P<text>.*))')
#: The columns between tab stops: docutils' default ``tab_width``, autodoc's for ``prepare_docstring``, and
#: ``inspect.cleandoc``'s for a ``#:`` doc-comment's text.
TAB_WIDTH = 8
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


def opening(line: 'str') -> 'tuple[int, int | None]':
    """Where ``line``'s reST starts, past its indent, any :data:`ITEM` and a :data:`FIELD`, and where that
    field marker starts, or :data:`None` for a line opening no field."""
    start = len(line) - len(line.lstrip())
    while (item := ITEM.match(line, start)) is not None:
        start = item.end()
    field = FIELD.match(line, start)
    return (start, None) if field is None else (field.end(), start)


def body(lines: 'list[str]', index: 'int', field: 'int') -> 'int':
    """The indent of the body of a field marked at column ``field`` of ``lines[index]``: the least of its lines
    after, those indented past ``field`` up to the first that is not, as docutils'
    ``get_first_known_indented`` takes it, or ``field`` for none."""
    indents = []  # type: list[int]
    for line in lines[index + 1:]:
        if line.strip():
            indent = len(line) - len(line.lstrip())
            if indent <= field:
                break
            indents.append(indent)
    return min(indents, default=field)


def after(text: 'str') -> 'dict[int, tuple[int, str]]':
    """Each ``#:`` doc-comment after an assignment in the module ``text``, by its line, as its column and text.

    Sphinx's ``AfterCommentParser`` reads the comment right after an assignment's value, on its last line, so not
    one in a string, inside the brackets of a value spanning lines or after another statement. Every assignment
    is read, as every ``#:`` line is, though Sphinx records a module's and a class's variables and an
    ``__init__``'s ``self`` attributes only.

    """
    lines = text.split('\n')
    found = {}  # type: dict[int, tuple[int, str]]
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            line = lines[node.end_lineno - 1]
            # NOTE: ast counts columns in UTF-8 bytes.
            match = AFTER.match(line, len(line.encode('utf-8')[:node.end_col_offset].decode('utf-8')))
            if match is not None:
                found[node.end_lineno] = (match.start('comment'), match['text'])
    return found


def directives(path: 'pathlib.Path') -> 'list[tuple[str, str]]':
    """Each version directive in ``path``, as where it is and the version it names.

    A literal block's body, after a paragraph ending in ``::`` or a :data:`CODE` directive, runs to the last line
    indented past where that line's reST starts (:func:`opening`), or for a field past its :func:`body`, and is
    skipped. A ``.py`` file's ``#:`` doc-comment is read without its marker, and one after an assignment
    (:func:`after`) apart from the code before it. Tabs expand to stops every :data:`TAB_WIDTH` columns, counted
    from the line's start, or for a doc-comment before an assignment from its text's.

    """
    where = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    text = path.read_text(encoding='utf-8')
    inline = after(text) if path.suffix == '.py' else {}
    lines = []  # type: list[str]
    for number, line in enumerate(text.splitlines(), start=1):
        if number in inline:
            line = line[:inline[number][0]]
        comment = COMMENT.match(line) if path.suffix == '.py' else None
        if comment is None:
            line = line.expandtabs(TAB_WIDTH)
        else:
            line = comment['indent'].expandtabs(TAB_WIDTH) + line[comment.end():].expandtabs(TAB_WIDTH)
        lines.append(line)
    found = []  # type: list[tuple[str, str]]
    literal = None  # type: int | None  # the indent a literal block's body is past, while one is open
    for number, line in enumerate(lines, start=1):
        if number in inline:
            doc = inline[number][1]
            match = DIRECTIVE.match(doc, opening(doc)[0])
            if match is not None:
                found.append((f'{where}:{number}: {match["name"]}', match['version']))
        indent = len(line) - len(line.lstrip())
        if literal is not None and (not line.strip() or indent > literal):
            continue
        literal = None
        start, field = opening(line)
        match = DIRECTIVE.match(line, start)
        if match is not None:
            found.append((f'{where}:{number}: {match["name"]}', match['version']))
        if CODE.match(line, start) or (line.rstrip().endswith('::') and not MARKUP.match(line, start)):
            literal = start if field is None else body(lines, number - 1, field)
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

    def test_a_literal_block_in_a_list_item_or_a_field_holds_its_body(self) -> 'None':
        """docutils indents a literal block opened in a list item past the item's text, and in a field past the
        least indent of the field's lines after its marker, so a line indented less is read."""
        self.assertEqual(self.read(
            'page.rst',
            '* Example::', '', '     code', '', '  .. versionadded:: 1.0.0rc1', '',                           # 1
            '* Example::', '', '   .. versionadded:: 9.9.9', '',                                             # 7
            '#. Example::', '', '      code', '', '   .. versionchanged:: 1.0.0rc2', '',                      # 11
            ':Example: Text::', '', '               code', '', '           .. deprecated:: 1.0.0rc3', '',     # 17
            ':Example: Text::', '', '             code', '', '          .. deprecated:: 9.9.9', '',           # 23
            '   More.', '', '.. versionremoved:: 1.0.0rc4',                                                  # 29
        ), [('page.rst:5: versionadded', '1.0.0rc1'), ('page.rst:15: versionchanged', '1.0.0rc2'),
            ('page.rst:21: deprecated', '1.0.0rc3'), ('page.rst:31: versionremoved', '1.0.0rc4')])

    def test_a_directive_opening_a_list_item_or_a_field_is_read(self) -> 'None':
        """docutils runs a directive past a bullet, an enumerator or a field marker on its line; a note there holds
        reST, not a literal block, and a code block there holds the lines indented past it."""
        self.assertEqual(self.read(
            'page.rst',
            '* .. versionadded:: 1.0.0rc1', '',                                                          # 1
            '1. .. versionchanged:: 1.0.0rc2', '',                                                       # 3
            ':Example: .. deprecated:: 1.0.0rc3', '',                                                    # 5
            '* .. note::', '', '     .. versionremoved:: 1.0.0rc4', '',                                  # 7
            '* .. code-block:: rst', '', '     .. versionadded:: 9.9.9', '', '  .. versionadded:: 1.0.0rc5',  # 11
        ), [('page.rst:1: versionadded', '1.0.0rc1'), ('page.rst:3: versionchanged', '1.0.0rc2'),
            ('page.rst:5: deprecated', '1.0.0rc3'), ('page.rst:9: versionremoved', '1.0.0rc4'),
            ('page.rst:15: versionadded', '1.0.0rc5')])

    def test_an_indented_directive_ending_in_its_delimiter_opens_no_literal_block(self) -> 'None':
        """A directive taking no argument, such as a docstring's indented ``.. note::``, ends in ``::`` but holds
        reST, so a directive in it is read; a paragraph opening with ``...`` is no markup and opens a literal block."""
        self.assertEqual(self.read('module.py', 'class A:', '    """Doc.', '', '    .. note::', '',
                                   '        .. versionadded:: 1.0.0rc1', '    """'),
                         [('module.py:6: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read('page.rst', '... as follows::', '', '   .. versionadded:: 9.9.9', '',
                                   '.. versionadded:: 9.9.8'), [('page.rst:5: versionadded', '9.9.8')])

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

    def test_a_doc_comment_after_an_assignment_is_read(self) -> 'None':
        """Sphinx reads a ``#:`` doc-comment after an assignment's value, on its last line, keeping its tabs, so it
        is read and a tab before its ``::`` makes a comment; one in a string, inside a value's brackets or after
        another statement is not."""
        self.assertEqual(self.read(
            'module.py',
            'X = 1  #: .. versionadded:: 1.0.0rc1', "Y = '#: .. versionadded:: 9.9.9'",             # 1
            'Z = (', '    1,  #: .. versionadded:: 9.9.8', ')  #: .. versionchanged:: 1.0.0rc2',     # 3
            'print(1)  #: .. deprecated:: 9.9.7', 'W = 1; print(2)  #: .. deprecated:: 9.9.6',      # 6
            'ABCDEFG = 1  #: .. versionadded\t:: 9.9.5', '', '',                                     # 8
            'class A:', '    """Doc."""', '', '    x: int  #: .. versionremoved:: 1.0.0rc3',         # 11
        ), [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:5: versionchanged', '1.0.0rc2'),
            ('module.py:14: versionremoved', '1.0.0rc3')])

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

    def test_one_space_before_the_delimiter_is_read(self) -> 'None':
        """docutils runs a directive with one space before its ``::``, so it is read, with its name as written."""
        self.assertEqual(self.read('page.rst', '.. versionadded :: 9.9.9', '.. Version-Changed :: 9.9.8'),
                         [('page.rst:1: versionadded', '9.9.9'), ('page.rst:2: Version-Changed', '9.9.8')])

    def test_two_spaces_before_the_delimiter_are_not_read(self) -> 'None':
        """Two spaces before its ``::`` make the line a comment, as docutils reads it; the one-space line after is."""
        self.assertEqual(self.read('page.rst', '.. versionadded  :: 1.0.0rc1', '.. versionchanged :: 9.9.9'),
                         [('page.rst:2: versionchanged', '9.9.9')])

    def test_a_code_block_spaced_before_its_delimiter_is_not_read(self) -> 'None':
        """A ``code-block``, ``code`` or ``sourcecode`` directive with one space before its ``::`` opens a literal
        block, so its body is skipped."""
        self.assertEqual(self.read(
            'page.rst',
            '.. code-block :: rst', '', '   .. versionadded:: 1.0.0rc1', '',            # 1
            '.. code :: rst', '', '   .. versionchanged:: 9.9.9', '',                   # 5
            '.. sourcecode :: rst', '', '   .. deprecated:: 9.9.9', '',                 # 9
            '.. versionremoved:: 9.9.8',                                               # 13
        ), [('page.rst:13: versionremoved', '9.9.8')])

    def test_a_spaced_directive_naming_a_pre_release_is_reported(self) -> 'None':
        """One space before the ``::`` hides no pre-release from the check."""
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / 'page.rst'
            path.write_text('.. versionadded :: 1.0.0rc1\n', encoding='utf-8')
            self.assertEqual(unreleased([path], {'1.0.0'}),
                             ['page.rst:1: versionadded names 1.0.0rc1, which is no final or post release'])

    def test_a_tab_on_a_page_expands_to_the_next_stop(self) -> 'None':
        """docutils expands a page's tab to the next multiple of 8 columns, one space after ``.. versionadded``."""
        self.assertEqual(self.read('page.rst', '.. versionadded\t:: 9.9.9'), [('page.rst:1: versionadded', '9.9.9')])

    def test_a_tab_expanding_to_spaces_is_not_read(self) -> 'None':
        """After ``.. deprecated`` a tab expands to three spaces, which make the line a comment."""
        self.assertEqual(self.read('page.rst', '.. deprecated\t:: 9.9.9'), [])

    def test_a_code_block_with_a_tab_before_its_delimiter_is_not_read(self) -> 'None':
        """After ``.. code`` a tab expands to one space, so the directive opens a literal block."""
        self.assertEqual(self.read('page.rst', '.. code\t:: rst', '', '   .. versionadded:: 1.0.0rc1', '',
                                   '.. versionchanged:: 9.9.9'), [('page.rst:5: versionchanged', '9.9.9')])

    def test_a_docstring_tab_expands_by_its_source_columns(self) -> 'None':
        """Sphinx expands a docstring's tab by its source line: five spaces at column 19, one at column 23."""
        self.assertEqual(self.read(
            'module.py',
            'class A:', '    """Doc.', '', '    .. versionadded\t:: 9.9.9', '', '    """', '',              # 1
            '    def f(self):', '        """Doc.', '', '        .. versionadded\t:: 9.9.8', '', '        """',  # 8
        ), [('module.py:11: versionadded', '9.9.8')])

    def test_a_doc_comment_tab_expands_by_its_text_columns(self) -> 'None':
        """Sphinx expands a ``#:`` doc-comment's tab by its text after the marker, not by its source line: one
        space after ``.. versionadded``, eight after ``.. version-added``."""
        self.assertEqual(self.read('module.py', '#: Doc.', '#:', '#: .. versionadded\t:: 9.9.9', 'X = 1', '',
                                   'class A:', '    #: .. version-added\t:: 9.9.8', '    y = 2'),
                         [('module.py:3: versionadded', '9.9.9')])

    def test_no_space_after_the_delimiter_is_not_read(self) -> 'None':
        """docutils needs a space or the line's end after the ``::``, so the line is a comment."""
        self.assertEqual(self.read('page.rst', '.. versionadded::9.9.9', '.. versionadded ::9.9.8'), [])

    def test_a_directive_naming_no_version_is_read(self) -> 'None':
        """The line's end may follow the ``::``, so a directive naming no version is read, to be refused."""
        self.assertEqual(self.read('page.rst', '.. versionadded::'), [('page.rst:1: versionadded', '')])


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
