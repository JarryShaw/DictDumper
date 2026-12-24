# -*- coding: utf-8 -*-
"""#433: ``make isort`` reorders nothing, on any line of its recipe.

Lint runs no isort, so an import ``make isort`` would move fails here instead. Each
recipe line of the :file:`Makefile`'s ``isort:`` target runs as ``python -m isort
--check-only`` with that line's own flags and paths, read from the Makefile and
expanded as bash expands them (:func:`arguments`), so the check cannot drift from the
target. Ported from PyPCAPKit's :file:`tests/project/test_isort_clean.py`, which keeps
the flags as literals beside the Makefile instead. Unlike PyPCAPKit's, it sets no isort
floor: every release from 5.13.2 to 9.0.2 that runs as ``python -m isort``, which 9.0.0
does not, gives this tree the same verdict (#433).

The fault cases: each line's command fails on a module whose imports it would
reorder, and :class:`TestTheRecipeReader` fails a line it cannot expand rather than
run something else.

isort is in the ``test`` extra, which every pytest job installs, so nothing gates the
check: without isort it fails. The source distribution ships no :file:`Makefile`, so
there it skips.

"""

from __future__ import annotations

import glob
import pathlib
import re
import subprocess  # nosec: B404 # runs isort, with arguments read from the Makefile
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MAKEFILE = ROOT / 'Makefile'
#: The target whose recipe lines are checked.
TARGET = 'isort'
#: How each of its lines starts: the prefix CI empties with ``RUN=``, then isort.
COMMAND = '$(RUN) isort '

#: One shell word: quoted and bare runs, with no space between them.
WORD = re.compile(r'''(?:'[^']*'|"[^"]*"|[^\s'"])+''')
#: Words separated by spaces, and nothing else, such as an unbalanced quote.
WORDS = re.compile(rf'\s*(?:{WORD.pattern}(?:\s+|$))*')
#: One run of a word: single-quoted, double-quoted or bare, by group.
RUN = re.compile(r''''([^']*)'|"([^"]*)"|([^'"]+)''')
#: What a bare run may not hold: expansion and shell syntax :func:`arguments` does not
#: perform. A double-quoted run may not hold ``$``, a backquote or a backslash.
UNEXPANDED = re.compile(r'[$`\\;&|<>(){}~#]')
#: The characters bash expands a bare word's pathname by.
GLOB = re.compile(r'[*?[]')


def recipe(text: 'str', target: 'str') -> 'list[tuple[int, str]]':
    """The recipe lines of ``target`` in Makefile ``text``, numbered from 1, without their tab.

    A recipe line starts with a tab and follows the ``target:`` line, another recipe
    line, a blank line or a comment, which make reads past; the first other line ends
    the recipe. ``target:`` must be the whole line, so neither a ``.PHONY`` line nor a
    target with prerequisites is taken for it.

    """
    found = []  # type: list[tuple[int, str]]
    inside = False
    for number, line in enumerate(text.splitlines(), start=1):
        if line == f'{target}:':
            inside = True
        elif inside and line.startswith('\t'):
            found.append((number, line[1:]))
        elif inside and line.strip() and not line.lstrip().startswith('#'):
            break
    return found


def arguments(line: 'str', root: 'pathlib.Path' = ROOT) -> 'list[str]':
    """isort's arguments on recipe ``line``, unquoted, each glob expanded as bash expands
    it under ``root``: sorted, without dot files. Fails on what it does not expand.

    """
    if not line.startswith(COMMAND):
        raise AssertionError(f'{line!r} does not start with {COMMAND!r}, the command this test runs')
    rest = line[len(COMMAND):]
    if WORDS.fullmatch(rest) is None:
        raise AssertionError(f'{line!r} does not split into shell words, as an unbalanced quote does not')

    found = []  # type: list[str]
    for word in WORD.findall(rest):
        runs = [(match.lastindex, match.group(match.lastindex or 0)) for match in RUN.finditer(word)]
        if any((kind == 3 and UNEXPANDED.search(text)) or (kind == 2 and re.search(r'[$`\\]', text))
               for kind, text in runs):
            raise AssertionError(f'{word!r} needs expanding that this test does not do, so it cannot run '
                                 f'{line!r} as make does')
        if not any(kind == 3 and GLOB.search(text) for kind, text in runs):
            found.append(''.join(text for _, text in runs))
            continue
        if len(runs) > 1:
            raise AssertionError(f'{word!r} quotes part of a glob, which this test does not expand')
        matches = sorted(glob.glob(word, root_dir=root))
        if not matches:
            raise AssertionError(f'{word!r} matches nothing under {root}, so bash would pass it to isort as it is')
        found.extend(matches)
    return found


def check(line: 'str', *extra: 'str') -> 'subprocess.CompletedProcess[str]':
    """Recipe ``line`` as ``python -m isort --check-only``, from the root as make runs it, ``extra`` appended."""
    return subprocess.run([sys.executable, '-m', 'isort', '--check-only', *arguments(line), *extra],  # nosec: B603
                          cwd=ROOT, capture_output=True, text=True, check=False)


class TestIsortIsCleanOnEveryLine(unittest.TestCase):
    """``make isort`` changes nothing on a clean checkout, on any line of its recipe."""

    def setUp(self) -> None:
        if not MAKEFILE.is_file():
            self.skipTest('Makefile is not shipped in the source distribution')
        self.lines = recipe(MAKEFILE.read_text(encoding='utf-8'), TARGET)
        self.assertTrue(self.lines, f'{MAKEFILE.name} has no {TARGET}: target with a recipe')

    def test_check_only_is_clean_on_every_line(self) -> None:
        for number, line in self.lines:
            with self.subTest(makefile_line=number):
                result = check(line)
                self.assertEqual(result.returncode, 0, f'`make isort` would change files, at Makefile:{number}; '
                                                       f'run it and commit the result:\n{result.stdout}{result.stderr}')

    def test_each_line_rejects_an_unsorted_import(self) -> None:
        """The fault case: each line's own command fails on a module whose imports it would reorder."""
        with tempfile.TemporaryDirectory(prefix='dictdumper-433-') as tmp:
            module = pathlib.Path(tmp) / 'unsorted.py'
            module.write_text('import sys\nimport os\n', encoding='utf-8')
            for number, line in self.lines:
                with self.subTest(makefile_line=number):
                    result = check(line, str(module))
                    self.assertEqual(result.returncode, 1, f'{result.stdout}{result.stderr}')
                    self.assertIn(f'{module} Imports are incorrectly sorted', result.stdout + result.stderr)


class TestTheRecipeReader(unittest.TestCase):
    """:func:`recipe` and :func:`arguments` read a line as make and bash do, or fail."""

    def test_it_reads_past_blank_lines_and_comments_to_the_next_line_that_is_not_a_recipe(self) -> None:
        text = 'isort:\n\t$(RUN) isort a\n\n# a note\n\t$(RUN) isort b\nVAR = 1\n\t$(RUN) isort c\n'
        self.assertEqual(recipe(text, 'isort'), [(2, '$(RUN) isort a'), (5, '$(RUN) isort b')])

    def test_a_phony_line_or_a_target_with_prerequisites_is_not_the_target(self) -> None:
        self.assertEqual(recipe('.PHONY: isort\nisort: setup\n\t$(RUN) isort a\n', 'isort'), [])

    def test_quotes_are_removed_and_globs_expanded_without_dot_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix='dictdumper-433-') as tmp:
            root = pathlib.Path(tmp)
            (root / 'util').mkdir()
            for name in ('b.py', 'a.py', '.c.py', 'd.txt'):
                (root / 'util' / name).write_text('', encoding='utf-8')
            line = """$(RUN) isort -l100 --skip-glob '**/__init__.py' "x y" util/*.py"""
            self.assertEqual(arguments(line, root),
                             ['-l100', '--skip-glob', '**/__init__.py', 'x y', 'util/a.py', 'util/b.py'])

    def test_a_line_it_cannot_expand_fails(self) -> None:
        """The fault case: each of these would run something other than what make runs."""
        expand = 'needs expanding that this test does not do'
        for line, reason in (('$(RUN) isort $(SOURCES)', expand), ('$(RUN) isort a; isort b', expand),
                             ("$(RUN) isort 'a", 'does not split into shell words'),
                             ('@$(RUN) isort a', "does not start with '$(RUN) isort '"),
                             ('$(RUN) isort nosuchdir/*.py', 'matches nothing under'),
                             ('$(RUN) isort "$$HOME"', expand),
                             ("$(RUN) isort 'util'/*.py", 'quotes part of a glob'),
                             ('$(RUN) isort {dictdumper,util}', expand), ('$(RUN) isort ~/a.py', expand)):
            with self.subTest(line=line):
                with self.assertRaisesRegex(AssertionError, re.escape(reason)):
                    arguments(line)


if __name__ == '__main__':
    unittest.main()
