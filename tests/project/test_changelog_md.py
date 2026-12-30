"""#147: :file:`util/changelog_md.py` generates ``CHANGELOG.md`` from the newest entry.

Each conversion rule has a test asserting both that the Markdown form arrived and
that the reStructuredText form is gone, since a rule firing in the wrong place and
one not firing at all both leave markup in a release body. Others pin which entry
is newest (the toctree's first line, not a version sort), the residual guard and
where its complaints point, and ``--check``, which is worthless if it cannot fail.

Almost every test builds its own changelog tree in a temporary directory, so they
pass on a source distribution, which ships the changelog pages and no other file
of :file:`docs/`. The few that read the real tree, :class:`RepositoryStateTests`
among them, skip on a file it leaves out, naming it.

"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import pathlib
import re
import shutil
import sys
import tempfile
import textwrap
import tomllib
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests._util_floors import skip_unless_util_latest

if TYPE_CHECKING:
    from types import ModuleType

ROOT = pathlib.Path(__file__).resolve().parents[2]

#: :file:`util/changelog_md.py`.
SCRIPT = ROOT / 'util' / 'changelog_md.py'

#: :file:`docs/source`, of which a source distribution ships only the changelog pages.
DOCS = ROOT / 'docs' / 'source'


def shipped(path: pathlib.Path) -> None:
    """Skip the caller where ``path``, which a source distribution leaves out, is absent."""
    if not path.exists():
        raise unittest.SkipTest(f'{path.relative_to(ROOT).as_posix()} is not shipped in the source distribution')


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


skip_unless_util_latest('util/changelog_md.py')
#: It writes only under its ``__main__`` guard, so loading it writes nothing.
changelog_md = load_source(SCRIPT, 'changelog_md')

#: One entry exercising every rule: a setext heading, a wrapped paragraph, ``*``
#: bullets whose text wraps, an ``:rfc:`` role, a double-backtick literal, and a
#: footnote reference with its definition.
ENTRY = """\
9.9.9 -- 2026-01-02
===================

An entry whose prose is wrapped across
two source lines, so that rule 6 has
something to collapse.

* **Added** -- JSON escaping [:rfc:`8259`], with a ``literal`` in it
  and a continuation line.
* **Fixed** -- PLIST support [1]_.

.. [1] The property list format is specified by Apple, not by an RFC.
"""

INDEX = """\
=========
Changelog
=========

Preamble.

.. toctree::
   :maxdepth: 1

   changelog/9.9.9
"""

#: An ``extlinks`` table with a slug role and a role without a caption, which
#: :data:`changelog_md.EXTLINKS` has neither of, for the paths only they reach.
WIKI = {
    'wikipedia': ('https://en.wikipedia.org/wiki/%s', '%s'),
    'raw': ('https://example.org/r/%s', None),
}


def padded_entry(*tail: str, padding: int = 60) -> str:
    """An entry whose one bullet wraps over ``padding`` source lines, then ``tail``.

    Rule 6 joins the lot onto one output line, so a construct in ``tail`` sits on a
    line of the entry far past the end of the converted body.

    """
    lines = [
        '9.9.9 -- 2026-01-02',
        '===================',
        '',
        '* **Added** -- a bullet whose prose wraps over many source lines, so that',
    ]
    lines += [f'  padding line {number} of the wrapped bullet.' for number in range(1, padding + 1)]
    lines += [f'  {line}' for line in tail]
    return '\n'.join(lines) + '\n'


class ChangelogTreeMixin(unittest.TestCase):
    """Builds a throwaway changelog tree for one test."""

    def make_tree(self, entry: str = ENTRY, index: str = INDEX, version: str = '9.9.9') -> pathlib.Path:
        """Write ``index`` and ``entry`` into a temporary tree; return the index path."""
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)

        (root / 'changelog').mkdir()
        (root / 'changelog' / f'{version}.rst').write_text(entry, encoding='utf-8')
        index_path = root / 'changelog.rst'
        index_path.write_text(index, encoding='utf-8')
        return index_path

    def convert(self, entry: str = ENTRY) -> str:
        """Convert ``entry`` as :func:`changelog_md.render` would."""
        return changelog_md.convert(entry)


class ConversionRuleTests(ChangelogTreeMixin):
    """One test per conversion rule."""

    def test_rule_1_setext_heading_becomes_atx(self) -> None:
        markdown = self.convert()

        self.assertTrue(markdown.startswith('## 9.9.9 -- 2026-01-02\n'),
                        f'expected an ATX heading first, got {markdown[:60]!r}')
        self.assertNotRegex(markdown, r'(?m)^=+$')

    def test_rule_1_a_mod_role_in_a_section_title_renders_as_a_code_span(self) -> None:
        title = ':mod:`dictdumper.json`'
        markdown = self.convert(f'\n{title}\n{"-" * len(title)}\n\nProse.\n')

        self.assertIn('### `dictdumper.json`\n', markdown)
        self.assertEqual([], changelog_md.residual(markdown))

    def test_rule_2_rfc_role_becomes_a_datatracker_link(self) -> None:
        markdown = self.convert()

        self.assertIn('[RFC 8259](https://datatracker.ietf.org/doc/html/rfc8259)', markdown)
        self.assertNotIn(':rfc:', markdown)

    def test_rule_2_rfc_anchor_titles_follow_sphinx(self) -> None:
        # As ``sphinx.roles._format_rfc_target``: the prefixes in ``_RFC_ANCHORS``
        # are titled as words, any other anchor is shown as written.
        base = 'https://datatracker.ietf.org/doc/html/rfc'
        cases = {
            '8259#section-7': f'[RFC 8259 Section 7]({base}8259#section-7)',
            '8259#section-2.1': f'[RFC 8259 Section 2.1]({base}8259#section-2.1)',
            '6275#appendix-B': f'[RFC 6275 Appendix B]({base}6275#appendix-B)',
            '793#page-5': f'[RFC 793 Page 5]({base}793#page-5)',
            '9293#introduction': f'[RFC 9293#introduction]({base}9293#introduction)',
            '9293#section': f'[RFC 9293 Section]({base}9293#section)',
            '8259': f'[RFC 8259]({base}8259)',
        }
        wrong = {target: self.convert(f':rfc:`{target}`\n').strip() for target in cases}

        self.assertEqual(wrong, cases)

    def test_rule_2_leaves_an_anchor_it_cannot_read_to_the_guard(self) -> None:
        markdown = self.convert(ENTRY + '\nSee :rfc:`8259#section 7` for more.\n')

        self.assertIn(':rfc:', markdown)
        self.assertTrue(any('role' in problem for problem in changelog_md.residual(markdown)),
                        'an unreadable anchor was neither converted nor reported')

    def test_rule_3_double_backtick_literal_becomes_a_code_span(self) -> None:
        markdown = self.convert()

        self.assertIn('`literal`', markdown)
        self.assertNotIn('``', markdown)

    def test_rule_4_star_bullets_become_dash_bullets(self) -> None:
        markdown = self.convert()

        bullets = [line for line in markdown.split('\n') if line.startswith('- ')]
        self.assertEqual(len(bullets), 2, f'expected two dash bullets, got {bullets!r}')
        self.assertNotRegex(markdown, r'(?m)^\*[ \t]')

    def test_rule_4_converts_a_bullet_at_any_indent(self) -> None:
        self.assertEqual(self.convert('* outer\n\n  * inner\n'), '- outer\n\n  - inner\n')

    def test_rule_5_footnotes_become_github_footnotes(self) -> None:
        markdown = self.convert()

        self.assertIn('[^1]', markdown)
        self.assertRegex(markdown, r'(?m)^\[\^1\]: The property list format is specified')
        self.assertNotIn('[1]_', markdown)
        self.assertNotRegex(markdown, r'(?m)^\.\. \[1\]')

    def test_rule_6_paragraphs_and_bullets_are_unwrapped(self) -> None:
        markdown = self.convert()

        self.assertIn('An entry whose prose is wrapped across two source lines, so that '
                      'rule 6 has something to collapse.', markdown)
        self.assertIn('with a `literal` in it and a continuation line.', markdown)
        # Only blank lines separate the blocks, so no line continues the one above.
        for line in markdown.split('\n'):
            if line and not line.startswith(('## ', '- ', '[^')):
                self.assertTrue(line[0].isupper(), f'{line[:50]!r} looks like a wrapped continuation line')

    def test_rule_6_ends_a_block_at_a_heading_and_at_a_footnote(self) -> None:
        self.assertEqual(self.convert('Intro\n\nSection\n-------\nText under it\nwraps.\n'),
                         'Intro\n\n### Section\nText under it wraps.\n')
        self.assertEqual(self.convert('9.9.9\n=====\nText under it\nwraps.\n'), '## 9.9.9\nText under it wraps.\n')
        self.assertEqual(self.convert('Added\n~~~~~\nText under it\nwraps.\n'), '#### Added\nText under it wraps.\n')
        self.assertEqual(self.convert('.. [1] One\n   wraps.\n.. [2] Two.\n'), '[^1]: One wraps.\n[^2]: Two.\n')

    def test_rule_1_converts_a_title_only_where_it_starts_a_block(self) -> None:
        # docutils reads a title under a line of prose as part of the paragraph, so the guard refuses it.
        markdown = self.convert('Intro\nSection\n-------\nText under it.\n')

        self.assertEqual(markdown, 'Intro Section ------- Text under it.\n')
        self.assertEqual([problem.split(': ')[1] for problem in changelog_md.residual(markdown)],
                         ['a setext underline joined into the prose above it'])

    def test_rule_1_reads_an_underline_as_docutils_does(self) -> None:
        # One punctuation character repeated, under a title that may end the entry; ``=-=-=`` is text.
        self.assertEqual(self.convert('Title\n=-=-=\n\nProse.\n'), 'Title =-=-=\n\nProse.\n')
        self.assertEqual(self.convert('Prose.\n\nFixed\n~~~~~\n'), 'Prose.\n\n#### Fixed\n')
        self.assertEqual(self.convert('Prose.\n\nA\n-\n'), 'Prose.\n\n### A\n')

    def test_rule_6_collapses_blank_runs_and_drops_a_leading_one(self) -> None:
        markdown = self.convert('\n\n9.9.9 -- 2026-01-02\n===================\n\n\n\n'
                                'One paragraph.\n\n\nAnother.\n')

        self.assertEqual(markdown, '## 9.9.9 -- 2026-01-02\n\nOne paragraph.\n\nAnother.\n')

    def test_rule_7_escapes_a_hash_quote_or_tag_opening_a_paragraph_or_a_bullet(self) -> None:
        # docutils reads each as prose; Markdown, unescaped, as a heading, a block quote or HTML.
        # An autolink is a link to both, and GitHub breaks it once escaped.
        cases = {
            '## two hashes\nwraps.\n': '\\## two hashes wraps.\n',
            '# one hash\n': '\\# one hash\n',
            '> a quote\n': '\\> a quote\n',
            '<div>\n': '\\<div>\n',
            'Intro\n\n## after a blank line\n': 'Intro\n\n\\## after a blank line\n',
            'Section\n-------\n# under its title\n': '### Section\n\\# under its title\n',
            '* ## a bullet\n': '- \\## a bullet\n',
            '* # a bullet\n': '- \\# a bullet\n',
            '* > a bullet\n': '- \\> a bullet\n',
            '* <div> a bullet\n': '- \\<div> a bullet\n',
            '<https://example.com> opens it\n': '<https://example.com> opens it\n',
            '* <mailto:a@example.com> opens it\n': '- <mailto:a@example.com> opens it\n',
            # CommonMark's scheme is 2 to 32 characters, so one letter is no autolink.
            '<a:b> x\n': '\\<a:b> x\n',
            '<ab:c> x\n': '<ab:c> x\n',
        }
        wrong = {entry: self.convert(entry) for entry in cases}

        self.assertEqual(wrong, cases)

    def test_rule_7_leaves_a_line_joined_onto_another_as_written(self) -> None:
        # Mid-line, Markdown reads each as text, and rule 6 joins a ``## `` line as docutils does.
        cases = {
            'A paragraph\n## two hashes\n': 'A paragraph ## two hashes\n',
            'A paragraph\n# one hash\n': 'A paragraph # one hash\n',
            'A paragraph\n> a quote\n': 'A paragraph > a quote\n',
            '* a bullet\n  # one hash\n': '- a bullet # one hash\n',
            '* a bullet\n  > a quote\n': '- a bullet > a quote\n',
        }
        wrong = {entry: self.convert(entry) for entry in cases}

        self.assertEqual(wrong, cases)

    def test_rule_4_opens_a_bullet_only_where_docutils_does(self) -> None:
        # docutils reads a ``*`` or ``-`` line under a paragraph's line, or deeper under a bullet's
        # or a footnote's with no blank line between, as part of it, and one shallower than its
        # block's first line as a new list item.
        cases = {
            'A paragraph line\n* continues it\n': 'A paragraph line * continues it\n',
            'A paragraph line\n- continues it\n': 'A paragraph line - continues it\n',
            '* one\n* two\n- three\n': '- one\n- two\n- three\n',
            '* one wraps\n  on\n* two\n': '- one wraps on\n- two\n',
            '* A bullet line\n  * deeper continues it\n': '- A bullet line * deeper continues it\n',
            '* A bullet line\n  - deeper continues it\n': '- A bullet line - deeper continues it\n',
            '.. [1] A note.\n* a bullet\n': '[^1]: A note.\n- a bullet\n',
            '.. [1] A note line\n   * deeper continues it\n': '[^1]: A note line * deeper continues it\n',
            '.. [1] A note line\n   - deeper continues it\n': '[^1]: A note line - deeper continues it\n',
            '* a\n\n  later para\n* b\n': '- a\n\n  later para\n- b\n',
            '* a\n\n  * b\n\n    later\n  * c\n': '- a\n\n  - b\n\n    later\n  - c\n',
            # docutils warns that explicit markup ends without a blank line here, so Sphinx's
            # ``-W`` keeps this shape out of an entry.
            '.. [1] A note.\n\n   More of it.\n* a bullet\n': '[^1]: A note.\n\n    More of it.\n- a bullet\n',
            '* outer\n\n  * inner\n* next\n': '- outer\n\n  - inner\n- next\n',
            '* outer\n\n  * inner\n* next\n  * deeper continues it\n':
                '- outer\n\n  - inner\n- next * deeper continues it\n',
            'Section\n-------\nText line\n* continues it\n': '### Section\nText line * continues it\n',
        }
        wrong = {entry: self.convert(entry) for entry in cases}

        self.assertEqual(wrong, cases)
        self.assertEqual([problem for entry in cases for problem in changelog_md.residual(self.convert(entry))], [])

    def test_rule_6_nests_a_block_at_its_bullets_text(self) -> None:
        # After a blank line, docutils nests a bullet or a paragraph at a bullet's text, and
        # Markdown nests one at that indent.
        cases = {
            '* A bullet\n\n  * nested after a blank line\n': '- A bullet\n\n  - nested after a blank line\n',
            '* One\n\n  * two in one\n\n    * three in two\n\n  * four beside two\n\n* five beside one\n':
                '- One\n\n  - two in one\n\n    - three in two\n\n  - four beside two\n\n- five beside one\n',
            '* A bullet\n\n  * nested\n  * and its sibling\n': '- A bullet\n\n  - nested\n  - and its sibling\n',
            '* A bullet\n\n  Its later paragraph\n\n  * nested after it\n':
                '- A bullet\n\n  Its later paragraph\n\n  - nested after it\n',
            '* A bullet\n\n  * # nested, rule 7 escapes it\n': '- A bullet\n\n  - \\# nested, rule 7 escapes it\n',
        }
        wrong = {entry: self.convert(entry) for entry in cases}

        self.assertEqual(wrong, cases)
        self.assertEqual([problem for entry in cases for problem in changelog_md.residual(self.convert(entry))], [])

    def test_rule_6_moves_a_footnotes_later_blocks_to_four_columns(self) -> None:
        # docutils reads each indented block as part of footnote 1 and a flush one as body text,
        # and GitHub continues a footnote only through lines indented four columns.
        cases = {
            '.. [1] A note.\n\n   More of it.\n': '[^1]: A note.\n\n    More of it.\n',
            '.. [1] A note.\n\n   More of it.\n\nAfter.\n': '[^1]: A note.\n\n    More of it.\n\nAfter.\n',
            '.. [1] A note.\n\n   More of it\n   wraps onto here.\n':
                '[^1]: A note.\n\n    More of it wraps onto here.\n',
            '.. [1] A note.\n\n     Indented five.\n': '[^1]: A note.\n\n    Indented five.\n',
            '.. [1] A note.\n\n   * a bullet\n\n     its later paragraph\n':
                '[^1]: A note.\n\n    - a bullet\n\n      its later paragraph\n',
            '.. [1] A note.\n\n   * a bullet\n\n     its later paragraph\n\n   Back in the note.\n':
                '[^1]: A note.\n\n    - a bullet\n\n      its later paragraph\n\n    Back in the note.\n',
            '.. [1] A note\n       wraps.\n\n.. [2] B\n   wraps.\n\n   Later.\n':
                '[^1]: A note wraps.\n\n[^2]: B wraps.\n\n    Later.\n',
            '.. [1] A note.\n\n   More of it.\n\n* a bullet\n\n  its later paragraph\n':
                '[^1]: A note.\n\n    More of it.\n\n- a bullet\n\n  its later paragraph\n',
        }
        wrong = {entry: self.convert(entry) for entry in cases}

        self.assertEqual(wrong, cases)
        self.assertEqual([problem for entry in cases for problem in changelog_md.residual(self.convert(entry))], [])


class NewestEntryTests(ChangelogTreeMixin):
    """Which entry counts as the current release."""

    def test_newest_is_the_toctree_head_not_a_version_sort(self) -> None:
        index = self.make_tree(index=textwrap.dedent("""\
            =========
            Changelog
            =========

            .. toctree::
               :maxdepth: 1

               changelog/1.10.0
               changelog/1.9.0
            """), version='1.10.0')
        (index.parent / 'changelog' / '1.9.0.rst').write_text(ENTRY, encoding='utf-8')

        version, entry = changelog_md.newest(index)

        # ``1.9.0`` sorts above ``1.10.0`` lexically and below it under PEP 440.
        self.assertEqual((version, entry.name), ('1.10.0', '1.10.0.rst'))

    def test_toctree_options_and_blank_lines_are_not_entries(self) -> None:
        self.assertEqual(changelog_md.read_toctree(self.make_tree()), ['changelog/9.9.9'])

    def test_an_entry_on_the_line_after_the_directive_is_read(self) -> None:
        # docutils reads a body that follows the directive line with no option or blank line.
        index = self.make_tree(index='.. toctree::\n   changelog/9.9.9\n   changelog/9.9.8\n')

        self.assertEqual(changelog_md.read_toctree(index), ['changelog/9.9.9', 'changelog/9.9.8'])

    def test_a_dedented_line_ends_the_toctree(self) -> None:
        index = self.make_tree(index=INDEX + '\nchangelog/9.9.8 is prose here, not an entry.\n\n.. note::\n\n'
                               '   changelog/9.9.7 is in the body of another directive.\n')

        self.assertEqual(changelog_md.read_toctree(index), ['changelog/9.9.9'])

    def test_explicit_title_form_is_reduced_to_the_docname(self) -> None:
        index = self.make_tree(index=INDEX.replace('   changelog/9.9.9', '   The 9.9.9 release <changelog/9.9.9>'))

        self.assertEqual(changelog_md.read_toctree(index), ['changelog/9.9.9'])

    def test_dotted_version_is_not_mistaken_for_a_file_extension(self) -> None:
        version, entry = changelog_md.newest(self.make_tree())

        self.assertEqual((version, entry.name), ('9.9.9', '9.9.9.rst'))

    def test_missing_toctree_is_an_error(self) -> None:
        index = self.make_tree(index='=========\nChangelog\n=========\n')

        with self.assertRaises(ValueError) as caught:
            changelog_md.read_toctree(index)
        self.assertEqual(str(caught.exception), f'no toctree directive in {index}')

    def test_empty_toctree_is_an_error(self) -> None:
        index = self.make_tree(index='.. toctree::\n   :maxdepth: 1\n')

        with self.assertRaises(ValueError):
            changelog_md.read_toctree(index)

    def test_toctree_head_naming_a_missing_file_is_an_error(self) -> None:
        index = self.make_tree(index=INDEX.replace('9.9.9', '9.9.8'))

        with self.assertRaises(FileNotFoundError):
            changelog_md.newest(index)


class ExtlinksRoleTests(ChangelogTreeMixin):
    """Rule 2's ``extlinks`` half, and its table pinned to ``docs/source/conf.py``."""

    def body(self, line: str) -> str:
        return self.convert(ENTRY + f'\n{line}\n')

    def test_each_configured_role_becomes_a_link(self) -> None:
        gh = 'https://github.com/JarryShaw/DictDumper'
        cases = {
            ':issue:`29`': f'[#29]({gh}/issues/29)',
            ':pr:`30`': f'[#30]({gh}/pull/30)',
            ':discussion:`31`': f'[#31]({gh}/discussions/31)',
        }
        markdown = self.body('\n\n'.join(f'See {role} here.' for role in cases))

        self.assertEqual([role for role, expected in cases.items() if f'See {expected} here.' not in markdown], [])
        self.assertEqual(changelog_md.residual(markdown), [])

    def test_an_explicit_title_is_the_text_and_the_bracket_the_target(self) -> None:
        markdown = self.body('See :issue:`the escaping bug <121>` now.')

        self.assertIn('See [the escaping bug](https://github.com/JarryShaw/DictDumper/issues/121) now.', markdown)

    def test_a_slug_argument_is_carried_into_text_and_target(self) -> None:
        self.assertEqual(changelog_md.extlink('wikipedia', 'Property_list', WIKI),
                         '[Property_list](https://en.wikipedia.org/wiki/Property_list)')
        self.assertEqual(changelog_md.extlink('wikipedia', 'Property lists <Property_list>', WIKI),
                         '[Property lists](https://en.wikipedia.org/wiki/Property_list)')

    def test_a_role_without_a_caption_is_titled_with_its_url(self) -> None:
        self.assertEqual(changelog_md.extlink('raw', '7', WIKI), '[https://example.org/r/7](https://example.org/r/7)')

    def test_markdown_metacharacters_are_escaped_in_text_and_target(self) -> None:
        # Sphinx emits HTML and needs none of this; in Markdown a ``]`` ends the
        # text early, and a space or ``)`` the destination.
        self.assertEqual(changelog_md.extlink('wikipedia', 'a [b] <Foo_(bar) baz>', WIKI),
                         r'[a \[b\]](https://en.wikipedia.org/wiki/Foo_%28bar%29%20baz)')

    def test_a_role_inside_a_wrapped_bullet_is_converted_in_place(self) -> None:
        markdown = self.convert(ENTRY.replace('continuation line.', 'see :pr:`30`.'))

        self.assertIn('see [#30](https://github.com/JarryShaw/DictDumper/pull/30).', markdown)

    def test_the_conf_py_reader_parses_without_executing(self) -> None:
        conf = pathlib.Path(tempfile.mkdtemp()) / 'conf.py'
        self.addCleanup(shutil.rmtree, conf.parent, True)
        conf.write_text("raise SystemExit('executed')\n"
                        "extlinks = {'bug': ('https://example.org/b/%s', 'bug %s')}\n", encoding='utf-8')

        self.assertEqual(changelog_md.read_extlinks(conf), {'bug': ('https://example.org/b/%s', 'bug %s')})

    def test_a_conf_py_without_a_table_reads_as_empty(self) -> None:
        conf = pathlib.Path(tempfile.mkdtemp()) / 'conf.py'
        self.addCleanup(shutil.rmtree, conf.parent, True)
        conf.write_text("import os\nproject = 'x'\nos.environ['SPHINX'] = '1'\n", encoding='utf-8')

        self.assertEqual(changelog_md.read_extlinks(conf), {})

    def test_the_conf_py_reader_finds_a_table_assigned_with_other_names(self) -> None:
        conf = pathlib.Path(tempfile.mkdtemp()) / 'conf.py'
        self.addCleanup(shutil.rmtree, conf.parent, True)
        conf.write_text("extlinks = links = {'bug': ('https://example.org/b/%s', 'bug %s')}\n", encoding='utf-8')

        self.assertEqual(changelog_md.read_extlinks(conf), {'bug': ('https://example.org/b/%s', 'bug %s')})

    def test_the_constant_has_not_drifted_from_conf_py(self) -> None:
        shipped(DOCS / 'conf.py')

        self.assertEqual(changelog_md.CONF, DOCS / 'conf.py')
        self.assertEqual(changelog_md.EXTLINKS, changelog_md.read_extlinks())

    def test_conversion_does_not_need_conf_py(self) -> None:
        with mock.patch.object(changelog_md, 'CONF', pathlib.Path('/nonexistent/conf.py')):
            markdown = self.body('See :issue:`29`.')

        self.assertIn('[#29](https://github.com/JarryShaw/DictDumper/issues/29)', markdown)
        self.assertEqual(changelog_md.residual(markdown), [])

    def test_an_unknown_role_is_still_fatal(self) -> None:
        index = self.make_tree(entry=ENTRY + '\nSee :issue:`29` and :ref:`changelog` for more.\n')

        with self.assertRaises(changelog_md.ResidualMarkupError) as error:
            changelog_md.render(index)

        self.assertIn(':ref:', str(error.exception))
        self.assertNotIn(':issue:', str(error.exception))


class PythonRoleTests(ChangelogTreeMixin):
    """Rule 2's Python-domain half: each role becomes a code span of the name Sphinx displays."""

    def body(self, line: str) -> str:
        return self.convert(ENTRY + f'\n{line}\n')

    def test_each_role_becomes_a_code_span_of_its_name(self) -> None:
        cases = {
            ':class:`dictdumper.json.JSON`': '`dictdumper.json.JSON`',
            ':exc:`dictdumper.dumper.DumperError`': '`dictdumper.dumper.DumperError`',
            ':attr:`dictdumper.dumper.Dumper.filename`': '`dictdumper.dumper.Dumper.filename`',
            ':data:`dictdumper.__version__`': '`dictdumper.__version__`',
            ':mod:`dictdumper.plist`': '`dictdumper.plist`',
            ':meth:`dictdumper.dumper.Dumper.default`': '`dictdumper.dumper.Dumper.default()`',
            ':func:`dictdumper.json.encode_string`': '`dictdumper.json.encode_string()`',
        }
        # One assertion over every role: a failing ``subTest`` can leave its
        # parent reported as passed.
        markdown = self.body('\n\n'.join(f'See {role} here.' for role in cases))

        self.assertEqual([role for role, expected in cases.items() if f'See {expected} here.' not in markdown], [])
        self.assertEqual(changelog_md.residual(markdown), [])

    def test_a_tilde_keeps_only_the_last_component(self) -> None:
        markdown = self.body(':class:`~dictdumper.json.JSON` and :meth:`~dictdumper.dumper.Dumper.default`.')

        self.assertIn('`JSON` and `default()`.', markdown)
        self.assertNotIn('dictdumper.', markdown)
        self.assertIn('`Dumper` alone.', self.body(':class:`~Dumper` alone.'))

    def test_a_leading_dot_is_dropped_from_the_name(self) -> None:
        markdown = self.body(':exc:`.DumperError`, :meth:`.Dumper.default` and :class:`~.JSON`.')

        self.assertIn('`DumperError`, `Dumper.default()` and `JSON`.', markdown)

    def test_an_explicit_title_is_shown_as_written(self) -> None:
        markdown = self.body(':meth:`Dumper.default <dictdumper.dumper.Dumper.default>`'
                             ' and :class:`JSON() <dictdumper.json.JSON>`.')

        self.assertIn('`Dumper.default` and `JSON()`.', markdown)
        self.assertNotIn('<dictdumper', markdown)

    def test_a_callable_already_ending_in_parentheses_gains_no_more(self) -> None:
        markdown = self.body(':meth:`.Dumper.default()` and :func:`!print`.')

        self.assertIn('`Dumper.default()` and `print()`.', markdown)
        self.assertNotIn('()()', markdown)

    def test_a_suppressed_link_keeps_the_rest_as_written(self) -> None:
        self.assertIn('`~dictdumper.JSON`.', self.body(':class:`!~dictdumper.JSON`.'))

    def test_the_domain_prefixed_spelling_is_converted_too(self) -> None:
        markdown = self.body(':py:class:`~dictdumper.json.JSON`.')

        self.assertIn('`JSON`.', markdown)
        self.assertNotIn(':py:', markdown)

    def test_a_role_entry_renders_without_residual_markup(self) -> None:
        index = self.make_tree(entry=ENTRY + '\n* raises :exc:`~dictdumper.dumper.DumperError`\n'
                                             '  from :meth:`.Dumper.default`.\n')

        rendered = changelog_md.render(index)

        self.assertIn('- raises `DumperError` from `Dumper.default()`.', rendered)
        self.assertNotIn(':exc:', rendered)


class ResidualMarkupTests(ChangelogTreeMixin):
    """The guard against copying through what no rule converts."""

    def _reject(self, tail: str, expected: str) -> None:
        """Assert an entry ending in ``tail`` is refused, naming ``expected``."""
        index = self.make_tree(entry=ENTRY + tail)

        with self.assertRaises(changelog_md.ResidualMarkupError) as error:
            changelog_md.render(index)

        self.assertIn(expected, str(error.exception))

    def test_an_unconvertible_directive_is_fatal(self) -> None:
        self._reject('\n.. note::\n\n   Not in the subset.\n', 'directive')

    def test_an_unconverted_role_is_fatal(self) -> None:
        self._reject('\nSee :ref:`changelog` for more.\n', 'role')

    def test_an_inline_hyperlink_reference_is_fatal(self) -> None:
        # GFM renders it as broken inline code and a stray underscore, losing the link.
        self._reject('\nSee `the RFC index <https://www.rfc-editor.org/>`_ for more.\n', 'hyperlink reference')

    def test_an_anonymous_hyperlink_reference_is_fatal(self) -> None:
        self._reject('\nSee `the RFC index <https://www.rfc-editor.org/>`__ for more.\n', 'hyperlink reference')

    def test_a_substitution_reference_is_fatal(self) -> None:
        self._reject('\nShipped in |version| of the library.\n', 'substitution')

    def test_a_field_list_is_fatal(self) -> None:
        self._reject('\n:Author: Jarry Shaw\n:Version: 9.9.9\n', 'field list')

    def test_a_line_block_is_fatal(self) -> None:
        self._reject('\n| One line\n| Another line\n', 'line block')

    def test_a_grid_table_is_fatal(self) -> None:
        self._reject('\n+----------+----------+\n| Column A | Column B |\n+==========+==========+\n'
                     '| a        | b        |\n+----------+----------+\n', 'grid table')

    def test_a_simple_table_is_fatal(self) -> None:
        self._reject('\n========  ========\nColumn A  Column B\n========  ========\na         b\n'
                     '========  ========\n', 'simple table')

    def test_an_unconverted_bullet_is_fatal(self) -> None:
        self._reject('\n*\tA tabbed bullet.\n', 'unconverted bullet')

    def test_a_setext_underline_left_on_its_own_line_is_fatal(self) -> None:
        for line in ('=' * 8, '~' * 8):
            with self.subTest(line=line[0]):
                self._reject(f'\nSome prose.\n\n{line}\n\nMore prose.\n', 'leftover setext underline')

    def test_a_sub_heading_underline_joined_into_the_prose_is_fatal(self) -> None:
        # ``^`` is outside rule 1's levels, so rule 6 joins it onto its title.
        self._reject('\nA sub heading\n^^^^^^^^^^^^^\n\nSome prose.\n', 'setext underline joined')

    def test_dash_and_tilde_sub_headings_become_atx_headings(self) -> None:
        rendered = changelog_md.render(self.make_tree(
            entry=ENTRY + '\nA section\n---------\n\nAdded\n~~~~~\n\nSome prose.\n'))

        self.assertIn('### A section', rendered)
        self.assertIn('#### Added', rendered)
        self.assertNotIn('A section ---------', rendered)
        self.assertNotIn('Added ~~~~~', rendered)

    def test_an_over_long_underline_is_fatal(self) -> None:
        # Rule 1 needs an exact-length underline; reStructuredText accepts a longer one.
        for underline in ('=' * 18, '-' * 18, '~' * 18):
            with self.subTest(underline=underline[0]):
                self._reject(f'\nA sub heading\n{underline}\n\nSome prose.\n', 'setext underline joined')

    def test_a_definition_list_is_fatal(self) -> None:
        # docutils reads a line indented under a paragraph's line as a definition, which no rule converts.
        self._reject('\nA term\n  its definition.\n', 'definition list')
        self._reject('\n.. [2] A note.\n\n   A term\n     its definition.\n', 'definition list')

    def test_an_indented_block_is_fatal(self) -> None:
        # docutils reads a block indented other than to a bullet's text or a footnote's body as a block
        # quote or a definition list, which no rule converts.
        cases = {
            'an indented paragraph': '\nA paragraph.\n\n  An indented one.\n',
            'an indented bullet under a paragraph': '\nA paragraph.\n\n  * An indented bullet.\n',
            "a paragraph deeper than a bullet's text": '\n* A bullet.\n\n    A deeper paragraph.\n',
            "a paragraph deeper than a footnote's body": '\n.. [2] A note\n   wraps.\n\n     A deeper paragraph.\n',
            'four columns under [^a]:, since only a digit label is a footnote': '\n[^a]: A note.\n\n    later\n',
            "a paragraph shallower than a footnote's first indented line":
                '\n.. [2] A note.\n\n       Later.\n\n   Shallower.\n',
            "a footnote's wrapped line deeper than its later paragraph":
                '\n.. [2] A note\n       wraps.\n\n   Later.\n',
        }
        for name, tail in cases.items():
            with self.subTest(name):
                self._reject(tail, 'block quote')

    def test_an_indented_continuation_of_a_bullet_or_a_footnote_is_not_a_leftover(self) -> None:
        cases = {
            'a wrapped bullet': '* A bullet\n  wraps onto here.\n',
            'a wrapped footnote': '.. [1] A note\n   wraps onto here.\n',
            "a footnote's later paragraph": '.. [1] A note.\n\n   More of it.\n',
            'a flush paragraph': 'A paragraph\nwraps onto here.\n',
        }
        found = {name: changelog_md.residual(self.convert(entry)) for name, entry in cases.items()}

        self.assertEqual(found, dict.fromkeys(cases, []))

    def test_the_generated_files_own_trailer_is_not_a_leftover(self) -> None:
        self.assertEqual(changelog_md.residual(changelog_md.render(self.make_tree())), [])

    def test_markup_quoted_inside_a_code_span_is_not_a_leftover(self) -> None:
        markdown = self.convert(ENTRY + '\nPyPI rejected a Sphinx-only ``:mod:`` role in ``README.rst``.\n')

        self.assertEqual(changelog_md.residual(markdown), [])

    def test_an_rfc_role_with_an_anchor_is_not_a_leftover(self) -> None:
        markdown = self.convert(ENTRY.replace(':rfc:`8259`', ':rfc:`8259#section-7`'))

        self.assertEqual(changelog_md.residual(markdown), [])

    def test_the_real_entries_are_all_within_the_subset(self) -> None:
        # The source distribution ships the entries, so this runs there too (#427).
        directory = changelog_md.INDEX.parent / 'changelog'

        found = {entry.name: changelog_md.residual(changelog_md.convert(entry.read_text(encoding='utf-8')))
                 for entry in sorted(directory.glob('*.rst'))}

        self.assertTrue(found, f'no entries under {directory}')
        self.assertEqual({name: problems for name, problems in found.items() if problems}, {})


class ComplaintLocationTests(ChangelogTreeMixin):
    """A complaint cites the entry line holding the construct, not a converted-body line."""

    def complaints(self, entry: str) -> list[str]:
        """Render ``entry``, which must be refused, and return its complaints."""
        index = self.make_tree(entry=entry)

        with self.assertRaises(changelog_md.ResidualMarkupError) as error:
            changelog_md.render(index)

        return [line.strip() for line in str(error.exception).split('\n') if line.strip().startswith('line ')]

    def cited(self, complaints: list[str]) -> list[int]:
        """The line numbers ``complaints`` point at."""
        numbers = []
        for complaint in complaints:
            found = re.match(r'line (\d+):', complaint)
            assert found is not None, f'{complaint!r} cites no line'
            numbers.append(int(found.group(1)))
        return numbers

    def test_a_block_quote_cites_its_own_line(self) -> None:
        entry = ENTRY + '\nA paragraph.\n\n  Quoted.\n\nMore prose.\n'

        number, = self.cited(self.complaints(entry))

        self.assertEqual(entry.split('\n')[number - 1], '  Quoted.')

    def test_a_cited_line_holds_the_construct_and_lies_past_the_body(self) -> None:
        entry = padded_entry('and then :term:`sys.modules` at the very end.')

        number, = self.cited(self.complaints(entry))

        self.assertIn(':term:`sys.modules`', entry.split('\n')[number - 1])
        # Counted in the converted body, the number could never reach that far.
        self.assertGreater(number, len(changelog_md.convert(entry).split('\n')))

    def test_constructs_joined_onto_one_line_keep_their_own_lines(self) -> None:
        entry = padded_entry('first :term:`sys.modules`,', 'then :envvar:`HOME`,', 'and last :ref:`dict`.')
        joined = [line for line in changelog_md.convert(entry).split('\n') if ':term:' in line]
        self.assertEqual(len(joined), 1, 'the three roles were meant to be joined')
        self.assertIn(':ref:', joined[0], 'the three roles were meant to be joined')

        numbers = self.cited(self.complaints(entry))

        self.assertEqual(len(set(numbers)), 3, f'three constructs on three source lines cited {numbers}')
        for number, role in zip(numbers, (':term:', ':envvar:', ':ref:')):
            self.assertIn(role, entry.split('\n')[number - 1], f'line {number} does not hold {role}')

    def test_a_construct_opening_a_paragraph_cites_its_own_line(self) -> None:
        entry = ENTRY + '\n:term:`sys.modules` opens a paragraph.\n'

        number, = self.cited(self.complaints(entry))

        self.assertEqual(entry.split('\n')[number - 1], ':term:`sys.modules` opens a paragraph.')

    def test_a_construct_in_a_title_cites_the_title_line(self) -> None:
        entry = ENTRY + '\nThe |version| section\n---------------------\n\nProse.\n'

        number, = self.cited(self.complaints(entry))

        self.assertEqual(entry.split('\n')[number - 1], 'The |version| section')

    def test_a_construct_closing_a_paragraph_cites_its_own_line(self) -> None:
        entry = ENTRY + '\nA paragraph that ends on |x|.\n\nThe next one.\n'

        number, = self.cited(self.complaints(entry))

        self.assertEqual(entry.split('\n')[number - 1], 'A paragraph that ends on |x|.')

    def test_complaints_arrive_in_the_entrys_order(self) -> None:
        # The patterns list the hyperlink before the substitution; a reader walks the file.
        entry = ENTRY + '\nA |substitution| reference.\n\nA `link <https://example.invalid/>`_ reference.\n'

        numbers = self.cited(self.complaints(entry))

        self.assertEqual(len(numbers), 2, 'expected one substitution and one link')
        self.assertEqual(numbers, sorted(numbers), 'complaints are out of order')
        self.assertIn('|substitution|', entry.split('\n')[numbers[0] - 1])

    def test_complaints_follow_the_line_numbers_not_their_text(self) -> None:
        complaints = changelog_md.residual('A |sub| here.\n' + '\n' * 8 + 'A `link <https://example.invalid/>`_.\n')
        self.assertEqual([complaint.split(':')[0] for complaint in complaints],
                         ['converted line 1', 'converted line 10'])

    def test_two_unreached_literals_are_two_located_complaints(self) -> None:
        # Rule 3's ``[^`]+`` cannot cross a backtick, so only the guard sees these.
        entry = padded_entry('an ``a`b`` literal,', 'and a ``c`d`` literal.')

        complaints = self.complaints(entry)
        numbers = self.cited(complaints)

        self.assertEqual(len(complaints), 2, complaints)
        self.assertIn('`` literal', complaints[0])
        self.assertIn('``a`b``', entry.split('\n')[numbers[0] - 1])
        self.assertIn('``c`d``', entry.split('\n')[numbers[1] - 1])

    def test_residual_without_a_source_map_says_which_frame_it_counted(self) -> None:
        text = ENTRY + '\nSee :ref:`changelog` for more.\n'

        unmapped = changelog_md.residual(changelog_md.convert(text))
        mapped = changelog_md.residual(*changelog_md.convert_traced(text))

        self.assertEqual(len(unmapped), 1)
        self.assertTrue(unmapped[0].startswith('converted line '), unmapped[0])
        number = int(re.match(r'converted line (\d+):', unmapped[0])[1])
        self.assertIn(':ref:`changelog`', changelog_md.convert(text).split('\n')[number - 1])
        self.assertEqual(len(mapped), 1)
        self.assertTrue(mapped[0].startswith('line '), mapped[0])


class CheckModeTests(ChangelogTreeMixin):
    """``--check`` is what a gate calls, so it has to fail when it should."""

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = changelog_md.main(list(argv))
        return status, out.getvalue(), err.getvalue()

    def test_check_passes_when_the_file_is_in_step(self) -> None:
        index = self.make_tree()
        output = index.parent / 'CHANGELOG.md'
        output.write_text(changelog_md.render(index), encoding='utf-8')

        status, stdout, _ = self.run_main('--check', '--index', str(index), '--output', str(output))

        self.assertEqual(status, 0)
        self.assertIn('in step', stdout)

    def test_check_fails_on_a_one_character_edit(self) -> None:
        index = self.make_tree()
        output = index.parent / 'CHANGELOG.md'
        output.write_text(changelog_md.render(index).replace('JSON escaping', 'JSON escapinG', 1), encoding='utf-8')

        status, _, stderr = self.run_main('--check', '--index', str(index), '--output', str(output))

        self.assertEqual(status, 1)
        self.assertIn('drifted', stderr)
        line = next(line for line in changelog_md.render(index).split('\n') if 'JSON escaping' in line)
        # A unified diff of what moved, one line of the file per line.
        self.assertIn(f'\n-{line.replace("JSON escaping", "JSON escapinG", 1)}\n+{line}\n', stderr)

    def test_check_fails_when_only_the_final_newline_differs(self) -> None:
        index = self.make_tree()
        output = index.parent / 'CHANGELOG.md'
        want = changelog_md.render(index)
        for why, have in (('lost', want[:-1]), ('doubled', want + '\n')):
            with self.subTest(newline=why):
                output.write_text(have, encoding='utf-8', newline='')

                status, _, stderr = self.run_main('--check', '--index', str(index), '--output', str(output))

                self.assertEqual(status, 1)
                self.assertIn('drifted', stderr)

    def test_check_fails_when_the_file_is_missing(self) -> None:
        index = self.make_tree()

        status, _, stderr = self.run_main('--check', '--index', str(index),
                                          '--output', str(index.parent / 'CHANGELOG.md'))

        self.assertEqual(status, 1)
        self.assertIn('drifted', stderr)

    def test_writing_then_checking_round_trips(self) -> None:
        index = self.make_tree()
        output = index.parent / 'CHANGELOG.md'

        written = self.run_main('--index', str(index), '--output', str(output))[0]
        checked = self.run_main('--check', '--index', str(index), '--output', str(output))[0]

        self.assertEqual((written, checked), (0, 0))
        self.assertEqual(output.read_text(encoding='utf-8'), changelog_md.render(index))

    def test_generated_file_ends_in_the_trailer(self) -> None:
        markdown = changelog_md.render(self.make_tree())

        self.assertTrue(markdown.endswith(f'\n---\n\nFull changelog: <{changelog_md.DOCS_URL}>\n'), markdown[-120:])


class RepositoryStateTests(unittest.TestCase):
    """Checks against the repository rather than a fixture."""

    def test_docs_url_matches_the_pyproject_changelog_url(self) -> None:
        # The trailer is the generated file's one route to the rest of the history.
        pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        declared = pyproject.get('project', {}).get('urls', {}).get('changelog')

        assert declared is not None, 'pyproject.toml declares no [project.urls].changelog'
        self.assertEqual(changelog_md.DOCS_URL, declared)

    def test_docs_url_matches_the_readme_release_notes_link(self) -> None:
        # README.md is PyPI's project description, so its link is read away from the repository too.
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        linked = re.search(r'(?m)^Release notes are [^\[\n]*\[[^\]\n]+\]\(([^)\s]+)\)', readme)

        assert linked is not None, 'README.md has no release-notes link'
        self.assertEqual(changelog_md.DOCS_URL, linked.group(1))

    def test_committed_changelog_is_in_step_with_the_newest_entry(self) -> None:
        shipped(changelog_md.INDEX)

        self.assertTrue(changelog_md.OUTPUT.is_file(), f'{changelog_md.OUTPUT} is missing')
        self.assertEqual(changelog_md.OUTPUT.read_text(encoding='utf-8'), changelog_md.render(),
                         'CHANGELOG.md is stale; regenerate it with util/changelog_md.py')

    def test_the_source_distribution_ships_the_changelog(self) -> None:
        manifest = ROOT / 'MANIFEST.in'
        if not manifest.is_file():
            self.skipTest(f'{manifest} is absent')

        text = manifest.read_text(encoding='utf-8')
        self.assertRegex(text, r'(?m)^include CHANGELOG\.md$')
        # CHANGELOG.md holds the newest release; the pages hold every release (#427).
        self.assertRegex(text, r'(?m)^recursive-include docs/source/changelog \*\.rst$')

    def test_the_root_toctree_lists_the_changelog(self) -> None:
        index = DOCS / 'index.rst'
        shipped(index)

        self.assertRegex(index.read_text(encoding='utf-8'), r'(?m)^\.\. toctree::\n(?:   :.*\n)*\n   changelog\n')
        # The tests reading the page skip without it, so a checkout missing it fails here.
        self.assertTrue(changelog_md.INDEX.is_file(), f'{changelog_md.INDEX.relative_to(ROOT)} is missing')

    def test_index_summary_bullets_track_each_pages_own_heading(self) -> None:
        # The summary repeats each page's version and date by hand, so a page added
        # without a bullet, or a bullet whose date disagrees, goes red here.
        shipped(changelog_md.INDEX)

        toctree = changelog_md.read_toctree(changelog_md.INDEX)
        bullets = re.findall(r'(?m)^\* \*\*([^*]+)\*\* \(([^)]+)\)',
                             changelog_md.INDEX.read_text(encoding='utf-8'))

        self.assertEqual([entry.rsplit('/', 1)[-1] for entry in toctree], [version for version, _ in bullets],
                         'the summary bullets miss an entry, carry an extra one, or are out of toctree order')
        headings = {}
        for entry, (version, _) in zip(toctree, bullets):
            heading = (changelog_md.INDEX.parent / f'{entry}.rst').read_text(encoding='utf-8').split('\n', 1)[0]
            headings[version] = heading.partition(' -- ')[2]
        self.assertEqual(dict(bullets), headings)

    def test_every_page_is_in_the_toctree(self) -> None:
        shipped(changelog_md.INDEX)
        directory = changelog_md.INDEX.parent / 'changelog'

        pages = {f'changelog/{entry.stem}' for entry in directory.glob('*.rst')}

        self.assertEqual(pages, set(changelog_md.read_toctree(changelog_md.INDEX)))


if __name__ == '__main__':
    unittest.main()
