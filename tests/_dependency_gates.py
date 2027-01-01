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
   returned by a helper, on a nested ``def``, as an element of a display, as
   ``@[unittest.skipUnless][0](...)``, by such a name as an attribute of what
   holds it, as ``@H.s(...)`` after ``class H: s = unittest.skipUnless``, by a
   name an import binds to it that the module binds again anywhere, as by
   ``except ImportError: su = None``, a parameter, a loop or a class attribute,
   or may bind again, by a star import, a patch, ``globals()``, ``setattr`` or an
   ``exec``, or anywhere in a module of ``tests`` pytest does not collect, since a
   gate made so is read nowhere. A decorator names a flag bare,
   ``HAS_JINJA2``, or through its module, ``_workflows.HAS_YAML``, resolved through
   that import; or it probes inline, ``find_spec('furo') is not None``, a gate named
   by its source text. Its condition is read first or as ``condition=``, and one
   passed through ``*`` or ``**`` is refused. An ``or`` of probes needs one side
   (:func:`flag_alternatives`).
2. **What a flag requires**, from :func:`flag_requirements`: the modules its
   definition probes with ``find_spec`` or ``import_module``, called as an
   attribute, by its name, or by another name, as ``from importlib.util import
   find_spec as fs`` and ``fs = importlib.util.find_spec`` do, with the module
   passed first or as ``name=``, or through a helper's parameter, bound to the
   argument the call passes it, by position or keyword, else to its default, read
   in the module where Python evaluates it. It reads so where it is called by a
   name the module binds only by imports of it or once by an assignment of one, or
   by a chain of attributes off such a name or an import of its module, and the
   module sets none of the parts of the dotted name it holds, nor any
   ``__class__`` or ``__code__``, as an attribute of anything, nor that name, nor
   any attribute of ``importlib``, a module under it or what one holds, or of
   ``_frozen_importlib``, ``_frozen_importlib_external``, ``_imp`` or
   :mod:`zipimport`, reached by an import or by a call of ``__import__``,
   ``import_module``, ``resolve_name`` or ``locate`` given its name or one this scan
   cannot spell, by a store, ``setattr``, a patch or through a namespace, sets no
   entry of ``sys.modules``, replaces no ``__import__``, changes no ``sys.path``,
   ``sys.meta_path``, ``sys.path_hooks`` or ``sys.path_importer_cache``, gives
   ``patch.dict`` no string naming ``sys.__dict__``, and uses :mod:`sys`, a module
   of the import machinery, the
   namespace of one, a copy of it, a value out of it or off one, the probe too,
   only as :func:`_read_only` lists a read, a module or a value compared only
   by ``is`` or ``is not`` or with constants, since another operand's method is
   given it, a value on the right of ``in`` beside a string too, a module given
   to ``isinstance``, or a value to it or ``issubclass``, only first beside a
   class :func:`_unbound_classes` reads, a value given ``format`` only first,
   and no reading builtin the module may rebind (:func:`_rebound_builtins`),
   after JarryShaw/PyPCAPKit@b894095, every one counting as rebound beside a
   ``__builtins__`` keyword, as ``dict(__builtins__=...)`` handed to a runner as its
   globals, unless the call is the builtin runner's locals (#550),
   binds no name a probe is called through by a star import, binds no name an
   import binds to :mod:`sys` or a module of the import machinery any other way too
   (:func:`_machinery_shadowed`), sets no builtin the import machinery loads, as
   ``isinstance``, on what :func:`_builtins_owner` traces to :mod:`builtins`, as
   ``print.__self__``, ``inspect.builtins`` or an alias, or a string naming it, by a
   store, ``setattr`` or a patch (:func:`_builtins_set`), and uses the namespace of
   :mod:`builtins`, or of
   an owner :func:`_reach` cannot trace, only as :func:`_held_read` reads one, an
   item or ``get`` of it by a key it spells read as ``getattr`` of that key, a name
   bound to it only where the module reaches
   neither its own namespace nor a frame's nor spells that name, after
   JarryShaw/PyPCAPKit#4267, ``os.sys`` read as :mod:`sys` (#562), an item or
   ``get`` by a key this scan cannot spell, and ``values`` or ``items``, of the
   namespace of :mod:`builtins` or of an owner it cannot trace, or of any namespace
   where an attribute of :data:`_SEARCHED` of what it gives is reached any way but
   reading it, as :func:`_path_changed` reads one, since that may be :mod:`sys`, as
   ``getattr`` by such a key may be (#550), wherever in the module, in the code
   ``exec``, ``eval`` or ``compile`` is given too, ``compile`` off what may be
   :mod:`builtins` too (#550), as :func:`_runs_unread` reads it. ``patch.multiple``
   given a string target reads as setting a member of :mod:`sys` or of the import
   machinery only where it is a part of a probe's chain, what ``**`` gives, or one
   of :data:`_FINDERS` (``sys.modules``, ``__import__``, ``import_module`` or
   ``resolve_name``), and a builtin the import machinery loads only where the string
   names :mod:`builtins`, so ``patch.multiple('sys', meta_path=[])`` reads (#550).
   Any other call of one, as after ``importlib.util.find_spec = ...`` or
   ``importlib.util = ...``, or of ``find_spec`` bound twice or by a ``def``,
   probes a module this scan cannot read. Every probe refuses where the module
   reaches :mod:`gc`, which finds every namespace, by an import, or a call given, or
   an item keyed by, a string spelling it or a name in it, as
   ``import_module('gc')``, in code a runner is given too, a call giving out no
   object, as ``gc.collect()``, included
   (:func:`_gc_reached`, #550). A helper's free names and the helpers it calls
   resolve in the module, never in its caller, as Python resolves them. A name holds
   a string, or a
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
   A flag defined in another module resolves through the import, as
   :func:`flag_requirements` says. A gate with a probe whose module this scan cannot
   read, needed or asked to be absent, alone or beside probes it can, still gates,
   on nothing it can name, so :mod:`tests.project.test_dependency_gates` refuses it
   rather than reading it as requiring nothing, or as requiring only the rest.
3. **Which jobs reach it and what they install**, from :func:`pytest_jobs`: each
   job of :data:`WORKFLOW` that runs ``python -m pytest``, with the extras of its
   install line and the paths it selects, the project pins :mod:`tests._pins`
   prints among them.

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
This scan reads a test module as written, so a reach routed through other code is
outside it: another module's attribute or a call's result other than those named
here, as ``timeit.gc`` or ``functools.partial(__import__, 'sys')()``, a frame's
``f_builtins``, or a string another module runs, as ``timeit.timeit`` does (#550).

A store or patch another module of this repository makes on this one, at import or
in a function, is read where this one runs it, by an absolute import, through one it
imports, or by a string naming it, and its text spells this one's last name, as
JarryShaw/PyPCAPKit@0974204 reads it, and through every module spelling that name
where this one imports by a name this scan cannot spell; a call here of what a
module of this repository binds, given this module or its name, sets any name.
``patch.dict`` of a name bound only to a new dict sets no entry (#547). An entry for
any module refuses every probe, since the probed module may import it, as ``sphinx``
imports ``docutils``. A :mod:`unittest.mock` patch of the module that this scan does
not see reads as patching nothing, and these are known (#319, #547):

- a patch or store another module makes on this one, or on the locals of a frame
  of it, as through ``sys._getframe(1).f_locals``, where this one does not run
  it, as another module of ``tests`` pytest collects does, or where its text
  does not spell this one's last name, as one finding it through
  ``sys.modules.items()`` or a name built of pieces; one a module an extended
  ``__path__`` finds runs, in place of the file read here; and a patcher another
  module's ``pkgutil.resolve_name`` or ``pydoc.locate`` returns, of a name it
  cannot spell, as JarryShaw/PyPCAPKit@2c9c7fc states them;
- a name of a module of this repository imported here and reached any way but
  called, as passed to a function that calls it;
- a store another module makes on a third, as ``os.path.m = ...`` in a module of
  ``tests`` where this one patches an owner off ``os.path.m`` or a string target
  through it, as ``'os.path.m.N'``, or into a namespace it holds, as
  ``ns = os.path.__dict__`` does, that this one writes by item; and a store or
  patch, another module's or one of this one's by a name it cannot spell, of an
  attribute of a module of this repository this one gives ``patch.dict``, as
  ``tests.o.ns = 'sys.__dict__'`` in ``tests.third``, since what that attribute
  holds is read in its module's source;
- an owner a module outside this repository holds or computes, as through its
  module ``__getattr__``, since anything off such a module reads as not this one;
- an object off an import, or a name bound only to one, that a call given it here
  changes by item or by a method, as ``put(other.R)`` setting ``other.R['m']``,
  which a helper then returns, since such a name is taken for no container;
- a module of this repository with this one's last name but not this one, as
  ``tests/project/test_read.py`` beside ``tests/test_read.py``, a string target
  through which, as ``'tests.project.test_read.m.N'``, reads the rest off this one;
- a patcher a class of a module of this repository inherits, or its metaclass
  gives it, as ``K.q`` where ``class K(B)`` and ``B`` binds ``q``, since only the
  body of the class is read;
- an entry of ``sys.modules`` a module of this repository sets that an import
  here then finds, where no module on the way to that import, nor one those
  import by name, ``import_module``, ``__import__`` with its ``fromlist`` or a
  level, ``pkgutil.resolve_name``, ``pydoc.locate`` or ``runpy.run_module``,
  runs it, none of them runs code by ``exec``, ``eval``, ``runpy.run_path`` or a
  loader's ``exec_module`` or ``load_module``, and none changes where an import
  searches: as where this module runs it itself, by ``import tests.third``
  setting ``sys.modules['tests.other']``, or patching ``builtins.__import__``,
  before ``import tests.other``, by path or through a string mock target too, or
  another runs it any other way, as ``importlib.util.find_spec`` of a submodule
  of it does, which imports its package, or :class:`types.FunctionType` over
  ``compile()``, :mod:`unittest`'s ``loadTestsFromName`` or
  ``pytest.importorskip``, since only imports on the way are followed;
- an import hook that hands an import the module, as a finder this module puts
  on ``sys.meta_path`` or ``sys.path_hooks``, or a patch of what the import
  system calls within, as ``importlib._bootstrap._gcd_import``, since only
  ``sys.modules``, ``__import__``, ``import_module``, ``resolve_name`` and
  ``locate`` are read as where an import or a string target finds a module, and
  a change to ``sys.path``, ``sys.meta_path``, ``sys.path_hooks`` or
  ``sys.path_importer_cache`` only in a module on the way, which reads as
  running any.

"""

from __future__ import annotations

import ast
import copy
import functools
import itertools
import keyword
import re
import string
import tokenize
import unicodedata
import weakref
from typing import TYPE_CHECKING, NamedTuple

from tests import _pins
from tests._workflows import ROOT, WORKFLOWS

if TYPE_CHECKING:
    import pathlib
    from collections.abc import Callable, Iterable, Iterator
    from typing import Any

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
NON_DISTRIBUTION_FLAGS: dict[str, str] = {}


class Exclusion(NamedTuple):
    """A gap that is known and deliberate, so not reported."""

    #: Job name -> the top-level packages it knowingly does not install. Checked for
    #: equality with what :func:`dependency_gate_gaps` derives, so an entry that stops
    #: being true fails rather than silencing the next gap.
    dark: dict[str, tuple[str, ...]]
    #: Why the dependency is not installed.
    reason: str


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
    name: str
    #: Extras asked of it, as ``{'socks'}`` for ``requests[socks]``.
    extras: frozenset[str]
    #: The environment marker, for diagnostics only.
    marker: str | None
    #: The requirement as :file:`pyproject.toml` spells it.
    text: str


class Gate(NamedTuple):
    """One ``skipUnless`` gate in the suite."""

    #: The flag, as ``'HAS_JINJA2'``, or an inline condition's source text.
    flag: str
    #: Module holding the decorator, relative to the repository root.
    module: str
    #: Line the decorated definition starts on.
    lineno: int
    #: Enclosing class, for a method or class gate alike; :data:`None` for a function.
    class_name: str | None
    #: The decorated function, or :data:`None` for a class gate.
    func_name: str | None
    #: The module name a ``<module>.HAS_*`` gate reads its flag through, as ``'_workflows'``.
    via: str | None = None


class Job(NamedTuple):
    """A job of :data:`WORKFLOW` that runs ``python -m pytest``."""

    #: Job name as the workflow spells it.
    name: str
    #: Extras of its install line, in order.
    extras: tuple[str, ...]
    #: The paths its pytest step collects; ``tests``, the ``testpaths``, where it names none.
    paths: tuple[str, ...]
    #: The paths it leaves out with ``--ignore``.
    ignored: tuple[str, ...] = ()
    #: What it does with the project pins :func:`tests._pins.project_pin_paths`
    #: prints: ``'run'`` runs them, ``'ignored'`` leaves each out, ``''`` asks for none.
    pins: str = ''


class Gap(NamedTuple):
    """Gated tests a job reaches without installing what they are gated on."""

    #: The flag.
    flag: str
    #: The job that reaches them.
    job: str
    #: Top-level packages the job does not install, sorted.
    missing: tuple[str, ...]
    #: The gates, by module and line.
    gates: tuple[Gate, ...]


def requirement_key(text: str) -> Requirement:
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


def provided_by(requirements: tuple[Requirement, ...], provider: str) -> bool:
    """Whether ``requirements`` installs ``provider``, itself spelt as a requirement.

    Asymmetric on extras: ``requests[socks]`` provides ``requests``, while plain
    ``requests`` does not provide ``requests[socks]``.

    """
    wanted = requirement_key(provider)
    return any(candidate.name == wanted.name and wanted.extras <= candidate.extras
               for candidate in requirements)


def _strip_comment(line: str) -> str:
    """``line`` up to its first ``#`` that an even number of double quotes precedes, since no backslash escapes one."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == '#' and not quoted:
            return line[:index]
    return line


def _toml_array(text: str, name: str) -> tuple[Requirement, ...] | None:
    """The ``name = [ ... ]`` array in ``text`` of double-quoted strings, none holding an escaped quote.

    Bracket-counted after stripping comments, since ``"requests[socks]"`` holds a
    ``]`` before the array's own.

    """
    match = re.search(rf'(?m)^{re.escape(name)}\s*=\s*\[', text)
    if match is None:
        return None

    depth = 0
    body: list[str] = []
    for line in text[match.end() - 1:].splitlines(keepends=True):
        stripped = _strip_comment(line)
        body.append(stripped)
        depth += stripped.count('[') - stripped.count(']')
        if depth <= 0:
            break
    return tuple(requirement_key(item) for item in re.findall(r'"([^"]*)"', ''.join(body)))


def _toml_section(text: str, header: str) -> str:
    """The body of TOML table ``header``, up to the next table header."""
    match = re.search(rf'(?ms)^\[{re.escape(header)}\]\n(.*?)(?=^\[|\Z)', text)
    if match is None:
        raise AssertionError(f'{PYPROJECT} has no [{header}] table')
    return match.group(1)


@functools.lru_cache(maxsize=1)
def declared_requirements() -> dict[str, tuple[Requirement, ...]]:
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


def _top_level_providers(module: str) -> tuple[str, ...]:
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


@functools.cache
def extras_providing(module: str) -> frozenset[str]:
    """Every extra, or :data:`CORE`, whose requirements make ``module`` importable.

    Empty for a mapped module no extra carries, so every job reaching its gate is a
    :class:`Gap`; an unmapped module fails.

    """
    declared = declared_requirements()
    satisfying: set[str] = set()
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
#: of :data:`_IMPORTERS`: ``pkgutil.resolve_name``, ``pydoc.locate`` and ``runpy.run_module``.
_LOADERS = frozenset({'resolve_name', 'locate', 'run_module'})
#: Functions running code they are given or find by a path or a loader, which :func:`_imported_sources` does not
#: follow: those of :data:`_RUNNERS`, ``runpy.run_path``, and a loader's ``exec_module`` and ``load_module``.
_RUN_ANY = _RUNNERS | frozenset({'run_path', 'exec_module', 'load_module'})
#: The attributes whose replacement changes what an import or a string target of :mod:`unittest.mock` finds:
#: ``sys.modules``, ``builtins.__import__``, ``importlib.import_module`` and ``pkgutil.resolve_name``, off any owner.
_FINDERS = frozenset({'modules', '__import__', 'import_module', 'resolve_name'})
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
    position: tuple[int, int]
    #: What binds the name: a ``Name`` target, a ``def`` or ``class``, an import, a capture, a ``global``.
    node: ast.AST
    #: What a plain assignment binds the name to, or what a ``for`` loop runs it over; :data:`None` for any other.
    value: ast.expr | None
    #: Whether :attr:`value` is what a ``for`` loop runs the name over.
    iterates: bool


class _Helper(NamedTuple):
    """A module-level helper, as :func:`_scan` finds them."""

    #: Its ``def``, or the ``lambda`` its name is bound to.
    node: ast.FunctionDef | ast.Lambda
    #: What each defaulted parameter's default holds, read where Python evaluates it: in the module, never in a
    #: caller.
    defaults: dict[str, tuple[str, ...]]


class _Module(NamedTuple):
    """One module, as :func:`_scan` reads it: what a helper's free names and the helpers it calls resolve to,
    since Python resolves them in the module, never in the caller."""

    #: What each name bound at module level holds, as :func:`_scope_strings` reads it.
    names: dict[str, tuple[str, ...]]
    #: Each name bound at module level to a ``def``, a ``class`` or a ``lambda``, and its :class:`_Helper`;
    #: :data:`None` for one this scan cannot follow, so that a call of it is :data:`_UNREAD`.
    helpers: dict[str, _Helper | None]
    #: Names bound only to a probe, the :func:`~tests._pins.call_aliases` of :data:`_PROBES`.
    probes: dict[str, frozenset[str]]
    #: The names bound once at module level and rebound nowhere: by no ``global`` elsewhere, as no attribute of
    #: anything, by no :func:`patch <_patched>` of the module, and through no namespace :func:`_namespace_written`
    #: finds reached or ``from ... import *``.
    settled: frozenset[str]
    #: Each ``def`` and ``class``, by ``id``, and the names bound in the scopes around it short of the module,
    #: where its decorators are evaluated.
    around: dict[int, frozenset[str]]
    #: Names bound only to ``skipUnless``, its :func:`~tests._pins.call_aliases`.
    skippers: dict[str, frozenset[str]]
    #: The names and dotted chains of attributes calling a probe that holds it, each with the one it holds
    #: (:func:`_probe_names`); a call of a probe by any other is read as one of a module it cannot read.
    trusted: dict[str, frozenset[str]]


def _module_probes(node: ast.AST, probes: dict[str, frozenset[str]]) -> bool:
    """Whether ``node`` is a call asking whether a module is importable: one of :data:`_PROBES` called as an
    attribute, through ``getattr``, or by a name of ``probes``, their :func:`~tests._pins.call_aliases`."""
    return isinstance(node, ast.Call) and bool(_pins.referenced(node.func, _PROBES, probes))


def _trusted(node: ast.Call, module: _Module) -> bool:
    """Whether the probe ``node`` calls is one, by a name or chain of :attr:`_Module.trusted`."""
    func = node.func.value if isinstance(node.func, ast.NamedExpr) else node.func
    return bool(module.trusted.get(_probe_key(func) or ''))


def _probe_key(node: ast.AST) -> str | None:
    """The name or dotted chain of attributes ``node`` spells, as ``importlib.util.find_spec``, a ``getattr`` of one
    by a constant name too, which :func:`_getattrs` has rewritten so; :data:`None` for anything else."""
    return _dotted(node)


#: Each of :data:`_PROBES` by the dotted name an import of it spells.
_PROBE_PATHS = {'importlib.util.find_spec': 'find_spec', 'importlib.import_module': 'import_module'}
#: The modules holding one of :data:`_PROBES`.
_PROBE_MODULES = frozenset(path.rpartition('.')[0] for path in _PROBE_PATHS)


def _import_paths(tree: ast.Module) -> dict[str, list[str]]:
    """Each name ``tree`` binds by an import, in any scope, with the dotted name each import binds it to, ``''``
    for a relative one: ``importlib`` for ``import importlib.util``, ``importlib.util.find_spec`` for ``from
    importlib.util import find_spec``; read once per tree, as :func:`_name_bindings` is."""
    found = _IMPORT_PATHS.get(tree)
    if found is not None:
        return found
    found = _IMPORT_PATHS[tree] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.asname or alias.name.partition('.')[0], []).append(
                    alias.name if alias.asname else alias.name.partition('.')[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                found.setdefault(alias.asname or alias.name, []).append(
                    '' if node.level else f'{node.module}.{alias.name}')
    return found


def _paths_of(name: str, tree: ast.Module, seen: frozenset[str] = frozenset()) -> list[str] | None:
    """The dotted names ``name`` holds where ``tree`` binds it, in any scope, only by imports, or once by an
    assignment of a chain of attributes off such a name, as ``u = importlib.util``; :data:`None` otherwise."""
    bound = _name_bindings(tree).get(name, ())
    paths = _import_paths(tree).get(name, [])
    if paths and len(paths) == len(bound):
        return paths
    if paths or len(bound) != 1 or bound[0] is None or name in seen:
        return None
    dotted = _dotted(bound[0].value if isinstance(bound[0], ast.NamedExpr) else bound[0])
    head, _, rest = (dotted or '').partition('.')
    found = _paths_of(head, tree, seen | {name}) if dotted else None
    return None if found is None else [f'{path}.{rest}' if rest else path for path in found]


#: The attributes of the standard library that hold :mod:`builtins` under a name other than ``builtins``, found by
#: importing each module of :data:`sys.stdlib_module_names` on Python 3.11 and 3.15 (#550).
_BUILTINS_HELD = frozenset({'enum.bltns'})
#: The builtins the import machinery loads, as ``PathFinder._get_spec`` loads ``isinstance``, each a global the
#: functions of :mod:`importlib._bootstrap`, :mod:`importlib._bootstrap_external` and :mod:`importlib.util` load from
#: :mod:`builtins`, by :mod:`dis` on Python 3.11 and 3.15 (#550); ``print``, which ``_verbose_message`` calls only
#: under ``-v``, is not among them.
_MACHINERY_BUILTINS = frozenset({
    'AttributeError', 'DeprecationWarning', 'EOFError', 'Exception', 'FileExistsError', 'FileNotFoundError',
    'ImportError', 'ImportWarning', 'IndexError', 'KeyError', 'ModuleNotFoundError', 'NotADirectoryError',
    'NotImplemented', 'NotImplementedError', 'OSError', 'PermissionError', 'RecursionError', 'RuntimeError',
    'StopIteration', 'TypeError', 'ValueError', '__import__', 'any', 'bool', 'bytearray', 'compile', 'delattr', 'dict',
    'exec', 'getattr', 'hasattr', 'hash', 'id', 'int', 'isinstance', 'iter', 'len', 'list', 'max', 'memoryview', 'next',
    'object', 'range', 'repr', 'reversed', 'set', 'setattr', 'sorted', 'staticmethod', 'str', 'super', 'tuple', 'type',
    'vars'})


def _builtins_path(path: str) -> bool:
    """Whether the dotted ``path`` :func:`_reach` gives may name :mod:`builtins` or its namespace: one with a part
    ``builtins`` or ``__builtins__``, as ``unittest.mock.builtins`` and ``os.__builtins__`` have, or one this scan
    cannot spell (``*``), or one off an attribute of :data:`_BUILTINS_HELD`, as ``enum.bltns`` (#550)."""
    parts = path.split('.')
    return bool({'builtins', '__builtins__', '*'} & set(parts)) or any(
        '.'.join(parts[:index]) in _BUILTINS_HELD for index in range(2, len(parts) + 1))


def _selves(tree: ast.Module) -> list[str]:
    """The first positional parameter, with no default, of each method of each class of ``tree`` outside a
    ``staticmethod``: its ``self``, or ``cls``."""
    return [(method.args.posonlyargs or method.args.args)[0].arg for klass in ast.walk(tree)
            if isinstance(klass, ast.ClassDef) for method in klass.body
            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
            and len(method.args.defaults) < len(method.args.posonlyargs) + len(method.args.args)
            and not any((_dotted(decorator) or '').rpartition('.')[2] == 'staticmethod'
                        for decorator in method.decorator_list)]


def _builtins_owner(node: ast.AST, tree: ast.Module, own: str,
                    selves: list[str]) -> bool | None:
    """Whether ``node`` of ``tree``, the module ``own`` is the last part of the name of, is :mod:`builtins` or its
    namespace: :data:`True` where :func:`_reach` traces it to a path :func:`_builtins_path` reads so, as an import of
    :mod:`builtins`, an alias, ``inspect.builtins``, ``from enum import bltns``, ``sys.modules['builtins']`` and
    ``print.__self__`` are, by a name bound once to one too; :data:`None` where this scan cannot trace it, as a
    parameter, which may be either; :data:`False` else, and for a chain off a name bound only as one of ``selves``,
    a method's ``self`` (#562, #550)."""
    bound: dict[str, tuple[ast.expr | None, ...]] = _name_bindings(tree)
    seen: set[str] = set()
    while True:
        paths = _reach(node, tree, own)
        if paths is not None:
            return any(_builtins_path(path) for path in paths)
        root = _chained(node)
        if not isinstance(root, ast.Name) or root.id in seen:
            return None
        values = bound.get(root.id, ())
        if values and selves.count(root.id) == len(values):  # only ever a method's ``self``
            return False
        if len(values) != 1 or values[0] is None:
            return None
        seen.add(root.id)
        node = values[0]


def _builtins_set(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may set or delete one of
    :data:`_MACHINERY_BUILTINS` on what :func:`_builtins_owner` traces to :mod:`builtins`, so that a probe may find
    nothing it would, as ``builtins.isinstance = ...`` makes ``PathFinder`` find nothing (#550): by a store or ``del``
    of it as an attribute, augmented too, ``setattr``, ``delattr``, ``__setattr__`` or ``__delattr__``,
    ``patch.object`` or ``patch.multiple``, of a string naming :mod:`builtins` too, a string target ``patch`` is given,
    as ``'builtins.isinstance'``, or ``patch.dict`` of a string naming its ``__dict__``, a name this scan cannot spell
    standing for any, but a target it cannot spell, given ``patch``, ``patch.dict`` or ``patch.multiple``, standing
    for none, as ``patch('builtins.' + k)`` does. A store on an owner it cannot trace sets none, as
    ``ns.id = 1`` does not, nor does ``patch.dict`` given ``'os.__builtins__'``."""
    patch = frozenset({'patch'})
    patchers = _call_aliases(tree, patch)
    setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))
    selves = _selves(tree)

    def held(node: ast.AST | None) -> bool:
        return node is not None and _builtins_owner(node, tree, own, selves) is True

    def named(node: ast.AST | None) -> bool:
        spelt = _spelt(node, own)
        return spelt is None or spelt in _MACHINERY_BUILTINS

    def under(node: ast.AST | None) -> str | None:  # the last part of a string naming builtins first
        spelt = _spelt(node, own)
        owner, _, name = (spelt or '').replace(':', '.').rpartition('.')
        return name if spelt is not None and _builtins_path(owner) else None

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            if node.attr in _MACHINERY_BUILTINS and held(node.value):
                return True
            continue
        if not isinstance(node, ast.Call):
            continue
        given = {keyword.arg: keyword.value for keyword in node.keywords}
        spread = None in given or any(isinstance(arg, ast.Starred) for arg in node.args)
        method = _method(node, patch, patchers)
        called = node.func.attr if isinstance(node.func, ast.Attribute) else None
        if _pins.referenced(node.func, frozenset({'setattr', 'delattr'}), setters):
            found = held(_argument(node, 0, 'obj')) and (spread or named(_argument(node, 1, 'name')))
        elif called in ('__setattr__', '__delattr__'):
            alone = len(node.args) == (3 if called == '__setattr__' else 2)  # as object.__setattr__(m, n, v)
            found = held(node.args[0] if alone else node.func.value) and (spread or named(
                node.args[1] if alone else node.args[0] if node.args else None))
        elif method == '':
            found = under(_argument(node, 0, 'target')) in _MACHINERY_BUILTINS
        elif method == 'object':
            found = held(_argument(node, 0, 'target')) and (spread or named(_argument(node, 1, 'attribute')))
        elif method == 'multiple':
            target = _argument(node, 0, 'target')
            found = (held(target) or _builtins_path((_spelt(target, own) or '').replace(':', '.'))) and (
                spread or bool(_MACHINERY_BUILTINS & set(given)))
        elif method == 'dict' and under(_argument(node, 0, 'in_dict')) == '__dict__':
            values = _argument(node, 1, 'values')
            found = spread or bool(_MACHINERY_BUILTINS & set(given)) or values is not None and not (
                isinstance(values, ast.Dict) and not any(named(key) for key in values.keys))
        else:
            continue
        if found:
            return True
    return False


def _gc_reached(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may reach :mod:`gc`, whose
    ``get_objects`` and ``get_referents`` find every namespace, of :mod:`sys`, of :mod:`importlib.util` and of
    :mod:`builtins` among them: by an import of it, or by a call given, or an item keyed by, a string spelling it or
    a name in it, as ``import_module('gc')``, ``pkgutil.resolve_name('gc:get_objects')`` and ``sys.modules['gc']``
    are (#550)."""
    for node in ast.walk(tree):
        if (isinstance(node, ast.Import) and any(alias.name.partition('.')[0] == 'gc' for alias in node.names)
                or isinstance(node, ast.ImportFrom) and not node.level
                and (node.module or '').partition('.')[0] == 'gc'):
            return True
        given = [*node.args, *(keyword.value for keyword in node.keywords)] if isinstance(node, ast.Call) else [
            node.slice] if isinstance(node, ast.Subscript) else []
        if any((_spelt(item, own) or '').replace(':', '.').partition('.')[0] == 'gc' for item in given):
            return True
    return False


def _runs_unread(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may run code that changes what a probe
    finds through one of :data:`_RUNNERS`, where :func:`_namespace_written` reads one as writing the module's namespace,
    which refuses a flag alone: one reached any way but called with a namespace of its own, as
    ``exec('sys.meta_path.clear()')`` and an alias do, in a ``def``, a ``lambda`` or a class body too, called off
    ``builtins``, through ``getattr(builtins, 'exec')`` or ``__builtins__['exec']`` as by name; or where the code one
    called so is given, or the builtin ``compile`` is, as is any ``compile`` reached by name or off what
    :func:`_builtins_owner` does not trace elsewhere, as ``mock.builtins``, ``print.__self__`` or ``inspect.builtins``
    (#550), as the string :func:`_code_text` resolves it to, read at the module's top level beside its statements, may
    do what :func:`_probe_names` reads as replacing a probe, as ``exec('sys.meta_path.clear()', {})`` does, or as
    :func:`_builtins_set` and :func:`_gc_reached` read it (#550); ``compile`` reached any other way does too. The code
    calls the builtins the namespace it is given, as globals or locals, may bind, so each it calls reads as rebound
    there, as by ``len = None`` beside its statements, unless that namespace is a display or ``dict()`` of constant keys
    naming none of them, or a name bound once to one whose every load is a runner's namespace; a key naming it, or
    ``__builtins__`` given as globals (:func:`_rebound_builtins`), a ``**`` splat, a computed key, a store into it,
    ``update`` or a name given anything else may, as ``exec(code, {'len': list.clear})`` does, and code ``compile``
    makes may run with any. Code that does not parse runs nothing; each runner's code is read so in turn. Code
    :func:`_code_text` does not resolve, as a parameter, a name bound twice, an item of a container, a code object held
    in a name or a call of anything but ``str`` or such a ``def``, is not followed, as :func:`_namespace_written` does
    not follow it."""
    def naming(node: ast.AST) -> bool:
        return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in _CODE_RUNNERS

    def builtin(node: ast.AST) -> bool:  # builtins, or what this scan cannot trace (#550)
        return _builtins_owner(node, current, own, _selves(current)) is not False

    def compiling(node: ast.AST | None) -> bool:
        func = node.func if isinstance(node, ast.Call) else None
        return (isinstance(func, ast.Name) and func.id == 'compile'
                or isinstance(func, ast.Attribute) and func.attr == 'compile' and builtin(func.value))

    def source(node: ast.Call) -> ast.AST | None:
        return node.args[0] if node.args else next(
            (keyword.value for keyword in node.keywords if keyword.arg == 'source'), None)

    def spaces(call: ast.Call) -> list[ast.AST | None]:
        return [call.args[index] if len(call.args) > index else next(
            (keyword.value for keyword in call.keywords if keyword.arg == name), None)
            for index, name in ((1, 'globals'), (2, 'locals'))]

    body: list[ast.stmt] = list(tree.body)
    todo: list[ast.Module] = [tree]
    seen: set[str] = set()
    rebound: set[str] = set()
    while todo:
        current = todo.pop()
        bound = _name_bindings(current)
        fresh = frozenset(name for name, values in bound.items()
                          if values and all(_fresh(value, frozenset()) for value in values))
        runs = [node for node in ast.walk(current) if isinstance(node, ast.Call)
                and isinstance(node.func, (ast.Name, ast.Attribute))
                and (node.func.id if isinstance(node.func, ast.Name) else node.func.attr) in _RUNNERS]
        handed = {id(space) for run in runs for space in spaces(run) if space is not None}
        loads: dict[str, list[ast.Name]] = {}
        for node in ast.walk(current):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                loads.setdefault(node.id, []).append(node)
        stored = _replaced_attributes(current, own)

        def binding(space: ast.AST | None, named: bool = True) -> frozenset[str] | None:
            if space is None:
                return frozenset()
            if isinstance(space, ast.Dict):
                keys = [key.value for key in space.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)]
                return frozenset(keys) if len(keys) == len(space.keys) else None
            if (isinstance(space, ast.Call) and isinstance(space.func, ast.Name) and space.func.id == 'dict'
                    and not bound.get('dict') and not space.args and all(item.arg for item in space.keywords)):
                return frozenset(item.arg for item in space.keywords)  # type: ignore[misc]
            values = bound.get(space.id, ()) if named and isinstance(space, ast.Name) else ()
            if (len(values) == 1 and values[0] is not None and not stored & {'*', space.id}  # type: ignore[union-attr]
                    and all(id(load) in handed for load in loads[space.id])):  # type: ignore[union-attr]
                return binding(values[0], False)
            return None

        codes: list[tuple[ast.AST | None, frozenset[str] | None]] = []
        exempt: set[int] = set()
        given: set[int] = set()
        running: set[int] = {id(run) for run in runs}
        for node in ast.walk(current):
            if not isinstance(node, ast.Call):
                continue
            if compiling(node):
                exempt.add(id(node.func))
                if id(node) not in given:
                    codes.append((source(node), None))
            elif id(node) in running:
                namespace = spaces(node)[0]
                if _fresh(namespace, fresh) and not any(isinstance(arg, ast.Starred) for arg in node.args[:2]):
                    exempt.add(id(node.func))
                    code = node.args[0] if node.args else None
                    given.add(id(code))
                    binds = [binding(space) for space in spaces(node)]
                    codes.append((source(code) if compiling(code) else code,  # type: ignore[arg-type]
                                  None if None in binds else frozenset().union(*binds)))  # type: ignore[arg-type]
        for node in ast.walk(current):
            if id(node) in exempt:
                continue
            if (isinstance(node, ast.Name) and node.id in _CODE_RUNNERS
                    or isinstance(node, ast.Attribute) and (node.attr in _RUNNERS
                                                            or node.attr == 'compile' and builtin(node.value))
                    or isinstance(node, ast.ImportFrom) and any(alias.name in _CODE_RUNNERS for alias in node.names)
                    or isinstance(node, ast.Subscript) and naming(node.slice)):
                return True
            if isinstance(node, ast.Call):
                moded = (_dotted(node.func) or '').rpartition('.')[2] in ('compile', 'parse')
                given = [arg for index, arg in enumerate(node.args) if not (moded and index == 2)]
                given += [keyword.value for keyword in node.keywords if not (moded and keyword.arg == 'mode')]
                if any(map(naming, given)):
                    return True
        for code, binds in codes:
            text = _code_text(code, current, own)
            try:
                parsed = ast.parse(text) if text is not None else None
            except (SyntaxError, ValueError):
                parsed = None
            if parsed is None:
                continue
            called = {node.func.id for node in ast.walk(parsed)
                      if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
            rebound.update(called if binds is None else called & binds)
            if text not in seen:
                seen.add(text)
                body.extend(parsed.body)
                todo.append(parsed)
    if len(body) == len(tree.body):
        return False
    body += [ast.parse(f'{name} = None').body[0] for name in sorted(rebound)]
    joined = ast.Module(body=body, type_ignores=[])
    return (bool(_context(joined, own)[0].written) or _importlib_touched(joined, own) or _path_changed(joined)
            or _machinery_used(joined, own) or _machinery_shadowed(joined) or _builtins_set(joined, own)
            or _gc_reached(joined, own))


#: The builtins running code they are given, and ``compile``, which makes a code object of it.
_CODE_RUNNERS = _RUNNERS | frozenset({'compile'})


def _code_text(node: ast.AST | None, tree: ast.Module, own: str) -> str | None:
    """The string ``node``, code a runner of ``tree``, the module ``own`` is the last part of the name of, is given,
    holds where it is a constant: what :func:`_spelt` spells of it, an f-string, ``%``, ``str.format`` or ``+`` too,
    once each name in it bound once, by an assignment, to such a string and stored by nothing
    :func:`_replaced_attributes` reads, each ``str()`` of one, and each call, given nothing, of a ``def`` bound once,
    undecorated and taking nothing, whose body only returns one, or of a name bound once to a ``lambda`` taking
    nothing that returns one, is put as that string; a bytes constant, or a name bound once to one, given alone, as
    the UTF-8 it decodes to, though ``exec``, ``eval`` and ``compile`` decode it by its encoding cookie (PEP 263), and
    one that does not decode as UTF-8 runs nothing; :data:`None` for anything else, as a parameter, a name bound twice,
    an item of a container, a class attribute, ``str.replace`` or any other call."""
    bound, stored = _name_bindings(tree), _replaced_attributes(tree, own)
    defs: dict[str, list[ast.FunctionDef]] = {}
    for item in ast.walk(tree):
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.setdefault(item.name, []).append(item)  # type: ignore[arg-type]

    def kept(name: str, names: frozenset[str]) -> bool:
        return name not in names and not stored & {'*', name}

    def string(value: ast.AST | None, names: frozenset[str]) -> str | bytes | None:
        found = None if value is None else put(copy.deepcopy(value), names)
        if isinstance(found, ast.Constant) and isinstance(found.value, bytes):
            return found.value
        return None if found is None else _spelt(found, own)

    def constant(item: ast.AST, names: frozenset[str]) -> str | bytes | None:
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load) and kept(item.id, names):
            values = bound.get(item.id, ())
            return string(values[0], names | {item.id}) if len(values) == 1 and values[0] is not None else None
        if not (isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and not item.keywords
                and kept(item.func.id, names)):
            return None
        called = item.func.id
        if called == 'str' and not bound.get(called) and len(item.args) == 1:
            found = string(item.args[0], names)
            return found if isinstance(found, str) else None
        made = bound.get(called, ())
        if not item.args and len(made) == 1 and isinstance(made[0], ast.Lambda):
            spec = made[0].args
            if spec.posonlyargs or spec.args or spec.kwonlyargs or spec.vararg or spec.kwarg:
                return None
            return string(made[0].body, names | {called})
        if item.args or made != (None,) or len(defs.get(called, ())) != 1:
            return None
        function = defs[called][0]
        spec, body = function.args, list(function.body)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            body = body[1:]
        if (function.decorator_list or spec.posonlyargs or spec.args or spec.kwonlyargs or spec.vararg or spec.kwarg
                or len(body) != 1 or not isinstance(body[0], ast.Return)):
            return None
        return string(body[0].value, names | {called})

    def put(item: ast.AST, names: frozenset[str]) -> ast.AST:
        class Put(ast.NodeTransformer):
            def visit_Name(self, node: ast.Name) -> ast.AST:
                found = constant(node, names)
                return node if found is None else ast.Constant(value=found)

            def visit_Call(self, node: ast.Call) -> ast.AST:
                found = constant(node, names)
                return self.generic_visit(node) if found is None else ast.Constant(value=found)
        return Put().visit(item)

    found = string(node, frozenset())
    if not isinstance(found, bytes):
        return found
    try:
        return found.decode('utf-8')
    except UnicodeDecodeError:
        return None


def _probe_names(tree: ast.Module, own: str, top: frozenset[str], settled: frozenset[str],
                 rebound: set[str]) -> dict[str, frozenset[str]]:
    """The names and dotted chains of attributes ``tree``, the module ``own`` is the last part of the name of, calls one
    of :data:`_PROBES` by where they hold it, each with the one it holds: a chain off a name bound, in any scope, only
    by imports, or once by an assignment of such a chain (:func:`_paths_of`), and neither patched nor set as an
    attribute of anything (``rebound``), that leads to the probe, as ``importlib.util.find_spec`` after
    ``import importlib.util``; and a name bound once in any scope, at the top level ``settled`` too where it is one of
    ``top``, by an import of the probe or an assignment of such a name or chain. A probe holds none where ``tree`` may
    set on anything (:func:`_replaced_attributes`), the module's namespace too, any part of the dotted name it holds, as
    ``importlib.util = ...`` sets ``util``, or a ``__class__``, as ``importlib.util.__class__ = Sub`` does, or any
    attribute of ``importlib``, of a module under it or of what one holds, as
    ``importlib.util.find_spec.__code__ = ...`` does (:func:`_importlib_touched`), or may set any entry of
    ``sys.modules``, of the probed module too, or replace ``__import__`` (:attr:`_Owners.written`), or change where an
    import searches (:func:`_path_changed`), or set a builtin the import machinery loads on :mod:`builtins`
    (:func:`_builtins_set`), or reach :mod:`gc` (:func:`_gc_reached`), wherever in the module, or by code a runner is
    given (:func:`_runs_unread`); nor does a name of one bound any other way, as by a ``def``, a loop, an import of
    something else or a ``del``, or patched or stored any way, so that a call of it reads as one of a module this scan
    cannot read."""
    replaced = _replaced_attributes(tree, own)
    bound = _name_bindings(tree)
    swapped: list[bool] = []

    def entries() -> bool:
        if not swapped:
            swapped.append(bool(_context(tree, own)[0].written) or _importlib_touched(tree, own)
                           or _path_changed(tree) or _machinery_used(tree, own) or _machinery_shadowed(tree)
                           or _builtins_set(tree, own) or _gc_reached(tree, own) or _runs_unread(tree, own))
        return swapped[0]

    def probe(paths: Iterable[str]) -> frozenset[str]:
        paths = list(paths)
        held = {_PROBE_PATHS.get(path) for path in paths}
        parts = {part for path in paths for part in path.split('.') if part}
        if None in held or replaced & {'*', '__class__', '__code__'} or parts & replaced or entries():
            return frozenset()
        return frozenset(held)  # type: ignore[arg-type]

    def paths_of(name: str) -> list[str] | None:
        return None if name in rebound else _paths_of(name, tree)

    found: dict[str, frozenset[str]] = {}
    for node in ast.walk(tree):
        key = _probe_key(node) if isinstance(node, ast.Attribute) else None
        head, _, rest = (key or '').partition('.')
        paths = paths_of(head) if rest else None
        held = probe(f'{path}.{rest}' for path in paths) if paths else frozenset()
        if held:
            found[key] = held  # type: ignore[index]
    while True:
        more: dict[str, frozenset[str]] = {}
        for name, values in bound.items():
            if name in found or len(values) != 1 or name in rebound or name in top and name not in settled:
                continue
            paths = _import_paths(tree).get(name)
            value = values[0].value if isinstance(values[0], ast.NamedExpr) else values[0]
            held = probe(paths) if paths else found.get(_probe_key(value) or '', frozenset()) if value else frozenset()
            if held:
                more[name] = held
        if not more:
            return found
        found.update(more)


#: The top-level modules of the import machinery, an attribute of any of which a probe may call, as
#: ``importlib._bootstrap``, which is ``_frozen_importlib``, holds ``_gcd_import``.
_MACHINERY = frozenset({'importlib', '_frozen_importlib', '_frozen_importlib_external', '_imp', 'zipimport'})


def _machinery_shadowed(tree: ast.Module) -> bool:
    """Whether ``tree`` binds a name an import binds to :mod:`sys`, ``os.sys`` among them, to a module of
    :data:`_MACHINERY` or to what one holds any other way too, in any scope, as a parameter, a loop's or a
    comprehension's target or a local does, as ``import sys as s`` and ``def h(s): ...`` do, since a chain off that
    name then reads as off nothing this scan can tell, and a store through it, as ``s.meta_path = []``, as setting
    nothing (#562), as JarryShaw/PyPCAPKit#4267 reads one."""
    bound = _name_bindings(tree)
    return any(len(paths) != len(bound.get(name, ())) and any(
        path.partition('.')[0] in _MACHINERY | {'sys'} or path.rpartition('.')[2] == 'sys' for path in paths)
        for name, paths in _import_paths(tree).items())


def _importlib_touched(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may set or delete an attribute of
    :mod:`importlib`, of a module under it, as ``importlib.util._find_spec = ...`` does, of another module of
    :data:`_MACHINERY`, as ``_frozen_importlib._gcd_import = ...``, which is ``importlib._bootstrap``'s, does, or of
    what one holds, as ``importlib.util.find_spec.__code__ = ...`` does: off a chain of a name bound only by imports,
    or once by an assignment of such a chain, as ``f = importlib.util.find_spec`` is, off what :func:`_reach` traces,
    or off a call of :data:`_IMPORTERS` or :data:`_RESOLVERS` by any name given one's name, or one this scan cannot
    spell, which may be any, or a name bound once to such a call, as ``__import__('_imp').find_frozen = None`` and
    ``x = import_module('_imp')`` are (#550), by a store, a ``del``, ``setattr``, ``delattr``, a patch of any kind or
    through its ``__dict__`` or ``vars()``; by a string target naming one, but the one ``patch.multiple`` is given, as
    ``patch.multiple('_imp', find_frozen=None)`` is; or so in a string a runner (:data:`_RUNNERS`) is given."""
    patch = frozenset({'patch'})
    patchers = _call_aliases(tree, patch)
    setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))
    fetchers = _call_aliases(tree, _IMPORTERS | _RESOLVERS)
    bound = _name_bindings(tree)

    def fetched(node: ast.AST | None, seen: frozenset[str] = frozenset()) -> str | None:
        while isinstance(node, ast.Attribute):  # the first part of what a call of an importer gives, by any name
            node = node.value
        if isinstance(node, ast.Name) and node.id not in seen:
            values = bound.get(node.id, ())
            return fetched(values[0], seen | {node.id}) if len(values) == 1 and values[0] is not None else None
        if not (isinstance(node, ast.Call) and node.args and _pins.referenced(node.func, _IMPORTERS | _RESOLVERS,
                                                                              fetchers)):
            return None
        spelt = _spelt(node.args[0], own)
        return '*' if spelt is None else spelt.replace(':', '.').partition('.')[0]

    def under(node: ast.AST | None) -> bool:
        if isinstance(node, ast.Attribute) and node.attr == '__dict__':
            node = node.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'vars' and node.args:
            node = node.args[0]
        dotted = _dotted(node) if node is not None else None
        paths = _paths_of(dotted.partition('.')[0], tree) if dotted else None
        if not paths and node is not None:  # what ``__import__('_imp')`` gives, and a name bound once to it (#550)
            paths = _reach(node, tree, own)
        return bool(paths) and any(path.partition('.')[0] in _MACHINERY | {'*'}
                                   for path in paths) or fetched(node) in _MACHINERY | {'*'}  # type: ignore[union-attr]

    def naming(node: ast.AST | None) -> bool:
        spelt = _spelt(node, own)
        return spelt is not None and spelt.replace(':', '.').partition('.')[0] in _MACHINERY

    for node in ast.walk(tree):
        if isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load) and under(
                node.value):
            return True
        if (isinstance(node, ast.Attribute) and node.attr in _MUTATORS | {'setdefault', '__setitem__', '__delitem__'}
                and _namespace_owner(node.value) is not None and under(node.value)):
            return True
        if not isinstance(node, ast.Call):
            continue
        given = {keyword.arg: keyword.value for keyword in node.keywords}
        method = _method(node, patch, patchers)
        called = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', None)
        if called in _RUNNERS and node.args and _spelt(node.args[0], own) is not None:
            try:
                if _importlib_touched(ast.parse(_spelt(node.args[0], own)), own):  # type: ignore[arg-type]
                    return True
            except (SyntaxError, ValueError):
                pass
        elif _pins.referenced(node.func, frozenset({'setattr', 'delattr'}), setters):
            if under(node.args[0] if node.args else given.get('obj')):
                return True
        elif method == '' and naming(node.args[0] if node.args else given.get('target')):
            return True
        elif method in ('object', 'multiple') and under(node.args[0] if node.args else given.get('target')):
            return True
        elif method == 'dict':
            target = node.args[0] if node.args else given.get('in_dict')
            if under(target) or naming(target):
                return True
    return False


def _replaced_attributes(tree: ast.Module, own: str) -> frozenset[str]:
    """The attributes ``tree``, the module ``own`` is the last part of the name of, may set on a module holding one
    of :data:`_PROBES`, ``*`` standing for any: each it stores or deletes as one, sets by ``setattr`` or ``delattr``,
    as the last part of a string target ``patch`` is given, as the attribute ``patch.object`` is given or a keyword
    ``patch.multiple`` is, as a key ``patch.dict``, or a store by item, sets on a namespace, ``__dict__``, ``vars()``,
    ``globals()`` or ``locals()``, and what a string a runner (:data:`_RUNNERS`) is given sets so; any where it
    gives one of those a name it cannot :func:`spell <_spelt>`, or calls a method of a namespace, on what may be
    such a module, a chain of attributes off no import of one or anything else. What a runner given any other code
    runs is not followed, as :func:`_namespace_written` does not."""
    patch = frozenset({'patch'})
    patchers = _call_aliases(tree, patch)
    if 'patch' in _name_bindings(tree) and not any(value is not None and _pins.referenced(value, patch, patchers)
                                                   for value in _name_bindings(tree)['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    setting = frozenset({'setattr', 'delattr'})
    setters = _call_aliases(tree, setting)
    found: set[str] = set()

    def named(node: ast.AST | None) -> str:
        spelt = _spelt(node, own)
        return '*' if spelt is None else spelt.replace(':', '.').rpartition('.')[2]

    def holding(node: ast.AST | None) -> bool:
        dotted = _dotted(node)
        head, _, rest = (dotted or '').partition('.')
        paths = _paths_of(head, tree) if dotted else None
        return paths is None or any(f'{path}.{rest}'.rstrip('.') in _PROBE_MODULES for path in paths)

    def owner(node: ast.AST) -> ast.AST | None:
        if isinstance(node, ast.Attribute) and node.attr == '__dict__':
            return node.value
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in ('vars', 'globals', 'locals')):
            return node.args[0] if node.func.id == 'vars' and node.args else ast.Name(id=own, ctx=ast.Load())
        return None

    def setting_on(target: ast.AST | None, name: str) -> None:
        if name != '*' or holding(target):
            found.add(name)

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            found.add(node.attr)
        elif isinstance(node, ast.Attribute) and owner(node.value) is not None and node.attr != '__getitem__':
            setting_on(owner(node.value), '*')
        elif isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load) and owner(node.value) is not None:
            setting_on(owner(node.value), named(node.slice))
        elif isinstance(node, ast.Call):
            given = {keyword.arg: keyword.value for keyword in node.keywords}
            method = _method(node, patch, patchers)
            spread = None in given or any(isinstance(arg, ast.Starred) for arg in node.args)
            called = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', None)
            if called in _RUNNERS and node.args and _spelt(node.args[0], own) is not None:
                try:
                    found.update(_replaced_attributes(ast.parse(_spelt(node.args[0], own)), own))  # type: ignore
                except (SyntaxError, ValueError):
                    pass
            elif _pins.referenced(node.func, setting, setters):
                target = node.args[0] if node.args else given.get('obj')
                setting_on(target, '*' if spread else named(node.args[1] if len(node.args) > 1 else given.get('name')))
            elif method == '':
                found.add('*' if spread else named(node.args[0] if node.args else given.get('target')))
            elif method in ('object', 'multiple'):
                target = node.args[0] if node.args else given.get('target')
                if method == 'object':
                    setting_on(target, '*' if spread else named(
                        node.args[1] if len(node.args) > 1 else given.get('attribute')))
                else:
                    found.update(keyword for keyword in given if keyword is not None)
                    if spread:
                        setting_on(target, '*')
            elif method == 'dict':
                target = node.args[0] if node.args else given.get('in_dict')
                values = node.args[1] if len(node.args) > 1 else given.get('values')
                spelt = _spelt(target, own)
                held = owner(target) if target is not None else None
                if held is not None or spelt is not None and spelt.replace(':', '.').rpartition('.')[2] in _NAMESPACES:
                    found.update(keyword for keyword in given if keyword not in ('in_dict', 'values', 'clear'))
                    if isinstance(values, ast.Dict):
                        for key in values.keys:
                            setting_on(held, named(key))
                    elif values is not None or spread:
                        setting_on(held, '*')
    return frozenset(found)


def _scope_nodes(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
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


def _bindings(statements: list[ast.stmt] | list[ast.expr]) -> dict[str, list[_Binding]]:
    """Every binding of each name the scope of ``statements`` binds, in the order Python runs them.

    A plain assignment, annotated or not, binds its value, and a ``for`` loop the iterable it runs a plain name
    over. Any other binding binds nothing this scan reads: an import, a ``def`` or ``class``, an unpacking, an
    augmented assignment, a ``:=``, a ``with``, ``except`` or ``case`` capture, or a ``del``; a ``from ... import
    *`` binds ``*``. So does a ``global`` or ``nonlocal`` naming it anywhere within, in a nested scope too, since
    the binding it lets in is written in a scope this one does not read.

    """
    targets: dict[int, tuple[ast.expr, bool]] = {}
    nodes = list(_scope_nodes(statements))
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    targets[id(target)] = (node.value, False)
        elif isinstance(node, (ast.For, ast.AsyncFor)) and isinstance(node.target, ast.Name):
            targets[id(node.target)] = (node.iter, True)

    found: dict[str, list[_Binding]] = {}

    def bind(name: str, node: ast.AST) -> None:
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


def _parameter_names(spec: ast.arguments) -> list[str]:
    """Every parameter ``spec`` declares, its ``*args`` and ``**kwargs`` among them."""
    return [parameter.arg for parameter in (*spec.posonlyargs, *spec.args, *spec.kwonlyargs, spec.vararg, spec.kwarg)
            if parameter is not None]


def _scope_strings(bindings: dict[str, list[_Binding]], outer: dict[str, tuple[str, ...]],
                   parameters: dict[str, tuple[str, ...]] | None = None,
                   unsettled: Iterable[str] = ()) -> dict[str, tuple[str, ...]]:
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


def _fresh(node: ast.AST | None, fresh: frozenset[str]) -> bool:
    """Whether ``node`` is a namespace of its own: a dict display or comprehension, a ``dict()`` call, or a name of
    ``fresh``."""
    return (isinstance(node, (ast.Dict, ast.DictComp))
            or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'dict'
            or isinstance(node, ast.Name) and node.id in fresh)


def _compilers(tree: ast.Module, bound: dict[str, tuple[ast.expr | None, ...]]) -> frozenset[str]:
    """How ``tree``, whose names ``bound`` binds as :func:`~tests._pins.name_bindings` reads them, calls the builtin
    ``compile`` and :func:`ast.parse`, whose mode names a runner and runs nothing: ``compile`` where no binding of
    it is written, ``ast.parse`` where each binding of ``ast`` is an ``import ast``, and each where no attribute
    of its name is stored on anything. One replaced from outside the module, or through a string, as
    ``mock.patch('builtins.compile')`` does, is not followed."""
    stored = {node.attr for node in ast.walk(tree)
              if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)}
    imports = [alias for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
               if (alias.asname or alias.name.partition('.')[0]) == 'ast']
    found: set[str] = set()
    if 'compile' not in bound and 'compile' not in stored:
        found.add('compile')
    if (imports and len(imports) == len(bound.get('ast', ())) and 'parse' not in stored
            and all(alias.name == 'ast' for alias in imports)):
        found.add('ast.parse')
    return frozenset(found)


def _namespace_written(tree: ast.Module) -> bool:
    """Whether ``tree`` may rebind a module-level name with no binding of it written: wherever it names one of
    :data:`_NAMESPACE_WRITERS`, :data:`_RUNNERS` or :data:`_NAMESPACES`, called or not, by name, as an attribute,
    as what a ``from`` import imports, or as a string a call is given or a subscript takes, as ``getattr``,
    ``operator.attrgetter`` and ``__builtins__[...]`` take one, but for the mode the builtin ``compile`` or
    ``ast.parse`` is given, as :func:`_compilers` finds them. A runner called with a namespace of its own as its
    globals, a :func:`fresh <_fresh>` one or a name every binding of which binds one, binds none of the module's
    names. What only a computation reaches is not followed: a string computed, or held in a name or a container,
    or a module the code a runner runs imports; what :mod:`gc` may find, where the module reaches it by an import, or a
    call given, or an item keyed by, a string spelling it, refuses every probe instead (:func:`_gc_reached`).

    It refuses more than it must, since a module is written or not as a whole: one reaching any object's
    ``__dict__``, its own or not, refuses each of its flags and each gate reading a name of it, as ``M = 'yaml'``
    and then ``find_spec(M)``, while an inline gate naming its module as a string, ``find_spec('yaml')``, is
    read still. Each tree is read once, as :func:`_name_bindings` reads one.

    """
    found = _WRITTEN.get(tree)
    if found is None:
        found = _WRITTEN[tree] = _writes_namespace(tree)
    return found


def _writes_namespace(tree: ast.Module, reads: bool = True) -> bool:
    """What :func:`_namespace_written` reads ``tree`` as, read afresh; with ``reads`` false, by its writers and
    runners alone, ``vars`` only given nothing and no ``__dict__``, as :func:`_rebound_builtins` reads it."""
    named = _NAMESPACE_WRITERS | _RUNNERS if reads else _NAMESPACE_WRITERS - {'vars'} | _RUNNERS
    reached = named | (_NAMESPACES if reads else _NAMESPACES - {'__dict__'})

    def naming(node: ast.AST) -> bool:
        return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in reached

    bound = _name_bindings(tree)
    compilers = _compilers(tree, bound)
    fresh = frozenset(name for name, values in bound.items()
                      if values and all(_fresh(value, frozenset()) for value in values))
    own: set[int] = set()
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
                or isinstance(node, ast.Subscript) and naming(node.slice)
                or not reads and isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == 'vars' and not node.args and not node.keywords):
            return True
        if isinstance(node, ast.Call):
            compiling = ast.unparse(node.func) in compilers
            given = [arg for index, arg in enumerate(node.args) if not (compiling and index == 2)]
            given += [keyword.value for keyword in node.keywords if not (compiling and keyword.arg == 'mode')]
            if any(naming(value) for value in given):
                return True
    return False


def _own_name(path: pathlib.Path) -> str:
    """The last part of the dotted name the module at ``path`` is imported as: its package's, for an
    ``__init__.py``."""
    return path.parent.name if path.stem == '__init__' else path.stem


def _names_module(text: object, own: str) -> bool:
    """Whether ``text`` is a dotted module name whose last part is ``own``, and no :data:`_RAISES` string."""
    return isinstance(text, str) and '\0' not in text and (text == own or text.endswith(f'.{own}'))


#: What :func:`_spelt` gives for a string Python cannot build, as one formatted with a conversion it rejects: it
#: raises, so it names no module, and holds a character no module name does.
_RAISES = '\0'


def _converted(value: str, conversion: str | None) -> str:
    """``value`` as the ``!`` ``conversion`` of a replacement field turns it."""
    if conversion in (None, 's'):
        return value
    if conversion in ('r', 'a'):
        return repr(value) if conversion == 'r' else ascii(value)
    raise ValueError(conversion)


def _placed(value: str | None, render: Callable[[str], str], width: int) -> str | None:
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


def _field(value: str | None, conversion: str | None, spec: str | None) -> str | None:
    """``value`` :func:`placed <_placed>` by a replacement field of ``conversion`` and format ``spec``."""
    if spec is None:
        return None
    width = re.match(r'(?:.?[<>=^])?[-+ ]?z?#?0?(\d*)', spec, re.DOTALL)
    return _placed(value, lambda text: format(_converted(text, conversion), spec),  # type: ignore[arg-type]
                   int(width.group(1) or 0) if width else 0)


def _formatted(template: str | None, args: list[str | None],
               keywords: dict[str, str | None]) -> str | None:
    """What ``template.format(*args, **keywords)`` gives, each field :func:`placed <_field>`. :data:`None` where a
    field nests a field in its spec or places an argument given as :data:`None`, or where its name is not empty,
    decimal digits or an identifier: ``0.x`` naming an attribute, ``a[0]`` an item, or ``-1``. Otherwise a string
    holding :data:`_RAISES` where ``str.format`` raises, but for a field naming no argument that is converted by
    ``!r`` or ``!a`` or given a precision of 0, and for a template mixing numbered and automatic fields, which may
    give a string without it."""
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
        elif field.isdecimal():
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


def _interpolated(template: str | None,
                  operand: str | list[str | None] | dict[str, str | None] | None) -> str | None:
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
    pieces: list[tuple[str, str | None, re.Match[str], str]] = []
    index: int = 0
    while '%' in template[index:]:
        start = template.index('%', index)
        at: int = start + 1
        key: str | None = None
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
        given: list[str | None] = [operand] if isinstance(operand, str) else list(operand)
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
            value: str | dict[str, str | None] | None = operand if key is None else operand[key]
            widths: list[object] = [operand] * stars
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


def _spread(values: list[ast.expr]) -> list[ast.expr] | None:
    """``values`` with each ``*`` of a list or tuple display spread out, or :data:`None` where one stars another."""
    spread: list[ast.expr] = []
    for value in values:
        if not isinstance(value, ast.Starred):
            spread.append(value)
        elif isinstance(value.value, (ast.List, ast.Tuple)):
            spread.extend(value.value.elts)
        else:
            return None
    return spread


def _entries(keywords: list[ast.keyword]) -> list[tuple[str, ast.expr]] | None:
    """``keywords`` with each ``**`` of a dict display of string keys spread out, or :data:`None` where one
    spreads another."""
    entries: list[tuple[str, ast.expr]] = []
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


def _spelt(node: ast.AST | None, own: str) -> str | None:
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
        parts: list[str | None] = []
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


def _dotted(node: ast.AST | None) -> str | None:
    """The dotted name a chain of attributes of a name spells, as ``tests.test_read``; :data:`None` for any other."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = _dotted(node.value)
        return None if owner is None else f'{owner}.{node.attr}'
    return None


def _maybe_module(node: ast.AST | None, own: str) -> bool:
    """Whether the string ``node`` holds may name the module itself: it :func:`spells <_spelt>` its name, or it is
    one this scan cannot spell, which may hold any."""
    spelt = _spelt(node, own)
    return _names_module(spelt, own) if spelt is not None else node is not None


#: The methods of ``sys.modules`` that look an entry up.
_LOOKUPS = frozenset({'get', '__getitem__', 'setdefault', 'pop'})


def _the_module(node: ast.AST | None, modules: frozenset[str], tables: frozenset[str],
                importers: dict[str, frozenset[str]], own: str) -> bool:
    """Whether ``node`` may be the module itself, ``own`` the last part of its name: a dotted name :func:`naming
    <_names_module>` it, as an import binds it; its entry in what :func:`_table` reads as ``sys.modules``,
    ``vars(sys)['modules']`` and a name of ``tables`` among them, subscripted or looked up by a method of
    :data:`_LOOKUPS`, called as an attribute, got by ``getattr`` or by a name ``tables`` holds as ``name()``, bound to
    one, or got by ``operator.getitem``, or what :data:`_IMPORTERS` return, called as an attribute or by a name of
    ``importers``, given a string that :func:`may name it <_maybe_module>`; or a name of ``modules``."""
    if isinstance(node, ast.Name):
        return node.id in modules
    if isinstance(node, ast.Attribute) and _names_module(_dotted(node), own):
        return True
    if isinstance(node, ast.Subscript):
        key: ast.AST | None = node.slice
        table: ast.AST = node.value
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _LOOKUPS:
        key, table = (node.args[0] if node.args else None), node.func.value
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Call) and isinstance(node.func.func, ast.Name)
          and node.func.func.id == 'getattr' and len(node.func.args) == 2
          and isinstance(node.func.args[1], ast.Constant) and node.func.args[1].value in _LOOKUPS):
        key, table = (node.args[0] if node.args else None), node.func.args[0]
    elif (isinstance(node, ast.Call) and _dotted(node.func) == 'operator.getitem' and len(node.args) == 2
          and not node.keywords):
        table, key = node.args  # as ``operator.getitem(sys.modules, ...)``
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and f'{node.func.id}()' in tables:
        return bool(node.args) and _maybe_module(node.args[0], own)  # as ``g(...)`` after ``g = sys.modules.get``
    elif isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS, importers):
        return bool(node.args) and _maybe_module(node.args[0], own)
    else:
        return False
    return _table(table, tables, own) and _maybe_module(key, own)


def _table(node: ast.AST | None, tables: frozenset[str], own: str) -> bool:
    """Whether ``node`` may be ``sys.modules``: an attribute ``modules``, a name of ``tables``, or the item
    :func:`_modules_key` reads as ``'modules'``, subscripted or looked up by a method of :data:`_LOOKUPS`, of what
    :func:`_spaced` reads as a namespace, or by a name ``tables`` holds as ``name.__dict__()``, bound to one, as
    ``vars(sys)['modules']``, ``sys.__dict__.get('modules')``, ``d['modules']`` after ``d = sys.__dict__`` and
    ``g('modules')`` after ``g = sys.__dict__.get`` are, as JarryShaw/PyPCAPKit@b70bd81, JarryShaw/PyPCAPKit@12669c8 and
    JarryShaw/PyPCAPKit@1c1503f read them."""
    if isinstance(node, ast.Subscript):
        space, key = node.value, node.slice
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _LOOKUPS:
        space, key = node.func.value, (node.args[0] if node.args else None)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and f'{node.func.id}.__dict__()' in tables:
        return bool(node.args) and _modules_key(node.args[0], tables, own)
    else:
        return (isinstance(node, ast.Attribute) and node.attr == 'modules'
                or isinstance(node, ast.Name) and node.id in tables)
    return _modules_key(key, tables, own) and _spaced(space, tables)


def _modules_key(key: ast.AST | None, tables: frozenset[str], own: str) -> bool:
    """Whether the key ``key`` is ``'modules'``: a string spelling it, or a name ``tables`` holds as ``name=modules``,
    bound to one."""
    return _spelt(key, own) == 'modules' or isinstance(key, ast.Name) and f'{key.id}=modules' in tables


def _spaced(node: ast.AST | None, tables: frozenset[str]) -> bool:
    """Whether ``node`` may be a namespace or a copy of one: what :func:`_namespace_owner` reads as one, a call of
    ``builtins.vars``, a name ``tables`` holds as ``name.__dict__``, bound to one, or a copy of any of them by
    ``dict()`` or ``copy()``, as ``dict(vars(sys))`` and ``vars(sys).copy()`` are. It is not :func:`_namespace_owner`,
    since a copy of the module's own namespace written, as ``dict(vars(t))['N'] = ...``, is not the module written."""
    if isinstance(node, ast.Call) and not node.keywords:
        called = _dotted(node.func)
        if called == 'builtins.vars' and len(node.args) == 1:
            return True
        if called in ('dict', 'builtins.dict') and len(node.args) == 1:
            return _spaced(node.args[0], tables)  # as ``dict(vars(sys))``
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'copy' and not node.args:
            return _spaced(node.func.value, tables)  # as ``vars(sys).copy()``
    return (node is not None and _namespace_owner(node) is not None
            or isinstance(node, ast.Name) and f'{node.id}.__dict__' in tables)


#: What a helper whose result owns a ``patch.object`` may not read, by name, attribute or string, since each may
#: reach the module itself.
_REACHING = frozenset({'__name__', '__spec__', '__package__', '__loader__', '__builtins__', '__import__', 'inspect',
                       'globals', 'vars', 'locals', 'eval', 'exec', 'modules', '_getframe', 'f_globals', 'f_locals',
                       'f_back', '__dict__', '__globals__', '__getattribute__', 'attrgetter', 'methodcaller',
                       '__module__', 'resolve_name', 'locate', '_importer', '_dot_lookup', 'load_module'})


class _Owners(NamedTuple):
    """What :func:`_foreign` and :func:`_clean` read of a module to tell a ``patch.object`` owner from it."""

    #: The names bound to the module itself, as :func:`_patched` finds them.
    modules: frozenset[str]
    #: The names bound to ``sys.modules``, as :func:`_table` reads it, with ``name.__dict__`` for one bound to a
    #: namespace, ``name()`` for one bound to a method of :data:`_LOOKUPS` of it, ``name.__dict__()`` for one bound to
    #: such a method of a namespace, and ``name=modules`` for one bound to the string, a parameter's default a binding
    #: too.
    tables: frozenset[str]
    #: The names bound to one of :data:`_IMPORTERS`, as :func:`~tests._pins.call_aliases` finds them.
    importers: dict[str, frozenset[str]]
    #: Every name bound anywhere in the module.
    bound: frozenset[str]
    #: Each name only imports bind, or imports and constants, and the dotted name each import binds it to: ``a``
    #: for ``import a.b``, ``a.b`` for ``import a.b as c`` and ``from a import b``, and ``.a.b`` for ``from .a
    #: import b``, its dots kept.
    paths: dict[str, tuple[str, ...]]
    #: Each ``def`` and ``class`` of the module bound once.
    defined: frozenset[str]
    #: Each module-level ``def``, or ``lambda`` a name is bound to, bound once: what a call of it runs.
    helpers: dict[str, ast.AST]
    #: What each other name bound once holds.
    values: dict[str, ast.expr]
    #: The attributes the module may set, on any object, to what may be the module itself, ``*`` standing for any,
    #: as :func:`_loose` reads them.
    loose: frozenset[str]
    #: The entries of ``sys.modules``, or of a name of :attr:`tables`, the module may set, ``*`` standing for any,
    #: as :func:`_written` reads them.
    written: frozenset[str]
    #: The objects the module may change, as :func:`_mutated` names them.
    mutated: frozenset[str]
    #: The names bound only to a new dict, as :func:`_new_dicts` reads them.
    dicts: frozenset[str] = frozenset()


#: The builtin that sets an attribute of what it is given.
_SETTERS = frozenset({'setattr'})

#: The methods of ``sys.modules`` that set no entry.
_READERS = frozenset({'get', '__getitem__', '__contains__', 'pop'})


def _mapping_keys(values: ast.expr | None, keywords: Iterable[ast.keyword]) -> set[str]:
    """The keys a mapping ``values`` and ``keywords`` set, as ``dict.update`` takes them: each keyword, and each
    string key of a dict display; ``*`` for any other ``values``, and for a ``**``."""
    keys = {keyword.arg or '*' for keyword in keywords}
    if isinstance(values, ast.Dict):
        keys.update(key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else '*'
                    for key in values.keys)
    elif values is not None:
        keys.add('*')
    return keys


def _dict_keys(call: ast.Call) -> frozenset[str]:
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


def _method(node: ast.Call, patch: frozenset[str], patchers: dict[str, frozenset[str]]) -> str | None:
    """The attribute of :mod:`unittest.mock`'s ``patch`` ``node`` calls, ``''`` for ``patch`` itself; :data:`None`
    where it calls neither."""
    func = node.func
    if isinstance(func, ast.Attribute) and _pins.referenced(func.value, patch, patchers):
        return func.attr
    return '' if _pins.referenced(func, patch, patchers) else None


def _argument(node: ast.Call, index: int, name: str) -> ast.expr | None:
    """What ``node`` passes at position ``index``, or as ``name=``."""
    return node.args[index] if len(node.args) > index else next(
        (keyword.value for keyword in node.keywords if keyword.arg == name), None)


#: The attribute of each module a ``getattr`` of it by a name this scan cannot spell is read as, where a store or an
#: entry of ``sys.modules`` is asked for: the one of its attributes that makes one. A patch or an import got so is
#: read where the ``getattr`` is, as :func:`_patched` reads any name it cannot spell.
_WORST = {'builtins': 'setattr', 'sys': 'modules'}


def _member(node: ast.AST | None, paths: dict[str, tuple[str, ...]], own: str) -> frozenset[str]:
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


def _unpacked(node: ast.Call) -> bool:
    """Whether the call ``node`` is given its object or the name it gets through a ``*``, or, short of both, a
    ``**``, as ``getattr(*a)`` is, so that neither is read."""
    return any(isinstance(arg, ast.Starred) for arg in node.args[:2]) or len(node.args) < 2 and any(
        keyword.arg is None for keyword in node.keywords)


def _system(node: ast.AST | None, paths: dict[str, tuple[str, ...]]) -> bool:
    """Whether ``node`` is a name only an import of :mod:`sys` binds."""
    return isinstance(node, ast.Name) and set(paths.get(node.id, ())) == {'sys'}


def _sys_like(node: ast.AST | None, paths: dict[str, tuple[str, ...]], names: frozenset[str],
              defs: dict[str, list[ast.AST]] | None = None, seen: frozenset[str] = frozenset()) -> bool:
    """Whether ``node`` may be :mod:`sys`, as :func:`_written` reads a module of this repository: a name :func:`_system`
    reads or one of ``names`` (:func:`_sys_names`), an attribute ``sys`` of anything, an item a key spelling ``sys``
    takes, as off ``sys.modules`` or ``vars(os)``, a call that may fetch it (:func:`_fetches_sys`), an item or ``get``
    of a namespace or a copy of one, by a name :func:`_sys_names` binds to one too, a key it cannot spell takes, as
    ``getattr`` of one may be (#550), an element, item or value of a display or a comprehension that may be, as
    ``[sys][0]`` and ``{'s': sys}['s']`` are, either way of a conditional expression, an operand of ``and`` or ``or``, a
    ``:=``, what a ``lambda`` called in place gives, what a call by a name gives that ``names`` holds with ``()`` after
    it, and, by a name a ``class`` of ``defs`` binds, an attribute of the class or of what a call of it makes, and what
    a call of a method of it gives, as ``g()``, ``K.s`` and ``K().get()`` are after ``def g(): return sys``,
    ``class K: s = sys`` and a ``def get(self): return sys`` in it. What a call given it, or any other expression
    holding it, gives is not read."""
    defs = {} if defs is None else defs

    def like(value: ast.AST | None, also: frozenset[str] = frozenset()) -> bool:
        return _sys_like(value, paths, names, defs, seen | also)

    def member(owner: ast.AST, attr: str, called: bool) -> bool:
        key = f'{getattr(owner, "id", "")}.{attr}'
        return isinstance(owner, ast.Name) and key not in seen and any(
            isinstance(value, ast.expr) and not called and like(value, frozenset({key}))
            or isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)) and called
            and any(like(given, frozenset({key})) for given in _gives(value))
            for each in defs.get(owner.id, []) if isinstance(each, ast.ClassDef)
            for value in _top_bindings(each).get(attr, []))

    if node is None:
        return False
    if (_system(node, paths) or isinstance(node, ast.Attribute) and node.attr == 'sys'
            or isinstance(node, ast.Subscript) and _spelt(node.slice, '') == 'sys' or _fetches_sys(node)):
        return True
    space, key = (node.value, node.slice) if isinstance(node, ast.Subscript) else (
        node.func.value, node.args[0]) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and (
        node.func.attr in ('get', '__getitem__')) and node.args else (None, None)
    if key is not None and _spelt(key, '') is None and (  # as getattr by a name it cannot spell (#550)
            _space(space) is not None or isinstance(space, ast.Name) and f'{space.id}[]' in names):
        return True
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return any(like(element) for element in node.elts)
    if isinstance(node, ast.Dict):
        return any(like(value) for value in node.values)
    if isinstance(node, (ast.Subscript, ast.Starred, ast.NamedExpr)):
        return like(node.value)
    if isinstance(node, ast.IfExp):
        return like(node.body) or like(node.orelse)
    if isinstance(node, ast.BoolOp):
        return any(like(value) for value in node.values)
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
        return like(node.elt)
    if isinstance(node, ast.DictComp):
        return like(node.value)
    if isinstance(node, ast.Attribute):
        return member(node.value.func if isinstance(node.value, ast.Call) else node.value, node.attr, False)
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Lambda):
            return like(func.body)
        if isinstance(func, ast.Name):
            return f'{func.id}()' in names
        if isinstance(func, ast.Attribute):
            return member(func.value.func if isinstance(func.value, ast.Call) else func.value, func.attr, True)
    return False


def _fetches_sys(node: ast.AST) -> bool:
    """Whether ``node`` is a call of one of :data:`_IMPORTERS`, :data:`_RESOLVERS` or :data:`_FETCHERS`, by its own
    name, bare or as an attribute, that may give :mod:`sys`: one given a name it cannot spell, or one of ``sys``, as
    ``getattr(os, 'sys')``, ``import_module('sys')`` and ``locate('os.sys')`` are, or a getter of
    :data:`_UNREAD_GETTERS` beside ``getattr_static``, as ``inspect.getmembers``, given anything."""
    if not isinstance(node, ast.Call):
        return False
    called = (_rooted(node.func) or '').rpartition('.')[2]
    if called not in _IMPORTERS | _RESOLVERS | _FETCHERS:
        return False
    if called in _UNREAD_GETTERS - {'getattr_static'} or any(
            isinstance(arg, ast.Starred) for arg in node.args) or any(keyword.arg is None for keyword in node.keywords):
        return True
    at = 1 if called in ('getattr', 'getattr_static', '__getattribute__') else 0
    given = node.args[at] if len(node.args) > at else next(
        (keyword.value for keyword in node.keywords if keyword.arg in ('name', 'path', 'attr')), None)
    spelt = _spelt(given, '') if given is not None else None
    return spelt is None or 'sys' in spelt.replace(':', '.').split('.')


def _sys_names(tree: ast.Module, paths: dict[str, tuple[str, ...]],
               ) -> tuple[frozenset[str], dict[str, list[ast.AST]]]:
    """The names ``tree`` binds, in any scope, to what :func:`may be sys <_sys_like>`, as ``s = sys`` binds ``s``,
    and, with ``()`` after them, those of a ``def`` what it returns or yields may be, as ``def g(): return sys``
    binds ``g``, or of a name bound to a ``lambda`` whose body may be, as ``g = lambda: sys`` binds it, through one
    another too, and each a loop or a comprehension over ``values()`` or ``items()`` of a namespace or a copy of one
    binds, by a name bound once to one too, as ``for v in vars(os).values()`` binds ``v``, since the namespace of a
    module may hold :mod:`sys`, and, with ``[]`` after them, those bound once to one (#550); and each ``def`` and
    ``class`` it binds, by name."""
    bound = _name_bindings(tree)
    defs: dict[str, list[ast.AST]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs.setdefault(node.name, []).append(node)
    spaces = {name for name, values in bound.items() if len(values) == 1 and values[0] is not None
              and _space(values[0]) is not None}
    found = frozenset(  # what a loop over a namespace's values binds, as ``for v in vars(os).values()`` (#550)
        target.id for node in ast.walk(tree) if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension))
        and isinstance(node.iter, ast.Call) and isinstance(node.iter.func, ast.Attribute)
        and node.iter.func.attr in ('values', 'items') and (
            _space(node.iter.func.value) is not None
            or isinstance(node.iter.func.value, ast.Name) and node.iter.func.value.id in spaces)
        for target in ast.walk(node.target) if isinstance(target, ast.Name)) | {f'{name}[]' for name in spaces}
    while True:
        more = frozenset(name for name, values in bound.items() if name not in found and any(
            _sys_like(value, paths, found, defs) for value in values if value is not None)) | frozenset(
            f'{name}()' for name, nodes in defs.items() if f'{name}()' not in found and any(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and any(_sys_like(value, paths, found, defs) for value in _gives(node)) for node in nodes)) | frozenset(
            f'{name}()' for name, values in bound.items() if f'{name}()' not in found and any(
                isinstance(value, ast.Lambda) and _sys_like(value.body, paths, found, defs) for value in values))
        if not more:
            return found, defs
        found |= more


def _written(tree: ast.Module, tables: frozenset[str], patchers: dict[str, frozenset[str]],
             own: str, paths: dict[str, tuple[str, ...]], strict: bool = False,
             foreign: frozenset[str] = frozenset()) -> frozenset[str]:
    """The entries ``tree`` may set in ``sys.modules``, reached as an attribute ``modules``, through ``getattr``
    (:func:`_member`) or a name of ``tables``, or as the target ``patch.dict`` is given: a string naming an attribute
    ``modules``, spelt in place or bound once to a name, or anything it cannot spell but what is plainly a mapping
    (:func:`_mapping`), a name bound only to a new dict too (:func:`_new_dicts`), ``*`` standing for any: the key,
    as :func:`_spelt` spells it, of an item set or of
    ``setdefault``, the keys of ``update`` (:func:`_mapping_keys`), and those ``patch.dict`` sets
    (:func:`_dict_keys`); and every entry where a patch may replace an attribute of :data:`_FINDERS` itself
    (:func:`_replaces_finder`), or a store or ``del`` reaches one but ``modules``, as ``builtins.__import__ = f``
    does. Any other reach sets any but one that sets none: a subscript read or ``del``, a method of
    :data:`_READERS`, a comparison, or the attribute ``modules`` a name of ``tables`` is bound to. Where
    ``strict``, an attribute ``modules`` or a ``getattr`` reaches it only off what :func:`may be sys <_sys_like>`,
    or a ``getattr`` given its object through ``*`` or ``**`` (:func:`_unpacked`), as a module of this repository is
    read. A name or chain of attributes of ``foreign``, which may be ``sys.modules`` another module of this
    repository binds (:func:`_foreign_tables`), reaches it only by an item set on it, ``setdefault``, ``update`` or
    ``patch.dict``, as ``o.d['m'] = ...`` does where ``tests.o`` binds ``d = sys.modules``."""
    patch = frozenset({'patch'})
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    bound = _name_bindings(tree)
    held_by, defs = _sys_names(tree, paths) if strict else (frozenset(), {})
    stored = _stored(tree, patch, patchers, own)
    dicts = _new_dicts(tree, stored)
    keys: set[str] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and _replaces_finder(node, patch, patchers, own, bound, paths, tables, stored)
                or isinstance(node, ast.Attribute) and node.attr in _FINDERS - {'modules'}
                and not isinstance(node.ctx, ast.Load)):
            keys.add('*')
        if isinstance(node, ast.Call) and _method(node, patch, patchers) == 'dict':
            target = _argument(node, 0, 'in_dict')
            if isinstance(target, ast.Name) and len(bound.get(target.id, ())) == 1:
                target = bound[target.id][0] if isinstance(bound[target.id][0], ast.Constant) else target
            named = _spelt(target, own)
            if (named is not None and named.rpartition('.')[2] == 'modules'
                    or named is None and not _mapping(target, paths, tables, stored, dicts)):
                keys.update(_dict_keys(node))
        held = (isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load)
                and _dotted(node) in foreign)
        space = _namespace_owner(node.value) if isinstance(node, ast.Subscript) and isinstance(
            node.ctx, ast.Load) and _spelt(node.slice, own) == 'modules' else None
        if not (isinstance(node, ast.Attribute) and node.attr == 'modules'
                and (not strict or _sys_like(node.value, paths, held_by, defs))
                or isinstance(node, ast.Name) and node.id in tables and isinstance(node.ctx, ast.Load)
                or 'modules' in _member(node, paths, own) and (
                    not strict or _unpacked(node) or _sys_like(node.args[0], paths, held_by, defs))  # type: ignore
                or held or space is not None and (not strict or _sys_like(space, paths, held_by, defs))):
            continue
        parent = parents.get(id(node))
        call = parents.get(id(parent))
        if held and not (isinstance(parent, ast.Subscript) and isinstance(parent.ctx, ast.Store) or isinstance(
                parent, ast.Attribute) and parent.attr in ('setdefault', 'update') and isinstance(call, ast.Call)
                and call.func is parent or isinstance(parent, ast.Call) and _method(parent, patch, patchers) == 'dict'
                and _argument(parent, 0, 'in_dict') is node):
            continue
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


def _namespace_owner(node: ast.AST) -> ast.AST | None:
    """What ``node`` is the namespace of, as ``vars(sys)`` and ``sys.__dict__`` are of ``sys``; :data:`None` for
    anything else."""
    if isinstance(node, ast.Attribute) and node.attr == '__dict__':
        return node.value
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'vars'
            and len(node.args) == 1 and not node.keywords):
        return node.args[0]
    return None


def _space(node: ast.AST | None) -> ast.AST | None:
    """What ``node`` is the namespace of, or a ``copy()`` of one is, as :func:`_namespace_owner` reads one, as
    ``os.__dict__.copy()`` is of ``os``; :data:`None` for anything else."""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'copy'
            and not node.args and not node.keywords):
        node = node.func.value
    return None if node is None else _namespace_owner(node)


def _builtins_space(node: ast.AST) -> bool:
    """Whether ``node`` is ``__builtins__``, the namespace of :mod:`builtins` in any module pytest imports, as an
    attribute of anything, or an item a key spelling it takes, by ``get`` too, as ``os.__builtins__`` and
    ``f.__globals__['__builtins__']`` are (#550)."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('get', '__getitem__'):
        return bool(node.args) and _spelt(node.args[0], '\0') == '__builtins__'
    return (isinstance(node, ast.Attribute) and node.attr == '__builtins__'
            or isinstance(node, ast.Subscript) and _spelt(node.slice, '\0') == '__builtins__')


def _stored(tree: ast.Module, patch: frozenset[str], patchers: dict[str, frozenset[str]],
            own: str) -> frozenset[str]:
    """The attributes ``tree`` sets or deletes on any object, by the names it spells: by a store or ``del``, by
    ``setattr``, as ``patch.object`` and ``patch.multiple`` name them, and as the last part of a ``patch`` target;
    none for a name it cannot spell."""
    setters = _call_aliases(tree, _SETTERS)
    stored: set[str | None] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            stored.add(node.attr)
        if not isinstance(node, ast.Call):
            continue
        method = _method(node, patch, patchers)
        if _pins.referenced(node.func, _SETTERS, setters):
            stored.add(_spelt(_argument(node, 1, ''), own))
        elif method == 'object':
            stored.add(_spelt(_argument(node, 1, 'attribute'), own))
        elif method == 'multiple':
            stored.update(keyword.arg for keyword in node.keywords)
        elif method == '':
            stored.add((_spelt(_argument(node, 0, 'target'), own) or '').rpartition('.')[2])
    return frozenset(name for name in stored if name)


def _replaces_finder(node: ast.Call, patch: frozenset[str], patchers: dict[str, frozenset[str]], own: str,
                     bound: dict[str, tuple[ast.expr | None, ...]], paths: dict[str, tuple[str, ...]],
                     tables: frozenset[str], stored: frozenset[str]) -> bool:
    """Whether the call ``node`` is a patch that may replace an attribute of :data:`_FINDERS`, as ``modules`` of
    ``sys`` or ``__import__`` of ``builtins``, off whatever owner, so that an import or a string target may find
    anything: ``patch`` given a target whose last part is one, or that it cannot spell; ``patch.object`` given one as
    the attribute, and ``patch.multiple`` given one by keyword, or either given what it cannot spell, through ``**``
    too, off what may hold one (:func:`_finder_holder`); and ``patch.dict`` given what may be a namespace
    (:func:`_namespace`) and one, or keys it cannot spell, to set."""
    method = _method(node, patch, patchers)
    if method == '':
        named = _spelt(_argument(node, 0, 'target'), own)
        return named is None or named.rpartition('.')[2] in _FINDERS
    holder = _finder_holder(_argument(node, 0, 'target'), own, paths)
    if method == 'object':
        named = _spelt(_argument(node, 1, 'attribute'), own)
        return named in _FINDERS or named is None and holder
    if method == 'multiple':
        return any(keyword.arg in _FINDERS or keyword.arg is None and holder for keyword in node.keywords)
    if method == 'dict':
        return (_namespace(_argument(node, 0, 'in_dict'), own, bound, paths, tables, stored)
                and bool(_dict_keys(node) & {*_FINDERS, '*'}))
    return False


#: The modules holding an attribute of :data:`_FINDERS`.
_FINDER_HOLDERS = frozenset({'sys', 'builtins', 'importlib', 'pkgutil'})


def _finder_holder(node: ast.AST | None, own: str, paths: dict[str, tuple[str, ...]]) -> bool:
    """Whether ``node``, the owner ``patch.object`` or ``patch.multiple`` is given, may be a module of
    :data:`_FINDER_HOLDERS`: a string :func:`spelt <_spelt>` whose last part names one, a chain of attributes off a
    name only imports bind whose dotted name ends in one, as ``importlib.sys`` does, and anything else but a string
    or such a chain naming what is not one."""
    named = _spelt(node, own)
    if named is not None:
        return named.rpartition('.')[2] in _FINDER_HOLDERS
    head, _, rest = (_dotted(node) or '').partition('.')
    return head not in paths or any('.'.join(part for part in (path, rest) if part).rpartition('.')[2]
                                    in _FINDER_HOLDERS for path in paths[head])


def _namespace(node: ast.AST | None, own: str, bound: dict[str, tuple[ast.expr | None, ...]],
               paths: dict[str, tuple[str, ...]], tables: frozenset[str], stored: frozenset[str],
               seen: frozenset[str] = frozenset()) -> bool:
    """Whether ``node``, given ``patch.dict`` as its target, may be the namespace of an object: an attribute
    ``__dict__``, a call of ``vars``, a string :func:`spelt <_spelt>` whose last part is ``__dict__``, as
    ``'sys.__dict__'`` is, anything else it cannot spell but a name, a constant or what is plainly a mapping
    (:func:`_mapping`), as an attribute of a module of this repository bound to a string there is, and a name every
    binding of which binds a value, as a ``from`` import does, one of which may be one, in turn. A name bound any
    other way, as a parameter is, :func:`_written` reads as perhaps ``sys.modules`` itself, and :func:`_patched` as
    perhaps the namespace of the module."""
    if isinstance(node, ast.Name):
        values = bound.get(node.id, ())
        if values and all(value is not None for value in values):
            return node.id not in seen and any(_namespace(value, own, bound, paths, tables, stored, seen | {node.id})
                                               for value in values)
        return False
    if isinstance(node, ast.Attribute) and node.attr == '__dict__':
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'vars':
        return True
    named = _spelt(node, own)
    if named is not None:
        return named.rpartition('.')[2] == '__dict__'
    return node is not None and not isinstance(node, ast.Constant) and not _mapping(node, paths, tables, stored)


def _outside(name: str, paths: dict[str, tuple[str, ...]]) -> bool:
    """Whether only imports bind ``name``, as ``paths`` holds them, each absolute and of what is no module of this
    repository (:func:`_repository`), as ``from os import environ`` is."""
    return name in paths and all(not path.startswith('.') and _repository(tuple(path.split('.'))) is None
                                 for path in paths[name])


def _new_dicts(tree: ast.Module, stored: frozenset[str]) -> frozenset[str]:
    """The names every binding of which, in any scope of ``tree``, binds a new dict: a dict display or
    comprehension, or a call of the builtin ``dict``, which ``tree`` binds no other way; none where ``tree`` imports
    ``*`` or may rebind a name with no binding of it written (:func:`_namespace_written`), nor one of ``stored``,
    the attributes it sets (:func:`_stored`), which a patch or a store of the module may rebind."""
    bound = _name_bindings(tree)
    if '*' in bound or _namespace_written(tree):
        return frozenset()
    return frozenset(name for name, values in bound.items() if values and name not in stored and all(
        isinstance(value, (ast.Dict, ast.DictComp)) or isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
        and value.func.id == 'dict' and 'dict' not in bound for value in values))


def _mapping(node: ast.AST | None, paths: dict[str, tuple[str, ...]], tables: frozenset[str],
             stored: frozenset[str], dicts: frozenset[str] = frozenset()) -> bool:
    """Whether ``node``, given ``patch.dict`` as its target, is plainly a mapping rather than a string that may name
    ``sys.modules``: a dict display or comprehension, a call of ``globals``, ``vars``, ``locals`` or ``dict``, a
    name of ``tables`` or of ``dicts`` (:func:`_new_dicts`), a chain of attributes off a name only imports of what is
    no module of this repository
    bind (:func:`_outside`), as ``os.environ`` is, or off a name only absolute imports bind, ending in a name a
    module of this repository binds to a dict display or a call of ``dict`` only (:func:`_held`), no attribute of
    the chain one the module sets by a name of ``stored`` (:func:`_stored`)."""
    if isinstance(node, (ast.Dict, ast.DictComp)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in ('globals', 'vars', 'locals', 'dict')
    if isinstance(node, ast.Name) and node.id in tables | dicts:
        return True
    head, _, rest = (_dotted(node) or '').partition('.')
    if not rest or head not in paths:
        return False
    if _outside(head, paths):
        return True
    held = [None if path.startswith('.') or stored & set(rest.split('.'))
            else _held((*path.split('.'), *rest.split('.'))) for path in paths[head]]
    return all(values is not None and all(
        isinstance(value, (ast.Dict, ast.DictComp)) or isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name) and value.func.id == 'dict' for value in values) for values in held)


def _held(parts: tuple[str, ...]) -> tuple[ast.expr, ...] | None:
    """What the dotted ``parts``, an import's path and a chain of attributes off it, hold where they reach a name a
    module of this repository binds (:func:`_repository`): each value a binding of it there holds, one bound to a
    name of that module followed to what that holds, in turn. :data:`None` where they reach more than one attribute
    off a module or none, a binding holds no value, as an import, a ``def`` or a ``for`` does, the names lead only
    round to each other, or the module imports ``*`` or may rebind a name with no binding of it written
    (:func:`_namespace_written`)."""
    found = _repository(parts)
    if found is None or found[0] is None or len(found[1]) != 1:
        return None
    parsed = _parse(found[0])
    if parsed is None or _namespace_written(parsed[1]):
        return None
    bound = _name_bindings(parsed[1])
    if '*' in bound:
        return None
    todo: list[str] = [found[1][0]]
    seen: set[str] = {found[1][0]}
    held: list[ast.expr] = []
    while todo:
        name = todo.pop()
        values = bound.get(name, ())
        if not values or None in values:
            return None
        for value in values:
            if not isinstance(value, ast.Name):
                held.append(value)  # type: ignore[arg-type]
            elif value.id not in seen:
                seen.add(value.id)
                todo.append(value.id)
    return tuple(held) or None


def _affected(name: str, written: frozenset[str]) -> bool:
    """Whether an import of the dotted ``name`` may find an entry of ``written``: one under its first part."""
    return '*' in written or name.partition('.')[0] in {key.partition('.')[0] for key in written}


#: What reaches an attribute by a name it is given, as ``getattr`` does, by name or as an attribute.
_GETTERS = frozenset({'__getattribute__', 'attrgetter', 'methodcaller'})
#: What gets an attribute by a name it is given that :func:`_getattrs` does not rewrite as ``getattr``:
#: ``__getattribute__``, ``inspect.getattr_static``, ``inspect.getmembers`` and ``inspect.getmembers_static``, and
#: ``__builtins__`` off a module, whose ``getattr`` it is.
_UNREAD_GETTERS = frozenset({'__getattribute__', 'getattr_static', 'getmembers', 'getmembers_static', '__builtins__'})

#: The attributes setting which changes how any attribute of what holds them is looked up.
_LOOKUP = frozenset({'__getattr__', '__getattribute__', '__class__', '__bases__', '__mro__', '__dict__', '__get__',
                     '__set__', '__delete__'})

#: The values that are a new object, never one that is the module.
_NEW = (ast.Constant, ast.JoinedStr, ast.Dict, ast.List, ast.Set, ast.Tuple, ast.DictComp, ast.ListComp,
        ast.SetComp, ast.GeneratorExp, ast.Lambda)


def _plain(value: ast.AST | None, own: str, paths: dict[str, tuple[str, ...]],
           values: dict[str, ast.expr], written: frozenset[str]) -> bool:
    """Whether ``value`` is plainly not the module itself: one of :data:`_NEW`, or a chain of attributes off a name
    only imports bind, absolute and of no module of this repository (:func:`_repository`), none of whose parts names
    the module nor an entry of ``written``, through a name ``values`` binds to such a value too."""
    seen: set[str] = set()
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


def _settable(name: str) -> str:
    """``name`` as an attribute set: ``*`` where it is one of :data:`_LOOKUP`, which changes how any is found."""
    return '*' if name in _LOOKUP else name


def _given_names(node: ast.AST | None, parents: dict[int, ast.AST], tree: ast.Module,
                 helpers: dict[str, ast.AST], own: str) -> frozenset[str]:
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
    found: set[str] = set()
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


def _loose(tree: ast.Module, own: str, paths: dict[str, tuple[str, ...]], values: dict[str, ast.expr],
           helpers: dict[str, ast.AST], patchers: dict[str, frozenset[str]],
           written: frozenset[str]) -> frozenset[str]:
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
    loose: set[str] = set()

    def store(name: ast.AST | None, value: ast.AST | None) -> None:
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


def _rooted(node: ast.AST | None) -> str | None:
    """The object a chain of attributes and items ``node`` reaches through its first item, by the dotted name of
    the name it starts at and the attributes before that item; :data:`None` where it starts at no name."""
    links: list[ast.AST] = []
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


def _touches(dotted: str, chains: Iterable[str]) -> bool:
    """Whether the dotted ``dotted`` reaches into, or holds, one of ``chains``: one is the other's first parts."""
    parts = dotted.split('.')
    return any(parts[:len(other)] == other or other[:len(parts)] == parts for other in (c.split('.') for c in chains))


#: The calls giving a new value no item of which may be set, and the attributes and methods of a path giving one.
_INERT_CALLS = frozenset({'pathlib.Path', 'pathlib.PurePath', 'pathlib.PurePosixPath', 'pathlib.PosixPath', 'str',
                          'int', 'float', 'bool', 'bytes', 'os.fspath', 'os.path.join', 'os.path.dirname',
                          'os.path.abspath', 'os.path.basename'})
_INERT_PATH = frozenset({'resolve', 'absolute', 'parent', 'parents', 'name', 'stem', 'suffix', 'with_suffix',
                         'with_name', 'joinpath', 'expanduser'})


def _mutated(tree: ast.Module, paths: dict[str, tuple[str, ...]],
             helpers: dict[str, ast.AST]) -> frozenset[str]:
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
    found: set[str] = set()
    escaped: set[str] = set()
    aliases: dict[str, set[str]] = {}
    bindings = _name_bindings(tree)

    def inert(value: ast.AST | None, seen: frozenset[str]) -> bool:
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

    def steady(name: str, seen: frozenset[str]) -> bool:
        values = bindings.get(name, ())
        return bool(values) and all(
            name in paths if value is None else (_dotted(value) or '') in paths.get(name, ()) or inert(value, seen)
            for value in values)

    fixed = frozenset(name for name in bindings if steady(name, frozenset({name})))

    def escape(roots: set[str]) -> None:
        escaped.update(root for root in roots if root.partition('.')[0] not in fixed)

    def bind(target: ast.AST, roots: set[str]) -> None:
        for name in ast.walk(target):
            if isinstance(name, ast.Name):
                aliases.setdefault(name.id, set()).update(roots)

    def reading(call: ast.Call) -> bool:
        head, _, rest = (_dotted(call.func) or '').partition('.')
        if head in paths:
            return all('.'.join(part for part in (path, rest) if part) in _READING for path in paths[head])
        return not rest and head in _READING

    def place(top: ast.AST, roots: set[str]) -> None:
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

    def returned(helper: ast.AST) -> set[str]:
        values = [helper.body] if isinstance(helper, ast.Lambda) else [  # type: ignore[attr-defined]
            node.value for node in ast.walk(helper) if isinstance(node, (ast.Return, ast.Yield)) and node.value]
        roots: set[str] = set()
        for node in (node for value in values for node in ast.walk(value) if isinstance(node, ast.Name)):
            top: ast.AST = node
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
        top: ast.AST = node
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


def _owners(tree: ast.Module, bound: dict[str, tuple[ast.expr | None, ...]], modules: frozenset[str],
            tables: frozenset[str], importers: dict[str, frozenset[str]],
            patchers: dict[str, frozenset[str]], own: str) -> _Owners:
    """The :class:`_Owners` of ``tree``, which binds each name to what ``bound`` holds."""
    imports: dict[str, list[str]] = {}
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
    helpers: dict[str, ast.AST] = {node.name: node for node in tree.body
                                   if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    helpers.update((target.id, node.value) for node in tree.body if isinstance(node, ast.Assign)
                   and isinstance(node.value, ast.Lambda) for target in node.targets if isinstance(target, ast.Name))
    helpers = {name: node for name, node in helpers.items() if name in once}
    defined = once & {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and not node.decorator_list or isinstance(node, ast.ClassDef)
                      and not (node.decorator_list or node.bases or node.keywords)}
    values = {name: found[0] for name, found in bound.items() if name in once and found[0] is not None}
    written = _written(tree, tables, patchers, own, paths, foreign=_foreign_tables(tree, paths))
    return _Owners(modules, tables, importers, frozenset(bound), paths, defined, helpers, values,
                   _loose(tree, own, paths, values, helpers, patchers, written), written,
                   _mutated(tree, paths, helpers),
                   _new_dicts(tree, _stored(tree, frozenset({'patch'}), patchers, own)))


def _foreign_tables(tree: ast.Module, paths: dict[str, tuple[str, ...]]) -> frozenset[str]:
    """The names and chains of attributes ``tree`` reads off a name ``paths`` holds only imports of, that lead to
    a name another module of this repository binds and :func:`_repository_reaches` reads as perhaps a patcher, as
    ``d = sys.modules`` is, so that they may be ``sys.modules``: ``o.d`` after ``import tests.o as o``, and ``d``
    after ``from tests.o import d``."""
    found: set[str] = set()
    checked: set[str] = set()
    for node in ast.walk(tree):
        dotted = _dotted(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        head, _, rest = (dotted or '').partition('.')
        if dotted is None or dotted in checked or head not in paths:
            continue
        checked.add(dotted)
        for path in paths[head]:
            there = _repository((*path.lstrip('.').split('.'), *(rest.split('.') if rest else ())))
            if path.startswith('.') or there is not None and there[1] and _repository_reaches(there, False):
                found.add(dotted)
    return frozenset(found)


def _context(tree: ast.Module, own: str) -> tuple[_Owners, dict[str, frozenset[str]]]:
    """The :class:`_Owners` of ``tree``, read for the module ``own`` is the last part of the name of, and the names
    ``tree`` calls :mod:`unittest.mock`'s ``patch`` by, ``patch`` itself unless the module binds it otherwise."""
    patch = frozenset({'patch'})
    bound = _name_bindings(tree)
    patchers = _call_aliases(tree, patch)
    if 'patch' in bound and not any(value is not None and _pins.referenced(value, patch, patchers)
                                    for value in bound['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    importers = _call_aliases(tree, _IMPORTERS)
    pairs = [(name, value) for name, values in bound.items() for value in values if value is not None]
    pairs += [(arg.arg, value) for node in ast.walk(tree)  # a parameter's default too
              if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
              for arg, value in [*zip([*node.args.posonlyargs, *node.args.args][::-1], node.args.defaults[::-1]),
                                 *zip(node.args.kwonlyargs, node.args.kw_defaults)] if value is not None]
    keys = frozenset(f'{name}=modules' for name, value in pairs if _spelt(value, own) == 'modules')
    spaces = keys | frozenset(f'{name}.__dict__' for name, value in pairs if _spaced(value, frozenset()))
    tables = spaces | frozenset(name for name, value in pairs if _table(value, spaces, own))
    tables |= frozenset(f'{name}()' for name, value in pairs if isinstance(value, ast.Attribute)
                        and value.attr in _LOOKUPS and _table(value.value, tables, own))
    tables |= frozenset(f'{name}.__dict__()' for name, value in pairs if isinstance(value, ast.Attribute)
                        and value.attr in _LOOKUPS and _spaced(value.value, tables))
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


def _repository(parts: tuple[str, ...]) -> tuple[pathlib.Path | None, tuple[str, ...]] | None:
    """Where the dotted ``parts`` lead where the first names a module or package of this repository, a ``.py``
    file or a directory at :data:`~tests._workflows.ROOT`: the source of the deepest module they name, as an import
    finds it, :data:`None` for a package with no ``__init__.py``, and the attributes of it the rest name.
    :data:`None` where the first names none. A name a package's ``__init__.py`` binds, or where it imports ``*``,
    is an attribute of it, not its submodule."""
    base: pathlib.Path = ROOT
    source: pathlib.Path | None = None
    package: bool = True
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


@functools.cache
def _repository_owners(source: pathlib.Path, own: str) -> _Owners | None:
    """The :class:`_Owners` of the module of this repository at ``source``, read for the module ``own`` is the last
    part of the name of; :data:`None` where it cannot be read."""
    parsed = _parse(source)
    return None if parsed is None else _context(parsed[1], own)[0]


@functools.cache
def _repository_writes(source: pathlib.Path) -> bool:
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


def _module_sources(parts: tuple[str, ...]) -> frozenset[pathlib.Path]:
    """The sources of this repository an import of the dotted ``parts`` runs: each package's ``__init__.py`` on the
    way and the module they name, as far as they lead to one at :data:`~tests._workflows.ROOT`."""
    base: pathlib.Path = ROOT
    found: set[pathlib.Path] = set()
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


#: The attributes of a module its own relative imports resolve against, ``__package__`` and ``__spec__``, and the one
#: of a package an import of a submodule of it searches, ``__path__``.
_PACKAGE_NAMES = frozenset({'__package__', '__spec__', '__path__'})
#: What gets an attribute by a name it is given, beside ``getattr``'s other spellings :func:`_getattrs` reads.
_FETCHERS = frozenset({'getattr'}) | _GETTERS | _UNREAD_GETTERS


def _repackaged(tree: ast.Module) -> bool:
    """Whether ``tree`` may change where an import resolves, its own relative one or another module's: where it binds
    a name of :data:`_PACKAGE_NAMES`, declares one ``global`` or ``nonlocal``, stores one as an attribute or reads
    ``__spec__`` or ``__path__`` at all, whose attributes and items may be set, gives a call one as a keyword or
    within a string, as :func:`_spelt` spells it, or takes one so by a subscript; where it sets or deletes an
    attribute by a name it cannot spell, by ``setattr`` or ``delattr`` by any name, ``__setattr__``, ``__delattr__``
    or ``patch.object``, as ``setattr(m, '__pack' + p, ...)`` with ``p`` unknown does, or an item it cannot spell,
    or any by a method, of what ``vars`` or a ``__dict__`` gives, on anything but the first parameter of a method
    of a class, as ``vars(self).update(state)`` is, which names an instance or a class, or a name bound only by
    imports of modules outside this repository, as ``patch.object(os, a, ...)`` is, where ``tree`` sets no entry of
    ``sys.modules`` and replaces no ``__import__`` (:func:`_tree_writes`), rebinds no name with no binding of it
    written (:func:`_namespace_written`) and reaches no ``reload``, so that the name holds that module; or, where it
    imports
    relatively, by a ``from``
    import with a level or an ``__import__`` given a level any way or given ``*`` or ``**``, may rebind a name with
    no binding of it written (:func:`_namespace_written`), but by ``globals()`` an ``__import__`` is given as its
    globals, which it only reads (:func:`_unglobbed`), or reaches a getter of :data:`_FETCHERS` or a name holding
    ``patch``, through which it may set one by a name it cannot spell."""

    def naming(node: ast.AST) -> bool:
        spelt = _spelt(node, '') if isinstance(node, ast.expr) else None
        return spelt is not None and any(name in spelt for name in _PACKAGE_NAMES)

    def unspelt(node: ast.AST | None) -> bool:
        return node is None or isinstance(node, ast.Starred) or _spelt(node, '') is None

    selves = {id(name) for klass in ast.walk(tree) if isinstance(klass, ast.ClassDef) for method in klass.body
              if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and _instance_only(klass, method, tree)
              for first in [(method.args.posonlyargs or method.args.args)[0].arg]
              for name in ast.walk(method) if isinstance(name, ast.Name) and name.id == first}

    swapped: list[bool] = []

    def module_like(node: ast.AST | None) -> bool:
        if not isinstance(node, ast.Name):
            return True
        if id(node) in selves:
            return False
        if not _imported_outside(node.id, tree):
            return True
        if not swapped:
            # Defence in depth: each way this module may set an entry of sys.modules, replace __import__ or write
            # its namespace reads as refused another way too, and a reload re-runs a module in its own object, so
            # after importlib.reload(sys) or reload(os) an import of os still binds os, sys.modules is the same
            # table and __package__ is kept.
            swapped.append(_tree_writes(tree) or _namespace_written(_unglobbed(tree)) or any(
                isinstance(each, ast.Name) and each.id == 'reload' or isinstance(each, ast.Attribute)
                and each.attr == 'reload' or isinstance(each, ast.alias) and each.name.rpartition('.')[2] == 'reload'
                for each in ast.walk(tree)))
        return swapped[0]

    if _PACKAGE_NAMES & set(_name_bindings(tree)):
        return True
    importers = _call_aliases(tree, frozenset({'__import__'}))
    setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))
    patchers = _call_aliases(tree, frozenset({'patch'}))
    relative = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            unpacked = any(isinstance(arg, ast.Starred) for arg in node.args) or any(
                keyword.arg is None for keyword in node.keywords)
            if (_pins.referenced(func, frozenset({'setattr', 'delattr'}), setters)
                    or _method(node, frozenset({'patch'}), patchers) == 'object') and module_like(
                        _argument(node, 0, 'target')) and (unpacked or unspelt(_argument(node, 1, 'attribute'))):
                return True
            dunder = isinstance(func.value, ast.Name) and func.value.id in ('object', 'type') if isinstance(
                func, ast.Attribute) else False
            if isinstance(func, ast.Attribute) and func.attr in ('__setattr__', '__delattr__') and module_like(
                    _argument(node, 0, '') if dunder else func.value) and (
                        unpacked or unspelt(_argument(node, 1 if dunder else 0, ''))):
                return True
            if (isinstance(func, ast.Attribute) and _namespace_owner(func.value) is not None
                    and module_like(_namespace_owner(func.value))
                    and func.attr in _MUTATORS | {'setdefault', '__setitem__', '__delitem__'}):
                return True
        if (isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load)
                and _namespace_owner(node.value) is not None and module_like(_namespace_owner(node.value))
                and unspelt(node.slice)):
            return True
        if (isinstance(node, ast.Name) and (node.id in _PACKAGE_NAMES - {'__package__'} or node.id in _PACKAGE_NAMES
                                            and not isinstance(node.ctx, ast.Load))
                or isinstance(node, ast.Attribute) and (node.attr in _PACKAGE_NAMES - {'__package__'}
                                                        or node.attr in _PACKAGE_NAMES
                                                        and not isinstance(node.ctx, ast.Load))
                or isinstance(node, (ast.Global, ast.Nonlocal)) and bool(_PACKAGE_NAMES & set(node.names))
                or isinstance(node, ast.Call) and (any(naming(arg) for arg in node.args) or any(
                    keyword.arg in _PACKAGE_NAMES or naming(keyword.value) for keyword in node.keywords))
                or isinstance(node, ast.Subscript) and naming(node.slice)):
            return True
        relative = relative or isinstance(node, ast.ImportFrom) and bool(node.level) or isinstance(
            node, ast.Call) and bool(_pins.referenced(node.func, frozenset({'__import__'}), importers)) and (
                len(node.args) > 4 or any(isinstance(arg, ast.Starred) for arg in node.args)
                or any(keyword.arg in ('level', None) for keyword in node.keywords))
    return relative and (_namespace_written(_unglobbed(tree)) or any(
        isinstance(node, ast.Name) and (node.id in _FETCHERS or 'patch' in node.id)
        or isinstance(node, ast.Attribute) and (node.attr in _FETCHERS or 'patch' in node.attr)
        or isinstance(node, ast.alias) and (node.name.rpartition('.')[2] in _FETCHERS or 'patch' in node.name)
        for node in ast.walk(tree)))


def _instance_only(klass: ast.ClassDef, method: ast.FunctionDef | ast.AsyncFunctionDef,
                   tree: ast.Module) -> bool:
    """Whether the first parameter of ``method``, of the class ``klass`` of ``tree``, names an instance of it
    wherever ``tree`` runs it: a plain method, no decorator on it or on the class, no metaclass or keyword, no name
    Python makes static or a class method, its first parameter bound nowhere else in it, and each attribute of its
    name in ``tree`` read off an instance, a call of a class of ``tree`` or a name bound only to one, or off the
    first parameter of a method, and its name in no string, so that ``K.go(m, ...)``, ``type(k).go(m, ...)`` and
    ``getattr(K, 'go')`` never run it with another first argument."""
    params = method.args.posonlyargs or method.args.args
    if (not params or method.decorator_list or klass.decorator_list or klass.keywords
            or method.name in ('__new__', '__init_subclass__', '__class_getitem__')):
        return False
    first = params[0].arg
    for node in ast.walk(method):
        if (isinstance(node, ast.Name) and node.id == first and not isinstance(node.ctx, ast.Load)
                or isinstance(node, ast.arg) and node.arg == first and node is not params[0]
                or isinstance(node, ast.alias) and (node.asname or node.name.partition('.')[0]) == first
                or isinstance(node, (ast.Global, ast.Nonlocal)) and first in node.names):
            return False
    classes = {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    selves = {(node.args.posonlyargs or node.args.args)[0].arg for node in ast.walk(tree)
              if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
              and (node.args.posonlyargs or node.args.args)}
    bound = _name_bindings(tree)

    def made(node: ast.AST | None) -> bool:
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in classes

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value == method.name:
            return False
        if isinstance(node, ast.Attribute) and node.attr == method.name and not (
                made(node.value) or isinstance(node.value, ast.Name) and (
                    node.value.id in selves and node.value.id not in classes
                    or bool(bound.get(node.value.id)) and all(made(value) for value in bound[node.value.id]))):
            return False
    return True


def _unglobbed(tree: ast.Module) -> ast.Module:
    """``tree``, or, where an ``__import__`` call, by any name, is given ``globals()`` as its globals, second or by
    keyword, a copy of it with ``__name__`` given in its place, as :func:`_repackaged` reads it."""

    def spots(node: ast.AST) -> list[tuple[list[ast.expr], int]]:
        importers = _pins.call_aliases(node, frozenset({'__import__'}))  # type: ignore[arg-type]
        found: list[tuple[list[ast.expr], int]] = []
        for call in ast.walk(node):
            if isinstance(call, ast.Call) and _pins.referenced(call.func, frozenset({'__import__'}), importers):
                values = [keyword for keyword in call.keywords if keyword.arg == 'globals']
                for holder, at in [*([(call.args, 1)] if len(call.args) > 1 else []),
                                   *(([keyword], 0) for keyword in values)]:
                    value = holder[at] if holder is call.args else holder[0].value  # type: ignore[attr-defined]
                    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'globals'
                            and not value.args and not value.keywords):
                        found.append((holder, at))
        return found

    if not spots(tree):
        return tree
    copied = copy.deepcopy(tree)
    for holder, at in spots(copied):
        if isinstance(holder[at], ast.keyword):
            holder[at].value = ast.Name('__name__', ast.Load())  # type: ignore[attr-defined]
        else:
            holder[at] = ast.Name('__name__', ast.Load())
    return copied


#: The attributes of :mod:`sys` an import finds a module through, a change of which may make it find another.
_SEARCHED = frozenset({'path', 'meta_path', 'path_hooks', 'path_importer_cache'})
#: Methods of one of :data:`_SEARCHED` that only read it.
_PATH_READERS = frozenset({'index', 'count', 'copy', 'get', 'keys', 'values', 'items', '__contains__', '__len__',
                           '__iter__', '__getitem__'})
#: Builtins that only read one of :data:`_SEARCHED` they are given, or copy it.
_PATH_COPIERS = frozenset({'len', 'list', 'tuple', 'set', 'frozenset', 'sorted', 'str', 'repr', 'print', 'any',
                           'all', 'enumerate', 'reversed', 'iter', 'dict'})


def _path_changed(tree: ast.Module) -> bool:
    """Whether ``tree`` may change where an import finds a module, so that one by a name of no module of this
    repository, as ``import third``, may run one: where it reaches an attribute of :data:`_SEARCHED` off what :func:`may
    be sys <_sys_like>` any way but reading it, by an item, a method of :data:`_PATH_READERS`, one of :data:`_MATCHING`
    called and given only what :func:`_settled` reads, a comparison, a loop, one of :data:`_PATH_COPIERS` or ``format``
    given it first, as ``sys.path.insert(0, ...)``, ``p = sys.path``, ``operator.setitem(sys.path, ...)``,
    ``list.insert(sys.path, ...)`` and ``sys.path.__init__(...)`` do; imports one of them by name or ``*`` from
    :mod:`sys`, or imports :mod:`site` at all, by a string constant too, given to any call first or as ``name=``,
    whose ``addsitedir`` and ``main`` add to it and run ``.pth`` files; changes one by ``setattr`` or ``delattr``, or
    a patch of any kind naming it or given a name it cannot spell, off what may be ``sys`` but a string
    ``patch.multiple`` is given, as ``patch.multiple('sys', meta_path=[])`` is, or by a string target ``patch``, or
    ``patch.dict`` where this scan spells it, cannot read as off anything else, as ``patch.dict('os.path', {})`` is,
    wherever in the module it is."""
    bound = _name_bindings(tree)
    paths = {name: tuple(found) for name, found in _import_paths(tree).items()}
    names, defs = _sys_names(tree, paths)
    patch = frozenset({'patch'})
    patchers = _call_aliases(tree, patch)
    if 'patch' in bound and not any(value is not None and not isinstance(value, ast.stmt) and _pins.referenced(
            value, patch, patchers) for value in bound['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def searched(name: str | None) -> bool:
        return name is None or name in _SEARCHED

    def read(node: ast.AST, parent: ast.AST | None) -> bool:
        return (isinstance(parent, ast.Subscript) and parent.value is node and isinstance(parent.ctx, ast.Load)
                or isinstance(parent, ast.Attribute) and parent.attr in _PATH_READERS and (
                    parent.attr not in _MATCHING or _left_alone(parents.get(id(parent)), parent.attr, tree, '')
                    if isinstance(parents.get(id(parent)), ast.Call) and parents[id(parent)].func is parent
                    else parent.attr not in _MATCHING)
                or isinstance(parent, ast.Compare) and _compared_alone(node, parent, tree, '')
                or isinstance(parent, ast.FormattedValue)
                or isinstance(parent, (ast.comprehension, ast.For)) and parent.iter is node
                or isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and (
                    parent.func.id in _PATH_COPIERS and node in parent.args
                    or parent.func.id == 'format' and parent.args[:1] == [node]))

    for node in ast.walk(tree):
        parent = parents.get(id(node))
        if (isinstance(node, ast.Attribute) and node.attr in _SEARCHED and _sys_like(node.value, paths, names, defs)
                and not (isinstance(node.ctx, ast.Load) and read(node, parent))):
            return True
        if (isinstance(node, ast.ImportFrom) and not node.level and node.module in ('sys', 'site')
                and any(alias.name in _SEARCHED | {'*'} or node.module == 'site' for alias in node.names)
                or isinstance(node, ast.Import)
                and any(alias.name.partition('.')[0] == 'site' for alias in node.names)):
            return True
        if not isinstance(node, ast.Call):
            continue
        if any(isinstance(arg, ast.Constant) and isinstance(arg.value, str)
               and arg.value.replace(':', '.').partition('.')[0] == 'site'
               for arg in [*node.args[:1], *(keyword.value for keyword in node.keywords if keyword.arg == 'name')]):
            return True
        method = _method(node, patch, patchers)
        if method == '':
            spelt = _spelt(_argument(node, 0, 'target'), '')
            if spelt is None or spelt.replace(':', '.').rpartition('.')[2] in _SEARCHED:
                return True
        elif method == 'dict':
            spelt = _spelt(_argument(node, 0, 'in_dict'), '')
            if spelt is not None and spelt.replace(':', '.').rpartition('.')[2] in _SEARCHED:
                return True
        elif method in ('object', 'multiple') and _sys_like(_argument(node, 0, 'target'), paths, names, defs):
            attributes = [_spelt(_argument(node, 1, 'attribute'), '')] if method == 'object' else [
                keyword.arg for keyword in node.keywords]
            if any(searched(name) for name in attributes):
                return True
        elif _pins.referenced(node.func, frozenset({'setattr', 'delattr'}), setters) and _sys_like(
                _argument(node, 0, ''), paths, names, defs) and searched(_spelt(_argument(node, 1, ''), '')):
            return True
    return False


#: The modules under :mod:`importlib` a chain off it may name, each read as a module where it is used (#562).
_IMPORTLIB_MODULES = frozenset({'abc', 'machinery', 'metadata', 'readers', 'resources', 'simple', 'util', '_abc',
                                '_bootstrap', '_bootstrap_external'})
#: The attributes of :mod:`sys` a probe reads, each read as a value where it is reached off :mod:`sys`.
_PROBED = _SEARCHED | frozenset({'modules'})
#: The methods of a list or a mapping that leave it as it is, what each gives read as a value of it, and those of
#: them that compare it, or its items or keys, with what they are given, read only given what :func:`_settled`
#: reads (:func:`_left_alone`). ``__reduce__``, ``__reduce_ex__`` and ``__getstate__`` are not among them, since
#: each gives the items or the state, nor ``__getattribute__``.
_COMPARING = frozenset({'__eq__', '__ne__', '__lt__', '__le__', '__gt__', '__ge__'})
_MATCHING = frozenset({'count', 'index', '__contains__', 'get', '__getitem__'})
_LEAVING = _COMPARING | frozenset({'copy', 'count', 'index', 'get', 'keys', 'values', 'items', 'fromkeys',
                                   '__contains__', '__getitem__', '__iter__', '__len__', '__reversed__', '__repr__',
                                   '__str__', '__format__', '__sizeof__', '__dir__', '__hash__', '__new__',
                                   '__class_getitem__', '__init_subclass__', '__subclasshook__'})
#: The methods of a namespace that give a value of it, and those of a copy of one that write the copy alone, or
#: give a value of it as they do.
_NAMESPACE_READS = frozenset({'get', 'items', 'values', '__getitem__'})
_COPY_WRITES = frozenset({'update', 'clear', '__setitem__', '__delitem__', '__ior__'})
_COPY_TAKES = frozenset({'pop', 'popitem', 'setdefault'})
#: The builtins that give only a key or a count of a namespace, those that only read a value, ``format`` only when
#: it is the first argument, ``isinstance`` and ``issubclass`` only as :func:`_unbound_classes` reads the classes
#: beside it, and those that only read a module they are given.
_KEY_READERS = frozenset({'len', 'list', 'iter', 'sorted', 'set', 'frozenset', 'tuple'})
_VALUE_READERS = frozenset({'isinstance', 'issubclass', 'id', 'repr', 'type', 'len', 'hasattr', 'dir', 'str',
                            'bool', 'callable', 'print', 'hash', 'format'})
_MODULE_READERS = frozenset({'vars', 'getattr', 'hasattr', 'isinstance', 'id', 'repr', 'type', 'dir'})
#: The builtins :func:`_read_only` trusts by name, where a module does not rebind it.
_TRUSTED = _KEY_READERS | _VALUE_READERS | _MODULE_READERS | {'dict'}


def _rebound_builtins(tree: ast.Module, own: str) -> frozenset[str]:
    """The names of :data:`_TRUSTED` that ``tree``, the module ``own`` is the last part of the name of, may rebind,
    which :func:`_read_only` then does not trust as the builtin: each bound in any scope, as
    :func:`tests._pins.name_bindings` reads a binding, a parameter, other than one of a ``lambda`` its body only returns
    (:func:`_uncalled_parameters`), an import or a ``del`` too, or named by a ``global`` or ``nonlocal``, and each
    :func:`_replaced_attributes` reads it setting, as ``builtins.format = ...`` and ``setattr(builtins, 'len', ...)``
    do; every one where it may set any, reaches ``builtins``, ``__builtins__``, as a keyword too but of the locals of
    a runner by a name of :data:`_RUNNERS` the module never binds nor sets, or off :mod:`builtins`
    (:func:`_builtins_owner`), as ``dict(__builtins__=...)`` gives its globals, or :mod:`gc` at all
    (:func:`_gc_reached`, #550), star-imports, names a namespace writer or runner
    :func:`_writes_namespace` reads, as ``exec``, ``globals``, ``f_globals`` and ``vars()`` given nothing are, or may
    store into a namespace or a value of one, as :func:`_namespace_stored` reads it, as an alias of a ``__dict__``,
    augmented too, ``dict.update`` given one, or the builtins an item or ``get`` of one or of a copy gives may, though
    not where it only reads one, as ``len(vars(sys))`` does, or writes a copy of one at its own top level. Each tree is
    read once per ``own``."""
    read = _REBOUND.setdefault(tree, {})
    found = read.get(own)
    if found is not None:
        return found
    replaced = _replaced_attributes(tree, own)
    unbound, selves = _RUNNERS - set(_name_bindings(tree)) - replaced, _selves(tree)
    local = {id(space) for node in ast.walk(tree) if isinstance(node, ast.Call) and (  # the builtin runner's (#550)
                 isinstance(node.func, ast.Name) and node.func.id in unbound
                 or isinstance(node.func, ast.Attribute) and node.func.attr in _RUNNERS - replaced
                 and _builtins_owner(node.func.value, tree, own, selves) is True)
             for space in node.args[2:3] + [keyword.value for keyword in node.keywords if keyword.arg == 'locals']}
    reached = _gc_reached(tree, own) or any(
        isinstance(node, ast.Name) and node.id == '__builtins__'
        or isinstance(node, ast.Call) and id(node) not in local  # a runner's locals binds no builtin (#550)
        and any(keyword.arg == '__builtins__' for keyword in node.keywords)
        or isinstance(node, ast.Import) and any(alias.name == 'builtins' for alias in node.names)
        or isinstance(node, ast.ImportFrom) and (node.module == 'builtins'
                                                 or any(alias.name == '*' for alias in node.names))
        or isinstance(node, ast.Constant) and isinstance(node.value, str)
        and node.value.replace(':', '.').partition('.')[0] in ('builtins', '__builtins__')
        for node in ast.walk(tree))
    loose = _uncalled_parameters(tree)
    named = {name for name, bound in _name_bindings(tree).items() if len(bound) != loose.get(name)} | replaced
    named.update(name for node in ast.walk(tree) if isinstance(node, (ast.Global, ast.Nonlocal))
                 for name in node.names)
    if (reached or '*' in replaced or _writes_namespace(tree, reads=False)
            or _namespace_stored(tree, own, _TRUSTED - named)):
        found = _TRUSTED
    else:
        found = _TRUSTED & frozenset(named)
    read[own] = found
    return found


def _uncalled_parameters(tree: ast.Module) -> dict[str, int]:
    """How many times each name is a parameter of a ``lambda`` of ``tree`` whose body never calls it, only returning
    it, as in ``(lambda len: len)(1)``, for a name no ``def`` and no ``lambda`` calling it has as a parameter, which
    then rebinds no reader, as JarryShaw/PyPCAPKit#4260 reads one. A body calls one where it loads it anywhere but
    as what a ``lambda`` returns, or a branch of an ``if`` expression that is, as an argument, a keyword, an item of
    a display, an operand or an attribute's owner, since what it is given or what holds it may call it, or stores
    it, and calls each where it names :data:`_CODE_RUNNERS` or :data:`_SCOPES`, since the code run or a namespace of
    the scope reaches each, as ``exec('len(x)')`` and ``exec(code, {'len': len})`` do."""
    found: dict[str, int] = {}
    kept: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        spec = node.args
        names = [item.arg for item in (*spec.posonlyargs, *spec.args, spec.vararg, *spec.kwonlyargs, spec.kwarg)
                 if item is not None]
        if not isinstance(node, ast.Lambda):
            kept.update(names)
            continue
        returned = {id(node.body)}
        called: set[str] = set()
        for item in ast.walk(node.body):
            if isinstance(item, ast.Lambda):
                returned.add(id(item.body))
            elif isinstance(item, ast.IfExp) and id(item) in returned:
                returned.update((id(item.body), id(item.orelse)))
            if (isinstance(item, ast.Name) and item.id in _CODE_RUNNERS | _SCOPES
                    or isinstance(item, ast.Attribute) and item.attr in _CODE_RUNNERS | _SCOPES):
                called.update(names)
            elif isinstance(item, ast.Name) and (id(item) not in returned or not isinstance(item.ctx, ast.Load)):
                called.add(item.id)
        kept.update(set(names) & called)
        for name in set(names) - called:
            found[name] = found.get(name, 0) + names.count(name)
    return {name: count for name, count in found.items() if name not in kept}


#: The builtins giving a namespace of the scope they are called in.
_SCOPES = frozenset({'locals', 'vars', 'globals'})


def _namespace_stored(tree: ast.Module, own: str, trusted: frozenset[str]) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may store into a namespace a
    ``__dict__`` or ``vars`` given one reaches, or into a value of it, as :func:`_rebound_builtins` reads it:
    wherever it names ``vars`` other than called, or ``__dict__`` as a string or as what a ``from`` import imports,
    or gives such a namespace to anything but a read: an argument of a builtin of ``trusted`` that :data:`_KEY_READERS`
    or :data:`_VALUE_READERS` names, an operand :func:`_compared_alone` reads, a method of :data:`_LEAVING` that gives
    no value of it called as :func:`_left_alone` reads it, as ``keys``, or one name bound to it alone that no attribute,
    import, string or augmented assignment names and each load of which is one of these. A value it gives, by an item,
    ``get``, ``values``, ``items`` or ``__getitem__``, is read only given straight to a builtin of ``trusted`` that
    :data:`_VALUE_READERS` names or to such an operand, or bound alone to a name or a loop's names each load of which
    is; a copy, by ``dict`` of ``trusted``, ``copy``, ``__or__`` or ``__ror__``, is read as the namespace is, and may
    also be written at its own top level, by a plain item store or ``del`` or by a statement calling a method of
    :data:`_COPY_WRITES` or :data:`_COPY_TAKES` on it, as it holds the namespace's values, not the namespace."""
    readers = (_KEY_READERS | _VALUE_READERS) & trusted
    values = _VALUE_READERS & trusted
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    loads: dict[str, list[ast.Name]] = {}
    spelt: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loads.setdefault(node.id, []).append(node)
        elif isinstance(node, ast.Attribute):
            spelt.add(node.attr)
        elif isinstance(node, ast.alias):
            spelt.update((node.name, node.asname or node.name))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            spelt.add(node.value)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            spelt.add(node.target.id)

    def alias(node: ast.AST, parent: ast.AST | None) -> list[str] | None:
        if isinstance(parent, (ast.Assign, ast.AnnAssign)) and node is parent.value:
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            if len(targets) != 1:
                return None
            target = targets[0]
        elif isinstance(parent, (ast.For, ast.comprehension)) and node is parent.iter:
            target = parent.target
        else:
            return None
        names = [item.id for item in ast.walk(target) if isinstance(item, ast.Name)]
        if not all(isinstance(item, (ast.Name, ast.Tuple, ast.List, ast.Store)) for item in ast.walk(target)) or (
                spelt & set(names)):
            return None
        return names

    def held(node: ast.AST, aliased: bool = True) -> bool:
        parent = parents.get(id(node))
        if isinstance(parent, ast.Call) and any(arg is node for arg in parent.args):
            return isinstance(parent.func, ast.Name) and parent.func.id in values
        if isinstance(parent, ast.Compare):
            return _compared_alone(node, parent, tree, own)
        names = alias(node, parent) if aliased else None
        return names is not None and all(held(load, aliased=False) for name in names for load in loads.get(name, ()))

    def read(node: ast.AST, copy: bool = False, aliased: bool = True) -> bool:
        parent = parents.get(id(node))
        spread = isinstance(parent, ast.keyword) and parent.arg is None
        if isinstance(parent, ast.keyword):
            node, parent = parent, parents.get(id(parent))
        if isinstance(parent, ast.Call) and node is not parent.func:
            if not isinstance(parent.func, ast.Name):
                return False
            if parent.func.id == 'dict' and 'dict' in trusted:
                return read(parent, copy=True)
            return not spread and parent.func.id in readers
        if isinstance(parent, ast.Compare):
            return _compared_alone(node, parent, tree, own)
        if isinstance(parent, ast.Subscript) and node is parent.value:
            if isinstance(parent.ctx, ast.Load):
                return held(parent)
            return copy and isinstance(parents.get(id(parent)), (ast.Assign, ast.Delete))
        if isinstance(parent, ast.Attribute) and node is parent.value:
            called = parents.get(id(parent))
            if not (isinstance(called, ast.Call) and called.func is parent):
                return False
            statement = isinstance(parents.get(id(called)), ast.Expr)
            if parent.attr in ('copy', '__or__', '__ror__'):
                return read(called, copy=True)
            if parent.attr in _NAMESPACE_READS or copy and parent.attr in _COPY_TAKES:
                return copy and statement or held(called)
            return _left_alone(called, parent.attr, tree, own) or copy and statement and parent.attr in _COPY_WRITES
        names = alias(node, parent) if aliased and not isinstance(parent, (ast.For, ast.comprehension)) else None
        return names is not None and all(read(load, copy, aliased=False) for name in names
                                         for load in loads.get(name, ()))

    for node in ast.walk(tree):
        parent = parents.get(id(node))
        if (isinstance(node, ast.Name) and node.id == 'vars'
                and not (isinstance(parent, ast.Call) and parent.func is node)
                or '__dict__' in (getattr(node, 'value', None), getattr(node, 'name', None))
                and isinstance(node, (ast.Constant, ast.alias))):
            return True
        if (isinstance(node, ast.Attribute) and node.attr == '__dict__'
                or isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'vars'
                and (node.args or node.keywords)) and not read(node):
            return True
    return False


def _unbound_classes(classes: list[ast.expr], tree: ast.Module, own: str) -> bool:
    """Whether ``classes``, what ``isinstance`` or ``issubclass`` is given beside what it checks in ``tree``, the
    module ``own`` is the last part of the name of, are one each, a name ``tree`` binds nowhere or by imports alone,
    a chain of attributes off one, or a tuple of them, none of which it stores, in a module :func:`_hooked` reads
    as giving no class one of :data:`_HOOKS`, so that no hook of its own is given what is checked or its type, as
    PyPCAPKit b5d11e5 reads one."""
    replaced = _replaced_attributes(tree, own)
    bindings = _name_bindings(tree)
    imports = _import_paths(tree)

    def plain(node: ast.expr) -> bool:
        if isinstance(node, ast.Tuple):
            return all(map(plain, node.elts))
        root, *attrs = (_dotted(node) or '.').split('.')
        if not root or replaced & {'*', root, *attrs}:
            return False
        return root not in bindings or root in imports and len(bindings[root]) == len(imports[root])

    return len(classes) == 1 and plain(classes[0]) and not _hooked(tree, own)


#: The hooks ``isinstance`` and ``issubclass`` run of a class they are given, or of one an ABC among them reaches
#: through its subclasses or what it registers, each given what is checked or its type.
_HOOKS = frozenset({'__instancecheck__', '__subclasscheck__', '__subclasshook__'})


def _hooked(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, may give a class one of
    :data:`_HOOKS`: where it names one anywhere, by a ``def``, a name, an attribute, a keyword or an import, or in a
    string; gives ``setattr``, ``delattr``, a ``__setattr__`` or ``__delattr__``, ``patch`` or ``patch.object`` a
    name it cannot :func:`spell <_spelt>`, or ``patch.multiple`` ``**``; stores an item it cannot spell on
    ``vars()``, ``locals()``, ``globals()`` or a ``__dict__``; or makes a class by ``type`` given anything but a
    display of strings as its namespace, or by ``types.new_class`` given an ``exec_body``."""
    patch = frozenset({'patch'})
    patchers = _call_aliases(tree, patch)
    setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))

    def unspelt(node: ast.AST | None) -> bool:
        return node is None or _spelt(node, own) is None

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            named = {node.name}
        elif isinstance(node, ast.alias):
            named = {*node.name.split('.'), node.asname}
        else:
            named = {getattr(node, field, None) for field in ('id', 'attr', 'arg')}
        if named & _HOOKS or isinstance(node, ast.Constant) and isinstance(node.value, str) and any(
                hook in node.value for hook in _HOOKS):
            return True
        if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load) and unspelt(node.slice) and (
                isinstance(node.value, ast.Attribute) and node.value.attr == '__dict__'
                or isinstance(node.value, ast.Call) and _dotted(node.value.func) in ('vars', 'locals', 'globals')):
            return True
        if not isinstance(node, ast.Call):
            continue
        given = {keyword.arg: keyword.value for keyword in node.keywords}
        spread = None in given or any(isinstance(arg, ast.Starred) for arg in node.args)
        method = _method(node, patch, patchers)
        called = (_dotted(node.func) or '').rpartition('.')[2]
        if _pins.referenced(node.func, frozenset({'setattr', 'delattr'}), setters):
            name = node.args[1] if len(node.args) > 1 else given.get('name')
        elif called in ('__setattr__', '__delattr__'):
            name = node.args[1] if len(node.args) > 2 or called == '__delattr__' and len(node.args) > 1 else (
                node.args[0] if node.args else None)
        elif method == '':
            name = node.args[0] if node.args else given.get('target')
        elif method == 'object':
            name = node.args[1] if len(node.args) > 1 else given.get('attribute')
        elif method == 'multiple' or called == 'new_class':
            name = ast.Constant(value='') if not spread and 'exec_body' not in given and len(node.args) < 4 else None
        elif called == 'type' and len(node.args) == 3:
            space = node.args[2]
            name = ast.Constant(value='') if isinstance(space, ast.Dict) and all(
                isinstance(key, ast.Constant) and isinstance(key.value, str) for key in space.keys) else None
        else:
            continue
        if spread or unspelt(name):
            return True
    return False


def _left_alone(call: ast.Call, attr: str, tree: ast.Module, own: str) -> bool:
    """Whether ``call``, of the method ``attr`` of a list or a mapping in ``tree``, the module ``own`` is the last
    part of the name of, leaves it as it is: one of :data:`_LEAVING`, given only what :func:`_settled` reads where
    it is one of :data:`_COMPARING` or :data:`_MATCHING`, since the method of what it is given is given each item
    or key it compares, as ``sys.meta_path.count(E())`` gives ``E.__eq__`` each finder."""
    return attr in _LEAVING and (attr not in _COMPARING | _MATCHING or not call.keywords and all(
        _settled(arg, tree, own) for arg in call.args))


def _settled(node: ast.AST | None, tree: ast.Module, own: str) -> bool:
    """Whether ``node`` of ``tree``, the module ``own`` is the last part of the name of, is a constant, a display
    of them, or a name bound once to a string :func:`spelt <_spelt>` that :func:`_replaced_attributes` reads no
    store of, whose methods are Python's own."""
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(_settled(item, tree, own) for item in node.elts)
    if isinstance(node, ast.Dict):
        return all(_settled(item, tree, own) for item in (*node.keys, *node.values))
    if isinstance(node, ast.Name):
        values = _name_bindings(tree).get(node.id, ())
        return (len(values) == 1 and values[0] is not None and _spelt(values[0], own) is not None
                and not _replaced_attributes(tree, own) & {'*', node.id})
    return isinstance(node, ast.Constant)


def _compared_alone(node: ast.AST, compare: ast.Compare, tree: ast.Module, own: str) -> bool:
    """Whether ``compare`` gives ``node``, one of its operands, to no other operand's method, in ``tree``, the module
    ``own`` is the last part of the name of: beside each operand next to it, by ``is`` or ``is not``, or by any other
    operator beside a constant only, since a reflected method or the right side's ``__contains__`` is given it; on
    the right of ``in`` or ``not in``, its own ``__contains__`` runs, read where the left is a string
    :func:`spelt <_spelt>` or a name bound once to one that :func:`_replaced_attributes` reads no store of."""
    operands = [compare.left, *compare.comparators]
    at = next(index for index, item in enumerate(operands) if item is node)
    for index, op in enumerate(compare.ops):
        if at not in (index, index + 1) or isinstance(op, (ast.Is, ast.IsNot)):
            continue
        other = operands[index + 1 if index == at else index]
        if isinstance(other, ast.Constant):
            continue
        if isinstance(op, (ast.In, ast.NotIn)) and at == index + 1:
            values = _name_bindings(tree).get(other.id, ()) if isinstance(other, ast.Name) else (other,)
            stored = _replaced_attributes(tree, own) if isinstance(other, ast.Name) else frozenset()
            if (len(values) == 1 and values[0] is not None and _spelt(values[0], own) is not None
                    and not stored & {'*', getattr(other, 'id', '')}):
                continue
        return False
    return True


def _machinery_path(path: str) -> bool:
    """Whether the dotted ``path`` names :mod:`sys`, a module of :data:`_MACHINERY` or one under :mod:`importlib`."""
    return path == 'sys' or path in _MACHINERY or path.startswith('importlib.') and path[10:] in _IMPORTLIB_MODULES


def _machinery_value(path: str) -> bool:
    """Whether the dotted ``path`` names an attribute of a module of :func:`_machinery_path`, one of
    :data:`_PROBED` off :mod:`sys`, any other off one of the import machinery, as ``importlib.util.find_spec``."""
    owner, _, attr = path.rpartition('.')
    return bool(owner) and _machinery_path(owner) and not _machinery_path(path) and (
        owner != 'sys' or attr in _PROBED or attr == '*')


def _reach(node: ast.AST | None, tree: ast.Module, own: str,
           seen: frozenset[str] = frozenset()) -> frozenset[str] | None:
    """The dotted names ``node`` of ``tree``, the module ``own`` is the last part of the name of, may be, ``*`` for a
    part this scan cannot spell: a name bound only by imports, or once to what it reads; an attribute, an item or a
    ``getattr`` of one, an item or ``get`` of what ``vars()`` or a ``__dict__`` is the namespace of, or a ``copy()`` of
    one, read as that attribute of its owner; an entry of ``sys.modules``; and what ``__import__`` or ``import_module``
    is given, by a name or as such an attribute or item, as ``vars(builtins)['__import__']`` is. An attribute or item
    ``sys`` of anything is :mod:`sys`, as ``os.sys`` is, one ``__builtins__`` is :mod:`builtins`, as ``os.__builtins__``
    is, and so is the ``__self__`` of a builtin function the module never binds, as ``print.__self__`` (#550).
    :data:`None` for anything else."""
    def reach(child: ast.AST | None) -> frozenset[str] | None:
        return _reach(child, tree, own, seen)

    def held(value: ast.AST) -> frozenset[str] | None:  # what an item of it is off, a copy of a namespace's too
        return reach(_space(value) if _namespace_owner(value) is None and _space(value) is not None else value)

    def joined(base: frozenset[str] | None, key: ast.AST | str | None) -> frozenset[str] | None:
        spelt = _spelt(key, own) if isinstance(key, ast.AST) else key
        part = '*' if spelt is None else spelt
        if part in ('sys', '__builtins__'):
            return frozenset({'sys' if part == 'sys' else 'builtins'})
        return None if base is None else frozenset(part if path == 'sys.modules' else f'{path}.{part}'
                                                   for path in base)

    if isinstance(node, ast.NamedExpr):
        return reach(node.value)
    if isinstance(node, ast.Name):
        paths = _import_paths(tree).get(node.id, [])
        bound = _name_bindings(tree).get(node.id, ())
        if paths and len(paths) == len(bound):
            return frozenset('sys' if path.rpartition('.')[2] == 'sys' else path for path in paths if path)
        if paths or node.id in seen or len(bound) != 1 or bound[0] is None:
            return None
        return _reach(bound[0], tree, own, seen | {node.id})
    owner = _namespace_owner(node) if node is not None else None
    if owner is not None:
        return reach(owner)
    if (isinstance(node, ast.Attribute) and node.attr == '__self__' and isinstance(node.value, ast.Name)
            and not _name_bindings(tree).get(node.value.id)
            and getattr(getattr(len.__self__, node.value.id, None), '__self__', None) is len.__self__):
        return frozenset({'builtins'})
    if isinstance(node, ast.Attribute):
        return joined(reach(node.value), node.attr)
    if isinstance(node, ast.Subscript):
        return joined(held(node.value), node.slice)
    if not isinstance(node, ast.Call) or not node.args:
        return None
    dotted = _dotted(node.func)
    called = {path.rpartition('.')[2] for path in ([dotted] if dotted is not None else reach(node.func) or ())}
    if 'getattr' in called and len(node.args) > 1:
        return joined(reach(node.args[0]), node.args[1])
    if isinstance(node.func, ast.Attribute) and node.func.attr == 'get':
        return joined(held(node.func.value), node.args[0])
    if called & _IMPORTERS:
        spelt = _spelt(node.args[0], own)
        return frozenset({'*'}) if spelt is None else frozenset({spelt, spelt.partition('.')[0]})
    return None


class _Flow(NamedTuple):
    """What :func:`_read_only` follows a use through, in one module."""

    #: The module, and the last part of its name.
    tree: ast.Module
    own: str
    #: Each node's parent, by ``id``.
    parents: dict[int, ast.AST]
    #: Each name's loads.
    loads: dict[str, list[ast.Name]]
    #: The names, and as what, already followed.
    seen: set[tuple[str, str]]
    #: The names bound to ``patch`` and to ``setattr`` or ``delattr``.
    patchers: dict[str, frozenset[str]]
    setters: dict[str, frozenset[str]]
    #: The names augmented, and those spelt as an attribute or a string, which a name bound once cannot follow.
    spelt: set[str]
    #: The names each value is bound to by an assignment of one target, plain, annotated, unpacked or with ``:=``.
    binds: dict[int, list[ast.Name]]
    #: The names of :data:`_TRUSTED` the module may rebind (:func:`_rebound_builtins`).
    shadowed: frozenset[str]


def _read_only(node: ast.AST, kind: str, flow: _Flow) -> bool:
    """Whether what ``node`` is, as ``kind``, is only read where it is used, after JarryShaw/PyPCAPKit@ea18afa's
    ``_Trust._read_only`` (#562): a ``namespace``, ``vars()`` or a ``__dict__``, a ``value`` out of one or off one
    of the import machinery (:func:`_machinery_value`), a ``copy`` of a namespace, or a ``module``; each use not
    listed here refuses.

    A namespace reads by a key or a count, as ``in``, ``keys()``, a loop over it or one of :data:`_KEY_READERS`, and
    gives a value by an item or one of :data:`_NAMESPACE_READS`, and a copy by ``copy()`` or ``dict()``, which may also
    write itself. A value reads where it is called, compared, truth-tested, negated, a bare expression, in an f-string
    or given to one of :data:`_VALUE_READERS`, ``format`` first, ``isinstance`` or ``issubclass`` given it first beside
    classes :func:`_unbound_classes` reads alone, and is followed through an item, an attribute, a method of
    :data:`_LEAVING` as :func:`_left_alone` reads it, one of :data:`_READERS` of ``sys.modules`` too, a conditional,
    ``and`` or ``or`` and a loop; a ``patch`` or ``setattr`` it is given is read where :func:`_path_changed`,
    :func:`_written` and :func:`_importlib_touched` read one. A module reads as an attribute, the attribute's value
    followed, compared by ``is`` or ``is not`` or with constants only, since another operand's method is given it, as
    JarryShaw/PyPCAPKit@b894095 reads it, a bare expression, a test, given to one of :data:`_MODULE_READERS`,
    ``isinstance`` beside classes :func:`_unbound_classes` reads alone, a ``getattr`` :func:`_getattrs` leaves followed
    as a value, or to a ``patch`` or ``setattr``; an item of ``sys.modules`` by the module's own name is the module
    itself. Any of them may be bound to a name by an assignment of one target, unpacked or with ``:=`` too, outside a
    class body, the name never augmented nor spelt as an attribute or a string, a module's bound once, a value's every
    load then followed."""
    parents = flow.parents
    parent = parents.get(id(node))
    grand = parents.get(id(parent)) if parent is not None else None

    def follow(child: ast.AST, also: str) -> bool:
        return _read_only(child, also, flow)

    def bound(names: Iterable[ast.AST], also: str) -> bool:
        for name in names:
            if not isinstance(name, ast.Name) or name.id in flow.spelt:
                return False
            if (name.id, also) not in flow.seen:
                flow.seen.add((name.id, also))
                if not all(follow(load, also) for load in flow.loads.get(name.id, ())):
                    return False
        return True

    def given(call: ast.Call) -> bool:
        return (_method(call, frozenset({'patch'}), flow.patchers) is not None
                or bool(_pins.referenced(call.func, frozenset({'setattr', 'delattr'}), flow.setters)))

    names = flow.binds.get(id(node))
    if names is not None:
        scope = parent
        while scope is not None and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = parents.get(id(scope))
        if isinstance(scope, ast.ClassDef) or not (bound(names, kind) if kind in ('value', 'copy') else all(
                name.id not in flow.spelt and len(_name_bindings(flow.tree).get(name.id, ())) == 1 for name in names)):
            return False
        return not isinstance(parent, ast.NamedExpr) or follow(parent, kind)
    if kind == 'module':
        if isinstance(parent, ast.Attribute):
            if parent.attr in ('__setattr__', '__delattr__'):
                return False
            if not isinstance(parent.ctx, ast.Load) or parent.attr in _IMPORTLIB_MODULES | {'sys', '__dict__'}:
                return True  # a store is read where _importlib_touched and _path_changed read one
            called = isinstance(grand, ast.Call) and grand.func is parent
            paths = _reach(node, flow.tree, flow.own) or frozenset()
            if 'sys' in paths and parent.attr in _PROBED or not called and any(
                    path != 'sys' and _machinery_path(path) for path in paths):
                return follow(parent, 'value')
            return True
        if isinstance(parent, ast.Compare):  # another operand's method may be given the module, as __eq__ reflected
            others = [item for item in (parent.left, *parent.comparators) if item is not node]
            return (all(isinstance(op, (ast.Is, ast.IsNot)) for op in parent.ops)
                    or all(isinstance(item, ast.Constant) for item in others))
        if isinstance(parent, (ast.Expr, ast.FormattedValue)):
            return True
        if isinstance(parent, (ast.If, ast.While, ast.Assert, ast.IfExp)):
            return parent.test is node
        call = parent if isinstance(parent, ast.Call) else grand if isinstance(
            parent, (ast.keyword, ast.Starred)) else None
        if not isinstance(call, ast.Call) or call.func is node or parent is not call:
            return False
        if isinstance(call.func, ast.Name) and call.func.id in _MODULE_READERS - flow.shadowed:
            if call.func.id == 'isinstance':  # each class's __instancecheck__ is given the module
                return call.args[:1] == [node] and _unbound_classes(call.args[1:], flow.tree, flow.own)
            if call.func.id != 'getattr' or call.args[:1] != [node]:
                return True
            return follow(call, 'value')  # a getattr _getattrs leaves, as one given a default
        return given(call)
    if kind in ('namespace', 'copy'):
        if isinstance(parent, ast.Subscript):
            return parent.value is node and (
                follow(parent, 'value') if isinstance(parent.ctx, ast.Load) else kind == 'copy')
        if isinstance(parent, ast.Attribute):
            called = isinstance(grand, ast.Call) and grand.func is parent
            return isinstance(parent.ctx, ast.Load) and (parent.attr == 'keys' or called and grand is not None and (
                parent.attr == 'copy' and follow(grand, 'copy')
                or parent.attr in _NAMESPACE_READS and follow(grand, 'value')
                or kind == 'copy' and (parent.attr in _COPY_WRITES
                                       or parent.attr in _COPY_TAKES and follow(grand, 'value'))))
        if isinstance(parent, ast.Compare):
            return any(item is node and isinstance(op, (ast.In, ast.NotIn))
                       for op, item in zip(parent.ops, parent.comparators))
        if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and node in parent.args:
            called = '' if parent.func.id in flow.shadowed else parent.func.id
            return called in _KEY_READERS or called == 'dict' and follow(parent, 'copy')
        if isinstance(parent, ast.keyword) and parent.arg is None and isinstance(grand, ast.Call):
            return _dotted(grand.func) == 'dict' and 'dict' not in flow.shadowed and follow(grand, 'copy')
        return isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)) and parent.iter is node
    if isinstance(parent, ast.Compare):
        return _compared_alone(node, parent, flow.tree, flow.own)
    if isinstance(parent, (ast.Expr, ast.FormattedValue)):
        return True
    if isinstance(parent, ast.UnaryOp):
        return isinstance(parent.op, ast.Not)
    if isinstance(parent, (ast.If, ast.While, ast.Assert)):
        return parent.test is node
    if isinstance(parent, ast.IfExp):
        return parent.test is node or follow(parent, 'value')
    if isinstance(parent, ast.BoolOp):
        return follow(parent, 'value')
    if isinstance(parent, ast.Call):
        if parent.func is node:
            return True
        if isinstance(parent.func, ast.Name) and parent.func.id in _VALUE_READERS - flow.shadowed:
            if parent.func.id in ('isinstance', 'issubclass'):  # a class's hook is given the value or its type
                return parent.args[:1] == [node] and _unbound_classes(parent.args[1:], flow.tree, flow.own)
            if parent.func.id != 'format' or parent.args[:1] == [node]:
                return True
        return given(parent)
    if isinstance(parent, ast.Subscript):
        if parent.value is not node or not isinstance(parent.ctx, ast.Load):
            return False
        item = parent.slice
        return (isinstance(item, ast.Name) and item.id == '__name__' or isinstance(item, ast.Constant)
                and item.value == flow.own or follow(parent, 'value'))
    if isinstance(parent, ast.Attribute):
        if isinstance(grand, ast.Call) and grand.func is parent:
            modules = _reach(node, flow.tree, flow.own) == frozenset({'sys.modules'})
            return (_left_alone(grand, parent.attr, flow.tree, flow.own)
                    or modules and parent.attr in _READERS - _MATCHING) and follow(grand, 'value')
        return follow(parent, 'value')
    if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
        target = parent.target
        return parent.iter is node and bound(list(target.elts) if isinstance(target, (ast.Tuple, ast.List))
                                             else [target], 'value')
    return False


def _machinery_used(tree: ast.Module, own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, uses :mod:`sys`, one of the import
    machinery or one under :mod:`importlib` (:func:`_machinery_path`), the namespace of one, ``vars()`` or a
    ``__dict__``, a copy of it or a value out of it, or a value off one, the probe too, other than as
    :func:`_read_only` reads one, wherever in the module, or gives ``patch.dict`` a string naming the namespace of
    :mod:`sys`, as ``'sys.__dict__'`` and ``'os.sys.__dict__'`` do, so that it may change what every probe finds,
    as ``def g(m): m.meta_path.clear()`` and then ``g(sys)`` does (#562); an attribute or item ``sys`` of
    anything is :mod:`sys`. So does a use of the namespace of :mod:`builtins` (:func:`_builtins_owner`), by its
    ``__builtins__`` too, as an attribute or an item of anything, or of an owner :func:`_reach` cannot trace, as
    ``print.__self__.__dict__``, other than as :func:`_held_read` reads one, since a builtin the import machinery
    calls may be rebound there; an owner off a method's ``self`` is traced, its first positional parameter with no
    default outside a ``staticmethod``, so a method called with something else as ``self``, as
    ``C.m(print.__self__)``, is not read (#562), as JarryShaw/PyPCAPKit#4267 reads one."""
    patchers = _call_aliases(tree, frozenset({'patch'}))
    flow = _Flow(tree, own, {}, {}, set(), patchers, _call_aliases(tree, frozenset({'setattr', 'delattr'})), set(),
                 {}, _rebound_builtins(tree, own))
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            flow.parents[id(child)] = parent
        if isinstance(parent, ast.Assign) and len(parent.targets) == 1 or isinstance(
                parent, (ast.AnnAssign, ast.NamedExpr)) and parent.value is not None:
            pairs = [(parent.targets[0] if isinstance(parent, ast.Assign) else parent.target, parent.value)]
            while pairs:
                target, value = pairs.pop()
                if isinstance(target, ast.Name):
                    flow.binds.setdefault(id(value), []).append(target)
                elif (isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List))
                      and len(target.elts) == len(value.elts)
                      and not any(isinstance(item, ast.Starred) for item in (*target.elts, *value.elts))):
                    pairs.extend(zip(target.elts, value.elts))
        if isinstance(parent, ast.Name) and isinstance(parent.ctx, ast.Load):
            flow.loads.setdefault(parent.id, []).append(parent)
        elif isinstance(parent, ast.AugAssign) and isinstance(parent.target, ast.Name):
            flow.spelt.add(parent.target.id)
        elif isinstance(parent, ast.Attribute):
            flow.spelt.add(parent.attr)
        elif isinstance(parent, ast.Constant) and isinstance(parent.value, str):
            flow.spelt.add(parent.value)
    bound = _name_bindings(tree)
    reaching = _reaches_own_namespace(tree, flow.parents, own)
    selves = _selves(tree)

    def namespace(node: ast.AST, seen: frozenset[str] = frozenset()) -> ast.AST | None:
        if not isinstance(node, ast.Name):  # the builtins' by ``__builtins__`` is its own owner (#550)
            return node if _builtins_space(node) else _namespace_owner(node)
        values = bound.get(node.id, ())
        if node.id in seen or node.id in _import_paths(tree) or len(values) != 1 or values[0] is None:
            return None
        return namespace(values[0], seen | {node.id})

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _method(node, frozenset({'patch'}), patchers) == 'dict':
            spelt = _spelt(_argument(node, 0, 'in_dict'), own)
            parts = (spelt or '').replace(':', '.').split('.')
            if parts[-1] == '__dict__' and 'sys' in parts[:-1]:
                return True
        if not isinstance(getattr(node, 'ctx', ast.Load()), ast.Load):
            continue
        owner = namespace(node)
        if owner is not None:
            reached = _reach(owner, tree, own)
            if any(_machinery_path(path) for path in reached or ()):
                if not _read_only(node, 'namespace', flow):
                    return True
            elif _builtins_owner(owner, tree, own, selves) is not False and not _held_read(node, flow, reaching):
                return True
            continue
        if not isinstance(node, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
            continue
        paths = _reach(node, tree, own) or frozenset()
        if any(_machinery_path(path) for path in paths):
            if not _read_only(node, 'module', flow):
                return True
        elif isinstance(node, ast.Name) and any(_machinery_value(path) for path in paths):
            if not _read_only(node, 'value', flow):
                return True
    return False


#: The methods of a namespace of :mod:`builtins`, or of an owner :func:`_reach` cannot trace, that only read its keys.
_HELD_READS = frozenset({'keys', '__contains__'})
#: The names by which a module reaches a namespace of its own or a frame's, as a name, an attribute, a string or an
#: import; ``vars`` too, uncalled or given nothing.
_OWN_NAMESPACE = frozenset({'globals', 'locals', 'f_locals', 'f_globals', 'f_back', '__globals__', 'gi_frame',
                            'cr_frame', 'ag_frame', 'tb_frame', 'getargvalues', 'modules', '__import__',
                            'import_module', 'getmodule', 'resolve_name', 'locate', '__main__'})


def _reaches_own_namespace(tree: ast.Module, parents: dict[int, ast.AST], own: str) -> bool:
    """Whether ``tree``, the module ``own`` is the last part of the name of, each node's parent by ``id`` in
    ``parents``, may reach a namespace of its own or a frame's, by a name of :data:`_OWN_NAMESPACE` or ``vars``
    uncalled or given nothing, through which a name bound to a namespace may be reached unnamed, as ``globals()['d']``
    and ``sys._getframe().f_locals`` reach ``d`` (#562), or by :mod:`gc` (:func:`_gc_reached`), which finds every
    namespace (#550)."""
    if _gc_reached(tree, own):
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            call = parents.get(id(node))
            given = isinstance(call, ast.Call) and call.func is node and bool(call.args or call.keywords)
            names = {node.id} if node.id != 'vars' else set() if given else {'globals'}
        elif isinstance(node, ast.Attribute):
            names = {node.attr}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names = {node.value}
        elif isinstance(node, ast.alias):
            names = {*node.name.split('.'), node.asname or ''}
        elif isinstance(node, ast.ImportFrom):
            names = set((node.module or '').split('.'))
        else:
            continue
        if names & _OWN_NAMESPACE:
            return True
    return False


def _held_read(node: ast.AST, flow: _Flow, reaching: bool) -> bool:
    """Whether ``node``, the namespace of :mod:`builtins` or of an owner :func:`_reach` cannot trace, is only read
    where it is: an item of it loaded, or ``get`` or ``__getitem__`` called on it, by a key :func:`_spelt` spells, as
    ``getattr`` of that key reads, one of :data:`_HELD_READS` called on it, a ``copy`` of it read so in turn, the
    right of ``in`` or ``not in``, given alone to a ``len`` the module never binds, or bound to a name by an
    assignment of one target outside a class body, the name bound once and never augmented nor spelt as an attribute
    or a string, in a module not ``reaching`` a namespace of its own nor a frame's (:func:`_reaches_own_namespace`),
    each load of which :func:`_machinery_used` then reads as this namespace (#562). An item, ``get`` or a copy of it
    named so is read as that ``getattr`` of its owner, as :func:`_getattrs` rewrites one, and one by a key this scan
    cannot spell, ``values`` and ``items``, which give a value by such a key, are not read, as ``getattr`` of one is
    not (#550)."""
    parent = flow.parents.get(id(node))
    names = flow.binds.get(id(node))
    if names is not None:
        scope = parent
        while scope is not None and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = flow.parents.get(id(scope))
        return (not reaching and not isinstance(scope, ast.ClassDef) and all(
            name.id not in flow.spelt and len(_name_bindings(flow.tree).get(name.id, ())) == 1 for name in names)
            and (not isinstance(parent, ast.NamedExpr) or _held_read(parent, flow, reaching)))
    if isinstance(parent, ast.Subscript):
        return parent.value is node and isinstance(parent.ctx, ast.Load) and _spelt(parent.slice, flow.own) is not None
    if isinstance(parent, ast.Attribute):
        call = flow.parents.get(id(parent))
        if not (isinstance(call, ast.Call) and call.func is parent):
            return False
        if parent.attr in ('get', '__getitem__'):
            return bool(call.args) and _spelt(call.args[0], flow.own) is not None
        if parent.attr == 'copy':
            return id(call) not in flow.binds and _held_read(call, flow, reaching)
        return parent.attr in _HELD_READS
    if isinstance(parent, ast.Compare):
        return any(item is node and isinstance(op, (ast.In, ast.NotIn))
                   for op, item in zip(parent.ops, parent.comparators))
    return (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == 'len'
            and 'len' not in _name_bindings(flow.tree) and parent.args == [node] and not parent.keywords)


@functools.cache
def _imported_sources(source: pathlib.Path) -> frozenset[pathlib.Path] | None:
    """The sources of this repository an import anywhere in the module at ``source`` may run: an ``import``, a ``from``
    import, relative ones resolved against its package, and one of :data:`_IMPORTERS` or :data:`_LOADERS`, as
    ``pkgutil.resolve_name``, ``pydoc.locate`` and ``runpy.run_module``, given a string it spells, first or by keyword,
    and for ``__import__`` each name of a ``fromlist`` display under it too, against its package where it is given a
    ``level`` and ``globals()`` second; :data:`None` where it cannot be read, may change where an import resolves
    (:func:`_repackaged`, :func:`_path_changed`), imports by a name, ``fromlist`` or ``level`` it cannot spell, or
    relatively given ``globals()`` by keyword or other globals, gives ``__import__`` ``*`` or ``**``, gives
    ``pkgutil.resolve_name`` or ``pydoc.locate`` (:data:`_RESOLVERS`) a name :func:`_resolving` reads as getting what
    may import or run a module, as ``'os.sys.modules'`` and ``'importlib.import_module'`` are, reaches one of those any
    way but a call of it or a name bound only to it, as through ``map`` or ``functools.partial``, or reaches one of
    :data:`_RUN_ANY` at all, as ``exec`` of a file and ``spec.loader.exec_module`` do, which may run any.
    """
    parsed = _parse(source)
    if parsed is None or _repackaged(parsed[1]) or _path_changed(parsed[1]):
        return None
    try:
        dotted = source.relative_to(ROOT).with_suffix('').parts
    except ValueError:
        dotted = ()
    package = dotted[:-1]
    importers = _call_aliases(parsed[1], _IMPORTERS | _LOADERS)
    runners = _call_aliases(parsed[1], _RUN_ANY)
    parents = {id(child): parent for parent in ast.walk(parsed[1]) for child in ast.iter_child_nodes(parent)}
    found: set[pathlib.Path] = set()
    for node in ast.walk(parsed[1]):
        parent = parents.get(id(node))
        if (isinstance(node, ast.expr) and isinstance(getattr(node, 'ctx', ast.Load()), ast.Load)
                and _pins.referenced(node, _IMPORTERS | _LOADERS, importers)
                and not (isinstance(parent, ast.Call) and parent.func is node)
                and not (isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is node and all(
                    isinstance(target, ast.Name) and target.id in importers
                    for target in (parent.targets if isinstance(parent, ast.Assign) else [parent.target])))
                or isinstance(node, ast.ImportFrom) and any(
                    alias.name in _IMPORTERS | _LOADERS and (alias.asname or alias.name) not in importers
                    or alias.name in _RUN_ANY for alias in node.names)
                or isinstance(node, ast.expr) and bool(_pins.referenced(node, _RUN_ANY, runners))):
            return None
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
                (keyword.value for keyword in node.keywords if keyword.arg in ('name', 'mod_name', 'path')), None)
            named = None if given is None or isinstance(given, ast.Starred) else _spelt(given, '')
            if named is None or named.startswith('.') or _pins.referenced(
                    node.func, _RESOLVERS, importers) and _resolving(named):
                return None
            parts = tuple(named.replace(':', '.').split('.'))
            if '__import__' in _pins.referenced(node.func, _IMPORTERS | _LOADERS, importers):
                if any(isinstance(arg, ast.Starred) for arg in node.args) or any(
                        keyword.arg is None for keyword in node.keywords):
                    return None
                level = node.args[4] if len(node.args) > 4 else next(
                    (keyword.value for keyword in node.keywords if keyword.arg == 'level'), None)
                if level is not None and not (isinstance(level, ast.Constant) and level.value == 0):
                    if not (isinstance(level, ast.Constant) and type(level.value) is int and level.value > 0
                            and len(node.args) > 1 and isinstance(node.args[1], ast.Call)
                            and isinstance(node.args[1].func, ast.Name) and node.args[1].func.id == 'globals'):
                        return None
                    parts = (*package[:len(package) - level.value + 1], *parts)
            found |= _module_sources(parts)
            if '__import__' in _pins.referenced(node.func, _IMPORTERS | _LOADERS, importers):
                listed = node.args[3] if len(node.args) > 3 else next(
                    (keyword.value for keyword in node.keywords if keyword.arg == 'fromlist'), None)
                if listed is None or isinstance(listed, ast.Constant) and not listed.value:
                    continue
                names = [_spelt(element, '') for element in listed.elts] if isinstance(
                    listed, (ast.List, ast.Tuple)) else [None]
                if any(name is None or name == '*' for name in names):
                    return None
                for name in names:
                    found |= _module_sources((*parts, *name.split('.')))  # type: ignore[union-attr]
    return frozenset(found - {source})


@functools.cache
def _own_writes(source: pathlib.Path) -> bool:
    """Whether the module of this repository at ``source`` may set an entry of ``sys.modules`` by its own
    statements (:func:`_tree_writes`), or cannot be read."""
    parsed = _parse(source)
    return parsed is None or _tree_writes(parsed[1])


def _tree_writes(tree: ast.Module) -> bool:
    """Whether ``tree`` may set an entry of ``sys.modules`` by its own statements, as :func:`_written` reads it
    ``strict``, a name ``from sys import modules`` binds among its tables and a ``patch`` of its own, as
    :func:`_context` reads one, no patcher; a store or a patch replacing ``__import__`` reads as setting any."""
    patch = frozenset({'patch'})
    bound = _name_bindings(tree)
    imports: dict[str, list[str]] = {}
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
    patchers = _call_aliases(tree, patch)
    if 'patch' in bound and not any(value is not None and _pins.referenced(value, patch, patchers)
                                    for value in bound['patch']):
        patchers = {name: held for name, held in patchers.items() if name != 'patch'}  # a helper of its own
    return bool(_written(tree, tables, patchers, '', paths, strict=True))


def _where_bound(parts: tuple[str, ...], own: str, seen: frozenset[str],
                 read: Callable[[ast.AST, str, _Owners, tuple[str, ...], frozenset[str]], bool]) -> bool:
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


def _given(helper: ast.AST, call: ast.Call | None) -> ast.AST:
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
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id in strings:
                return ast.copy_location(ast.Constant(strings[node.id]), node)
            return node

    return Given().visit(copy.deepcopy(helper)) if strings else helper


def _stringy(node: ast.AST) -> bool:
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


def _own_locals(node: ast.AST) -> frozenset[str]:
    """The names a ``def`` or ``lambda`` binds in its own scope, its parameters among them, but none it declares
    ``global`` or ``nonlocal``; none for anything else, whose names are the module's. A name bound in a scope
    within, of a ``def``, ``lambda``, ``class`` or comprehension, is not one of them."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        return frozenset()
    names = set(_parameter_names(node.args))
    declared: set[str] = set()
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


def _callable(call: ast.Call, local: frozenset[str], owners: _Owners) -> bool:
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


def _clean_import(name: ast.AST, own: str, owners: _Owners, chain: tuple[str, ...],
                  seen: frozenset[str]) -> bool:
    """Whether a helper reading the ``chain`` of attributes off the import ``name`` reads nothing that may be the
    module itself: no relative import, no import with a part naming the module or one of :data:`_REACHING`, and,
    off a module of this repository, an attribute :func:`clean <_clean>` where it is bound."""
    for path in owners.paths[name.id]:  # type: ignore[attr-defined]
        parts = tuple(path.split('.'))
        if path.startswith('.') or own in parts or _REACHING & set(parts) or not _where_bound(
                (*parts, *chain), own, seen, lambda node, own, owners, _, seen: _clean(node, own, owners, seen)):
            return False
    return True


def _clean(node: ast.AST, own: str, owners: _Owners, seen: frozenset[str] = frozenset()) -> bool:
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
            chain: list[str] = []
            above: ast.AST | None = parents.get(id(inner))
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


def _chained(node: ast.AST | None) -> ast.AST | None:
    """What a chain of attributes and items ``node`` is starts at."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node


def _imported(path: str, own: str, owners: _Owners, chain: tuple[str, ...],
              seen: frozenset[str]) -> bool:
    """Whether the ``chain`` of attributes off what an import of the dotted ``path`` binds is not the module
    itself: the import absolute, no part of ``path`` naming the module, no part after its first an attribute of
    ``owners.loose``, no entry of ``owners.written`` it may find (:func:`_affected`), and, off a module of this
    repository, :func:`foreign <_foreign>` where it is bound (:func:`_where_bound`)."""
    parts = (*path.split('.'), *chain)
    return (not path.startswith('.') and own not in parts and not owners.loose & set(parts[1:])
            and not _affected(path, owners.written) and _where_bound(parts, own, seen, _foreign))


def _target(text: str, own: str, owners: _Owners) -> bool:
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


def _foreign(node: ast.AST | None, own: str, owners: _Owners, chain: tuple[str, ...] = (),
             seen: frozenset[str] = frozenset()) -> bool:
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
        key: ast.AST | None = node.slice
        table: ast.AST | None = node.value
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


def _mocked(node: ast.AST | None, owners: _Owners) -> bool:
    """Whether ``node`` is a dotted name off an import that spells one of :data:`_MOCKS`."""
    head, _, rest = (_dotted(node) or '').partition('.')
    return any('.'.join(part for part in (path, rest) if part) in _MOCKS for path in owners.paths.get(head, ()))


def _patching(name: object, mocked: bool) -> bool:
    """Whether ``name`` is an attribute that may patch, other than :mod:`unittest.mock`'s own ``patch`` where
    ``mocked`` says it hangs off that: one holding ``patch``, as ``_patch_object`` and ``patcher`` do, or one this
    scan cannot spell."""
    return not isinstance(name, str) or 'patch' in name and not (name == 'patch' and mocked)


def _repository_name(path: str, name: object, owners: _Owners, own: str) -> bool:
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


def _top_bindings(tree: ast.Module | ast.ClassDef) -> dict[str, list[ast.AST]]:
    """Each name ``tree``, a module or a ``class`` body, binds at its top level, and each statement or value
    binding it: a ``def`` or ``class``, an ``import``, the value of an assignment, or the statement binding it any
    other way, as the ``global`` statement in a ``def`` of a module does; read once per tree, as
    :func:`_name_bindings` is."""
    found = _TOPS.get(tree)
    if found is not None:
        return found
    scope = list(_scope_nodes(tree.body))
    statements = {id(child): node for node in scope if isinstance(node, ast.stmt) for child in ast.walk(node)}
    assigned = {id(target): node.value for node in scope if isinstance(node, (ast.Assign, ast.AnnAssign))
                and node.value is not None
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])}
    top: dict[str, list[ast.AST]] = {}
    for node in scope:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top.setdefault(node.name, []).append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                top.setdefault(alias.asname or alias.name.partition('.')[0], []).append(node)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            top.setdefault(node.id, []).append(assigned.get(id(node)) or statements.get(id(node), node))
    if isinstance(tree, ast.Module):
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                for name in node.names:
                    top.setdefault(name, []).append(node)
    _TOPS[tree] = top
    return top


#: What a value or a ``def`` a module of this repository binds may not read, by name or attribute, for
#: :func:`_patcher_free` to take it for no patcher, since each may reach one by a string.
_FETCHING = frozenset({'__import__', 'eval', 'exec', '__builtins__', 'modules', 'import_module', 'globals', 'vars',
                       'locals', '__dict__', '__getattribute__', '__getattr__', 'attrgetter', 'methodcaller',
                       'resolve_name', 'locate', 'getmembers', 'getmembers_static', 'getattr_static'})
#: What gets an object by a dotted name it is given, importing what it names: ``pkgutil.resolve_name`` and
#: ``pydoc.locate``.
_RESOLVERS = frozenset({'resolve_name', 'locate'})
#: The names a part of a dotted name ``pkgutil.resolve_name`` is given may not be for :func:`_resolving` to take what
#: it gets for no patcher nor a way to one: a module of :data:`_PATCHING`, and each way to get, set, import or run
#: something by a string or to reach a namespace this scan knows.
_RESOLVING = frozenset({'getattr'}).union(_PATCHING, _FETCHING, _REACHING, _GETTERS, _UNREAD_GETTERS, _IMPORTERS,
                                          _LOADERS, _RUN_ANY, _NAMESPACE_WRITERS, _NAMESPACES, _FINDERS)


def _resolving(named: str | None) -> bool:
    """Whether ``pkgutil.resolve_name`` given the string ``named``, :data:`None` for one it cannot spell, may get a
    patcher or a way to one: where it is :data:`None`, cannot be built (:data:`_RAISES`), or has a part, a ``:``
    parting it too, of :data:`_RESOLVING` or holding ``patch``, as ``'os.sys.modules'`` and
    ``'doctest.unittest.mock'`` have."""
    return named is None or _RAISES in named or any(
        part in _RESOLVING or 'patch' in part for part in named.replace(':', '.').split('.'))


#: The sources :func:`_set_on` is reading, one through another, each with the module it reads for.
_SELF_READING: set[tuple[pathlib.Path, str]] = set()


@functools.cache
def _self_set(source: pathlib.Path) -> frozenset[str]:
    """The names the module of this repository at ``source`` may set on itself, as :func:`_set_on` reads them."""
    return _set_on(source, _own_name(source))


@functools.cache
def _set_on(source: pathlib.Path, own: str) -> frozenset[str]:
    """The names the module of this repository at ``source`` may set on the module ``own`` is the last part of the
    name of, itself or another, ``*`` standing for any: an attribute
    it stores or deletes on what :func:`_the_module` reads as the module, one ``patch.object`` given the module
    patches, by a name it spells, and each keyword ``patch.multiple`` given it, a string naming it, or a target it
    cannot spell, which may be either, is, and the last part of a string target of ``patch`` naming an attribute of the
    module, as ``sys.modules[__name__].q = mock.patch`` and ``mock.patch('tests.o.q', ...)`` in ``tests.o`` set ``q``,
    and the name ``setattr`` or ``delattr`` is given with the module, wherever in the module. Any, where it reaches the
    module's namespace, cannot be read, is read on the way to reading itself, or gives one of those its target through
    ``*`` or ``**``, ``patch.object`` the module and a name it cannot spell or may give through them, ``patch.multiple``
    the module, a string naming it or a target it cannot spell, and ``*`` or ``**``, or ``patch`` a target it cannot
    spell. Read for another module, ``__name__`` reads as that module's name, so what it sets on itself so is read as
    set on that one too."""
    parsed = _parse(source)
    if parsed is None or (source, own) in _SELF_READING:
        return frozenset({'*'})
    _SELF_READING.add((source, own))
    try:
        tree, patch = parsed[1], frozenset({'patch'})
        owners, patchers = _context(tree, own)
        setters = _call_aliases(tree, frozenset({'setattr', 'delattr'}))

        def module(value: ast.AST | None) -> bool:
            return _the_module(value, owners.modules, owners.tables, owners.importers, own)

        found: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load) and module(node.value):
                found.add(node.attr)
            if isinstance(node, (ast.Attribute, ast.Call)) and module(_namespace_owner(node)):
                found.add('*')  # its namespace, written any way
            if (isinstance(node, ast.Call) and _pins.referenced(node.func, frozenset({'setattr', 'delattr'}), setters)
                    and module(_argument(node, 0, 'obj'))):
                found.add(_spelt(_argument(node, 1, 'name'), own) or '*')
            method = _method(node, patch, patchers) if isinstance(node, ast.Call) else None
            if method not in ('object', 'multiple', ''):
                continue
            target = _argument(node, 0, 'target')  # type: ignore[arg-type]
            unpacked = any(isinstance(arg, ast.Starred) for arg in node.args) or any(  # type: ignore[union-attr]
                keyword.arg is None for keyword in node.keywords)  # type: ignore[union-attr]
            if isinstance(target, ast.Starred) or target is None and unpacked:
                return frozenset({'*'})
            if method and (_the_module(target, owners.modules, owners.tables, owners.importers, own)
                           or method == 'multiple' and _maybe_module(target, own)):
                attribute = _argument(node, 1, 'attribute')  # type: ignore[arg-type]
                if unpacked and (method == 'multiple' or attribute is None or isinstance(attribute, ast.Starred)):
                    return frozenset({'*'})
                found.update([_spelt(attribute, own) or '*'] if method == 'object' else [
                    keyword.arg for keyword in node.keywords  # type: ignore[union-attr]
                    if keyword.arg not in _PATCH_OPTIONS])
            elif not method and target is not None:
                spelt = _spelt(target, own)
                if spelt is None:
                    return frozenset({'*'})
                owner, _, name = spelt.rpartition('.')
                if _names_module(owner.replace(':', '.'), own):
                    found.add(name)
        return frozenset(found)
    finally:
        _SELF_READING.discard((source, own))


@functools.cache
def _spellings(root: pathlib.Path) -> dict[str, frozenset[pathlib.Path]]:
    """Each word, as Python reads an identifier, the text of a module under ``root`` an import may run spells, with
    the modules spelling it; ``*`` for one that cannot be read. An import runs no module under a directory whose
    name starts with a dot."""
    index: dict[str, set[pathlib.Path]] = {}
    for entry in sorted(root.iterdir()):
        if entry.name.startswith('.'):
            continue
        for file in sorted(entry.rglob('*.py')) if entry.is_dir() else [entry] if entry.suffix == '.py' else []:
            if any(part.startswith('.') for part in file.relative_to(root).parts):
                continue
            try:
                text = file.read_text(encoding='utf-8')
            except (OSError, UnicodeDecodeError):
                words = {'*'}
            else:
                words = set(re.findall(r'\w+', text if text.isascii() else unicodedata.normalize('NFKC', text)))
            for word in words:
                index.setdefault(word, set()).add(file)
    return {word: frozenset(files) for word, files in index.items()}


def _repository_bound(name: str, paths: dict[str, tuple[str, ...]]) -> bool:
    """Whether an import of a module of this repository binds ``name``, ``paths`` holding each name imports bind,
    or a relative one, whose package is not read here."""
    return any(path.startswith('.') or _repository(tuple(path.split('.'))) is not None for path in paths.get(name, ()))


def _fromlist(node: ast.Call, own: str) -> tuple[str, ...] | None:
    """The names of the ``fromlist`` the call ``node`` of ``__import__`` is given, as :func:`_spelt` spells them with
    ``own`` for ``__name__``: ``()`` for none, a false constant or an empty display; :data:`None` where it is given
    ``*`` among its arguments, a ``level`` but ``0``, or a ``fromlist`` other than a list or tuple display of names it
    spells, ``'*'`` not among them, as :func:`_imported_sources` reads one."""
    if any(isinstance(arg, ast.Starred) for arg in node.args):
        return None
    level = node.args[4] if len(node.args) > 4 else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'level'), None)
    listed = node.args[3] if len(node.args) > 3 else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'fromlist'), None)
    if level is not None and not (isinstance(level, ast.Constant) and level.value == 0):
        return None
    if listed is None or isinstance(listed, ast.Constant) and not listed.value:
        return ()
    if not isinstance(listed, (ast.List, ast.Tuple)):
        return None
    names = tuple(name for name in (_spelt(element, own) for element in listed.elts)
                  if name is not None and name != '*')
    return names if len(names) == len(listed.elts) else None


def _others_set(tree: ast.Module, own: str) -> frozenset[str]:
    """The names of the module ``tree`` is, ``own`` the last part of its name, that another module of this
    repository it may run may set on it (:func:`_set_on`), ``*`` standing for any (#547): one that an absolute
    import runs, or a string naming a module of this repository, as a target of ``patch``, ``patch.multiple`` or
    ``patch.dict`` or what ``importlib.import_module``, ``__import__`` or one of :data:`_LOADERS` is given,
    :func:`built in place <_spelt>` too, each name of ``__import__``'s ``fromlist`` under it too
    (:func:`_fromlist`), and one those import in turn (:func:`_imported_sources`), counted only where its text
    spells ``own`` (:func:`_spellings`), as JarryShaw/PyPCAPKit@0974204 counts them, every one spelling it where a
    relative import, ``__import__`` given a ``level`` or a ``fromlist`` :func:`_fromlist` cannot read, an import by
    a name this scan cannot spell, or an import on the way cannot be read. So what it patches or stores on the
    module at import, in a function this one calls, or in what such a function returns, as ``o.pat().start()`` is,
    and what ``new_callable`` or ``spec`` runs of it, are read. A call of a name an import of a module of this
    repository binds (:func:`_repository_bound`) given the module or its name, anywhere in its arguments, sets any,
    as ``o.mark(sys.modules[__name__])`` may."""
    spelling = _spellings(ROOT)
    spelt = spelling.get(own, frozenset()) | spelling.get('*', frozenset())
    roots: set[pathlib.Path] = set()
    unread: bool = False
    owners, patchers = _context(tree, own)
    loaders = _call_aliases(tree, _IMPORTERS | _LOADERS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots |= _module_sources(tuple(alias.name.split('.')))
        elif isinstance(node, ast.ImportFrom) and node.level:
            unread = True  # its package is not known here
        elif isinstance(node, ast.Call) and _repository_bound((_dotted(node.func) or '').partition('.')[0],
                                                              owners.paths) and any(
                isinstance(sub, ast.Name) and sub.id == '__name__'
                or _the_module(sub, owners.modules, owners.tables, owners.importers, own)
                for arg in (*node.args, *(keyword.value for keyword in node.keywords)) for sub in ast.walk(arg)):
            return frozenset({'*'})  # what it calls is handed the module or its name
        elif isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS | _LOADERS, loaders):
            given = node.args[0] if node.args else next(
                (keyword.value for keyword in node.keywords if keyword.arg in ('name', 'mod_name', 'path')), None)
            if isinstance(given, ast.Name) and given.id in owners.values:
                given = owners.values[given.id]  # a name bound once to the string
            named = None if given is None or isinstance(given, ast.Starred) else _spelt(given, own)
            listed = _fromlist(node, own) if '__import__' in _pins.referenced(
                node.func, _IMPORTERS | _LOADERS, loaders) else ()
            unread = unread or isinstance(given, ast.Starred) or any(
                keyword.arg is None for keyword in node.keywords) or given is not None and named is None
            unread = unread or listed is None  # a level, whose package is not known here, or a fromlist unread
            if named is not None and named.startswith('.'):
                unread = True  # its package is not known here
            elif named is not None and re.fullmatch(r'\w+(?:[.:]\w+)*', named):
                parts = tuple(named.replace(':', '.').split('.'))
                roots |= _module_sources(parts)
                for name in listed or ():
                    roots |= _module_sources((*parts, *name.split('.')))  # each name of its fromlist too
        elif isinstance(node, ast.Call) and (method := _method(node, frozenset({'patch'}), patchers)) in (
                '', 'multiple', 'dict'):
            named = _spelt(_argument(node, 0, 'in_dict' if method == 'dict' else 'target'), own)
            if named is not None and re.fullmatch(r'\w+(?:[.:]\w+)*', named):
                roots |= _module_sources(tuple(named.replace(':', '.').split('.')))  # a target built in place
        elif isinstance(node, ast.ImportFrom) and node.module:
            base = tuple(node.module.split('.'))
            roots |= _module_sources(base)
            for alias in node.names:
                roots |= _module_sources((*base, alias.name))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and re.fullmatch(r'\w+(?:[.:]\w+)*', node.value)):
            roots |= _module_sources(tuple(node.value.replace(':', '.').split('.')))
    if not spelt:
        return frozenset()  # most modules no other module names
    todo, seen = list(roots), set(roots)
    while todo:
        found = _imported_sources(todo.pop())
        if found is None:
            unread = True
            continue
        todo.extend(found - seen)
        seen |= found
    names: set[str] = set()
    for source in sorted(spelt):
        parsed = _parse(source)
        if (unread or source in seen) and not (parsed is not None and parsed[1] is tree):
            names |= _set_on(source, own)
    return frozenset(names)


@functools.cache
def _patcher_free(source: pathlib.Path, name: str | None = None,
                  seen: frozenset[tuple[pathlib.Path, str | None]] = frozenset()) -> bool:
    """Whether the name ``name`` the module of this repository at ``source`` binds, or every name it binds where
    ``name`` is :data:`None`, may be no patcher nor reach one, as :data:`_PATCHING` holds them, so far as the
    module's own top-level statements tell: the module can be read, binds no module ``__getattr__``, no alias of
    ``setattr`` and reaches no namespace (:func:`_namespace_written`); and each binding of the name is a ``def`` or
    ``class``; an ``import`` of no module of :data:`_PATCHING` binding no name holding ``patch``; a ``from``
    import, absolute and of no module of :data:`_PATCHING`, of a module of this repository, of a name of one free
    so in turn, or of another name not holding ``patch``; a star import of a module of this repository free so for
    the name, or for every name; or an assigned value that :func:`reaches none <_reaches_free>`, and, for a name
    holding ``patch``, is one of :data:`_NEW` or what a call of :data:`_CALLS` gives. A name bound any other way
    may be anything, as may one a star import of a module outside this repository may bind, and one the module may
    set on itself (:func:`_self_set`); and no name is free where it may set any, nor, for every name, where it may
    set one."""
    parsed = _parse(source)
    if parsed is None:
        return False
    tree = parsed[1]
    top = _top_bindings(tree)
    if '__getattr__' in top or _namespace_written(tree) or set(_call_aliases(tree, _SETTERS)) - {'setattr'}:
        return False
    itself = _self_set(source)
    if '*' in itself or name in itself or name is None and itself:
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
            elif _bound_module(node, tree) and 'patch' not in alias:
                continue
            elif not isinstance(node, ast.expr) or not _reaches_free(node, source, alias, top, seen) or (
                    'patch' in alias and not (isinstance(node, _NEW) or isinstance(node, ast.Call)
                                              and isinstance(node.func, ast.Name) and node.func.id in _CALLS)):
                return False
    return True


def _reaches_free(node: ast.AST, source: pathlib.Path, alias: str, top: dict[str, list[ast.AST]],
                  seen: frozenset[tuple[pathlib.Path, str | None]]) -> bool:
    """Whether the value ``node`` the module of this repository at ``source`` binds ``alias`` to, or the body of a
    ``def`` it calls, reaches no patcher, as :func:`_patcher_free` reads one: it reads no name or attribute holding
    ``patch`` or of :data:`_FETCHING`, reaches ``getattr`` only as a call of it by a constant name, imports no module of
    :data:`_PATCHING` or of this repository, nor anything relatively, nor a name of a module of this repository not
    free in turn; each name the module binds it reads is free so in turn, each ``def`` of the module it calls
    reaching none so in turn, and a chain of attributes off one an ``import`` of a module of this repository binds
    leads, past each module on the way (:func:`_chain_ends`), to what :func:`_value_reaches` reads as no patcher."""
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
        if not isinstance(read, ast.Name) or read.id == alias or read.id not in top and '*' not in top:
            continue
        if (source, read.id) in seen or not _patcher_free(source, read.id, seen | {(source, alias)}):
            return False
        chain: ast.AST = read
        while isinstance(parents.get(id(chain)), ast.Attribute):
            chain = parents[id(chain)]
        parts = tuple((_dotted(chain) or read.id).split('.'))
        modules = _imported_modules(source, read.id) if len(parts) > 1 else ()
        found = _repository(parts) if not modules and any(
            isinstance(bound, ast.Import) for bound in top.get(read.id, [])) else None
        here = seen | {(source, alias)}
        ends = [end for module in modules
                for end in _chain_ends(_repository((*module, *parts[1:])) or (None, parts[1:]), here)]
        if len(parts) > 1 and not modules and found is None:
            ends = _chain_ends((source, parts), here)
        if any(end[1] and (end[0] is None or _value_reaches(end[0], end[1], here))
               for end in [*ends, *([found] if found is not None else [])]):
            return False
        if isinstance(parents.get(id(read)), ast.Call) and parents[id(read)].func is read and any(
                isinstance(bound, (ast.FunctionDef, ast.AsyncFunctionDef)) and not _reaches_free(
                    bound, source, read.id, top, seen | {(source, alias)}) for bound in top.get(read.id, [])):
            return False
    return True


class _Sources(NamedTuple):
    """What :func:`_reaching` reads a module's names through, as :func:`_sources` finds it, and what it has read."""

    #: What each name is bound to, a value and whether an item of it, or an import's dotted name.
    bound: dict[str, list[tuple[ast.expr | str, bool]]]
    #: The names some binding of which may reach a patcher a module of this repository binds (:func:`_mentions`).
    tainted: set[str]
    #: What holds each node of the module, by its :func:`id`.
    parents: dict[int, ast.AST]
    #: What :func:`_reaching` has read each name as, with the chain off it and whether ``held``, so far.
    read: dict[tuple[str, tuple[str, ...], bool], bool]
    #: What :func:`_imports_reach` has read each dotted name as, with the chain off it and whether ``held``.
    imports: dict[tuple[str, tuple[str, ...], bool], bool]
    #: The names :func:`_reaching` is reading, and those of them read on the way, as none so far.
    pending: set[tuple[str, tuple[str, ...], bool]]
    peeked: set[tuple[str, tuple[str, ...], bool]]
    #: How often a name read on the way as none has turned out to reach one.
    flips: list[int]
    #: The names the module calls :mod:`unittest.mock`'s ``patch`` by (:func:`_context`).
    patchers: dict[str, frozenset[str]]


#: What a chain :func:`_reaching` follows holds for an item, as no attribute can be named.
_ITEM = '[]'
#: The methods of what :mod:`unittest.mock`'s ``patch``, ``patch.object``, ``patch.multiple`` and ``patch.dict``
#: make, a call of which runs :mod:`unittest.mock`'s own code and what the patch was given: it imports a string
#: target's module, gets and sets the attribute on the owner, by its ``__getattr__`` too, calls ``new_callable`` and
#: reads ``spec`` and ``autospec`` (:func:`_getting`). A function of another module run so is the first listed limit's.
_STARTING = frozenset({'start', 'stop', '__enter__', '__exit__'})
#: The most attributes and items :func:`_reaching` follows off a name it is reading already, past which it may be
#: anything.
_CHAINED = 8
#: The most names :func:`_reaching` reads at once, one through another, past which it may be anything.
_DEEPEST = 100


def _repository_call(node: ast.Call, owners: _Owners, own: str, sources: _Sources) -> bool:
    """Whether what the call ``node`` calls may be a patcher, or ``getattr``, a module of this repository binds, so
    that what the call does is not read, as :func:`_reaching` reads it through what ``sources`` (:func:`_sources`)
    binds each name to; none where it :func:`mentions <_mentions>` no such patcher. Where a name read on the way as
    none turns out to reach one, what was read as none is read again."""
    if not _mentions(node.func, owners, sources):
        return False
    while True:
        flips = sources.flips[0]
        found = _reaching(node.func, (), False, owners, own, sources)
        if flips != sources.flips[0]:
            for key in [key for key, value in sources.read.items() if not value]:
                del sources.read[key]
            sources.peeked.clear()
        if found or flips == sources.flips[0]:
            return found


def _reaching(node: ast.AST, rest: tuple[str, ...], held: bool, owners: _Owners, own: str,
              sources: _Sources) -> bool:
    """Whether what ``node`` evaluates to, the chain ``rest`` off it, of attributes and items (:data:`_ITEM`), or what
    may be got off or out of that where ``held``, may be a patcher or ``getattr`` a module of this repository binds:
    through a chain off a name an import binds (:func:`_imports_reach`), off a module an ``import_module`` or
    ``__import__`` call (:func:`_called_module`) or an entry of ``sys.modules`` gives (:func:`_leads`); through each
    value ``sources`` binds a name to, in any scope, read again so, an item of it where it is iterated, unpacked or
    entered; through each arm of a conditional expression, an ``and`` or an ``or``, and the value of a ``:=``; through
    each element of a display or comprehension, and each key and value of a ``dict`` one, for an item of it or where
    ``held``, and what a ``*`` or ``**`` in it unpacks, for an item of that; and through anything a call, a ``lambda``
    or another expression holds (:func:`_within`), as ``next(iter(T))`` is ``T`` and ``get().q`` is ``q`` off what
    ``get`` returns. An attribute of a display is none, as ``(q,).count`` is, as is anything off a string, and a method
    of :data:`_STARTING` off what a call of :mod:`unittest.mock`'s ``patch`` makes, as ``mock.patch.object(m,
    'N').start`` is, where the call mentions no such patcher itself. A relative import, or a module it cannot tell, may
    be one, as may a name it is reading already, followed past :data:`_CHAINED` attributes or items more, as for ``x =
    x.y``, and a name read through :data:`_DEEPEST` others; a name no binding of which :func:`mentions <_mentions>` such
    a patcher, in turn, it reads as none. A name it is reading already, read again with the same chain, is read as none
    so far (:class:`_Sources`)."""
    links: list[str] = []
    while isinstance(node, (ast.Attribute, ast.Subscript)) and _entry(node, owners) is None:
        links.append(_ITEM if isinstance(node, ast.Subscript) else node.attr)  # type: ignore[union-attr]
        node = node.value
    rest = (*reversed(links), *rest)
    if isinstance(node, ast.Name):
        if node.id in owners.paths:
            return any(_imports_reach(path, rest, held, sources) for path in owners.paths[node.id])
        if node.id not in sources.tainted:
            return False
        key = (node.id, rest, held)
        if key in sources.read:
            if key in sources.pending:
                sources.peeked.add(key)
            return sources.read[key]
        if len(sources.pending) > _DEEPEST or any(
                name == node.id and len(rest) > len(chain) + _CHAINED for name, chain, _ in sources.pending):
            return True
        sources.read[key] = False
        sources.pending.add(key)
        found = any(
            _imports_reach(value, rest, held, sources) if isinstance(value, str)
            else _reaching(value, (_ITEM, *rest) if element is True else rest[1:] if element else rest, held, owners,
                           own, sources)
            for value, element in sources.bound.get(node.id, ())
            if not isinstance(element, str) or rest[:1] == (element,) or not rest and held)
        sources.pending.discard(key)
        if found:
            sources.read[key] = True
            if key in sources.peeked:
                sources.flips[0] += 1
        return found
    module = _entry(node, owners)
    if module is None:
        module = _called_module(node, owners.importers, own)
    if module is not None:
        return not module or _leads(module, rest, held)
    if isinstance(node, ast.NamedExpr):
        return _reaching(node.value, rest, held, owners, own, sources)
    if isinstance(node, (ast.IfExp, ast.BoolOp)):
        return any(_reaching(value, rest, held, owners, own, sources)
                   for value in ([node.body, node.orelse] if isinstance(node, ast.IfExp) else node.values))
    if isinstance(node, (ast.Constant, ast.JoinedStr)):
        return False
    if isinstance(node, (ast.Tuple, ast.List, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.GeneratorExp,
                         ast.DictComp)):
        if rest[:1] != (_ITEM,) and not held:
            return False
        if isinstance(node, ast.Dict):
            spread = [value for key, value in zip(node.keys, node.values) if key is None]
            values = [each for key, value in zip(node.keys, node.values) if key is not None for each in (key, value)]
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            spread = [each.value for each in node.elts if isinstance(each, ast.Starred)]
            values = [each for each in node.elts if not isinstance(each, ast.Starred)]
        else:
            spread, values = [], [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
        inner = rest[1:] if rest[:1] == (_ITEM,) else ()
        return (any(_reaching(value, inner, held, owners, own, sources) for value in values)
                or any(_reaching(value, rest if rest[:1] == (_ITEM,) else (), held, owners, own, sources)
                       for value in spread))
    method = _method(node, frozenset({'patch'}), sources.patchers) if isinstance(node, ast.Call) else None
    if (isinstance(node, ast.Call) and not held and len(rest) == 1 and rest[0] in _STARTING
            and method in ('', 'object', 'multiple', 'dict') and not _getting(node, method, owners, sources)):
        return False
    return _within(node, rest, held, owners, own, sources)


def _getting(node: ast.Call, method: str, owners: _Owners, sources: _Sources) -> bool:
    """Whether a method of :data:`_STARTING` off what the call ``node`` of ``patch``, or of its attribute ``method``,
    makes may run what leads to a patcher a module of this repository binds: where the call, anything it is given
    but the owner of ``patch.object`` or ``patch.multiple``, :func:`mentions <_mentions>` one, as ``new_callable``,
    ``spec`` or ``autospec`` may be; or where what it patches is an attribute of a module of this repository, by the
    owner, a name only imports bind, or a string target, that may get one by its module ``__getattr__``
    (:func:`_getattr_bound`)."""
    owner = _argument(node, 0, 'target') if method in ('object', 'multiple') else None
    if _mentions(node.func, owners, sources) or any(
            each is not owner and _mentions(each, owners, sources)
            for each in [*node.args, *(keyword.value for keyword in node.keywords)]):
        return True
    if owner is not None:
        head, _, chain = (_dotted(owner) or '').partition('.')
        return any(found is not None and found[0] is not None and not found[1] and _getattr_bound(found[0])
                   for path in owners.paths.get(head, ())
                   for found in [_repository(tuple(part for part in (*path.split('.'), *chain.split('.')) if part))])
    spelt = _spelt(_argument(node, 0, 'in_dict' if method == 'dict' else 'target'), '\0')
    found = _repository(tuple(spelt.replace(':', '.').split('.'))) if spelt and '\0' not in spelt else None
    return found is not None and found[0] is not None and bool(found[1]) and _getattr_bound(found[0])


@functools.cache
def _getattr_bound(source: pathlib.Path) -> bool:
    """Whether the module of this repository at ``source`` may have a module ``__getattr__`` or another class: it
    cannot be read, binds ``__getattr__`` or imports ``*`` at its top level, may set ``__getattr__`` or
    ``__class__`` on itself (:func:`_self_set`), or writes its namespace any way but giving ``__import__``
    ``globals()`` (:func:`_namespace_written`, :func:`_unglobbed`)."""
    parsed = _parse(source)
    if parsed is None:
        return True
    top = _top_bindings(parsed[1])
    return ('__getattr__' in top or '*' in top or bool(_self_set(source) & {'*', '__getattr__', '__class__'})
            or _namespace_written(_unglobbed(parsed[1])))


def _within(node: ast.AST, rest: tuple[str, ...], held: bool, owners: _Owners, own: str,
            sources: _Sources) -> bool:
    """Whether what ``node``, a call, a ``lambda`` or another expression :func:`_reaching` reads as what may be got
    off or out of anything it holds, evaluates to, the chain ``rest`` off it, or what may be got off or out of that
    where ``held``, may be a patcher or ``getattr`` a module of this repository binds: a name an import binds only,
    an entry of ``sys.modules`` or a module an ``import_module`` or ``__import__`` call gives within it, or a name
    ``sources`` taints, read so by :func:`_reaching`, each with the chain off it within ``node`` (:func:`_climbed`)
    and ``rest`` after that, ``held`` too, since a call may return what it is given and a ``lambda`` its body, and as
    what may be got off or out of that chain."""
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name) and (inner.id in owners.paths or inner.id in sources.tainted):
            chain = _climbed(inner, sources.parents)
            reads = (((*chain, *rest), held), (chain, True))
            if inner.id in owners.paths and any(_imports_reach(path, *read, sources)
                                                for path in owners.paths[inner.id] for read in reads):
                return True
            if inner.id not in owners.paths and any(_reaching(inner, *read, owners, own, sources) for read in reads):
                return True
        elif isinstance(inner, (ast.Subscript, ast.Call)):
            module = _entry(inner, owners) if isinstance(inner, ast.Subscript) else _called_module(
                inner, owners.importers, own)
            if module is not None and not module:
                return True
            if module is not None:
                chain = _climbed(inner, sources.parents)
                if _leads(module, (*chain, *rest), held) or _leads(module, chain, True):
                    return True
    return False


def _imports_reach(path: str, rest: tuple[str, ...], held: bool, sources: _Sources) -> bool:
    """Whether the chain ``rest`` off what an import of the dotted ``path`` binds, or what may be got off or out of
    that where ``held``, may be a patcher a module of this repository binds, as :func:`_leads` reads it: a relative
    import may; read once for each in ``sources``."""
    key = (path, rest, held)
    if key not in sources.imports:
        sources.imports[key] = path.startswith('.') or _leads(tuple(path.split('.')), rest, held)
    return sources.imports[key]


def _leads(parts: tuple[str, ...], rest: tuple[str, ...], held: bool) -> bool:
    """Whether the chain ``rest`` off what the dotted ``parts`` name, or what may be got off or out of that where
    ``held``, may be a patcher a module of this repository binds: the attributes before its first item lead through
    one of this repository (:func:`_repository`) to what :func:`_repository_reaches` cannot tell from one, an item
    and all after it read as what may be got out of what they lead to, which a module itself holds none of."""
    head = rest.index(_ITEM) if _ITEM in rest else len(rest)
    found = _repository((*parts, *rest[:head]))
    return found is not None and _repository_reaches(found, held or head < len(rest))


def _sources(tree: ast.Module, owners: _Owners, patchers: dict[str, frozenset[str]]) -> _Sources:
    """What each name ``tree``, whose :class:`_Owners` are ``owners`` and which calls ``patch`` by ``patchers``, binds,
    in any scope, is bound to, for :func:`_reaching`: the value of an assignment, a ``:=`` or an annotated one, element
    by element where a tuple or list is unpacked from one as long, else as an item of it (``True``), as for an augmented
    assignment, the iterable of a ``for`` loop or a comprehension, and what a ``with`` enters; for the name of a
    ``def``, as what a call of it gives, the value each ``return`` gives and a tuple of those each ``yield`` gives and
    each ``yield from`` unpacks (:func:`_gives`); and the dotted name an import binds it to, ``.`` led for a relative
    one. A name bound any other way, as a parameter, is bound to nothing here. A name is tainted where a binding of it
    :func:`mentions <_mentions>` what may lead to a patcher a module of this repository binds, through a tainted name
    too, or imports from one (:func:`_tainting`), but for a name only imports bind, which :func:`_reaching` reads with
    the chain off it."""
    found: dict[str, list[tuple[ast.expr | str, bool]]] = {}

    def bind(target: ast.AST, value: ast.expr, element: bool) -> None:
        if isinstance(target, ast.Name):
            found.setdefault(target.id, []).append((value, element))
        elif isinstance(target, ast.Starred):
            bind(target.value, value, True)
        elif isinstance(target, (ast.Tuple, ast.List)):
            paired = (isinstance(value, (ast.Tuple, ast.List)) and len(target.elts) == len(value.elts)
                      and not any(isinstance(each, ast.Starred) for each in (*target.elts, *value.elts)))
            for at, each in enumerate(target.elts):
                bind(each, value.elts[at] if paired else value, element or not paired)  # type: ignore[attr-defined]

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                bind(target, node.value, False)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            bind(node.target, node.value, False)
        elif isinstance(node, ast.AugAssign):
            bind(node.target, node.value, True)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            bind(node.target, node.iter, True)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    bind(item.optional_vars, item.context_expr, True)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.setdefault(node.name, []).extend((value, False) for value in _gives(node))
        elif isinstance(node, ast.ClassDef):
            found.setdefault(node.name, []).extend((base, False) for base in node.bases)
            for name, values in _top_bindings(node).items():
                found[node.name].extend(
                    (given, name) for value in values for given in (
                        [value] if isinstance(value, ast.expr) else _gives(value)
                        if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)) else []))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.partition('.')[0]
                found.setdefault(alias.asname or top, []).append((alias.name if alias.asname else top, False))
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                found.setdefault(alias.asname or alias.name, []).append(
                    ('.' * node.level + '.'.join(part for part in (node.module, alias.name) if part), False))
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    sources = _Sources(found, set(), parents, {}, {}, set(), set(), [0], patchers)
    while True:
        more = {name for name, values in found.items()
                if name not in sources.tainted and name not in owners.paths and any(
                    _tainting(value) if isinstance(value, str) else _mentions(value, owners, sources)
                    for value, _ in values)}
        if not more:
            return sources
        sources.tainted.update(more)


def _gives(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.expr]:
    """What a call of the ``def`` ``node`` may give, as :func:`_sources` reads it: the value of each ``return``, and
    a tuple of the value of each ``yield`` and, unpacked, of each ``yield from``, none in a scope within it."""
    returned: list[ast.expr] = []
    yielded: list[ast.expr] = []
    todo: list[ast.AST] = list(node.body)
    while todo:
        each = todo.pop()
        if isinstance(each, (ast.Return, ast.Yield, ast.YieldFrom)) and each.value is not None:
            if isinstance(each, ast.Return):
                returned.append(each.value)
            else:
                yielded.append(ast.Starred(each.value, ast.Load()) if isinstance(each, ast.YieldFrom) else each.value)
        todo.extend(child for child in ast.iter_child_nodes(each) if not isinstance(
            child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)))
    return [*returned, *([ast.Tuple(yielded, ast.Load())] if yielded else [])]


def _tainting(path: str) -> bool:
    """Whether an import of the dotted ``path`` may bind what reaches a module of this repository: a relative one, or
    one whose first part names one (:func:`_repository`)."""
    return path.startswith('.') or _repository((path.partition('.')[0],)) is not None


def _mentions(node: ast.AST, owners: _Owners, sources: _Sources) -> bool:
    """Whether anything within ``node`` may lead to a patcher a module of this repository binds, followed on or not:
    a name ``sources`` taints; or what an import binds only, an entry of ``sys.modules`` (:func:`_entry`) or a module
    an ``import_module`` or ``__import__`` call gives (:func:`_called_module`), with the chain off it
    (:func:`_climbed`), as :func:`_off` reads it, a module it cannot tell and a relative import too."""
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name):
            if inner.id in sources.tainted:
                return True
            chain = _climbed(inner, sources.parents)
            if any(path.startswith('.') or _off(tuple(path.split('.')), chain)
                   for path in owners.paths.get(inner.id, ())):
                return True
        elif isinstance(inner, (ast.Subscript, ast.Call)):
            module = _entry(inner, owners) if isinstance(inner, ast.Subscript) else _called_module(
                inner, owners.importers, '')
            if module is not None and (not module or _off(module, _climbed(inner, sources.parents))):
                return True
    return False


def _off(parts: tuple[str, ...], chain: tuple[str, ...]) -> bool:
    """Whether the chain ``chain`` off what the dotted ``parts`` name, followed on or not, may lead to a patcher a
    module of this repository binds: where it takes an item, what may be got out of what the attributes before it
    lead to (:func:`_leads`); else what they lead to or anything off or out of that, past each module on the way
    (:func:`_chain_ends`), as :func:`_repository_reaches` reads it, a module itself where it may bind one
    (:func:`_patcher_free`), a name every binding of which imports one so, a package and one it cannot read."""
    if _ITEM in chain:
        return _leads(parts, chain, True)
    found = _repository((*parts, *chain))
    for source, rest in _chain_ends(found, frozenset()) if found is not None else ():
        if source is None or not rest and (source.name == '__init__.py' or not _patcher_free(source)):
            return True
        if rest and (len(rest) == 1 and _patcher_free(source, rest[0]) and any(
                _off(module, ()) for module in _imported_modules(source, rest[0]))
                or _repository_reaches((source, rest), False) or _repository_reaches((source, rest), True)):
            return True
    return False


def _climbed(node: ast.AST, parents: dict[int, ast.AST]) -> tuple[str, ...]:
    """The chain off ``node`` that ``parents`` holds it in, of attributes and items (:data:`_ITEM`), as
    :func:`_reaching` reads such a chain."""
    chain: list[str] = []
    parent = parents.get(id(node))
    while isinstance(parent, (ast.Attribute, ast.Subscript)) and parent.value is node:
        chain.append(_ITEM if isinstance(parent, ast.Subscript) else parent.attr)
        node, parent = parent, parents.get(id(parent))
    return tuple(chain)


def _entry(node: ast.AST, owners: _Owners) -> tuple[str, ...] | None:
    """The dotted name of the entry of ``sys.modules`` the subscript ``node`` reads, off ``sys`` or a name of
    :attr:`_Owners.tables`, ``()`` for a key it cannot spell; :data:`None` for anything else, and for a key built of
    ``__name__``, which the module itself is read as."""
    table = node.value if isinstance(node, ast.Subscript) else None
    if not (isinstance(table, ast.Attribute) and table.attr == 'modules' and isinstance(table.value, ast.Name)
            and set(owners.paths.get(table.value.id, ())) == {'sys'}
            or isinstance(table, ast.Name) and table.id in owners.tables):
        return None
    named = _spelt(node.slice, '\0')  # type: ignore[union-attr]
    return () if named is None else None if '\0' in named else tuple(named.split('.'))


def _called_module(node: ast.AST, importers: dict[str, frozenset[str]], own: str) -> tuple[str, ...] | None:
    """The dotted name of the module the call ``node`` of one of :data:`_IMPORTERS`, as an attribute or by a name
    of ``importers``, returns: the one it is given, as :func:`_spelt` spells it with ``own`` for ``__name__``, or,
    for ``__import__`` given no ``fromlist`` or a false constant, its first part; ``()`` where it cannot tell, as for
    a relative name or level, or a ``fromlist`` it cannot read or an empty display; :data:`None` for anything
    else."""
    if not (isinstance(node, ast.Call) and _pins.referenced(node.func, _IMPORTERS, importers)):
        return None
    given = node.args[0] if node.args else next((keyword.value for keyword in node.keywords if keyword.arg == 'name'),
                                                None)
    named = None if given is None or isinstance(given, ast.Starred) else _spelt(given, own)
    if not named or named.startswith('.'):
        return ()
    parts = tuple(named.split('.'))
    if '__import__' not in _pins.referenced(node.func, _IMPORTERS, importers):
        return parts
    if any(isinstance(arg, ast.Starred) for arg in node.args) or any(keyword.arg is None for keyword in node.keywords):
        return ()
    level = node.args[4] if len(node.args) > 4 else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'level'), None)
    listed = node.args[3] if len(node.args) > 3 else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'fromlist'), None)
    if level is not None and not (isinstance(level, ast.Constant) and level.value == 0):
        return ()
    if listed is None or isinstance(listed, ast.Constant) and not listed.value:
        return parts[:1]
    return parts if isinstance(listed, (ast.List, ast.Tuple, ast.Set)) and listed.elts else ()


def _repository_reaches(found: tuple[pathlib.Path | None, tuple[str, ...]], held: bool) -> bool:
    """Whether what the attributes ``found[1]`` of the module of this repository at ``found[0]`` lead to, or an
    element of it where ``held``, may be a patcher, as :func:`_value_reaches` reads it past each module an import
    on the way binds (:func:`_chain_ends`). A module, a ``def`` or ``class`` called, and, for an attribute or
    element of it, a name every binding of which is a ``def`` or what a call there returns, are not read, as what
    a function of another module does is not; an attribute of a name bound only to a ``class`` is."""
    for source, rest in _chain_ends(found, frozenset()):
        if not rest:
            continue
        if source is None:
            return True
        defined, made, classes = _def_names(source)
        if rest[0] in (made if len(rest) > 1 or held else defined) and not (len(rest) > 1 and rest[0] in classes):
            continue
        if _value_reaches(source, rest, frozenset()):
            return True
    return False


def _chain_ends(found: tuple[pathlib.Path | None, tuple[str, ...]],
                seen: frozenset[tuple[pathlib.Path, str | None]],
                ) -> list[tuple[pathlib.Path | None, tuple[str, ...]]]:
    """Where the attributes ``found[1]`` of the module of this repository at ``found[0]`` lead, past each name on
    the way that is :func:`free of a patcher <_patcher_free>` and every binding of which imports a module of this
    repository (:func:`_imported_modules`), or is another name of the module (:func:`_aliases`), as ``o.third.q``
    leads to ``q`` of ``tests.third`` where the module ``o`` names imports ``from tests import third``, or binds
    ``third = t`` after ``import tests.third as t``."""
    source, rest = found
    if source is None or len(rest) < 2 or (source, rest[0]) in seen or not _patcher_free(source, rest[0], seen):
        return [found]
    modules = _imported_modules(source, rest[0])
    if modules:
        return [end for module in modules
                for end in _chain_ends(_repository((*module, *rest[1:])) or (None, rest[1:]), seen)]
    aliases = _aliases(source, rest[0])
    if aliases:
        return [end for alias in aliases
                for end in _chain_ends((source, (alias, *rest[1:])), seen | {(source, rest[0])})]
    return [found, *(end for there, names in _imported_from(source, rest[0])
                     for end in _chain_ends((there, (*names, *rest[1:])), seen | {(source, rest[0])}))]


def _imported_from(source: pathlib.Path, name: str) -> list[tuple[pathlib.Path, tuple[str, ...]]]:
    """Where the module of this repository at ``source`` may get ``name`` from another of this repository by a
    ``from`` import binding it, as the source of that module and the attributes of it the import names, as
    ``from tests.helper import t`` gets ``t`` of ``tests.helper``, and by a star import of one, as its ``name``."""
    parsed = _parse(source)
    top = _top_bindings(parsed[1]) if parsed is not None else {}
    found: list[tuple[pathlib.Path, tuple[str, ...]]] = []
    for binding in [*top.get(name, []), *top.get('*', [])]:
        if not isinstance(binding, ast.ImportFrom) or binding.level or not binding.module:
            continue
        for entry in binding.names:
            if entry.name == '*':
                there = _repository(tuple(binding.module.split('.')))
                if there is not None and there[0] is not None and not there[1]:
                    found.append((there[0], (name,)))
            elif (entry.asname or entry.name) == name:
                there = _repository((*binding.module.split('.'), entry.name))
                if there is not None and there[0] is not None and there[1]:
                    found.append((there[0], there[1]))
    return found


def _aliases(source: pathlib.Path, name: str) -> tuple[str, ...]:
    """The names of the module of this repository at ``source`` that it binds ``name`` to, where every binding of
    it at its top level is another name, as ``t = third`` is, and it imports no ``*``; none otherwise."""
    parsed = _parse(source)
    top = _top_bindings(parsed[1]) if parsed is not None else {}
    bindings = top.get(name, []) if '*' not in top else []
    return tuple(binding.id for binding in bindings) if bindings and all(
        isinstance(binding, ast.Name) for binding in bindings) else ()


def _bound_module(node: ast.AST, tree: ast.Module) -> tuple[str, ...]:
    """The dotted name of the module of this repository a call ``node`` in ``tree`` of one of :data:`_IMPORTERS`
    returns, as :func:`_called_module` reads it, ``()`` for anything else."""
    module = _called_module(node, _call_aliases(tree, _IMPORTERS), '')
    found = _repository(module) if module else None
    return module if found is not None and not found[1] else ()  # type: ignore[return-value]


def _imported_modules(source: pathlib.Path, name: str) -> tuple[tuple[str, ...], ...]:
    """The dotted names of the modules of this repository the module at ``source`` binds ``name`` to, where an
    absolute ``import`` or ``from`` import of one, or a value :func:`_bound_module` reads as one, is every binding
    of it at its top level, and it imports no ``*``; none otherwise."""
    parsed = _parse(source)
    top = _top_bindings(parsed[1]) if parsed is not None else {}
    modules: list[tuple[str, ...]] = []
    for binding in top.get(name, []) if '*' not in top else []:
        if parsed is not None and _bound_module(binding, parsed[1]):
            module = _bound_module(binding, parsed[1])
        elif isinstance(binding, ast.Import):
            entry = next(entry for entry in binding.names if (entry.asname or entry.name.partition('.')[0]) == name)
            module = tuple(entry.name.split('.') if entry.asname else [entry.name.partition('.')[0]])
        elif isinstance(binding, ast.ImportFrom) and not binding.level and binding.module:
            entry = next(entry for entry in binding.names if (entry.asname or entry.name) == name)
            module = (*binding.module.split('.'), entry.name)
        else:
            return ()
        found = _repository(module)
        if found is None or found[1]:
            return ()
        modules.append(module)
    return tuple(modules)


def _value_reaches(source: pathlib.Path, rest: tuple[str, ...],
                   seen: frozenset[tuple[pathlib.Path, str | None]]) -> bool:
    """Whether what the attributes ``rest`` of the module of this repository at ``source`` lead to may be a
    patcher: where the name ``rest[0]`` is not :func:`free of one <_patcher_free>`, as ``q = mock.patch.object``,
    ``g = getattr`` and ``T = (mock.patch.object,)`` are not, nor is a name of a module calling ``setattr``; and,
    past a name bound only to a ``class``, where what the class body binds the next name to may be
    (:func:`_class_reaches`), as ``q = staticmethod(...)`` may, or the module sets an attribute of that name
    anywhere. What a class inherits is not read."""
    if (source, rest[0]) in seen or not _patcher_free(source, rest[0], seen):
        return True
    parsed = _parse(source)
    if len(rest) == 1 or parsed is None:
        return False
    tree = parsed[1]
    top = _top_bindings(tree)
    classes = top.get(rest[0], [])
    if not classes or not all(isinstance(binding, ast.ClassDef) for binding in classes):
        return False
    return any(isinstance(node, ast.Attribute) and node.attr == rest[1] and not isinstance(node.ctx, ast.Load)
               for node in ast.walk(tree)) or any(
        isinstance(binding, ast.ClassDef) and _class_reaches(binding, rest[1:], source, top, seen | {(source, rest[0])})
        for binding in classes)


def _class_reaches(node: ast.ClassDef, rest: tuple[str, ...], source: pathlib.Path,
                   top: dict[str, list[ast.AST]], seen: frozenset[tuple[pathlib.Path, str | None]],
                   read: frozenset[str] = frozenset()) -> bool:
    """Whether what the body of the ``class`` ``node`` of the module at ``source``, which binds ``top`` at its top
    level, binds ``rest[0]`` to, then the rest off it, may be a patcher: a class with decorators may; a value that
    :func:`reaches one <_reaches_free>` may, or that reads a name the body binds to what may, as ``a =
    mock.patch.object`` then ``q = a``, as does any binding but a ``def``, a ``class`` or a value; through a nested
    ``class``, what its body binds the next name to; and through another name, what the rest lead to off it, in the
    body or, as :func:`_value_reaches` reads it, in the module. A name the body does not bind, as one the class
    inherits, is not read, nor is one ``read`` holds, which is being read already."""
    if node.decorator_list:
        return True
    body = _top_bindings(node)
    read = read | {rest[0]}
    for binding in body.get(rest[0], []):
        if isinstance(binding, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(binding, ast.ClassDef):
            if len(rest) > 1 and _class_reaches(binding, rest[1:], source, top, seen):
                return True
            continue
        if not isinstance(binding, ast.expr) or not _reaches_free(binding, source, '', top, seen):
            return True
        if isinstance(binding, ast.Name) and len(rest) > 1 and binding.id not in body and any(
                end[1] and (end[0] is None or _value_reaches(end[0], end[1], seen))
                for end in _chain_ends((source, (binding.id, *rest[1:])), seen)):
            return True
        if any(isinstance(name, ast.Name) and name.id in body and name.id not in read and _class_reaches(
                node, (name.id, *rest[1:]) if name is binding else (name.id,), source, top, seen, read)
               for name in ast.walk(binding)):
            return True
    return False


@functools.cache
def _def_names(source: pathlib.Path) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """The names the module of this repository at ``source`` binds at its top level only to a ``def`` or
    ``class``, those it binds only to one or to what a call returns, but a call of one of :data:`_IMPORTERS` that
    may return a module of this repository (:func:`_foreign_call`), one, by any name, of what gets an object by a
    name it is given (:data:`_FETCHING`, :data:`_FETCHERS`) but those, as ``pydoc.locate('unittest.mock.patch')`` is,
    and a call of :mod:`unittest.mock`'s ``patch`` or an attribute of it that may patch a module of this repository
    (:func:`_patching_repository`), as ``P = mock.patch('tests.t.N', 'yaml')`` does, whose ``start`` patches, and
    those it binds only to a ``class``, as :func:`_repository_reaches` reads them; none where it cannot be read."""
    parsed = _parse(source)
    top = {} if parsed is None else _top_bindings(parsed[1])
    importers = {} if parsed is None else _call_aliases(parsed[1], _IMPORTERS)
    fetching = (_FETCHING | _FETCHERS) - _IMPORTERS
    fetchers = {} if parsed is None else _call_aliases(parsed[1], fetching)
    patchers = {} if parsed is None else _call_aliases(parsed[1], frozenset({'patch'}))
    defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return (frozenset(name for name, bound in top.items() if bound and all(isinstance(each, defs) for each in bound)),
            frozenset(name for name, bound in top.items() if bound and all(
                isinstance(each, defs) or isinstance(each, ast.Call) and _foreign_call(each, importers)
                and not _pins.referenced(each.func, fetching, fetchers)
                and not (parsed is not None and _patching_repository(each, parsed[1], patchers)) for each in bound)),
            frozenset(name for name, bound in top.items()
                      if bound and all(isinstance(each, ast.ClassDef) for each in bound)))


def _patching_repository(node: ast.Call, tree: ast.Module, patchers: dict[str, frozenset[str]]) -> bool:
    """Whether the call ``node`` in ``tree``, which calls ``patch`` by ``patchers``, is one of :mod:`unittest.mock`'s
    ``patch`` or of an attribute of it that may patch a module of this repository: given ``*`` or ``**``; a string
    target, or ``patch.dict`` a string, it cannot spell or whose first part names a module of this repository
    (:func:`_repository`); or an owner, or any ``in_dict`` but a string, other than a chain holding what an import
    of a module outside this repository binds (:func:`_imported_outside`), as ``mock.patch.object(os, 'sep', '/')``
    is."""
    method = _method(node, frozenset({'patch'}), patchers)
    if method is None:
        return False
    if any(isinstance(arg, ast.Starred) for arg in node.args) or any(keyword.arg is None for keyword in node.keywords):
        return True
    target = _argument(node, 0, 'in_dict' if method == 'dict' else 'target')
    if method in ('', 'dict') and (method == '' or isinstance(target, (ast.Constant, ast.JoinedStr, ast.BinOp))):
        spelt = _spelt(target, '\0')
        return spelt is None or '\0' in spelt or _repository((spelt.replace(':', '.').partition('.')[0],)) is not None
    return not _imported_outside(_dotted(target), tree)


def _imported_outside(dotted: str | None, tree: ast.Module) -> bool:
    """Whether the dotted chain ``dotted`` holds what an import of a module outside this repository binds: off a
    name ``tree`` binds, in any scope, only by such imports, where ``tree`` imports ``*`` nowhere, which may bind it
    to anything, and, for a chain, gives that name bare to nothing, as ``mock.patch.object(os, 't', m)`` and
    ``setattr(os, 't', m)`` do, nor sets anything off it by a store, a ``del`` or its ``__dict__``, as
    ``os.t = sys.modules[...]`` does."""
    head, _, rest = (dotted or '').partition('.')
    paths = _paths_of(head, tree) if head else None
    if (paths is None or any(not path or _repository((path.partition('.')[0],)) is not None for path in paths)
            or any(isinstance(node, ast.ImportFrom) and any(alias.name == '*' for alias in node.names)
                   for node in ast.walk(tree))):
        return False
    if not rest:
        return True
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == head and not isinstance(parents.get(id(node)), ast.Attribute):
            return False
        if (isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load)
                and isinstance(_chained(node), ast.Name) and _chained(node).id == head  # type: ignore[union-attr]
                or isinstance(node, ast.Attribute) and node.attr == '__dict__' and isinstance(_chained(node), ast.Name)
                and _chained(node).id == head):  # type: ignore[union-attr]
            return False
    return True


def _foreign_call(node: ast.Call, importers: dict[str, frozenset[str]]) -> bool:
    """Whether the call ``node`` is no call of one of :data:`_IMPORTERS` that may return a module of this
    repository: none, or one :func:`_called_module` reads as returning what is no module of it."""
    module = _called_module(node, importers, '')
    return module is None or bool(module) and _repository(module) is None


def _unpatching(node: ast.AST | None, name: object, owners: _Owners, own: str) -> bool:
    """Whether the attribute ``name`` off ``node`` is no patcher, as :func:`_repository_name` reads it: ``node``
    a dotted chain off a name only imports bind, each import a module of this repository with the chain."""
    head, _, rest = (_dotted(node) or '').partition('.')
    return head in owners.paths and all(_repository_name('.'.join(part for part in (path, rest) if part), name,
                                                         owners, own) for path in owners.paths[head])


def _dict_reaches(node: ast.AST | None, own: str, owners: _Owners,
                  bound: dict[str, tuple[ast.expr | None, ...]]) -> bool:
    """Whether the ``in_dict`` ``node`` given ``patch.dict`` may be the namespace of the module itself.
    ``globals()`` and ``locals()`` are, and a ``__dict__``, or what ``vars`` gives, of what is not :func:`foreign
    <_foreign>`. ``sys.modules`` itself is not, nor a name bound only to a new dict (:attr:`_Owners.dicts`), nor a
    string :func:`spelt <_spelt>` from constants, or a name every binding of which binds one, that names what
    :func:`_target` tells from the module. Anything else is unless it is foreign."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _NAMESPACE_WRITERS:
        return not node.args or not _foreign(node.args[0], own, owners)
    if isinstance(node, ast.Attribute) and node.attr == '__dict__':
        return not _foreign(node.value, own, owners)
    if (isinstance(node, ast.Attribute) and node.attr == 'modules' and isinstance(node.value, ast.Name)
            and set(owners.paths.get(node.value.id, ())) == {'sys'}
            or isinstance(node, ast.Name) and node.id in owners.tables | owners.dicts):
        return False
    strings = list(bound.get(node.id, ())) if isinstance(node, ast.Name) else [node]
    if strings and all(isinstance(value, ast.Constant) and isinstance(value.value, str)
                       or value is not None and _stringy(value) for value in strings):
        spelt = [_spelt(value, own) for value in strings]
        return any(text is None or not _target(text, own, owners) for text in spelt)
    return not _foreign(node, own, owners)


def _patched(tree: ast.Module, own: str) -> frozenset[str]:
    """The names of the module itself, ``own`` the last part of its name, that ``tree`` patches through
    :mod:`unittest.mock`, ``*`` standing for any: the attribute ``patch.object`` is given with :func:`the module
    <_the_module>`, each keyword ``patch.multiple`` is given with it or a string naming it, and the last part of a
    string ``patch`` is given whose rest, a ``:`` read as a ``.``, names it, called, entered or decorating alike, a
    string :func:`spelt <_spelt>` with ``__name__`` too, or names an entry of ``sys.modules`` it may set
    (:attr:`_Owners.written`). A target ``patch`` is given that cannot be spelt, one given through ``*`` or ``**`` to
    any of them, and ``patch`` reached any way but a call or an import of it, as through a list, an assignment or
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
    that does not read, as ``operator.attrgetter`` and ``operator.methodcaller`` too, or given its object or name
    through ``*`` or ``**``, it patches any name, as does a getter it does not read, as ``__getattribute__``,
    ``inspect.getattr_static``, ``inspect.getmembers`` and ``inspect.getmembers_static``, reached at all, and
    ``pkgutil.resolve_name`` or ``pydoc.locate`` reached so it may get a patcher (:func:`_getattr_loose`)."""
    patch = frozenset({'patch'})
    tree = _getattrs(copy.deepcopy(tree))
    loose = _getattr_loose(tree)
    owners, patchers = _context(tree, own)
    bound = _name_bindings(tree)
    sources = _sources(tree, owners, patchers)
    modules, tables, importers = owners.modules, owners.tables, owners.importers

    patched: set[str] = {'*'} if loose or any(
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
        or isinstance(node, ast.Call) and _repository_call(node, owners, own, sources)
        for node in ast.walk(tree)) else set()
    called: set[int] = set()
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


#: The most copies :func:`_unrolled` reads a module as, one for each choice of a string for each loop it unrolls.
_UNROLLED = 64


def _unrolled(tree: ast.Module) -> tuple[list[ast.Module], frozenset[str]]:
    """Copies of ``tree``, one for each choice of a string for each loop :func:`_loops` reads whose name is given
    ``getattr``, as :func:`_getattrs` spells one, in which each read of the name it finds holds the string chosen, so
    that each is read as the constant is; and the names so spelt. ``[tree]`` and none where there is no such loop, or
    the choices number more than :data:`_UNROLLED`."""
    loops = _loops(tree)
    if loops:
        given = {node.args[1].id for node in ast.walk(_getattrs(copy.deepcopy(tree)))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
                 and len(node.args) > 1 and isinstance(node.args[1], ast.Name)}
        loops = [(name, strings, reads) for name, strings, reads in loops if name in given]
    choices = 1
    for _, strings, _ in loops:
        choices *= len(strings)
    if not loops or choices > _UNROLLED:
        return [tree], frozenset()
    index = {id(node): at for at, node in enumerate(ast.walk(tree))}
    copies: list[ast.Module] = []
    for chosen in itertools.product(*(strings for _, strings, _ in loops)):
        copied = copy.deepcopy(tree)
        nodes = list(ast.walk(copied))
        copies.append(_Spelt({id(nodes[index[id(read)]]): string for string, (_, _, reads) in zip(chosen, loops)
                              for read in reads}).visit(copied))
    return copies, frozenset(name for name, _, _ in loops)


def _loops(tree: ast.Module) -> list[tuple[str, tuple[str, ...], list[ast.Name]]]:
    """Each ``for`` loop of ``tree`` binding a name over a tuple or list display of strings :func:`spelt <_spelt>` but
    of ``__name__``, none of them, that loop its one binding in its scope, the ``def`` around it or the module, no
    ``class`` body between, where ``tree`` names it in no ``global`` or ``nonlocal`` and stores or deletes no attribute
    of its name on anything: the name, the strings, and each read of it in the loop's body or ``else``, but in a
    ``def``, ``lambda`` or ``class`` there. A name a ``def`` in the scope binds too, or an assignment, a ``:=``, an
    augmented assignment or a ``del``, is no such loop's."""
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
    declared = {name for node in ast.walk(tree) if isinstance(node, (ast.Global, ast.Nonlocal)) for name in node.names}
    stored = {node.attr for node in ast.walk(tree)
              if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)}
    found: list[tuple[str, tuple[str, ...], list[ast.Name]]] = []
    for loop in ast.walk(tree):
        if not (isinstance(loop, ast.For) and isinstance(loop.target, ast.Name)
                and isinstance(loop.iter, (ast.Tuple, ast.List)) and loop.iter.elts):
            continue
        name, scope = loop.target.id, parents.get(id(loop))
        while scope is not None and not isinstance(scope, scopes):
            scope = parents.get(id(scope))
        strings = [_spelt(item, '\0') for item in loop.iter.elts]
        if (isinstance(scope, ast.ClassDef) or name in declared or name in stored
                or len(_name_bindings(tree if scope is None else scope).get(name, ())) != 1
                or any(string is None or '\0' in string for string in strings)):
            continue
        reads: list[ast.Name] = []
        todo: list[ast.AST] = [*loop.body, *loop.orelse]
        while todo:
            node = todo.pop()
            if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load):
                reads.append(node)
            elif not isinstance(node, scopes):
                todo.extend(ast.iter_child_nodes(node))
        found.append((name, tuple(sorted(set(strings))), reads))  # type: ignore[arg-type]
    return found


class _Spelt(ast.NodeTransformer):
    """What :func:`_unrolled` spells the reads of a loop's name in a copy of a module with."""

    def __init__(self, spelt: dict[int, str]) -> None:
        self.spelt = spelt

    def visit_Name(self, node: ast.Name) -> ast.AST:  # noqa: N802
        """``node``, or the string it is spelt as."""
        string = self.spelt.get(id(node))
        return node if string is None else ast.copy_location(ast.Constant(value=string), node)


def _around(tree: ast.Module) -> dict[int, frozenset[str]]:
    """Each ``def`` and ``class`` of ``tree``, by ``id``, and the names bound in the scopes around it short of the
    module: a ``class`` body's, as its methods' decorators read them, and a function's, its parameters too."""
    found: dict[int, frozenset[str]] = {}
    todo: list[tuple[ast.AST, frozenset[str]]] = [(statement, frozenset()) for statement in tree.body]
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


def _scan(tree: ast.Module, own: str) -> _Module:
    """What the gates of ``tree``, the module ``own`` is the last part of the name of, are read through, as
    :func:`_scanned` reads it, once per tree, name and :data:`ROOT` until :data:`_SCANS` is cleared. :func:`_parse`
    gives one tree for one source, and the other modules under a root, which a scan reads too, are taken not to
    change until then: ``fresh`` in :mod:`tests.project.test_dependency_gates` clears the scans at every root but
    the repository's, which no test writes, around each test that doctors an input, and swaps this module's
    lru-cached readers for empty ones until that test ends, so the repository's scan is neither read nor replaced
    there (JarryShaw/PyPCAPKit#4418)."""
    read = _SCANS.setdefault(tree, {})
    key = (own, ROOT)
    found = read.get(key)
    if found is None:
        found = read[key] = _scanned(tree, own)
    return found


def _scanned(tree: ast.Module, own: str) -> _Module:
    """What the gates of ``tree``, the module ``own`` is the last part of the name of, are read through.

    A module-level name holds what :func:`_scope_strings` reads of its one binding, where it is :attr:`settled
    <_Module.settled>`. A helper is a ``def`` without decorators, or a ``lambda`` a plain assignment binds, at the
    top of the module, where that is the name's one binding there and it is settled; any other ``def``, ``class``
    or ``lambda`` a module-level name is bound to maps to :data:`None`.

    Where :func:`_patched` reads the module as patching any name, it is read instead as each copy :func:`_unrolled`
    spells a loop's strings in, as the union of what each patches, any where one reaches a namespace
    (:func:`_namespace_written`) or patches a name so spelt.

    """
    bindings = _bindings(tree.body)
    rebound = {node.attr for node in ast.walk(tree)
               if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)}
    others = _others_set(tree, own)
    patched = _patched(tree, own) | others
    whole = '*' in bindings or _namespace_written(tree)
    if '*' in patched and not whole:
        copies, spelt = _unrolled(tree)
        if spelt:
            readings = [(_patched(copied, own), _namespace_written(copied)) for copied in copies]
            patched = frozenset().union(others, *(found for found, _ in readings))
            whole = any(written for _, written in readings) or bool(spelt & patched)
    reset = {*rebound, *patched, *(bindings if '*' in patched else ())}  # but what only a namespace may rebind
    if '*' in bindings:  # a star import may bind any name a probe is called through (#562)
        reset.update(bindings)
    stuck = frozenset(name for name, bound in bindings.items() if len(bound) == 1 and name not in reset)
    if whole or '*' in patched:
        rebound.update(bindings)
    rebound.update(patched)
    settled = frozenset(name for name, bound in bindings.items() if len(bound) == 1 and name not in rebound)
    names = _scope_strings(bindings, {}, unsettled=set(bindings) - settled)

    top = {id(statement) for statement in tree.body if isinstance(statement, ast.FunctionDef)}
    top.update(id(target) for statement in tree.body if isinstance(statement, (ast.Assign, ast.AnnAssign))
               for target in (statement.targets if isinstance(statement, ast.Assign) else [statement.target]))
    helpers: dict[str, _Helper | None] = {}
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
    return _Module(names, helpers, _call_aliases(tree, _PROBES), settled, _around(tree), _call_aliases(tree, _SKIPS),
                   _probe_names(tree, own, frozenset(bindings), stuck, reset))


def _defaults(spec: ast.arguments, names: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    """Each defaulted parameter of ``spec``, and what its default holds, read through ``names``."""
    positional = [*spec.posonlyargs, *spec.args]
    pairs = [*zip(positional[len(positional) - len(spec.defaults):], spec.defaults),
             *((parameter, default) for parameter, default in zip(spec.kwonlyargs, spec.kw_defaults)
               if default is not None)]
    return {parameter.arg: _value(default, names) for parameter, default in pairs}


def _shadowed(helpers: dict[str, _Helper | None], names: Iterable[str]) -> dict[str, _Helper | None]:
    """``helpers``, each a scope binds a name of its own over mapped to :data:`None`, since a call of that name
    calls what the scope binds, which this scan does not follow."""
    names = frozenset(names)
    return {name: None if name in names else helper for name, helper in helpers.items()}


def _bound(target: ast.expr, iterable: ast.expr,
           names: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    """``names`` with a comprehension's variables bound: a plain name to each string of what it runs over, the
    names of a target it unpacks into to nothing."""
    scope = {**names, **{name.id: () for name in ast.walk(target) if isinstance(name, ast.Name)}}
    if isinstance(target, ast.Name):
        scope[target.id] = _string_sequence(iterable, names)
    return scope


def _strings(node: ast.expr, names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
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


def _value(node: ast.expr, names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """What binding a name to ``node`` makes it hold: a tuple of strings as a :class:`_Sequence`, what a name
    holds, else the :func:`strings <_strings>` of it. A list holds nothing, since it may change after."""
    if isinstance(node, ast.Tuple):
        return _Sequence(_elements(node, names))
    if isinstance(node, ast.Name):
        return names.get(node.id, ())
    return _strings(node, names)


def _elements(node: ast.Tuple | ast.List, names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """The strings of a tuple or list literal, an element it cannot read as :data:`_UNREAD`."""
    return tuple(name for element in node.elts for name in _strings(element, names) or (_UNREAD,))


def _string_sequence(node: ast.expr, names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """The strings a loop over ``node`` runs a name through: the :func:`elements <_elements>` of a tuple or list
    literal, or of the tuple a name holds; nothing for anything else, a string among them."""
    if isinstance(node, (ast.Tuple, ast.List)):
        return _elements(node, names)
    held = names.get(node.id, ()) if isinstance(node, ast.Name) else ()
    return tuple(held) if isinstance(held, _Sequence) else ()


def _string_args(node: ast.Call, names: dict[str, tuple[str, ...]]) -> Iterator[str]:
    """String arguments of ``node`` passed by position, a name resolved through ``names``."""
    for arg in node.args:
        yield from _strings(arg, names)


def _probed_names(node: ast.Call, names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    """The modules a probe asks for, passed first or as ``name=``, never its ``package``; :data:`_UNREAD` where
    that cannot be read, as through a ``*``."""
    module = node.args[0] if node.args else next(
        (keyword.value for keyword in node.keywords if keyword.arg == 'name'), None)
    return (() if module is None else _strings(module, names)) or (_UNREAD,)


def _parameters(helper: _Helper, call: ast.Call,
                names: dict[str, tuple[str, ...]]) -> dict[str, tuple[str, ...]]:
    """What each parameter of ``helper`` holds where ``call`` calls it: the :func:`value <_value>` of the argument
    passed to it by position or by keyword, read in the caller's ``names``, else its :attr:`~_Helper.defaults`
    entry. A ``*args`` holds the arguments left over, as a :class:`_Sequence`, one it cannot read as
    :data:`_UNREAD`. A parameter a ``*`` or ``**`` argument may fill, a ``*args`` then too, and a ``**kwargs``,
    holds nothing, so a probe of it yields :data:`_UNREAD`."""
    spec = helper.node.args
    positional = [*spec.posonlyargs, *spec.args]
    unpacked = (any(isinstance(arg, ast.Starred) for arg in call.args)
                or any(keyword.arg is None for keyword in call.keywords))

    passed: dict[str, ast.expr] = {}
    for parameter, arg in zip(positional, call.args):
        if isinstance(arg, ast.Starred):
            break
        passed[parameter.arg] = arg
    keywords = {keyword.arg: keyword.value for keyword in call.keywords}
    for parameter in [*spec.args, *spec.kwonlyargs]:
        if parameter.arg in keywords:
            passed.setdefault(parameter.arg, keywords[parameter.arg])

    held: dict[str, tuple[str, ...]] = {}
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


def _compared_with_none(node: ast.AST) -> tuple[ast.expr, bool] | None:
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


def _falsy(value: ast.expr | None) -> bool:
    """Whether ``return value`` certainly returns something falsy: a bare ``return``, a falsy constant, or an
    empty tuple, list or dict."""
    if value is None:
        return True
    if isinstance(value, ast.Constant):
        return not value.value
    if isinstance(value, (ast.Tuple, ast.List)):
        return not value.elts
    return isinstance(value, ast.Dict) and not value.keys


def _escapes(node: ast.AST, looped: bool = False) -> bool:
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


def _ends_falsy(body: list[ast.stmt]) -> bool:
    """Whether every way through ``body`` ends in a falsy return: its last statement is one, or an ``if``
    whose branches both end so, and nothing before it :func:`escapes <_escapes>`."""
    if not body or any(_escapes(statement) for statement in body[:-1]):
        return False
    last = body[-1]
    if isinstance(last, ast.If):
        return _ends_falsy(last.body) and _ends_falsy(last.orelse)
    return isinstance(last, ast.Return) and _falsy(last.value)


def _early_out(node: ast.If) -> bool:
    """Whether ``node`` is an early-out guard, ``if T:`` over a body that :func:`ends in a falsy return
    <_ends_falsy>` every way through it, as ``return False`` does: past it the code runs only where ``T``
    is false, and the helper is falsy wherever ``T`` holds."""
    return _ends_falsy(node.body)


def _exits(body: list[ast.stmt]) -> bool:
    """Whether every way through ``body`` leaves it by a ``return``, a ``raise``, a ``break`` or a ``continue``: its
    last statement does, or is an ``if`` whose branches both do."""
    if not body:
        return False
    last = body[-1]
    if isinstance(last, ast.If):
        return _exits(last.body) and _exits(last.orelse)
    return isinstance(last, (ast.Return, ast.Raise, ast.Break, ast.Continue))


def _probe_value(node: ast.expr, module: _Module) -> bool:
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


def _leaves(node: ast.AST, module: _Module) -> list[ast.Call]:
    """The probes the :func:`probe value <_probe_value>` ``node`` is built of."""
    compared = _compared_with_none(node)
    if compared is not None:
        return _leaves(compared[0], module)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _leaves(node.operand, module)
    if isinstance(node, ast.BoolOp):
        return [probe for value in node.values for probe in _leaves(value, module)]
    return [node] if isinstance(node, ast.Call) and _module_probes(node, module.probes) else []


def _asked(probe: ast.Call) -> str:
    """The module ``probe`` asks for, where a string names it, else ``*``."""
    given = probe.args[0] if probe.args else None
    return given.value if isinstance(given, ast.Constant) and isinstance(given.value, str) else '*'


def _guards(nodes: Iterable[ast.AST], module: _Module) -> frozenset[str]:
    """The modules the probes in ``nodes`` ask for, by :func:`_asked`, other than one a ``return`` gives as its
    :func:`probe value <_probe_value>`: what the way to a ``return`` may already have settled."""
    every = [inner for node in nodes for inner in ast.walk(node)]
    returned = {id(probe) for node in every if isinstance(node, ast.Return) and node.value is not None
                and _probe_value(node.value, module) for probe in _leaves(node.value, module)}
    return frozenset(_asked(node) for node in every
                     if isinstance(node, ast.Call) and _module_probes(node, module.probes) and id(node) not in returned)


def _may_hold(body: list[ast.stmt], module: _Module, guards: frozenset[str] = frozenset()) -> bool:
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


def _never_true(node: ast.expr, module: _Module) -> bool:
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


def _walk_scope(body: list[ast.stmt]) -> Iterator[ast.AST]:
    """Every node of ``body`` outside the ``def``, ``class`` and ``lambda`` in it."""
    todo: list[ast.AST] = list(body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield node
        todo.extend(ast.iter_child_nodes(node))


def _assigned(node: ast.AST) -> frozenset[str]:
    """The names a plain, annotated or augmented assignment, or a ``:=``, binds a value in ``node``'s own scope."""
    found: set[str] = set()
    for inner in _scope_nodes([node]):
        if isinstance(inner, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            targets = inner.targets if isinstance(inner, ast.Assign) else [inner.target]
            found.update(name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name))
    return frozenset(found)


def _loaded(body: list[ast.stmt] | list[ast.expr]) -> frozenset[str]:
    """The names ``body`` reads anywhere, in a scope nested in it too."""
    return frozenset(node.id for statement in body for node in ast.walk(statement)
                     if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load))


def _nullable(node: ast.expr, module: _Module) -> bool:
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


def _catches_import(handler: ast.ExceptHandler) -> bool:
    """Whether ``handler`` may catch the :exc:`ImportError` of an absent module: a bare ``except``, or one naming
    :data:`_IMPORT_ERRORS`, alone or in a tuple."""
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return handler.type is None or any(
        isinstance(kind, ast.Name) and kind.id in _IMPORT_ERRORS
        or isinstance(kind, ast.Attribute) and kind.attr in _IMPORT_ERRORS for kind in kinds)


def _caught_falsy(body: list[ast.stmt], module: _Module,
                  tail: tuple[ast.stmt, ...] | None = ()) -> frozenset[int]:
    """The ``import_module`` probes of ``body``, by ``id``, in a ``try`` each of whose handlers :func:`catching
    <_catches_import>` it ends the helper falsy: every way through it ends in a :func:`falsy return <_ends_falsy>`,
    or, where ``tail``, the statements after it to the helper's end, is known, none of it, of ``tail`` or of the
    ``finally`` may :func:`escape <_escapes>`, so it runs off the end. A loop's body runs on into its next pass, so
    its ``tail`` is unknown, as is a ``try``'s inside another."""
    found: set[int] = set()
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


def _probed_modules(node: ast.AST, names: dict[str, tuple[str, ...]], helpers: dict[str, _Helper | None],
                    module: _Module, negated: bool = False, seen: frozenset[str] = frozenset(),
                    *, want_negated: bool = False, used: frozenset[str] = frozenset(),
                    against_none: bool = False, rest: tuple[ast.stmt, ...] = (),
                    guards: frozenset[str] = frozenset(), caught: frozenset[int] = frozenset()) -> Iterator[str]:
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
    def walk(child: ast.AST, scope: dict[str, tuple[str, ...]] = names,
             inner: dict[str, _Helper | None] = helpers, flipped: bool = negated,
             reached: frozenset[str] = seen, read: frozenset[str] = used,
             none: bool = against_none, after: tuple[ast.stmt, ...] = (),
             guarded: frozenset[str] = guards, catching: frozenset[int] = caught) -> Iterator[str]:
        return _probed_modules(child, scope, inner, module, flipped, reached, want_negated=want_negated, used=read,
                               against_none=none, rest=after, guards=guarded, caught=catching)

    def block(statements: list[ast.stmt], then: tuple[ast.stmt, ...] = (), **options: Any) -> Iterator[str]:
        for index, statement in enumerate(statements):
            yield from walk(statement, after=(*statements[index + 1:], *then), **options)

    def fields(skipped: ast.AST | None = None, then: tuple[ast.stmt, ...] = ()) -> Iterator[str]:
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
        if _module_probes(node, module.probes) and not _trusted(node, module):
            yield _UNREAD  # a probe that may be replaced asks for what it cannot read
            return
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


def _alternatives(expression: ast.expr, names: dict[str, tuple[str, ...]],
                  helpers: dict[str, _Helper | None], module: _Module) -> tuple[frozenset[str], ...] | None:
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
    requires: frozenset[str]
    #: The module sets any one of which suffices, for a top-level ``or``.
    alternatives: tuple[frozenset[str], ...] | None


#: What a gate this scan cannot read reads as: requiring nothing, so that the classification check refuses it.
_UNREAD_READING = _Reading(frozenset(), None)


def _read(expression: ast.expr, names: dict[str, tuple[str, ...]], helpers: dict[str, _Helper | None],
          module: _Module) -> _Reading:
    """What ``expression`` probes; nothing at all where a probe it needs present or absent, on either side of an
    ``and`` or an ``or``, cannot be read, as though it probed nothing else."""
    guards = _guards([expression], module)
    requires = frozenset(_probed_modules(expression, names, helpers, module, guards=guards))
    excludes = frozenset(_probed_modules(expression, names, helpers, module, want_negated=True, guards=guards))
    if _UNREAD in requires or _UNREAD in excludes:
        return _UNREAD_READING
    return _Reading(requires, _alternatives(expression, names, helpers, module))


def _gate_scope(module: _Module,
                node: ast.AST) -> tuple[dict[str, tuple[str, ...]], dict[str, _Helper | None]]:
    """What the names and helpers of a decorator of ``node`` resolve to: the module's, but those a scope around
    ``node`` binds, which hold nothing, and a call of which cannot be read."""
    around = module.around[id(node)]
    return {**module.names, **dict.fromkeys(around, ())}, _shadowed(module.helpers, around)


#: What :func:`_name_bindings` has read, by tree, each entry dropped with its tree.
_BINDINGS: weakref.WeakKeyDictionary[ast.AST, dict[str, tuple[Any, ...]]] = weakref.WeakKeyDictionary()
#: What :func:`_scan` has read, by tree, then by the module's name and :data:`ROOT`; stale once a module under that
#: root changes, so the tests clear it, at every root but the repository's, around each test that doctors an input.
_SCANS: weakref.WeakKeyDictionary[ast.AST, dict[tuple[str, Any], Any]] = weakref.WeakKeyDictionary()
#: What :func:`_call_aliases` has read, by tree, then by the functions it was given.
_ALIASES: weakref.WeakKeyDictionary[ast.AST, dict[frozenset[str], Any]] = weakref.WeakKeyDictionary()
#: What :func:`_top_bindings` has read, by tree or ``class``.
_TOPS: weakref.WeakKeyDictionary[ast.AST, dict[str, list[ast.AST]]] = weakref.WeakKeyDictionary()
#: What :func:`_namespace_written` has read, by tree.
_WRITTEN: weakref.WeakKeyDictionary[ast.AST, bool] = weakref.WeakKeyDictionary()
#: What :func:`_rebound_builtins` has read, by tree, then by the module's last name.
_REBOUND: weakref.WeakKeyDictionary[ast.AST, dict[str, frozenset[str]]] = weakref.WeakKeyDictionary()
#: What :func:`_import_paths` has read, by tree.
_IMPORT_PATHS: weakref.WeakKeyDictionary[ast.AST, dict[str, list[str]]] = weakref.WeakKeyDictionary()


def _parse(path: pathlib.Path) -> tuple[str, ast.Module] | None:
    """``path``'s source and tree, its ``getattr`` calls by any other way :func:`spelt as such <_getattrs>`, or
    :data:`None` where it cannot be read or parsed, brackets and indentation nested past the tokenizer's limits among
    them; a source nested too deep otherwise, for :func:`ast.parse` or this scan, raises, as a :exc:`RecursionError` or
    :exc:`MemoryError`. It is parsed once per path and source (:func:`_parsed`), and no reader changes it, so each sees
    the same tree."""
    try:
        with tokenize.open(path) as stream:
            source = stream.read()
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    return _parsed(path, source)


@functools.cache
def _parsed(path: pathlib.Path, source: str) -> tuple[str, ast.Module] | None:
    """``source``, read from ``path``, and its tree as :func:`_parse` gives it; :data:`None` where it cannot be
    parsed."""
    try:
        return source, _getattrs(ast.parse(source))
    except SyntaxError:
        return None


def _name_bindings(tree: ast.AST) -> dict[str, tuple[ast.expr | None, ...]]:
    """:func:`tests._pins.name_bindings` of ``tree``, read once per tree, since no reader changes a tree:
    :func:`_getattrs`, which rewrites one in place, reads :mod:`tests._pins` itself, before any reader sees it."""
    found = _BINDINGS.get(tree)
    if found is None:
        found = _BINDINGS[tree] = _pins.name_bindings(tree)  # type: ignore[arg-type]
    return found


def _call_aliases(tree: ast.AST, functions: frozenset[str]) -> dict[str, frozenset[str]]:
    """:func:`tests._pins.call_aliases` of ``functions`` in ``tree``, read once per tree, as :func:`_name_bindings`
    is."""
    read = _ALIASES.setdefault(tree, {})
    found = read.get(functions)
    if found is None:
        found = read[functions] = _pins.call_aliases(tree, functions)  # type: ignore[arg-type]
    return found


class _Getattrs(ast.NodeTransformer):
    """What :func:`_getattrs` rewrites ``tree`` with."""

    def __init__(self, tree: ast.Module) -> None:
        self.aliases = {name: _pins.call_aliases(tree, frozenset({name}))
                        for name in ('getattr', 'partial', 'reduce', 'attrgetter', 'methodcaller')}
        self.bound: dict[str, ast.Call] = {name: values[0] for name, values in _pins.name_bindings(tree).items()
                                           if len(values) == 1 and isinstance(values[0], ast.Call)
                                           and self.made(values[0]) is not None}

    def held(self, node: ast.AST, name: str) -> bool:
        """Whether ``node`` evaluates to the function ``name``, as :func:`tests._pins.referenced` reads it."""
        return name in _pins.referenced(node, frozenset({name}), self.aliases[name])

    def made(self, node: ast.Call) -> str | None:
        """Which of ``partial`` of ``getattr``, of one in turn too, ``attrgetter`` and ``methodcaller`` the call
        ``node`` makes."""
        if self.held(node.func, 'partial') and node.args and (
                self.held(node.args[0], 'getattr')
                or isinstance(node.args[0], ast.Call) and self.made(node.args[0]) == 'partial'):
            return 'partial'
        return next((name for name in ('attrgetter', 'methodcaller') if self.held(node.func, name) and node.args),
                    None)

    def reduced(self, node: ast.Call) -> bool:
        """Whether the call ``node`` is ``functools.reduce`` of ``getattr``, its start given third or as
        ``initial=``."""
        return (self.held(node.func, 'reduce') and bool(node.args) and self.held(node.args[0], 'getattr')
                and all(keyword.arg == 'initial' for keyword in node.keywords)
                and len(node.args) + len(node.keywords) in (2, 3) and len(node.args) >= 2)

    def visit_Call(self, node: ast.Call) -> ast.AST:  # noqa: N802
        self.generic_visit(node)
        dropped = [node.func, node.args[0]] if self.reduced(node) else [node.func]
        if any(isinstance(part, ast.NamedExpr) for root in dropped for part in ast.walk(root)):
            return node
        maker: ast.AST = node.func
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
            found: ast.AST = _got(_call('getattr', [*maker.args[1:], *given], node.keywords))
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

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:  # noqa: N802
        self.generic_visit(node)
        if isinstance(node.ctx, ast.Load) and _builtins(node.value) and _builtin(node.slice) is not None:
            return ast.copy_location(ast.Name(id=_builtin(node.slice), ctx=ast.Load()), node)
        return node


def _builtins(node: ast.AST) -> bool:
    """Whether ``node`` is ``__builtins__``, the dict of the builtins in any module pytest imports."""
    return isinstance(node, ast.Name) and node.id == '__builtins__'


def _builtin(node: ast.AST) -> str | None:
    """The identifier :func:`_spelt` spells ``node`` as, a key of ``__builtins__`` read as the builtin it names;
    :data:`None` for any other."""
    spelt = _spelt(node, '\0')
    return spelt if spelt is not None and spelt.isidentifier() and not keyword.iskeyword(spelt) else None


def _call(name: str, args: list[ast.expr], keywords: list[ast.keyword]) -> ast.Call:
    """A call of the builtin ``name``, given ``args`` and ``keywords``."""
    return ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=args, keywords=keywords)


def _got(node: ast.Call) -> ast.expr:
    """The ``getattr`` call ``node`` as the attribute it gets, where it is given two arguments and no keyword, the
    second an identifier :func:`spelt <_spelt>` of constants, as ``getattr(mock, 'pat' + 'ch')`` is ``mock.patch``;
    ``node`` itself else."""
    spelt = _spelt(node.args[1], '\0') if len(node.args) == 2 and not node.keywords else None
    if (spelt is not None and spelt.isidentifier() and not keyword.iskeyword(spelt)
            and not isinstance(node.args[0], ast.Starred)):
        return ast.Attribute(value=node.args[0], attr=spelt, ctx=ast.Load())
    return node


def _dotted_got(node: ast.expr, name: ast.expr) -> ast.expr:
    """What ``attrgetter`` given ``name`` gets off ``node``: each part of a dotted name it :func:`spells <_spelt>`
    in turn, a ``getattr`` by ``name`` itself where it cannot spell one."""
    spelt = _spelt(name, '\0')
    if spelt is None or '\0' in spelt:
        return _call('getattr', [node, name], [])
    for part in spelt.split('.'):
        node = _got(_call('getattr', [node, ast.Constant(value=part)], []))
    return node


def _getattr_loose(tree: ast.Module) -> bool:
    """Whether ``tree``, as :func:`_getattrs` rewrites it, still reaches ``getattr``, ``operator.attrgetter`` or
    ``operator.methodcaller`` any way but a call of it that rewrite reads, so that what it gets is not read: as
    anything but what a call calls or the value an assignment outside a ``class`` body binds a name bound only to it
    to, or, for ``getattr``, what ``functools.partial`` given no keyword is given first where such an assignment
    binds a name once to it, in turn too; a call of ``attrgetter`` or ``methodcaller`` but as such a value; a name
    bound once so to one of these reached any way but called; ``__builtins__`` reached at all; a getter of
    :data:`_UNREAD_GETTERS` reached at all, by name, as an attribute or through ``getattr``, as
    ``object.__getattribute__(mock, 'patch')`` and ``operator.methodcaller('__getattribute__', 'patch')`` do; and
    ``pkgutil.resolve_name`` or ``pydoc.locate`` (:data:`_RESOLVERS`) reached any way but called or as the value a
    name bound only to it is bound to, or
    called with a name whose first part names a module of this repository, or that :func:`_resolving` reads as
    getting what may be a patcher or a way to one, as ``resolve_name('unittest.mock.patch.object')``,
    ``resolve_name('os.sys.modules')`` and ``locate('unittest.mock.patch')`` are."""
    reader = _Getattrs(tree)
    getters = _call_aliases(tree, _UNREAD_GETTERS)
    resolvers = _call_aliases(tree, _RESOLVERS)
    makers = ('getattr', 'attrgetter', 'methodcaller')
    names = set(reader.bound).union(*(reader.aliases[maker] for maker in makers))
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def bound_value(node: ast.AST) -> bool:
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

    def resolved(node: ast.expr) -> bool:
        if not _pins.referenced(node, _RESOLVERS, resolvers):
            return False
        parent = parents.get(id(node))
        if isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is node and all(
                isinstance(target, ast.Name) and target.id in resolvers
                for target in (parent.targets if isinstance(parent, ast.Assign) else [parent.target])):
            return False
        if not (isinstance(parent, ast.Call) and parent.func is node):
            return True
        given = parent.args[0] if parent.args else next(
            (keyword.value for keyword in parent.keywords if keyword.arg in ('name', 'path')), None)
        named = None if given is None or isinstance(given, ast.Starred) else _spelt(given, '\0')
        if _resolving(named):
            return True
        return _repository((named.replace(':', '.').partition('.')[0],)) is not None  # type: ignore[union-attr]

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
                    or _builtins(node) or bool(_pins.referenced(node, _UNREAD_GETTERS, getters)) or resolved(node))
               for node in ast.walk(tree))


def _getattrs(tree: ast.Module) -> ast.Module:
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


def _module_readings(path: pathlib.Path) -> tuple[dict[str, _Reading], dict[str, _Reading]]:
    """The ``HAS_*`` flags a module defines, and its inline gates, each read once. A flag bound more than once, or
    rebound, and two inline gates of one source text reading differently, read as :data:`_UNREAD_READING`, since
    which binding a gate sees is not followed."""
    parsed = _parse(path)
    if parsed is None:
        return {}, {}
    source, tree = parsed

    module = _scan(tree, _own_name(path))
    definitions: dict[str, _Reading] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.startswith('HAS_'):
                    definitions[target.id] = (_read(node.value, module.names, module.helpers, module)
                                              if target.id in module.settled else _UNREAD_READING)

    inline: dict[str, _Reading] = {}
    for scope, _ in _decorated(tree):
        names, helpers = _gate_scope(module, scope)
        for condition in _skip_unless_conditions(scope, module):
            if _probes(condition, names, helpers, module):
                label, reading = _label(source, condition), _read(condition, names, helpers, module)
                inline[label] = reading if inline.get(label, reading) == reading else _UNREAD_READING
    return definitions, inline


def module_flag_requirements(path: pathlib.Path) -> dict[str, frozenset[str]]:
    """``HAS_*`` flags this module defines, and the modules each requires."""
    return {flag: reading.requires for flag, reading in _module_readings(path)[0].items()}


def module_inline_requirements(path: pathlib.Path) -> dict[str, frozenset[str]]:
    """This module's inline gates, by source text, and the modules each requires."""
    return {label: reading.requires for label, reading in _module_readings(path)[1].items()}


def module_flag_alternatives(path: pathlib.Path) -> dict[str, tuple[frozenset[str], ...]]:
    """Flags and inline gates of this module needing any one of several module sets."""
    definitions, inline = _module_readings(path)
    return {name: reading.alternatives for name, reading in {**definitions, **inline}.items()
            if reading.alternatives is not None}


def _flag_imports(tree: ast.Module, own: str) -> dict[str, str]:
    """``HAS_*`` flags ``tree``, the module ``own`` is the last part of the name of, imports by name, without ``as``, at
    module level from a module file, by an absolute import, and the path of that file, where that import is the flag's
    one binding there and nothing rebinds it."""
    settled = _scan(tree, own).settled
    imported: dict[str, str] = {}
    for node in _scope_nodes(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module is not None and not node.level:
            for alias in node.names:
                if alias.name.startswith('HAS_') and alias.asname is None and alias.name in settled:
                    imported[alias.name] = node.module.replace('.', '/') + '.py'
    return imported


def _module_imports(tree: ast.Module, own: str) -> dict[str, str]:
    """Names ``tree``, the module ``own`` is the last part of the name of, binds at module level to another module of
    the repository by an absolute ``from`` import or an ``import`` with ``as``, and that module's path, where that
    import is the name's one binding there and nothing rebinds it."""
    settled = _scan(tree, own).settled
    bound: dict[str, str] = {}
    for node in _scope_nodes(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module is not None and not node.level:
            for alias in node.names:
                bound[alias.asname or alias.name] = f'{node.module}.{alias.name}'
        elif isinstance(node, ast.Import):
            # A plain `import a.b` binds `a`, which holds no flag.
            bound.update((alias.asname, alias.name) for alias in node.names if alias.asname)

    found: dict[str, str] = {}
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
def _suite_readings() -> dict[str, dict[str, _Reading]]:
    """Every module's flags and inline gates, keyed by path; the two never share a name."""
    readings: dict[str, dict[str, _Reading]] = {}
    for path in sorted(TESTS.rglob('*.py')):
        definitions, inline = _module_readings(path)
        readings[path.relative_to(ROOT).as_posix()] = {**definitions, **inline}
    return readings


def _resolved(field: str) -> dict[tuple[str, str], Any]:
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
def flag_requirements() -> dict[tuple[str, str], frozenset[str]]:
    """``(module, flag)`` -> the modules that flag needs importable.

    Keyed per module, since one flag name may probe different modules in two of them. A flag another module defines,
    imported by an absolute import, by name from that module's file without ``as``, or read as ``<module>.HAS_*`` off a
    name a ``from`` import or an ``import ... as`` binds to that module, resolves through that import; one imported
    relatively, by name from a package or ``as`` any name, or read off a name a plain ``import`` binds, as
    ``tests.HAS_X`` after ``import tests``, does not. An ``or`` lists every side's modules here;
    :func:`flag_alternatives` says which suffice.

    """
    return _resolved('requires')


@functools.lru_cache(maxsize=1)
def flag_alternatives() -> dict[tuple[str, str], tuple[frozenset[str], ...]]:
    """``(module, flag)`` -> the module sets any one of which the flag needs, for an ``or``."""
    return {key: value for key, value in _resolved('alternatives').items() if value is not None}


@functools.lru_cache(maxsize=1)
def gated_scopes() -> tuple[Gate, ...]:
    """Every ``skipUnless`` gate in a ``test_*.py`` module, the modules pytest collects. Any other module of
    ``tests`` reaching ``skipUnless`` at all is refused (:func:`_stray_skips`), since a gate it makes, on a base
    class or through a helper a test module calls, is read nowhere."""
    gates: list[Gate] = []
    for path in sorted(TESTS.rglob('*.py')):
        relative = path.relative_to(ROOT).as_posix()
        if path.name.startswith('test_'):
            gates.extend(module_gates(path, relative))
            continue
        parsed = _parse(path)
        if parsed is not None:
            _stray_skips(parsed[1], relative, None)
    return tuple(gates)


def module_gates(path: pathlib.Path, relative: str | None = None) -> tuple[Gate, ...]:
    """The gates of one module, in source order."""
    parsed = _parse(path)
    if parsed is None:
        return ()
    source, tree = parsed

    module = _scan(tree, _own_name(path))
    _stray_skips(tree, relative or path.as_posix(), module)
    gates: list[Gate] = []
    for node, class_name in _decorated(tree):
        gates.extend(_gates_of(node, relative or path.as_posix(), class_name, source, module))
    return tuple(sorted(gates, key=lambda gate: (gate.lineno, gate.flag)))


def _decorated(tree: ast.Module) -> Iterator[tuple[ast.AST, str | None]]:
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


def _skip_unless(node: ast.AST, module: _Module) -> Iterator[ast.Call]:
    """The ``skipUnless`` decorators of one definition: each a call of it as an attribute, through ``getattr`` of a
    name :func:`_getattrs` spells, or by a name of :attr:`_Module.skippers`."""
    for decorator in node.decorator_list:  # type: ignore[attr-defined]
        if isinstance(decorator, ast.Call) and _pins.referenced(decorator.func, _SKIPS, module.skippers):
            yield decorator


def _stray_skips(tree: ast.Module, relative: str, module: _Module | None) -> None:
    """Refuse ``skipUnless`` reached in ``tree`` any way but as :func:`_skip_unless` reads it, on what
    :func:`_decorated` yields, or as the binding of a name of :attr:`_Module.skippers`: through
    ``functools.partial``, called in place of ``@``, returned by a helper, decorating a nested ``def``, as an
    element of a display, as ``@[unittest.skipUnless][0](...)`` is, by such a name as an attribute of what holds it,
    as ``@H.s(...)`` after ``class H: s = unittest.skipUnless`` is, by a name an import from :mod:`unittest` binds
    to it and the module binds again anywhere, as ``except ImportError: su = None`` after ``from unittest import
    skipUnless as su`` does, or may bind again, where it imports ``*``, patches anything, sets an entry of
    ``sys.modules`` (:func:`_tree_writes`) or may write its namespace (:func:`_namespace_written`), as
    ``globals()['su'] = f`` does, read anywhere, the decorator named where it is one, or in a module pytest does
    not collect, ``module`` :data:`None`, at all; since a gate it makes is read nowhere."""
    skippers = _call_aliases(tree, _SKIPS) if module is None else module.skippers
    allowed: set[int] = set()
    if module is not None:
        allowed.update(id(decorator.func) for node, _ in _decorated(tree) for decorator in _skip_unless(node, module))
        allowed.update(id(value) for name, values in _name_bindings(tree).items() if name in skippers
                       for value in values if value is not None)
    where = ('a module pytest does not collect' if module is None
             else 'what is no decorator of a class, a method or a module-level function')
    held = frozenset(skippers) - _SKIPS
    imported = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                and not node.level and node.module in ('unittest', 'unittest.case')
                for alias in node.names if alias.name in _SKIPS}
    patchers = _call_aliases(tree, frozenset({'patch'}))
    loose = imported and (_tree_writes(tree) or _namespace_written(_unglobbed(tree)) or any(
        isinstance(node, ast.ImportFrom) and any(alias.name == '*' for alias in node.names)
        or isinstance(node, ast.Call) and _method(node, frozenset({'patch'}), patchers) is not None
        for node in ast.walk(tree)))
    lost = imported if loose else imported - set(skippers)
    reads = sorted((node for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                    and node.id in lost), key=lambda node: (node.lineno, node.col_offset))
    if reads:
        decorators = {id(decorator.func if isinstance(decorator, ast.Call) else decorator) for owner in ast.walk(tree)
                      if isinstance(owner, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                      for decorator in owner.decorator_list}
        read = next((node for node in reads if id(node) in decorators), reads[0])
        raise AssertionError(f'{relative}:{read.lineno} reaches skipUnless by {read.id}, which an import binds to it '
                             f'and the module may bind again: this scan reads no gate it makes, so bind it once')
    for node in ast.walk(tree):
        if (isinstance(node, ast.expr) and isinstance(getattr(node, 'ctx', ast.Load()), ast.Load)
                and id(node) not in allowed and _pins.referenced(node, _SKIPS, skippers)):
            raise AssertionError(f'{relative}:{node.lineno} reaches skipUnless in {where}: this scan reads no gate it '
                                 f'makes, so decorate the test with it there')
        if isinstance(node, (ast.Attribute, ast.Call)) and _pins.referenced(node, held, {}):
            raise AssertionError(f'{relative}:{node.lineno} reaches skipUnless as an attribute of what holds it: this '
                                 f'scan reads no gate it makes, so decorate the test with it by a name bound to it')


def _condition(decorator: ast.Call) -> ast.expr | None:
    """The condition a ``skipUnless`` is given, first or as ``condition=``; :data:`None` where a ``*`` or ``**``
    argument hides it."""
    if decorator.args and not isinstance(decorator.args[0], ast.Starred):
        return decorator.args[0]
    return next((keyword.value for keyword in decorator.keywords if keyword.arg == 'condition'), None)


def _skip_unless_conditions(node: ast.AST, module: _Module) -> Iterator[ast.expr]:
    """The condition of each ``skipUnless`` decorating one definition."""
    for decorator in _skip_unless(node, module):
        condition = _condition(decorator)
        if condition is not None:
            yield condition


def _label(source: str, condition: ast.expr) -> str:
    """An inline condition's source text, on one line."""
    return ' '.join((ast.get_source_segment(source, condition) or '').split())


def _probes(condition: ast.expr, names: dict[str, tuple[str, ...]], helpers: dict[str, _Helper | None],
            module: _Module) -> bool:
    """Whether ``condition`` itself asks for a module, rather than only naming a flag: one it needs, or one it asks
    to be absent that cannot be read."""
    return (next(_probed_modules(condition, names, helpers, module), None) is not None
            or _UNREAD in _probed_modules(condition, names, helpers, module, want_negated=True))


def _gates_of(node: ast.AST, relative: str, class_name: str | None, source: str,
              module: _Module) -> Iterator[Gate]:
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
                flag: str = inner.id
                via: str | None = None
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


def job_sections(text: str) -> dict[str, str]:
    """Every top-level job of a workflow, as name -> its text, up to the next job."""
    body = re.search(r'(?ms)^jobs:\n(.*)\Z', text)
    if body is None:
        raise AssertionError(f'{WORKFLOW} has no jobs: block')
    return {match.group(1): match.group(2)
            for match in re.finditer(r'(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)', body.group(1))}


def _selection(name: str, step: str) -> tuple[tuple[str, ...], tuple[str, ...], str]:
    """The paths the ``run:`` script of a pytest step collects, those it ignores, and
    what it does with the project pins, as :class:`Job` holds them.

    A step that asks :mod:`tests._pins` for the pins leaves each out where it passes
    a computed ``--ignore``, and runs them otherwise. An ``echo`` line selects nothing.

    """
    paths: list[str] = []
    ignored: list[str] = []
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


def pytest_jobs(workflow: pathlib.Path | None = None) -> tuple[Job, ...]:
    """The jobs of ``workflow``, :data:`WORKFLOW` by default, that run ``python -m pytest``.

    Read off the comment-stripped text, the selection off the one step that runs
    ``python -m pytest``, found by what it runs rather than its name. A job with
    other than one install line, or other than one pytest step, is refused rather
    than guessed at.

    """
    text = (workflow or WORKFLOW).read_text(encoding='utf-8')
    jobs: list[Job] = []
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


def _under(module: str, roots: tuple[str, ...]) -> bool:
    return any(module == root or module.startswith(root.rstrip('/') + '/') for root in roots)


def job_reaches(job: Job, gate: Gate) -> bool:
    """Whether ``job`` collects the tests ``gate`` guards: under a path it selects, and none it
    ignores, or a project pin it runs."""
    pin = bool(job.pins) and _pins.is_project_pin(gate.module)
    if pin and job.pins == 'run':
        return True
    return _under(gate.module, job.paths) and not _under(gate.module, job.ignored) and not pin


def dependency_gate_gaps(workflow: pathlib.Path | None = None) -> tuple[Gap, ...]:
    """Every gated test a pytest job reaches without its dependency, per ``(flag, job)``."""
    requirements = flag_requirements()
    alternatives = flag_alternatives()
    gaps: dict[tuple[str, str], tuple[set[str], list[Gate]]] = {}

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


def describe_gap(gap: Gap) -> str:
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
