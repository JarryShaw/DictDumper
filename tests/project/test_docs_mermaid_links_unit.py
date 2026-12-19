# -*- coding: utf-8 -*-
"""#228: each ``click`` link in a Mermaid diagram targets the entry of an indexed ``auto…`` directive.

A Mermaid node links to an API entry with a ``click``. Sphinx's ``-n`` checks a
cross-reference role, but a ``click`` target reaches the page as raw text, so nothing
else checks it.

* :class:`ClickTargetTests` -- each ``click`` under :file:`docs/source/` is a link,
  ``href "<page>.html#<anchor>"`` relative to its page, naming a document there, and
  ``<anchor>`` is the name an indexed ``auto…`` directive on that document is written
  with, a bare name nested under a class or exception directive taking that
  directive's full name as its prefix: the ``id`` the HTML builder gives that entry,
  for a directive written by its full name or nested by its bare one. The check knows
  only the entries a directive names, so a click to a member needs the member's own
  directive, and one to a member only ``:members:`` writes is a fault. A callback is a
  fault, since ``securityLevel: 'strict'`` drops it.

The source distribution ships only the changelog pages of :file:`docs/`, so there
these skip.

"""

from __future__ import annotations

import pathlib
import posixpath
import re
import tempfile
import unittest

from tests.project.test_docs_diagram_sources_unit import SOURCE_DIR, docs

#: A ``mermaid`` directive, capturing its indent.
MERMAID = re.compile(r'^(?P<indent>\s*)\.\. +mermaid::\s*$')
#: An autodoc directive that writes an entry, capturing its indent, its kind and the name it is given.
AUTODOC = re.compile(r'^(?P<indent>\s*)\.\. +auto(?P<kind>class|exception|function|decorator|data|method|attribute'
                     r'|property):: +(?P<name>\S+)\s*$')
#: The kinds whose bare-named nested directives document their members.
SCOPES = ('class', 'exception')
#: The options that keep a directive's entry out of the index, and so without an ``id``.
NO_INDEX = (':no-index:', ':noindex:')
#: A ``click`` statement, capturing its node and the rest.
CLICK = re.compile(r'^click\s+(?P<node>\S+)\s+(?P<rest>.*)$')
#: A ``click`` link, capturing its target; a tooltip and a link target may follow.
LINK = re.compile(r'^(?:href\s+)?"(?P<target>[^"]*)"(?:\s+"[^"]*")?(?:\s+_(?:self|blank|parent|top))?$')


def _body(lines: 'list[str]', index: 'int', indent: 'int') -> 'list[str]':
    """The lines after ``lines[index]`` up to the first non-blank one indented no deeper than ``indent``."""
    body = []  # type: list[str]
    for line in lines[index + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return body


def diagrams(text: 'str') -> 'list[list[str]]':
    """The statements of each ``mermaid`` directive in ``text``, stripped, blank lines dropped."""
    lines = text.splitlines()
    return [[line.strip() for line in _body(lines, index, len(match['indent'])) if line.strip()]
            for index, line in enumerate(lines) if (match := MERMAID.match(line)) is not None]


def anchors(text: 'str') -> 'set[str]':
    """The name each indexed autodoc directive in ``text`` is written with.

    A bare name nested under a class or exception directive takes that directive's
    full name as its prefix, so each is the ``id`` the Python domain gives the entry
    of a directive written by its full name or nested by its bare one. A member only
    ``:members:`` writes is not among them.

    """
    lines, found = text.splitlines(), set()  # type: list[str], set[str]
    scopes = []  # type: list[tuple[int, str]]
    for index, line in enumerate(lines):
        indent = len(line) - len(line.lstrip())
        while line.strip() and scopes and scopes[-1][0] >= indent:
            scopes.pop()
        match = AUTODOC.match(line)
        if match is None:
            continue
        name = match['name'] if '.' in match['name'] or not scopes else f'{scopes[-1][1]}.{match["name"]}'
        if match['kind'] in SCOPES:
            scopes.append((indent, name))
        options = []  # type: list[str]
        for option in (body.strip() for body in _body(lines, index, indent)):
            if not option.startswith(':'):
                break
            options.append(option.split()[0])
        if not any(option in NO_INDEX for option in options):
            found.add(name)
    return found


def faults(page: 'pathlib.Path', root: 'pathlib.Path') -> 'list[str]':
    """Each ``click`` in a diagram on ``page`` that is no link to an entry a document under ``root`` writes."""
    found = []  # type: list[str]
    docname = page.relative_to(root).with_suffix('').as_posix()
    for statements in diagrams(page.read_text(encoding='utf-8')):
        for statement in statements:
            click = CLICK.match(statement)
            if click is None:
                continue
            where = f'{docname}: click {click["node"]}'
            link = LINK.match(click['rest'])
            if link is None:
                found.append(f"{where}: not a link, and securityLevel 'strict' drops a callback")
                continue
            target = link['target']
            href, _, anchor = target.partition('#')
            if href.startswith('/') or ':' in href or not href.endswith('.html') or not anchor:
                found.append(f'{where}: {target} is not <page>.html#<anchor> relative to its page')
                continue
            doc = posixpath.normpath(posixpath.join(posixpath.dirname(docname), href.removesuffix('.html')))
            source = root / f'{doc}.rst'
            if doc.startswith('..') or not source.is_file():
                found.append(f'{where}: {target} names no document under {root.name}/')
            elif anchor not in anchors(source.read_text(encoding='utf-8')):
                found.append(f'{where}: {target} names no indexed entry a directive on {doc}.rst names')
    return found


class ClickTargetTests(unittest.TestCase):
    """Each ``click`` target is an entry the HTML build writes."""

    def setUp(self) -> 'None':
        docs()
        self.pages = sorted(SOURCE_DIR.rglob('*.rst'))

    def test_every_link_names_an_entry_the_build_writes(self) -> 'None':
        """A target the build does not write leaves its node a dead link, and ``-n`` does not see it."""
        self.assertEqual([fault for page in self.pages for fault in faults(page, SOURCE_DIR)], [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A callback, an absolute target, a missing document, a missing entry, an unindexed one, a member
        clicked by its bare name and one only ``:members:`` writes are each named."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch) / 'source'
            (root / 'sub').mkdir(parents=True)
            (root / 'api.rst').write_text('.. autoclass:: pkg.mod.Cls\n'
                                          '   :members:\n'
                                          '\n'
                                          '   .. autoattribute:: pkg.mod.Cls.attr\n'
                                          '   .. automethod:: meth\n'
                                          '\n'
                                          '.. autoclass:: pkg.mod.Hidden\n'
                                          '   :members:\n'
                                          '   :no-index:\n', encoding='utf-8')
            (root / 'sub' / 'page.rst').write_text('click A href "../api.html#pkg.mod.Cls"\n'
                                                   '\n'
                                                   '.. mermaid::\n'
                                                   '\n'
                                                   '   flowchart TD\n'
                                                   '       click A href "../api.html#pkg.mod.Cls"\n'
                                                   '       click B "../api.html#pkg.mod.Cls.attr" "tooltip" _self\n'
                                                   '       click C callback\n'
                                                   '       click D href "/api.html#pkg.mod.Cls"\n'
                                                   '       click E href "https://example.com/api.html#pkg.mod.Cls"\n'
                                                   '       click F href "../api.html"\n'
                                                   '       click G href "gone.html#pkg.mod.Cls"\n'
                                                   '       click H href "../../api.html#pkg.mod.Cls"\n'
                                                   '       click I href "../api.html#pkg.mod.Gone"\n'
                                                   '       click J href "../api.html#pkg.mod.Hidden"\n'
                                                   '       click L href "../api.html#meth"\n'
                                                   '       click M href "../api.html#pkg.mod.Cls.meth"\n'
                                                   '       click N href "../api.html#pkg.mod.Cls.other"\n'
                                                   '\n'
                                                   'click K href "../api.html#pkg.mod.Gone"\n', encoding='utf-8')
            self.assertEqual(faults(root / 'sub' / 'page.rst', root), [
                "sub/page: click C: not a link, and securityLevel 'strict' drops a callback",
                'sub/page: click D: /api.html#pkg.mod.Cls is not <page>.html#<anchor> relative to its page',
                'sub/page: click E: https://example.com/api.html#pkg.mod.Cls'
                ' is not <page>.html#<anchor> relative to its page',
                'sub/page: click F: ../api.html is not <page>.html#<anchor> relative to its page',
                'sub/page: click G: gone.html#pkg.mod.Cls names no document under source/',
                'sub/page: click H: ../../api.html#pkg.mod.Cls names no document under source/',
                'sub/page: click I: ../api.html#pkg.mod.Gone names no indexed entry a directive on api.rst names',
                'sub/page: click J: ../api.html#pkg.mod.Hidden names no indexed entry a directive on api.rst names',
                'sub/page: click L: ../api.html#meth names no indexed entry a directive on api.rst names',
                'sub/page: click N: ../api.html#pkg.mod.Cls.other names no indexed entry a directive on api.rst names',
            ])


if __name__ == '__main__':
    unittest.main()
