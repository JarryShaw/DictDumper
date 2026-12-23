# -*- coding: utf-8 -*-
"""Which Unit Tests job installs the dependency each ``skipUnless`` gate asks for (#238).

A test gated on an optional dependency that no job installs does not fail: it
skips, and pytest as CI runs it names neither the count nor the reason, so the job
stays green with the test run nowhere. :mod:`tests.project.test_dependency_gates`
fails instead, from a chain derived link by link:

1. **What is gated**, from :func:`gated_scopes`: an :mod:`ast` pass over every
   ``test_*.py`` for ``skipUnless`` decorators, on classes and on methods. A
   decorator names a flag bare, ``HAS_JINJA2``, or through its module,
   ``_workflows.HAS_YAML``, resolved through that import; or it probes inline,
   ``find_spec('furo') is not None``, a gate named by its source text. Its condition is
   read first or as ``condition=``, and one passed through ``*`` or ``**`` is refused.
   An ``or`` of probes needs one side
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
   than return :data:`None`, so a probe through it reads as needing the module. A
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
distribution is read from :file:`pyproject.toml`. A ``skipIf``, or a skip raised in a
test's body, is invisible here, so a dependency gate is written as ``skipUnless``.
Environment markers are not evaluated: an extra counts as installing everything it
lists.

A :mod:`unittest.mock` patch of the module that this scan does not see reads as
patching nothing, and these are known (#319): an attribute set through an alias, a
parameter, a container or a patch, as ``o.m = ...`` where a ``for`` over
``(os.path,)`` binds ``o``, or ``patch.object(os.path, 'm', ...)``, then an owner
off ``os.path.m``; an attribute set by another module, as one of ``tests`` may hold
this one; a ``patch.dict`` target that is a string but no constant nor one built by
``+``, ``%``, an f-string, ``str.format`` or ``str.join``, as ``'...'.replace(...)``
or what a helper returns; a name of the module a clean helper reads where a scope
nested in it binds the same name, as a comprehension's variable, and a helper
finding the module through :mod:`gc`; and a private patcher, as ``_patch_object``,
reached through ``import_module`` or ``sys.modules`` instead of an import.

"""

from __future__ import annotations

import ast
import copy
import functools
import re
import string
from typing import TYPE_CHECKING, NamedTuple

from tests import _pins
from tests._workflows import ROOT, WORKFLOWS

if TYPE_CHECKING:
    import pathlib
    from typing import Any, Callable, Iterable, Iterator, Optional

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

    bound = _pins.name_bindings(tree)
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


def _interpolated(template: 'Optional[str]', args: 'list[Optional[str]]',
                  mapping: 'Optional[dict[str, Optional[str]]]' = None) -> 'Optional[str]':
    """What ``template % tuple(args)`` gives, or ``template % mapping`` where ``mapping`` is given, each ``%s``,
    ``%r`` and ``%a`` :func:`placed <_placed>` and ``%%`` a ``%``; :data:`_RAISES` for any other conversion, or a
    count of them other than ``len(args)``."""
    if template is None:
        return None
    parts, index, given = [], 0, list(args)
    for match in re.finditer(r'%(?:\(([^)]*)\))?([-#0 +]*(\d*)(?:\.\d+)?)([a-zA-Z%])', template):
        parts.append(template[index:match.start()])
        index = match.end()
        key, flags, width, kind = match.groups()
        if kind == '%' and not flags and key is None:
            parts.append('%')
            continue
        if kind not in ('s', 'r', 'a') or (key is None) == (mapping is not None):
            return _RAISES
        value = mapping.get(key, _RAISES) if mapping is not None else given.pop(0) if given else _RAISES
        placed = _placed(value, lambda text, form=f'%{flags}{kind}': form % text, int(width or 0))
        if placed is None:
            return None
        parts.append(placed)
    if given or '%' in template[index:]:
        return _RAISES
    parts.append(template[index:])
    return ''.join(parts)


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
            return _interpolated(_spelt(node.left, own), [], mapping)
        values = _spread(right.elts) if isinstance(right, ast.Tuple) else [right]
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
    #: Each name only imports bind, and the dotted name each binds it to: ``a`` for ``import a.b``, ``a.b`` for
    #: ``import a.b as c``, ``from a import b`` and ``from .a import b``.
    paths: 'dict[str, tuple[str, ...]]'
    #: Each ``def`` and ``class`` of the module bound once.
    defined: 'frozenset[str]'
    #: Each module-level ``def``, or ``lambda`` a name is bound to, bound once: what a call of it runs.
    helpers: 'dict[str, ast.AST]'
    #: What each other name bound once holds.
    values: 'dict[str, ast.expr]'
    #: The names an attribute of which is set, or whose ``__dict__`` or ``vars`` is reached, as :func:`_root` finds
    #: them.
    stored: 'frozenset[str]'
    #: Whether ``sys.modules``, or a name of :attr:`tables`, is reached in a way that may set an entry, as by an
    #: item set, ``setdefault``, ``update`` or being given to a call such as ``mock.patch.dict``, which may enter the
    #: module under another name.
    written: 'bool'


def _root(node: 'ast.AST', values: 'dict[str, ast.expr]') -> 'Optional[str]':
    """The name a chain of attributes and items ``node`` is starts at, through a name ``values`` binds to such a
    chain too; :data:`None` where it starts at anything else."""
    seen = set()  # type: set[str]
    while True:
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        if node.id in seen or not isinstance(_chained(values.get(node.id)), ast.Name):
            return node.id
        seen.add(node.id)
        node = values[node.id]


def _chained(node: 'Optional[ast.AST]') -> 'Optional[ast.AST]':
    """What a chain of attributes and items ``node`` is starts at."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node


#: The builtin that sets an attribute of what it is given.
_SETTERS = frozenset({'setattr'})

#: The methods of ``sys.modules`` that set no entry.
_READERS = frozenset({'get', '__getitem__', '__contains__', 'pop'})


def _written(tree: 'ast.Module', tables: 'frozenset[str]') -> 'bool':
    """Whether ``tree`` reaches ``sys.modules``, as an attribute ``modules``, through ``getattr`` or a name of
    ``tables``, other than in a way that sets no entry: by a subscript read, a method of :data:`_READERS`, a
    comparison, or as the attribute ``modules`` a name of ``tables`` is bound to."""
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Attribute) and node.attr == 'modules'
                or isinstance(node, ast.Name) and node.id in tables and isinstance(node.ctx, ast.Load)
                or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
                and len(node.args) == 2 and isinstance(node.args[1], ast.Constant) and node.args[1].value == 'modules'):
            continue
        parent = parents.get(id(node))
        if (isinstance(parent, ast.Subscript) and isinstance(parent.ctx, ast.Load)
                or isinstance(parent, ast.Attribute) and parent.attr in _READERS or isinstance(parent, ast.Compare)
                or isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and parent.value is node
                and isinstance(node, ast.Attribute)):
            continue
        return True
    return False


def _owners(tree: 'ast.Module', bound: 'dict[str, tuple[Optional[ast.expr], ...]]', modules: 'frozenset[str]',
            tables: 'frozenset[str]', importers: 'dict[str, frozenset[str]]') -> '_Owners':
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
                    '.'.join(part for part in (node.module, alias.name) if part))
    paths = {name: tuple(found) for name, found in imports.items() if len(found) == len(bound[name])}
    once = frozenset(name for name, values in bound.items() if len(values) == 1)
    helpers = {node.name: node for node in tree.body
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}  # type: dict[str, ast.AST]
    helpers.update((target.id, node.value) for node in tree.body if isinstance(node, ast.Assign)
                   and isinstance(node.value, ast.Lambda) for target in node.targets if isinstance(target, ast.Name))
    defined = once & {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and not node.decorator_list or isinstance(node, ast.ClassDef)
                      and not (node.decorator_list or node.bases or node.keywords)}
    values = {name: found[0] for name, found in bound.items() if name in once and found[0] is not None}
    targets = [node.value for node in ast.walk(tree) if isinstance(node, ast.Attribute)
               and (isinstance(node.ctx, ast.Store) or node.attr == '__dict__')]
    targets += [node.args[0] for node in ast.walk(tree) if isinstance(node, ast.Call) and node.args
                and isinstance(node.func, ast.Name) and node.func.id == 'vars']
    setters = _pins.call_aliases(tree, _SETTERS)
    targets += [node.args[0] for node in ast.walk(tree) if isinstance(node, ast.Call) and node.args
                and _pins.referenced(node.func, _SETTERS, setters)]
    return _Owners(modules, tables, importers, frozenset(bound), paths, defined,
                   {name: node for name, node in helpers.items() if name in once}, values,
                   frozenset(filter(None, (_root(target, values) for target in targets))), _written(tree, tables))


#: The modules a name bound to which, or to an attribute of one, a helper whose result owns a ``patch.object`` may not
#: read, since each holds ways to reach a module by name.
_SYSTEM = frozenset({'sys', 'importlib', 'unittest', 'mock', 'builtins'})


def _given(helper: 'ast.AST', call: 'Optional[ast.Call]') -> 'ast.AST':
    """``helper`` as ``call`` runs it: each parameter bound only as one, given a constant by ``call``, replaced by
    it."""
    if call is None:
        return helper
    given = dict(zip((arg.arg for arg in (*helper.args.posonlyargs, *helper.args.args)),  # type: ignore[attr-defined]
                     call.args))
    given.update((keyword.arg, keyword.value) for keyword in call.keywords if keyword.arg is not None)
    once = _pins.name_bindings(helper)  # type: ignore[arg-type]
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


def _clean(node: 'ast.AST', own: 'str', owners: '_Owners', seen: 'frozenset[str]' = frozenset()) -> 'bool':
    """Whether ``node``, and each helper of ``owners`` it calls by name, gives nothing that is the module itself or
    holds it, so far as this scan can tell: it reads none of :data:`_REACHING`, no name of ``owners.modules``, no
    attribute, string or dotted name an import binds a name to with a part naming the module, and of the module's
    names only one an import binds, a helper it calls, or one bound once to what is clean, which is read in turn; it
    reads an attribute through ``getattr`` only by a string it :func:`spells <_spelt>`, every string it builds is
    spelt and neither of these, it asks :data:`_PROBES` and :data:`_IMPORTERS` only for a module a string names,
    and, where ``sys.modules`` is :attr:`written <_Owners.written>`, imports nothing."""
    local = frozenset(_pins.name_bindings(node))  # type: ignore[arg-type]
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
        if isinstance(inner, ast.Name) and inner.id not in local:
            name, call = inner.id, calls.get(id(inner))
            if name in owners.paths:
                if any(own in path.split('.') or _REACHING & set(path.split('.')) for path in owners.paths[name]):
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
        asking = isinstance(inner, ast.Call) and _pins.referenced(inner.func, _PROBES | _IMPORTERS, owners.importers)
        if asking and not (inner.args and isinstance(inner.args[0], ast.Constant)  # type: ignore[union-attr]
                           and isinstance(inner.args[0].value, str)):  # type: ignore[union-attr]
            return False
        if owners.written and (isinstance(inner, (ast.Import, ast.ImportFrom)) or isinstance(inner, ast.Call)
                               and _pins.referenced(inner.func, _IMPORTERS, owners.importers)):
            return False
    return True


def _foreign(node: 'Optional[ast.AST]', own: 'str', owners: '_Owners', chain: 'tuple[str, ...]' = (),
             seen: 'frozenset[str]' = frozenset()) -> 'bool':
    """Whether ``node``, then the attributes ``chain`` names, which :func:`_the_module` does not take for the module
    itself, is not it, so far as this scan can tell: a ``def`` or ``class`` of ``owners.defined``, not an attribute
    of one, which may be anything; or, where no store this scan follows sets an attribute of the name it starts at
    (``owners.stored``, each store's target followed by :func:`_root`), a chain none of whose parts names the
    module, joined to the dotted name it starts at, off what a :func:`clean <_clean>` helper returns, or, where
    ``sys.modules`` is not :attr:`written <_Owners.written>`, off a name only imports bind, the entry a string
    spells of ``sys.modules``, as an attribute of an imported ``sys``, got by ``getattr`` or a name of
    ``owners.tables``, subscripted or looked up by a method of :data:`_LOOKUPS`, or what :data:`_IMPORTERS` return
    given one; or a name bound once to such a value, the chain read off it."""
    if isinstance(node, ast.Attribute):
        return _foreign(node.value, own, owners, (node.attr, *chain), seen)
    if chain and _root(node, owners.values) in owners.stored:  # type: ignore[arg-type]
        return False
    if isinstance(node, ast.Name):
        name = node.id
        if name in owners.paths:
            return not owners.written and not any(own in (*path.split('.'), *chain) for path in owners.paths[name])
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
    return not owners.written and spelt is not None and own not in (*spelt.split('.'), *chain)


#: The dotted names of :mod:`unittest.mock`.
_MOCKS = frozenset({'unittest.mock', 'mock'})


def _mocked(node: 'Optional[ast.AST]', owners: '_Owners') -> 'bool':
    """Whether ``node`` is a dotted name off an import that spells one of :data:`_MOCKS`."""
    head, _, rest = (_dotted(node) or '').partition('.')
    return any('.'.join(part for part in (path, rest) if part) in _MOCKS for path in owners.paths.get(head, ()))


def _private(name: 'object') -> 'bool':
    """Whether ``name`` is an attribute of :mod:`unittest.mock` other than ``patch`` that may patch, one holding
    ``patch`` as ``_patch_object`` does, or one this scan cannot spell."""
    return not isinstance(name, str) or 'patch' in name and name != 'patch'


def _dict_reaches(node: 'Optional[ast.AST]', own: 'str', owners: '_Owners',
                  bound: 'dict[str, tuple[Optional[ast.expr], ...]]') -> 'bool':
    """Whether the ``in_dict`` ``node`` given ``patch.dict`` may be the namespace of the module itself: a constant
    string, or one :func:`_stringy` builds, naming it in a part or that this scan cannot spell, a name any binding of
    which is such a string as well; a ``__dict__``, or what ``vars`` gives, of what is not :func:`foreign
    <_foreign>`; or ``globals()`` and ``locals()``. Any other target is read as another namespace."""
    values = list(bound.get(node.id, ())) if isinstance(node, ast.Name) else [node]
    for value in values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str) or value is not None and _stringy(value):
            spelt = _spelt(value, own)
            if spelt is None or own in spelt.split('.'):
                return True
    if isinstance(node, ast.Attribute) and node.attr == '__dict__':
        return not _foreign(node.value, own, owners)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _NAMESPACE_WRITERS:
        return not node.args or not _foreign(node.args[0], own, owners)
    return False


def _dict_keys(call: 'ast.Call') -> 'frozenset[str]':
    """The keys ``patch.dict`` ``call`` sets: each keyword but its options, and each string key of a dict display
    given as ``values``; ``*`` for any other ``values``, a ``**``, or a ``clear`` that may be true."""
    values = call.args[1] if len(call.args) > 1 else next(
        (keyword.value for keyword in call.keywords if keyword.arg == 'values'), None)
    keys = {keyword.arg or '*' for keyword in call.keywords if keyword.arg not in ('in_dict', 'values', 'clear')}
    if isinstance(values, ast.Dict):
        keys.update(key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else '*'
                    for key in values.keys)
    elif values is not None:
        keys.add('*')
    clear = call.args[2] if len(call.args) > 2 else next(
        (keyword.value for keyword in call.keywords if keyword.arg == 'clear'), None)
    if clear is not None and not (isinstance(clear, ast.Constant) and not clear.value):
        keys.add('*')
    return frozenset(keys)


def _patched(tree: 'ast.Module', own: 'str') -> 'frozenset[str]':
    """The names of the module itself, ``own`` the last part of its name, that ``tree`` patches through
    :mod:`unittest.mock`, ``*`` standing for any: the attribute ``patch.object`` is given with :func:`the module
    <_the_module>`, each keyword ``patch.multiple`` is given with it or a string naming it, and the last part of a
    string ``patch`` is given whose rest names it, called, entered or decorating alike, a string :func:`spelt
    <_spelt>` with ``__name__`` too. A target ``patch`` is given that cannot be spelt, one given through ``*`` or
    ``**`` to any of them, and ``patch`` reached any way but a call or a name bound to it, as through a list or
    ``functools.partial``, or as an attribute but ``object``, ``multiple``, ``dict`` and ``stopall``, as
    ``patch.__call__``, patch any name, as does a ``patch.object`` owner that is not :func:`foreign <_foreign>`. The
    module is reached through a name as well: one an ``import`` of it binds, or one a binding of which binds it,
    through a chain of such names too. An attribute or keyword it cannot read patches any name; another module or
    object it can tell from the module patches none. ``patch.dict`` of ``globals()`` patches the keys it sets, of
    what :func:`may be the module's namespace <_dict_reaches>` any name, as does an attribute of :mod:`unittest.mock`
    :func:`that may patch <_private>`. ``__main__`` is not taken for the module, which pytest never runs as a
    script."""
    patch = frozenset({'patch'})
    bound = _pins.name_bindings(tree)
    patchers = _pins.call_aliases(tree, patch)
    if 'patch' in bound and not any(value is not None and _pins.referenced(value, patch, patchers)
                                    for value in bound['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    importers = _pins.call_aliases(tree, _IMPORTERS)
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
    owners = _owners(tree, bound, modules, tables, importers)

    patched = {'*'} if any(
        isinstance(node, ast.Attribute) and _private(node.attr) and _mocked(node.value, owners)
        or isinstance(node, ast.ImportFrom) and node.module in _MOCKS
        and any(_private(alias.name) for alias in node.names)
        or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
        and len(node.args) > 1 and _mocked(node.args[0], owners) and _private(_spelt(node.args[1], own))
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
        target = node.args[0] if node.args else next(
            (keyword.value for keyword in node.keywords if keyword.arg == 'target'), None)
        unread = (isinstance(target, ast.Starred)
                  or target is None and any(keyword.arg is None for keyword in node.keywords))
        string = _spelt(target, own)
        method = func.attr if isinstance(func, ast.Attribute) and _pins.referenced(func.value, patch, patchers) else ''
        if method in ('object', 'multiple') and unread or method not in ('', 'object', 'multiple', 'dict', 'stopall'):
            patched.add('*')
        elif method == 'object':
            if _the_module(target, modules, tables, importers, own):
                attribute = node.args[1] if len(node.args) > 1 else next(
                    (keyword.value for keyword in node.keywords if keyword.arg == 'attribute'), None)
                given = attribute.value if isinstance(attribute, ast.Constant) else None
                patched.add(given if isinstance(given, str) else '*')
            elif not _foreign(target, own, owners):
                patched.add('*')
        elif method == 'dict':
            in_dict = node.args[0] if node.args else next(
                (keyword.value for keyword in node.keywords if keyword.arg == 'in_dict'), None)
            if _dict_reaches(in_dict, own, owners, bound) or in_dict is None and unread:
                patched.update(_dict_keys(node) if isinstance(in_dict, ast.Call) and not in_dict.args
                               and isinstance(in_dict.func, ast.Name) and in_dict.func.id == 'globals' else {'*'})
        elif method == 'multiple':
            if _the_module(target, modules, tables, importers, own) or _maybe_module(target, own):
                patched.update(keyword.arg or '*' for keyword in node.keywords if keyword.arg not in _PATCH_OPTIONS)
        elif _pins.referenced(func, patch, patchers) and string is None and (target is not None or unread):
            patched.add('*')
        elif _pins.referenced(func, patch, patchers) and string is not None:
            owner, _, attribute_name = string.rpartition('.')
            if _names_module(owner, own):
                patched.add(attribute_name)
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
    return _Module(names, helpers, _pins.call_aliases(tree, _PROBES), settled, _around(tree))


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


def _probed_modules(node: 'ast.AST', names: 'dict[str, tuple[str, ...]]', helpers: 'dict[str, Optional[_Helper]]',
                    module: '_Module', negated: 'bool' = False, seen: 'frozenset[str]' = frozenset(),
                    *, want_negated: 'bool' = False, used: 'frozenset[str]' = frozenset(),
                    against_none: 'bool' = False, rest: 'tuple[ast.stmt, ...]' = (),
                    guards: 'frozenset[str]' = frozenset()) -> 'Iterator[str]':
    """Module names ``node`` requires importable, its names holding what ``names`` says and its calls reaching
    ``helpers``; with ``want_negated``, those it asks to be absent instead.

    Walked by hand for polarity: ``find_spec('a') and not find_spec('b')`` needs ``a``
    and the absence of ``b``, which a flat walk reads as needing both. A probe is a
    call of ``find_spec`` or ``import_module`` as an attribute, through ``getattr``,
    or by a name of :attr:`~_Module.probes`. A ``not``, and a comparison ``is None``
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
             guarded: 'frozenset[str]' = guards) -> 'Iterator[str]':
        return _probed_modules(child, scope, inner, module, flipped, reached, want_negated=want_negated, used=read,
                               against_none=none, rest=after, guards=guarded)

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
            if not want_negated if raising else negated == want_negated:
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
                                 guarded=guards | _guards(body, module))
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


def _parse(path: 'pathlib.Path') -> 'Optional[tuple[str, ast.Module]]':
    """``path``'s source and tree, or :data:`None` where it cannot be read or parsed."""
    try:
        source = path.read_text(encoding='utf-8')
        return source, ast.parse(source)
    except (OSError, SyntaxError):
        return None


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
        for condition in _skip_unless_conditions(scope):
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
    """Every ``skipUnless`` gate in a ``test_*.py`` module, the modules pytest collects."""
    gates = []  # type: list[Gate]
    for path in sorted(TESTS.rglob('test_*.py')):
        gates.extend(module_gates(path, path.relative_to(ROOT).as_posix()))
    return tuple(gates)


def module_gates(path: 'pathlib.Path', relative: 'Optional[str]' = None) -> 'tuple[Gate, ...]':
    """The gates of one module, in source order."""
    parsed = _parse(path)
    if parsed is None:
        return ()
    source, tree = parsed

    module = _scan(tree, _own_name(path))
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


def _skip_unless(node: 'ast.AST') -> 'Iterator[ast.Call]':
    """The ``skipUnless`` decorators of one definition."""
    for decorator in node.decorator_list:  # type: ignore[attr-defined]
        if isinstance(decorator, ast.Call):
            func = decorator.func
            if (func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')) == 'skipUnless':
                yield decorator


def _condition(decorator: 'ast.Call') -> 'Optional[ast.expr]':
    """The condition a ``skipUnless`` is given, first or as ``condition=``; :data:`None` where a ``*`` or ``**``
    argument hides it."""
    if decorator.args and not isinstance(decorator.args[0], ast.Starred):
        return decorator.args[0]
    return next((keyword.value for keyword in decorator.keywords if keyword.arg == 'condition'), None)


def _skip_unless_conditions(node: 'ast.AST') -> 'Iterator[ast.expr]':
    """The condition of each ``skipUnless`` decorating one definition."""
    for decorator in _skip_unless(node):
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
    for decorator in _skip_unless(node):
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
