# -*- coding: utf-8 -*-
"""Which Unit Tests job installs the dependency each ``skipUnless`` gate asks for (#238).

A test gated on an optional dependency that no job installs does not fail: it
skips, and pytest as CI runs it names neither the count nor the reason, so the job
stays green with the test run nowhere. :mod:`tests.project.test_dependency_gates`
fails instead, from a chain derived link by link:

1. **What is gated**, from :func:`gated_scopes`: an :mod:`ast` pass over every
   ``test_*.py`` for ``skipUnless`` decorators, on classes, their methods and
   module-level functions, called as an attribute, as ``unittest.case.skipUnless``
   too, through a ``getattr`` of a name it spells, or by a name bound only to it,
   as ``from unittest import skipUnless as su`` and ``su = unittest.skipUnless``
   do. ``skipUnless`` reached any other way by a name this scan sees is refused,
   naming its line: through ``functools.partial``, called in place of ``@``,
   returned by a helper, on a nested ``def``, by such a name as an attribute of
   what holds it, as ``@H.s(...)`` after ``class H: s = unittest.skipUnless``, or
   anywhere in a module of ``tests`` pytest does not collect, since a gate made so
   is read nowhere. A decorator names a flag bare,
   ``HAS_JINJA2``, or through its module, ``_workflows.HAS_YAML``, resolved through
   that import; or it probes inline, ``find_spec('furo') is not None``, a gate named
   by its source text. Its condition is read first or as ``condition=``, and one
   passed through ``*`` or ``**`` is refused. An ``or`` of probes needs one side
   (:func:`flag_alternatives`).
2. **What a flag requires**, from :func:`flag_requirements`: the modules its
   definition probes with ``find_spec`` or ``import_module``, called as an
   attribute, by its name, or by another name every binding of which in the module
   binds one, as ``from importlib.util import find_spec as fs`` and ``fs =
   importlib.util.find_spec`` do, with the module passed first or as ``name=``, or
   through a helper's parameter, bound to the argument the call passes it, by
   position or keyword, else to its default, read in the module where Python
   evaluates it. A helper's free names and the helpers it calls resolve in the
   module, never in its caller, as Python resolves them. A name holds a string, or a
   tuple of them, only through its one binding in its scope, a plain assignment or a
   ``for`` loop: bound twice, or any other way, rebound where no binding of it is
   written, as by a ``global``, an attribute, ``globals()``, an ``exec``, an
   ``import *`` or a :mod:`unittest.mock` patch of the module (one naming its
   attribute, only that name, unless given an owner :func:`_patched` cannot tell
   from the module), the module named by a string, one built from
   ``__name__`` by ``+``, an f-string, ``str.format``, ``%`` or ``str.join``, of any
   width and of a precision no shorter than its last part, since its full name is
   not known here, or one this scan cannot spell (given ``patch.dict``, only a
   constant or one so built), its ``sys.modules`` entry, an import of itself or an
   owner :func:`_patched` cannot tell from itself, or bound by a scope around the
   gate, it holds nothing, since which binding a probe sees is not followed. A flag
   is read through its one binding as well. A call of a ``def``, ``class`` or
   ``lambda`` this scan does not follow as a helper cannot be read, under a negation
   too. A probe under a ``not``, compared ``is None`` or ``== None``, or tested
   ``in`` a one-element container of :data:`None`, as ``x in (None,)`` and ``None in
   [x]`` are, asks for the module's absence and requires nothing; ``is not None``,
   ``!= None`` and ``not in`` are the plain probe, and a ``not`` over a comparison
   negates it again; ``import_module`` raises where its module is absent rather
   than return :data:`None`, so a probe through it reads as needing the module,
   but in a helper's ``try`` each of whose handlers that may catch the
   :exc:`ImportError` ends the helper falsy, by a falsy return or by running off
   its end, it reads as ``find_spec`` does. A
   container holding anything beside :data:`None` is no
   comparison with it. Which way any other comparison turns a probe is not read, as
   ``x is False`` negates a :class:`bool` and ``x is True`` does not, so a probe in
   one reads as needed. An ``and`` or ``or`` compared with :data:`None` is whichever
   operand settles it, perhaps a false :class:`bool`, so its operands read either
   way, unless it is :data:`None` wherever false, as an ``and`` of probes is. A
   helper's body reads under the polarity of its call, so ``not g()`` requires
   ``furo`` where ``g`` returns ``find_spec('furo') is None``. An early-out guard in
   a helper, ``if T:`` over a body every way through which ends in a falsy return,
   as ``return False`` or a bare ``return`` does, reads as ``not T``, so a helper
   opening with ``if find_spec('furo') is None: return False`` requires ``furo``.
   Under a negated call, or one compared with :data:`None`, which a ``return False``
   does not end, a guard is no early-out, and the test of every ``if``, ``while``
   and ``case`` guard there, and a ``match`` subject, reads either way; called
   plain, so does a test over an arm that may never be the helper's true way, one
   raising, leaving by ``break`` or ``continue``, returning a value other than a
   true constant or one built of probes the way to it cannot have settled, as
   ``bool(0)``, or running on into such a way or off the helper's end; so do a
   conditional expression's test, an ``if`` whose arms bind a name the helper
   reads, and the value bound to such a name, since which way they turn its result
   is not followed.
   A flag defined in another module resolves through the import. A gate with a probe
   whose module this scan cannot read, needed or asked to be absent, alone or beside
   probes it can, still gates, on nothing it can name, so
   :mod:`tests.project.test_dependency_gates` refuses it rather than reading it as
   requiring nothing, or as requiring only the rest.
3. **Which jobs reach it and what they install**, from :func:`pytest_jobs`: each
   job of :data:`WORKFLOW` that runs pytest, with the extras of its install line and
   the paths it selects, the project pins :mod:`tests._pins` prints among them.

:data:`MODULE_PROVIDERS` is the one hand-written link, since an import name and the
distribution shipping it differ (``yaml`` is PyYAML's); which extra carries a
distribution is read from :file:`pyproject.toml`. A ``skipIf``, a
``pytest.mark.skipif``, a skip raised in a test's body or in ``setUpClass``, and a
``skipUnless`` reached by a name this scan does not see, through a ``getattr`` of
one it cannot spell or reached any way but called, as through ``map``, a getter it
does not read, as ``__getattribute__`` and ``inspect.getattr_static`` are, a
namespace, as ``vars(H)['s']`` and ``globals()`` are, or a name another module binds
to it, imported from that module or off it or a class of it, as ``from
tests.test_x import su`` is, are invisible here, so a dependency gate is written as
a ``skipUnless`` step 1 reads.
Environment markers are not evaluated: an extra counts as installing everything it
lists.

A :mod:`unittest.mock` patch of the module that this scan does not see reads as
patching nothing, and these are known (#319):

- a patch or store another module makes on this one, run by an import of it, as
  ``t.N = ...`` after ``import tests.test_read as t`` in a module of ``tests``,
  or by a call of a function of one, whatever its name; and a patcher such a
  function returns, as ``def mk(): return mock.patch.object`` does, or that a
  name of one holds only as what a call there returns, an attribute of which is
  called here;
- a name of a module of this repository imported here and reached any way but
  called, as passed to a function that calls it;
- a store another module makes on a third, as ``os.path.m = ...`` in a module of
  ``tests`` where this one patches an owner off ``os.path.m`` or a string target
  through it, as ``'os.path.m.N'``, or into a namespace it holds, as
  ``ns = os.path.__dict__`` does, that this one writes by item;
- an owner a module outside this repository holds or computes, as through its
  module ``__getattr__``, since anything off such a module reads as not this one;
- an object off an import, or a name bound only to one, that a call given it here
  changes by item or by a method, as ``put(other.R)`` setting ``other.R['m']``,
  which a helper then returns, since such a name is taken for no container;
- a module of this repository with this one's last name but not this one, as
  ``tests/project/test_read.py`` beside ``tests/test_read.py``, a string target
  through which, as ``'tests.project.test_read.m.N'``, reads the rest off this one;
- an entry of ``sys.modules`` a module of this repository sets that an import
  here then finds, where no module on the way to that import, nor one those
  import by name, ``import_module``, ``pkgutil.resolve_name`` or
  ``runpy.run_module``, runs it: as where this module runs it itself, by
  ``import tests.third`` setting ``sys.modules['tests.other']`` before ``import
  tests.other`` too, or another runs it by path, as ``runpy.run_path`` or
  ``importlib.util.spec_from_file_location`` does, or through a string mock
  target, since only imports on the way are followed.

"""

from __future__ import annotations

import ast
import copy
import functools
import keyword
import re
import string
import weakref
from typing import TYPE_CHECKING, NamedTuple

from tests import _pins
from tests._workflows import ROOT, WORKFLOWS

if TYPE_CHECKING:
    import pathlib
    from typing import Any, Callable, Iterable, Iterator, Optional, Union

__all__ = [
    'TESTS', 'WORKFLOW', 'PYPROJECT', 'INSTALL', 'SELECTED', 'IGNORED', 'CORE', 'MODULE_PROVIDERS',
    'NON_DISTRIBUTION_FLAGS', 'DEPENDENCY_GATE_EXCLUSIONS',
    'Requirement', 'Gate', 'Job', 'Gap', 'Exclusion',
    'requirement_key', 'provided_by', 'declared_requirements', 'extras_providing',
    'gated_scopes', 'module_gates', 'flag_requirements', 'module_flag_requirements',
    'module_inline_requirements', 'flag_alternatives', 'module_flag_alternatives',
    'job_sections', 'pytest_jobs', 'job_reaches', 'dependency_gate_gaps', 'describe_gap',
]

#: The tests, whose ``test_*.py`` modules :func:`gated_scopes` scans.
TESTS = ROOT / 'tests'
#: The workflow holding every job that runs pytest; no other workflow runs it.
WORKFLOW = WORKFLOWS / 'unit-tests.yml'
#: Where the extras are declared.
PYPROJECT = ROOT / 'pyproject.toml'
#: An install of this project with extras, the group: the checkout's editable
#: ``-e '.[...]'``, or the extracted sdist's ``"$RUNNER_TEMP/sdist[...]"``.
INSTALL = re.compile(r'''pip install (?:-e '\.|"\$RUNNER_TEMP/sdist)\[([^]]*)\]''')
#: A path a pytest step collects, and one it leaves out with ``--ignore``.
SELECTED = re.compile(r'tests(?:/[\w./-]*)?')
IGNORED = re.compile(r'--ignore=(\S+)')
#: Stands in for ``[project] dependencies`` where an extra name is expected: what an
#: install provides with no extra asked for.
CORE = '<core>'

#: Import name -> the requirements, any one of which an extra must list for it to be
#: importable. Declared, since the mapping is only learnt by installing the
#: distribution; a dotted name resolves through its top-level package.
MODULE_PROVIDERS = {
    # Sphinx requires Jinja2 and no extra declares it, so the ``docs`` extra installs it.
    'jinja2': ('Sphinx', 'Jinja2'),
    'sphinx': ('Sphinx',),
    'furo': ('furo',),
    'yaml': ('PyYAML',),
    'wheel': ('wheel',),
}

#: Flags whose condition is not a distribution, with what each asks instead. Such a
#: flag needs no :data:`MODULE_PROVIDERS` entry and is never a gap. A ``HAS_*`` flag on
#: a ``shutil.which`` or ``os.name`` condition probes no module, so it reads as
#: requiring nothing and needs an entry here; the same condition written inline is no
#: gate the scan sees.
NON_DISTRIBUTION_FLAGS = {}  # type: dict[str, str]


class Exclusion(NamedTuple):
    """A gap that is known and deliberate, so not reported."""

    #: Job name -> the top-level packages it knowingly does not install. Checked for
    #: equality with what :func:`dependency_gate_gaps` derives, so an entry that stops
    #: being true fails rather than silencing the next gap.
    dark: 'dict[str, tuple[str, ...]]'
    #: Why the dependency is not installed.
    reason: 'str'


#: Sdist tests runs the suite from the sdist, whose :file:`docs/` holds only the changelog pages.
_NO_DOCS = (
    'Sdist tests runs tests/ from the sdist, whose docs/ holds only the changelog pages (#201, #427, '
    'MANIFEST.in). Every test gated on Sphinx, furo or Jinja2 reads or renders a file it leaves out, so it '
    'skips on that file first, and the docs extra would run none of them; Project tests and gate run them '
    '(#238).'
)

#: The deliberate gaps, each checked against the derived one.
DEPENDENCY_GATE_EXCLUSIONS = {
    'HAS_FURO': Exclusion(dark={'sdist-tests': ('furo', 'sphinx')}, reason=_NO_DOCS),
    'HAS_JINJA2': Exclusion(dark={'sdist-tests': ('jinja2',)}, reason=_NO_DOCS),
    'HAS_SPHINX': Exclusion(dark={'sdist-tests': ('sphinx',)}, reason=_NO_DOCS),
}


class Requirement(NamedTuple):
    """One requirement string of an extra."""

    #: PEP 503 normalised distribution name.
    name: 'str'
    #: Extras asked of it, as ``{'socks'}`` for ``requests[socks]``.
    extras: 'frozenset[str]'
    #: The environment marker, for diagnostics only.
    marker: 'Optional[str]'
    #: The requirement as :file:`pyproject.toml` spells it.
    text: 'str'


class Gate(NamedTuple):
    """One ``skipUnless`` gate in the suite."""

    #: The flag, as ``'HAS_JINJA2'``, or an inline condition's source text.
    flag: 'str'
    #: Module holding the decorator, relative to the repository root.
    module: 'str'
    #: Line the decorated definition starts on.
    lineno: 'int'
    #: Enclosing class, for a method or class gate alike; :data:`None` for a function.
    class_name: 'Optional[str]'
    #: The decorated function, or :data:`None` for a class gate.
    func_name: 'Optional[str]'
    #: The module name a ``<module>.HAS_*`` gate reads its flag through, as ``'_workflows'``.
    via: 'Optional[str]' = None


class Job(NamedTuple):
    """A job of :data:`WORKFLOW` that runs pytest."""

    #: Job name as the workflow spells it.
    name: 'str'
    #: Extras of its install line, in order.
    extras: 'tuple[str, ...]'
    #: The paths its pytest step collects; ``tests``, the ``testpaths``, where it names none.
    paths: 'tuple[str, ...]'
    #: The paths it leaves out with ``--ignore``.
    ignored: 'tuple[str, ...]' = ()
    #: What it does with the project pins :func:`tests._pins.project_pin_paths`
    #: prints: ``'run'`` runs them, ``'ignored'`` leaves each out, ``''`` asks for none.
    pins: 'str' = ''


class Gap(NamedTuple):
    """Gated tests a job reaches without installing what they are gated on."""

    #: The flag.
    flag: 'str'
    #: The job that reaches them.
    job: 'str'
    #: Top-level packages the job does not install, sorted.
    missing: 'tuple[str, ...]'
    #: The gates, by module and line.
    gates: 'tuple[Gate, ...]'


def requirement_key(text: 'str') -> 'Requirement':
    """Split one requirement string into a :class:`Requirement`.

    Not a PEP 508 parser: a name, optional bracketed extras, an optional specifier
    and an optional ``;`` marker, the name normalised per PEP 503. Text it cannot
    split names a distribution of its own stripped text, which matches nothing.

    """
    body, _, marker = text.partition(';')
    body = body.strip()
    match = re.match(r'^([A-Za-z0-9._-]+)\s*(?:\[([^]]*)\])?', body)
    if match is None:
        return Requirement(body, frozenset(), marker.strip() or None, text)

    name = re.sub(r'[-_.]+', '-', match.group(1)).lower()
    extras = frozenset(re.sub(r'[-_.]+', '-', part.strip()).lower()
                       for part in (match.group(2) or '').split(',') if part.strip())
    return Requirement(name, extras, marker.strip() or None, text)


def provided_by(requirements: 'tuple[Requirement, ...]', provider: 'str') -> 'bool':
    """Whether ``requirements`` installs ``provider``, itself spelt as a requirement.

    Asymmetric on extras: ``requests[socks]`` provides ``requests``, while plain
    ``requests`` does not provide ``requests[socks]``.

    """
    wanted = requirement_key(provider)
    return any(candidate.name == wanted.name and wanted.extras <= candidate.extras
               for candidate in requirements)


def _strip_comment(line: 'str') -> 'str':
    """``line`` up to its first ``#`` outside a double-quoted string."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == '#' and not quoted:
            return line[:index]
    return line


def _toml_array(text: 'str', name: 'str') -> 'Optional[tuple[Requirement, ...]]':
    """The ``name = [ ... ]`` array of double-quoted strings in ``text``.

    Bracket-counted after stripping comments, since ``"requests[socks]"`` holds a
    ``]`` before the array's own.

    """
    match = re.search(rf'(?m)^{re.escape(name)}\s*=\s*\[', text)
    if match is None:
        return None

    depth = 0
    body = []  # type: list[str]
    for line in text[match.end() - 1:].splitlines(keepends=True):
        stripped = _strip_comment(line)
        body.append(stripped)
        depth += stripped.count('[') - stripped.count(']')
        if depth <= 0:
            break
    return tuple(requirement_key(item) for item in re.findall(r'"([^"]*)"', ''.join(body)))


def _toml_section(text: 'str', header: 'str') -> 'str':
    """The body of TOML table ``header``, up to the next table header."""
    match = re.search(rf'(?ms)^\[{re.escape(header)}\]\n(.*?)(?=^\[|\Z)', text)
    if match is None:
        raise AssertionError(f'{PYPROJECT} has no [{header}] table')
    return match.group(1)


@functools.lru_cache(maxsize=1)
def declared_requirements() -> 'dict[str, tuple[Requirement, ...]]':
    """Extra name -> its requirements, with :data:`CORE` for ``[project] dependencies``."""
    text = PYPROJECT.read_text(encoding='utf-8')

    core = _toml_array(_toml_section(text, 'project'), 'dependencies')
    if core is None:
        raise AssertionError(f'{PYPROJECT} declares no [project] dependencies')

    declared = {CORE: core}
    extras = _toml_section(text, 'project.optional-dependencies')
    for name in re.findall(r'(?m)^([A-Za-z0-9._-]+)\s*=\s*\[', extras):
        requirements = _toml_array(extras, name)
        assert requirements is not None  # nosec: B101 - it was just matched
        declared[name] = requirements
    return declared


def _top_level_providers(module: 'str') -> 'tuple[str, ...]':
    """:data:`MODULE_PROVIDERS`' entry for ``module``'s top-level package, or a failure naming the fix."""
    top_level = module.partition('.')[0]
    try:
        return MODULE_PROVIDERS[top_level]
    except KeyError:
        raise AssertionError(
            f'{module!r} has no MODULE_PROVIDERS entry (looked up as {top_level!r}), so nothing here '
            f'knows which distribution ships it. Add MODULE_PROVIDERS[{top_level!r}] naming the '
            f'requirements that provide it, and, where no extra carries one, a '
            f'DEPENDENCY_GATE_EXCLUSIONS entry saying why. A flag no extra could satisfy belongs in '
            f'NON_DISTRIBUTION_FLAGS.'
        ) from None


@functools.lru_cache(maxsize=None)
def extras_providing(module: 'str') -> 'frozenset[str]':
    """Every extra, or :data:`CORE`, whose requirements make ``module`` importable.

    Empty for a mapped module no extra carries, so every job reaching its gate is a
    :class:`Gap`; an unmapped module fails.

    """
    declared = declared_requirements()
    satisfying = set()  # type: set[str]
    for provider in _top_level_providers(module):
        if provider == CORE:
            satisfying.add(CORE)
            continue
        satisfying.update(name for name, requirements in declared.items() if provided_by(requirements, provider))
    return frozenset(satisfying)


#: The functions asking whether a module is importable.
_PROBES = frozenset({'find_spec', 'import_module'})
#: What :func:`_probed_modules` yields for a probe whose module it cannot read, so that the probe still gates.
_UNREAD = '<unread>'
#: Functions reaching a module's namespace, or rebinding a name in it, with no binding of the name written, so that
#: what this scan reads of a name need not be what it holds: ``locals()`` at module level is the module's namespace.
_NAMESPACE_WRITERS = frozenset({'globals', 'locals', 'vars', 'setattr', 'delattr', '__setattr__', '__delattr__'})
#: Attributes holding a namespace: an object's ``__dict__``, a function's ``__globals__``, a frame's ``f_globals``
#: and ``f_locals``.
_NAMESPACES = frozenset({'__dict__', '__globals__', 'f_globals', 'f_locals'})
#: Functions running code in the namespace they are given as globals, the caller's where that is none or None.
_RUNNERS = frozenset({'exec', 'eval'})
#: Functions returning the module they are given the name of.
_IMPORTERS = frozenset({'import_module', '__import__'})
#: Functions importing or running a module they are given the dotted name of, a ``:`` parting it too, beside those
#: of :data:`_IMPORTERS`.
_LOADERS = frozenset({'resolve_name', 'run_module'})
#: The keywords of :func:`unittest.mock.patch.multiple` that name no attribute it patches.
_PATCH_OPTIONS = frozenset({'target', 'spec', 'create', 'spec_set', 'autospec', 'new_callable'})


class _Sequence(tuple):  # type: ignore[type-arg]
    """What a name bound to a tuple of strings holds: its strings, any one of which an element of it is. A name
    holding a string holds a plain tuple of it, since an element or a slice of a string, or a loop over one, reads
    a part of it this scan does not name."""

    __slots__ = ()


class _Binding(NamedTuple):
    """One binding of a name, as :func:`_bindings` finds them."""

    #: Where it is, so that the bindings of a scope are read in the order Python runs them.
    position: 'tuple[int, int]'
    #: What binds the name: a ``Name`` target, a ``def`` or ``class``, an import, a capture, a ``global``.
    node: 'ast.AST'
    #: What a plain assignment binds the name to, or what a ``for`` loop runs it over; :data:`None` for any other.
    value: 'Optional[ast.expr]'
    #: Whether :attr:`value` is what a ``for`` loop runs the name over.
    iterates: 'bool'


class _Helper(NamedTuple):
    """A module-level helper, as :func:`_scan` finds them."""

    #: Its ``def``, or the ``lambda`` its name is bound to.
    node: 'ast.FunctionDef | ast.Lambda'
    #: What each defaulted parameter's default holds, read where Python evaluates it: in the module, never in a
    #: caller.
    defaults: 'dict[str, tuple[str, ...]]'


class _Module(NamedTuple):
    """One module, as :func:`_scan` reads it: what a helper's free names and the helpers it calls resolve to,
    since Python resolves them in the module, never in the caller."""

    #: What each name bound at module level holds, as :func:`_scope_strings` reads it.
    names: 'dict[str, tuple[str, ...]]'
    #: Each name bound at module level to a ``def``, a ``class`` or a ``lambda``, and its :class:`_Helper`;
    #: :data:`None` for one this scan cannot follow, so that a call of it is :data:`_UNREAD`.
    helpers: 'dict[str, Optional[_Helper]]'
    #: Names bound only to a probe, the :func:`~tests._pins.call_aliases` of :data:`_PROBES`.
    probes: 'dict[str, frozenset[str]]'
    #: The names bound once at module level and rebound nowhere: by no ``global`` elsewhere, as no attribute of
    #: anything, by no :func:`patch <_patched>` of the module, and through no namespace :func:`_namespace_written`
    #: finds reached or ``from ... import *``.
    settled: 'frozenset[str]'
    #: Each ``def`` and ``class``, by ``id``, and the names bound in the scopes around it short of the module,
    #: where its decorators are evaluated.
    around: 'dict[int, frozenset[str]]'
    #: Names bound only to ``skipUnless``, its :func:`~tests._pins.call_aliases`.
    skippers: 'dict[str, frozenset[str]]'


def _module_probes(node: 'ast.AST', probes: 'dict[str, frozenset[str]]') -> 'bool':
    """Whether ``node`` is a call asking whether a module is importable: one of :data:`_PROBES` called as an
    attribute, through ``getattr``, or by a name of ``probes``, their :func:`~tests._pins.call_aliases`."""
    return isinstance(node, ast.Call) and bool(_pins.referenced(node.func, _PROBES, probes))


def _scope_nodes(statements: 'Iterable[ast.AST]') -> 'Iterator[ast.AST]':
    """Each node of the scope whose statements are ``statements``: none of the body of a ``def``, ``lambda`` or
    ``class`` in it, nor a comprehension's target, which bind names of a scope of their own, but their name,
    decorators, defaults and bases, and a ``:=`` in a comprehension, which bind names of this one."""
    todo = list(statements)
    while todo:
        node = todo.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo.extend((*getattr(node, 'decorator_list', ()), *node.args.defaults,
                         *(default for default in node.args.kw_defaults if default is not None)))
        elif isinstance(node, ast.ClassDef):
            todo.extend((*node.decorator_list, *node.bases, *(keyword.value for keyword in node.keywords)))
        elif isinstance(node, ast.comprehension):
            todo.extend((node.iter, *node.ifs))
        else:
            todo.extend(ast.iter_child_nodes(node))


def _bindings(statements: 'list[ast.stmt] | list[ast.expr]') -> 'dict[str, list[_Binding]]':
    """Every binding of each name the scope of ``statements`` binds, in the order Python runs them.

    A plain assignment, annotated or not, binds its value, and a ``for`` loop the iterable it runs a plain name
    over. Any other binding binds nothing this scan reads: an import, a ``def`` or ``class``, an unpacking, an
    augmented assignment, a ``:=``, a ``with``, ``except`` or ``case`` capture, or a ``del``; a ``from ... import
    *`` binds ``*``. So does a ``global`` or ``nonlocal`` naming it anywhere within, in a nested scope too, since
    the binding it lets in is written in a scope this one does not read.

    """
    targets = {}  # type: dict[int, tuple[ast.expr, bool]]
    nodes = list(_scope_nodes(statements))
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    targets[id(target)] = (node.value, False)
        elif isinstance(node, (ast.For, ast.AsyncFor)) and isinstance(node.target, ast.Name):
            targets[id(node.target)] = (node.iter, True)

    found = {}  # type: dict[str, list[_Binding]]

    def bind(name: 'str', node: 'ast.AST') -> 'None':
        value, iterates = targets.get(id(node), (None, False))
        position = (getattr(node, 'lineno', 0), getattr(node, 'col_offset', 0))
        found.setdefault(name, []).append(_Binding(position, node, value, iterates))

    for node in nodes:
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bind(node.id, node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bind(alias.asname or alias.name.partition('.')[0], node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                               ast.MatchAs, ast.MatchStar)):
            if node.name is not None:
                bind(node.name, node)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            bind(node.rest, node)
    for statement in statements:
        for node in ast.walk(statement):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                for name in node.names:
                    bind(name, node)
    for bound in found.values():
        bound.sort(key=lambda binding: binding.position)
    return found


def _parameter_names(spec: 'ast.arguments') -> 'list[str]':
    """Every parameter ``spec`` declares, its ``*args`` and ``**kwargs`` among them."""
    return [parameter.arg for parameter in (*spec.posonlyargs, *spec.args, *spec.kwonlyargs, spec.vararg, spec.kwarg)
            if parameter is not None]


def _scope_strings(bindings: 'dict[str, list[_Binding]]', outer: 'dict[str, tuple[str, ...]]',
                   parameters: 'Optional[dict[str, tuple[str, ...]]]' = None,
                   unsettled: 'Iterable[str]' = ()) -> 'dict[str, tuple[str, ...]]':
    """``outer``, with what each name of a scope's ``bindings``, and each of its ``parameters``, holds there.

    A name bound there once holds what that binding binds it to: for a plain assignment, a string, a tuple of
    them as a :class:`_Sequence`, or what a name holds; for a ``for`` loop, each string of the tuple or list it runs
    over; for a parameter, what ``parameters`` says the call passes it. One binding holds wherever Python reads the
    name, since a read before it raises. Any other name the scope binds, and each of ``unsettled``, holds nothing,
    so that a probe of it is :data:`_UNREAD`: bound twice, it may hold one string at a probe and another after.

    """
    parameters = parameters or {}
    scope = {**outer, **dict.fromkeys([*bindings, *parameters], ())}
    unsettled = frozenset(unsettled)
    for name, held in parameters.items():
        if name not in bindings and name not in unsettled:
            scope[name] = held
    single = [(bound[0], name) for name, bound in bindings.items()
              if len(bound) == 1 and name not in parameters and name not in unsettled and bound[0].value is not None]
    for binding, name in sorted(single, key=lambda pair: pair[0].position):
        assert binding.value is not None  # nosec: B101
        scope[name] = (_string_sequence(binding.value, scope) if binding.iterates
                       else _value(binding.value, scope))
    return scope


def _fresh(node: 'Optional[ast.AST]', fresh: 'frozenset[str]') -> 'bool':
    """Whether ``node`` is a namespace of its own: a dict display or comprehension, a ``dict()`` call, or a name of
    ``fresh``."""
    return (isinstance(node, (ast.Dict, ast.DictComp))
            or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'dict'
            or isinstance(node, ast.Name) and node.id in fresh)


def _compilers(tree: 'ast.Module', bound: 'dict[str, tuple[Optional[ast.expr], ...]]') -> 'frozenset[str]':
    """How ``tree``, whose names ``bound`` binds as :func:`~tests._pins.name_bindings` reads them, calls the builtin
    ``compile`` and :func:`ast.parse`, whose mode names a runner and runs nothing: ``compile`` where no binding of
    it is written, ``ast.parse`` where each binding of ``ast`` is an ``import ast``, and each where no attribute
    of its name is stored on anything. One replaced from outside the module, or through a string, as
    ``mock.patch('builtins.compile')`` does, is not followed."""
    stored = {node.attr for node in ast.walk(tree)
              if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)}
    imports = [alias for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
               if (alias.asname or alias.name.partition('.')[0]) == 'ast']
    found = set()  # type: set[str]
    if 'compile' not in bound and 'compile' not in stored:
        found.add('compile')
    if (imports and len(imports) == len(bound.get('ast', ())) and 'parse' not in stored
            and all(alias.name == 'ast' for alias in imports)):
        found.add('ast.parse')
    return frozenset(found)


def _namespace_written(tree: 'ast.Module') -> 'bool':
    """Whether ``tree`` may rebind a module-level name with no binding of it written: wherever it names one of
    :data:`_NAMESPACE_WRITERS`, :data:`_RUNNERS` or :data:`_NAMESPACES`, called or not, by name, as an attribute,
    as what a ``from`` import imports, or as a string a call is given or a subscript takes, as ``getattr``,
    ``operator.attrgetter`` and ``__builtins__[...]`` take one, but for the mode the builtin ``compile`` or
    ``ast.parse`` is given, as :func:`_compilers` finds them. A runner called with a namespace of its own as its
    globals, a :func:`fresh <_fresh>` one or a name every binding of which binds one, binds none of the module's
    names. What only a computation reaches is not followed: a string computed, or held in a name or a container,
    what :mod:`gc` finds, or a module the code a runner runs imports.

    It refuses more than it must, since a module is written or not as a whole: one reaching any object's
    ``__dict__``, its own or not, refuses each of its flags and each gate reading a name of it, as ``M = 'yaml'``
    and then ``find_spec(M)``, while an inline gate naming its module as a string, ``find_spec('yaml')``, is
    read still.

    """
    named = _NAMESPACE_WRITERS | _RUNNERS
    reached = named | _NAMESPACES

    def naming(node: 'ast.AST') -> 'bool':
        return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in reached

    bound = _name_bindings(tree)
    compilers = _compilers(tree, bound)
    fresh = frozenset(name for name, values in bound.items()
                      if values and all(_fresh(value, frozenset()) for value in values))
    own = set()  # type: set[int]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
            called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            namespace = node.args[1] if len(node.args) > 1 else next(
                (keyword.value for keyword in node.keywords if keyword.arg == 'globals'), None)
            if (called in _RUNNERS and _fresh(namespace, fresh)
                    and not any(isinstance(arg, ast.Starred) for arg in node.args[:2])):
                own.add(id(node.func))
    for node in ast.walk(tree):
        if id(node) in own:
            continue
        if (isinstance(node, ast.Name) and node.id in named
                or isinstance(node, ast.Attribute) and node.attr in reached
                or isinstance(node, ast.ImportFrom) and any(alias.name in reached for alias in node.names)
                or isinstance(node, ast.Subscript) and naming(node.slice)):
            return True
        if isinstance(node, ast.Call):
            compiling = ast.unparse(node.func) in compilers
            given = [arg for index, arg in enumerate(node.args) if not (compiling and index == 2)]
            given += [keyword.value for keyword in node.keywords if not (compiling and keyword.arg == 'mode')]
            if any(naming(value) for value in given):
                return True
    return False


def _own_name(path: 'pathlib.Path') -> 'str':
    """The last part of the dotted name the module at ``path`` is imported as: its package's, for an
    ``__init__.py``."""
    return path.parent.name if path.stem == '__init__' else path.stem


def _names_module(text: 'object', own: 'str') -> 'bool':
    """Whether ``text`` is a dotted module name whose last part is ``own``, and no :data:`_RAISES` string."""
    return isinstance(text, str) and '\0' not in text and (text == own or text.endswith(f'.{own}'))


#: What :func:`_spelt` gives for a string Python cannot build, as one formatted with a conversion it rejects: it
#: raises, so it names no module, and holds a character no module name does.
_RAISES = '\0'


def _converted(value: 'str', conversion: 'Optional[str]') -> 'str':
    """``value`` as the ``!`` ``conversion`` of a replacement field turns it."""
    if conversion in (None, 's'):
        return value
    if conversion in ('r', 'a'):
        return repr(value) if conversion == 'r' else ascii(value)
    raise ValueError(conversion)


def _placed(value: 'Optional[str]', render: 'Callable[[str], str]', width: 'int') -> 'Optional[str]':
    """``value`` as ``render`` places it in a field at least ``width`` wide: ``value`` itself where ``render``
    leaves a string of ``max(len(value), width)`` characters as it is, since ``value`` may stand for the module's
    full name, of which only the last part is known here and which may be longer, so any width, and a precision no
    shorter than that, may leave it so; what ``render`` makes of ``value`` where it changes every such string, as
    ``!r``, ``!a`` and a shorter precision do; :data:`_RAISES` where it raises."""
    if value is None:
        return None
    stand_in = 'x' * max(len(value), width)
    try:
        return value if render(stand_in) == stand_in else render(value)
    except (KeyError, TypeError, ValueError):
        return _RAISES


def _field(value: 'Optional[str]', conversion: 'Optional[str]', spec: 'Optional[str]') -> 'Optional[str]':
    """``value`` :func:`placed <_placed>` by a replacement field of ``conversion`` and format ``spec``."""
    if spec is None:
        return None
    width = re.match(r'(?:.?[<>=^])?[-+ ]?z?#?0?(\d*)', spec, re.DOTALL)
    return _placed(value, lambda text: format(_converted(text, conversion), spec),  # type: ignore[arg-type]
                   int(width.group(1) or 0) if width else 0)


def _formatted(template: 'Optional[str]', args: 'list[Optional[str]]',
               keywords: 'dict[str, Optional[str]]') -> 'Optional[str]':
    """What ``template.format(*args, **keywords)`` gives, each field :func:`placed <_field>`; :data:`None` where a
    field names an attribute or an item, or nests a field in its spec, and :data:`_RAISES` where it raises."""
    if template is None:
        return None
    parts, auto = [], iter(args)
    try:
        fields = list(string.Formatter().parse(template))
    except ValueError:
        return _RAISES
    for literal, field, spec, conversion in fields:
        parts.append(literal)
        if field is None:
            continue
        if field == '':
            value = next(auto, _RAISES)
        elif field.isdigit():
            value = args[int(field)] if int(field) < len(args) else _RAISES
        elif field.isidentifier():
            value = keywords.get(field, _RAISES)
        else:
            return None
        placed = _field(value, conversion, None if spec is None or '{' in spec else spec)
        if placed is None:
            return None
        parts.append(placed)
    return ''.join(parts)


#: The types of a ``%`` conversion, ``%`` itself among them.
_CONVERSIONS = frozenset('diouxXeEfFgGcrsa%')
#: What follows a ``%`` conversion's key: its flags, width, precision and length, each of which may be absent.
_CONVERSION_SPEC = re.compile(r'[-+ #0]*(\*|\d*)(?:\.(?:\*|\d*))?[hlL]?')


def _interpolated(template: 'Optional[str]',
                  operand: 'Optional[Union[str, list[Optional[str]], dict[str, Optional[str]]]]') -> 'Optional[str]':
    """What ``template % operand`` gives, ``operand`` the values of a tuple display, as a list, or of a dict display
    of string keys, as a dict, the string any other operand spells, or :data:`None` for one it cannot spell, which
    may hold anything: each ``%s``, ``%r`` and ``%a`` :func:`placed <_placed>`, ``%c`` of a string of one character
    that character, and ``%%`` a ``%``.

    :data:`_RAISES` only where it raises whatever holds what this scan cannot spell: a conversion unfinished or of
    a type ``%`` does not know; a key but for a dict display, or one the display lacks; a string given to a number
    conversion or a ``*``, or to ``%c`` but one character long; a dict display given to a number conversion or
    ``%c``; a count of values, but for a dict display, other than the conversions and their ``*`` take; or, for a
    dict display, more than one conversion or ``*`` with no key. :data:`None` where what it gives turns on what
    this scan cannot spell: a value it cannot spell, a ``*``, or a dict display given to ``%s``, ``%r`` or ``%a``;
    and for a second length, or anything between a ``%`` and the ``%`` it is a conversion of, which it does not
    take to raise everywhere.

    """
    if template is None:
        return None
    pieces, index = [], 0  # type: list[tuple[str, Optional[str], re.Match[str], str]], int
    while '%' in template[index:]:
        start = template.index('%', index)
        at, key = start + 1, None  # type: int, Optional[str]
        if template.startswith('(', at):
            depth, at = 1, at + 1
            while at < len(template) and depth:
                depth += {'(': 1, ')': -1}.get(template[at], 0)
                at += 1
            if depth:
                return _RAISES
            key = template[start + 2:at - 1]
        spec = _CONVERSION_SPEC.match(template, at)
        at = spec.end()  # type: ignore[union-attr]
        if at < len(template) and (template[at] in 'hlL' or template[at] == '%' and (
                key is not None or spec.group())):  # type: ignore[union-attr]
            return None
        if at == len(template) or template[at] not in _CONVERSIONS:
            return _RAISES
        pieces.append((template[index:start], key, spec, template[at]))  # type: ignore[arg-type]
        index = at + 1
    if operand is None:
        return None
    taking = [(key, spec.group().count('*')) for _, key, spec, kind in pieces if kind != '%']
    if isinstance(operand, dict):
        raises = sum((key is None) + stars for key, stars in taking) > 1
    else:
        given = [operand] if isinstance(operand, str) else list(operand)  # type: list[Optional[str]]
        raises = len(given) != sum(1 + stars for _, stars in taking) or any(key is not None for key, _ in taking)
    vague = False
    parts = []
    for text, key, spec, kind in pieces:
        parts.append(text)
        if kind == '%':
            parts.append('%')
            continue
        stars = spec.group().count('*')
        if isinstance(operand, dict):
            if key is not None and key not in operand:
                raises = True
                continue
            value = operand if key is None else operand[key]  # type: Optional[Union[str, dict[str, Optional[str]]]]
            widths = [operand] * stars  # type: list[object]
        else:
            widths = [given.pop(0) if given else None for _ in range(stars)]
            value = given.pop(0) if given else None
        raises |= any(isinstance(width, str) for width in widths)
        if isinstance(value, dict) or value is None or widths:
            raises |= isinstance(value, dict) and kind not in 'sra'
            vague = True
        elif kind in 'sra':
            parts.append(_placed(value, lambda text, form=f'%{spec.group()}{kind}': form % text,  # type: ignore
                                 int(spec.group(1) or 0)))
        elif kind == 'c' and len(value) == 1:
            parts.append(f'%{spec.group()}c' % value)
        else:
            raises = True
    if raises:
        return _RAISES
    if vague:
        return None
    return ''.join(parts) + template[index:]  # type: ignore[arg-type]


def _spread(values: 'list[ast.expr]') -> 'Optional[list[ast.expr]]':
    """``values`` with each ``*`` of a list or tuple display spread out, or :data:`None` where one stars another."""
    spread = []  # type: list[ast.expr]
    for value in values:
        if not isinstance(value, ast.Starred):
            spread.append(value)
        elif isinstance(value.value, (ast.List, ast.Tuple)):
            spread.extend(value.value.elts)
        else:
            return None
    return spread


def _entries(keywords: 'list[ast.keyword]') -> 'Optional[list[tuple[str, ast.expr]]]':
    """``keywords`` with each ``**`` of a dict display of string keys spread out, or :data:`None` where one
    spreads another."""
    entries = []  # type: list[tuple[str, ast.expr]]
    for keyword in keywords:
        if keyword.arg is not None:
            entries.append((keyword.arg, keyword.value))
        elif isinstance(keyword.value, ast.Dict) and all(
                isinstance(key, ast.Constant) and isinstance(key.value, str) for key in keyword.value.keys):
            entries.extend((key.value, value)  # type: ignore[union-attr]
                           for key, value in zip(keyword.value.keys, keyword.value.values))
        else:
            return None
    return entries


def _spelt(node: 'Optional[ast.AST]', own: 'str') -> 'Optional[str]':
    """The string ``node`` spells, ``own`` standing for ``__name__``, ``__spec__.name`` and ``__loader__.name``: a
    constant; or what is built of such strings by ``+``, by an f-string, by ``str.format``, called
    on its template or as ``str.format(template, ...)``, or by ``%`` of one, a tuple or a dict of them, each field
    :func:`placed <_placed>`, or by ``str.join`` over a list or tuple of them, a ``*`` or ``**`` of a list, tuple or
    dict display spread out; :data:`None` for anything else, which :func:`_patched` refuses."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if (isinstance(node, ast.Name) and node.id == '__name__'
            or isinstance(node, ast.Attribute) and node.attr == 'name'
            and isinstance(node.value, ast.Name) and node.value.id in ('__spec__', '__loader__')):
        return own
    if isinstance(node, ast.JoinedStr):
        parts = []  # type: list[Optional[str]]
        for value in node.values:
            if not isinstance(value, ast.FormattedValue):
                parts.append(_spelt(value, own))
                continue
            spec = '' if value.format_spec is None else _spelt(value.format_spec, own)
            conversion = None if value.conversion == -1 else chr(value.conversion)
            parts.append(_field(_spelt(value.value, own), conversion, spec))
        return None if None in parts else ''.join(parts)  # type: ignore[arg-type]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _spelt(node.left, own), _spelt(node.right, own)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        right = node.right
        if isinstance(right, ast.Dict):
            if not all(isinstance(key, ast.Constant) and isinstance(key.value, str) for key in right.keys):
                return None
            mapping = {key.value: _spelt(value, own)  # type: ignore[union-attr]
                       for key, value in zip(right.keys, right.values)}
            return _interpolated(_spelt(node.left, own), mapping)
        if not isinstance(right, ast.Tuple):
            return _interpolated(_spelt(node.left, own), _spelt(right, own))
        values = _spread(right.elts)
        if values is None:
            return None
        return _interpolated(_spelt(node.left, own), [_spelt(value, own) for value in values])
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        args, entries = _spread(node.args), _entries(node.keywords)
        if args is None or entries is None:
            return None
        if node.func.attr == 'format':
            template = node.func.value
            if isinstance(template, ast.Name) and template.id == 'str':
                if not args:
                    return None
                template, args = args[0], args[1:]
            keywords = {key: _spelt(value, own) for key, value in entries}
            return _formatted(_spelt(template, own), [_spelt(arg, own) for arg in args], keywords)
        if (node.func.attr == 'join' and len(args) == 1 and not entries
                and isinstance(args[0], (ast.List, ast.Tuple))):
            separator, elements = _spelt(node.func.value, own), _spread(args[0].elts)
            parts = [_spelt(element, own) for element in elements or ()]
            if separator is None or elements is None or None in parts:
                return None
            return separator.join(parts)  # type: ignore[arg-type]
    return None


def _dotted(node: 'Optional[ast.AST]') -> 'Optional[str]':
    """The dotted name a chain of attributes of a name spells, as ``tests.test_read``; :data:`None` for any other."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = _dotted(node.value)
        return None if owner is None else f'{owner}.{node.attr}'
    return None


def _maybe_module(node: 'Optional[ast.AST]', own: 'str') -> 'bool':
    """Whether the string ``node`` holds may name the module itself: it :func:`spells <_spelt>` its name, or it is
    one this scan cannot spell, which may hold any."""
    spelt = _spelt(node, own)
    return _names_module(spelt, own) if spelt is not None else node is not None


#: The methods of ``sys.modules`` that look an entry up.
_LOOKUPS = frozenset({'get', '__getitem__', 'setdefault', 'pop'})


def _the_module(node: 'Optional[ast.AST]', modules: 'frozenset[str]', tables: 'frozenset[str]',
                importers: 'dict[str, frozenset[str]]', own: 'str') -> 'bool':
    """Whether ``node`` may be the module itself, ``own`` the last part of its name: a dotted name :func:`naming
    <_names_module>` it, as an import binds it; its entry in ``sys.modules``, or in a name of ``tables``, subscripted
    or looked up by a method of :data:`_LOOKUPS`, called as an attribute or got by ``getattr``, or what
    :data:`_IMPORTERS` return, called as an attribute or by a name of ``importers``, given a string that :func:`may
    name it <_maybe_module>`; or a name of ``modules``."""
    if isinstance(node, ast.Name):
        return node.id in modules
    if isinstance(node, ast.Attribute) and _names_module(_dotted(node), own):
        return True
    if isinstance(node, ast.Subscript):
        key = node.slice  # type: Optional[ast.AST]
        table = node.value  # type: ast.AST
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _LOOKUPS:
        key, table = (node.args[0] if node.args else None), node.func.value
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Call) and isinstance(node.func.func, ast.Name)
          and node.func.func.id == 'getattr' and len(node.func.args) == 2
          and isinstance(node.func.args[1], ast.Constant) and node.func.args[1].value in _LOOKUPS):
        key, table = (node.args[0] if node.args else None), node.func.args[0]
    elif isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS, importers):
        return bool(node.args) and _maybe_module(node.args[0], own)
    else:
        return False
    found = (isinstance(table, ast.Attribute) and table.attr == 'modules'
             or isinstance(table, ast.Name) and table.id in tables)
    return found and _maybe_module(key, own)


#: What a helper whose result owns a ``patch.object`` may not read, by name, attribute or string, since each may
#: reach the module itself.
_REACHING = frozenset({'__name__', '__spec__', '__package__', '__loader__', '__builtins__', '__import__', 'inspect',
                       'globals', 'vars', 'locals', 'eval', 'exec', 'modules', '_getframe', 'f_globals', 'f_locals',
                       'f_back', '__dict__', '__globals__', '__getattribute__', 'attrgetter', 'methodcaller',
                       '__module__', 'resolve_name', 'locate', '_importer', '_dot_lookup', 'load_module'})


class _Owners(NamedTuple):
    """What :func:`_foreign` and :func:`_clean` read of a module to tell a ``patch.object`` owner from it."""

    #: The names bound to the module itself, as :func:`_patched` finds them.
    modules: 'frozenset[str]'
    #: The names bound to ``sys.modules``.
    tables: 'frozenset[str]'
    #: The names bound to one of :data:`_IMPORTERS`, as :func:`~tests._pins.call_aliases` finds them.
    importers: 'dict[str, frozenset[str]]'
    #: Every name bound anywhere in the module.
    bound: 'frozenset[str]'
    #: Each name only imports bind, or imports and constants, and the dotted name each import binds it to: ``a``
    #: for ``import a.b``, ``a.b`` for ``import a.b as c`` and ``from a import b``, and ``.a.b`` for ``from .a
    #: import b``, its dots kept.
    paths: 'dict[str, tuple[str, ...]]'
    #: Each ``def`` and ``class`` of the module bound once.
    defined: 'frozenset[str]'
    #: Each module-level ``def``, or ``lambda`` a name is bound to, bound once: what a call of it runs.
    helpers: 'dict[str, ast.AST]'
    #: What each other name bound once holds.
    values: 'dict[str, ast.expr]'
    #: The attributes the module may set, on any object, to what may be the module itself, ``*`` standing for any,
    #: as :func:`_loose` reads them.
    loose: 'frozenset[str]'
    #: The entries of ``sys.modules``, or of a name of :attr:`tables`, the module may set, ``*`` standing for any,
    #: as :func:`_written` reads them.
    written: 'frozenset[str]'
    #: The objects the module may change, as :func:`_mutated` names them.
    mutated: 'frozenset[str]'


#: The builtin that sets an attribute of what it is given.
_SETTERS = frozenset({'setattr'})

#: The methods of ``sys.modules`` that set no entry.
_READERS = frozenset({'get', '__getitem__', '__contains__', 'pop'})


def _mapping_keys(values: 'Optional[ast.expr]', keywords: 'Iterable[ast.keyword]') -> 'set[str]':
    """The keys a mapping ``values`` and ``keywords`` set, as ``dict.update`` takes them: each keyword, and each
    string key of a dict display; ``*`` for any other ``values``, and for a ``**``."""
    keys = {keyword.arg or '*' for keyword in keywords}
    if isinstance(values, ast.Dict):
        keys.update(key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else '*'
                    for key in values.keys)
    elif values is not None:
        keys.add('*')
    return keys


def _dict_keys(call: 'ast.Call') -> 'frozenset[str]':
    """The keys ``patch.dict`` ``call`` sets: each keyword but its options, and each string key of a dict display
    given as ``values``; ``*`` for any other ``values``, a ``**``, or a ``clear`` that may be true."""
    values = call.args[1] if len(call.args) > 1 else next(
        (keyword.value for keyword in call.keywords if keyword.arg == 'values'), None)
    keys = _mapping_keys(values, (keyword for keyword in call.keywords
                                  if keyword.arg not in ('in_dict', 'values', 'clear')))
    clear = call.args[2] if len(call.args) > 2 else next(
        (keyword.value for keyword in call.keywords if keyword.arg == 'clear'), None)
    if clear is not None and not (isinstance(clear, ast.Constant) and not clear.value):
        keys.add('*')
    return frozenset(keys)


def _method(node: 'ast.Call', patch: 'frozenset[str]', patchers: 'dict[str, frozenset[str]]') -> 'Optional[str]':
    """The attribute of :mod:`unittest.mock`'s ``patch`` ``node`` calls, ``''`` for ``patch`` itself; :data:`None`
    where it calls neither."""
    func = node.func
    if isinstance(func, ast.Attribute) and _pins.referenced(func.value, patch, patchers):
        return func.attr
    return '' if _pins.referenced(func, patch, patchers) else None


def _argument(node: 'ast.Call', index: 'int', name: 'str') -> 'Optional[ast.expr]':
    """What ``node`` passes at position ``index``, or as ``name=``."""
    return node.args[index] if len(node.args) > index else next(
        (keyword.value for keyword in node.keywords if keyword.arg == name), None)


#: The attribute of each module a ``getattr`` of it by a name this scan cannot spell is read as, where a store or an
#: entry of ``sys.modules`` is asked for: the one of its attributes that makes one. A patch or an import got so is
#: read where the ``getattr`` is, as :func:`_patched` reads any name it cannot spell.
_WORST = {'builtins': 'setattr', 'sys': 'modules'}


def _member(node: 'Optional[ast.AST]', paths: 'dict[str, tuple[str, ...]]', own: 'str') -> 'frozenset[str]':
    """The attributes a ``getattr`` call ``node`` may get: the name it is given, as :func:`_spelt` spells it, or,
    for one it cannot spell, the attribute of :data:`_WORST` of the module an import binds what it is off to, and,
    for one given its object or name through ``*`` or ``**`` (:func:`_unpacked`), each of them; none for anything
    else. A ``getattr`` called any other way reads so too, as :func:`_getattrs` spells it as this one;
    off ``__builtins__``, a dict in any module pytest imports, it gets no ``setattr``."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'):
        return frozenset()
    if _unpacked(node):
        return frozenset(_WORST.values())
    if len(node.args) < 2:
        return frozenset()
    spelt = _spelt(node.args[1], own)
    if spelt is not None:
        return frozenset({spelt})
    head, _, rest = (_dotted(node.args[0]) or '').partition('.')
    found = {_WORST.get('.'.join(part for part in (path, rest) if part), '') for path in paths.get(head, ())}
    return frozenset(found) - {''}


def _unpacked(node: 'ast.Call') -> 'bool':
    """Whether the call ``node`` is given its object or the name it gets through a ``*``, or, short of both, a
    ``**``, as ``getattr(*a)`` is, so that neither is read."""
    return any(isinstance(arg, ast.Starred) for arg in node.args[:2]) or len(node.args) < 2 and any(
        keyword.arg is None for keyword in node.keywords)


def _system(node: 'Optional[ast.AST]', paths: 'dict[str, tuple[str, ...]]') -> 'bool':
    """Whether ``node`` is a name only an import of :mod:`sys` binds."""
    return isinstance(node, ast.Name) and set(paths.get(node.id, ())) == {'sys'}


def _written(tree: 'ast.Module', tables: 'frozenset[str]', patchers: 'dict[str, frozenset[str]]',
             own: 'str', paths: 'dict[str, tuple[str, ...]]', strict: 'bool' = False) -> 'frozenset[str]':
    """The entries ``tree`` may set in ``sys.modules``, reached as an attribute ``modules``, through ``getattr``
    (:func:`_member`) or a name of ``tables``, or as the target ``patch.dict`` is given: a string naming an attribute
    ``modules``, spelt in place or bound once to a name, or anything it cannot spell but what is plainly a mapping
    (:func:`_mapping`), ``*`` standing for any: the key, as :func:`_spelt` spells it, of an item set or of
    ``setdefault``, the keys of ``update`` (:func:`_mapping_keys`), and those ``patch.dict`` sets
    (:func:`_dict_keys`); and every entry where a patch may replace an attribute ``modules`` itself
    (:func:`_replaces_modules`). Any other reach sets any but one that sets none: a subscript read or ``del``, a
    method of :data:`_READERS`, a comparison, or the attribute ``modules`` a name of ``tables`` is bound to. Where
    ``strict``, an attribute ``modules`` or a ``getattr`` reaches it only off a name :func:`_system` reads, or a
    ``getattr`` given its object through ``*`` or ``**`` (:func:`_unpacked`), as a module of this repository is
    read."""
    patch = frozenset({'patch'})
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    bound = _name_bindings(tree)
    keys = set()  # type: set[str]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _replaces_modules(node, patch, patchers, own):
            keys.add('*')
        if isinstance(node, ast.Call) and _method(node, patch, patchers) == 'dict':
            target = _argument(node, 0, 'in_dict')
            if isinstance(target, ast.Name) and len(bound.get(target.id, ())) == 1:
                target = bound[target.id][0] if isinstance(bound[target.id][0], ast.Constant) else target
            named = _spelt(target, own)
            if (named is not None and named.rpartition('.')[2] == 'modules'
                    or named is None and not _mapping(target, paths, tables)):
                keys.update(_dict_keys(node))
        if not (isinstance(node, ast.Attribute) and node.attr == 'modules'
                and (not strict or _system(node.value, paths))
                or isinstance(node, ast.Name) and node.id in tables and isinstance(node.ctx, ast.Load)
                or 'modules' in _member(node, paths, own)
                and (not strict or _unpacked(node) or _system(node.args[0], paths))):  # type: ignore[attr-defined]
            continue
        parent = parents.get(id(node))
        call = parents.get(id(parent))
        if (isinstance(parent, ast.Subscript) and isinstance(parent.ctx, (ast.Load, ast.Del))
                or isinstance(parent, ast.Attribute) and parent.attr in _READERS or isinstance(parent, ast.Compare)
                or isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and parent.value is node
                and isinstance(node, ast.Attribute)):
            continue
        if isinstance(parent, ast.Subscript):
            keys.add(_spelt(parent.slice, own) or '*')
        elif (isinstance(parent, ast.Attribute) and parent.attr == 'setdefault' and isinstance(call, ast.Call)
              and call.func is parent and call.args):
            keys.add(_spelt(call.args[0], own) or '*')
        elif (isinstance(parent, ast.Attribute) and parent.attr == 'update' and isinstance(call, ast.Call)
              and call.func is parent and len(call.args) < 2):
            keys.update(_mapping_keys(call.args[0] if call.args else None, call.keywords))
        elif (isinstance(parent, ast.Call) and _method(parent, patch, patchers) == 'dict'
              and _argument(parent, 0, 'in_dict') is node):
            keys.update(_dict_keys(parent))
        else:
            keys.add('*')
    return frozenset(keys)


def _replaces_modules(node: 'ast.Call', patch: 'frozenset[str]', patchers: 'dict[str, frozenset[str]]',
                      own: 'str') -> 'bool':
    """Whether the call ``node`` is a patch that may replace an attribute ``modules``, as of ``sys``, off whatever
    owner, so that every entry of ``sys.modules`` may be what it is given: ``patch`` given a target whose last part
    is ``modules``, ``patch.object`` given the attribute ``modules``, and ``patch.multiple`` given it by keyword. One
    given a target, attribute or keyword this scan cannot spell :func:`_patched` reads as patching any name, or,
    given a value, as setting any attribute (:attr:`_Owners.loose`)."""
    method = _method(node, patch, patchers)
    if method == '':
        named = _spelt(_argument(node, 0, 'target'), own)
        return named is not None and named.rpartition('.')[2] == 'modules'
    if method == 'object':
        return _spelt(_argument(node, 1, 'attribute'), own) == 'modules'
    if method == 'multiple':
        return any(keyword.arg == 'modules' for keyword in node.keywords)
    return False


def _mapping(node: 'Optional[ast.AST]', paths: 'dict[str, tuple[str, ...]]', tables: 'frozenset[str]') -> 'bool':
    """Whether ``node``, given ``patch.dict`` as its target, is plainly a mapping rather than a string that may name
    ``sys.modules``: a dict display or comprehension, a call of ``globals``, ``vars``, ``locals`` or ``dict``, a
    name of ``tables``, or a chain of attributes off a name only imports bind, as ``os.environ`` is."""
    if isinstance(node, (ast.Dict, ast.DictComp)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in ('globals', 'vars', 'locals', 'dict')
    if isinstance(node, ast.Name) and node.id in tables:
        return True
    dotted = _dotted(node)
    return dotted is not None and '.' in dotted and dotted.partition('.')[0] in paths


def _affected(name: 'str', written: 'frozenset[str]') -> 'bool':
    """Whether an import of the dotted ``name`` may find an entry of ``written``: one under its first part."""
    return '*' in written or name.partition('.')[0] in {key.partition('.')[0] for key in written}


#: What reaches an attribute by a name it is given, as ``getattr`` does, by name or as an attribute.
_GETTERS = frozenset({'__getattribute__', 'attrgetter', 'methodcaller'})

#: The attributes setting which changes how any attribute of what holds them is looked up.
_LOOKUP = frozenset({'__getattr__', '__getattribute__', '__class__', '__bases__', '__mro__', '__dict__', '__get__',
                     '__set__', '__delete__'})

#: The values that are a new object, never one that is the module.
_NEW = (ast.Constant, ast.JoinedStr, ast.Dict, ast.List, ast.Set, ast.Tuple, ast.DictComp, ast.ListComp,
        ast.SetComp, ast.GeneratorExp, ast.Lambda)


def _plain(value: 'Optional[ast.AST]', own: 'str', paths: 'dict[str, tuple[str, ...]]',
           values: 'dict[str, ast.expr]', written: 'frozenset[str]') -> 'bool':
    """Whether ``value`` is plainly not the module itself: one of :data:`_NEW`, or a chain of attributes off a name
    only imports bind, absolute and of no module of this repository (:func:`_repository`), none of whose parts names
    the module nor an entry of ``written``, through a name ``values`` binds to such a value too."""
    seen = set()  # type: set[str]
    dotted = None if isinstance(value, _NEW) else _dotted(value)
    while dotted is not None:
        head, _, rest = dotted.partition('.')
        if head in paths:
            return all(not path.startswith('.') and own not in (*path.split('.'), *rest.split('.'))
                       and not _affected(path, written) and _repository(tuple(path.split('.'))) is None
                       for path in paths[head])
        if head not in values or head in seen:
            return False
        seen.add(head)
        if not rest and isinstance(values[head], _NEW):
            return True
        inner = _dotted(values[head])
        dotted = None if inner is None else '.'.join(part for part in (inner, rest) if part)
    return isinstance(value, _NEW)


def _settable(name: 'str') -> 'str':
    """``name`` as an attribute set: ``*`` where it is one of :data:`_LOOKUP`, which changes how any is found."""
    return '*' if name in _LOOKUP else name


def _given_names(node: 'Optional[ast.AST]', parents: 'dict[int, ast.AST]', tree: 'ast.Module',
                 helpers: 'dict[str, ast.AST]', own: 'str') -> 'frozenset[str]':
    """The names ``node`` may hold where it names an attribute: the string it :func:`spells <_spelt>`; for a
    parameter of the module-level ``def`` around it that the ``def`` binds no other way, the string each call of
    the ``def`` in ``tree`` passes it, or its default; ``*`` for any other, and where the ``def`` is reached but by
    a call, or a call passes ``*`` or ``**``."""
    spelt = _spelt(node, own)
    if spelt is not None:
        return frozenset({spelt})
    function = node
    while function is not None and not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        function = parents.get(id(function))
    if not (isinstance(node, ast.Name) and isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
            and helpers.get(function.name) is function
            and len(_name_bindings(function).get(node.id, ())) == 1):  # type: ignore[arg-type]
        return frozenset({'*'})
    spec = function.args
    positional = [arg.arg for arg in (*spec.posonlyargs, *spec.args)]
    defaults = dict(zip(positional[len(positional) - len(spec.defaults):], spec.defaults))
    defaults.update((arg.arg, default) for arg, default in zip(spec.kwonlyargs, spec.kw_defaults)
                    if default is not None)
    if node.id not in positional and node.id not in (arg.arg for arg in spec.kwonlyargs):
        return frozenset({'*'})
    found = set()  # type: set[str]
    for use in ast.walk(tree):
        if not (isinstance(use, ast.Name) and use.id == function.name and isinstance(use.ctx, ast.Load)):
            continue
        call = parents.get(id(use))
        if not (isinstance(call, ast.Call) and call.func is use) or any(
                isinstance(arg, ast.Starred) for arg in call.args) or any(
                keyword.arg is None for keyword in call.keywords):
            return frozenset({'*'})
        given = _argument(call, positional.index(node.id) if node.id in positional else len(call.args), node.id)
        given = defaults.get(node.id) if given is None else given
        text = _spelt(given, own)
        if text is None:
            return frozenset({'*'})
        found.add(text)
    return frozenset(found)


def _loose(tree: 'ast.Module', own: 'str', paths: 'dict[str, tuple[str, ...]]', values: 'dict[str, ast.expr]',
           helpers: 'dict[str, ast.AST]', patchers: 'dict[str, frozenset[str]]',
           written: 'frozenset[str]') -> 'frozenset[str]':
    """The attributes ``tree`` may set, on any object, to what may be the module itself, ``*`` standing for any.

    Each attribute an attribute store sets, or ``setattr``, also as a ``getattr`` of :mod:`builtins` by a name this
    scan cannot spell gets it (:func:`_member`), ``patch.object`` and ``patch.multiple`` given ``new``, or a ``*``
    or ``**`` that may pass it, and the last part of a string ``patch`` is given ``new`` with, by the names
    :func:`_given_names` reads, unless to a value :func:`plain <_plain>` to read; every key ``patch.dict`` sets in
    what a string names; and any, where an object's ``__dict__``, ``vars``, ``__setattr__`` or ``getattr`` of
    ``__dict__`` is reached, but for the keys ``patch.dict`` sets in it, or one of :data:`_GETTERS` is, which may
    reach a ``__dict__`` by a name built. Which object a store sets an attribute of is not read, so each may be any,
    but the attribute it sets is, and only an attribute of that name changes; a name of :data:`_LOOKUP`, which
    changes how every attribute is found, sets any, whatever it is set to, as does a name it cannot read. ``del``
    sets none: what answers the name after is set by name too.

    """
    patch = frozenset({'patch'})
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    assigned = {id(target): node.value for node in ast.walk(tree)
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])}
    setters = _call_aliases(tree, _SETTERS)
    loose = set()  # type: set[str]

    def store(name: 'Optional[ast.AST]', value: 'Optional[ast.AST]') -> 'None':
        names = frozenset(map(_settable, _given_names(name, parents, tree, helpers, own)))
        if '*' in names:
            loose.add('*')
        elif not _plain(value, own, paths, values, written):
            loose.update(names)

    for node in ast.walk(tree):
        parent = parents.get(id(node))
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            store(ast.Constant(node.attr), assigned.get(id(node)))
        reached = (isinstance(node, ast.Attribute) and node.attr in ('__dict__', '__setattr__', *_GETTERS)
                   or isinstance(node, ast.Name) and node.id in _GETTERS
                   or isinstance(node, ast.ImportFrom) and any(alias.name in _GETTERS for alias in node.names)
                   or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'vars'
                   or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
                   and len(node.args) > 1 and _spelt(node.args[1], own) == '__dict__')
        if reached:
            if (isinstance(parent, ast.Call) and _method(parent, patch, patchers) == 'dict'
                    and _argument(parent, 0, 'in_dict') is node):
                loose.update(_dict_keys(parent))
            else:
                loose.add('*')
        if not isinstance(node, ast.Call):
            continue
        method = _method(node, patch, patchers)
        if _pins.referenced(node.func, _SETTERS, setters) or 'setattr' in _member(node.func, paths, own):
            store(_argument(node, 1, ''), _argument(node, 2, ''))
        elif method in ('object', ''):
            new = _argument(node, 2 if method else 1, 'new')
            if new is not None or any(isinstance(arg, ast.Starred) for arg in node.args) or any(
                    keyword.arg in ('new_callable', None) for keyword in node.keywords):
                if method:
                    store(_argument(node, 1, 'attribute'), new)
                else:
                    target = _spelt(_argument(node, 0, 'target'), own)
                    store(None if target is None else ast.Constant(target.rpartition('.')[2]), new)
        elif method == 'multiple':
            for keyword in node.keywords:
                if keyword.arg not in _PATCH_OPTIONS:
                    store(ast.Constant(keyword.arg) if keyword.arg else None, keyword.value)
        elif method == 'dict':
            in_dict = _argument(node, 0, 'in_dict')
            in_dict = values.get(in_dict.id) if isinstance(in_dict, ast.Name) else in_dict
            if isinstance(in_dict, ast.Constant) and isinstance(in_dict.value, str) or in_dict is not None and _stringy(
                    in_dict):
                loose.update(_dict_keys(node))
    return frozenset(loose)


#: The methods of a builtin container that change it.
_MUTATORS = frozenset({'append', 'extend', 'insert', 'remove', 'pop', 'popitem', 'clear', 'sort', 'reverse', 'update',
                       'setdefault', 'add', 'discard', 'intersection_update', 'difference_update',
                       'symmetric_difference_update', '__setitem__', '__delitem__', '__iadd__', '__ior__'})
#: What reads what it is given and keeps none of it, by a builtin's name or the dotted name an import binds.
_READING = frozenset({'str', 'repr', 'int', 'bool', 'len', 'isinstance', 'issubclass', 'type', 'id', 'print', 'hash',
                      'format', 'getattr', 'hasattr', 'pathlib.Path', 'os.fspath', 'os.path.join',
                      'importlib.import_module', 'importlib.util.find_spec', 'importlib.util.spec_from_file_location'})


def _rooted(node: 'Optional[ast.AST]') -> 'Optional[str]':
    """The object a chain of attributes and items ``node`` reaches through its first item, by the dotted name of
    the name it starts at and the attributes before that item; :data:`None` where it starts at no name."""
    links = []  # type: list[ast.AST]
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        links.append(node)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts = [node.id]
    for link in reversed(links):
        if not isinstance(link, ast.Attribute):
            break
        parts.append(link.attr)
    return '.'.join(parts)


def _touches(dotted: 'str', chains: 'Iterable[str]') -> 'bool':
    """Whether the dotted ``dotted`` reaches into, or holds, one of ``chains``: one is the other's first parts."""
    parts = dotted.split('.')
    return any(parts[:len(other)] == other or other[:len(parts)] == parts for other in (c.split('.') for c in chains))


#: The calls giving a new value no item of which may be set, and the attributes and methods of a path giving one.
_INERT_CALLS = frozenset({'pathlib.Path', 'pathlib.PurePath', 'pathlib.PurePosixPath', 'pathlib.PosixPath', 'str',
                          'int', 'float', 'bool', 'bytes', 'os.fspath', 'os.path.join', 'os.path.dirname',
                          'os.path.abspath', 'os.path.basename'})
_INERT_PATH = frozenset({'resolve', 'absolute', 'parent', 'parents', 'name', 'stem', 'suffix', 'with_suffix',
                         'with_name', 'joinpath', 'expanduser'})


def _mutated(tree: 'ast.Module', paths: 'dict[str, tuple[str, ...]]',
             helpers: 'dict[str, ast.AST]') -> 'frozenset[str]':
    """The objects ``tree`` may change, by :func:`_rooted`'s dotted names.

    An object is changed where an item is set on or deleted from it, or a method of :data:`_MUTATORS` is called on
    it given anything but inert values, and an attribute of it where that attribute is set or deleted. An inert
    value, which this scan takes for no container, is a constant, a ``lambda``, a name only imports and constants
    bind or bound only to inert values, a chain off such a name, a call of :data:`_INERT_CALLS`, or an attribute or
    method of :data:`_INERT_PATH`, an item or an operation of inert values. Any other object is changed too where
    it is given a call but of :data:`_READING`, kept as a default, set as an item or attribute, or put anywhere
    else this scan does not follow. Where a name is changed, what it is bound to, iterated over, entered as, or got
    by a method of :data:`_LOOKUPS`, put in a display or what a helper it is bound to the result of returns is
    changed the same way. An operand, a test, an index, a return and what a statement discards only read it."""
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    found = set()  # type: set[str]
    escaped = set()  # type: set[str]
    aliases = {}  # type: dict[str, set[str]]
    bindings = _name_bindings(tree)

    def inert(value: 'Optional[ast.AST]', seen: 'frozenset[str]') -> 'bool':
        if isinstance(value, ast.Name):
            return value.id not in seen and steady(value.id, seen | {value.id})
        if isinstance(value, ast.BinOp):
            return inert(value.left, seen) and inert(value.right, seen)
        if isinstance(value, ast.Subscript):
            return inert(value.value, seen)
        if isinstance(value, ast.Call):
            head, _, rest = (_dotted(value.func) or '').partition('.')
            called = (['.'.join(part for part in (path, rest) if part) for path in paths[head]] if head in paths
                      else [head] if head and not rest and head not in bindings else [])
            if called and all(name in _INERT_CALLS for name in called):
                return True
            return (isinstance(value.func, ast.Attribute) and value.func.attr in _INERT_PATH
                    and inert(value.func.value, seen))
        if isinstance(value, ast.Attribute) and value.attr in _INERT_PATH:
            return inert(value.value, seen)
        dotted = _dotted(value) or ''
        return isinstance(value, (ast.Constant, ast.JoinedStr, ast.Lambda)) or dotted.partition('.')[0] in paths

    def steady(name: 'str', seen: 'frozenset[str]') -> 'bool':
        values = bindings.get(name, ())
        return bool(values) and all(
            name in paths if value is None else (_dotted(value) or '') in paths.get(name, ()) or inert(value, seen)
            for value in values)

    fixed = frozenset(name for name in bindings if steady(name, frozenset({name})))

    def escape(roots: 'set[str]') -> 'None':
        escaped.update(root for root in roots if root.partition('.')[0] not in fixed)

    def bind(target: 'ast.AST', roots: 'set[str]') -> 'None':
        for name in ast.walk(target):
            if isinstance(name, ast.Name):
                aliases.setdefault(name.id, set()).update(roots)

    def reading(call: 'ast.Call') -> 'bool':
        head, _, rest = (_dotted(call.func) or '').partition('.')
        if head in paths:
            return all('.'.join(part for part in (path, rest) if part) in _READING for path in paths[head])
        return not rest and head in _READING

    def place(top: 'ast.AST', roots: 'set[str]') -> 'None':
        parent = parents.get(id(top))
        if isinstance(parent, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Starred, ast.BoolOp)) or isinstance(
                parent, ast.IfExp) and parent.test is not top:
            place(parent, roots)
        elif isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and parent.value is top:
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            if all(isinstance(target, (ast.Name, ast.Tuple, ast.List)) for target in targets):
                for target in targets:
                    bind(target, roots)
            else:
                escape(roots)
        elif isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)) and parent.iter is top:
            bind(parent.target, roots)
        elif isinstance(parent, ast.withitem) and parent.context_expr is top:
            if parent.optional_vars is not None:
                bind(parent.optional_vars, roots)
        elif isinstance(parent, ast.keyword) or isinstance(parent, ast.Call) and parent.func is not top:
            call = parents.get(id(parent)) if isinstance(parent, ast.keyword) else parent
            if not (isinstance(call, ast.Call) and reading(call)):
                escape(roots)
        elif not isinstance(parent, (ast.BinOp, ast.UnaryOp, ast.Compare, ast.FormattedValue, ast.If, ast.While,
                                     ast.IfExp, ast.Assert, ast.Expr, ast.Return, ast.Yield, ast.YieldFrom,
                                     ast.Subscript, ast.Lambda, ast.Call)):
            escape(roots)

    def returned(helper: 'ast.AST') -> 'set[str]':
        values = [helper.body] if isinstance(helper, ast.Lambda) else [  # type: ignore[attr-defined]
            node.value for node in ast.walk(helper) if isinstance(node, (ast.Return, ast.Yield)) and node.value]
        roots = set()  # type: set[str]
        for node in (node for value in values for node in ast.walk(value) if isinstance(node, ast.Name)):
            top = node  # type: ast.AST
            while isinstance(parents.get(id(top)), ast.Attribute) and parents[id(top)].value is top:
                top = parents[id(top)]
            call = parents.get(id(top))
            if not (isinstance(call, ast.Call) and call.func is top and not (
                    isinstance(top, ast.Attribute) and top.attr in _LOOKUPS)):
                roots.update(root for root in [_rooted(top)] if root is not None)
        return roots

    for node in ast.walk(tree):
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.update(root for root in [_rooted(node if isinstance(node, ast.Attribute) else node.value)]
                         if root is not None)
        elif isinstance(node, ast.AugAssign):
            found.update(root for root in [_rooted(node.target)] if root is not None)
        elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Name) and node.value.func.id in helpers):
            if all(isinstance(target, (ast.Name, ast.Tuple, ast.List)) for target in node.targets):
                for target in node.targets:
                    bind(target, returned(helpers[node.value.func.id]))
            else:
                escape(returned(helpers[node.value.func.id]))
        if not (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)):
            continue
        top = node  # type: ast.AST
        while (isinstance(parents.get(id(top)), (ast.Attribute, ast.Subscript)) and parents[id(top)].value is top
               and isinstance(parents[id(top)].ctx, ast.Load)):
            top = parents[id(top)]
        root = _rooted(top)
        parent = parents.get(id(top))
        if isinstance(parent, ast.Call) and parent.func is top and isinstance(top, ast.Attribute):
            owner = _rooted(top.value)
            if owner is not None and top.attr in _MUTATORS and not all(
                    inert(arg, frozenset()) for arg in (*parent.args, *(keyword.value for keyword in parent.keywords))):
                found.add(owner)
            elif owner is not None and top.attr in _LOOKUPS:
                place(parent, {owner})
        elif root is not None and not (isinstance(parent, (ast.Attribute, ast.Subscript)) and parent.value is top):
            place(top, {root})
    while True:
        more = {root for name, roots in aliases.items() if _touches(name, found) for root in roots} - found
        wider = {root for name, roots in aliases.items() if _touches(name, escaped) for root in roots
                 if root.partition('.')[0] not in fixed} - escaped
        if not more and not wider:
            return frozenset(found | escaped)
        found |= more
        escaped |= wider


def _owners(tree: 'ast.Module', bound: 'dict[str, tuple[Optional[ast.expr], ...]]', modules: 'frozenset[str]',
            tables: 'frozenset[str]', importers: 'dict[str, frozenset[str]]',
            patchers: 'dict[str, frozenset[str]]', own: 'str') -> '_Owners':
    """The :class:`_Owners` of ``tree``, which binds each name to what ``bound`` holds."""
    imports = {}  # type: dict[str, list[str]]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.partition('.')[0]
                imports.setdefault(alias.asname or top, []).append(alias.name if alias.asname else top)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imports.setdefault(alias.asname or alias.name, []).append(
                    '.' * node.level + '.'.join(part for part in (node.module, alias.name) if part))
    paths = {name: tuple(found) for name, found in imports.items()
             if len(found) + sum(isinstance(value, ast.Constant) for value in bound[name]) == len(bound[name])}
    once = frozenset(name for name, values in bound.items() if len(values) == 1)
    helpers = {node.name: node for node in tree.body
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}  # type: dict[str, ast.AST]
    helpers.update((target.id, node.value) for node in tree.body if isinstance(node, ast.Assign)
                   and isinstance(node.value, ast.Lambda) for target in node.targets if isinstance(target, ast.Name))
    helpers = {name: node for name, node in helpers.items() if name in once}
    defined = once & {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and not node.decorator_list or isinstance(node, ast.ClassDef)
                      and not (node.decorator_list or node.bases or node.keywords)}
    values = {name: found[0] for name, found in bound.items() if name in once and found[0] is not None}
    written = _written(tree, tables, patchers, own, paths)
    return _Owners(modules, tables, importers, frozenset(bound), paths, defined, helpers, values,
                   _loose(tree, own, paths, values, helpers, patchers, written), written,
                   _mutated(tree, paths, helpers))


def _context(tree: 'ast.Module', own: 'str') -> 'tuple[_Owners, dict[str, frozenset[str]]]':
    """The :class:`_Owners` of ``tree``, read for the module ``own`` is the last part of the name of, and the names
    ``tree`` calls :mod:`unittest.mock`'s ``patch`` by, ``patch`` itself unless the module binds it otherwise."""
    patch = frozenset({'patch'})
    bound = _name_bindings(tree)
    patchers = _call_aliases(tree, patch)
    if 'patch' in bound and not any(value is not None and _pins.referenced(value, patch, patchers)
                                    for value in bound['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    importers = _call_aliases(tree, _IMPORTERS)
    tables = frozenset(name for name, values in bound.items()
                       if any(isinstance(value, ast.Attribute) and value.attr == 'modules' for value in values))
    modules = frozenset(alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                        for alias in node.names
                        if alias.asname and _names_module(alias.name, own) or alias.name == own)
    while True:
        found = modules | {alias for alias, values in bound.items()
                           if any(_the_module(value, modules, tables, importers, own) for value in values)}
        if found == modules:
            break
        modules = found
    return _owners(tree, bound, modules, tables, importers, patchers, own), patchers


def _repository(parts: 'tuple[str, ...]') -> 'Optional[tuple[Optional[pathlib.Path], tuple[str, ...]]]':
    """Where the dotted ``parts`` lead where the first names a module or package of this repository, a ``.py``
    file or a directory at :data:`~tests._workflows.ROOT`: the source of the deepest module they name, as an import
    finds it, :data:`None` for a package with no ``__init__.py``, and the attributes of it the rest name.
    :data:`None` where the first names none. A name a package's ``__init__.py`` binds, or where it imports ``*``,
    is an attribute of it, not its submodule."""
    base, source, package = ROOT, None, True  # type: pathlib.Path, Optional[pathlib.Path], bool
    for index, part in enumerate(parts):
        if index and source is not None and package:
            parsed = _parse(source)
            bindings = _name_bindings(parsed[1]) if parsed is not None else {part: ()}
            if part in bindings or '*' in bindings:
                return source, parts[index:]
        if package and (base / part).is_dir():
            base = base / part
            source = base / '__init__.py' if (base / '__init__.py').is_file() else None
        elif package and (base / f'{part}.py').is_file():
            source, package = base / f'{part}.py', False
        elif index:
            return source, parts[index:]
        else:
            return None
    return source, ()


@functools.lru_cache(maxsize=None)
def _repository_owners(source: 'pathlib.Path', own: 'str') -> 'Optional[_Owners]':
    """The :class:`_Owners` of the module of this repository at ``source``, read for the module ``own`` is the last
    part of the name of; :data:`None` where it cannot be read."""
    parsed = _parse(source)
    return None if parsed is None else _context(parsed[1], own)[0]


@functools.lru_cache(maxsize=None)
def _repository_writes(source: 'pathlib.Path') -> 'bool':
    """Whether the module of this repository at ``source`` may set an entry of ``sys.modules``: by its own
    statements (:func:`_own_writes`), or through a module of this repository an import in it, or in one it imports
    so in turn, may run (:func:`_imported_sources`)."""
    todo, seen = [source], {source}
    while todo:
        current = todo.pop()
        found = _imported_sources(current)
        if found is None or _own_writes(current):
            return True
        todo.extend(found - seen)
        seen |= found
    return False


def _module_sources(parts: 'tuple[str, ...]') -> 'frozenset[pathlib.Path]':
    """The sources of this repository an import of the dotted ``parts`` runs: each package's ``__init__.py`` on the
    way and the module they name, as far as they lead to one at :data:`~tests._workflows.ROOT`."""
    base, found = ROOT, set()  # type: pathlib.Path, set[pathlib.Path]
    for part in parts:
        if (base / part).is_dir():
            base = base / part
            if (base / '__init__.py').is_file():
                found.add(base / '__init__.py')
        else:
            if (base / f'{part}.py').is_file():
                found.add(base / f'{part}.py')
            break
    return frozenset(found)


@functools.lru_cache(maxsize=None)
def _imported_sources(source: 'pathlib.Path') -> 'Optional[frozenset[pathlib.Path]]':
    """The sources of this repository an import anywhere in the module at ``source`` may run: an ``import``, a
    ``from`` import, relative ones resolved against its package, and one of :data:`_IMPORTERS` or :data:`_LOADERS`,
    as ``pkgutil.resolve_name`` and ``runpy.run_module``, given a string it spells, first or by keyword; :data:`None`
    where it cannot be read, or imports by a name it cannot spell, which may run any.
    """
    parsed = _parse(source)
    if parsed is None:
        return None
    try:
        dotted = source.relative_to(ROOT).with_suffix('').parts
    except ValueError:
        dotted = ()
    package = dotted[:-1]
    importers = _call_aliases(parsed[1], _IMPORTERS | _LOADERS)
    found = set()  # type: set[pathlib.Path]
    for node in ast.walk(parsed[1]):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found |= _module_sources(tuple(alias.name.split('.')))
        elif isinstance(node, ast.ImportFrom):
            base = (package[:len(package) - node.level + 1] if node.level else ()) + tuple(
                (node.module or '').split('.') if node.module else ())
            found |= _module_sources(base)
            for alias in node.names:
                found |= _module_sources((*base, alias.name))
        elif isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS | _LOADERS, importers):
            given = node.args[0] if node.args else next(
                (keyword.value for keyword in node.keywords if keyword.arg in ('name', 'mod_name')), None)
            named = None if given is None or isinstance(given, ast.Starred) else _spelt(given, '')
            if named is None or named.startswith('.'):
                return None
            found |= _module_sources(tuple(named.replace(':', '.').split('.')))
    return frozenset(found - {source})


@functools.lru_cache(maxsize=None)
def _own_writes(source: 'pathlib.Path') -> 'bool':
    """Whether the module of this repository at ``source`` may set an entry of ``sys.modules`` by its own
    statements, as :func:`_written` reads it ``strict``, a name ``from sys import modules`` binds among its tables,
    or cannot be read."""
    parsed = _parse(source)
    if parsed is None:
        return True
    tree = parsed[1]
    patch = frozenset({'patch'})
    bound = _name_bindings(tree)
    imports = {}  # type: dict[str, list[str]]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.setdefault(alias.asname or alias.name.partition('.')[0], []).append(
                    alias.name if alias.asname else alias.name.partition('.')[0])
    paths = {name: tuple(found) for name, found in imports.items() if len(found) == len(bound.get(name, ()))}
    tables = frozenset(name for name, values in bound.items() if any(
        isinstance(value, ast.Attribute) and value.attr == 'modules' and _system(value.value, paths)
        for value in values)) | {alias.asname or alias.name for node in ast.walk(tree)
                                 if isinstance(node, ast.ImportFrom) and node.module == 'sys' and not node.level
                                 for alias in node.names if alias.name == 'modules'}
    if any(isinstance(node, ast.ImportFrom) and node.module == 'sys' and any(alias.name == '*' for alias in node.names)
           for node in ast.walk(tree)):
        tables |= {'modules'}
    return bool(_written(tree, tables, _call_aliases(tree, patch), '', paths, strict=True))


def _where_bound(parts: 'tuple[str, ...]', own: 'str', seen: 'frozenset[str]',
                 read: 'Callable[[ast.AST, str, _Owners, tuple[str, ...], frozenset[str]], bool]') -> 'bool':
    """Whether what the dotted ``parts`` reach, an import reaching the first, passes ``read``: anything off a
    module of no package of this repository does, and a module of one; an attribute of one is ``read`` in its
    source, the rest of ``parts`` its chain, where no cycle leads back to it. None does where a module of this
    repository its first parts name, a package's ``__init__.py`` among them, may set an entry of ``sys.modules``,
    or one it imports may, in turn (:func:`_repository_writes`), since what an import finds is then not read."""
    found = _repository(parts)
    if found is not None and any(
            source is not None and _repository_writes(source)
            for source in {(_repository(parts[:index]) or (None,))[0] for index in range(1, len(parts) + 1)}):
        return False
    if found is None or not found[1]:
        return True
    source, rest = found
    owners = None if source is None else _repository_owners(source, own)
    key = f'{source}:{rest[0]}'
    return owners is not None and key not in seen and read(ast.Name(id=rest[0], ctx=ast.Load()), own, owners,
                                                           rest[1:], seen | {key})


#: The modules a name bound to which, or to an attribute of one, a helper whose result owns a ``patch.object`` may not
#: read, since each holds ways to reach a module by name.
_SYSTEM = frozenset({'sys', 'importlib', 'unittest', 'mock', 'builtins'})

#: What a helper whose result owns a ``patch.object`` may call, by the dotted name an import binds it to or by a
#: builtin's name: each gives a new object, a string, a module a string names, or nothing.
_CALLS = frozenset({'str', 'repr', 'int', 'bool', 'len', 'tuple', 'list', 'dict', 'set', 'frozenset', 'sorted',
                    'pathlib.Path', 'importlib.import_module', 'importlib.util.find_spec',
                    'importlib.util.spec_from_file_location', 'importlib.util.module_from_spec',
                    'types.SimpleNamespace', 'sys.path.insert', 'sys.path.append', 'sys.path.remove',
                    'os.fspath', 'os.path.join'})
#: The methods such a helper may call on what it builds, by name: a loader's, and a path's.
_METHODS = frozenset({'exec_module', 'resolve'})


def _given(helper: 'ast.AST', call: 'Optional[ast.Call]') -> 'ast.AST':
    """``helper`` as ``call`` runs it: each parameter bound only as one, given a constant by ``call``, replaced by
    it."""
    if call is None:
        return helper
    given = dict(zip((arg.arg for arg in (*helper.args.posonlyargs, *helper.args.args)),  # type: ignore[attr-defined]
                     call.args))
    given.update((keyword.arg, keyword.value) for keyword in call.keywords if keyword.arg is not None)
    once = _name_bindings(helper)  # type: ignore[arg-type]
    strings = {name: value.value for name, value in given.items() if len(once.get(name, ())) == 1
               and isinstance(value, ast.Constant)}

    class Given(ast.NodeTransformer):
        def visit_Name(self, node: 'ast.Name') -> 'ast.AST':
            if node.id in strings:
                return ast.copy_location(ast.Constant(strings[node.id]), node)
            return node

    return Given().visit(copy.deepcopy(helper)) if strings else helper


def _stringy(node: 'ast.AST') -> 'bool':
    """Whether ``node`` builds a string: an f-string, a ``+`` or ``%`` with a string on its left or right, or
    ``str.format`` or ``str.join`` called on a string or on ``str``."""
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return any(isinstance(side, ast.JoinedStr) or isinstance(side, ast.Constant) and isinstance(side.value, str)
                   for side in (node.left, node.right))
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('format', 'join')
            and (isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str)
                 or isinstance(node.func.value, ast.Name) and node.func.value.id == 'str'))


def _own_locals(node: 'ast.AST') -> 'frozenset[str]':
    """The names a ``def`` or ``lambda`` binds in its own scope, its parameters among them, but none it declares
    ``global`` or ``nonlocal``; none for anything else, whose names are the module's. A name bound in a scope
    within, of a ``def``, ``lambda``, ``class`` or comprehension, is not one of them."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        return frozenset()
    names = set(_parameter_names(node.args))
    declared = set()  # type: set[str]
    for inner in _scope_nodes(node.body if isinstance(node.body, list) else [node.body]):
        if isinstance(inner, ast.Name) and not isinstance(inner.ctx, ast.Load):
            names.add(inner.id)
        elif isinstance(inner, (ast.Import, ast.ImportFrom)):
            names.update(alias.asname or alias.name.partition('.')[0] for alias in inner.names)
        elif isinstance(inner, (ast.Global, ast.Nonlocal)):
            declared.update(inner.names)
        elif isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                                ast.MatchAs, ast.MatchStar)) and inner.name is not None:
            names.add(inner.name)
        elif isinstance(inner, ast.MatchMapping) and inner.rest is not None:
            names.add(inner.rest)
    return frozenset(names - declared)


def _callable(call: 'ast.Call', local: 'frozenset[str]', owners: '_Owners') -> 'bool':
    """Whether a helper whose locals are ``local`` may make ``call``: one building a string (:func:`_stringy`); of a
    helper of ``owners``, which is read in turn, or ``getattr``; of one of :data:`_CALLS`, a builtin the module does
    not bind or the dotted name an import binds a name to, with the attributes off it; or of a method of
    :data:`_METHODS` on what is not an import."""
    func = call.func
    if _stringy(call):
        return True
    if isinstance(func, ast.Name):
        if func.id in local:
            return False
        if func.id in owners.paths:
            return all(path in _CALLS for path in owners.paths[func.id])
        return func.id in owners.helpers or func.id == 'getattr' or func.id in _CALLS and func.id not in owners.bound
    head, _, rest = (_dotted(func) or '').partition('.')
    if rest and head not in local and head in owners.paths:
        return all(f'{path}.{rest}' in _CALLS for path in owners.paths[head])
    return isinstance(func, ast.Attribute) and func.attr in _METHODS


def _clean_import(name: 'ast.AST', own: 'str', owners: '_Owners', chain: 'tuple[str, ...]',
                  seen: 'frozenset[str]') -> 'bool':
    """Whether a helper reading the ``chain`` of attributes off the import ``name`` reads nothing that may be the
    module itself: no relative import, no import with a part naming the module or one of :data:`_REACHING`, and,
    off a module of this repository, an attribute :func:`clean <_clean>` where it is bound."""
    for path in owners.paths[name.id]:  # type: ignore[attr-defined]
        parts = tuple(path.split('.'))
        if path.startswith('.') or own in parts or _REACHING & set(parts) or not _where_bound(
                (*parts, *chain), own, seen, lambda node, own, owners, _, seen: _clean(node, own, owners, seen)):
            return False
    return True


def _clean(node: 'ast.AST', own: 'str', owners: '_Owners', seen: 'frozenset[str]' = frozenset()) -> 'bool':
    """Whether ``node``, and each helper of ``owners`` it calls by name, gives nothing that is the module itself or
    holds it, so far as this scan can tell: it reads none of :data:`_REACHING`, no name of ``owners.modules``, no
    attribute or string with a part naming the module, no attribute of ``owners.loose``, an import only as
    :func:`_clean_import` allows, and of the module's other names only a helper it calls or one bound once to what
    is clean and :attr:`changed <_Owners.mutated>` nowhere, which is read in turn, its own locals
    (:func:`_own_locals`) aside; it reads an attribute through ``getattr`` only by a string it :func:`spells
    <_spelt>`, every string it builds is spelt and neither of these, it makes only a call :func:`_callable` allows,
    it asks :data:`_PROBES` and :data:`_IMPORTERS` only for a module a string names, and, where ``sys.modules`` is
    :attr:`written <_Owners.written>`, imports nothing."""
    local = _own_locals(node)
    parents = {id(child): parent for parent in ast.walk(node) for child in ast.iter_child_nodes(parent)}
    calls = {id(inner.func): inner for inner in ast.walk(node) if isinstance(inner, ast.Call)}
    for inner in ast.walk(node):
        if (isinstance(inner, ast.Name) and (inner.id in _REACHING or inner.id in owners.modules)
                or isinstance(inner, ast.Attribute) and (inner.attr in _REACHING or inner.attr == own)
                or isinstance(inner, ast.Constant) and isinstance(inner.value, str)
                and (_REACHING & set(inner.value.split('.')) or own in inner.value.split('.'))):
            return False
        if _stringy(inner):
            spelt = _spelt(inner, own)
            if spelt is None or _REACHING & set(spelt.split('.')) or own in spelt.split('.'):
                return False
        if isinstance(inner, ast.Attribute) and ('*' in owners.loose or inner.attr in owners.loose):
            return False
        if isinstance(inner, ast.Name) and inner.id not in local:
            name, call = inner.id, calls.get(id(inner))
            chain, above = [], parents.get(id(inner))  # type: list[str], Optional[ast.AST]
            while isinstance(above, ast.Attribute):
                chain.append(above.attr)
                above = parents.get(id(above))
            if (name in owners.paths or name in owners.values) and _touches('.'.join((name, *chain)), owners.mutated):
                return False
            if name in owners.paths:
                if not _clean_import(inner, own, owners, tuple(chain), seen):
                    return False
            elif name in owners.values and any(path.partition('.')[0] in _SYSTEM for path in owners.paths.get(
                    getattr(_chained(owners.values[name]), 'id', ''), ())):
                return False
            elif name in owners.helpers and call is not None or name in owners.values:
                read = _given(owners.helpers[name], call) if name in owners.helpers else owners.values[name]
                if name not in seen and not _clean(read, own, owners, seen | {name}):
                    return False
            elif name in owners.bound:
                return False
            elif name == 'getattr':
                if call is None or len(call.args) < 2 or _spelt(call.args[1], own) is None:
                    return False
        if isinstance(inner, ast.Call) and not _callable(inner, local, owners):
            return False
        asking = isinstance(inner, ast.Call) and _pins.referenced(inner.func, _PROBES | _IMPORTERS, owners.importers)
        if asking and not (inner.args and isinstance(inner.args[0], ast.Constant)  # type: ignore[union-attr]
                           and isinstance(inner.args[0].value, str)):  # type: ignore[union-attr]
            return False
        if owners.written and (isinstance(inner, (ast.Import, ast.ImportFrom)) or isinstance(inner, ast.Call)
                               and _pins.referenced(inner.func, _IMPORTERS, owners.importers)):
            return False
    return True


def _chained(node: 'Optional[ast.AST]') -> 'Optional[ast.AST]':
    """What a chain of attributes and items ``node`` is starts at."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node


def _imported(path: 'str', own: 'str', owners: '_Owners', chain: 'tuple[str, ...]',
              seen: 'frozenset[str]') -> 'bool':
    """Whether the ``chain`` of attributes off what an import of the dotted ``path`` binds is not the module
    itself: the import absolute, no part of ``path`` naming the module, no part after its first an attribute of
    ``owners.loose``, no entry of ``owners.written`` it may find (:func:`_affected`), and, off a module of this
    repository, :func:`foreign <_foreign>` where it is bound (:func:`_where_bound`)."""
    parts = (*path.split('.'), *chain)
    return (not path.startswith('.') and own not in parts and not owners.loose & set(parts[1:])
            and not _affected(path, owners.written) and _where_bound(parts, own, seen, _foreign))


def _target(text: 'str', own: 'str', owners: '_Owners') -> 'bool':
    """Whether what the dotted string ``text`` names, as :func:`pkgutil.resolve_name` finds a target of
    :mod:`unittest.mock`, is not the module itself, as :func:`_foreign` reads the chain of its other parts off a name
    an import of its first binds, a ``:`` parting two as a ``.`` does. Through a part :func:`naming the module
    <_names_module>`, it is the chain of the rest off the name of the module it starts at, so the module itself where
    no part follows, unless a part comes before it and the module may set an attribute of its name or of a part
    between, or those before it lead to an attribute of a module of this repository (:func:`_repository`), as
    ``'tests._one.X.test_read'`` does, so that it may be anything; and a string that raises, holding
    :data:`_RAISES`, names nothing."""
    parts = text.replace(':', '.').split('.')
    if _RAISES in text:
        return True
    if own in parts:
        at = parts.index(own)
        before = _repository(tuple(parts[:at])) if at else None
        if owners.loose & set(parts[1:at + 1]) or before is not None and before[1]:
            return False
        rest = parts[at + 1:]
        return bool(rest) and _foreign(ast.Name(id=rest[0], ctx=ast.Load()), own, owners, tuple(rest[1:]))
    return '*' not in owners.loose and _imported(parts[0], own, owners, tuple(parts[1:]), frozenset())


def _foreign(node: 'Optional[ast.AST]', own: 'str', owners: '_Owners', chain: 'tuple[str, ...]' = (),
             seen: 'frozenset[str]' = frozenset()) -> 'bool':
    """Whether ``node``, then the attributes ``chain`` names, which :func:`_the_module` does not take for the module
    itself, is not it, so far as this scan can tell. None of ``chain``, nor a name ``node`` is, may be an attribute
    of ``owners.loose``, since each is an attribute of an object a store may set, the name one of the module's;
    then it is a value of :data:`_NEW`; a ``def`` or ``class`` of ``owners.defined``, not an attribute of one, which
    may be anything; a chain none of whose parts names the module, off what a :func:`clean <_clean>` helper
    returns; off a name only imports bind, each import as :func:`_imported` allows; or off the entry a string spells
    of ``sys.modules``, as an attribute of an imported ``sys``, got by ``getattr`` or a name of ``owners.tables``,
    subscripted or looked up by a method of :data:`_LOOKUPS`, or what :data:`_IMPORTERS` return given one, an entry
    of no part naming the module nor :attr:`written <_Owners.written>`, read off a module of this repository as an
    import is; or a name bound once to such a value, the chain read off it."""
    if isinstance(node, ast.Attribute):
        return _foreign(node.value, own, owners, (node.attr, *chain), seen)
    if '*' in owners.loose or owners.loose & {*chain, *([node.id] if isinstance(node, ast.Name) else [])}:
        return False
    if isinstance(node, _NEW):
        return True
    if isinstance(node, ast.Name):
        name = node.id
        if name in owners.paths:
            return all(_imported(path, own, owners, chain, seen) for path in owners.paths[name])
        if name in owners.defined:
            return not chain
        value = owners.values.get(name)
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in owners.helpers:
            return own not in chain and _clean(value, own, owners)
        return value is not None and name not in seen and _foreign(value, own, owners, chain, seen | {name})
    if isinstance(node, ast.Subscript):
        key, table = node.slice, node.value  # type: Optional[ast.AST], Optional[ast.AST]
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _LOOKUPS:
        key, table = (node.args[0] if node.args else None), node.func.value
        if len(node.args) > 1 and not _foreign(node.args[1], own, owners, chain, seen):
            return False
    elif isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS, owners.importers):
        key, table = (node.args[0] if node.args else None), None
    else:
        return False
    if isinstance(table, ast.Call) and isinstance(table.func, ast.Name) and table.func.id == 'getattr' and len(
            table.args) == 2 and isinstance(table.args[1], ast.Constant) and table.args[1].value == 'modules':
        table = ast.Attribute(value=table.args[0], attr='modules', ctx=ast.Load())
    if table is not None and not (
            isinstance(table, ast.Attribute) and table.attr == 'modules' and isinstance(table.value, ast.Name)
            and set(owners.paths.get(table.value.id, ())) == {'sys'}
            or isinstance(table, ast.Name) and table.id in owners.tables):
        return False
    spelt = _spelt(key, own)
    return (spelt is not None and own not in (*spelt.split('.'), *chain) and not _affected(spelt, owners.written)
            and _where_bound((*spelt.split('.'), *chain), own, seen, _foreign))


#: The dotted names of :mod:`unittest.mock`.
_MOCKS = frozenset({'unittest.mock', 'mock'})


def _mocked(node: 'Optional[ast.AST]', owners: '_Owners') -> 'bool':
    """Whether ``node`` is a dotted name off an import that spells one of :data:`_MOCKS`."""
    head, _, rest = (_dotted(node) or '').partition('.')
    return any('.'.join(part for part in (path, rest) if part) in _MOCKS for path in owners.paths.get(head, ()))


def _patching(name: 'object', mocked: 'bool') -> 'bool':
    """Whether ``name`` is an attribute that may patch, other than :mod:`unittest.mock`'s own ``patch`` where
    ``mocked`` says it hangs off that: one holding ``patch``, as ``_patch_object`` and ``patcher`` do, or one this
    scan cannot spell."""
    return not isinstance(name, str) or 'patch' in name and not (name == 'patch' and mocked)


def _repository_name(path: 'str', name: 'object', owners: '_Owners', own: 'str') -> 'bool':
    """Whether the attribute ``name`` of what an import of the dotted ``path`` binds is no patcher, so far as this
    scan can tell: the import absolute, of no entry :attr:`written <_Owners.written>`, no part after its first an
    attribute of ``owners.loose``, and ``path`` a module of this repository (:func:`_repository`); then ``name`` a
    module of it too, or a ``def`` or ``class`` of its :attr:`~_Owners.defined` that neither it nor the module
    itself may set (:attr:`~_Owners.loose`). A ``name`` this scan cannot spell may be any of its names, so is no
    patcher only where that module is :func:`free of one <_patcher_free>`."""
    parts = tuple(path.split('.'))
    found = None if path.startswith('.') or owners.loose & set(parts[1:]) or _affected(
        path, owners.written) else _repository(parts)
    if found is None or found[1]:
        return False
    if not isinstance(name, str):
        return found[0] is None or _patcher_free(found[0])
    inner = _repository((*parts, name))
    if inner is not None and not inner[1]:
        return True
    there = None if found[0] is None else _repository_owners(found[0], own)
    return (there is not None and inner == (found[0], (name,)) and name in there.defined
            and not {'*', name} & (there.loose | owners.loose))


#: The modules a module of this repository binds nothing of by its own statements where a ``getattr`` of it by a
#: name this scan cannot spell is read as no patcher.
_PATCHING = frozenset({'unittest', 'mock', 'sys', 'importlib', 'builtins'})


def _top_bindings(tree: 'ast.Module') -> 'dict[str, list[ast.AST]]':
    """Each name ``tree`` binds at its top level, and each statement or value binding it: a ``def`` or ``class``,
    an ``import``, the value of an assignment, or the statement binding it any other way."""
    scope = list(_scope_nodes(tree.body))
    statements = {id(child): node for node in scope if isinstance(node, ast.stmt) for child in ast.walk(node)}
    assigned = {id(target): node.value for node in scope if isinstance(node, (ast.Assign, ast.AnnAssign))
                and node.value is not None
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])}
    top = {}  # type: dict[str, list[ast.AST]]
    for node in scope:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top.setdefault(node.name, []).append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                top.setdefault(alias.asname or alias.name.partition('.')[0], []).append(node)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            top.setdefault(node.id, []).append(assigned.get(id(node)) or statements.get(id(node), node))
    return top


#: What a value or a ``def`` a module of this repository binds may not read, by name or attribute, for
#: :func:`_patcher_free` to take it for no patcher, since each may reach one by a string.
_FETCHING = frozenset({'__import__', 'eval', 'exec', '__builtins__', 'modules', 'import_module', 'globals', 'vars',
                       'locals', '__dict__', '__getattribute__', '__getattr__', 'attrgetter', 'methodcaller'})


@functools.lru_cache(maxsize=None)
def _patcher_free(source: 'pathlib.Path', name: 'Optional[str]' = None,
                  seen: 'frozenset[tuple[pathlib.Path, Optional[str]]]' = frozenset()) -> 'bool':
    """Whether the name ``name`` the module of this repository at ``source`` binds, or every name it binds where
    ``name`` is :data:`None`, may be no patcher nor reach one, as :data:`_PATCHING` holds them, so far as the
    module's own top-level statements tell: the module can be read, binds no module ``__getattr__``, no alias of
    ``setattr`` and reaches no namespace (:func:`_namespace_written`); and each binding of the name is a ``def`` or
    ``class``; an ``import`` of no module of :data:`_PATCHING` binding no name holding ``patch``; a ``from``
    import, absolute and of no module of :data:`_PATCHING`, of a module of this repository, of a name of one free
    so in turn, or of another name not holding ``patch``; a star import of a module of this repository free so for
    the name, or for every name; or an assigned value that :func:`reaches none <_reaches_free>`, and, for a name
    holding ``patch``, is one of :data:`_NEW` or what a call of :data:`_CALLS` gives. A name bound any other way
    may be anything, as may one a star import of a module outside this repository may bind."""
    parsed = _parse(source)
    if parsed is None:
        return False
    tree = parsed[1]
    top = _top_bindings(tree)
    if '__getattr__' in top or _namespace_written(tree) or set(_call_aliases(tree, _SETTERS)) - {'setattr'}:
        return False
    for alias, bindings in top.items() if name is None else [(name, [*top.get(name, []), *top.get('*', [])])]:
        for node in bindings:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(node, ast.Import):
                if any((entry.asname or entry.name.partition('.')[0]) == alias
                       and entry.name.partition('.')[0] in _PATCHING for entry in node.names) or 'patch' in alias:
                    return False
            elif isinstance(node, ast.ImportFrom):
                entry = next(entry for entry in node.names if (entry.asname or entry.name) in (alias, '*'))
                if node.level or (node.module or '').partition('.')[0] in _PATCHING:
                    return False
                if entry.name == '*':
                    star = _repository(tuple(node.module.split('.')))
                    key = None if star is None or star[1] else (star[0], None if alias == '*' else alias)
                    if key is None or key in seen or key[0] is not None and not _patcher_free(
                            key[0], key[1], seen | {(source, alias)}):
                        return False
                    continue
                found = _repository((*node.module.split('.'), entry.name))
                key = (found[0], found[1][0]) if found is not None and found[0] is not None and found[1] else None
                if (found is None and 'patch' in alias or found is not None and found[1] and (
                        key is None or key in seen or not _patcher_free(key[0], key[1], seen | {(source, alias)}))):
                    return False
            elif not isinstance(node, ast.expr) or not _reaches_free(node, source, alias, top, seen) or (
                    'patch' in alias and not (isinstance(node, _NEW) or isinstance(node, ast.Call)
                                              and isinstance(node.func, ast.Name) and node.func.id in _CALLS)):
                return False
    return True


def _reaches_free(node: 'ast.AST', source: 'pathlib.Path', alias: 'str', top: 'dict[str, list[ast.AST]]',
                  seen: 'frozenset[tuple[pathlib.Path, Optional[str]]]') -> 'bool':
    """Whether the value ``node`` the module of this repository at ``source`` binds ``alias`` to, or the body of a
    ``def`` it calls, reaches no patcher, as :func:`_patcher_free` reads one: it reads no name or attribute holding
    ``patch`` or of :data:`_FETCHING`, reaches ``getattr`` only as a call of it by a constant name, imports no module of
    :data:`_PATCHING` or of this repository, nor anything relatively, nor a name of a module of this repository not
    free in turn; each name the module binds it reads is free so in turn, each ``def`` of the module it calls
    reaching none so in turn, and a chain of attributes off one an ``import`` of a module of this repository binds
    leads to a name free so in turn."""
    parents = {id(child): parent for parent in ast.walk(node) for child in ast.iter_child_nodes(parent)}
    for read in ast.walk(node):
        if isinstance(read, ast.Import) and any(
                entry.name.partition('.')[0] in _PATCHING or _repository(tuple(entry.name.split('.'))) is not None
                for entry in read.names):
            return False
        if isinstance(read, ast.ImportFrom):
            if read.level or (read.module or '').partition('.')[0] in _PATCHING:
                return False
            for entry in read.names:
                found = _repository((*read.module.split('.'), entry.name))
                if found is not None and found[1] and (
                        found[0] is None or (found[0], found[1][0]) in seen
                        or not _patcher_free(found[0], found[1][0], seen | {(source, alias)})):
                    return False
        if (isinstance(read, ast.Call) and isinstance(read.func, ast.Name) and read.func.id == 'getattr'
                and not (len(read.args) > 1 and isinstance(read.args[1], ast.Constant))):
            return False
        named = read.id if isinstance(read, ast.Name) else read.attr if isinstance(read, ast.Attribute) else ''
        if named == 'getattr' and not (isinstance(parents.get(id(read)), ast.Call) and parents[id(read)].func is read):
            return False
        if 'patch' in named or named in _FETCHING:
            return False
        if not isinstance(read, ast.Name) or read.id not in top or read.id == alias:
            continue
        if (source, read.id) in seen or not _patcher_free(source, read.id, seen | {(source, alias)}):
            return False
        chain = read  # type: ast.AST
        while isinstance(parents.get(id(chain)), ast.Attribute):
            chain = parents[id(chain)]
        found = _repository(tuple((_dotted(chain) or '').split('.'))) if any(
            isinstance(bound, ast.Import) for bound in top[read.id]) else None
        if found is not None and found[1] and (found[0] is None or (found[0], found[1][0]) in seen or not _patcher_free(
                found[0], found[1][0], seen | {(source, alias)})):
            return False
        if isinstance(parents.get(id(read)), ast.Call) and parents[id(read)].func is read and any(
                isinstance(bound, (ast.FunctionDef, ast.AsyncFunctionDef)) and not _reaches_free(
                    bound, source, read.id, top, seen | {(source, alias)}) for bound in top[read.id]):
            return False
    return True


def _repository_call(node: 'ast.Call', owners: '_Owners', own: 'str') -> 'bool':
    """Whether what the call ``node`` calls may be a patcher, or ``getattr``, a module of this repository binds, so
    that what the call does is not read: a name only imports bind, or a chain of attributes off one, that an import
    relatively binds, or that leads through an import to a value a module of this repository binds that is not
    :func:`free of one <_patcher_free>`, as ``q = mock.patch.object`` and ``g = getattr`` are not. A module, a
    ``def`` or ``class``, and, for an attribute of it, a name every binding of which is what a call there returns,
    are not read, as what a function of another module does is not."""
    head, _, rest = (_dotted(node.func) or '').partition('.')
    for path in owners.paths.get(head, ()):
        if path.startswith('.'):
            return True
        found = _repository(tuple('.'.join(part for part in (path, rest) if part).split('.')))
        if found is None or not found[1]:
            continue
        defined, made = (frozenset(), frozenset()) if found[0] is None else _def_names(found[0])
        if found[1][0] in (made if len(found[1]) > 1 else defined):
            continue
        if found[0] is None or not _patcher_free(found[0], found[1][0]):
            return True
    return False


@functools.lru_cache(maxsize=None)
def _def_names(source: 'pathlib.Path') -> 'tuple[frozenset[str], frozenset[str]]':
    """The names the module of this repository at ``source`` binds at its top level only to a ``def`` or
    ``class``, and those it binds only to one or to what a call returns, as :func:`_repository_call` reads them;
    none where it cannot be read."""
    parsed = _parse(source)
    top = {} if parsed is None else _top_bindings(parsed[1])
    defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return (frozenset(name for name, bound in top.items() if bound and all(isinstance(each, defs) for each in bound)),
            frozenset(name for name, bound in top.items()
                      if bound and all(isinstance(each, (*defs, ast.Call)) for each in bound)))


def _unpatching(node: 'Optional[ast.AST]', name: 'object', owners: '_Owners', own: 'str') -> 'bool':
    """Whether the attribute ``name`` off ``node`` is no patcher, as :func:`_repository_name` reads it: ``node``
    a dotted chain off a name only imports bind, each import a module of this repository with the chain."""
    head, _, rest = (_dotted(node) or '').partition('.')
    return head in owners.paths and all(_repository_name('.'.join(part for part in (path, rest) if part), name,
                                                         owners, own) for path in owners.paths[head])


def _dict_reaches(node: 'Optional[ast.AST]', own: 'str', owners: '_Owners',
                  bound: 'dict[str, tuple[Optional[ast.expr], ...]]') -> 'bool':
    """Whether the ``in_dict`` ``node`` given ``patch.dict`` may be the namespace of the module itself.
    ``globals()`` and ``locals()`` are, and a ``__dict__``, or what ``vars`` gives, of what is not :func:`foreign
    <_foreign>`. ``sys.modules`` itself is not, nor a string :func:`spelt <_spelt>` from constants, or a name every
    binding of which binds one, that names what :func:`_target` tells from the module. Anything else is unless it
    is foreign."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _NAMESPACE_WRITERS:
        return not node.args or not _foreign(node.args[0], own, owners)
    if isinstance(node, ast.Attribute) and node.attr == '__dict__':
        return not _foreign(node.value, own, owners)
    if (isinstance(node, ast.Attribute) and node.attr == 'modules' and isinstance(node.value, ast.Name)
            and set(owners.paths.get(node.value.id, ())) == {'sys'}
            or isinstance(node, ast.Name) and node.id in owners.tables):
        return False
    strings = list(bound.get(node.id, ())) if isinstance(node, ast.Name) else [node]
    if strings and all(isinstance(value, ast.Constant) and isinstance(value.value, str)
                       or value is not None and _stringy(value) for value in strings):
        spelt = [_spelt(value, own) for value in strings]
        return any(text is None or not _target(text, own, owners) for text in spelt)
    return not _foreign(node, own, owners)


def _patched(tree: 'ast.Module', own: 'str') -> 'frozenset[str]':
    """The names of the module itself, ``own`` the last part of its name, that ``tree`` patches through
    :mod:`unittest.mock`, ``*`` standing for any: the attribute ``patch.object`` is given with :func:`the module
    <_the_module>`, each keyword ``patch.multiple`` is given with it or a string naming it, and the last part of a
    string ``patch`` is given whose rest, a ``:`` read as a ``.``, names it, called, entered or decorating alike, a
    string :func:`spelt <_spelt>` with ``__name__`` too, or names an entry of ``sys.modules`` it may set
    (:attr:`_Owners.written`). A target ``patch`` is given that cannot be spelt, one given through ``*`` or ``**`` to
    any of them, and ``patch`` reached any way but a call or a name bound to it, as through a list or
    ``functools.partial``, or as an attribute but ``object``, ``multiple``, ``dict`` and ``stopall``, as
    ``patch.__call__``, patch any name, as does a ``patch.object`` owner that is not :func:`foreign <_foreign>`, and so
    does a string ``patch`` or ``patch.multiple`` is given whose owner :func:`_target` cannot tell from the module. The
    module is reached through a name as well: one an ``import`` of it binds, or one a binding of which binds it, through
    a chain of such names too. An attribute or keyword it cannot read patches any name; another module or object it can
    tell from the module patches none. ``patch.dict`` of ``globals()`` patches the keys it sets, of what :func:`may be
    the module's namespace <_dict_reaches>` any name, as does any attribute, imported name or ``getattr`` name
    :func:`that may patch <_patching>`, whatever it is off, but a name of a module of this repository
    :func:`_unpatching` reads as no patcher, and a call of a name of one that :func:`_repository_call` cannot tell
    from a patcher. ``__main__`` is not taken for the module, which pytest never runs as a script. ``getattr`` called
    any other way is read as called by that name, on a copy of ``tree`` :func:`_getattrs` spells so; reached any way
    that does not read, as ``operator.attrgetter`` and ``operator.methodcaller`` too (:func:`_getattr_loose`), or
    given its object or name through ``*`` or ``**``, it patches any name."""
    patch = frozenset({'patch'})
    tree = _getattrs(copy.deepcopy(tree))
    loose = _getattr_loose(tree)
    owners, patchers = _context(tree, own)
    bound = _name_bindings(tree)
    modules, tables, importers = owners.modules, owners.tables, owners.importers

    patched = {'*'} if loose or any(
        isinstance(node, ast.Attribute) and _patching(node.attr, _mocked(node.value, owners))
        and not _unpatching(node.value, node.attr, owners, own)
        or isinstance(node, ast.ImportFrom) and any(
            _patching(alias.name, node.module in _MOCKS and not node.level) and not (
                node.module and _repository_name('.' * node.level + node.module, alias.name, owners, own))
            for alias in node.names)
        or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
        and _unpacked(node)
        or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
        and len(node.args) > 1 and _patching(_spelt(node.args[1], own), _mocked(node.args[0], owners)
                                             and isinstance(node.args[1], ast.Constant))
        and not _unpatching(node.args[0], _spelt(node.args[1], own), owners, own)
        or isinstance(node, ast.Call) and _repository_call(node, owners, own)
        for node in ast.walk(tree)) else set()  # type: set[str]
    called = set()  # type: set[int]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called.update((id(node.func), id(getattr(node.func, 'value', node.func))))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None and all(
                isinstance(target, ast.Name) and target.id in patchers
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])):
            called.add(id(node.value))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            if isinstance(node, ast.expr) and id(node) not in called and _pins.referenced(node, patch, patchers):
                patched.add('*')
            continue
        func = node.func
        target = _argument(node, 0, 'target')
        unread = (isinstance(target, ast.Starred)
                  or target is None and any(keyword.arg is None for keyword in node.keywords))
        string = _spelt(target, own)
        method = func.attr if isinstance(func, ast.Attribute) and _pins.referenced(func.value, patch, patchers) else ''
        if method in ('object', 'multiple') and unread or method not in ('', 'object', 'multiple', 'dict', 'stopall'):
            patched.add('*')
        elif method == 'object':
            if _the_module(target, modules, tables, importers, own):
                attribute = _argument(node, 1, 'attribute')
                given = attribute.value if isinstance(attribute, ast.Constant) else None
                patched.add(given if isinstance(given, str) else '*')
            elif not _foreign(target, own, owners):
                patched.add('*')
        elif method == 'dict':
            in_dict = _argument(node, 0, 'in_dict')
            if _dict_reaches(in_dict, own, owners, bound):
                patched.update(_dict_keys(node) if isinstance(in_dict, ast.Call) and not in_dict.args
                               and isinstance(in_dict.func, ast.Name) and in_dict.func.id == 'globals' else {'*'})
        elif method == 'multiple':
            if (_the_module(target, modules, tables, importers, own) or _maybe_module(target, own)
                    or string is not None and _affected(string, owners.written)):
                patched.update(keyword.arg or '*' for keyword in node.keywords if keyword.arg not in _PATCH_OPTIONS)
            elif string is not None and not _target(string, own, owners):
                patched.add('*')
        elif _pins.referenced(func, patch, patchers) and string is None and (target is not None or unread):
            patched.add('*')
        elif _pins.referenced(func, patch, patchers) and string is not None:
            owner, _, attribute_name = string.rpartition('.')
            owner = owner.replace(':', '.')
            if _names_module(owner, own) or _affected(owner, owners.written):
                patched.add(attribute_name)
            elif owner and not _target(owner, own, owners):
                patched.add('*')
    return frozenset(patched)


def _around(tree: 'ast.Module') -> 'dict[int, frozenset[str]]':
    """Each ``def`` and ``class`` of ``tree``, by ``id``, and the names bound in the scopes around it short of the
    module: a ``class`` body's, as its methods' decorators read them, and a function's, its parameters too."""
    found = {}  # type: dict[int, frozenset[str]]
    todo = [(statement, frozenset()) for statement in tree.body]  # type: list[tuple[ast.AST, frozenset[str]]]
    while todo:
        node, around = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            found[id(node)] = around
            body = node.body if isinstance(node.body, list) else [node.body]
            own = set(_bindings(body))
            if not isinstance(node, ast.ClassDef):
                own.update(_parameter_names(node.args))
            todo.extend((child, around | own) for child in body)
        else:
            todo.extend((child, around) for child in ast.iter_child_nodes(node))
    return found


def _scan(tree: 'ast.Module', own: 'str') -> '_Module':
    """What the gates of ``tree``, the module ``own`` is the last part of the name of, are read through, as
    :func:`_scanned` reads it, once per tree, name and :data:`ROOT` until :data:`_SCANS` is cleared. :func:`_parse`
    gives one tree for one source, and the other modules under a root, which a scan reads too, are taken not to
    change until then: a test that changes one after a read clears it, as ``fresh`` in
    :mod:`tests.project.test_dependency_gates` does."""
    read = _SCANS.setdefault(tree, {})
    key = (own, ROOT)
    found = read.get(key)
    if found is None:
        found = read[key] = _scanned(tree, own)
    return found


def _scanned(tree: 'ast.Module', own: 'str') -> '_Module':
    """What the gates of ``tree``, the module ``own`` is the last part of the name of, are read through.

    A module-level name holds what :func:`_scope_strings` reads of its one binding, where it is :attr:`settled
    <_Module.settled>`. A helper is a ``def`` without decorators, or a ``lambda`` a plain assignment binds, at the
    top of the module, where that is the name's one binding there and it is settled; any other ``def``, ``class``
    or ``lambda`` a module-level name is bound to maps to :data:`None`.

    """
    bindings = _bindings(tree.body)
    rebound = {node.attr for node in ast.walk(tree)
               if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)}
    patched = _patched(tree, own)
    if '*' in bindings or '*' in patched or _namespace_written(tree):
        rebound.update(bindings)
    rebound.update(patched)
    settled = frozenset(name for name, bound in bindings.items() if len(bound) == 1 and name not in rebound)
    names = _scope_strings(bindings, {}, unsettled=set(bindings) - settled)

    top = {id(statement) for statement in tree.body if isinstance(statement, ast.FunctionDef)}
    top.update(id(target) for statement in tree.body if isinstance(statement, (ast.Assign, ast.AnnAssign))
               for target in (statement.targets if isinstance(statement, ast.Assign) else [statement.target]))
    helpers = {}  # type: dict[str, Optional[_Helper]]
    for name, bound in bindings.items():
        defined = [binding for binding in bound
                   if isinstance(binding.node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   or isinstance(binding.value, ast.Lambda) and not binding.iterates]
        if not defined:
            continue
        node = defined[0].value if isinstance(defined[0].value, ast.Lambda) else defined[0].node
        followed = (name in settled and id(defined[0].node) in top
                    and (isinstance(node, ast.Lambda) or isinstance(node, ast.FunctionDef) and not node.decorator_list))
        helpers[name] = _Helper(node, _defaults(node.args, names)) if followed else None  # type: ignore[arg-type]
    return _Module(names, helpers, _call_aliases(tree, _PROBES), settled, _around(tree),
                   _call_aliases(tree, _SKIPS))


def _defaults(spec: 'ast.arguments', names: 'dict[str, tuple[str, ...]]') -> 'dict[str, tuple[str, ...]]':
    """Each defaulted parameter of ``spec``, and what its default holds, read through ``names``."""
    positional = [*spec.posonlyargs, *spec.args]
    pairs = [*zip(positional[len(positional) - len(spec.defaults):], spec.defaults),
             *((parameter, default) for parameter, default in zip(spec.kwonlyargs, spec.kw_defaults)
               if default is not None)]
    return {parameter.arg: _value(default, names) for parameter, default in pairs}


def _shadowed(helpers: 'dict[str, Optional[_Helper]]', names: 'Iterable[str]') -> 'dict[str, Optional[_Helper]]':
    """``helpers``, each a scope binds a name of its own over mapped to :data:`None`, since a call of that name
    calls what the scope binds, which this scan does not follow."""
    names = frozenset(names)
    return {name: None if name in names else helper for name, helper in helpers.items()}


def _bound(target: 'ast.expr', iterable: 'ast.expr',
           names: 'dict[str, tuple[str, ...]]') -> 'dict[str, tuple[str, ...]]':
    """``names`` with a comprehension's variables bound: a plain name to each string of what it runs over, the
    names of a target it unpacks into to nothing."""
    scope = {**names, **{name.id: () for name in ast.walk(target) if isinstance(name, ast.Name)}}
    if isinstance(target, ast.Name):
        scope[target.id] = _string_sequence(iterable, names)
    return scope


def _strings(node: 'ast.expr', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """The string ``node`` is, or any one of several: a constant, what a name holding no tuple holds, or any string
    of the tuple a name holds, for an element or a slice of it. Nothing for anything else: a part of a string, or a
    tuple where a string is asked for."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return (node.value,)
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        held = names.get(node.value.id, ())
        return tuple(held) if isinstance(held, _Sequence) else ()
    if isinstance(node, ast.Name):
        held = names.get(node.id, ())
        return () if isinstance(held, _Sequence) else held
    return ()


def _value(node: 'ast.expr', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """What binding a name to ``node`` makes it hold: a tuple of strings as a :class:`_Sequence`, what a name
    holds, else the :func:`strings <_strings>` of it. A list holds nothing, since it may change after."""
    if isinstance(node, ast.Tuple):
        return _Sequence(_elements(node, names))
    if isinstance(node, ast.Name):
        return names.get(node.id, ())
    return _strings(node, names)


def _elements(node: 'ast.Tuple | ast.List', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """The strings of a tuple or list literal, an element it cannot read as :data:`_UNREAD`."""
    return tuple(name for element in node.elts for name in _strings(element, names) or (_UNREAD,))


def _string_sequence(node: 'ast.expr', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """The strings a loop over ``node`` runs a name through: the :func:`elements <_elements>` of a tuple or list
    literal, or of the tuple a name holds; nothing for anything else, a string among them."""
    if isinstance(node, (ast.Tuple, ast.List)):
        return _elements(node, names)
    held = names.get(node.id, ()) if isinstance(node, ast.Name) else ()
    return tuple(held) if isinstance(held, _Sequence) else ()


def _string_args(node: 'ast.Call', names: 'dict[str, tuple[str, ...]]') -> 'Iterator[str]':
    """String arguments of ``node`` passed by position, a name resolved through ``names``."""
    for arg in node.args:
        yield from _strings(arg, names)


def _probed_names(node: 'ast.Call', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """The modules a probe asks for, passed first or as ``name=``, never its ``package``; :data:`_UNREAD` where
    that cannot be read, as through a ``*``."""
    module = node.args[0] if node.args else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'name'), None)
    return (() if module is None else _strings(module, names)) or (_UNREAD,)


def _parameters(helper: '_Helper', call: 'ast.Call',
                names: 'dict[str, tuple[str, ...]]') -> 'dict[str, tuple[str, ...]]':
    """What each parameter of ``helper`` holds where ``call`` calls it: the :func:`value <_value>` of the argument
    passed to it by position or by keyword, read in the caller's ``names``, else its :attr:`~_Helper.defaults`
    entry. A ``*args`` holds the arguments left over, as a :class:`_Sequence`, one it cannot read as
    :data:`_UNREAD`. A parameter a ``*`` or ``**`` argument may fill, a ``*args`` then too, and a ``**kwargs``,
    holds nothing, so a probe of it yields :data:`_UNREAD`."""
    spec = helper.node.args
    positional = [*spec.posonlyargs, *spec.args]
    unpacked = (any(isinstance(arg, ast.Starred) for arg in call.args)
                or any(keyword.arg is None for keyword in call.keywords))

    passed = {}  # type: dict[str, ast.expr]
    for parameter, arg in zip(positional, call.args):
        if isinstance(arg, ast.Starred):
            break
        passed[parameter.arg] = arg
    keywords = {keyword.arg: keyword.value for keyword in call.keywords}
    for parameter in [*spec.args, *spec.kwonlyargs]:
        if parameter.arg in keywords:
            passed.setdefault(parameter.arg, keywords[parameter.arg])

    held = {}  # type: dict[str, tuple[str, ...]]
    for parameter in [*positional, *spec.kwonlyargs]:
        if parameter.arg in passed:
            held[parameter.arg] = _value(passed[parameter.arg], names)
        else:
            held[parameter.arg] = () if unpacked else helper.defaults.get(parameter.arg, ())
    if spec.vararg is not None:
        held[spec.vararg.arg] = () if unpacked else _Sequence(
            name for arg in call.args[len(positional):] for name in _strings(arg, names) or (_UNREAD,))
    if spec.kwarg is not None:
        held[spec.kwarg.arg] = ()
    return held


def _compared_with_none(node: 'ast.AST') -> 'Optional[tuple[ast.expr, bool]]':
    """The operand ``node`` compares with :data:`None`, and whether the comparison negates it.

    ``x is None`` and ``x == None`` negate ``x``, as ``not x`` does; ``x is not None``
    and ``x != None`` do not. A test for membership of a tuple, list or set of one
    element, or of a dict of one key, is ``==`` or ``is`` with it, so ``x in (None,)``
    and ``None in [x]`` negate ``x``, and the ``not in`` forms do not. The :data:`None`
    may stand on either side. Any other comparison, a container holding anything
    beside, or a chain of them, is :data:`None`.

    """
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1):
        return None
    left, right, op = node.left, node.comparators[0], node.ops[0]
    if isinstance(op, (ast.In, ast.NotIn)):
        elements = (right.elts if isinstance(right, (ast.Tuple, ast.List, ast.Set))
                    else right.keys if isinstance(right, ast.Dict) else [])
        # A ``*x`` element, or the ``**x`` entry a dict holds as a key of None, may stand for any number.
        if len(elements) != 1 or elements[0] is None or isinstance(elements[0], ast.Starred):
            return None
        right, negates = elements[0], isinstance(op, ast.In)
    elif isinstance(op, (ast.Is, ast.Eq, ast.IsNot, ast.NotEq)):
        negates = isinstance(op, (ast.Is, ast.Eq))
    else:
        return None
    if isinstance(right, ast.Constant) and right.value is None:
        return left, negates
    if isinstance(left, ast.Constant) and left.value is None:
        return right, negates
    return None


def _falsy(value: 'Optional[ast.expr]') -> 'bool':
    """Whether ``return value`` certainly returns something falsy: a bare ``return``, a falsy constant, or an
    empty tuple, list or dict."""
    if value is None:
        return True
    if isinstance(value, ast.Constant):
        return not value.value
    if isinstance(value, (ast.Tuple, ast.List)):
        return not value.elts
    return isinstance(value, ast.Dict) and not value.keys


def _escapes(node: 'ast.AST', looped: 'bool' = False) -> 'bool':
    """Whether ``node`` may leave the code around it other than by a falsy return or by running on: by a truthy
    or computed return, a ``raise``, or a ``break`` or ``continue`` of a loop outside ``node``, ``looped`` once
    inside one. A nested ``def`` is not entered, since its ``return`` is not the helper's; a ``lambda`` holds none."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if isinstance(node, ast.Return):
        return not _falsy(node.value)
    if isinstance(node, ast.Raise):
        return True
    if isinstance(node, (ast.Break, ast.Continue)):
        return not looped
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        # An ``else`` runs after the loop, so its ``break`` is the enclosing loop's.
        return (any(_escapes(child, True) for child in node.body)
                or any(_escapes(child, looped) for child in node.orelse))
    return any(_escapes(child, looped) for child in ast.iter_child_nodes(node))


def _ends_falsy(body: 'list[ast.stmt]') -> 'bool':
    """Whether every way through ``body`` ends in a falsy return: its last statement is one, or an ``if``
    whose branches both end so, and nothing before it :func:`escapes <_escapes>`."""
    if not body or any(_escapes(statement) for statement in body[:-1]):
        return False
    last = body[-1]
    if isinstance(last, ast.If):
        return _ends_falsy(last.body) and _ends_falsy(last.orelse)
    return isinstance(last, ast.Return) and _falsy(last.value)


def _early_out(node: 'ast.If') -> 'bool':
    """Whether ``node`` is an early-out guard, ``if T:`` over a body that :func:`ends in a falsy return
    <_ends_falsy>` every way through it, as ``return False`` does: past it the code runs only where ``T``
    is false, and the helper is falsy wherever ``T`` holds."""
    return _ends_falsy(node.body)


def _exits(body: 'list[ast.stmt]') -> 'bool':
    """Whether every way through ``body`` leaves it by a ``return``, a ``raise``, a ``break`` or a ``continue``: its
    last statement does, or is an ``if`` whose branches both do."""
    if not body:
        return False
    last = body[-1]
    if isinstance(last, ast.If):
        return _exits(last.body) and _exits(last.orelse)
    return isinstance(last, (ast.Return, ast.Raise, ast.Break, ast.Continue))


def _probe_value(node: 'ast.expr', module: '_Module') -> 'bool':
    """Whether ``node`` is built of probes alone, by ``not``, ``and``, ``or`` and comparisons with :data:`None`, so
    that whatever would make it false is a probe this scan reads, as ``find_spec('b') is not None`` is."""
    compared = _compared_with_none(node)
    if compared is not None:
        return _probe_value(compared[0], module)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _probe_value(node.operand, module)
    if isinstance(node, ast.BoolOp):
        return all(_probe_value(value, module) for value in node.values)
    return _module_probes(node, module.probes)


def _leaves(node: 'ast.AST', module: '_Module') -> 'list[ast.Call]':
    """The probes the :func:`probe value <_probe_value>` ``node`` is built of."""
    compared = _compared_with_none(node)
    if compared is not None:
        return _leaves(compared[0], module)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _leaves(node.operand, module)
    if isinstance(node, ast.BoolOp):
        return [probe for value in node.values for probe in _leaves(value, module)]
    return [node] if isinstance(node, ast.Call) and _module_probes(node, module.probes) else []


def _asked(probe: 'ast.Call') -> 'str':
    """The module ``probe`` asks for, where a string names it, else ``*``."""
    given = probe.args[0] if probe.args else None
    return given.value if isinstance(given, ast.Constant) and isinstance(given.value, str) else '*'


def _guards(nodes: 'Iterable[ast.AST]', module: '_Module') -> 'frozenset[str]':
    """The modules the probes in ``nodes`` ask for, by :func:`_asked`, other than one a ``return`` gives as its
    :func:`probe value <_probe_value>`: what the way to a ``return`` may already have settled."""
    every = [inner for node in nodes for inner in ast.walk(node)]
    returned = {id(probe) for node in every if isinstance(node, ast.Return) and node.value is not None
                and _probe_value(node.value, module) for probe in _leaves(node.value, module)}
    return frozenset(_asked(node) for node in every
                     if isinstance(node, ast.Call) and _module_probes(node, module.probes) and id(node) not in returned)


def _may_hold(body: 'list[ast.stmt]', module: '_Module', guards: 'frozenset[str]' = frozenset()) -> 'bool':
    """Whether the helper may be true by a way through ``body``, the arm a test picks with the statements it runs on
    into, so far as this scan reads it: a ``return`` there of a true constant, or of a :func:`probe value
    <_probe_value>` asking for none of ``guards``, where no other probe in ``body`` may have settled it first. An
    arm leaving by ``break`` or ``continue``, to code this scan does not follow, running off the helper's end, which
    returns :data:`None`, or returning anything else, as ``bool(0)`` or ``not True``, may never be true, so the test
    before it may hold one way only, which this scan does not tell."""
    nodes = list(_walk_scope(body))
    if any(isinstance(node, (ast.Break, ast.Continue)) for node in nodes):
        return False
    returns = [node for node in nodes if isinstance(node, ast.Return) and node.value is not None]
    if any(not _falsy(node.value) and isinstance(node.value, (ast.Constant, ast.Tuple, ast.List, ast.Dict))
           for node in returns):
        return True
    returned = {id(probe) for node in returns if _probe_value(node.value, module)
                for probe in _leaves(node.value, module)}
    if '*' in guards or any(isinstance(node, ast.Call) and _module_probes(node, module.probes)
                            and id(node) not in returned for node in nodes):
        return False
    return any(_probe_value(node.value, module) and not _never_true(node.value, module)
               and not {_asked(probe) for probe in _leaves(node.value, module)} & (guards | {'*'}) for node in returns)


def _never_true(node: 'ast.expr', module: '_Module') -> 'bool':
    """Whether ``node`` is never true: ``import_module`` under a ``not`` or compared ``is None``, since it raises
    rather than return :data:`None` and a module is never false, or an ``and`` holding one, or an ``or`` of them."""
    if isinstance(node, ast.BoolOp):
        found = [_never_true(value, module) for value in node.values]
        return any(found) if isinstance(node.op, ast.And) else all(found)
    compared = _compared_with_none(node)
    if compared is None and isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        compared = node.operand, True
    return compared is not None and compared[1] and isinstance(compared[0], ast.Call) and (
        'import_module' in _pins.referenced(compared[0].func, _PROBES, module.probes))


def _walk_scope(body: 'list[ast.stmt]') -> 'Iterator[ast.AST]':
    """Every node of ``body`` outside the ``def``, ``class`` and ``lambda`` in it."""
    todo = list(body)  # type: list[ast.AST]
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield node
        todo.extend(ast.iter_child_nodes(node))


def _assigned(node: 'ast.AST') -> 'frozenset[str]':
    """The names a plain, annotated or augmented assignment, or a ``:=``, binds a value in ``node``'s own scope."""
    found = set()  # type: set[str]
    for inner in _scope_nodes([node]):
        if isinstance(inner, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            targets = inner.targets if isinstance(inner, ast.Assign) else [inner.target]
            found.update(name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name))
    return frozenset(found)


def _loaded(body: 'list[ast.stmt] | list[ast.expr]') -> 'frozenset[str]':
    """The names ``body`` reads anywhere, in a scope nested in it too."""
    return frozenset(node.id for statement in body for node in ast.walk(statement)
                     if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load))


def _nullable(node: 'ast.expr', module: '_Module') -> 'bool':
    """Whether ``node`` is :data:`None` wherever it is false, so that ``node is None`` is ``not node``: a probe, or
    :data:`None` itself; an ``and`` of such operands; or an ``or`` whose last operand is one, as any operand before
    it is the value only where true."""
    if isinstance(node, ast.Constant):
        return node.value is None
    if isinstance(node, ast.Call):
        return bool(_module_probes(node, module.probes))
    if isinstance(node, ast.BoolOp):
        operands = node.values if isinstance(node.op, ast.And) else node.values[-1:]
        return all(_nullable(value, module) for value in operands)
    return False


#: The exceptions a handler catching an absent module's :exc:`ImportError` may name.
_IMPORT_ERRORS = frozenset({'ImportError', 'ModuleNotFoundError', 'Exception', 'BaseException'})


def _catches_import(handler: 'ast.ExceptHandler') -> 'bool':
    """Whether ``handler`` may catch the :exc:`ImportError` of an absent module: a bare ``except``, or one naming
    :data:`_IMPORT_ERRORS`, alone or in a tuple."""
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return handler.type is None or any(
        isinstance(kind, ast.Name) and kind.id in _IMPORT_ERRORS
        or isinstance(kind, ast.Attribute) and kind.attr in _IMPORT_ERRORS for kind in kinds)


def _caught_falsy(body: 'list[ast.stmt]', module: '_Module',
                  tail: 'Optional[tuple[ast.stmt, ...]]' = ()) -> 'frozenset[int]':
    """The ``import_module`` probes of ``body``, by ``id``, in a ``try`` each of whose handlers :func:`catching
    <_catches_import>` it ends the helper falsy: every way through it ends in a :func:`falsy return <_ends_falsy>`,
    or, where ``tail``, the statements after it to the helper's end, is known, none of it, of ``tail`` or of the
    ``finally`` may :func:`escape <_escapes>`, so it runs off the end. A loop's body runs on into its next pass, so
    its ``tail`` is unknown, as is a ``try``'s inside another."""
    found = set()  # type: set[int]
    for index, statement in enumerate(body):
        after = None if tail is None else (*body[index + 1:], *tail)
        if isinstance(statement, (ast.Try, ast.TryStar)):
            catching = [handler for handler in statement.handlers if _catches_import(handler)]
            final = any(_escapes(part) for part in statement.finalbody)
            if catching and not final and all(
                    _ends_falsy(handler.body) or after is not None
                    and not any(_escapes(part) for part in [*handler.body, *after]) for handler in catching):
                found.update(id(node) for node in _walk_scope(statement.body) if isinstance(node, ast.Call)
                             and 'import_module' in _pins.referenced(node.func, _PROBES, module.probes))
            for part in (statement.body, *(handler.body for handler in statement.handlers),
                         statement.orelse, statement.finalbody):
                found.update(_caught_falsy(part, module, None))
        elif isinstance(statement, (ast.For, ast.AsyncFor, ast.While)):
            found.update(_caught_falsy(statement.body, module, None))
            found.update(_caught_falsy(statement.orelse, module, after))
        elif isinstance(statement, (ast.If, ast.With, ast.AsyncWith)):
            found.update(_caught_falsy(statement.body, module, after))
            found.update(_caught_falsy(getattr(statement, 'orelse', []), module, after))
        elif isinstance(statement, ast.Match):
            for case in statement.cases:
                found.update(_caught_falsy(case.body, module, after))
    return frozenset(found)


def _probed_modules(node: 'ast.AST', names: 'dict[str, tuple[str, ...]]', helpers: 'dict[str, Optional[_Helper]]',
                    module: '_Module', negated: 'bool' = False, seen: 'frozenset[str]' = frozenset(),
                    *, want_negated: 'bool' = False, used: 'frozenset[str]' = frozenset(),
                    against_none: 'bool' = False, rest: 'tuple[ast.stmt, ...]' = (),
                    guards: 'frozenset[str]' = frozenset(), caught: 'frozenset[int]' = frozenset()) -> 'Iterator[str]':
    """Module names ``node`` requires importable, its names holding what ``names`` says and its calls reaching
    ``helpers``; with ``want_negated``, those it asks to be absent instead.

    Walked by hand for polarity: ``find_spec('a') and not find_spec('b')`` needs ``a``
    and the absence of ``b``, which a flat walk reads as needing both. A probe is a
    call of ``find_spec`` or ``import_module`` as an attribute, through ``getattr``,
    or by a name of :attr:`~_Module.probes`; ``import_module`` raises where its
    module is absent, so a probe through it is needed whichever way it is read, but
    one of ``caught``, in a ``try`` whose handlers catching the :exc:`ImportError`
    :func:`end the helper falsy <_caught_falsy>`, reads as ``find_spec`` does, and
    either way with ``against_none``, as the handler may return a false value other
    than :data:`None`. A ``not``, and a comparison ``is None``
    or ``== None``, negates what it holds, as a test ``in`` a container holding
    :data:`None` alone does; ``is not None``, ``!= None`` and ``not in`` leave it as
    it is, so ``not (find_spec('b') is None)`` needs ``b``. Which way any other
    comparison turns what it holds is not read, as ``x is False`` negates a
    :class:`bool` ``x`` and ``x is True`` does not, so a probe in one reads as needed
    and as absent alike. A comparison with :data:`None` turns a probe as ``not`` does,
    since a probe is :data:`None` or true, but an ``and`` or ``or`` is whichever of
    its operands settles it, perhaps a false :class:`bool` and not :data:`None`; so
    with ``against_none``, set where the value walked is what such a comparison holds,
    one reads each operand either way unless it is :func:`None wherever false
    <_nullable>`. A call to a :class:`_Helper` contributes its positional string
    arguments and what its body probes, read in the module, as Python reads it, never
    in the caller, and under the call's own polarity, as though written in its place,
    so ``not g()`` needs ``b`` where ``g`` returns ``find_spec('b') is None``: each
    name it binds is its own, holding what :func:`_scope_strings` reads of it, a
    :func:`parameter <_parameters>` what the call passes it; one of a helper
    :data:`None` stands for is :data:`_UNREAD`, needed or absent alike. In a helper an
    early-out guard, ``if T:`` over a body every way through which ends in a falsy
    return, negates ``T``; that body, which ends the helper falsy, is not read, and
    its ``else`` reads as it stands, but not with ``against_none``, as ``False is not
    None`` holds. Under a negation ``T`` reads either way too, as the helper's other
    returns no longer settle it, and with ``against_none`` too, so does the test of
    any other ``if``, ``while`` or ``case`` guard, and a ``match`` subject always;
    called plain, so does a test whose arm, run on into ``rest`` where it does not
    leave, may never :func:`hold <_may_hold>` given ``guards``, the modules the
    probes of the gate and the helpers around ask for. A
    conditional expression's test reads either way, as do an ``if``'s test and an
    assignment's value that bind a name of ``used``, the names the body around them
    reads, since which way they turn what is returned is not followed. ``seen`` stops
    a recursive helper. A ``def``, ``lambda`` or ``class`` met on the way is read as
    though it ran, every name it binds its own and holding nothing, and a
    comprehension's variable holds each string of what it runs over. A probe whose
    module cannot be read yields :data:`_UNREAD`.

    """
    def walk(child: 'ast.AST', scope: 'dict[str, tuple[str, ...]]' = names,
             inner: 'dict[str, Optional[_Helper]]' = helpers, flipped: 'bool' = negated,
             reached: 'frozenset[str]' = seen, read: 'frozenset[str]' = used,
             none: 'bool' = against_none, after: 'tuple[ast.stmt, ...]' = (),
             guarded: 'frozenset[str]' = guards, catching: 'frozenset[int]' = caught) -> 'Iterator[str]':
        return _probed_modules(child, scope, inner, module, flipped, reached, want_negated=want_negated, used=read,
                               against_none=none, rest=after, guards=guarded, caught=catching)

    def block(statements: 'list[ast.stmt]', then: 'tuple[ast.stmt, ...]' = (), **options: 'Any') -> 'Iterator[str]':
        for index, statement in enumerate(statements):
            yield from walk(statement, after=(*statements[index + 1:], *then), **options)

    def fields(skipped: 'Optional[ast.AST]' = None, then: 'tuple[ast.stmt, ...]' = ()) -> 'Iterator[str]':
        for name, value in ast.iter_fields(node):
            if value is skipped:
                continue
            if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                loop = isinstance(node, (ast.For, ast.AsyncFor, ast.While))
                yield from block(value, then if isinstance(node, ast.If) or loop and name == 'orelse' else ())
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        yield from walk(item)
            elif isinstance(value, ast.AST):
                yield from walk(value)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield from walk(node.operand, flipped=not negated, none=False)
        return

    compared = _compared_with_none(node)
    if compared is not None:
        operand, negates = compared
        yield from walk(operand, flipped=negated != negates, none=True)
        return

    if isinstance(node, ast.Compare):
        for child in ast.iter_child_nodes(node):
            yield from walk(child, flipped=False, none=False)
            yield from walk(child, flipped=True, none=False)
        return

    if isinstance(node, ast.BoolOp) and against_none:
        ways = (negated,) if _nullable(node, module) else (False, True)
        for value in node.values:
            for way in ways:
                yield from walk(value, flipped=way, none=False)
        return

    if isinstance(node, ast.If) and _early_out(node) and not against_none:
        yield from walk(node.test, flipped=not negated, none=False)
        if negated:
            yield from walk(node.test, flipped=True, none=False)
        yield from block(node.orelse, rest)
        return

    unsettled = negated or against_none
    if (isinstance(node, (ast.IfExp, ast.Match)) or isinstance(node, ast.If) and _assigned(node) & used
            or isinstance(node, (ast.If, ast.While)) and (
                unsettled or not _may_hold(node.body if _exits(node.body) else [*node.body, *rest], module, guards))
            or isinstance(node, ast.match_case)
            or isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and _assigned(node) & used):
        held = (node.value if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) else
                node.subject if isinstance(node, ast.Match) else
                node.guard if isinstance(node, ast.match_case) else node.test)
        if held is not None:
            yield from walk(held, flipped=False, none=False)
            yield from walk(held, flipped=True, none=False)
        yield from fields(held, rest)
        return

    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
        outside = ([*node.decorator_list, *node.bases, *(keyword.value for keyword in node.keywords)]
                   if isinstance(node, ast.ClassDef) else
                   [*getattr(node, 'decorator_list', ()), *node.args.defaults,
                    *(default for default in node.args.kw_defaults if default is not None)])
        for part in outside:
            yield from walk(part)
        body = node.body if isinstance(node.body, list) else [node.body]
        own = [*_bindings(body), *([] if isinstance(node, ast.ClassDef) else _parameter_names(node.args))]
        scope = {**names, **dict.fromkeys(own, ())}
        yield from block(body, scope=scope, inner=_shadowed(helpers, own), read=_loaded(body))
        return

    if isinstance(node, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)):
        scope, inner = names, helpers
        for generator in node.generators:
            yield from walk(generator.iter, scope, inner)
            scope = _bound(generator.target, generator.iter, scope)
            inner = _shadowed(inner, (name.id for name in ast.walk(generator.target) if isinstance(name, ast.Name)))
            for test in generator.ifs:
                yield from walk(test, scope, inner)
        for part in (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,):
            yield from walk(part, scope, inner)
        return

    if isinstance(node, ast.Call):
        if _module_probes(node, module.probes):
            raising = 'import_module' in _pins.referenced(node.func, _PROBES, module.probes)
            held = raising and id(node) in caught
            if (not want_negated if raising and not held else
                    True if held and against_none else negated == want_negated):
                yield from _probed_names(node, names)  # what raises where absent is needed whichever way it is read
            return
        callee = node.func.id if isinstance(node.func, ast.Name) else None
        if callee is not None and callee in helpers and callee not in seen:
            helper = helpers[callee]
            if negated == want_negated:
                yield from _string_args(node, names)
                if helper is None:
                    yield _UNREAD
            if helper is not None:
                body = helper.node.body if isinstance(helper.node.body, list) else [helper.node.body]
                bindings = _bindings(body)
                parameters = _parameters(helper, node, names)
                scope = _scope_strings(bindings, module.names, parameters)
                inner = _shadowed(module.helpers, [*bindings, *parameters])
                yield from block(body, scope=scope, inner=inner, reached=seen | {callee}, read=_loaded(body),
                                 guarded=guards | _guards(body, module), catching=caught | _caught_falsy(body, module))
            return

    yield from fields(then=rest)


def _alternatives(expression: 'ast.expr', names: 'dict[str, tuple[str, ...]]',
                  helpers: 'dict[str, Optional[_Helper]]', module: '_Module') -> 'Optional[tuple[frozenset[str], ...]]':
    """The modules each side of a top-level ``or`` of probes requires, or :data:`None`.

    A side probing nothing can be true without any module, so the ``or`` reads as none.

    """
    if not (isinstance(expression, ast.BoolOp) and isinstance(expression.op, ast.Or)):
        return None
    options = tuple(frozenset(_probed_modules(value, names, helpers, module, guards=_guards([expression], module)))
                    for value in expression.values)
    return options if all(options) else None


class _Reading(NamedTuple):
    """What one flag definition or inline condition probes."""

    #: The modules it needs importable.
    requires: 'frozenset[str]'
    #: The module sets any one of which suffices, for a top-level ``or``.
    alternatives: 'Optional[tuple[frozenset[str], ...]]'


#: What a gate this scan cannot read reads as: requiring nothing, so that the classification check refuses it.
_UNREAD_READING = _Reading(frozenset(), None)


def _read(expression: 'ast.expr', names: 'dict[str, tuple[str, ...]]', helpers: 'dict[str, Optional[_Helper]]',
          module: '_Module') -> '_Reading':
    """What ``expression`` probes; nothing at all where a probe it needs present or absent, on either side of an
    ``and`` or an ``or``, cannot be read, as though it probed nothing else."""
    guards = _guards([expression], module)
    requires = frozenset(_probed_modules(expression, names, helpers, module, guards=guards))
    excludes = frozenset(_probed_modules(expression, names, helpers, module, want_negated=True, guards=guards))
    if _UNREAD in requires or _UNREAD in excludes:
        return _UNREAD_READING
    return _Reading(requires, _alternatives(expression, names, helpers, module))


def _gate_scope(module: '_Module',
                node: 'ast.AST') -> 'tuple[dict[str, tuple[str, ...]], dict[str, Optional[_Helper]]]':
    """What the names and helpers of a decorator of ``node`` resolve to: the module's, but those a scope around
    ``node`` binds, which hold nothing, and a call of which cannot be read."""
    around = module.around[id(node)]
    return {**module.names, **dict.fromkeys(around, ())}, _shadowed(module.helpers, around)


#: What :func:`_name_bindings` has read, by tree, each entry dropped with its tree.
_BINDINGS = weakref.WeakKeyDictionary()  # type: weakref.WeakKeyDictionary[ast.AST, dict[str, tuple[Any, ...]]]
#: What :func:`_scan` has read, by tree, then by the module's name and :data:`ROOT`; stale once a module under that
#: root changes, so cleared by a test that changes one.
_SCANS = weakref.WeakKeyDictionary()  # type: weakref.WeakKeyDictionary[ast.AST, dict[tuple[str, Any], Any]]
#: What :func:`_call_aliases` has read, by tree, then by the functions it was given.
_ALIASES = weakref.WeakKeyDictionary()  # type: weakref.WeakKeyDictionary[ast.AST, dict[frozenset[str], Any]]


def _parse(path: 'pathlib.Path') -> 'Optional[tuple[str, ast.Module]]':
    """``path``'s source and tree, its ``getattr`` calls by any other way :func:`spelt as such <_getattrs>`, or
    :data:`None` where it cannot be read or parsed. It is parsed once per path and source (:func:`_parsed`), and
    no reader changes it, so each sees the same tree."""
    try:
        source = path.read_text(encoding='utf-8')
    except OSError:
        return None
    return _parsed(path, source)


@functools.lru_cache(maxsize=None)
def _parsed(path: 'pathlib.Path', source: 'str') -> 'Optional[tuple[str, ast.Module]]':
    """``source``, read from ``path``, and its tree as :func:`_parse` gives it; :data:`None` where it cannot be
    parsed."""
    try:
        return source, _getattrs(ast.parse(source))
    except SyntaxError:
        return None


def _name_bindings(tree: 'ast.AST') -> 'dict[str, tuple[Optional[ast.expr], ...]]':
    """:func:`tests._pins.name_bindings` of ``tree``, read once per tree, since no reader changes a tree:
    :func:`_getattrs`, which rewrites one in place, reads :mod:`tests._pins` itself, before any reader sees it."""
    found = _BINDINGS.get(tree)
    if found is None:
        found = _BINDINGS[tree] = _pins.name_bindings(tree)  # type: ignore[arg-type]
    return found


def _call_aliases(tree: 'ast.AST', functions: 'frozenset[str]') -> 'dict[str, frozenset[str]]':
    """:func:`tests._pins.call_aliases` of ``functions`` in ``tree``, read once per tree, as :func:`_name_bindings`
    is."""
    read = _ALIASES.setdefault(tree, {})
    found = read.get(functions)
    if found is None:
        found = read[functions] = _pins.call_aliases(tree, functions)  # type: ignore[arg-type]
    return found


class _Getattrs(ast.NodeTransformer):
    """What :func:`_getattrs` rewrites ``tree`` with."""

    def __init__(self, tree: 'ast.Module') -> 'None':
        self.aliases = {name: _pins.call_aliases(tree, frozenset({name}))
                        for name in ('getattr', 'partial', 'reduce', 'attrgetter', 'methodcaller')}
        self.bound = {name: values[0] for name, values in _pins.name_bindings(tree).items()
                      if len(values) == 1 and isinstance(values[0], ast.Call)
                      and self.made(values[0]) is not None}  # type: dict[str, ast.Call]

    def held(self, node: 'ast.AST', name: 'str') -> 'bool':
        """Whether ``node`` evaluates to the function ``name``, as :func:`tests._pins.referenced` reads it."""
        return name in _pins.referenced(node, frozenset({name}), self.aliases[name])

    def made(self, node: 'ast.Call') -> 'Optional[str]':
        """Which of ``partial`` of ``getattr``, of one in turn too, ``attrgetter`` and ``methodcaller`` the call
        ``node`` makes."""
        if self.held(node.func, 'partial') and node.args and (
                self.held(node.args[0], 'getattr')
                or isinstance(node.args[0], ast.Call) and self.made(node.args[0]) == 'partial'):
            return 'partial'
        return next((name for name in ('attrgetter', 'methodcaller') if self.held(node.func, name) and node.args),
                    None)

    def reduced(self, node: 'ast.Call') -> 'bool':
        """Whether the call ``node`` is ``functools.reduce`` of ``getattr``, its start given third or as
        ``initial=``."""
        return (self.held(node.func, 'reduce') and bool(node.args) and self.held(node.args[0], 'getattr')
                and all(keyword.arg == 'initial' for keyword in node.keywords)
                and len(node.args) + len(node.keywords) in (2, 3) and len(node.args) >= 2)

    def visit_Call(self, node: 'ast.Call') -> 'ast.AST':  # noqa: N802
        self.generic_visit(node)
        dropped = [node.func, node.args[0]] if self.reduced(node) else [node.func]
        if any(isinstance(part, ast.NamedExpr) for root in dropped for part in ast.walk(root)):
            return node
        maker = node.func  # type: ast.AST
        if isinstance(maker, ast.Name) and maker.id in self.bound:
            maker = copy.deepcopy(self.bound[maker.id])
        made = self.made(maker) if isinstance(maker, ast.Call) else None
        if made == 'partial' and not maker.keywords:
            given = list(node.args)
            while not self.held(maker.args[0], 'getattr'):
                given[:0] = maker.args[1:]
                maker = maker.args[0]
                if maker.keywords:
                    return node
            found = _got(_call('getattr', [*maker.args[1:], *given], node.keywords))  # type: ast.AST
        elif made == 'attrgetter' and len(node.args) == 1 and not node.keywords:
            found = _dotted_got(node.args[0], maker.args[0])
            if len(maker.args) > 1:
                found = ast.Tuple(elts=[_dotted_got(copy.deepcopy(node.args[0]), name) for name in maker.args],
                                  ctx=ast.Load())
        elif made == 'methodcaller' and len(node.args) == 1 and not node.keywords:
            found = ast.Call(func=_got(_call('getattr', [node.args[0], maker.args[0]], [])), args=maker.args[1:],
                             keywords=maker.keywords)
        elif self.reduced(node):
            given = [*node.args, *(keyword.value for keyword in node.keywords)]
            names = given[1]
            if isinstance(names, (ast.List, ast.Tuple)) and not any(
                    isinstance(name, ast.Starred) for name in names.elts) and (len(given) == 3 or names.elts):
                found = given[2] if len(given) == 3 else names.elts[0]
                for name in names.elts[len(given) == 2:]:
                    found = _got(_call('getattr', [found, name], []))
            else:
                found = _call('getattr', [given[2] if len(given) == 3 else copy.deepcopy(names), names], [])
        elif self.held(node.func, 'getattr'):
            found = _got(_call('getattr', node.args, node.keywords))
            if isinstance(found, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr':
                return node
        elif (isinstance(node.func, ast.Attribute) and node.func.attr == 'get' and _builtins(node.func.value)
              and len(node.args) == 1 and not node.keywords and _builtin(node.args[0]) is not None):
            found = ast.Name(id=_builtin(node.args[0]), ctx=ast.Load())
        else:
            return node
        return ast.fix_missing_locations(ast.copy_location(found, node))

    def visit_Subscript(self, node: 'ast.Subscript') -> 'ast.AST':  # noqa: N802
        self.generic_visit(node)
        if isinstance(node.ctx, ast.Load) and _builtins(node.value) and _builtin(node.slice) is not None:
            return ast.copy_location(ast.Name(id=_builtin(node.slice), ctx=ast.Load()), node)
        return node


def _builtins(node: 'ast.AST') -> 'bool':
    """Whether ``node`` is ``__builtins__``, the dict of the builtins in any module pytest imports."""
    return isinstance(node, ast.Name) and node.id == '__builtins__'


def _builtin(node: 'ast.AST') -> 'Optional[str]':
    """The identifier :func:`_spelt` spells ``node`` as, a key of ``__builtins__`` read as the builtin it names;
    :data:`None` for any other."""
    spelt = _spelt(node, '\0')
    return spelt if spelt is not None and spelt.isidentifier() and not keyword.iskeyword(spelt) else None


def _call(name: 'str', args: 'list[ast.expr]', keywords: 'list[ast.keyword]') -> 'ast.Call':
    """A call of the builtin ``name``, given ``args`` and ``keywords``."""
    return ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=args, keywords=keywords)


def _got(node: 'ast.Call') -> 'ast.expr':
    """The ``getattr`` call ``node`` as the attribute it gets, where it is given two arguments and no keyword, the
    second an identifier :func:`spelt <_spelt>` of constants, as ``getattr(mock, 'pat' + 'ch')`` is ``mock.patch``;
    ``node`` itself else."""
    spelt = _spelt(node.args[1], '\0') if len(node.args) == 2 and not node.keywords else None
    if (spelt is not None and spelt.isidentifier() and not keyword.iskeyword(spelt)
            and not isinstance(node.args[0], ast.Starred)):
        return ast.Attribute(value=node.args[0], attr=spelt, ctx=ast.Load())
    return node


def _dotted_got(node: 'ast.expr', name: 'ast.expr') -> 'ast.expr':
    """What ``attrgetter`` given ``name`` gets off ``node``: each part of a dotted name it :func:`spells <_spelt>`
    in turn, a ``getattr`` by ``name`` itself where it cannot spell one."""
    spelt = _spelt(name, '\0')
    if spelt is None or '\0' in spelt:
        return _call('getattr', [node, name], [])
    for part in spelt.split('.'):
        node = _got(_call('getattr', [node, ast.Constant(value=part)], []))
    return node


def _getattr_loose(tree: 'ast.Module') -> 'bool':
    """Whether ``tree``, as :func:`_getattrs` rewrites it, still reaches ``getattr``, ``operator.attrgetter`` or
    ``operator.methodcaller`` any way but a call of it that rewrite reads, so that what it gets is not read: as
    anything but what a call calls or the value an assignment outside a ``class`` body binds a name bound only to it
    to, or, for ``getattr``, what ``functools.partial`` given no keyword is given first where such an assignment
    binds a name once to it, in turn too; a call of ``attrgetter`` or ``methodcaller`` but as such a value; a name
    bound once so to one of these reached any way but called; and ``__builtins__`` reached at all."""
    reader = _Getattrs(tree)
    makers = ('getattr', 'attrgetter', 'methodcaller')
    names = set(reader.bound).union(*(reader.aliases[maker] for maker in makers))
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def bound_value(node: 'ast.AST') -> 'bool':
        parent = parents.get(id(node))
        if not (isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is node and all(
                isinstance(target, ast.Name) and target.id in names
                for target in (parent.targets if isinstance(parent, ast.Assign) else [parent.target]))):
            return False
        while id(parent) in parents:
            parent = parents[id(parent)]
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                return not isinstance(parent, ast.ClassDef)
        return True

    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    allowed = {id(node.func) for node in calls if reader.made(node) in (None, 'partial') or bound_value(node)}
    todo = [node for node in calls if reader.made(node) == 'partial' and bound_value(node)]
    while todo:
        node = todo.pop()
        if reader.made(node) == 'partial' and not node.keywords:
            allowed.add(id(node.args[0]))
            if isinstance(node.args[0], ast.Call):
                todo.append(node.args[0])
    return any(isinstance(node, ast.expr) and isinstance(getattr(node, 'ctx', ast.Load()), ast.Load)
               and (id(node) not in allowed and not bound_value(node)
                    and (any(reader.held(node, maker) for maker in makers)
                         or isinstance(node, ast.Name) and node.id in reader.bound)
                    or _builtins(node))
               for node in ast.walk(tree))


def _getattrs(tree: 'ast.Module') -> 'ast.Module':
    """``tree``, each ``getattr`` it calls by any other way rewritten in place as a call of ``getattr`` by that name,
    as the rest of this scan reads one: by a name :func:`~tests._pins.call_aliases` binds to it, as ``g =
    getattr``, ``from builtins import getattr as ga`` or an attribute ``getattr`` called, ``builtins.getattr``;
    through ``functools.partial`` of it, called in place or by a name bound once to one; ``functools.reduce`` of it
    over a list or tuple display, as a ``getattr`` of each name in turn, over anything else as one by that, which
    this scan cannot spell; ``operator.attrgetter`` given a dotted name, as a ``getattr`` of each part in turn,
    given several, as a tuple of those; and ``operator.methodcaller``, as the method ``getattr`` gets, called.
    ``functools.partial`` of such a ``partial`` reads as one given the arguments of both, ``reduce`` given
    ``initial=`` as given it third, and ``__builtins__['getattr']``, or ``get`` of it, as ``getattr``, any builtin
    a key spells so. A call whose rewrite would drop a ``:=`` is left as it is."""
    return _Getattrs(tree).visit(tree)


def _module_readings(path: 'pathlib.Path') -> 'tuple[dict[str, _Reading], dict[str, _Reading]]':
    """The ``HAS_*`` flags a module defines, and its inline gates, each read once. A flag bound more than once, or
    rebound, and two inline gates of one source text reading differently, read as :data:`_UNREAD_READING`, since
    which binding a gate sees is not followed."""
    parsed = _parse(path)
    if parsed is None:
        return {}, {}
    source, tree = parsed

    module = _scan(tree, _own_name(path))
    definitions = {}  # type: dict[str, _Reading]
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.startswith('HAS_'):
                    definitions[target.id] = (_read(node.value, module.names, module.helpers, module)
                                              if target.id in module.settled else _UNREAD_READING)

    inline = {}  # type: dict[str, _Reading]
    for scope, _ in _decorated(tree):
        names, helpers = _gate_scope(module, scope)
        for condition in _skip_unless_conditions(scope, module):
            if _probes(condition, names, helpers, module):
                label, reading = _label(source, condition), _read(condition, names, helpers, module)
                inline[label] = reading if inline.get(label, reading) == reading else _UNREAD_READING
    return definitions, inline


def module_flag_requirements(path: 'pathlib.Path') -> 'dict[str, frozenset[str]]':
    """``HAS_*`` flags this module defines, and the modules each requires."""
    return {flag: reading.requires for flag, reading in _module_readings(path)[0].items()}


def module_inline_requirements(path: 'pathlib.Path') -> 'dict[str, frozenset[str]]':
    """This module's inline gates, by source text, and the modules each requires."""
    return {label: reading.requires for label, reading in _module_readings(path)[1].items()}


def module_flag_alternatives(path: 'pathlib.Path') -> 'dict[str, tuple[frozenset[str], ...]]':
    """Flags and inline gates of this module needing any one of several module sets."""
    definitions, inline = _module_readings(path)
    return {name: reading.alternatives for name, reading in {**definitions, **inline}.items()
            if reading.alternatives is not None}


def _flag_imports(tree: 'ast.Module', own: 'str') -> 'dict[str, str]':
    """``HAS_*`` flags ``tree``, the module ``own`` is the last part of the name of, imports by name at module level,
    and the path of the module each came from, where that import is the flag's one binding there and nothing rebinds
    it."""
    settled = _scan(tree, own).settled
    imported = {}  # type: dict[str, str]
    for node in _scope_nodes(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            for alias in node.names:
                if alias.name.startswith('HAS_') and alias.asname is None and alias.name in settled:
                    imported[alias.name] = node.module.replace('.', '/') + '.py'
    return imported


def _module_imports(tree: 'ast.Module', own: 'str') -> 'dict[str, str]':
    """Names ``tree``, the module ``own`` is the last part of the name of, binds at module level to another module
    of the repository, and that module's path, where that import is the name's one binding there and nothing rebinds
    it."""
    settled = _scan(tree, own).settled
    bound = {}  # type: dict[str, str]
    for node in _scope_nodes(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module is not None and not node.level:
            for alias in node.names:
                bound[alias.asname or alias.name] = f'{node.module}.{alias.name}'
        elif isinstance(node, ast.Import):
            # A plain `import a.b` binds `a`, which holds no flag.
            bound.update((alias.asname, alias.name) for alias in node.names if alias.asname)

    found = {}  # type: dict[str, str]
    for name, module in bound.items():
        if name not in settled:
            continue
        stem = module.replace('.', '/')
        for candidate in (f'{stem}.py', f'{stem}/__init__.py'):
            if (ROOT / candidate).is_file():
                found[name] = candidate
                break
    return found


@functools.lru_cache(maxsize=1)
def _suite_readings() -> 'dict[str, dict[str, _Reading]]':
    """Every module's flags and inline gates, keyed by path; the two never share a name."""
    readings = {}  # type: dict[str, dict[str, _Reading]]
    for path in sorted(TESTS.rglob('*.py')):
        definitions, inline = _module_readings(path)
        readings[path.relative_to(ROOT).as_posix()] = {**definitions, **inline}
    return readings


def _resolved(field: 'str') -> 'dict[tuple[str, str], Any]':
    """``(module, flag)`` -> ``field`` of its :class:`_Reading`, through any import."""
    readings = _suite_readings()
    resolved = {(relative, name): getattr(reading, field)
                for relative, names in readings.items() for name, reading in names.items()}

    for gate in gated_scopes():
        if gate.via is None and (gate.module, gate.flag) in resolved:
            continue
        if gate.via is not None and gate.flag in readings.get(gate.module, {}):
            raise AssertionError(
                f'{gate.module}:{gate.lineno} gates on {gate.via}.{gate.flag} and defines a {gate.flag} '
                f'of its own, which one (module, flag) key cannot hold both of. Rename one of them.'
            )
        parsed = _parse(ROOT / gate.module)
        if parsed is None:
            continue
        own = _own_name(ROOT / gate.module)
        origin = (_flag_imports(parsed[1], own).get(gate.flag) if gate.via is None
                  else _module_imports(parsed[1], own).get(gate.via))
        if origin is not None and gate.flag in readings.get(origin, {}):
            resolved[(gate.module, gate.flag)] = getattr(readings[origin][gate.flag], field)
    return resolved


@functools.lru_cache(maxsize=1)
def flag_requirements() -> 'dict[tuple[str, str], frozenset[str]]':
    """``(module, flag)`` -> the modules that flag needs importable.

    Keyed per module, since one flag name may probe different modules in two of
    them. A flag imported from another module, by name or as ``<module>.HAS_*``,
    resolves through that import. An ``or`` lists every side's modules here;
    :func:`flag_alternatives` says which suffice.

    """
    return _resolved('requires')


@functools.lru_cache(maxsize=1)
def flag_alternatives() -> 'dict[tuple[str, str], tuple[frozenset[str], ...]]':
    """``(module, flag)`` -> the module sets any one of which the flag needs, for an ``or``."""
    return {key: value for key, value in _resolved('alternatives').items() if value is not None}


@functools.lru_cache(maxsize=1)
def gated_scopes() -> 'tuple[Gate, ...]':
    """Every ``skipUnless`` gate in a ``test_*.py`` module, the modules pytest collects. Any other module of
    ``tests`` reaching ``skipUnless`` at all is refused (:func:`_stray_skips`), since a gate it makes, on a base
    class or through a helper a test module calls, is read nowhere."""
    gates = []  # type: list[Gate]
    for path in sorted(TESTS.rglob('*.py')):
        relative = path.relative_to(ROOT).as_posix()
        if path.name.startswith('test_'):
            gates.extend(module_gates(path, relative))
            continue
        parsed = _parse(path)
        if parsed is not None:
            _stray_skips(parsed[1], relative, None)
    return tuple(gates)


def module_gates(path: 'pathlib.Path', relative: 'Optional[str]' = None) -> 'tuple[Gate, ...]':
    """The gates of one module, in source order."""
    parsed = _parse(path)
    if parsed is None:
        return ()
    source, tree = parsed

    module = _scan(tree, _own_name(path))
    _stray_skips(tree, relative or path.as_posix(), module)
    gates = []  # type: list[Gate]
    for node, class_name in _decorated(tree):
        gates.extend(_gates_of(node, relative or path.as_posix(), class_name, source, module))
    return tuple(sorted(gates, key=lambda gate: (gate.lineno, gate.flag)))


def _decorated(tree: 'ast.Module') -> 'Iterator[tuple[ast.AST, Optional[str]]]':
    """Each class, method and module-level function, with the class it is in."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            yield node, node.name
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield child, node.name

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node, None


#: The decorator a gate is read from.
_SKIPS = frozenset({'skipUnless'})


def _skip_unless(node: 'ast.AST', module: '_Module') -> 'Iterator[ast.Call]':
    """The ``skipUnless`` decorators of one definition: each a call of it as an attribute, through ``getattr`` of a
    name :func:`_getattrs` spells, or by a name of :attr:`_Module.skippers`."""
    for decorator in node.decorator_list:  # type: ignore[attr-defined]
        if isinstance(decorator, ast.Call) and _pins.referenced(decorator.func, _SKIPS, module.skippers):
            yield decorator


def _stray_skips(tree: 'ast.Module', relative: 'str', module: 'Optional[_Module]') -> 'None':
    """Refuse ``skipUnless`` reached in ``tree`` any way but as :func:`_skip_unless` reads it, on what
    :func:`_decorated` yields, or as the binding of a name of :attr:`_Module.skippers`: through
    ``functools.partial``, called in place of ``@``, returned by a helper, decorating a nested ``def``, by such a
    name as an attribute of what holds it, as ``@H.s(...)`` after ``class H: s = unittest.skipUnless`` is, or in a
    module pytest does not collect, ``module`` :data:`None`, at all; since a gate it makes is read nowhere."""
    skippers = _call_aliases(tree, _SKIPS) if module is None else module.skippers
    allowed = set()  # type: set[int]
    if module is not None:
        allowed.update(id(decorator.func) for node, _ in _decorated(tree) for decorator in _skip_unless(node, module))
        allowed.update(id(value) for name, values in _name_bindings(tree).items() if name in skippers
                       for value in values if value is not None)
    where = ('a module pytest does not collect' if module is None
             else 'what is no decorator of a class, a method or a module-level function')
    held = frozenset(skippers) - _SKIPS
    for node in ast.walk(tree):
        if (isinstance(node, ast.expr) and isinstance(getattr(node, 'ctx', ast.Load()), ast.Load)
                and id(node) not in allowed and _pins.referenced(node, _SKIPS, skippers)):
            raise AssertionError(f'{relative}:{node.lineno} reaches skipUnless in {where}: this scan reads no gate it '
                                 f'makes, so decorate the test with it there')
        if isinstance(node, (ast.Attribute, ast.Call)) and _pins.referenced(node, held, {}):
            raise AssertionError(f'{relative}:{node.lineno} reaches skipUnless as an attribute of what holds it: this '
                                 f'scan reads no gate it makes, so decorate the test with it by a name bound to it')


def _condition(decorator: 'ast.Call') -> 'Optional[ast.expr]':
    """The condition a ``skipUnless`` is given, first or as ``condition=``; :data:`None` where a ``*`` or ``**``
    argument hides it."""
    if decorator.args and not isinstance(decorator.args[0], ast.Starred):
        return decorator.args[0]
    return next((keyword.value for keyword in decorator.keywords if keyword.arg == 'condition'), None)


def _skip_unless_conditions(node: 'ast.AST', module: '_Module') -> 'Iterator[ast.expr]':
    """The condition of each ``skipUnless`` decorating one definition."""
    for decorator in _skip_unless(node, module):
        condition = _condition(decorator)
        if condition is not None:
            yield condition


def _label(source: 'str', condition: 'ast.expr') -> 'str':
    """An inline condition's source text, on one line."""
    return ' '.join((ast.get_source_segment(source, condition) or '').split())


def _probes(condition: 'ast.expr', names: 'dict[str, tuple[str, ...]]', helpers: 'dict[str, Optional[_Helper]]',
            module: '_Module') -> 'bool':
    """Whether ``condition`` itself asks for a module, rather than only naming a flag: one it needs, or one it asks
    to be absent that cannot be read."""
    return (next(_probed_modules(condition, names, helpers, module), None) is not None
            or _UNREAD in _probed_modules(condition, names, helpers, module, want_negated=True))


def _gates_of(node: 'ast.AST', relative: 'str', class_name: 'Optional[str]', source: 'str',
              module: '_Module') -> 'Iterator[Gate]':
    """The gates decorating one class or function: each ``HAS_*`` it names, bare or as
    ``<module>.HAS_*``, and its condition where that probes a module itself. A flag, or
    the module it is read through, that a scope around the decorator binds as well is
    refused, since this scan reads only the module's."""
    func_name = None if isinstance(node, ast.ClassDef) else node.name  # type: ignore[attr-defined]
    lineno = node.lineno  # type: ignore[attr-defined]
    names, helpers = _gate_scope(module, node)
    for decorator in _skip_unless(node, module):
        for inner in ast.walk(decorator):
            if isinstance(inner, ast.Name) and inner.id.startswith('HAS_'):
                flag, via = inner.id, None  # type: str, Optional[str]
            elif (isinstance(inner, ast.Attribute) and inner.attr.startswith('HAS_')
                  and isinstance(inner.value, ast.Name)):
                flag, via = inner.attr, inner.value.id
            else:
                continue
            if (via or flag) in module.around[id(node)]:
                raise AssertionError(f'{relative}:{lineno} gates on {via or flag}, which a scope around the gate '
                                     f'binds as well: this scan reads only the module\'s, so bind it there alone')
            yield Gate(flag, relative, lineno, class_name, func_name, via)
        condition = _condition(decorator)
        if condition is None:
            raise AssertionError(f'{relative}:{lineno} gives skipUnless no condition this scan can read: pass it '
                                 f'first or as condition=, not through * or **')
        if _probes(condition, names, helpers, module):
            yield Gate(_label(source, condition), relative, lineno, class_name, func_name)


def job_sections(text: 'str') -> 'dict[str, str]':
    """Every top-level job of a workflow, as name -> its text, up to the next job."""
    body = re.search(r'(?ms)^jobs:\n(.*)\Z', text)
    if body is None:
        raise AssertionError(f'{WORKFLOW} has no jobs: block')
    return {match.group(1): match.group(2)
            for match in re.finditer(r'(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)', body.group(1))}


def _selection(name: 'str', step: 'str') -> 'tuple[tuple[str, ...], tuple[str, ...], str]':
    """The paths the ``run:`` script of a pytest step collects, those it ignores, and
    what it does with the project pins, as :class:`Job` holds them.

    A step that asks :mod:`tests._pins` for the pins leaves each out where it passes
    a computed ``--ignore``, and runs them otherwise. An ``echo`` line selects nothing.

    """
    paths = []  # type: list[str]
    ignored = []  # type: list[str]
    computed = False
    script = step.partition('run:')[2].splitlines()
    for token in ' '.join(line for line in script if not line.lstrip().startswith('echo ')).split():
        token = token.strip('\'"')
        if token in ('-k', '--deselect') or '::' in token:
            raise AssertionError(f'the {name!r} job selects tests with {token!r}, which this guard cannot read')
        if SELECTED.fullmatch(token):
            paths.append(token)
        elif (ignore := IGNORED.fullmatch(token)) is not None:
            if '$' in ignore.group(1):
                computed = True
            else:
                ignored.append(ignore.group(1))
    pins = ('ignored' if computed else 'run') if 'project_pin_paths' in step else ''
    default = () if pins == 'run' else ('tests',)
    return tuple(dict.fromkeys(paths)) or default, tuple(dict.fromkeys(ignored)), pins


def pytest_jobs(workflow: 'Optional[pathlib.Path]' = None) -> 'tuple[Job, ...]':
    """The jobs of ``workflow``, :data:`WORKFLOW` by default, that run pytest.

    Read off the comment-stripped text, the selection off the one step that runs
    pytest, found by what it runs rather than its name. A job with other than one
    install line, or other than one pytest step, is refused rather than guessed at.

    """
    text = (workflow or WORKFLOW).read_text(encoding='utf-8')
    jobs = []  # type: list[Job]
    for name, section in job_sections(text).items():
        code = ''.join(line for line in section.splitlines(keepends=True) if not line.lstrip().startswith('#'))
        if 'python -m pytest' not in code:
            continue

        installs = INSTALL.findall(code)
        if len(installs) != 1:
            raise AssertionError(f'the {name!r} job runs pytest but has {len(installs)} install lines '
                                 f'with extras, and this guard cannot tell which the run has')
        running = [step for step in re.findall(r'(?ms)^      - (.*?)(?=^      - |\Z)', code)
                   if 'python -m pytest' in step]
        if len(running) != 1:
            raise AssertionError(f'the {name!r} job runs pytest in {len(running)} of its steps, and '
                                 f'this guard reads the selection off exactly one')
        jobs.append(Job(name, tuple(extra.strip() for extra in installs[0].split(',')),
                        *_selection(name, running[0])))
    return tuple(jobs)


def _under(module: 'str', roots: 'tuple[str, ...]') -> 'bool':
    return any(module == root or module.startswith(root.rstrip('/') + '/') for root in roots)


def job_reaches(job: 'Job', gate: 'Gate') -> 'bool':
    """Whether ``job`` collects the tests ``gate`` guards: under a path it selects, and none it
    ignores, or a project pin it runs."""
    pin = bool(job.pins) and _pins.is_project_pin(gate.module)
    if pin and job.pins == 'run':
        return True
    return _under(gate.module, job.paths) and not _under(gate.module, job.ignored) and not pin


def dependency_gate_gaps(workflow: 'Optional[pathlib.Path]' = None) -> 'tuple[Gap, ...]':
    """Every gated test a pytest job reaches without its dependency, per ``(flag, job)``."""
    requirements = flag_requirements()
    alternatives = flag_alternatives()
    gaps = {}  # type: dict[tuple[str, str], tuple[set[str], list[Gate]]]

    for job in pytest_jobs(workflow):
        available = frozenset(job.extras) | {CORE}
        for gate in gated_scopes():
            if gate.flag in NON_DISTRIBUTION_FLAGS:
                continue
            modules = requirements.get((gate.module, gate.flag))
            if not modules or not job_reaches(job, gate):
                continue

            # Dark only where every alternative misses something.
            unmet = [{module.partition('.')[0] for module in option if not extras_providing(module) & available}
                     for option in alternatives.get((gate.module, gate.flag), (modules,))]
            if not all(unmet):
                continue
            entry = gaps.setdefault((gate.flag, job.name), (set(), []))
            entry[0].update(set().union(*unmet))
            entry[1].append(gate)

    return tuple(Gap(flag, job, tuple(sorted(missing)), tuple(gates))
                 for (flag, job), (missing, gates) in sorted(gaps.items()))


def describe_gap(gap: 'Gap') -> 'str':
    """A failure message naming the flag, the job, the fix, and the gates that skip."""
    extras = sorted(set().union(*(extras_providing(module) for module in gap.missing)))
    where = '\n'.join(
        f'    {gate.module}:{gate.lineno} '
        f'{gate.class_name or ""}{"::" if gate.class_name and gate.func_name else ""}{gate.func_name or ""}'.rstrip()
        for gate in gap.gates
    )
    return (
        f'the {gap.job!r} job of .github/workflows/unit-tests.yml reaches {len(gap.gates)} {gap.flag} '
        f'gate(s), and its install line provides none of: {", ".join(gap.missing)} -- so they skip, and '
        f'pytest prints no reason. Add one of the extras {extras} to that line, or record the gap in '
        f'tests._dependency_gates.DEPENDENCY_GATE_EXCLUSIONS with a reason.\n{where}'
    )
