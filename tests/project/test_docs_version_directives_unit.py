# -*- coding: utf-8 -*-
"""#227, #564: every version directive names a final or post release.

A ``versionadded``, ``versionchanged``, ``versionremoved`` or ``deprecated``
directive, or its alias ``version-added``, ``version-changed``, ``version-removed``
or ``version-deprecated``, in a :mod:`dictdumper` docstring or doc-comment, or on a
page under :file:`docs/source/`, names a final or post release, or the release in
progress; pip skips a pre-release unless asked for one.
``sphinx.domains.changeset.setup()`` registers each alias as the same directive from
Sphinx 9.0 on, the ``docs`` extra's floor (#398). CI checks out without tags, so the
releases come from the changelog under :file:`docs/source/changelog/`:

* each page there, which is a final release;
* each post-release a page's lead names with its date, as in ``0.5.0.post1``
  (2018-06-29); one named without a date was never published, and a pre-release
  it dates is left out;
* the release ``dictdumper.__version__`` leads up to, or the patch, minor or major release
  after it, since a directive may name the release in progress before its page exists
  (#564).

A directive is read where reST runs one: opening its line, past any indent and any
bullet, enumerator, field marker, option or footnote's or citation's label, so not in
an inline literal, not on the next line of a paragraph or of explicit markup's text,
not past an enumerator above a line at its column that does not open with the next
enumerator or ``#``, where docutils' ``is_enumerated_list_item`` starts a paragraph,
not in a doctest block, a line block's text past its ``|``, a comment's indented
block, the field list opening a page past blank lines, comments, targets,
substitution definitions and directives such as ``meta`` or ``index`` writing no
node docutils' ``DocInfo`` transform stops at, nor any in the content of
``rst-class``, ``cssclass``, ``module``, ``py:module`` or ``js:module``, which Sphinx
keeps as the page's metadata, an overline's title at a page's, a docstring's or a
``#:`` doc-comment's margin
or a simple table docutils refuses, and
not in a literal block's body, after a paragraph ending in ``::`` or a
``code-block``, ``code`` or ``sourcecode`` directive, where a page shows
an example. That body is the lines indented past where its opening line's text starts,
or in a field or an option past the least indent of its lines after the marker, as
docutils indents a list item's body and a field's; after a paragraph, the lines at
that edge led by one quote are docutils' quoted literal block. A paragraph's only line
ending in ``::``, with a deeper line right below it, is a definition list's term
instead, and its definition is read. An underline ends a paragraph only on the
paragraph's second line, and not when it is shorter than four characters and than the
line above, counted in columns as docutils counts them. A bare ``::``, or another
adornment shorter than four characters, is a paragraph's text, unless it is an
overline its title fits. Whitespace other than a space, opening a page's line, a
docstring's line past the margin Sphinx cuts or a line at the edge the line before
sets, opens a paragraph, and at a paragraph's edge goes on with it.

A module holds reST in its strings, each up to its closing quotes, and ``#:``
doc-comments, a docstring's or an attribute's from right after its opening quotes, and
a Google section as napoleon writes it, a ``Warns`` entry's text after its name, and a
``Returns`` block at its text's edge literal to the section's end. A ``Warns`` entry's
text is read where napoleon starts it on a line of its own, and a ``Raise`` or
``Raises`` entry's on its first line only, as napoleon joins its lines into one. An
entry's text, or a ``Returns`` section's after its type, starting on a line of its own
and ending in ``::`` holds the rest as one on the entry's line does. napoleon reads
the first line of an attribute's, a data's or a property's doc as a type, a colon and
its text, once in each of its two passes, and indents the rest of that doc under the
text when it ends in ``::``, literal, or explicit markup's block, unless that is a
line block's or a doctest's ``::``, one alone after an admonition such as ``note``,
``seealso``, ``todo`` or another directive running its content as reST with no
argument, or one ending the argument of a version directive, ``admonition``,
``topic``, ``only``, ``container``, ``sidebar`` or ``csv-table``, or being all of it
but for ``container``'s, which runs that rest as its content; a line block's text, a
doctest or an argument ending there goes on into the rest up to a blank line, as does
the argument ``container``, ``sidebar`` or ``csv-table`` alone takes from the rest
with no blank line after it. A property is a function decorated by ``property``,
``cached_property`` or ``abstractproperty``, by a name imported for one or by a class
the module derives from one, at any depth. A docstring's first line sits at the margin
of the lines after it, as Sphinx's ``prepare_docstring`` sets it, not at its quotes,
and goes on past a backslash after its text. One indented in another directive, a
docstring or a ``#:`` doc-comment is read, and so is a ``#:`` doc-comment after an
assignment, on its last line, as Sphinx's ``AfterCommentParser`` takes it. Every
``#:`` line and every assignment's doc is read, though Sphinx takes a ``#:`` line only
in a run right above an assignment or after one on its last line, and records only a
module's and a class's variables and an ``__init__``'s ``self`` attributes; so is a
directive past an enumerator opening the text of an entry napoleon does not join, as
in ``x: 1.``, though it writes the entry's next line at the enumerator's column, where
``is_enumerated_list_item`` starts a paragraph as above.

A directive's name matches in any case, as reST matches it (PyPCAPKit#3901). Spaces
follow its ``..``, and its ``::`` may follow one space and is followed by a space or
the line's end, as docutils' directive pattern in
``docutils.parsers.rst.states.Body.explicit.constructs`` has it; docutils reads any
other such line as a comment. A tab expands to the next multiple of 8 columns before a
line is matched: on a page as docutils' ``string2lines`` expands it, in a docstring by
its source line, as Sphinx's ``prepare_docstring`` does, and in a ``#:`` doc-comment
before an assignment by its text after the marker, as
``sphinx.pycode.parser.dedent_docstring`` does through ``inspect.cleandoc``. One after
an assignment keeps its tabs, as Sphinx does, though napoleon strips its first line,
so a tab opening it indents nothing.

* :class:`ReleaseTests` -- how a page's lead gives its pre- and post-releases, and
  ``__version__`` the release in progress and the three after it.
* :class:`ReadingTests` -- which lines are read as directives.
* :class:`DirectiveTests` -- every directive names one of the releases.

The source distribution ships only the changelog pages of :file:`docs/`, so there the
checks reading the rest of it skip.

"""

from __future__ import annotations

import ast
import io
import os
import pathlib
import re
import tempfile
import tokenize
import unicodedata
import unittest
from unittest import mock

from packaging.version import Version

from tests import _workflows
from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

ROOT = _workflows.ROOT
PACKAGE = ROOT / 'dictdumper'
CHANGELOG = SOURCE_DIR / 'changelog'

#: A version directive, matched where a line's reST starts (:func:`opening`), capturing its name and the
#: version it names. The name may be a hyphenated alias, such as ``version-added``, that
#: ``sphinx.domains.changeset.setup()`` registers as the same directive; reST matches a name in any case. It
#: takes spaces after the ``..``, one optional space before the ``::`` and a space or the line's end after, as
#: docutils' directive pattern ``\.\.[ ]+ (name) [ ]? :: ([ ]+|$)`` does; any other such line is a comment.
#: An empty version is captured to be refused.
DIRECTIVE = re.compile(r'\.\.[ ]+(?P<name>version(?:added|changed|removed)|deprecated'
                       r'|version-(?:added|changed|deprecated|removed))[ ]?::(?:[ ]+|$)(?P<version>\S*)',
                       re.IGNORECASE)
#: A directive whose body is a literal block, shown as code rather than run as reST; its name matches in any case
#: and may take the one space before the ``::`` that docutils' directive pattern allows (``[ ]?``). Nothing need
#: follow the ``::``: a line docutils reads as a comment, such as ``.. code::rst``, runs no body either.
CODE = re.compile(r'\.\.[ ]+(?:code-block|code|sourcecode)[ ]?::', re.IGNORECASE)
#: A directive running its content as reST alone on its line, with no argument, as Sphinx 9.2.0 runs each; its
#: ``::`` opens no literal block, so napoleon's rest indented under one is its content, unless the directive may
#: take an argument (``optional``) and no blank line follows: that rest is then the argument, up to a blank line.
EMPTY = re.compile(r'\.\.[ ]+(?:attention|caution|danger|error|hint|important|note|tip|warning|seealso|todo|epigraph'
                   r'|compound|highlights|pull-quote|header|footer|(?P<optional>container|sidebar|csv-table))'
                   r'[ ]?::[ ]*$', re.IGNORECASE)
#: A directive running its content as reST after an argument whose text ends the line in ``::``, which opens no
#: literal block, as Sphinx 9.2.0 runs each; napoleon's rest indented under one is its content. That ``::`` may be
#: all of the argument, but for ``container``, which makes no class of it.
ARGUED = re.compile(r'\.\.[ ]+(?:(?:version(?:added|changed|removed)|deprecated|version-(?:added|changed|deprecated'
                    r'|removed)|admonition|topic|only|sidebar|csv-table)[ ]?::[ ]+(?:\S.*)?|container[ ]?::[ ]+\S.*)'
                    r'::[ ]*$', re.IGNORECASE)
#: Explicit markup, such as a directive, a line block or a doctest block, which may end in ``::`` without opening a
#: literal block; docutils opens explicit markup with ``..`` and spaces or the line's end.
MARKUP = re.compile(r'\.\.(?:[ ]+|$)|\|(?: |$)|>>>(?: |$)')
#: A simple reference name, docutils' ``Inliner.simplename``.
NAME = r'[^\W_]+(?:[-._+:][^\W_]+)*'
#: Explicit markup, and a directive or a substitution definition, before its text, as in docutils'
#: ``Body.explicit.constructs``.
EXPLICIT = re.compile(r'\.\.(?:[ ]+|$)')
CONSTRUCT = re.compile(r'\.\.[ ]+(?:\|[^|]+\|[ ]+)?' + NAME + r'[ ]?::(?:[ ]+|$)')
#: A doctest block's opening; docutils' ``Body.doctest`` holds the lines after it up to a blank one.
DOCTEST = re.compile(r'>>>(?: |$)')
#: A simple table's top border, and any of its borders, docutils' ``simple_table_top_pat`` and
#: ``simple_table_border_pat``.
TOP = re.compile(r'=+(?: +=+)+ *$')
BORDER = re.compile(r'=+[ =]*$')
#: A bullet or an enumerator opening a list item, before the item's text, as in docutils' ``Body.patterns``; one
#: may follow another, nesting an item in an item.
ITEM = re.compile(r'(?:[-+*\u2022\u2023\u2043]|\(?(?:[0-9]+|[a-z]|[A-Z]|[ivxlcdm]+|[IVXLCDM]+|#)\)'
                  r'|(?:[0-9]+|[a-z]|[A-Z]|[ivxlcdm]+|[IVXLCDM]+|#)\.)(?: +|$)')
#: The Roman numerals, largest first, with their subtractive pairs, for an enumerator's next (:func:`enumerated`).
ROMAN = (('m', 1000), ('cm', 900), ('d', 500), ('cd', 400), ('c', 100), ('xc', 90), ('l', 50), ('xl', 40),
         ('x', 10), ('ix', 9), ('v', 5), ('iv', 4), ('i', 1))
#: An option in an option list, as in docutils' ``Body.pats``.
OPTION = (r'(?:[-+][a-zA-Z0-9](?: ?(?:[a-zA-Z][a-zA-Z0-9_-]*|<[^<>]+>))?'
          r'|(?:--|/)[a-zA-Z0-9][a-zA-Z0-9_-]*(?:[ =](?:[a-zA-Z][a-zA-Z0-9_-]*|<[^<>]+>))?)')
#: A field marker, before its body's first line, as in docutils' ``Body.patterns``.
MARKER = re.compile(r':(?![: ])(?:[^:\\]|\\.|:(?![ `]|$))*(?<! ):(?: +|$)')
#: A field marker, an option list item's options, or a footnote's or a citation's label, before its body's first
#: line, as in docutils' ``Body.patterns`` and ``Body.explicit.constructs``.
FIELD = re.compile(MARKER.pattern + '|' + OPTION + '(?:, ' + OPTION
                   + r')*(?:  +| ?$)|\.\.[ ]+\[(?:[0-9]+|#(?:' + NAME + r')?|\*|' + NAME + r')\](?: +|$)')
#: A quoted literal block's quote, leading each of its lines: docutils' ``nonalphanum7bit``.
QUOTE = re.compile(r'[!-/:-@\[-`{-~]')
#: A line ending the paragraph above it, as docutils' ``Text`` state takes a section's underline.
UNDERLINE = re.compile(r'(?P<mark>[!-/:-@\[-`{-~])(?P=mark)* *$')
#: An anonymous target, as in docutils' ``Body.patterns``.
ANONYMOUS = re.compile(r'__(?: |$)')
#: A directive, after its ``..``, writing no node docutils' ``DocInfo`` transform stops at, so a page's field list
#: after it is still its docinfo; one in :data:`HOLDING` also writes its content's nodes.
QUIET = re.compile(r'(?:default-role|role|rst-class|cssclass|meta|sectionauthor|codeauthor|moduleauthor'
                   r'|default-domain|index|(?:py:|js:)?module|(?:py:)?currentmodule|c:namespace(?:-push|-pop)?'
                   r'|cpp:namespace(?:-push|-pop)?|sectnum|target-notes|title)[ ]?::(?:[ ]+|$)', re.IGNORECASE)
#: A :data:`QUIET` directive writing its content's nodes, the lines past the blank one ending its arguments.
HOLDING = re.compile(r'(?:rst-class|cssclass|(?:py:|js:)?module)[ ]?::(?:[ ]+|$)', re.IGNORECASE)
#: A line no directive line below it continues: explicit markup, an anonymous target, a line block, a doctest
#: block, a section adornment or a table's border, as in docutils' ``Body.patterns``.
BREAK = re.compile(MARKUP.pattern + '|' + ANONYMOUS.pattern + '|' + UNDERLINE.pattern + r'|\+[-=+]+ *$|' + TOP.pattern)
#: A doc-comment's ``#:`` and the space after it, which Sphinx drops from its text.
COMMENT = re.compile(r'^(?P<indent>\s*)#: ?')
#: What follows an assignment on its last line when that is a doc-comment, capturing the comment and its text
#: as ``sphinx.pycode.parser``'s ``comment_re`` takes it.
AFTER = re.compile(r'[ \t\f]*(?P<comment>#: ?(?P<text>.*))')
#: The columns between tab stops: docutils' default ``tab_width``, autodoc's for ``prepare_docstring``, and
#: ``inspect.cleandoc``'s for a ``#:`` doc-comment's text.
TAB_WIDTH = 8
#: A Google section's header, as ``sphinx.ext.napoleon``'s ``_google_section_regex`` takes it, capturing its name.
HEADER = re.compile(r'(?P<name>[\w ]+?) *: *$')
#: The Google sections napoleon reads as fields, an entry's lines after its first losing their least indent, as
#: docutils' field body does; napoleon then indents an entry's literal block when its first line is at that edge,
#: but for the sections in :data:`UNFIXED`.
FIELDS = ('args', 'arguments', 'attributes', 'keyword args', 'keyword arguments', 'other parameters', 'parameters',
          'raise', 'raises', 'receive', 'receives', 'warn', 'warns')
#: The sections of :data:`FIELDS` whose entries napoleon writes without ``_fix_field_desc``.
UNFIXED = ('attributes', 'raise', 'raises')
#: The sections of :data:`FIELDS` whose entry napoleon writes as one line, its lines joined by newlines, so no
#: markup opens past its text's first line.
JOINED = ('raise', 'raises')
#: The sections of :data:`FIELDS` whose entry's text napoleon writes after its name and ``--``, in that paragraph
#: (:func:`dashed`).
WARNS = ('warn', 'warns')
#: A list's first line, which napoleon's ``_is_list`` starts on a line of its own: its ``_bullet_list_regex`` and
#: ``_enumerated_list_regex``.
LISTED = re.compile(r'(?:[*+-]|(?:\d+|#|[ivxlcdm]+|[IVXLCDM]+|[a-zA-Z])\.|\((?:\d+|#|[ivxlcdm]+|[IVXLCDM]+|[a-zA-Z])\))'
                    r'(?:\s+\S|\s*$)')
#: The Google sections napoleon reads a type from at their first line's colon, the description after it.
RETURNS = ('return', 'returns')
#: What napoleon's ``_partition_field_on_colon`` passes over to find a Google entry's colon: a role, inline code, a
#: ``:meta`` field or a hyperlink, as its ``_xref_or_code_regex`` takes them.
XREF = re.compile(r'((?::(?:[a-zA-Z0-9]+[\-_+:.])*[a-zA-Z0-9]+:`.+?`)|(?:``.+?``)|(?::meta .+:.*)'
                  r'|(?:`.+?\s*(?<!\x00)<.*?>`))')
#: The colon ending a Google entry's name and type, napoleon's ``_single_colon_regex``.
COLON = re.compile(r'(?<!:):(?!:)')
#: The decorators making a function a property, as autodoc's ``PropertyDocumenter`` takes an instance of
#: :class:`property`, of :class:`functools.cached_property` or of a subclass, such as ``abc.abstractproperty``.
PROPERTIES = ('property', 'cached_property', 'abstractproperty')
#: A string's prefix and opening quotes.
QUOTED = re.compile(r'(?P<prefix>[a-zA-Z]*)(?:"""|\'\'\'|"|\')')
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
    """Every final and post release the changelog records, and the base version of ``__version__`` with the patch,
    minor and major release after it, since a directive may name the release in progress before its page exists."""
    found = set()  # type: set[str]
    for page in CHANGELOG.glob('*.rst'):
        found.add(page.stem)
        found.update(dated(lead(page.read_text(encoding='utf-8'))))
    match = DUNDER.search((PACKAGE / '__init__.py').read_text(encoding='utf-8'))
    if match is not None:
        version = Version(Version(match['version']).base_version)
        major, minor, micro = (*version.release, 0, 0)[:3]
        found.update((str(version), f'{major}.{minor}.{micro + 1}', f'{major}.{minor + 1}.0', f'{major + 1}.0.0'))
    return {version for version in found if not Version(version).is_prerelease}


def columns(text: 'str') -> 'int':
    """The columns ``text`` takes, as docutils' ``column_width`` counts them: two for an East Asian wide or
    full-width character, one less for a combining one."""
    return (sum(2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1 for char in text)
            - sum(1 for char in text if unicodedata.combining(char)))


def roman(number: 'int') -> 'str':
    """``number`` as a lower-case Roman numeral."""
    text = ''
    for numeral, value in ROMAN:
        count, number = divmod(number, value)
        text += numeral * count
    return text


def enumerated(item: 're.Match[str]', below: 'str') -> 'bool':
    """Whether the :data:`ITEM` ``item`` opens a list item above the line ``below`` it, blank past its text's end:
    a bullet does, and an enumerator, as docutils' ``is_enumerated_list_item`` takes one, when that line is blank,
    is not at its column, or opens with the next enumerator or ``#`` in its format, as ``make_enumerator`` gives
    them."""
    marker = item.group().rstrip()
    indent = len(below) - len(below.lstrip())
    if marker[-1] not in '.)' or not below.strip() or indent != item.start():  # a bullet ends in neither
        return True
    prefix, text, suffix = marker[:marker.startswith('(')], marker[marker.startswith('('):-1], marker[-1]
    if text == '#' or text.isdigit():
        upcoming = '#' if text == '#' else str(int(text) + 1)
    elif len(text) == 1 and text not in 'iI':
        upcoming = '' if text in 'zZ' else chr(ord(text) + 1)
    else:
        values = [value for char in text.lower() for numeral, value in ROMAN if numeral == char]
        total = sum(-value if value < later else value for value, later in zip(values, values[1:] + [0]))
        upcoming = roman(total + 1).upper() if text.isupper() else roman(total + 1)
    return any(below.startswith(f'{prefix}{form}{suffix} ', indent) for form in (upcoming, '#') if form)


def opening(line: 'str', below: 'str | None' = None) -> 'tuple[int, int | None]':
    """Where ``line``'s reST starts, past its indent, any :data:`ITEM` and a :data:`FIELD`, and where that
    marker starts, or :data:`None` for a line opening no field or option. Given the line ``below`` it, an
    enumerator that opens no item (:func:`enumerated`) starts a paragraph's text instead."""
    start = len(line) - len(line.lstrip())
    while (item := ITEM.match(line, start)) is not None:
        if below is not None and not enumerated(item, below):
            return start, None
        start = item.end()
    field = FIELD.match(line, start)
    return (start, None) if field is None else (field.end(), start)


def body(lines: 'list[str]', index: 'int', field: 'int') -> 'int':
    """The indent of the body of a field marked at column ``field`` of ``lines[index]``: the least of its lines
    after, those indented past ``field`` up to the first that is not, as docutils'
    ``get_first_known_indented`` takes it, or one past ``field`` for none."""
    indents = []  # type: list[int]
    for line in lines[index + 1:]:
        if line.strip():
            indent = len(line) - len(line.lstrip())
            if indent <= field:
                break
            indents.append(indent)
    return min(indents, default=field + 1)


def table(lines: 'list[str]', index: 'int', indent: 'int', limit: 'int') -> 'tuple[int, bool]':
    """The index of the last line of the simple table whose top border opens ``lines[index]`` at column ``indent``,
    up to ``lines[limit]``, and whether docutils refuses it, as its ``isolate_simple_table`` and
    ``SimpleTableParser`` read one: for a border unlike the top, no bottom border, or text in a margin between
    columns."""
    found = None  # type: int | None
    for end in range(index + 1, limit + 1):
        if lines[end][:indent].strip() or not BORDER.match(lines[end], indent):
            continue
        if len(lines[end].strip()) != len(lines[index].strip()):
            return end, True
        if found is not None or end == limit or not lines[end + 1].strip():
            break
        found = end
    else:
        return limit if found is None else found, True
    columns = [match.span() for match in re.finditer('=+', lines[index])]
    cells = [row for row in lines[index + 1:end] if not BORDER.match(row, indent)]
    return end, any(row[stop:begin].strip() for row in cells for (_, stop), (begin, _) in zip(columns, columns[1:]))


def passed(lines: 'list[str]') -> 'int':
    """The first of ``lines`` past blank lines and any comment, target, substitution definition or :data:`QUIET`
    directive with its indented block, a target's up to a blank line, the nodes docutils' ``DocInfo`` transform
    passes; a :data:`HOLDING` one with an argument stops it if its content, dedented, does."""
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.strip():
            anonymous = ANONYMOUS.match(line) is not None  # an anonymous target, as ``__ http://x``
            markup = EXPLICIT.match(line)
            if not anonymous and (markup is None or line.startswith('[', markup.end()) or CONSTRUCT.match(line)
                                  and not line.startswith('|', markup.end()) and not QUIET.match(line, markup.end())):
                break
            start, target = index, anonymous or line.startswith('_', markup.end())
            while index + 1 < len(lines) and (lines[index + 1].strip() and lines[index + 1][0] == ' '
                                              or not lines[index + 1].strip() and not target):
                index += 1  # its indented block
            if not anonymous and (holding := HOLDING.match(line, markup.end())) is not None:
                block = lines[start + 1:index + 1]
                below = next((row for row, text in enumerate(block) if not text.strip()), len(block))
                content = block[below + 1:]  # blank lines kept, as one ends a nested directive's arguments
                margin = min((len(text) - len(text.lstrip()) for text in content if text.strip()), default=0)
                body = [text[margin:] for text in content]
                # no argument fails the directive
                if (line[holding.end():].strip() or below) and ''.join(body).strip() and passed(body) < len(body):
                    return start
        index += 1
    return index


def docinfo(lines: 'list[str]') -> 'range':
    """The rows of the field list opening a page's ``lines``, past the lines :func:`passed` passes: docutils'
    ``DocInfo`` transform takes it as the page's docinfo, and Sphinx's ``MetadataCollector`` keeps it as the page's
    metadata rather than rendering it."""
    index = passed(lines)
    if index == len(lines) or MARKER.match(lines[index]) is None:
        return range(0)
    end = index + 1
    while end < len(lines) and (not lines[end].strip() or lines[end][0] == ' ' or MARKER.match(lines[end])):
        end += 1
    return range(index, end)


def partition(line: 'str') -> 'int | None':
    """Where a Google entry's description starts in ``line``, past the first :data:`COLON` outside an
    :data:`XREF` and the spaces after it, as napoleon's ``_partition_field_on_colon`` splits it, or :data:`None` for
    no colon."""
    offset = 0
    for index, part in enumerate(XREF.split(line)):
        colon = COLON.search(part) if index % 2 == 0 else None
        if colon is not None:
            end = offset + colon.end()
            return end + len(line[end:]) - len(line[end:].lstrip())
        offset += len(part)
    return None


def split(line: 'str', start: 'int') -> 'list[int]':
    """Where each of napoleon's two passes, ``NumpyDocstring`` and then ``GoogleDocstring``, starts the text of an
    attribute's, a data's or a property's doc, whose first line is ``line`` from ``start``: past the colon
    :func:`partition` finds in what the pass before left, the text before it going to a ``:type:`` field; none
    for no colon or no text after it."""
    found = []  # type: list[int]
    for _ in range(2):
        begin = partition(line[start:])
        if begin is None or not line[start + begin:].strip():
            break
        start += begin
        found.append(start)
    return found


def dashed(lines: 'list[str]', index: 'int', start: 'int', column: 'int') -> 'bool':
    """Whether napoleon writes a :data:`WARNS` entry's text, opening at ``start`` of ``lines[index]``, after the
    entry's name and ``--``, where it opens nothing: not when ``_fix_field_desc`` starts it on its own line, for
    ending ``::``, or as ``_is_list`` takes a list, opening with a :data:`LISTED` or followed by a line that is not
    blank deeper than ``column``."""
    if lines[index].rstrip().endswith('::') or LISTED.match(lines[index], start):
        return False
    below = next((line for line in lines[index + 1:] if line.strip()), '')
    return len(below) - len(below.lstrip()) <= column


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


def prose(text: 'str') -> 'tuple[dict[int, int], dict[int, int], dict[int, int]]':
    """Each line of the module ``text`` holding reST, by the first line of the text it is in: a string spanning
    lines, or a run of ``#:`` doc-comments alone on their lines at one column; by that first line, the least
    indent of the lines after it that are not blank, which Sphinx's ``prepare_docstring`` and
    ``inspect.cleandoc`` give its first line, though a bytes or formatted string is no docstring and gives none;
    and by such a string's last line, the column its closing quotes open at, where its text ends."""
    found, margins, columns = {}, {}, {}  # type: dict[int, int], dict[int, int], dict[int, int]
    ends = {}  # type: dict[int, int]
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        row = token.start[0]
        if token.type == tokenize.STRING and token.end[0] > row:
            found.update(dict.fromkeys(range(row, token.end[0] + 1), row))
            quote = QUOTED.match(token.string)
            if quote is not None:
                ends[token.end[0]] = token.end[1] - len(quote.group()) + len(quote['prefix'])
            if quote is not None and not set(quote['prefix'].lower()) & {'b', 'f'}:
                indents = [len(line) - len(line.lstrip())
                           for line in ast.literal_eval(token.string).expandtabs(TAB_WIDTH).splitlines()[1:]
                           if line.strip()]
                if indents:
                    margins[row] = min(indents)
        elif (token.type == tokenize.COMMENT and token.string.startswith('#:')
              and not token.line[:token.start[1]].strip()):
            found[row] = found[row - 1] if columns.get(row - 1) == token.start[1] else row
            columns[row] = token.start[1]
            rest = (token.string[3:] if token.string.startswith('#: ') else token.string[2:]).expandtabs(TAB_WIDTH)
            indent = len(token.line[:token.start[1]].expandtabs(TAB_WIDTH)) + len(rest) - len(rest.lstrip())
            if found[row] != row and rest.strip():
                margins[found[row]] = min(margins.get(found[row], indent), indent)
    return found, margins, ends


def openers(text: 'str') -> 'tuple[dict[int, str], set[int], set[int]]':
    """The first line of each docstring in the module ``text``, by the line its quotes open on, as Sphinx's
    ``prepare_docstring`` takes it: tabs expanded and leading whitespace dropped; the lines a first line goes on
    to past a backslash after its text; and the lines opening an attribute's or a property's docstring, which
    napoleon reads as an attribute's (:func:`split`). A docstring is the string opening a module, a class or a
    function, as :func:`ast.get_docstring` finds it, or one after an assignment, as Sphinx's
    ``VariableCommentPicker`` takes an attribute's, whatever its prefix; one whose first line goes on past a
    backslash with no text before it is left to the lines after, which hold it. A property is a function
    decorated by one of :data:`PROPERTIES`, by its name or an attribute of that name, by a name the module
    imports it as, or by a class the module derives from one, at any depth, as autodoc's ``PropertyDocumenter``
    takes one.

    Every assignment is read, as in :func:`after`.

    """
    lines, tree = text.split('\n'), ast.parse(text)
    found, joined, attributes = {}, set(), set()  # type: dict[int, str], set[int], set[int]
    kinds = set(PROPERTIES) | {alias.asname for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                               for alias in node.names if alias.name in PROPERTIES and alias.asname}
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    while derived := {node.name for node in classes if node.name not in kinds
                      and any(getattr(base, 'id', getattr(base, 'attr', None)) in kinds for base in node.bases)}:
        kinds |= derived
    for node in ast.walk(tree):
        decorators = getattr(node, 'decorator_list', [])
        prop = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
            getattr(decorator, 'id', getattr(decorator, 'attr', None)) in kinds for decorator in decorators)
        for name in ('body', 'orelse', 'finalbody'):
            body = getattr(node, name, None)
            if not isinstance(body, list) or not body:
                continue
            strings = [stmt for prev, stmt in zip(body, body[1:]) if isinstance(prev, (ast.Assign, ast.AnnAssign))]
            if name == 'body' and isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                strings.append(body[0])
            for stmt in strings:
                if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                        and isinstance(stmt.value.value, str)):
                    continue
                value, line = stmt.value, lines[stmt.value.lineno - 1]
                # NOTE: ast counts columns in UTF-8 bytes.
                quote = QUOTED.match(line, len(line.encode('utf-8')[:value.col_offset].decode('utf-8')))
                head = '' if quote is None or 'r' in quote['prefix'].lower() else line[quote.end():]
                row = value.lineno
                if stmt is not body[0] or prop:
                    attributes.add(row)
                if (value.end_lineno == row or (len(head) - len(head.rstrip('\\'))) % 2 == 0
                        or head.rstrip('\\').strip()):
                    found[row] = (value.value.expandtabs(TAB_WIDTH).splitlines() or [''])[0].lstrip()
                while row < value.end_lineno and (len(head) - len(head.rstrip('\\'))) % 2 and head.rstrip('\\').strip():
                    row += 1
                    joined.add(row)
                    head = lines[row - 1]
    return found, joined, attributes


def directives(path: 'pathlib.Path') -> 'list[tuple[str, str]]':
    """Each version directive in ``path``, as where it is and the version it names.

    A literal block's body, after a paragraph ending in ``::`` or a :data:`CODE` directive, runs to the last line
    indented past where that line's reST starts (:func:`opening`), or for a field, an option or an entry of a
    docstring's section napoleon writes as fields (:data:`FIELDS`), whose text follows its colon
    (:func:`partition`), past its :func:`body`, and is skipped; napoleon may indent all of an entry's lines into it,
    and reads a ``Returns`` section's first line past its colon too, indenting the rest of the section into its
    block when that opens at the text's edge, and alike from an entry's text, or a ``Returns`` section's after its
    type, starting on a line of its own. After a paragraph, blank lines and a line at that edge led by a
    :data:`QUOTE` open a quoted literal block, skipped to the last line at the edge led by the same quote. Also
    skipped are a comment's indented block, blank lines included, unless the comment is empty and a blank line
    follows; a doctest block, to a blank line or one short of its ``>>>``; a line block's line's text, to a blank
    line or one not past its ``|``; the title and underline after an overline at a page's or a doc's margin,
    though one shorter than four characters is an overline only for a title it fits, and otherwise text, as anywhere
    else; a simple table docutils refuses (:func:`table`); and a page's docinfo (:func:`docinfo`). A directive line
    continuing a paragraph, at its edge with no blank line or :data:`BREAK` between, is not read, nor one under
    explicit markup's text, as its argument, content or comment, nor one opening the text of an entry of
    :data:`WARNS` that napoleon writes after the entry's name (:func:`dashed`), nor one past the first line of the
    text of an entry of :data:`JOINED`, nor one opened by whitespace other than a space at the margin Sphinx cuts,
    a page's start, the edge the line before sets, blank lines between, or a paragraph's edge; a marker with no
    text after it, and a table's row, opens none, nor does an enumerator opening no item (:func:`enumerated`),
    except one opening an entry's text, which is passed over unchecked, as the module's docstring says. A
    paragraph's only line ending in ``::``, with a deeper line right below it, is a definition list's term and opens
    no literal block. An underline ends a paragraph on its second line only, and not when shorter than four
    characters and than the line above's :func:`columns`. In a ``.py`` file both lines are in one string or one run
    of ``#:`` lines (:func:`prose`), whose first line's edge Sphinx takes from the lines after. Only those hold reST
    there, so a code line or a plain comment opens no literal block. A string's text ends where its closing quotes
    open (:func:`prose`), so a line of them alone is blank. A docstring's or an attribute's first line is
    read as Sphinx takes it (:func:`openers`), a docstring's at the margin of the lines after it rather than at its
    quotes, with any line it goes on to past a backslash, a ``#:`` doc-comment without its marker, and one after
    an assignment (:func:`after`) apart from the code before it; an attribute's, a
    data's or a property's first line that is not blank is read past each colon napoleon splits it at, too
    (:func:`split`), and when what is left ends in ``::``, napoleon's ``_fix_field_desc`` indents the rest of the
    doc under it, literal to the doc's end after a blank line and a definition list's definition otherwise, or
    explicit markup's block to the doc's end unless its directive runs it (:data:`EMPTY`, :data:`ARGUED`), unless
    the rest opens deeper than it goes on; a line block's text, a doctest or an argument there goes on into the
    rest up to a blank line. A line is numbered as in its source, and split where
    :meth:`str.splitlines` splits it; tabs expand to stops every :data:`TAB_WIDTH` columns, on a page from the
    split's start, in a docstring from the line's and in a doc-comment before an assignment from its text's.

    """
    where = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    text = path.read_text(encoding='utf-8')
    module = path.suffix == '.py'
    inline = after(text) if module else {}
    units, margins, ends = prose(text) if module else ({}, {}, {})
    heads, joined, attributes = openers(text) if module else ({}, set(), set())
    extra = {number: doc for number, (_, doc) in inline.items()} | heads
    cuts = {}  # type: dict[int, list[int]]  # where napoleon splits an attribute's first line in extra (split())
    rows = []  # type: list[tuple[int, str]]
    remarks = set()  # type: set[int]  # the lines of ``#:`` doc-comments
    for number, line in enumerate(text.split('\n'), start=1):
        if number in inline:
            line = line[:inline[number][0]]
        if number in ends:  # a string's last line, which its closing quotes end
            line = line[:ends[number]]
        comment = COMMENT.match(line) if module else None
        if not module:
            parts = [part.expandtabs(TAB_WIDTH) for part in line.splitlines()]
        elif comment is None:
            parts = line.expandtabs(TAB_WIDTH).splitlines()
        else:
            remarks.add(number)
            parts = (comment['indent'].expandtabs(TAB_WIDTH) + line[comment.end():].expandtabs(TAB_WIDTH)).splitlines()
        rows.extend((number, part) for part in parts or [''])
    moved = set()  # type: set[int]  # a docstring's first line, set at the margin of the lines after it
    for index, (number, _) in enumerate(rows):
        if (number in heads and units.get(number) == number and number in margins
                and (not index or rows[index - 1][0] != number)):
            rows[index] = (number, ' ' * margins[number] + heads[number])
            moved.add(number)
    lines = [line for _, line in rows]
    info = range(0) if module else docinfo(lines)  # a page's docinfo, which Sphinx does not render
    # NOTE: the line after each in its text, blank past the text's end, where docutils' state machine ends.
    nexts = [lines[index + 1] if index + 1 < len(rows) and units.get(rows[index + 1][0]) == units.get(number)
             else '' for index, (number, _) in enumerate(rows)]
    last = {units[number]: index for index, (number, _) in enumerate(rows) if number in units}  # each text's end
    # NOTE: napoleon reads an attribute's, a data's or a property's doc, a doc-comment's too, from its first line
    # that is not blank; an empty docstring's opening line leaves that to the lines after.
    pending = ({number for number in attributes if not heads.get(number)}
               | {units[number] for number in remarks if units.get(number) in remarks})
    found = []  # type: list[tuple[str, str]]
    literal = None  # type: int | None  # the indent a literal block's body is past, while one is open
    quotable = gap = False  # whether a quoted literal block may open there, and whether a blank line came first
    quote = None  # type: str | None  # an open quoted literal block's quote
    para = None  # type: tuple[int, int] | None  # the edge and the text of a paragraph the line may continue
    section = None  # type: tuple[int, int, str] | None  # the text, entry indent and name of a napoleon section
    returns = None  # type: int | None  # the row of a Returns section's first line
    doctest = None  # type: int | None  # the column of an open doctest block
    hold = cells = 0  # the row past a refused table or a page's title, and the row past a table's own rows
    glue = None  # type: tuple[int, int] | None  # the text and entry indent of a WARNS entry with no text yet
    # the text and indent of an entry or a Returns section's type napoleon fixes, with no text after its colon
    alone = None  # type: tuple[int, int] | None
    raised = False  # whether the text of a JOINED entry has opened
    title = None  # type: tuple[int, int] | None  # the row and columns of a paragraph's first line
    prior = None  # type: tuple[int, int] | None  # the edge a line sets for the next in its text, blank lines between
    verse = None  # type: tuple[int, int] | None  # the column and the text of a line block's line, going on past it
    for index, (number, line) in enumerate(rows):
        if number in extra and (not index or rows[index - 1][0] != number):
            doc = extra[number]
            if number in attributes or number in inline and number not in heads:
                cuts[number] = split(doc, len(doc) - len(doc.lstrip()))
            below = nexts[index][margins[number]:] if number in moved else None  # the next line, at doc's edge
            for begin in (opening(doc, below)[0], *cuts.get(number, ())):
                match = DIRECTIVE.match(doc, begin)
                if match is not None:
                    found.append((f'{where}:{number}: {match["name"]}', match['version']))
        if number in joined or index in info:  # a docstring's first line, going on past a backslash, or docinfo
            continue
        indent = len(line) - len(line.lstrip())
        unit = units.get(number) if module else 0
        cut = (margins.get(unit) if module else 0) if unit != number else None
        # NOTE: docutils indents by spaces only: other whitespace at the margin Sphinx cuts, a page's start or the
        # edge the line before sets opens a paragraph, and at a paragraph's edge goes on with it.
        edges = (cut, prior[0] if cut is not None and prior is not None and prior[1] == unit else None)
        bare = next((at for at in edges if at is not None and at < indent and line[at] != ' ' and line[at].isspace()
                     and (section is None or section[0] != unit or indent < section[1])), None)
        held = para[0] if para is not None and para[1] == unit else indent  # the edge of a paragraph going on
        indent = held if bare is None and held < indent and line[held] != ' ' and line[held].isspace() else indent
        indent = indent if bare is None else bare
        if literal is not None:
            if quote is not None:
                skip = bool(line.strip()) and indent == literal and line[indent] == quote
            elif not line.strip():
                skip = gap = True
            elif indent > literal:
                skip, quotable = True, False
            else:
                skip = quotable and gap and indent == literal and QUOTE.match(line, indent) is not None
                quote = line[indent] if skip else None
            if skip:
                para = None
                continue
            literal = quote = None
        if doctest is not None and (not line.strip() or indent < doctest):
            doctest = None
        if verse is not None and (not line.strip() or verse[1] != unit or indent <= verse[0]):
            verse = None
        if not line.strip() or index < hold or doctest is not None or verse is not None:
            para = None
            continue
        if glue is not None:  # napoleon drops the blank lines before an entry's text, then writes it after its name
            glued = glue[0] == unit and indent > glue[1] and dashed(lines, index, indent, indent)
            para = (indent, unit) if glued else para
            glue = None
        continuing = para is not None and para == (indent, unit)
        start, field = (indent, None) if continuing or bare is not None else opening(line, nexts[index])
        splits = []  # type: list[int]
        top = None  # type: str | None  # an attribute's, a data's or a property's doc's first line, once split
        if unit in pending and (unit != number or number in remarks):
            pending.discard(unit)
            splits = split(line, indent)
            top = line[splits[-1] if splits else indent:]
        elif unit == number and number in attributes and heads.get(number):
            top = heads[number][(cuts.get(number) or [0])[-1]:]
        if section is not None and (section[0] != unit or indent < section[1]):
            section = None
        if section is not None and section[2] in JOINED and indent > section[1]:
            if raised:  # a line napoleon joins to the text above it
                para = None
                continue
            raised = True
        entry = section is not None and indent == section[1] and start == indent and field is None
        if entry:  # napoleon writes it as a field, its text after the colon
            begin = partition(line)
            start, field = len(line) if begin is None else begin, indent
            raised = bool(line[start:].strip())
        # NOTE: napoleon's _fix_field_desc treats the text's first line alike when it starts on a line of its own.
        own = alone[1] if alone is not None and alone[0] == unit and indent >= alone[1] else None
        past = (start if entry and section is not None and section[2] not in UNFIXED
                else partition(line) if index == returns else None)  # where the text after the colon starts
        alone = (unit, indent) if past is not None and not line[past:].strip() else None
        glued = (entry and section is not None and section[2] in WARNS
                 and (not line[start:].strip() or dashed(lines, index, start, body(lines, index, indent))))
        while entry and (item := ITEM.match(line, start)) is not None:  # a list opening the field's body
            start = item.end()
        header = HEADER.match(line, indent) if module and unit is not None else None
        if header is not None and header['name'].lower() in FIELDS + RETURNS:
            after_row = next((n for n in range(index + 1, len(rows)) if lines[n].strip()), index)
            below = len(lines[after_row]) - len(lines[after_row].lstrip()) if after_row > index else indent
            if below > indent and header['name'].lower() in FIELDS:
                section = (unit, below, header['name'].lower())
            elif below > indent:
                returns = after_row
        if continuing:
            # NOTE: docutils' Text state takes an underline on a paragraph's second line only, and as text when
            # shorter than four characters and than the line above's columns.
            width = len(line[indent:].rstrip())
            para = (None if UNDERLINE.match(line, indent) and title is not None and title[0] == index - 1
                    and (width >= 4 or width >= title[1]) else para)
            prior = (indent, unit)
        elif glued:  # napoleon writes the text after the entry's name and ``--``, so it opens no markup
            para = (body(lines, index, indent), unit) if line[start:].strip() else None
            glue = None if line[start:].strip() else (unit, indent)
            title = (index, columns(line[start:].rstrip()))
        else:
            for begin in () if number in moved else (start, partition(line) if index == returns else None, *splits):
                match = None if begin is None else DIRECTIVE.match(line, begin)
                if match is not None:
                    found.append((f'{where}:{number}: {match["name"]}', match['version']))
            text = splits[-1] if splits else start  # where the doc's first line goes on once napoleon splits it
            edge = start if field is None else body(lines, index, field)
            prior = None if unit == number else (edge, unit)  # a docstring's first line sets none
            para = (None if unit is None or unit == number and number not in moved or not line[text:].strip()
                    or BREAK.match(line, text) or alone is not None else (edge, unit))  # nor a Returns' type
            title = (index, columns(line[text:].rstrip()))
            other = unit != number or number in moved  # not a first line, or one set at its margin
            # NOTE: a doc-comment's first line at the lines' margin is markup's line too, but not once napoleon
            # splits it at a colon, as a target's or a URL's, into a type and the text after.
            if unit is not None and (other or number in remarks and not splits and margins.get(unit) == start) and (
                    markup := EXPLICIT.match(line, start)) is not None:
                # NOTE: explicit markup's text goes on on the lines indented past it, as its argument, its content
                # or a comment; a comment, not a target, holds them, blank lines between too.
                end = (CONSTRUCT.match(line, start) or markup).end()
                para = (body(lines, index, start), unit) if line[end:].strip() else None
                if end == markup.end() and not line.startswith('_', end) and (
                        line[end:].strip() or ''.join(lines[index + 1:index + 2]).strip()):
                    literal, quotable, gap = (start if field is None else body(lines, index, field)), False, False
            elif unit is not None and unit == number and unit in margins:
                # NOTE: Sphinx takes a first line's edge from the lines after, which may go on with its paragraph.
                doc = ((line[splits[-1]:] if splits else line.lstrip()) if number in remarks
                       else heads.get(number, '')[(cuts.get(number) or [0])[-1]:])
                if doc and opening(doc) == (0, None) and not BREAK.match(doc):
                    para, title = (margins[unit], unit), (index, columns(doc.rstrip()))
            if unit is not None and DOCTEST.match(line, start):
                doctest = start
            if unit is not None and field is None and line[start:start + 2] in ('|', '| '):
                verse = (start, unit)  # docutils' line_block_line takes the lines indented past it, to a blank one
            if unit is not None and index >= cells and TOP.match(line, start):  # not a table's own border
                limit = last[unit] if module else len(rows) - 1
                end, refused = table(lines, index, start, limit)
                hold, cells = (end + 1, 0) if refused else (0, end + 1)
            if index < cells:  # a table's row, not a paragraph
                para = None
            elif (unit is not None and (other or number in remarks) and field is None and UNDERLINE.match(line, start)
                  and not MARKUP.match(line, start) and line[start:].rstrip() != '__'
                  and ''.join(lines[index + 1:index + 2]).strip()):
                mark, under = line[start:].rstrip(), ''.join(lines[index + 2:index + 3])
                # NOTE: at a page's or a doc's margin, its first line's too, docutils reads an overline holding its
                # title and underline, but under four characters only for a title it fits; else so short a line is text.
                margin = margins.get(unit) if module else 0
                if start == margin and (len(mark) > 3 or under[start:].rstrip() == mark
                                        and columns(lines[index + 1][start:].rstrip()) <= len(mark)):
                    hold = index + 3
                elif len(mark) < 4:
                    para = (start, unit)
        code = not (continuing or glued) and CODE.match(line, start)
        if unit is not None and (code or line[start:].rstrip().endswith('::')
                                 and (continuing or glued or not MARKUP.match(line, start))):
            literal = start if field is None else body(lines, index, field)
            first = next((len(row) - len(row.lstrip()) for row in lines[index + 1:] if row.strip()), indent)
            if entry and section is not None:
                # NOTE: napoleon indents an entry's block into its literal block when the block's first line is
                # at the body's edge, but in the sections of UNFIXED.
                literal = indent if first == literal and section[2] not in UNFIXED else literal
            elif index == returns and start == indent == first and line.rstrip().endswith('::'):
                literal = indent - 1  # napoleon fixes a Returns section's text alike: the rest of the section
            elif own is not None and first <= indent:
                literal = min(own, indent - 1)  # and the text's first line, when it starts on a line of its own
            quotable, gap = not code, False
            below = ''.join(lines[index + 1:index + 2])
            if not (code or continuing) and (unit != number or number in moved or number in remarks) and (
                    below.strip() and len(below) - len(below.lstrip(' ')) > literal):
                literal = para = None  # a paragraph's only line, above a deeper one, is a definition list's term
        # NOTE: a line block's, a doctest's, an argument's or a content directive's own ``::`` opens no literal block.
        empty = None if top is None else EMPTY.match(top)
        shown = top is not None and (top.startswith(('| ', '>>> ')) or empty is not None or ARGUED.match(top))
        if top is not None and top.rstrip().endswith('::') and not LISTED.match(top):
            rest = [len(row) - len(row.lstrip()) for row in lines[index + 1:last[unit] + 1] if row.strip()]
            if rest and rest[0] == min(rest) and not shown:
                # NOTE: napoleon's _fix_field_desc indents the rest of the doc under it, as a literal block after
                # a blank line, or else as a definition list's definition, but as explicit markup's block.
                literal = para = None
                hold = hold if lines[index + 1].strip() and not EXPLICIT.match(top) else last[unit] + 1
            elif rest and rest[0] == min(rest) and (empty is None or empty['optional']):
                # NOTE: a line block's text, a doctest or an argument goes on over the rest up to a blank line.
                hold = max(hold, next((row for row in range(index + 1, last[unit] + 1) if not lines[row].strip()),
                                      last[unit] + 1))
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
        """A parse missing the pages or their post-releases refuses valid directives, and one keeping a dated
        pre-release accepts a version pip skips."""
        # The source distribution ships the pages, so this runs there too (#427).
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

    def releases_of(self, init: 'str') -> 'set[str]':
        """:func:`releases` over a tree whose changelog holds a page for 1.0.0 and whose package's
        :file:`__init__.py` holds ``init``."""
        with tempfile.TemporaryDirectory() as scratch:
            changelog, package = pathlib.Path(scratch) / 'changelog', pathlib.Path(scratch) / 'dictdumper'
            changelog.mkdir()
            package.mkdir()
            (changelog / '1.0.0.rst').write_text('1.0.0 -- 2020-01-01\n===================\n\n'
                                                 '* **Added** -- A dumper.\n', encoding='utf-8')
            (package / '__init__.py').write_text(f"__all__ = ['JSON']\n{init}", encoding='utf-8')
            with mock.patch.dict(globals(), CHANGELOG=changelog, PACKAGE=package):
                return releases()

    def test_the_release_in_progress_and_the_next_ones_count_before_their_pages(self) -> 'None':
        """The base version of a pre-release ``__version__`` counts before the changelog has its page, and so do
        the patch, minor and major release after it, but not the pre-release; without the assignment, none of them
        do. A page for the base version, which the tree may hold, would hide a parse missing ``__version__``."""
        self.assertEqual(self.releases_of("__version__ = '1.1.0a1'\n"), {'1.0.0', '1.1.0', '1.1.1', '1.2.0', '2.0.0'})
        self.assertEqual(self.releases_of(''), {'1.0.0'})

    def test_a_directive_may_name_the_next_release_but_not_one_past_it(self) -> 'None':
        """For ``__version__ = '1.0.0'``, a directive naming the patch, minor or major release after it passes, and
        one naming a release two out of any of them is refused."""
        known = self.releases_of("__version__ = '1.0.0'\n")
        self.assertEqual(known, {'1.0.0', '1.0.1', '1.1.0', '2.0.0'})
        with tempfile.TemporaryDirectory() as scratch:
            path = pathlib.Path(scratch) / 'module.py'
            path.write_text('"""Doc.\n'
                            '\n'
                            '.. versionadded:: 1.0.1\n'
                            '.. versionadded:: 1.1.0\n'
                            '.. versionadded:: 2.0.0\n'
                            '.. versionadded:: 1.0.2\n'
                            '.. versionadded:: 1.2.0\n'
                            '.. versionadded:: 3.0.0\n'
                            '\n'
                            '"""\n', encoding='utf-8')
            self.assertEqual(unreleased([path], known), [
                'module.py:6: versionadded names 1.0.2, which is no final or post release',
                'module.py:7: versionadded names 1.2.0, which is no final or post release',
                'module.py:8: versionadded names 3.0.0, which is no final or post release',
            ])

    def test_a_pre_or_dev_release_version_counts_as_its_base_version(self) -> 'None':
        """A development or pre-release ``__version__`` gives the releases its base version does, itself not among
        them."""
        final = self.releases_of("__version__ = '1.1.0'\n")
        self.assertEqual(final, {'1.0.0', '1.1.0', '1.1.1', '1.2.0', '2.0.0'})
        for version in ('1.1.0.dev0', '1.1.0rc1'):
            with self.subTest(version=version):
                self.assertEqual(self.releases_of(f"__version__ = '{version}'\n"), final)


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

    def test_a_quoted_literal_block_is_not_read(self) -> 'None':
        """After a paragraph ending in ``::`` and blank lines, docutils reads the lines at its edge led by one quote
        as a literal block, to a blank line, an indented line or one led otherwise, in a list item, a field, a
        docstring or a doc-comment too; not after a code block."""
        self.assertEqual(self.read(
            'page.rst',
            'Example::', '', '.. versionadded:: 1.0.0rc1', '.. versionchanged:: 1.0.0rc2', '',   # 1
            'Example::', '', '', '> quoted', '.. versionadded:: 9.9.9', '',                      # 6
            'Example::', '', '> quoted', '   .. versionchanged:: 9.9.8', '',                      # 12
            'Example::', '', '> quoted', '', '.. deprecated:: 9.9.7', '',                         # 17
            '* Example::', '', '  .. versionadded:: 1.0.0rc3', '',                                # 23
            ':Example: Text::', '', '   .. versionadded:: 1.0.0rc4', '',                          # 27
            '.. note::', '', '   Example::', '', '.. versionremoved:: 9.9.6', '',                   # 31
            '.. code-block:: rst', '', '.. versionadded:: 9.9.5', '',                             # 37
            ':Field: Text::', '', '        > quoted', '        .. versionadded:: 9.9.4',              # 41
        ), [('page.rst:10: versionadded', '9.9.9'), ('page.rst:15: versionchanged', '9.9.8'),
            ('page.rst:21: deprecated', '9.9.7'), ('page.rst:35: versionremoved', '9.9.6'),
            ('page.rst:39: versionadded', '9.9.5'), ('page.rst:44: versionadded', '9.9.4')])
        self.assertEqual(self.read('module.py', 'class A:', '    """Example::', '', '    .. versionadded:: 1.0.0rc5',
                                   '    """', '', '    #: Example::', '    #:', '    #: .. versionadded:: 1.0.0rc6',
                                   '    x = 1'), [])

    def test_a_directive_continuing_a_paragraph_is_not_read(self) -> 'None':
        """With no blank line before it, docutils reads a directive line at a paragraph's edge as its text, after a
        list item's or a field's too, but not after a title, a list, a field, markup, an option, a line block, a
        definition, an anonymous target or a grid table. In a module both lines are in one docstring or run of
        ``#:`` lines, so one after code is read, and so is one after a docstring's first line, whose edge Sphinx
        takes from the lines after."""
        self.assertEqual(self.read(
            'page.rst',
            'Some text.', '.. versionadded:: 1.0.0rc1', '',                    # 1
            '* Item.', '  .. versionchanged:: 1.0.0rc2', '',                   # 4
            ':Field: Text.', '   More.', '   .. deprecated:: 1.0.0rc3', '',    # 7
            'Example::', '.. versionremoved:: 1.0.0rc4', '',                   # 11
            'Title', '=====', '.. versionadded:: 9.9.9', '',                   # 14
            '* Item.', '.. versionchanged:: 9.9.8', '',                        # 18
            ':Field: Text.', '.. deprecated:: 9.9.7', '',                      # 21
            '.. note:: Text.', '.. versionremoved:: 9.9.6', '',                # 24
            '-v  Verbose.', '.. versionadded:: 9.9.5', '',                     # 27
            '| Line.', '.. versionadded:: 9.9.4', '',                          # 30
            'Term', '   Definition.', '.. versionadded:: 9.9.3', '',           # 33
            '__ https://example.com', '.. versionadded:: 9.8.9', '',           # 37
            '+---+', '| a |', '+---+', '.. versionadded:: 9.8.8',             # 40
        ), [('page.rst:16: versionadded', '9.9.9'), ('page.rst:19: versionchanged', '9.9.8'),
            ('page.rst:22: deprecated', '9.9.7'), ('page.rst:25: versionremoved', '9.9.6'),
            ('page.rst:28: versionadded', '9.9.5'), ('page.rst:31: versionadded', '9.9.4'),
            ('page.rst:35: versionadded', '9.9.3'), ('page.rst:38: versionadded', '9.8.9'),
            ('page.rst:43: versionadded', '9.8.8')])
        self.assertEqual(self.read(
            'module.py',
            'class A:', '    """Doc.', '', '    Some text.', '    .. versionadded:: 1.0.0rc5', '    """', '',  # 1
            '    #: Some text.', '    #: More.', '    #: .. versionchanged:: 1.0.0rc6', '    x = 1',          # 8
            '    #: .. versionchanged:: 9.9.2', '    y = 2', '',                                             # 12
            '    def f(self):', '        """Summary.', '        .. versionadded:: 9.9.1', '',                # 15
            '      Odd.', '        """',                                                                     # 19
        ), [('module.py:12: versionchanged', '9.9.2'), ('module.py:17: versionadded', '9.9.1')])

    def test_a_code_line_or_a_plain_comment_opens_no_literal_block(self) -> 'None':
        """Only a module's strings and ``#:`` doc-comments hold reST, so a plain comment ending in ``::``, after code
        or alone, hides no docstring below it."""
        self.assertEqual(self.read(
            'module.py',
            'class A:  # Example::', '    """Doc.', '', '    .. versionadded:: 1.0.0rc1', '    """', '',    # 1
            'class B:', '# Example::', '    """Doc.', '', '    .. versionadded:: 1.0.0rc2', '    """',      # 7
        ), [('module.py:4: versionadded', '1.0.0rc1'), ('module.py:11: versionadded', '1.0.0rc2')])

    def test_a_line_is_numbered_and_split_as_its_source_is(self) -> 'None':
        """A form feed or a line separator splits no source line, so a doc-comment after an assignment truncates
        its own line, line separator and all, and one in a docstring splits a line as Sphinx does, numbered as its
        source line."""
        self.assertEqual(self.read('module.py', '\f', '#: .. versionadded:: 1.0.0rc1',
                                   'X = 1  #: Text.\u2028.. versionadded:: 9.9.9', '',
                                   '"""Doc.', '', 'Text.\u2028\u2028.. versionchanged:: 1.0.0rc2', '"""'),
                         [('module.py:2: versionadded', '1.0.0rc1'), ('module.py:7: versionchanged', '1.0.0rc2')])

    def test_a_line_block_a_doctest_or_an_option_holds_its_text(self) -> 'None':
        """A line block's or a doctest block's ``::`` opens no literal block, and an option list item, as a field,
        runs a directive on its line and holds a literal block past the least indent of its lines after."""
        self.assertEqual(self.read(
            'page.rst',
            '| Example::', '', '   .. versionadded:: 1.0.0rc1', '',                          # 1
            '>>> print(1)  # e.g.::', '', '   .. versionchanged:: 1.0.0rc2', '',               # 5
            '-v  Verbose::', '', '        code', '', '    .. deprecated:: 1.0.0rc3', '',       # 9
            '-v  .. versionremoved:: 1.0.0rc4',                                                  # 15
        ), [('page.rst:3: versionadded', '1.0.0rc1'), ('page.rst:7: versionchanged', '1.0.0rc2'),
            ('page.rst:13: deprecated', '1.0.0rc3'), ('page.rst:15: versionremoved', '1.0.0rc4')])

    def test_a_doc_comment_is_read_as_sphinx_marks_it(self) -> 'None':
        """Sphinx reads ``#:`` with no space after it, before an assignment or after one, and one after an
        assignment past a tab, a form feed and characters UTF-8 spells in more than one byte; docutils runs a
        directive in a list item nested on its line."""
        self.assertEqual(self.read('module.py', 'X = 1\t#: .. versionadded:: 1.0.0rc1',
                                   "Y = '中中'  #: .. versionadded:: 1.0.0rc2",
                                   '#:.. versionchanged:: 1.0.0rc3', 'Z = 1', 'W = 1  #:.. versionadded:: 1.0.0rc4',
                                   'V = 1\f#: .. versionadded:: 1.0.0rc6'),
                         [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:2: versionadded', '1.0.0rc2'),
                          ('module.py:3: versionchanged', '1.0.0rc3'), ('module.py:5: versionadded', '1.0.0rc4'),
                          ('module.py:6: versionadded', '1.0.0rc6')])
        self.assertEqual(self.read('page.rst', '* - .. versionadded:: 1.0.0rc5'),
                         [('page.rst:1: versionadded', '1.0.0rc5')])

    def test_a_marker_alone_on_its_line_opens_no_paragraph(self) -> 'None':
        """A field, an option or a list item whose body starts on the next line runs a directive there, in a
        docstring or a doc-comment too."""
        self.assertEqual(self.read(
            'page.rst',
            'Text.', '', ':Field:', '   .. versionadded:: 1.0.0rc1', '',     # 1
            '-v', '    .. versionchanged:: 1.0.0rc2', '',                   # 6
            '*', ' .. deprecated:: 1.0.0rc3',                               # 9
        ), [('page.rst:4: versionadded', '1.0.0rc1'), ('page.rst:7: versionchanged', '1.0.0rc2'),
            ('page.rst:10: deprecated', '1.0.0rc3')])
        self.assertEqual(self.read(
            'module.py',
            'def f(x):', '    """Summary.', '', '    :param x:', '        .. versionadded:: 1.0.0rc4',  # 1
            '    """', '', '#: Summary.', '#:', '#: :returns:', '#:    .. versionchanged:: 1.0.0rc5', 'y = 1',  # 6
        ), [('module.py:5: versionadded', '1.0.0rc4'), ('module.py:11: versionchanged', '1.0.0rc5')])

    def test_a_marker_alone_above_the_next_item_opens_no_paragraph(self) -> 'None':
        """A bullet or an enumerator ending its line opens an empty list item, so the next item's marker right below
        it opens one too and a directive after that marker runs, in a docstring or a doc-comment too: a docstring's
        closing quotes, of either kind, and the assignment below a doc-comment are past the text's end."""
        self.assertEqual(self.read(
            'page.rst',
            '-', '- .. versionadded:: 1.0.0rc1', '',            # 1
            '1.', '2. .. versionchanged:: 1.0.0rc2', '',        # 4
            '(a)', '(b) .. deprecated:: 1.0.0rc3',              # 7
        ), [('page.rst:2: versionadded', '1.0.0rc1'), ('page.rst:5: versionchanged', '1.0.0rc2'),
            ('page.rst:8: deprecated', '1.0.0rc3')])
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    #.', '    #. .. versionremoved:: 1.0.0rc4', '    """', '',  # 1
            '#: -', '#: - .. versionadded:: 1.0.0rc5', 'y = 1',                                            # 8
            '', 'def g():', "    '''Summary.", '', '    1.', '    2. .. versionchanged:: 1.0.0rc6', "    '''",  # 11
            '', '#: 1.', '#: 2. .. deprecated:: 1.0.0rc7', 'z = 1',  # 18
        ), [('module.py:5: versionremoved', '1.0.0rc4'), ('module.py:9: versionadded', '1.0.0rc5'),
            ('module.py:16: versionchanged', '1.0.0rc6'), ('module.py:20: deprecated', '1.0.0rc7')])

    def test_a_field_or_an_option_with_no_body_holds_no_literal_block(self) -> 'None':
        """A field's or an option's text ending in ``::`` with no line after indented past its marker holds no
        quoted literal block, so a line at the marker's indent is read, in a note, a docstring or a doc-comment
        too."""
        self.assertEqual(self.read(
            'page.rst',
            ':Field: Text::', '', '.. versionadded:: 1.0.0rc1', '',                         # 1
            '-v  Text::', '', '.. versionchanged:: 1.0.0rc2', '',                           # 5
            '.. note::', '', '   :Field: Text::', '', '   .. deprecated:: 1.0.0rc3',          # 9
        ), [('page.rst:3: versionadded', '1.0.0rc1'), ('page.rst:7: versionchanged', '1.0.0rc2'),
            ('page.rst:13: deprecated', '1.0.0rc3')])
        self.assertEqual(self.read(
            'module.py',
            'def f(x):', '    """Summary.', '', '    :param x: Text::', '', '    .. versionadded:: 1.0.0rc4',  # 1
            '    """', '', '#: Summary.', '#:', '#: :returns: Text::', '#:', '#: .. versionchanged:: 1.0.0rc5',  # 7
            'y = 1',
        ), [('module.py:6: versionadded', '1.0.0rc4'), ('module.py:13: versionchanged', '1.0.0rc5')])

    def test_dots_and_a_space_other_than_a_space_open_no_markup(self) -> 'None':
        """docutils opens explicit markup with ``..`` and spaces, so one followed by a no-break space is a
        paragraph's text: no directive, and a literal block after it when it ends in ``::``."""
        self.assertEqual(self.read(
            'page.rst',
            '..\u00a0versionadded:: 1.0.0rc1', '',                         # 1
            '..\u00a0note::', '', '   .. versionchanged:: 1.0.0rc2', '',   # 3
            '..\u00a0code-block:: rst', '   .. deprecated:: 9.9.9',        # 7
        ), [('page.rst:8: deprecated', '9.9.9')])

    def test_a_directive_opening_a_docstring_is_read(self) -> 'None':
        """Sphinx's ``prepare_docstring`` drops the whitespace opening a docstring, after its tabs expand, so a
        directive right after the quotes runs, whatever the string's prefix; another string's opening line is
        not a docstring's."""
        self.assertEqual(self.read(
            'module.py',
            '""".. versionadded:: 1.0.0rc1', '', 'Text.', '"""', '',      # 1
            'class A:', "    r'''.. versionchanged:: 1.0.0rc2'''", '',      # 6
            '    async def f(self):', '        U"\\t.. deprecated:: 1.0.0rc3"', '',     # 9
            '    def g(self):', "        R'.. versionremoved:: 1.0.0rc4'", '',      # 12
            'def h():', "    u'.. versionadded:: 1.0.0rc5'", '',               # 15
            'def k():', '    print()', '    """.. versionadded:: 9.9.9"""', '',  # 18
            'k(""".. versionadded:: 9.9.8""")',                               # 22
        ), [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:7: versionchanged', '1.0.0rc2'),
            ('module.py:10: deprecated', '1.0.0rc3'), ('module.py:13: versionremoved', '1.0.0rc4'),
            ('module.py:16: versionadded', '1.0.0rc5')])

    def test_a_google_entry_holds_its_literal_block_as_napoleon_writes_it(self) -> 'None':
        """napoleon writes an entry of a section it reads as fields as a field, whose body holds a literal block
        past the body's least indent, unless its first line is at that edge and the section's entries go through
        ``_fix_field_desc``; a ``Raises`` entry is one line, its lines joined, so only its text's first line runs a
        directive, and a ``Returns`` section's text is no entry."""
        self.assertEqual(self.read(
            'module.py',
            'def f(x, y):', '    """Summary.', '', '    Args:',                                          # 1
            '        x: Example::', '', '                code', '', '            .. versionadded:: 1.0.0rc1',  # 5
            '        y: Example::', '', '            code', '', '            .. versionadded:: 9.9.9', '',    # 10
            '    Raises:', '        ValueError: Example::', '', '            code', '',                     # 16
            '            .. versionchanged:: 1.0.0rc2', '',                                                 # 21
            '    Returns:', '        Example::', '', '                code', '',                            # 23
            '            .. versionadded:: 9.9.8', '    """',                                               # 28
        ), [('module.py:9: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Raises:', '        ValueError:',                  # 1
            '            .. versionchanged:: 1.0.0rc3', '        TypeError: Text.', '',             # 6
            '            .. versionchanged:: 9.9.5', '    """',                                 # 9
        ), [('module.py:6: versionchanged', '1.0.0rc3')])

    def test_each_enumerator_bullet_and_field_name_docutils_takes_is_read(self) -> 'None':
        """docutils takes an enumerator in parentheses, before one or before a period, of digits or ``#``, or a letter
        or a roman numeral in either case, each bullet, and spaces after either; a field's name may hold an escaped
        character or a colon, not a space at either end, and spaces may follow it."""
        self.assertEqual(self.read(
            'page.rst',
            '(a) .. versionadded:: 1.0.0rc1', '', 'a) .. versionadded:: 1.0.0rc1', '',                 # 1
            'b. .. versionadded:: 1.0.0rc1', '', 'B. .. versionadded:: 1.0.0rc1', '',                  # 5
            'iv. .. versionadded:: 1.0.0rc1', '', 'IV. .. versionadded:: 1.0.0rc1', '',                # 9
            '12. .. versionadded:: 1.0.0rc1', '', '(1)  .. versionadded:: 1.0.0rc1', '',               # 13
            '(12) .. versionadded:: 1.0.0rc1', '', '(iv) .. versionadded:: 1.0.0rc1', '',              # 17
            '(IV) .. versionadded:: 1.0.0rc1', '', '(A) .. versionadded:: 1.0.0rc1', '',               # 21
            '(#) .. versionadded:: 1.0.0rc1', '', '#) .. versionadded:: 1.0.0rc1', '',                 # 25
            '#. .. versionadded:: 1.0.0rc1', '',                                                       # 29
            '+ .. versionadded:: 1.0.0rc1', '', '\u2022 .. versionadded:: 1.0.0rc1', '',              # 31
            '\u2023 .. versionadded:: 1.0.0rc1', '', '\u2043 .. versionadded:: 1.0.0rc1', '',        # 35
            ':a\\:b: .. versionadded:: 1.0.0rc1', '', ':a:b: .. versionadded:: 1.0.0rc1', '',     # 39
            ':a:  .. versionadded:: 1.0.0rc1', '', ': a: .. versionadded:: 9.9.9', '',                 # 43
            ':a : .. versionadded:: 9.9.9',                                                            # 47
        ), [(f'page.rst:{number}: versionadded', '1.0.0rc1') for number in range(1, 45, 2)])

    def test_each_option_docutils_takes_is_read(self) -> 'None':
        """docutils takes a short option after ``-`` or ``+`` and a long one after ``--`` or ``/``, each with an
        argument or none, and options joined by a comma, so a directive after any is read: a short option's
        argument with a space or none, a long one's after a space or ``=``, either in angle brackets, a name or an
        argument holding a hyphen or a digit, any number of options, and any number of spaces after them."""
        self.assertEqual(self.read(
            'page.rst',
            '--verbose  .. versionadded:: 1.0.0rc1', '', '/V  .. versionadded:: 1.0.0rc1', '',             # 1
            '+v  .. versionadded:: 1.0.0rc1', '', '-o FILE  .. versionadded:: 1.0.0rc1', '',              # 5
            '--opt=value  .. versionadded:: 1.0.0rc1', '', '-a, -b  .. versionadded:: 1.0.0rc1',          # 9
        ), [(f'page.rst:{number}: versionadded', '1.0.0rc1') for number in range(1, 13, 2)])
        self.assertEqual(self.read(
            'page.rst',
            '-o <file>  .. versionadded:: 1.0.0rc1', '', '--output=<file>  .. versionadded:: 1.0.0rc1', '',  # 1
            '-oFILE  .. versionadded:: 1.0.0rc1', '', '--output FILE  .. versionadded:: 1.0.0rc1', '',     # 5
            '--dry-run  .. versionadded:: 1.0.0rc1', '', '-o FILE-NAME  .. versionadded:: 1.0.0rc1', '',  # 9
            '-1  .. versionadded:: 1.0.0rc1', '', '--opt=value2  .. versionadded:: 1.0.0rc1', '',         # 13
            '-a, -b, -c  .. versionadded:: 1.0.0rc1', '', '-v   .. versionadded:: 1.0.0rc1',             # 17
        ), [(f'page.rst:{number}: versionadded', '1.0.0rc1') for number in range(1, 21, 2)])

    def test_a_directive_opening_an_attribute_docstring_is_read(self) -> 'None':
        """Sphinx reads a string after an assignment as the attribute's docstring, cleaned as by
        ``inspect.cleandoc``, so a directive right after its quotes runs, but not after another statement. Every
        assignment's is read, as :func:`after` reads each one's doc-comment, so also those Sphinx drops: one in an
        ``except`` or a ``finally`` clause, a function's local, and ``self``'s in a method other than ``__init__``."""
        self.assertEqual(self.read(
            'module.py',
            'X = 1', '""".. versionadded:: 1.0.0rc1"""', '',                                            # 1
            'class A:', '    x: int = 1', "    '''\t.. versionchanged:: 1.0.0rc2", '', '    Text.', "    '''", '',  # 4
            '    def __init__(self):', '        self.y = 2', '        r""".. deprecated:: 1.0.0rc3"""', '',  # 11
            'if False:', '    pass', 'else:', '    Z = 3', '    """.. versionremoved:: 1.0.0rc4"""', '',    # 15
            'try:', '    pass', 'finally:', '    W = 4', '    """.. versionadded:: 1.0.0rc5"""', '',      # 21
            'X += 1', '""".. versionadded:: 9.9.9"""',                                                  # 27
        ), [('module.py:2: versionadded', '1.0.0rc1'), ('module.py:6: versionchanged', '1.0.0rc2'),
            ('module.py:13: deprecated', '1.0.0rc3'), ('module.py:19: versionremoved', '1.0.0rc4'),
            ('module.py:25: versionadded', '1.0.0rc5')])

    def test_a_google_entry_is_read_as_napoleon_writes_its_field(self) -> 'None':
        """napoleon writes an entry's text after its colon, past a role, as its field's body's first line, in a
        section named in one word or in several, and a ``Returns`` section's first line's after its type, so a
        directive there runs; an entry's text goes on on its next lines at any indent, and one with no colon is a
        name."""
        self.assertEqual(self.read(
            'module.py',
            'def f(x, y, z, w):', '    """Summary.', '', '    Args:',                            # 1
            '        x (:class:`int`): .. versionadded:: 1.0.0rc1',                               # 5
            '        y: Text.', '            .. versionadded:: 9.9.9', '        .. versionadded:: 9.9.8', '',  # 6
            '    Raises:', '        ValueError: .. deprecated:: 1.0.0rc2', '',                    # 10
            '    Keyword Args:', '        z: .. versionadded:: 1.0.0rc4', '',                     # 13
            '    Other Parameters:', '        w: .. versionchanged:: 1.0.0rc5', '',               # 16
            '    Returns:', '        int: .. versionchanged:: 1.0.0rc3', '    """',               # 19
        ), [('module.py:5: versionadded', '1.0.0rc1'), ('module.py:11: deprecated', '1.0.0rc2'),
            ('module.py:14: versionadded', '1.0.0rc4'), ('module.py:17: versionchanged', '1.0.0rc5'),
            ('module.py:20: versionchanged', '1.0.0rc3')])

    def test_a_docstring_going_on_past_a_backslash_is_read_once(self) -> 'None':
        """A docstring's first line going on past a backslash, as a module's or an attribute's may, is its source's
        next line, read there once."""
        self.assertEqual(self.read(
            'module.py',
            '"""\\', '.. versionadded:: 1.0.0rc1', '', 'Text.', '"""', '',      # 1
            'X = 1', "'''\\", '.. versionchanged:: 1.0.0rc2', "'''",            # 7
        ), [('module.py:2: versionadded', '1.0.0rc1'), ('module.py:9: versionchanged', '1.0.0rc2')])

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

    def test_a_footnote_holds_its_text(self) -> 'None':
        """docutils runs a directive past a footnote's label, numbered, auto-numbered or an auto-symbol, or a
        citation's, and takes the lines under its text, with no blank line between, as that text's paragraph."""
        self.assertEqual(self.read(
            'page.rst',
            '.. [1] Text.', '   .. versionadded:: 1.0.0rc1', '',  # 1
            '.. [#] .. versionchanged:: 9.9.9', '',                # 4
            '.. [CIT] Text.', '', '   .. deprecated:: 9.9.8', '',  # 6
            '.. [*] .. versionadded:: 9.9.7',                      # 10
        ), [('page.rst:4: versionchanged', '9.9.9'), ('page.rst:8: deprecated', '9.9.8'),
            ('page.rst:10: versionadded', '9.9.7')])

    def test_explicit_markup_holds_the_lines_under_its_text(self) -> 'None':
        """docutils takes the lines under explicit markup's text, with no blank line between, as a note's content
        paragraph, a directive's argument or a comment; under a directive with nothing after its ``::`` they are
        its content, and run."""
        self.assertEqual(self.read(
            'page.rst',
            '.. note:: Text.', '   .. versionadded:: 1.0.0rc1', '',          # 1
            '.. versionadded:: 1.0', '   .. versionchanged:: 1.0.0rc2', '',   # 4
            '.. A comment.', '   .. deprecated:: 1.0.0rc3', '',              # 7
            '.. note::', '   .. versionremoved:: 9.9.9',                     # 10
        ), [('page.rst:4: versionadded', '1.0'), ('page.rst:11: versionremoved', '9.9.9')])

    def test_a_comment_holds_its_indented_block(self) -> 'None':
        """docutils' comment holds the lines indented past it, blank ones between too, unless it is empty and a
        blank line follows, when the block is a quote; a target's block ends at a blank line."""
        self.assertEqual(self.read(
            'page.rst',
            '..', '   .. versionadded:: 1.0.0rc1', '',                    # 1
            '.. A comment.', '', '   .. versionchanged:: 1.0.0rc2', '',  # 4
            '.. _target:', '', '   .. deprecated:: 9.9.8', '',            # 8
            '..', '', '   .. versionadded:: 9.9.9',                       # 12
        ), [('page.rst:10: deprecated', '9.9.8'), ('page.rst:14: versionadded', '9.9.9')])

    def test_a_doctest_block_holds_its_lines(self) -> 'None':
        """docutils' doctest block holds the lines after its ``>>>`` up to a blank one, a ``>>>`` alone on its line
        too, so a directive there is not read, but one short of a list item's ``>>>`` ends the item."""
        self.assertEqual(self.read(
            'page.rst',
            '>>> x::', '.. versionadded:: 1.0.0rc1', '',  # 1
            '>>> y', '.. versionchanged:: 1.0.0rc2', '',  # 4
            '>>>', '.. deprecated:: 1.0.0rc3', '',        # 7
            '* >>> z', '.. deprecated:: 9.9.9',           # 10
        ), [('page.rst:11: deprecated', '9.9.9')])

    def test_a_simple_table_holds_its_rows(self) -> 'None':
        """docutils refuses a simple table with text in a margin between its columns, so a directive there runs
        nowhere; one in a column's cell runs, in any row, and so does one after the bottom border."""
        self.assertEqual(self.read(
            'page.rst',
            '=====  =====', '.. versionadded:: 1.0.0rc1', '=====  =====', '',          # 1
            '=========================  =====', '.. versionadded:: 9.9.9    x',        # 5
            '=========================  =====', '',                                     # 7
            '=========================  =====', 'A                          B',         # 9
            '.. versionadded:: 9.9.1    C', '=========================  =====', '',    # 11
            '=====  =====', 'A      B', '=====  =====', '.. versionchanged:: 9.9.8',    # 14
        ), [('page.rst:6: versionadded', '9.9.9'), ('page.rst:11: versionadded', '9.9.1'),
            ('page.rst:17: versionchanged', '9.9.8')])

    def test_a_simple_table_border_unlike_its_top_ends_it(self) -> 'None':
        """docutils refuses a simple table at a border longer or shorter than its top and reads on from the line
        after it, so a directive there runs, though a border like the top follows."""
        self.assertEqual(self.read(
            'page.rst',
            '=====  =====', 'A      B', '=======  =====', '.. versionadded:: 9.9.9', '',  # 1
            '=====  =====', 'A      B', '===  =====', '.. versionchanged:: 9.9.8', '',     # 6
            '=====  =====', 'C      D', '=====  =====',                                   # 11
        ), [('page.rst:4: versionadded', '9.9.9'), ('page.rst:9: versionchanged', '9.9.8')])

    def test_a_directive_at_a_summary_s_edge_continues_it(self) -> 'None':
        """Sphinx takes a docstring's or a ``#:`` doc-comment's first line's edge from the lines after, the least
        indent of theirs, so a directive line there, with no blank line between, continues its paragraph, but not
        a list item."""
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '    .. versionadded:: 1.0.0rc1', '    """', '',  # 1
            '#: Summary.', '#: .. versionchanged:: 1.0.0rc2', 'X = 1', '',                 # 6
            '#: * Item.', '#: .. deprecated:: 9.9.9', 'Y = 2', '',                         # 10
            '#: Summary.', '#: .. versionadded:: 1.0.0rc3', '#:   More.', 'Z = 3',         # 14
        ), [('module.py:11: deprecated', '9.9.9')])

    def test_a_backslash_after_a_docstring_s_text_joins_the_next_line(self) -> 'None':
        """A backslash ending a docstring's first line after its text joins the source's next line to it, so a
        directive there is not read; an escaped one joins nothing."""
        self.assertEqual(self.read(
            'module.py',
            '"""Sum \\', '.. versionadded:: 1.0.0rc1', '"""', '',                          # 1
            'def f():', '    """Sum \\\\', '', '    .. versionchanged:: 9.9.9', '    """',  # 5
        ), [('module.py:8: versionchanged', '9.9.9')])

    def test_a_returns_block_at_its_text_s_edge_is_literal(self) -> 'None':
        """napoleon's ``_format_field`` runs ``_fix_field_desc`` on a ``Returns`` section's text too, so when the
        block after its ``::`` opens at the text's edge the whole block is literal, with or without a type; when it
        opens deeper, the literal block ends at that edge."""
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Returns:', '        Example::', '', '        code', '',     # 1
            '        .. versionadded:: 9.9.9', '    """', '',                                                 # 9
            'def g():', '    """Summary.', '', '    Returns:', '        int: Example::', '', '        code',      # 12
            '', '        .. versionadded:: 9.9.8', '    """', '',                                             # 19
            'def h():', '    """Summary.', '', '    Returns:', '        int: Example::', '', '            code',  # 23
            '', '        .. versionadded:: 1.0.0rc1', '    """',                                               # 30
        ), [('module.py:31: versionadded', '1.0.0rc1')])

    def test_an_overline_holds_its_title(self) -> 'None':
        """On a page, docutils reads the line right after an overline as a section's title, indented too, so a
        directive there does not run; after a transition's blank line it does."""
        self.assertEqual(self.read(
            'page.rst',
            '=====', '.. versionadded:: 1.0.0rc1', '=====', '',          # 1
            '-----', '   .. versionchanged:: 1.0.0rc2', '-----', '',     # 5
            '=====', '', '.. versionadded:: 9.9.9',                      # 9
        ), [('page.rst:11: versionadded', '9.9.9')])

    def test_a_warns_entry_s_text_follows_its_name(self) -> 'None':
        """napoleon writes a ``Warns`` entry's text after its name and ``--``, past any blank lines before it, so a
        directive opening that text, or going on with it, is that paragraph's text; the entry still holds its
        literal block as another entry does."""
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Warns:',                                    # 1
            '        UserWarning: .. deprecated:: 9.9.7', '            .. versionadded:: 9.9.6',   # 5
            '    """', '',                                                                     # 7
            'def g():', '    """Summary.', '', '    Warns:', '        UserWarning: Example::', '',  # 9
            '                code', '', '            .. versionadded:: 9.9.5', '    """', '',     # 15
            'def h():', '    """Summary.', '', '    Warns:',                                    # 20
            '        UserWarning:', '            .. deprecated:: 9.9.3',                           # 24
            '        DeprecationWarning:', '', '            .. deprecated:: 9.9.2', '    """',     # 26
        ), [('module.py:17: versionadded', '9.9.5')])

    def test_whitespace_opening_a_doc_comment_after_an_assignment_is_read(self) -> 'None':
        """Sphinx keeps that doc-comment's tabs, but napoleon strips the first line of an attribute's doc, so a
        directive after a tab, a space or a no-break space opening it runs."""
        self.assertEqual(self.read('module.py', 'U = 1  #: \t.. versionadded:: 1.0.0rc1',
                                   'V = 2  #:  .. versionadded:: 1.0.0rc2',
                                   'W = 3  #: \u00a0.. versionadded:: 1.0.0rc3'),
                         [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:2: versionadded', '1.0.0rc2'),
                          ('module.py:3: versionadded', '1.0.0rc3')])

    def test_a_quote_with_no_blank_line_before_it_continues_the_paragraph(self) -> 'None':
        """A quoted literal block follows a blank line, so with none after a paragraph ending in ``::``, docutils
        reads a quoted line and a directive line at its edge as that paragraph's text, in a field too."""
        self.assertEqual(self.read('page.rst', 'Text::', '> quoted', '.. versionadded:: 9.9.4', '',
                                   ':Field: Text::', '        > quoted', '        .. versionadded:: 9.9.3', '',
                                   '.. versionadded:: 1.0.0rc1'), [('page.rst:9: versionadded', '1.0.0rc1')])

    def test_a_tab_on_a_docstring_s_first_line_expands_from_its_quotes(self) -> 'None':
        """Sphinx's ``prepare_docstring`` expands a docstring's tabs from its text's start, so on the line its
        quotes open, one space after ``.. versionadded``; seven after ``.. versionchanged`` make a comment."""
        self.assertEqual(self.read('module.py', '""".. versionadded\t:: 1.0.0rc1"""', '',
                                   'def f():', "    '''.. versionchanged\t:: 1.0.0rc2'''"),
                         [('module.py:1: versionadded', '1.0.0rc1')])

    def test_a_no_break_space_opening_a_line_makes_a_paragraph(self) -> 'None':
        """docutils indents by spaces only, so a no-break space opening a page's line, or a docstring's past the
        margin Sphinx cuts, makes a paragraph's text, alone or after another line; within that margin, a
        doc-comment's that napoleon dedents too, or after a space, whose block docutils indents past it, the
        directive runs."""
        self.assertEqual(self.read('page.rst', '\u00a0.. versionadded:: 9.9.9', '', 'Text.',
                                   '\u00a0.. versionadded:: 9.9.8', '', '   \u00a0.. versionadded:: 1.0.0rc1'),
                         [('page.rst:6: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '       \u00a0.. versionadded:: 1.0.0rc2', '',     # 1
            '        \u00a0.. versionadded:: 9.9.7', '', '        Text.', '    """', '',         # 6
            'def g():', '    """Summary.', '', '    Text.', '    \u00a0.. versionadded:: 9.9.6',  # 11
            '    """', '', '#: Doc.', '#:', '#: \u00a0.. versionadded:: 1.0.0rc3', 'X = 1',       # 16
        ), [('module.py:4: versionadded', '1.0.0rc2'), ('module.py:20: versionadded', '1.0.0rc3')])

    def test_a_no_break_space_at_a_paragraph_s_edge_goes_on_with_it(self) -> 'None':
        """docutils indents by spaces only, so a no-break space at the edge of a list item's, a block quote's or a
        field's paragraph goes on with that paragraph, in a docstring too; past that edge, after a space, it is the
        indent of a block whose directive runs."""
        self.assertEqual(self.read(
            'page.rst',
            '* Item', '  \u00a0.. versionadded:: 9.9.9', '',                                   # 1
            '1. Item', '   \u00a0.. versionadded:: 9.9.8', '',                                 # 4
            'Text.', '', '   Quoted.', '   \u00a0.. versionadded:: 9.9.7', '',                 # 7
            ':Field: Text.', '        More.', '        \u00a0.. versionadded:: 9.9.6', '',     # 12
            '* Item', '   \u00a0.. versionadded:: 1.0.0rc1',                                   # 16
        ), [('page.rst:17: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read('module.py', 'def f():', '    """Summary.', '', '    * Item',
                                   '      \u00a0.. versionadded:: 9.9.5', '    """'), [])

    def test_a_no_break_space_at_the_edge_the_line_before_sets_opens_a_paragraph(self) -> 'None':
        """docutils indents by spaces only, so a no-break space at the edge the line before sets, a field's, an
        item's, a quote's or a directive's, opens a paragraph, blank lines between, after another too; past that
        edge, or where it sets the edge, the directive runs, as it does past a docstring's first line, which sets
        none."""
        self.assertEqual(self.read(
            'page.rst',
            'Para.', '', ':Field: Text.', '   More.', '', '   \u00a0.. versionadded:: 9.9.1', '',         # 1
            'Para.', '', '* Item', '', '  \u00a0.. versionadded:: 9.9.2', '', 'Para.', '', '* Item',      # 8
            '  \u00a0.. versionadded:: 9.9.3', '', 'Para.', '', '   Quote.', '',                          # 17
            '   \u00a0.. versionadded:: 9.9.4', '', 'Para.', '', '1. Item', '',                           # 23
            '   \u00a0.. versionadded:: 9.9.5', '', 'Para.', '', '.. note:: Text.', '   More.', '',       # 29
            '   \u00a0.. versionadded:: 9.9.6', '', 'Para.', '', ':Field: Text.', '',                     # 36
            '   \u00a0.. versionadded:: 1.0.0rc1', '', 'Para.', '', '* Item', '',                         # 42
            '    \u00a0.. versionadded:: 1.0.0rc2', '', 'Para.', '', '* Item', '',                        # 48
            '  \u00a0.. versionadded:: 9.9.10', '', '  \u00a0.. versionadded:: 9.9.11',                   # 54
        ), [('page.rst:42: versionadded', '1.0.0rc1'), ('page.rst:48: versionadded', '1.0.0rc2')])
        self.assertEqual(self.read('module.py', 'def g():', '    """Summary.', '',
                                   '    \u00a0.. deprecated:: 1.0.0rc6', '    """'),
                         [('module.py:4: deprecated', '1.0.0rc6')])

    def test_an_attribute_s_first_line_is_split_at_its_colon(self) -> 'None':
        """napoleon reads the first line of an attribute's, a data's or a property's doc, but not a function's, a
        class's or a module's, as a type, a colon and the text, twice, in its NumPy pass and then its Google pass,
        past a role, so a directive after the first colon or the second runs, but not after a third; the type
        goes to a ``:type:`` field, where a directive runs too. The text's first line may follow blank ones, and a
        directive line after it goes on in no paragraph; a colon ending the line splits nothing, so the line below
        goes on with it. A property's setter Sphinx does not document."""
        self.assertEqual(self.read(
            'module.py',
            'X = 1  #: Text: .. versionadded:: 1.0.0rc1', '',                                         # 1
            '#: Text: .. versionchanged:: 1.0.0rc2', 'Y = 2', '',                                     # 3
            'Z = 3', '"""Text: .. deprecated:: 1.0.0rc3"""', '',                                      # 6
            'W = 4  #: A: B: .. versionadded:: 1.0.0rc4', 'V = 5  #: A: B: C: .. versionadded:: 9.9.9', '',  # 9
            '#:', '#: :class:`int`: .. versionremoved:: 1.0.0rc5', 'U = 6', '',                       # 12
            'T = 7', '"""', 'Text: .. versionadded:: 1.0.0rc6', '.. versionchanged:: 1.0.0rc9', '"""', '',  # 16
            '#: Text: .. versionadded:: 1.0.0rc7', '#: .. versionchanged:: 1.0.0rc8', 'S = 8', '',    # 22
            'def f():', '    """Text: .. versionadded:: 9.9.8"""', '',                                # 26
            'R = 9', '"""Text:', '.. versionadded:: 9.9.7', '"""', '',                                    # 29
            '#: Text:', '#: .. versionadded:: 9.9.6', 'Q = 10',                                        # 34
        ), [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:3: versionchanged', '1.0.0rc2'),
            ('module.py:7: deprecated', '1.0.0rc3'), ('module.py:9: versionadded', '1.0.0rc4'),
            ('module.py:13: versionremoved', '1.0.0rc5'), ('module.py:18: versionadded', '1.0.0rc6'),
            ('module.py:19: versionchanged', '1.0.0rc9'), ('module.py:22: versionadded', '1.0.0rc7'),
            ('module.py:23: versionchanged', '1.0.0rc8')])
        self.assertEqual(self.read(
            'module.py',
            'class A:', '    """Text: .. versionadded:: 9.9.9"""', '',                               # 1
            '    x = 1  #: Text: .. versionadded:: 1.0.0rc1', '',                                     # 4
            '    def __init__(self):', '        self.y = 2',                                         # 6
            '        """Text: .. versionchanged:: 1.0.0rc2"""', '',                                     # 8
            '    @property', '    def p(self):', '        """Text: .. deprecated:: 1.0.0rc3"""', '',   # 10
            '    @p.setter', '    def p(self, value):', '        """Text: .. versionadded:: 9.9.8"""', '',  # 14
            '    @functools.cached_property', '    def q(self):',                                    # 18
            '        """Text: .. versionremoved:: 1.0.0rc4"""',                                         # 20
        ), [('module.py:4: versionadded', '1.0.0rc1'), ('module.py:8: versionchanged', '1.0.0rc2'),
            ('module.py:12: deprecated', '1.0.0rc3'), ('module.py:20: versionremoved', '1.0.0rc4')])

    def test_a_property_is_read_as_autodoc_documents_one(self) -> 'None':
        """autodoc documents an instance of :class:`property` or :class:`functools.cached_property` as a property, a
        subclass's too, so napoleon splits the first line of the doc of one ``abc.abstractproperty`` makes, one a
        name imported for either makes, or one a class the module derives from either makes, by name or attribute,
        at any depth."""
        self.assertEqual(self.read(
            'module.py',
            'import abc', 'from abc import abstractproperty', 'from builtins import property as bp',  # 1
            'from functools import cached_property as cp', '',                                       # 4
            'class prop(property):', '    """A property."""', '',                                    # 6
            'class A:', '    @abc.abstractproperty', '    def p(self):',                             # 9
            '        """Text: .. versionadded:: 1.0.0rc1"""', '',                                    # 12
            '    @abstractproperty', '    def q(self):', '        """Text: .. versionadded:: 1.0.0rc2"""', '',  # 14
            '    @bp', '    def r(self):', '        """Text: .. versionadded:: 1.0.0rc3"""', '',     # 18
            '    @cp', '    def s(self):', '        """Text: .. versionadded:: 1.0.0rc4"""', '',     # 22
            '    @prop', '    def t(self):', '        """Text: .. versionadded:: 1.0.0rc5"""', '',   # 26
            'class P(abc.abstractproperty):', '    """A property."""', '', 'class prop2(prop):',      # 30
            '    """A property."""', '', 'class B:', '    @P', '    def u(self):',                     # 34
            '        """Text: .. versionadded:: 1.0.0rc6"""', '', '    @prop2', '    def v(self):',    # 39
            '        """Text: .. versionadded:: 1.0.0rc7"""',                                          # 43
        ), [('module.py:12: versionadded', '1.0.0rc1'), ('module.py:16: versionadded', '1.0.0rc2'),
            ('module.py:20: versionadded', '1.0.0rc3'), ('module.py:24: versionadded', '1.0.0rc4'),
            ('module.py:28: versionadded', '1.0.0rc5'), ('module.py:39: versionadded', '1.0.0rc6'),
            ('module.py:43: versionadded', '1.0.0rc7')])

    def test_an_attribute_s_first_line_ending_in_its_delimiter_holds_the_rest(self) -> 'None':
        """napoleon's ``_fix_field_desc`` indents the rest of an attribute's, a data's or a property's doc under its
        first line when that ends in ``::`` once its type is split off, so after a blank line the rest is a literal
        block, and with none it is a definition list's definition, which runs; not when the first line opens a
        list, nor when the rest opens deeper than it goes on, its closing quotes aside, nor in a function's doc."""
        self.assertEqual(self.read(
            'module.py',
            'X = 1', '"""Text::', '', 'Plain.', '', '.. versionadded:: 9.9.9', '"""', '',            # 1
            'Y = 2', '"""int: Text::', '', 'Plain.', '', '.. versionadded:: 9.9.8', '"""', '',       # 9
            'T = 7', '"""', 'Text::', '', 'Plain.', '', '.. versionadded:: 9.9.7', '"""', '',        # 17
            '#: Text::', '#:', '#: Plain.', '#:', '#: .. versionadded:: 9.9.6', 'Z = 3', '',        # 26
            'W = 4', '"""Text::', '.. versionadded:: 1.0.0rc1', '"""', '',                           # 33
            '#: Text::', '#: .. versionadded:: 1.0.0rc2', 'V = 5', '',                               # 38
            'U = 6', '"""Text::', '', '    code', '', '.. versionadded:: 1.0.0rc3', '"""', '',       # 42
            'class A:', '    @property', '    def p(self):', '        """Text::', '', '        Plain.', '',  # 50
            '        .. versionadded:: 9.9.5', '        """', '',                                     # 57
            '    def f(self):', '        """Text::', '', '        Plain.', '',                         # 60
            '        .. versionadded:: 1.0.0rc4', '        """', '',                                  # 65
            'S = 8', '"""* Text::', '', 'Plain.', '', '.. versionadded:: 1.0.0rc5', '"""', '',        # 68
            'class B:', '    r = 9', '    """Text::', '', '    Plain.', '',                           # 76
            '    .. versionadded:: 9.9.4', '"""',                                                     # 82
        ), [('module.py:35: versionadded', '1.0.0rc1'), ('module.py:39: versionadded', '1.0.0rc2'),
            ('module.py:47: versionadded', '1.0.0rc3'), ('module.py:65: versionadded', '1.0.0rc4'),
            ('module.py:73: versionadded', '1.0.0rc5')])

    def test_a_warns_entry_s_text_on_a_line_of_its_own_is_read(self) -> 'None':
        """napoleon's ``_fix_field_desc`` starts a ``Warns`` entry's text on its own line, not after the name and
        ``--``, when ``_is_list`` takes it as a list, for a deeper next line or a bullet, or when it ends ``::``,
        on the entry's line or below it, blank lines between or not, so a directive there runs."""
        self.assertEqual(self.read(
            'module.py',
            'def g():', '    """Summary.', '', '    Warns:', '        UserWarning:',                      # 1
            '            .. deprecated:: 1.0.0rc1', '                Content.',                          # 6
            '        RuntimeWarning: .. deprecated:: 1.0.0rc2', '                Content.', '            Edge.',  # 8
            '        FutureWarning:', '            .. deprecated::', '    """', '',                      # 11
            'def h():', '    """Summary.', '', '    Warns:', '        UserWarning:', '',                  # 15
            '            .. deprecated:: 1.0.0rc3', '                Content.',                          # 21
            '        RuntimeWarning: * .. deprecated:: 1.0.0rc4', '    """',                              # 23
        ), [('module.py:6: deprecated', '1.0.0rc1'), ('module.py:8: deprecated', '1.0.0rc2'),
            ('module.py:12: deprecated', ''), ('module.py:21: deprecated', '1.0.0rc3'),
            ('module.py:23: deprecated', '1.0.0rc4')])

    def test_a_short_or_late_underline_goes_on_with_the_paragraph(self) -> 'None':
        """docutils' ``Text`` state takes an underline on a paragraph's second line only, and as text when it is
        shorter than four characters and than the line above, so a directive line after either is that
        paragraph's text; after a section's title, its underline too short but not that short, it runs."""
        self.assertEqual(self.read(
            'page.rst',
            'Text::', '::', '.. versionadded:: 9.9.9', '',                  # 1
            'Text.', 'More.', '=====', '.. versionadded:: 9.9.8', '',       # 5
            'Long title', '===', '.. versionadded:: 9.9.7', '',             # 10
            'Ab', '::', '.. versionadded:: 1.0.0rc1', '',                   # 14
            'Longer title', '====', '.. versionadded:: 1.0.0rc2',           # 18
        ), [('page.rst:16: versionadded', '1.0.0rc1'), ('page.rst:20: versionadded', '1.0.0rc2')])

    def test_a_paragraph_s_only_line_ending_in_its_delimiter_above_a_deeper_line_is_a_term(self) -> 'None':
        """docutils reads a paragraph's only line ending in ``::``, with a deeper line right below it, as a
        definition list's term, so the definition runs, in a list item, a field whose body is shallower, a
        docstring, a doc-comment and an entry napoleon starts on a line of its own; after a paragraph's second
        line it is a literal block, and a field's, a ``Raises`` entry's or a docstring's first line's deeper line
        goes on with its text, as one opened by a no-break space at an item's edge does."""
        self.assertEqual(self.read(
            'page.rst',
            'Text::', '   .. versionadded:: 1.0.0rc1', '',                                            # 1
            '* Text::', '     .. versionadded:: 1.0.0rc2', '',                                        # 4
            ':Field: Text::', '               .. versionadded:: 1.0.0rc3', '           More.', '',    # 7
            'More', 'Text::', '   .. versionadded:: 9.9.9', '',                                       # 11
            ':Field: Text::', '           .. versionadded:: 9.9.8', '',                               # 15
            '* Text::', '  \u00a0.. versionadded:: 9.9.6',                                              # 18
        ), [('page.rst:2: versionadded', '1.0.0rc1'), ('page.rst:5: versionadded', '1.0.0rc2'),
            ('page.rst:8: versionadded', '1.0.0rc3')])
        self.assertEqual(self.read(
            'module.py',
            'def f(x):', '    """Summary.', '', '    Text::', '        .. versionadded:: 1.0.0rc4', '',     # 1
            '    Args:', '        x: Text::', '            .. versionadded:: 1.0.0rc5', '',               # 7
            '    Warns:', '        UserWarning: Text::', '            .. versionadded:: 1.0.0rc6', '',      # 11
            '    Raises:', '        ValueError: Text::', '            .. versionadded:: 9.9.7', '',        # 15
            '    Returns:', '        int: Example::', '        .. versionadded:: 1.0.0rc7', '    """', '',  # 19
            '#: Summary.', '#:', '#: Text::', '#:     .. versionadded:: 1.0.0rc8', 'X = 1', '',          # 24
            'def g():', '    """Text::', '        .. versionadded:: 9.9.6', '    """',                   # 30
        ), [('module.py:5: versionadded', '1.0.0rc4'), ('module.py:9: versionadded', '1.0.0rc5'),
            ('module.py:13: versionadded', '1.0.0rc6'), ('module.py:21: versionadded', '1.0.0rc7'),
            ('module.py:27: versionadded', '1.0.0rc8')])

    def test_an_underline_is_measured_against_its_title_s_columns(self) -> 'None':
        """docutils measures the line above an underline in columns, an East Asian wide character taking two and a
        combining one none, a full-width one two too, so an underline shorter than four characters and than those
        goes on with the paragraph, on a page, a docstring's first line and a ``Warns`` entry's text, and one as long
        ends it."""
        self.assertEqual(self.read('page.rst', '\u4e2d\u6587', '===', '.. versionadded:: 9.9.9', '',
                                   'ab\u0301', '==', '.. versionadded:: 1.0.0rc1'),
                         [('page.rst:7: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read('module.py', 'def f():', '    """Summary.', '', '    \u4e2d\u6587', '    ===',
                                   '    .. versionadded:: 9.9.8', '    """'), [])
        self.assertEqual(self.read('page.rst', '\uff21\uff22', '===', '.. versionadded:: 9.9.7'), [])
        self.assertEqual(self.read(
            'module.py',
            'X = 1', '"""\u4e2d\u6587', '===', '.. versionadded:: 9.9.6', '"""', '',                        # 1
            'def g():', '    """Summary.', '', '    Warns:', '        UserWarning: \u4e2d\u6587',            # 7
            '            ===', '            .. versionadded:: 9.9.5', '    """',                   # 12
        ), [])

    def test_a_short_adornment_is_text_and_an_overline_at_a_margin_holds_its_title(self) -> 'None':
        """A bare ``::``, or an adornment under four characters, is text: a definition list's term, with an indented
        line right after it, or a paragraph's first line, which the lines at its edge go on, in a list item and a
        block quote too; at a page's or a docstring's margin a longer overline holds its title and underline, and
        so does a shorter one its title fits, though in a list item a longer one holds nothing."""
        self.assertEqual(self.read(
            'page.rst',
            'Para.', '', 'Text::', '.. versionadded:: 9.9.1', '', 'Para.', '', '* Item', '', '  ::',      # 1
            '    .. versionadded:: 1.0.0rc1', '', 'Para.', '', '::',                                      # 11
            '   .. versionadded:: 1.0.0rc2', '', 'Para.', '', '::', '.. versionadded:: 9.9.2', '',        # 16
            'Para.', '', '::::', '   .. versionadded:: 9.9.3', '', 'Para.', '', ':::',                    # 23
            '   .. versionadded:: 1.0.0rc3',                                                              # 31
        ), [('page.rst:11: versionadded', '1.0.0rc1'), ('page.rst:16: versionadded', '1.0.0rc2'),
            ('page.rst:31: versionadded', '1.0.0rc3')])
        self.assertEqual(self.read('module.py', 'def f():', '    """Summary.', '',
                                   '    ::', '        .. deprecated:: 1.0.0rc5', '    """'),
                         [('module.py:5: deprecated', '1.0.0rc5')])
        self.assertEqual(self.read(
            'module.py',
            '"""Summary.', '', 'Para.', '', '::::', '    .. versionadded:: 9.9.1', '"""', '', '',         # 1
            'class C:', '    """Summary.', '', '    Para.', '', '    ::::',                               # 10
            '        .. versionadded:: 9.9.2', '    """', '', '', 'def f():', '    """Summary.', '',      # 16
            '    Para.', '', '    ::::', '        .. versionadded:: 9.9.3', '    """', '', '',            # 23
            'def g():', '    """Summary.', '', '    Para.', '', '    :::',                                # 30
            '        .. versionadded:: 1.0.0rc1', '    """', '', '', 'def h():', '    """Summary.',       # 36
            '', '    Para.', '', '    ::', '        .. versionadded:: 1.0.0rc2', '    """', '', '',       # 42
            'def i():', '    """Summary.', '', '    * Item', '', '      ::::',                            # 50
            '          .. versionadded:: 1.0.0rc3', '    """',                                            # 56
        ), [('module.py:36: versionadded', '1.0.0rc1'), ('module.py:46: versionadded', '1.0.0rc2'),
            ('module.py:56: versionadded', '1.0.0rc3')])
        self.assertEqual(self.read(
            'page.rst',
            'Para.', '', '::', 'Title', '   .. versionadded:: 1.0.0rc1', '', 'Para.', '', ':::',          # 1
            'Title', '   .. versionadded:: 1.0.0rc2', '', 'Para.', '', '::::', 'Title',                   # 10
            '   .. versionadded:: 9.9.1',                                                                 # 17
        ), [('page.rst:5: versionadded', '1.0.0rc1'), ('page.rst:11: versionadded', '1.0.0rc2')])
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Para.', '', '    ::', '    Title',                    # 1
            '        .. versionadded:: 1.0.0rc3', '    """', '', '', 'def g():', '    """Summary.',       # 8
            '', '    Para.', '', '    ::::', '    Title', '        .. versionadded:: 9.9.2',              # 14
            '    """',                                                                                    # 20
        ), [('module.py:8: versionadded', '1.0.0rc3')])
        self.assertEqual(self.read(
            'page.rst',
            '* Item', '', '  :::', '  .. versionadded:: 9.9.4', '', '* ::', '  .. versionadded:: 9.9.5', '',  # 1
            'Para.', '', '==', 'Ti', '==', '.. versionadded:: 1.0.0rc4', '',                                 # 9
            'Para.', '', '==', 'Title', '==', '.. versionadded:: 9.9.3',                                    # 16
        ), [('page.rst:14: versionadded', '1.0.0rc4')])
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Para.', '', '      ::', '      .. versionadded:: 9.9.6',   # 1
            '    """', '', '', 'def g():', '    """Summary.', '', '    ==', '    Ti', '    ==',              # 8
            '    .. versionadded:: 1.0.0rc5', '    """',                                                 # 17
        ), [('module.py:17: versionadded', '1.0.0rc5')])

    def test_a_line_block_s_line_holds_the_lines_indented_past_it(self) -> 'None':
        """A line block's line goes on on the lines indented past its ``|``, up to a blank line, one at or left of
        the ``|`` or its text's end, as docutils' ``line_block_line`` reads it."""
        self.assertEqual(self.read('module.py', 'class A:', '    """Summary.', '', '    | x"""',
                                   '        #: .. versionadded:: 1.0.0rc6', '    y = 1'),
                         [('module.py:5: versionadded', '1.0.0rc6')])
        self.assertEqual(self.read('page.rst', '| x::', '   .. versionadded:: 9.9.4', '', 'Para.', '',
                                   '| x::', '', '   .. versionadded:: 1.0.0rc4'),
                         [('page.rst:8: versionadded', '1.0.0rc4')])
        self.assertEqual(self.read('page.rst', '| x', '.. versionadded:: 1.0.0rc4', '', 'Para.', '',
                                   '| x', '| y', '  .. versionadded:: 9.9.4', '', 'Para.', '',
                                   '* | x', '  .. versionadded:: 1.0.0rc5'),
                         [('page.rst:2: versionadded', '1.0.0rc4'), ('page.rst:13: versionadded', '1.0.0rc5')])
        self.assertEqual(self.read('page.rst', '|', '   .. versionadded:: 9.9.3', '', '.. versionadded:: 1.0.0rc6'),
                         [('page.rst:4: versionadded', '1.0.0rc6')])

    def test_a_docstring_s_first_line_sits_at_its_margin(self) -> 'None':
        """Sphinx's ``prepare_docstring`` sets a docstring's first line at the margin of the lines after it, not at
        its quotes, so a list item opening it ends at a line at the margin, which runs, a blank line between or
        not, and a first line ending in ``::`` above a deeper line is a definition list's term, whose definition
        runs, in a module's, a class's, a method's and a function's docstring."""
        self.assertEqual(self.read(
            'module.py',
            'X = 1', '"""- Text::', '    .. versionadded:: 1.0.0rc1', '"""', '',                     # 1
            'def f():', '    """- Text::', '', '    .. versionadded:: 1.0.0rc2', '    """', '',     # 6
            'class C:', '    """- Text::', '       .. versionadded:: 1.0.0rc3', '    """', '',      # 12
            '    def m(self):', '        """- Text::', '            Plain.', '',                    # 17
            '            .. versionadded:: 1.0.0rc4', '        """', '',                            # 21
            'def g():', '    """Text::', '            .. versionadded:: 1.0.0rc5', '        Plain.',  # 24
            '    """',                                                                             # 28
        ), [('module.py:3: versionadded', '1.0.0rc1'), ('module.py:9: versionadded', '1.0.0rc2'),
            ('module.py:14: versionadded', '1.0.0rc3'), ('module.py:21: versionadded', '1.0.0rc4'),
            ('module.py:26: versionadded', '1.0.0rc5')])

    def test_a_docstring_s_first_line_at_its_margin_goes_on_below_it(self) -> 'None':
        """At its margin, a docstring's first line that is a bare ``::`` or a list item's text goes on with the
        line below it at its edge, and a ``code-block`` there holds the lines past the margin, so a directive
        there does not run, nor one going on with a paragraph below a list item's text ending in ``::``."""
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """::', '    .. versionadded:: 9.9.9', '    """', '',                     # 1
            'class C:', '    """.. code-block:: rst', '', '            .. versionadded:: 9.9.8', '',   # 6
            '        Plain.', '    """', '',                                                         # 11
            '    def m(self):', '        """- Text', '              .. versionadded:: 9.9.7',       # 14
            '            Plain.', '        """', '',                                                 # 17
            'def g():', '    """- Text::', '        Plain.', '        .. versionadded:: 9.9.6', '    """',  # 20
        ), [])

    def test_an_entry_s_text_on_a_line_of_its_own_ending_in_its_delimiter_holds_the_rest(self) -> 'None':
        """napoleon's ``_fix_field_desc`` indents the rest of an entry's text under its first line ending in
        ``::`` when that starts on a line of its own too, in ``Args``, ``Keyword Args``, ``Warns`` and a typed
        ``Returns`` section, the type's line above it or at its indent: a definition list's term, so a directive
        right below it runs, and a literal block after a blank line. A ``Raises`` entry it does not fix."""
        self.assertEqual(self.read(
            'module.py',
            'def f(x, y):', '    """Summary.', '', '    Args:', '        x:', '            Text::',      # 1
            '            .. versionadded:: 1.0.0rc1', '', '    Keyword Args:', '        y:',           # 7
            '            Text::', '            .. versionadded:: 1.0.0rc2', '', '    Warns:',          # 11
            '        UserWarning:', '            Text::', '            .. versionadded:: 1.0.0rc3',   # 15
            '            More.', '            .. versionchanged:: 9.9.9', '', '    Returns:',         # 18
            '        int:', '            Text::', '            .. versionadded:: 1.0.0rc4', '    """', '',  # 22
            'def g(x):', '    """Summary.', '', '    Args:', '        x:', '            Text::', '',      # 27
            '            .. versionadded:: 9.9.8', '', '    Raises:', '        ValueError:',           # 34
            '            Text::', '            .. versionadded:: 9.9.7', '', '    Returns:',          # 38
            '        int:', '        Text::', '        .. versionadded:: 1.0.0rc5', '    """',        # 42
        ), [('module.py:7: versionadded', '1.0.0rc1'), ('module.py:12: versionadded', '1.0.0rc2'),
            ('module.py:17: versionadded', '1.0.0rc3'), ('module.py:24: versionadded', '1.0.0rc4'),
            ('module.py:44: versionadded', '1.0.0rc5')])

    def test_a_field_list_opening_a_page_is_its_docinfo(self) -> 'None':
        """docutils takes a field list opening a page, past blank lines and any comment, target or substitution
        definition, as the page's docinfo, which Sphinx keeps as metadata rather than rendering it, so a
        directive in it does not run; after a paragraph or a title it runs, as in an option list there."""
        self.assertEqual(self.read(
            'page.rst',
            '', '.. A comment.', '   Its text.', '', '.. _label:', '', '.. |s| replace:: x', '',     # 1
            ':orphan:', ':Field: .. versionadded:: 9.9.9', '   .. versionchanged:: 9.9.8', '',       # 9
            ':Other:', '', '   .. deprecated:: 9.9.7', '', '.. versionadded:: 1.0.0rc1',            # 13
        ), [('page.rst:17: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read('page.rst', 'Para.', '', ':Field:', '   .. versionadded:: 1.0.0rc2'),
                         [('page.rst:4: versionadded', '1.0.0rc2')])
        self.assertEqual(self.read('page.rst', 'Title', '=====', '', ':Field:', '   .. versionadded:: 1.0.0rc3'),
                         [('page.rst:5: versionadded', '1.0.0rc3')])
        self.assertEqual(self.read('page.rst', '-v', '    .. versionadded:: 1.0.0rc4'),
                         [('page.rst:2: versionadded', '1.0.0rc4')])
        self.assertEqual(self.read('page.rst', '__ http://x', '', '__', '', ':Field:', '   .. versionadded:: 9.9.6'),
                         [])
        self.assertEqual(self.read('page.rst', 'Para.', '', '__ http://x', '', ':Field:',
                                   '   .. versionadded:: 1.0.0rc5'),
                         [('page.rst:6: versionadded', '1.0.0rc5')])

    def test_a_footnote_a_citation_or_a_directive_before_a_page_s_field_list_leaves_it_rendered(self) -> 'None':
        """A footnote, a citation or a directive such as ``note`` before a page's field list writes a node docutils'
        ``DocInfo`` transform stops at, so the field list is no docinfo and a directive in it runs."""
        for head in (['.. [1] Note.'], ['.. [Cite] Note.'], ['.. note::', '', '   Content.']):
            with self.subTest(head=head[0]):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc1'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc1')])

    def test_a_directive_the_docinfo_transform_passes_before_a_page_s_field_list_leaves_it_docinfo(self) -> 'None':
        """A directive writing no node docutils' ``DocInfo`` transform stops at, in any case and with or without the
        content it fails on, such as ``default-role``, ``meta`` or ``index``, before a page's field list leaves it the
        page's docinfo, so a directive in it does not run; after one writing such a node, such as ``highlight``,
        ``only``, ``contents`` or a ``note`` naming ``index::`` in its text, it runs."""
        failing = (['.. default-role:: code'], ['.. sectionauthor:: Someone'], ['.. default-domain:: py'],
                   ['.. title:: T'], ['.. currentmodule:: m8'], ['.. py:currentmodule:: m8'], ['.. sectnum::'],
                   ['.. target-notes::'], ['.. codeauthor:: Someone'], ['.. moduleauthor:: Someone'],
                   ['.. c:namespace:: ns'], ['.. cpp:namespace:: ns'])
        for head in (*failing, *([*head, '', '   Para.'] for head in failing), ['.. role:: custom'],
                     ['.. rst-class:: x'], ['.. meta::', '   :description: x'], ['.. index:: single: x'],
                     ['.. py:module:: m5'], ['.. cssclass:: x'], ['.. TITLE:: T'], ['.. INDEX:: single: x']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 9.9.9'), [])
        for head in (['.. highlight:: python'], ['.. only:: html', '', '   Text.'], ['.. contents::'],
                     ['.. note:: See the index:: directive.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc1'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc1')])

    def test_an_rst_class_or_a_py_module_whose_content_writes_a_node_ends_a_page_s_docinfo(self) -> 'None':
        """An ``rst-class``, a ``cssclass`` or a ``py:module`` writes its content's nodes, the lines past the blank one
        ending its arguments and options, so with content writing a node ``DocInfo`` stops at it leaves a page's field
        list after it rendered; with no argument, no content, or content of comments and quiet directives only, the
        field list stays the page's docinfo."""
        for head in (['.. rst-class:: x', '', '   Para.'], ['.. cssclass:: x', '', '   Para.'],
                     ['.. py:module:: m7', '', '   Para.'], ['.. py:module:: m7', '   :synopsis: s', '', '   Para.'],
                     ['.. py:module:: m7', '   :no-index:', '', '   Para.'], ['.. rst-class::', '   x', '', '   Para.'],
                     ['.. RST-CLASS:: x', '', '   Para.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc2'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc2')])
        for head in (['.. rst-class:: x', '   y'], ['.. py:module:: m7', '   Para.'],
                     ['.. py:module:: m7', '   :synopsis: s', '   :platform: p'], ['.. rst-class::', '', '   Para.'],
                     ['.. rst-class:: x', '', '   .. a comment'], ['.. py:module:: m7', '', '   .. a comment'],
                     ['.. rst-class:: x', '', '   .. index:: single: y']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 9.9.8'), [])

    def test_an_enumerator_above_a_line_at_its_column_opens_a_paragraph(self) -> 'None':
        """docutils' ``is_enumerated_list_item`` takes an enumerator as a list item's only when the line below is
        blank, not at its column, or opens with the next enumerator or ``#``; otherwise it opens a paragraph's
        text, which the line below goes on with, on a page and on a docstring's first line at its margin, as a
        field's text there goes on with its body's next line. A bullet needs none of these."""
        self.assertEqual(self.read(
            'module.py',
            'def a():', '    """1. Text::', '       .. versionadded:: 9.9.1', '    """', '',          # 1
            'def b():', '    """(a) Text::', '        .. versionadded:: 9.9.2', '    """', '',         # 6
            'def c(x):', '    """:param x: Text::', '           .. versionadded:: 9.9.3', '       Plain.',  # 11
            '    """', '', 'def d():', '    """- Text::', '      .. versionadded:: 1.0.0rc1', '    """',   # 15
        ), [('module.py:19: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read(
            'page.rst',
            '1. Text::', '.. versionadded:: 9.9.4', '', 'a. Text::', '.. versionadded:: 9.9.5', '',          # 1
            '- 1. Text::', '  .. versionadded:: 9.9.6', '', '1. Text', '3. .. versionadded:: 9.9.7', '',     # 7
            '1. Text', '2. .. versionadded:: 1.0.0rc2', '', 'i. Text', 'ii. .. versionadded:: 1.0.0rc3', '',  # 13
            'IV. Text', 'V. .. versionadded:: 1.0.0rc4', '', 'a) Text', 'b) .. versionadded:: 1.0.0rc5', '',  # 19
            '(1) Text', '(#) .. versionadded:: 1.0.0rc6', '', '1. Text::', '', '.. versionadded:: 1.0.0rc7',  # 25
            '', '* 1. .. versionadded:: 1.0.0rc8', '.. versionadded:: 1.0.0rc9',                             # 31
        ), [('page.rst:14: versionadded', '1.0.0rc2'), ('page.rst:17: versionadded', '1.0.0rc3'),
            ('page.rst:20: versionadded', '1.0.0rc4'), ('page.rst:23: versionadded', '1.0.0rc5'),
            ('page.rst:26: versionadded', '1.0.0rc6'), ('page.rst:30: versionadded', '1.0.0rc7'),
            ('page.rst:32: versionadded', '1.0.0rc8'), ('page.rst:33: versionadded', '1.0.0rc9')])

    def test_a_directive_past_an_enumerator_opening_an_entry_s_text_is_read(self) -> 'None':
        """napoleon writes an entry's next line at the column of an enumerator opening its text, so Sphinx runs a
        directive past the enumerator only where that line is blank or opens with the next enumerator, as ``c``'s
        and ``e``'s; each is read, an over-read failing safe that the module's docstring names."""
        self.assertEqual(self.read(
            'module.py',
            'def f(a, b, c, d, e, g):', '    """Summary.', '', '    Args:',                           # 1
            '        a: 2.', '            .. versionadded:: 1.0.0rc1',                                # 5
            '        b: 2. .. versionadded:: 1.0.0rc2', '            Text.',                          # 7
            '        c: 2. .. versionadded:: 1.0.0rc3',                                               # 9
            '        d: 1.', '            .. versionadded:: 1.0.0rc4',                                # 10
            '        e: 2.', '            3. .. versionadded:: 1.0.0rc5', '',                         # 12
            '    Keyword Args:', '        g: (a)', '            .. versionadded:: 1.0.0rc6', '', '    """',  # 15
        ), [('module.py:6: versionadded', '1.0.0rc1'), ('module.py:7: versionadded', '1.0.0rc2'),
            ('module.py:9: versionadded', '1.0.0rc3'), ('module.py:11: versionadded', '1.0.0rc4'),
            ('module.py:13: versionadded', '1.0.0rc5'), ('module.py:17: versionadded', '1.0.0rc6')])

    def test_an_entry_s_own_line_text_holds_its_literal_block_past_the_entry(self) -> 'None':
        """napoleon indents an entry's text on a line of its own, ending in ``::``, into a literal block with the
        rest of the entry, so a directive after a blank line runs not even where shallower than the text."""
        for column in (9, 10, 11):
            with self.subTest(column=column):
                self.assertEqual(self.read('module.py', 'def e(x):', '    """Summary.', '', '    Args:', '        x:',
                                           '            Text::', '', ' ' * column + '.. versionadded:: 9.9.9',
                                           '    """'),
                                 [])

    def test_a_raise_entry_is_one_line_as_a_raises_entry_is(self) -> 'None':
        """napoleon writes a ``Raise`` entry, as a ``Raises`` one, as one line, so only its text's first line runs
        a directive."""
        self.assertEqual(self.read(
            'module.py',
            'def f():', '    """Summary.', '', '    Raise:', '        ValueError: .. versionadded:: 1.0.0rc1',  # 1
            '                .. versionadded:: 9.9.9', '    """',                                        # 6
        ), [('module.py:5: versionadded', '1.0.0rc1')])

    def test_a_code_directive_is_read_where_explicit_markup_opens(self) -> 'None':
        """A ``code-block`` directive's line going on with a paragraph, or with no space after its ``..``, opens
        no literal block, so the indented lines after it are a block quote, which runs a directive."""
        self.assertEqual(self.read('page.rst', 'Some text', '.. code-block:: rst', '',
                                   '   .. versionadded:: 1.0.0rc1'),
                         [('page.rst:4: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read('page.rst', '..code-block:: rst', '', '   .. versionadded:: 1.0.0rc2'),
                         [('page.rst:3: versionadded', '1.0.0rc2')])

    def test_a_docstring_s_first_line_going_on_past_two_backslashes_holds_both_lines(self) -> 'None':
        """A docstring's first line that goes on past a backslash twice holds both lines it goes on to, so a
        directive opening the second is that line's text."""
        self.assertEqual(self.read('module.py', 'def f():', '    """Text ' + chr(92), 'more ' + chr(92),
                                   '.. versionadded:: 9.9.9', '    """'),
                         [])

    def test_an_attribute_s_first_line_whose_delimiter_opens_no_literal_block_holds_none(self) -> 'None':
        """napoleon indents the rest of an attribute's doc under a first line ending in ``::``, but a line block's
        ``::`` is its text and opens no literal block, nor does a doctest's or a directive's own, so a directive
        after a blank line runs, in a doc-comment and in a docstring; a code block's, a comment's, a directive's
        text's or a paragraph's ``::`` still holds the rest literal."""
        self.assertEqual(self.read('module.py', '"""Module a."""', '', '#: | Text::', '#:',
                                   '#: .. versionadded:: 1.0.0rc1', 'X = 1'),
                         [('module.py:5: versionadded', '1.0.0rc1')])
        self.assertEqual(self.read(
            'module.py',
            '#: | Text', '#:', '#: .. versionadded:: 1.0.0rc2', 'A = 1', '',                    # 1
            '#: | Text::', '#:', '#:     .. versionadded:: 1.0.0rc3', 'B = 2', '',              # 6
            'C = 3', '"""| Text::', '', '.. versionadded:: 1.0.0rc4', '"""', '',                # 11
            '#: >>> x  # e.g.::', '#:', '#: .. versionadded:: 1.0.0rc5', 'D = 4', '',           # 17
            '#: .. note::', '#:', '#: .. versionadded:: 1.0.0rc6', 'E = 5', '',                 # 22
            'class F:', '    """F."""', '', '    #: | Text::', '    #:',                        # 27
            '    #: .. versionadded:: 1.0.0rc7', '    g = 1', '',                               # 32
            '#: .. code::', '#:', '#: .. versionadded:: 9.9.1', 'H = 6', '',                    # 35
            '#: .. a comment::', '#:', '#: .. versionadded:: 9.9.2', 'I = 7', '',               # 40
            '#: .. note:: Text::', '#:', '#: .. versionadded:: 9.9.3', 'J = 8', '',             # 45
            '#: Text::', '#:', '#: .. versionadded:: 9.9.4', 'K = 9',                           # 50
        ), [('module.py:3: versionadded', '1.0.0rc2'), ('module.py:8: versionadded', '1.0.0rc3'),
            ('module.py:14: versionadded', '1.0.0rc4'), ('module.py:19: versionadded', '1.0.0rc5'),
            ('module.py:24: versionadded', '1.0.0rc6'), ('module.py:32: versionadded', '1.0.0rc7')])

    def test_a_holding_directive_nested_in_one_keeps_the_blank_line_ending_its_arguments(self) -> 'None':
        """A blank line ends a nested ``rst-class``'s, ``cssclass``'s or ``py:module``'s arguments too, so its
        content past it writes nodes into the outer one's and a page's field list after them is rendered; a
        nested one with no content, or a comment only, leaves the field list the page's docinfo."""
        for head in (['.. rst-class:: x', '', '   .. rst-class:: y', '', '      Para.'],
                     ['.. rst-class:: x', '', '   .. py:module:: m1', '', '      Para.'],
                     ['.. py:module:: m2', '', '   .. rst-class:: x', '', '      Para.'],
                     ['.. rst-class:: x', '', '   .. rst-class:: y', '      z', '', '      Para.'],
                     ['.. cssclass:: x', '', '   .. cssclass:: y', '', '      Para.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc1'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc1')])
        for head in (['.. rst-class:: x', '', '   .. rst-class:: y'],
                     ['.. rst-class:: x', '', '   .. rst-class:: y', '', '      .. a comment']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 9.9.9'), [])

    def test_a_target_s_block_ends_at_a_blank_line_before_a_page_s_field_list(self) -> 'None':
        """docutils' target, named or anonymous, holds the lines indented past it up to a blank line, so a block
        quote after one ends a page's docinfo and its field list is rendered; a URL going on over an indented line
        stays the target's, leaving the field list the page's docinfo, as a comment's block does, indented by one
        space or more and going on past a blank line."""
        for head in (['.. _label:', '', '   Para.'], ['.. _label:', '   http://x', '', '   Para.'],
                     ['__ http://example.com/', '', '   Para.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc1'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc1')])
        for head in (['__ http://example.com/', '   path'], ['.. __: http://example.com/', '   path'],
                     ['.. A comment.', '', '   Para.'], ['.. A comment.', ' One space in.'],
                     ['.. A comment.', '   Its text.', '', '   More.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 9.9.9'), [])

    def test_a_module_or_a_namespace_directive_before_a_page_s_field_list_leaves_it_docinfo(self) -> 'None':
        """``module``, which the ``py`` domain runs by default, ``js:module``, and the C and C++ domains'
        ``namespace-push`` and ``namespace-pop`` write no node ``DocInfo`` stops at, so a page's field list after
        one is its docinfo; a module's content writes its nodes, as a ``py:module``'s does."""
        for head in (['.. module:: m1'], ['.. js:module:: m2'], ['.. c:namespace-push:: ns'], ['.. c:namespace-pop::'],
                     ['.. cpp:namespace-push:: ns'], ['.. cpp:namespace-pop::']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 9.9.9'), [])
        for head in (['.. module:: m3', '', '   Para.'], ['.. js:module:: m4', '', '   Para.']):
            with self.subTest(head='/'.join(head)):
                self.assertEqual(self.read('page.rst', *head, '', ':Field:', '   .. versionadded:: 1.0.0rc1'),
                                 [(f'page.rst:{len(head) + 3}: versionadded', '1.0.0rc1')])

    def test_a_docstring_s_first_line_under_an_enumerator_opening_no_item_is_a_paragraph(self) -> 'None':
        """docutils' ``is_enumerated_list_item`` reads the enumerator opening a docstring's first line, at the margin
        of the lines after it, as a paragraph's text when the line below is at its column and opens with no next
        enumerator, so a directive after it does not run; above a blank line or the next enumerator it opens an
        item, whose directive runs."""
        self.assertEqual(self.read(
            'module.py',
            '"""1. .. versionadded:: 9.9.1', 'Text.', '"""', '',                                # 1
            'def f():', '    """1. .. versionadded:: 9.9.2', '    Text.', '    """', '',         # 5
            'def g():', '    """1. .. versionadded:: 1.0.0rc1', '', '    Text.', '    """', '',  # 10
            'def h():', '    """1. .. versionadded:: 1.0.0rc2', '    2. Text.', '    """',       # 16
        ), [('module.py:11: versionadded', '1.0.0rc1'), ('module.py:17: versionadded', '1.0.0rc2')])

    def test_an_overline_on_a_docstring_s_first_line_holds_its_title(self) -> 'None':
        """A docstring's first line sits at the margin of the lines after it, so an overline there holds its title
        and underline, as at a page's margin, in a module's, a class's and a function's docstring; a directive
        after the underline runs."""
        self.assertEqual(self.read(
            'module.py',
            '"""=====', '.. versionadded:: 9.9.1', '=====', '', 'Text.', '"""', '',                 # 1
            'class A:', '    """=====', '    .. versionadded:: 9.9.2', '    =====', '    """', '',  # 8
            'def f():', '    """====', '    .. versionadded:: 9.9.3', '    ====', '',               # 14
            '    .. versionadded:: 1.0.0rc1', '    """',                                           # 19
        ), [('module.py:19: versionadded', '1.0.0rc1')])

    def test_an_attribute_s_first_line_ending_an_argument_in_its_delimiter_runs_the_rest(self) -> 'None':
        """A ``::`` ending the argument of a version directive, or of another directive running its content as reST,
        on an attribute's first line opens no literal block, so the rest napoleon indents under it is that content
        and a directive there runs, in a doc-comment and in a docstring."""
        self.assertEqual(self.read(
            'module.py',
            '#: .. versionadded:: 1.0.0rc1 ::', '#:', '#: .. versionchanged:: 1.0.0rc2', 'X = 1',  # 1
            '#: .. deprecated:: 1.0.0rc3 Text::', '#:', '#: .. versionadded:: 1.0.0rc4', 'Y = 1',  # 5
            '#: .. admonition:: Title::', '#:', '#: .. versionadded:: 1.0.0rc5', 'Z = 1',          # 9
            'W = 1', '""".. version-added:: 1.0.0rc6 ::', '', '.. versionadded:: 1.0.0rc7', '"""',  # 13
        ), [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:3: versionchanged', '1.0.0rc2'),
            ('module.py:5: deprecated', '1.0.0rc3'), ('module.py:7: versionadded', '1.0.0rc4'),
            ('module.py:11: versionadded', '1.0.0rc5'), ('module.py:14: version-added', '1.0.0rc6'),
            ('module.py:16: versionadded', '1.0.0rc7')])
        for first, name in (('.. versionchanged:: 1.0.0rc1 ::', 'versionchanged'),
                            ('.. versionremoved:: 1.0.0rc1 ::', 'versionremoved'),
                            ('.. version-changed:: 1.0.0rc1 ::', 'version-changed'),
                            ('.. version-deprecated:: 1.0.0rc1 ::', 'version-deprecated'),
                            ('.. version-removed:: 1.0.0rc1 ::', 'version-removed'), ('.. topic:: Title::', None),
                            ('.. only:: html::', None), ('.. container:: x::', None), ('.. sidebar:: Title::', None),
                            ('.. csv-table:: Title::', None)):
            with self.subTest(first=first):
                self.assertEqual(self.read('module.py', f'#: {first}', '#:', '#: .. versionadded:: 1.0.0rc2', 'X = 1'),
                                 [(f'module.py:1: {name}', '1.0.0rc1')] * (name is not None)
                                 + [('module.py:3: versionadded', '1.0.0rc2')])

    def test_an_attribute_s_first_line_s_delimiter_alone_as_an_argument_runs_the_rest(self) -> 'None':
        """A ``::`` that is all of the argument of a version directive, a ``topic`` or another directive running its
        content as reST opens no literal block either, so a directive in the rest napoleon indents under it runs;
        ``container`` makes no class of it and fails, so one under that does not."""
        self.assertEqual(self.read(
            'module.py',
            '#: .. topic:: ::', '#:', '#: .. versionadded:: 1.0.0rc1', 'X = 1',          # 1
            '#: .. sidebar:: ::', '#:', '#: .. versionadded:: 1.0.0rc2', 'Y = 2',        # 5
            '#: .. versionchanged:: ::', '#:', '#: .. versionadded:: 1.0.0rc3', 'Z = 3',  # 9
            '#: .. container:: ::', '#:', '#: .. versionadded:: 9.9.1', 'W = 4',         # 13
        ), [('module.py:3: versionadded', '1.0.0rc1'), ('module.py:7: versionadded', '1.0.0rc2'),
            ('module.py:9: versionchanged', '::'), ('module.py:11: versionadded', '1.0.0rc3')])

    def test_a_doc_comment_s_first_line_above_a_deeper_one_is_a_definition_list_s_term(self) -> 'None':
        """napoleon leaves the rest of a doc as it is when it opens deeper than a first line ending in ``::``, so a
        ``#:`` doc-comment's first line right above a deeper one is a definition list's term, as at its margin, and
        a directive in the definition runs, in a module's and a class's doc-comment; after a blank line, the deeper
        line is literal."""
        self.assertEqual(self.read(
            'module.py',
            '#: Text::', '#:    .. versionadded:: 1.0.0rc1', '#:', '#: .. versionadded:: 1.0.0rc2', 'X = 1',  # 1
            'class A:', '    """A."""', '', '    #: Text::', '    #:    .. versionadded:: 1.0.0rc3',          # 6
            '    #:', '    #: .. versionadded:: 1.0.0rc4', '    x = 1',                                     # 11
            '#: Text::', '#:', '#:    .. versionadded:: 9.9.1', 'Y = 2',                                     # 14
        ), [('module.py:2: versionadded', '1.0.0rc1'), ('module.py:4: versionadded', '1.0.0rc2'),
            ('module.py:10: versionadded', '1.0.0rc3'), ('module.py:12: versionadded', '1.0.0rc4')])

    def test_a_doc_comment_s_first_line_of_explicit_markup_holds_the_deeper_lines_right_under_it(self) -> 'None':
        """A ``#:`` doc-comment's first line sits at the doc's margin, so explicit markup there goes on on the lines
        indented past it, as its argument, and a directive on them does not run, whether ``::`` ends the markup or
        not, in a module's and a class's doc-comment; one at the margin after a blank line runs, and so does one
        right under the markup when all the lines below are deeper, as napoleon dedents them to that margin."""
        self.assertEqual(self.read(
            'module.py',
            '#: .. versionadded:: 1.0.0rc1 ::', '#:   .. versionadded:: 9.9.1', '#:',           # 1
            '#: .. versionchanged:: 1.0.0rc2', 'X = 1',                                         # 4
            '#: .. topic:: Title::', '#:   .. versionadded:: 9.9.2', '#:',                      # 6
            '#: .. versionadded:: 1.0.0rc3', 'Y = 2',                                           # 9
            '#: .. versionadded:: 1.0.0rc4', '#:   .. versionchanged:: 9.9.3', '#:', '#: Text.',  # 11
            'Z = 3', 'class A:', '    """A."""', '',                                            # 15
            '    #: .. admonition:: Title::', '    #:   .. versionadded:: 9.9.4', '    #:',       # 19
            '    #: .. versionadded:: 1.0.0rc5', '    x = 1',                                   # 22
            'class B:', '    """B."""', '', '    #: .. note:: Text',                            # 24
            '    #:    .. versionadded:: 1.0.0rc6', '    y = 1',                                # 28
        ), [('module.py:1: versionadded', '1.0.0rc1'), ('module.py:4: versionchanged', '1.0.0rc2'),
            ('module.py:9: versionadded', '1.0.0rc3'), ('module.py:11: versionadded', '1.0.0rc4'),
            ('module.py:22: versionadded', '1.0.0rc5'), ('module.py:28: versionadded', '1.0.0rc6')])

    def test_a_doc_comment_s_first_line_napoleon_splits_at_a_colon_holds_no_markup(self) -> 'None':
        """napoleon reads a ``#:`` doc-comment's first line up to a colon, a target's or a URL's, as the attribute's
        type, so the doc opens with the text after it rather than with the line's markup: a directive on the next
        line goes on with that text and does not run, as after plain text, while a deeper one right under it is a
        definition list's and runs, in a module's and a class's doc-comment."""
        for doc, expected in (
                (['.. __ http://x', '.. versionadded:: 9.9.1'], []),
                (['.. _t: http://x', '.. versionadded:: 9.9.2'], []),
                (['.. __: http://x', '.. versionadded:: 9.9.3'], []),
                (['.. __ http://x', '  .. versionadded:: 1.0.0rc1', '', '.. versionchanged:: 1.0.0rc2'],
                 [(2, 'versionadded', '1.0.0rc1'), (4, 'versionchanged', '1.0.0rc2')]),
                (['Text.', '.. versionadded:: 9.9.4'], []),
        ):
            for indent, head in (('', []), ('    ', ['class A:', '    """A."""', ''])):
                with self.subTest(doc=doc, head=head):
                    rows = [f'{indent}#: {row}' if row else f'{indent}#:' for row in doc]
                    self.assertEqual(self.read('module.py', *head, *rows, f'{indent}x = 1'),
                                     [(f'module.py:{len(head) + row}: {name}', version)
                                      for row, name, version in expected])

    def test_an_attribute_s_first_line_ending_in_a_directive_s_own_delimiter_holds_what_it_does_not_run(self) -> 'None':
        """napoleon indents the rest of an attribute's doc under a first line ending in a directive's own ``::``, as
        that directive's content, which ``note`` or ``header`` runs as reST but ``highlight`` or ``hlist`` does
        not, nor any explicit markup's block the rest goes on in with no blank line, in a doc-comment and in a
        docstring."""
        self.assertEqual(self.read(
            'module.py',
            '#: .. highlight::', '#:', '#: .. versionadded:: 9.9.1', 'A = 1',   # 1
            '#: .. highlight::', '#: .. versionadded:: 9.9.2', 'B = 2',         # 5
            'C = 3', '""".. highlight::', '', '.. versionadded:: 9.9.3', '"""',  # 8
            '#: .. hlist::', '#:', '#: .. versionadded:: 9.9.4', 'D = 4',       # 13
            '#: .. header::', '#:', '#: .. versionadded:: 1.0.0rc1', 'E = 5',   # 17
            '#: .. note::', '#: .. versionadded:: 1.0.0rc2', 'F = 6',           # 21
        ), [('module.py:19: versionadded', '1.0.0rc1'), ('module.py:22: versionadded', '1.0.0rc2')])

    def test_an_attribute_s_first_line_after_a_directive_taking_an_optional_argument_holds_it(self) -> 'None':
        """``container``, ``sidebar`` and ``csv-table`` may take an argument, so with no blank line below one alone on
        an attribute's first line, the rest napoleon indents under it is that argument up to a blank line, and a
        directive there does not run, one in the content after the blank line does; ``note`` takes none."""
        self.assertEqual(self.read(
            'module.py',
            '#: .. container::', '#: .. versionadded:: 9.9.1', 'A = 1',                                         # 1
            '#: .. sidebar::', '#: .. versionadded:: 9.9.2', '#:', '#: .. versionchanged:: 1.0.0rc1', 'B = 2',  # 4
            'C = 3', '""".. csv-table::', '.. versionadded:: 9.9.3', '"""',                                   # 9
            '#: .. note::', '#: .. versionadded:: 1.0.0rc2', 'D = 4',                                          # 13
        ), [('module.py:7: versionchanged', '1.0.0rc1'), ('module.py:14: versionadded', '1.0.0rc2')])

    def test_an_attribute_s_first_line_going_on_into_the_rest_holds_it_to_a_blank_line(self) -> 'None':
        """With no blank line between, the rest napoleon indents under an attribute's first line ending in ``::``
        goes on with a line block's text past its ``|``, or with a version directive's argument, up to a blank
        line, so a directive there does not run and one after the blank line runs, in a module's and a class's
        doc-comment and in a docstring."""
        self.assertEqual(self.read(
            'module.py',
            '#: | Text::', '#: .. versionadded:: 9.9.1', 'X = 1',                                # 1
            'class A:', '    """A."""', '', '    #: | Text::', '    #: .. versionadded:: 9.9.2',  # 4
            '    x = 1', 'B = 2', '"""| Text::', '.. versionadded:: 9.9.3', '"""',                # 9
            '#: .. versionadded:: 1.0.0rc1 ::', '#: .. versionchanged:: 9.9.4', 'C = 3',          # 14
            '#: | Text::', '#: .. versionadded:: 9.9.5', '#:', '#: .. versionchanged:: 1.0.0rc2',  # 17
            'D = 4',                                                                              # 21
        ), [('module.py:14: versionadded', '1.0.0rc1'), ('module.py:20: versionchanged', '1.0.0rc2')])

    def test_an_overline_on_a_doc_comment_s_first_line_holds_its_title(self) -> 'None':
        """A ``#:`` doc-comment's first line sits at the doc's margin, so an overline there holds its title and
        underline, and one shorter than four characters above a title it does not fit is a paragraph's text, in a
        module's and a class's doc-comment; a directive after the underline and a blank line runs."""
        self.assertEqual(self.read(
            'module.py',
            '#: =====', '#: .. versionadded:: 9.9.1', '#: =====', 'X = 1',                            # 1
            '#: ====', '#: .. versionadded:: 9.9.2', '#: ====', 'Y = 2',                              # 5
            '#: --', '#: .. versionadded:: 9.9.3', 'Z = 3',                                           # 9
            'class A:', '    """A."""', '', '    #: =====', '    #: .. versionadded:: 9.9.4',         # 12
            '    #: =====', '    x = 1',                                                              # 17
            '#: ==', '#: Ti', '#: ==', '#:', '#: .. versionadded:: 1.0.0rc1', 'W = 4',               # 19
        ), [('module.py:23: versionadded', '1.0.0rc1')])

    def test_a_string_closing_on_a_directive_s_line_ends_before_its_quotes(self) -> 'None':
        """A string's text ends where its closing quotes open, as Sphinx reads a docstring's, so a directive on the
        line they close names the version before them, in a module's, a class's, a function's or an attribute's
        docstring, a raw one or another string, whichever quotes close it; quotes on a line of their own and a
        one-line docstring's leave the version as it is."""
        for quote in ('"""', "'''"):
            with self.subTest(quote=quote):
                self.assertEqual(self.read(
                    'module.py',
                    f'{quote}Module.', '', f'.. versionadded:: 1.0.0rc1{quote}', '',                           # 1
                    'class A:', f'    {quote}Class.', '', f'    .. versionchanged:: 1.0.0rc2{quote}', '',      # 5
                    '    def f(self):', f'        {quote}Function.', '',                                       # 10
                    f'        .. deprecated:: 1.0.0rc3{quote}', '',                                          # 13
                    '    x = 1', f'    {quote}Attribute.', '', f'    .. versionremoved:: 1.0.0rc4{quote}', '',  # 15
                    'def g():', f'    r{quote}Raw.', '', f'    .. versionadded:: 1.0.0rc5{quote}', '',             # 20
                    'g(', f'    {quote}Text.', '', f'    .. versionchanged:: 1.0.0rc6{quote})', '',            # 25
                    'def h():', f'    {quote}Own line.', '', '    .. deprecated:: 1.0.0rc7', f'    {quote}', '',  # 30
                    'def k():', f'    {quote}.. versionremoved:: 1.0.0rc8{quote}',                            # 36
                ), [('module.py:3: versionadded', '1.0.0rc1'), ('module.py:8: versionchanged', '1.0.0rc2'),
                    ('module.py:13: deprecated', '1.0.0rc3'), ('module.py:18: versionremoved', '1.0.0rc4'),
                    ('module.py:23: versionadded', '1.0.0rc5'), ('module.py:28: versionchanged', '1.0.0rc6'),
                    ('module.py:33: deprecated', '1.0.0rc7'), ('module.py:37: versionremoved', '1.0.0rc8')])

    def test_a_line_of_quotes_closing_no_string_is_text(self) -> 'None':
        """Only a string's own closing quotes end its text, so a line of quotes on a page or inside a string other
        quotes close is a paragraph's text, and an enumerator above it at its column opens no item, as docutils'
        ``is_enumerated_list_item`` takes one; above a string's closing quotes alone, one does."""
        self.assertEqual(self.read('page.rst', '#. .. versionadded:: 9.9.1', '"""', '', '#. .. versionadded:: 9.9.2',
                                   "'''"), [])
        self.assertEqual(self.read(
            'module.py',
            "'''Doc.", '', '#. .. versionadded:: 9.9.3', '"""', "'''", '',    # 1
            '"""Doc.', '', '#. .. versionadded:: 1.0.0rc1', '"""',               # 7
        ), [('module.py:9: versionadded', '1.0.0rc1')])


class DirectiveTests(unittest.TestCase):
    """Each version directive in the package and on the pages names a release."""

    def setUp(self) -> 'None':
        docs()
        self.known = releases()

    def test_the_sources_hold_directives(self) -> 'None':
        """A pattern that missed every directive would leave the check below passing vacuously."""
        self.assertTrue([path for path in sources() if path.suffix == '.py' and directives(path)])
        self.assertTrue([path for path in sources() if path.suffix == '.rst' and directives(path)])

    def test_a_directive_is_named_by_its_path_from_the_root(self) -> 'None':
        """Pages and modules share names, as each ``index.rst`` and ``__init__.py`` does, so a directive is named by
        its file's path from the repository's root."""
        named = {where.split(':')[0] for path in sources() for where, _ in directives(path)}
        self.assertTrue(named)
        self.assertLessEqual(named, {path.relative_to(ROOT).as_posix() for path in sources()})

    def test_the_sources_are_every_module_and_page_at_any_depth(self) -> 'None':
        """Every module of the package and every page, as :func:`os.walk` finds them, some in a subpackage or under
        a directory of the pages."""
        walked = {pathlib.Path(root, name) for top, suffix in ((PACKAGE, '.py'), (SOURCE_DIR, '.rst'))
                  for root, _, names in os.walk(top) for name in names if name.endswith(suffix)}
        self.assertEqual(set(sources()), walked)
        self.assertTrue([path for path in walked if path.suffix == '.py' and path.parent != PACKAGE])
        self.assertTrue([path for path in walked if path.suffix == '.rst' and path.parent != SOURCE_DIR])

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
