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
   ``find_spec('furo') is not None``, a gate named by its source text. An ``or`` of
   probes needs one side (:func:`flag_alternatives`).
2. **What a flag requires**, from :func:`flag_requirements`: the modules its
   definition probes with ``find_spec`` or ``import_module``, called as an
   attribute, by its name, or by another name every binding of which in the module
   binds one, as ``from importlib.util import find_spec as fs`` and
   ``fs = importlib.util.find_spec`` do. A probe under a ``not``, compared
   ``is None`` or ``== None``, or tested ``in`` a one-element container of
   :data:`None`, as ``x in (None,)`` and ``None in [x]`` are, asks for the module's
   absence and requires nothing; ``is not None``, ``!= None`` and ``not in`` are the
   plain probe, and a ``not`` over a comparison negates it again. A container
   holding anything beside :data:`None` is no comparison with it, and its probe
   reads as needed. An early-out guard in a helper,
   ``if T:`` over a body every way through which ends in a falsy return, as
   ``return False`` or a bare ``return`` does, reads as ``not T``, so a helper
   opening with ``if find_spec('furo') is None: return False`` requires ``furo``.
   A flag defined in another module resolves through the import.
3. **Which jobs reach it and what they install**, from :func:`pytest_jobs`: each
   job of :data:`WORKFLOW` that runs pytest, with the extras of its install line and
   the paths it selects, the project pins :mod:`tests._pins` prints among them.

:data:`MODULE_PROVIDERS` is the one hand-written link, since an import name and the
distribution shipping it differ (``yaml`` is PyYAML's); which extra carries a
distribution is read from :file:`pyproject.toml`. A ``skipIf``, or a skip raised in a
test's body, is invisible here, so a dependency gate is written as ``skipUnless``.
Environment markers are not evaluated: an extra counts as installing everything it
lists.

"""

from __future__ import annotations

import ast
import functools
import re
from typing import TYPE_CHECKING, NamedTuple

from tests import _pins
from tests._workflows import ROOT, WORKFLOWS

if TYPE_CHECKING:
    import pathlib
    from typing import Any, Iterator, Optional, TypeAlias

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
#: flag needs no :data:`MODULE_PROVIDERS` entry and is never a gap. A plain
#: ``shutil.which`` or ``os.name`` condition needs no entry either: it probes no module.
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
#: A module-level helper, as :func:`_helpers` finds them.
_Helper: 'TypeAlias' = 'ast.FunctionDef | ast.Lambda'


def _module_probes(node: 'ast.AST', probes: 'dict[str, frozenset[str]]') -> 'bool':
    """Whether ``node`` is a call asking whether a module is importable: one of :data:`_PROBES` called as an
    attribute, through ``getattr``, or by a name of ``probes``, their :func:`~tests._pins.call_aliases`."""
    return isinstance(node, ast.Call) and bool(_pins.referenced(node.func, _PROBES, probes))


def _helpers(tree: 'ast.Module') -> 'dict[str, _Helper]':
    """The module-level helpers of ``tree``, by name: each ``def``, and each name bound once, and only, anywhere in
    the module, to a ``lambda`` at module level, as ``fs = lambda name: find_spec(name) is not None`` binds ``fs``."""
    helpers = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}  # type: dict[str, _Helper]
    bindings = _pins.name_bindings(tree)
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Lambda):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                # Bound by this assignment, and nowhere else in the module.
                if isinstance(target, ast.Name) and len(bindings[target.id]) == 1:
                    helpers.setdefault(target.id, node.value)
    return helpers


def _string_args(node: 'ast.Call', names: 'dict[str, tuple[str, ...]]') -> 'Iterator[str]':
    """String arguments of ``node``, a name resolved through ``names``."""
    for arg in node.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            yield arg.value
        elif isinstance(arg, ast.Name):
            yield from names.get(arg.id, ())


def _string_sequence(node: 'ast.expr', names: 'dict[str, tuple[str, ...]]') -> 'tuple[str, ...]':
    """The strings of a tuple or list literal, or of a name bound to one."""
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(element.value for element in node.elts
                     if isinstance(element, ast.Constant) and isinstance(element.value, str))
    if isinstance(node, ast.Name):
        return names.get(node.id, ())
    return ()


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


def _probed_modules(node: 'ast.AST', names: 'dict[str, tuple[str, ...]]',
                    helpers: 'dict[str, _Helper]', probes: 'dict[str, frozenset[str]]', negated: 'bool' = False,
                    seen: 'frozenset[str]' = frozenset()) -> 'Iterator[str]':
    """Module names ``node`` requires importable.

    Walked by hand for polarity: ``find_spec('a') and not find_spec('b')`` needs
    ``a`` and the absence of ``b``, which a flat walk reads as needing both. A probe
    is a call of ``find_spec`` or ``import_module`` as an attribute, through
    ``getattr``, or by a name of ``probes``, their :func:`~tests._pins.call_aliases`.
    A ``not``, and a comparison ``is None`` or ``== None``, negates what it holds, as a
    test ``in`` a container holding :data:`None` alone does; ``is not None``,
    ``!= None`` and ``not in`` leave it as it is, so ``not (find_spec('b') is None)``
    needs ``b``. A comparison with anything else is walked as any other node, its
    probes read as needed. A call to a module-level :func:`helper <_helpers>`, a
    ``def`` or a ``lambda`` bound once to a name, contributes its string arguments
    and what its body probes, where an early-out guard, ``if T:`` over a body every
    way through which ends in a falsy return, negates ``T``; that body, which ends
    the helper falsy, is not read, and its ``else`` reads as it stands. ``seen``
    stops a recursive helper.

    """
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield from _probed_modules(node.operand, names, helpers, probes, not negated, seen)
        return

    compared = _compared_with_none(node)
    if compared is not None:
        operand, negates = compared
        yield from _probed_modules(operand, names, helpers, probes, negated != negates, seen)
        return

    if isinstance(node, ast.If) and _early_out(node):
        yield from _probed_modules(node.test, names, helpers, probes, not negated, seen)
        for statement in node.orelse:
            yield from _probed_modules(statement, names, helpers, probes, negated, seen)
        return

    if isinstance(node, ast.Call):
        helper = node.func.id if isinstance(node.func, ast.Name) else None
        if _module_probes(node, probes):
            if not negated:
                yield from _string_args(node, names)
            return
        if helper is not None and helper in helpers and helper not in seen:
            if not negated:
                yield from _string_args(node, names)
                body = helpers[helper].body  # a ``lambda``'s is one expression
                for statement in body if isinstance(body, list) else [body]:
                    yield from _probed_modules(statement, names, helpers, probes, negated, seen | {helper})
            return

    for child in ast.iter_child_nodes(node):
        yield from _probed_modules(child, names, helpers, probes, negated, seen)


def _string_bindings(tree: 'ast.Module', expression: 'ast.expr') -> 'dict[str, tuple[str, ...]]':
    """Names bound to string sequences: at module level, and the loop variable of a
    comprehension in ``expression``, as ``all(find_spec(n) ... for n in ('a', 'b'))``."""
    bindings = {}  # type: dict[str, tuple[str, ...]]
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    sequence = _string_sequence(node.value, bindings)
                    if sequence:
                        bindings[target.id] = sequence

    for walked in ast.walk(expression):
        if isinstance(walked, (ast.GeneratorExp, ast.ListComp, ast.SetComp)):
            for generator in walked.generators:
                if isinstance(generator.target, ast.Name):
                    sequence = _string_sequence(generator.iter, bindings)
                    if sequence:
                        bindings[generator.target.id] = sequence
    return bindings


def _alternatives(expression: 'ast.expr', names: 'dict[str, tuple[str, ...]]', helpers: 'dict[str, _Helper]',
                  probes: 'dict[str, frozenset[str]]') -> 'Optional[tuple[frozenset[str], ...]]':
    """The modules each side of a top-level ``or`` of probes requires, or :data:`None`.

    A side probing nothing can be true without any module, so the ``or`` reads as none.

    """
    if not (isinstance(expression, ast.BoolOp) and isinstance(expression.op, ast.Or)):
        return None
    options = tuple(frozenset(_probed_modules(value, names, helpers, probes)) for value in expression.values)
    return options if all(options) else None


class _Reading(NamedTuple):
    """What one flag definition or inline condition probes."""

    #: The modules it needs importable.
    requires: 'frozenset[str]'
    #: The module sets any one of which suffices, for a top-level ``or``.
    alternatives: 'Optional[tuple[frozenset[str], ...]]'


def _read(tree: 'ast.Module', expression: 'ast.expr', helpers: 'dict[str, _Helper]',
          probes: 'dict[str, frozenset[str]]') -> '_Reading':
    bindings = _string_bindings(tree, expression)
    return _Reading(frozenset(_probed_modules(expression, bindings, helpers, probes)),
                    _alternatives(expression, bindings, helpers, probes))


def _parse(path: 'pathlib.Path') -> 'Optional[tuple[str, ast.Module]]':
    """``path``'s source and tree, or :data:`None` where it cannot be read or parsed."""
    try:
        source = path.read_text(encoding='utf-8')
        return source, ast.parse(source)
    except (OSError, SyntaxError):
        return None


def _module_readings(path: 'pathlib.Path') -> 'tuple[dict[str, _Reading], dict[str, _Reading]]':
    """The ``HAS_*`` flags a module defines, and its inline gates, each read once."""
    parsed = _parse(path)
    if parsed is None:
        return {}, {}
    source, tree = parsed

    helpers = _helpers(tree)
    probes = _pins.call_aliases(tree, _PROBES)
    definitions = {}  # type: dict[str, _Reading]
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.startswith('HAS_'):
                    definitions[target.id] = _read(tree, node.value, helpers, probes)

    inline = {}  # type: dict[str, _Reading]
    for scope, _ in _decorated(tree):
        for condition in _skip_unless_conditions(scope):
            if _probes(tree, condition, helpers, probes):
                inline[_label(source, condition)] = _read(tree, condition, helpers, probes)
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


def _flag_imports(tree: 'ast.Module') -> 'dict[str, str]':
    """``HAS_*`` flags ``tree`` imports by name, and the path of the module each came from."""
    imported = {}  # type: dict[str, str]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            for alias in node.names:
                if alias.name.startswith('HAS_') and alias.asname is None:
                    imported[alias.name] = node.module.replace('.', '/') + '.py'
    return imported


def _module_imports(tree: 'ast.Module') -> 'dict[str, str]':
    """Names ``tree`` binds to another module of the repository, and that module's path."""
    bound = {}  # type: dict[str, str]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None and not node.level:
            for alias in node.names:
                bound[alias.asname or alias.name] = f'{node.module}.{alias.name}'
        elif isinstance(node, ast.Import):
            # A plain `import a.b` binds `a`, which holds no flag.
            bound.update((alias.asname, alias.name) for alias in node.names if alias.asname)

    found = {}  # type: dict[str, str]
    for name, module in bound.items():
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
        origin = (_flag_imports(parsed[1]).get(gate.flag) if gate.via is None
                  else _module_imports(parsed[1]).get(gate.via))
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

    helpers = _helpers(tree)
    probes = _pins.call_aliases(tree, _PROBES)
    gates = []  # type: list[Gate]
    for node, class_name in _decorated(tree):
        gates.extend(_gates_of(node, relative or path.as_posix(), class_name, source, tree, helpers, probes))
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


def _skip_unless_conditions(node: 'ast.AST') -> 'Iterator[ast.expr]':
    """The condition of each ``skipUnless`` decorating one definition."""
    for decorator in _skip_unless(node):
        if decorator.args:
            yield decorator.args[0]


def _label(source: 'str', condition: 'ast.expr') -> 'str':
    """An inline condition's source text, on one line."""
    return ' '.join((ast.get_source_segment(source, condition) or '').split())


def _probes(tree: 'ast.Module', condition: 'ast.expr', helpers: 'dict[str, _Helper]',
            probes: 'dict[str, frozenset[str]]') -> 'bool':
    """Whether ``condition`` itself asks for a module, rather than only naming a flag."""
    return next(_probed_modules(condition, _string_bindings(tree, condition), helpers, probes), None) is not None


def _gates_of(node: 'ast.AST', relative: 'str', class_name: 'Optional[str]', source: 'str', tree: 'ast.Module',
              helpers: 'dict[str, _Helper]', probes: 'dict[str, frozenset[str]]') -> 'Iterator[Gate]':
    """The gates decorating one class or function: each ``HAS_*`` it names, bare or as
    ``<module>.HAS_*``, and its condition where that probes a module itself."""
    func_name = None if isinstance(node, ast.ClassDef) else node.name  # type: ignore[attr-defined]
    lineno = node.lineno  # type: ignore[attr-defined]
    for decorator in _skip_unless(node):
        for inner in ast.walk(decorator):
            if isinstance(inner, ast.Name) and inner.id.startswith('HAS_'):
                yield Gate(inner.id, relative, lineno, class_name, func_name)
            elif (isinstance(inner, ast.Attribute) and inner.attr.startswith('HAS_')
                  and isinstance(inner.value, ast.Name)):
                yield Gate(inner.attr, relative, lineno, class_name, func_name, inner.value.id)
        if decorator.args and _probes(tree, decorator.args[0], helpers, probes):
            yield Gate(_label(source, decorator.args[0]), relative, lineno, class_name, func_name)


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
