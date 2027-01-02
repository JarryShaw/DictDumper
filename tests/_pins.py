"""Which :file:`tests/project` modules are project pins, run on ``latest`` alone (#252).

See :func:`is_project_pin`. The workflow asks at run time, through
:data:`PROJECT_PINS_SELECTOR`, so no workflow lists the pins. Ported from PyPCAPKit's
:file:`tests/_tiers.py` (its #1954), less its test tiers; standard library only, and
3.8's, as every leg's Python runs it (#639).
:func:`call_aliases`, which names a call is made by, serves
:mod:`tests._dependency_gates` too.

"""

from __future__ import annotations

import ast
import collections
import functools
import pathlib
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from typing import TypeAlias

__all__ = [
    'ROOT', 'TESTS_ROOT', 'PROJECT_PINS_DIR', 'PROJECT_PINS_SELECTOR', 'PROJECT_PIN_PACKAGE', 'LOADABLE_DIRS',
    'name_bindings', 'referenced', 'call_aliases', 'varies_by_interpreter', 'is_project_pin', 'project_pin_paths',
]

#: The repository root.
ROOT = pathlib.Path(__file__).resolve().parents[1]
#: The test suite.
TESTS_ROOT = ROOT / 'tests'
#: The directory under :data:`TESTS_ROOT` that holds the project pins, with the
#: modules there that are not pins.
PROJECT_PINS_DIR = 'project'
#: The selector the workflow runs, verbatim, for :func:`project_pin_paths`: ``test``
#: passes each as an ``--ignore``, and ``project-tests`` runs them.
PROJECT_PINS_SELECTOR = (
    'python -c "from tests._pins import project_pin_paths; '
    'print(\' \'.join(project_pin_paths()))"'
)
#: The package whose behaviour varies by interpreter, so a module that reaches it
#: runs on every leg.
PROJECT_PIN_PACKAGE = 'dictdumper'
#: The directories whose Python files a test may run by path, which
#: :func:`varies_by_interpreter` follows. Not :file:`dictdumper/`: a test naming a file
#: there reads its text, the same on every leg.
LOADABLE_DIRS = ('tests', 'util', 'docs')

#: Calls that import the module their first argument, or their ``name``, ``target`` or
#: ``mod_name`` keyword, names. ``patch`` is :func:`unittest.mock.patch`, which imports
#: its target's module, ``find_spec`` imports a dotted name's parents, and ``run_module``
#: is :func:`runpy.run_module`, which imports the module it runs.
_IMPORTING_CALLS = frozenset({'import_module', '__import__', 'patch', 'find_spec', 'run_module'})
#: Of those, the ones whose computed argument may import anything at all. A computed ``patch``
#: or ``find_spec`` target reads as importing nothing, as counting one would vary two modules
#: that import nothing by it: test_dependency_gates' patch(case, ...), test_docs_footer_github_unit's find_spec(name).
#: A computed ``run_module`` target reads as importing nothing too, for another reason: no
#: module in the repository calls ``run_module``, so there is no case to err towards "varies" on.
_COMPUTED_IMPORTS = frozenset({'import_module', '__import__'})
#: Calls that run a file or a child process, so the files, directories and modules
#: their arguments name run too.
_RUNNING_CALLS = frozenset({
    'spec_from_file_location', 'run_path', 'SourceFileLoader', 'load_source', 'run', 'Popen',
    'call', 'check_call', 'check_output', 'system', 'create_subprocess_exec', 'create_subprocess_shell',
    'exec', 'eval',
})
#: Both, which :func:`_calls` reads a call through.
_CALLS = _IMPORTING_CALLS | _RUNNING_CALLS
#: Source text that imports :data:`PROJECT_PIN_PACKAGE` in a child interpreter: a
#: ``python -c`` script, or ``-m dictdumper``. Not ``from dictdumper/__init__.py``, a path.
_IMPORT_TEXT = re.compile(rf'(?:\b(?:import|from)|-m)\s+{PROJECT_PIN_PACKAGE}(?:\.\w+)*(?![\w/.])')
#: A string that is wholly a relative path, e.g. ``util/milestone.py`` or ``tests/project``.
_PATH_TEXT = re.compile(r'[\w.-]+(?:/[\w.-]+)*/?\Z')
#: A string that is wholly a dotted module name, e.g. ``tests.project.test_milestone``.
_DOTTED_NAME = re.compile(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\Z')

#: What a module asks of the running interpreter when it branches on it:
#: ``sys.version_info``, ``sys.implementation``, ``platform.python_version()`` or the like.
_INTERPRETER_FACTS = frozenset({'version_info', 'hexversion', 'implementation', 'python_implementation',
                                'python_version', 'python_version_tuple'})
#: The same, imported bare: ``from sys import version_info``.
_INTERPRETER_NAMES = frozenset({'version_info', 'hexversion'})
#: The skips whose ``sys.version_info`` comparison does not count, by the file defining
#: them: each skips only below ``latest``, which ``project-tests`` runs the pins on, so a
#: pin calling one stays one (#586). Any other comparison of the interpreter there counts.
_LATEST_SKIPS = {'tests/_util_floors.py': frozenset({'skip_unless_util_latest'})}

#: One unit of :func:`varies_by_interpreter`'s search: a file, and the top-level names of it
#: that run -- :data:`None` for the whole file, as when it is the test module itself,
#: is loaded by path, or is imported as a module object.
_Region: TypeAlias = 'tuple[pathlib.Path, frozenset[str] | None]'
#: What a followed call binds: each parameter, by its function's scope and its name, to
#: the string literal the call passes it. See :func:`_executed_nodes`.
_Binding: TypeAlias = 'frozenset[tuple[tuple[int, str], ast.Constant]]'
#: The binding of code no call runs: the module's own, or a definition's.
_UNBOUND: _Binding = frozenset()


def _is_package(name: str) -> bool:
    return name == PROJECT_PIN_PACKAGE or name.startswith(PROJECT_PIN_PACKAGE + '.')


@functools.lru_cache(maxsize=1)
def _loadable_files() -> tuple[pathlib.Path, ...]:
    """Every Python file a test may run by path: those under :data:`LOADABLE_DIRS`, and the root's."""
    files = set(ROOT.glob('*.py'))
    for name in LOADABLE_DIRS:
        files.update(path for path in (ROOT / name).rglob('*.py') if '__pycache__' not in path.parts)
    return tuple(sorted(files))


@functools.lru_cache(maxsize=1)
def _loadable_names() -> tuple[tuple[str, pathlib.Path], ...]:
    """Each of :func:`_loadable_files` with its path below :data:`ROOT`, led by a ``/``."""
    return tuple(('/' + path.relative_to(ROOT).as_posix(), path) for path in _loadable_files())


@functools.lru_cache(maxsize=None)
def _paths_named(text: str) -> frozenset[pathlib.Path]:
    """The loadable files a path string names: the files whose path ends with it,
    e.g. ``conf.py``, or every file under the directory it is, e.g. ``tests/project``.

    A single word is no directory: ``ROOT / 'util'`` is a prefix being built, and
    ``'docs'`` an argument as often as a path.

    """
    relative = text.strip('/')
    while relative.startswith('./'):
        relative = relative[2:]
    if relative.endswith('.py'):
        return frozenset(path for name, path in _loadable_names() if name.endswith('/' + relative))
    directory = ROOT / relative
    if '/' not in relative or not directory.is_dir():
        return frozenset()
    # Compared as text, which pathlib has normalised: a file is under the directory.
    below = '/' + directory.relative_to(ROOT).as_posix() + '/'
    return frozenset(path for name, path in _loadable_names() if name.startswith(below))


@functools.lru_cache(maxsize=None)
def _module_file(name: str) -> pathlib.Path | None:
    """The file of the repository module ``name``, e.g. ``tests._workflows``, if there is one.

    A ``util/`` script counts as a module too, as a test that puts :file:`util/` on
    :data:`sys.path` imports it: ``import milestone``.

    """
    for root in (ROOT, ROOT / 'util'):
        base = root.joinpath(*name.split('.'))
        for candidate in (base.with_suffix('.py'), base / '__init__.py'):
            if candidate.is_file():
                return candidate
    return None


@functools.lru_cache(maxsize=None)
def _parse_module(path: pathlib.Path) -> ast.Module | None:
    """The tree of ``path``, or :data:`None` where it cannot be read or parsed."""
    try:
        return ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    except (OSError, SyntaxError, ValueError):
        return None


def _called(call: ast.Call) -> str | None:
    """The bare name a call is made through, e.g. ``run`` for ``subprocess.run(...)``."""
    func = call.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


#: The type parameters of a generic ``def``, ``class`` or ``type``, from Python 3.12, and the
#: ``case`` captures, from 3.10: what :func:`_rebinds` reads by ``name``.
_TYPE_PARAMS = tuple(getattr(ast, kind) for kind in ('TypeVar', 'ParamSpec', 'TypeVarTuple') if hasattr(ast, kind))
_CAPTURES = tuple(getattr(ast, kind) for kind in ('MatchAs', 'MatchStar') if hasattr(ast, kind))
#: A ``case`` mapping pattern, whose ``rest`` it binds, from 3.10; nothing matches it before.
_MAPPING_PATTERN = getattr(ast, 'MatchMapping', ())
#: A ``match`` statement's ``case``, from 3.10, and the ``try`` statements, ``try``/``except*`` from 3.11.
_CASE = getattr(ast, 'match_case', ())
_TRIES = tuple(getattr(ast, kind) for kind in ('Try', 'TryStar') if hasattr(ast, kind))


def _rebinds(node: ast.AST) -> Iterator[str]:
    """The names ``node`` binds other than by an assignment or an import: a parameter, a ``def`` or ``class``, an
    ``except`` or ``case`` capture, or a type parameter."""
    if isinstance(node, ast.arg):
        yield node.arg
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                           *_CAPTURES, *_TYPE_PARAMS)):
        if node.name is not None:
            yield node.name
    elif isinstance(node, _MAPPING_PATTERN) and node.rest is not None:
        yield node.rest


def name_bindings(tree: ast.Module) -> dict[str, tuple[ast.expr | None, ...]]:
    """Every binding of each name of ``tree``, in any scope, as what it binds the name to.

    An assignment binds its value, plain, annotated or with ``:=``, element by element
    where a tuple or list is unpacked from one as long, and ``from m import n as a``
    binds ``a`` as ``a = m.n`` would. Any other binding, as a parameter, a loop target,
    a ``del``, a starred unpack, an ``import m``, a ``def`` or ``class``, an ``except``
    or ``case`` capture, or a type parameter, binds :data:`None`.

    """
    values: dict[int, ast.expr] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            pairs = [(target, node.value) for target in node.targets]
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            pairs = [(node.target, node.value)]
        else:
            continue
        while pairs:
            target, value = pairs.pop()
            if isinstance(target, ast.Name):
                values[id(target)] = value
            elif (isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List))
                  and len(target.elts) == len(value.elts)
                  and not any(isinstance(element, ast.Starred) for element in (*target.elts, *value.elts))):
                pairs.extend(zip(target.elts, value.elts))

    bindings: dict[str, list[ast.expr | None]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bindings.setdefault(node.id, []).append(values.get(id(node)))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                imported = None if isinstance(node, ast.Import) else ast.Attribute(
                    value=ast.Name(id=node.module or '', ctx=ast.Load()), attr=alias.name, ctx=ast.Load())
                bindings.setdefault(alias.asname or alias.name.partition('.')[0], []).append(imported)
        else:
            for name in _rebinds(node):
                bindings.setdefault(name, []).append(None)
    return {name: tuple(bound) for name, bound in bindings.items()}


def referenced(node: ast.AST, functions: frozenset[str],
               aliases: dict[str, frozenset[str]]) -> frozenset[str]:
    """Which of ``functions`` ``node`` evaluates to: the one an attribute or a ``getattr``
    names, or those a name in ``aliases`` may hold, through a ``:=`` too. Empty for
    anything else."""
    if isinstance(node, ast.NamedExpr):
        node = node.value
    if isinstance(node, ast.Name):
        return aliases.get(node.id, frozenset())
    if isinstance(node, ast.Attribute):
        name = node.attr
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'getattr'
          and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant)):
        name = node.args[1].value
    else:
        return frozenset()
    return frozenset({name}) if name in functions else frozenset()


def call_aliases(tree: ast.Module, functions: frozenset[str]) -> dict[str, frozenset[str]]:
    """The names ``tree`` calls ``functions`` by, each with those it may hold.

    Each of ``functions`` holds itself, and each other name every one of whose
    :func:`name_bindings` is :func:`referenced` to some of them holds those, as
    ``from subprocess import run as r`` and ``r = subprocess.run`` bind ``r`` to
    ``run``, through a chain of such names too. A name bound any other way anywhere in
    the module holds none, since which binding a call sees is not read.

    """
    bindings = name_bindings(tree)
    aliases = {name: frozenset({name}) for name in functions}
    while True:
        found: dict[str, frozenset[str]] = {}
        for name, bound in bindings.items():
            held = [referenced(value, functions, aliases) if value is not None else frozenset() for value in bound]
            if name not in functions and all(held):
                found[name] = frozenset().union(*held)
        if all(aliases.get(name) == held for name, held in found.items()):
            return aliases
        aliases.update(found)


@functools.lru_cache(maxsize=None)
def _calls(tree: ast.Module) -> dict[str, frozenset[str]]:
    """The :func:`call_aliases` of ``tree`` for :data:`_CALLS`."""
    return call_aliases(tree, _CALLS)


def _defined_names(node: ast.stmt) -> set[str]:
    """The top-level names a module-level statement binds, in a block it holds too:
    ``if sys.version_info >= (3, 13): import x`` binds ``x``."""
    if isinstance(node, (ast.If, *_TRIES, ast.With, ast.For, ast.While)):
        return {name for field in ('body', 'orelse', 'finalbody', 'handlers')
                for child in getattr(node, field, ()) for name in _defined_names(child)}
    if isinstance(node, ast.ExceptHandler):
        return {name for child in node.body for name in _defined_names(child)}
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return {(alias.asname or alias.name).partition('.')[0] for alias in node.names}
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    return {name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name)}


@functools.lru_cache(maxsize=None)
def _definitions(tree: ast.Module) -> dict[str, tuple[tuple[ast.stmt, tuple[str, ...]], ...]]:
    """For each top-level name, the statements of ``tree`` that bind it, in file order,
    each with the names it reads: :func:`_executed_nodes`' index."""
    found: dict[str, list[tuple[ast.stmt, tuple[str, ...]]]] = {}
    for statement in tree.body:
        defined = _defined_names(statement)
        if not defined:
            continue
        reads = tuple(node.id for node in ast.walk(statement)
                      if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load))
        for name in defined:
            found.setdefault(name, []).append((statement, reads))
    return {name: tuple(entries) for name, entries in found.items()}


@functools.lru_cache(maxsize=None)
def _import_time_nodes(scope: ast.Module | ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[ast.AST, ...]:
    """Every import and call that runs when ``scope`` runs, on import for a module: those
    outside the bodies of the functions it holds, and each decorator named bare, a call too."""
    # One walk that knows when it enters a function's body: walking each body on
    # its own would walk every nested one again.
    found: list[ast.AST] = []
    start = scope.body if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)) else [scope]
    todo: collections.deque[tuple[ast.AST, bool]] = collections.deque((node, False) for node in start)
    while todo:
        node, inside = todo.popleft()
        if not inside and isinstance(node, (ast.Import, ast.ImportFrom, ast.Call)):
            found.append(node)
        elif not inside and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.extend(decorator for decorator in node.decorator_list if isinstance(decorator, ast.Name))
        function = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
        for field, value in ast.iter_fields(node):
            within = inside or (function and field == 'body')
            if isinstance(value, ast.AST):
                todo.append((value, within))
            elif isinstance(value, list):
                todo.extend((item, within) for item in value if isinstance(item, ast.AST))
    return tuple(found)


@functools.lru_cache(maxsize=None)
def _functions(tree: ast.Module) -> dict[str, tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]]:
    """Each function ``tree`` defines outside a function or class, in a block such as
    ``if`` or ``try`` too, by name."""
    found: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    todo: list[ast.AST] = list(tree.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.setdefault(node.name, []).append(node)
        elif not isinstance(node, ast.ClassDef):
            todo.extend(child for child in ast.iter_child_nodes(node)
                        if isinstance(child, (ast.stmt, ast.excepthandler, _CASE)))
    return {name: tuple(functions) for name, functions in found.items()}


@functools.lru_cache(maxsize=None)
def _assigned(tree: ast.Module, function: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
    """The names ``function`` of ``tree`` assigns or deletes in its own scope."""
    scope_of = _scopes(tree)[0]
    return frozenset(node.id for node in ast.walk(function)
                     if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del))
                     and scope_of.get(id(node)) == id(function))


def _call_binding(tree: ast.Module, call: ast.Call, function: ast.FunctionDef | ast.AsyncFunctionDef,
                  binding: _Binding) -> _Binding:
    """What ``call``, run under ``binding``, binds ``function``'s parameters to: each it
    passes a string literal, or a parameter ``binding`` binds, that ``function`` does
    not assign."""
    arguments = function.args
    passed: list[tuple[str, ast.expr]] = []
    for arg, value in zip(arguments.posonlyargs + arguments.args, call.args):
        if isinstance(value, ast.Starred):  # ``f(*names)``: no position is known past it
            break
        passed.append((arg.arg, value))
    named = {arg.arg for arg in arguments.args + arguments.kwonlyargs}
    passed.extend((keyword.arg, keyword.value) for keyword in call.keywords if keyword.arg in named)
    assigned = _assigned(tree, function)
    found: set[tuple[tuple[int, str], ast.Constant]] = set()
    for param, value in passed:
        constant = _bound_constant(tree, value, binding)
        if constant is not None and param not in assigned:
            found.add(((id(function), param), constant))
    return frozenset(found)


def _executed_nodes(tree: ast.Module, names: frozenset[str] | None
                    ) -> tuple[list[tuple[ast.AST, _Binding]], list[ast.AST]]:
    """The nodes of ``tree`` that run when ``names`` of it are used, as two lists.

    The first is what runs on import, each node with its :data:`_Binding`: every
    import and every call outside a function, and those of each function of
    ``tree`` such a call names bare, a decorator included, followed from call to
    call. A parameter the call passes a string literal holds that string alone,
    unless the function assigns it. A method, ``__init__`` included, and a function
    passed as a value are not followed. The second is the definitions of ``names``,
    with the other top-level names those use. For :data:`None`, the whole module is
    the second.

    """
    if names is None:
        return [], [tree]
    on_import: list[tuple[ast.AST, _Binding]] = [(node, _UNBOUND) for node in _import_time_nodes(tree)]
    functions = _functions(tree)
    followed: set[tuple[int, _Binding]] = set()
    pending = list(on_import)
    while pending:
        node, binding = pending.pop()
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node, ast.Name):  # a decorator, called with the function alone
            name = node.id
        else:
            continue
        for function in functions.get(name, ()):
            bound = _call_binding(tree, node, function, binding) if isinstance(node, ast.Call) else _UNBOUND
            # Once per binding: one holds only literals ``tree`` spells, so a recursive call ends.
            if (id(function), bound) in followed:
                continue
            followed.add((id(function), bound))
            runs = [(child, bound) for child in _import_time_nodes(function)]
            on_import.extend(runs)
            pending.extend(runs)
    nodes: list[ast.AST] = []
    wanted: set[str] = set()
    todo: list[str] = list(names)
    index = _definitions(tree)
    while todo:
        name = todo.pop()
        if name in wanted:
            continue
        wanted.add(name)
        for statement, reads in index.get(name, ()):
            nodes.append(statement)
            todo.extend(reads)
    return on_import, nodes


def _interpreter_reads(node: ast.Compare) -> frozenset[str]:
    """What comparison ``node`` reads of the running interpreter, e.g. ``sys.version_info``, or ``version_info``
    imported bare."""
    found: set[str] = set()
    for operand in [node.left] + list(node.comparators):
        for part in ast.walk(operand):
            if isinstance(part, ast.Name) and part.id in _INTERPRETER_NAMES:
                found.add(part.id)
            elif (isinstance(part, ast.Attribute) and part.attr in _INTERPRETER_FACTS
                    and isinstance(part.value, ast.Name) and part.value.id in ('sys', 'platform')):
                found.add(f'{part.value.id}.{part.attr}')
    return frozenset(found)


def _compares_interpreter(node: ast.AST) -> bool:
    """Whether ``node`` compares the running interpreter, e.g. ``sys.version_info < (3, 13)``."""
    return isinstance(node, ast.Compare) and bool(_interpreter_reads(node))


#: The key :func:`_bindings` files a ``self.name`` or ``cls.name`` attribute under.
_SELF = -1


@functools.lru_cache(maxsize=None)
def _scopes(tree: ast.Module) -> tuple[dict[int, int], dict[int, int]]:
    """Each node's scope in ``tree``, and each scope's enclosing one, by ``id``.

    A scope is the module, a function or a lambda; a class body belongs to the
    scope around it, as its names are reached through ``self`` or ``cls``.

    """
    scope_of: dict[int, int] = {id(tree): id(tree)}
    parent: dict[int, int] = {}
    todo: list[tuple[ast.AST, int]] = [(tree, id(tree))]
    while todo:  # not recursion: a long ``'a' + 'b' + ...`` nests as deep as it is long
        node, scope = todo.pop()
        for child in ast.iter_child_nodes(node):
            scope_of[id(child)] = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                parent[id(child)] = scope
                todo.append((child, id(child)))
            else:
                todo.append((child, scope))
    return scope_of, parent


@functools.lru_cache(maxsize=None)
def _bindings(tree: ast.Module) -> dict[tuple[int, str], tuple[ast.AST, ...]]:
    """What each name of each scope of ``tree``, and each ``self.`` attribute, is bound to.

    Keyed by ``(scope, name)``, ``(_SELF, attribute)`` for an attribute of ``self``
    or ``cls``. An assignment binds its target to its value, a ``for`` loop or a
    comprehension its target to what it iterates, and a function's parameter to
    its default and to each argument the module passes it -- every one, since
    which call runs is not known.

    """
    scope_of = _scopes(tree)[0]
    found: dict[tuple[int, str], list[ast.AST]] = {}

    def bind(target: ast.AST, value: ast.AST) -> None:
        for node in ast.walk(target):
            if isinstance(node, ast.Name):
                found.setdefault((scope_of[id(node)], node.id), []).append(value)
            elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                  and node.value.id in ('self', 'cls')):
                found.setdefault((_SELF, node.attr), []).append(value)

    functions: dict[str, list[tuple[int, ast.arguments]]] = {}
    calls: list[ast.Call] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            calls.append(node)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                bind(target, node.value)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            bind(node.target, node.value)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            bind(node.target, node.iter)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.setdefault(node.name, []).append((id(node), node.args))
            for arg, default in zip(reversed(node.args.args), reversed(node.args.defaults)):
                found.setdefault((id(node), arg.arg), []).append(default)
    for call in calls:  # in the same walk's order, once every function is known
        for scope, arguments in functions.get(_called(call) or '', ()):
            params = [arg.arg for arg in arguments.posonlyargs + arguments.args]
            if params[:1] in (['self'], ['cls']) and isinstance(call.func, ast.Attribute):
                params = params[1:]
            for param, value in zip(params, call.args):
                found.setdefault((scope, param), []).append(value)
            if arguments.vararg is not None:
                found.setdefault((scope, arguments.vararg.arg), []).extend(call.args[len(params):])
            for keyword in call.keywords:
                if keyword.arg is not None:
                    found.setdefault((scope, keyword.arg), []).append(keyword.value)
    return {key: tuple(values) for key, values in found.items()}


def _bound_parameter(tree: ast.Module, node: ast.Name, binding: _Binding) -> ast.Constant | None:
    """The literal ``binding`` binds the parameter the name ``node`` reads, if it reads one."""
    if not binding:
        return None
    bound = dict(binding)
    bindings = _bindings(tree)
    scope_of, parent = _scopes(tree)
    scope = scope_of.get(id(node), id(tree))
    while (scope, node.id) not in bound:
        if (scope, node.id) in bindings or scope == id(tree):
            return None
        scope = parent[scope]
    return bound[(scope, node.id)]


def _bound_values(tree: ast.Module, node: ast.AST, binding: _Binding = _UNBOUND) -> tuple[ast.AST, ...]:
    """What the name or ``self.`` attribute ``node`` may hold, from its own scope outwards:
    for a parameter ``binding`` binds, its literal alone."""
    bindings = _bindings(tree)
    if isinstance(node, ast.Attribute):
        return bindings.get((_SELF, node.attr), ())
    assert isinstance(node, ast.Name)  # nosec: B101
    constant = _bound_parameter(tree, node, binding)
    if constant is not None:
        return (constant,)
    scope_of, parent = _scopes(tree)
    scope = scope_of.get(id(node), id(tree))
    while True:
        values = bindings.get((scope, node.id))
        if values is not None or scope == id(tree):
            return values or ()
        scope = parent[scope]


def _bound_constant(tree: ast.Module | None, node: ast.AST, binding: _Binding) -> ast.Constant | None:
    """The string literal ``node`` is: itself, or the one ``binding`` binds the parameter it names to."""
    if isinstance(node, ast.Constant):
        return node if isinstance(node.value, str) else None
    if tree is None or not isinstance(node, ast.Name):
        return None
    return _bound_parameter(tree, node, binding)


def _literal(tree: ast.Module | None, node: ast.AST, binding: _Binding) -> str | None:
    """The text ``node`` holds where it is fixed: a string literal, a parameter ``binding``
    binds to one, or an f-string of those."""
    if not isinstance(node, ast.JoinedStr):
        constant = _bound_constant(tree, node, binding)
        return None if constant is None else constant.value
    texts: list[str] = []
    for value in node.values:
        if isinstance(value, ast.FormattedValue):
            if value.conversion not in (-1, ord('s')) or value.format_spec is not None:
                return None  # ``f'{name!r}'`` or ``f'{name:>8}'``: not the text itself
            value = value.value
        text = _literal(tree, value, binding)
        if text is None:
            return None
        texts.append(text)
    return ''.join(texts)


def _imported_from(tree: ast.Module, path: pathlib.Path, name: str) -> tuple[pathlib.Path, str] | None:
    """Where ``tree`` imports ``name`` from, as the module's file and the name there."""
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for module, taken in _imports(node, path):
                found = _module_file(module)
                if found is not None and taken is not None:
                    for alias in node.names:
                        if (alias.asname or alias.name) == name and alias.name in taken:
                            return found, alias.name
    return None


def _flowing_strings(expressions: Iterable[ast.AST], path: pathlib.Path,
                     binding: _Binding = _UNBOUND) -> tuple[set[str], bool]:
    """The strings that may flow into ``expressions``, and whether a ``.py`` name is computed.

    Followed through :func:`_bindings`, a parameter ``binding`` binds holding its
    literal alone, and through a name imported from another repository module to its
    bindings there. An f-string of literals is no computed name. A repository
    module's attribute, ``helper.SCRIPT``, is not followed.

    """
    strings: set[str] = set()
    seen: set[tuple[pathlib.Path, int]] = set()
    origins: set[tuple[pathlib.Path, str]] = set()
    todo = [(expression, path) for expression in expressions]
    while todo:
        node, where = todo.pop()
        if (where, id(node)) in seen:
            continue
        seen.add((where, id(node)))
        bound = binding if where == path else _UNBOUND
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                strings.add(node.value)
        elif isinstance(node, ast.JoinedStr):
            text = _literal(_parse_module(where), node, bound)
            if text is not None:
                strings.add(text)
                continue
            for before, after in zip(node.values, node.values[1:]):
                # ``f'{name}.py'``: a file whose name is computed.
                if (isinstance(before, ast.FormattedValue) and isinstance(after, ast.Constant)
                        and str(after.value).startswith('.py')):
                    return strings, True
            todo.extend((value, where) for value in node.values)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            if isinstance(node, ast.Attribute):
                todo.append((node.value, where))
                if not (isinstance(node.value, ast.Name) and node.value.id in ('self', 'cls')):
                    continue  # ``sys.executable``: nothing this module binds
            tree = _parse_module(where)
            if tree is None:
                continue
            values = _bound_values(tree, node, bound)
            todo.extend((value, where) for value in values)
            origin = _imported_from(tree, where, node.id) if isinstance(node, ast.Name) else None
            if origin is not None and origin not in origins:
                origins.add(origin)
                todo.append((ast.Name(id=origin[1], ctx=ast.Load()), origin[0]))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            # ``ROOT / 'util' / 'milestone.py'`` names ``util/milestone.py``, not ``util``.
            parts: list[ast.expr] = []
            while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                parts.append(node.right)
                node = node.left
            parts.append(node)
            joined: list[str] = []
            for part in [*reversed(parts), None]:
                text = None if part is None else _literal(_parse_module(where), part, bound)
                if text is not None:
                    joined.append(text)
                    continue
                if joined:
                    strings.add('/'.join(joined))
                    joined = []
                if part is not None:
                    todo.append((part, where))
        elif isinstance(node, ast.Call):
            todo.extend((arg, where) for arg in node.args)
            todo.extend((keyword.value, where) for keyword in node.keywords)
            if isinstance(node.func, ast.Attribute):
                todo.append((node.func.value, where))
        elif not isinstance(node, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef)):
            todo.extend((child, where) for child in ast.iter_child_nodes(node))
    return strings, False


@functools.lru_cache(maxsize=None)
def _name_uses(tree: ast.Module) -> dict[str, frozenset[str] | None]:
    """For each name ``tree`` reads, the attributes it reads off it, :data:`None` once it is
    used bare."""
    nodes = [node for node in ast.walk(tree) if isinstance(node, (ast.Attribute, ast.Name))]
    values = {id(node.value) for node in nodes if isinstance(node, ast.Attribute)}
    used: dict[str, set[str] | None] = {}
    for node in nodes:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            found = used.setdefault(node.value.id, set())
            if found is not None:
                found.add(node.attr)
        elif isinstance(node, ast.Name) and id(node) not in values:
            used[node.id] = None
    return {name: None if attrs is None else frozenset(attrs) for name, attrs in used.items()}


def _imports(node: ast.AST, path: pathlib.Path,
             tree: ast.Module | None = None) -> list[tuple[str, frozenset[str] | None]]:
    """The modules an ``import`` statement runs, and the names it takes from each.

    A module bound to a name of its own -- ``from tests import _workflows as
    workflows`` -- gives the attributes ``tree`` reads off it.

    """
    if isinstance(node, ast.Import):
        return [(alias.name,
                 _name_uses(tree).get(alias.asname, frozenset()) if tree is not None and alias.asname else None)
                for alias in node.names]
    assert isinstance(node, ast.ImportFrom)  # nosec: B101
    module = node.module or ''
    if node.level:
        try:
            package = path.parent.relative_to(ROOT).parts
        except ValueError:  # a module outside the repository, as a test writes one
            package = ()
        package = package[:len(package) - node.level + 1]
        module = '.'.join(package + ((module,) if module else ()))
    found: list[tuple[str, frozenset[str] | None]] = []
    names: set[str] = set()
    for alias in node.names:
        # ``from tests import _workflows`` imports a module, not a name.
        if alias.name != '*' and _module_file(f'{module}.{alias.name}') is not None:
            taken = _name_uses(tree).get(alias.asname or alias.name, frozenset()) if tree is not None else None
            found.append((f'{module}.{alias.name}', taken))
        else:
            names.add(alias.name)
    if names:
        found.append((module, None if '*' in names else frozenset(names)))
    return found


def _latest_skip_comparisons(path: pathlib.Path, tree: ast.Module) -> frozenset[int]:
    """The comparisons, by ``id``, in each function :data:`_LATEST_SKIPS` names of ``tree``, parsed from ``path``,
    that read ``sys.version_info`` of the interpreter and nothing else."""
    try:
        names = _LATEST_SKIPS.get(path.relative_to(ROOT).as_posix(), frozenset())
    except ValueError:
        return frozenset()
    return frozenset(id(node) for name in names for function in _functions(tree).get(name, ())
                     for node in ast.walk(function)
                     if isinstance(node, ast.Compare) and _interpreter_reads(node) == {'sys.version_info'})


@functools.lru_cache(maxsize=None)
def _region_reach(path: pathlib.Path, names: frozenset[str] | None) -> tuple[bool, frozenset[_Region]]:
    """Whether the region of ``path`` that ``names`` runs varies by interpreter itself,
    and the regions of other repository files it runs.

    By the AST alone, and erring towards "varies": an unparsable file does, and so
    does an ``import_module`` or ``__import__`` whose target is computed, or a
    file run whose name is; a computed ``patch``, ``find_spec`` or ``run_module``
    target imports nothing here (:data:`_COMPUTED_IMPORTS`). A comparison counts
    in what the region defines, not in what merely runs on import: a ``skipIf`` on
    a class nothing asked for decides nothing here.

    """
    tree = _parse_module(path)
    if tree is None:
        return True, frozenset()
    modules: list[tuple[str, frozenset[str] | None]] = []
    files: set[pathlib.Path] = set()
    on_import, definitions = _executed_nodes(tree, names)
    skips = _latest_skip_comparisons(path, tree)
    # The roots nest -- a call inside a call that runs on import -- and overlap,
    # so each node is read once per binding, a definition's first, the one place
    # where a comparison counts.
    seen: set[tuple[int, _Binding]] = set()
    for root, binding, defined in ([(root, _UNBOUND, True) for root in definitions]
                                   + [(root, binding, False) for root, binding in on_import]):
        todo: collections.deque[ast.AST] = collections.deque([root])
        while todo:
            node = todo.popleft()
            if (id(node), binding) in seen:
                continue
            seen.add((id(node), binding))
            todo.extend(ast.iter_child_nodes(node))
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                modules.extend(_imports(node, path, tree))
            elif isinstance(node, ast.Call):
                # Both kinds where a name may hold either: ``x = mock.patch`` and ``x = subprocess.run``.
                through = referenced(node.func, _CALLS, _calls(tree))
                if through & _IMPORTING_CALLS:
                    first = node.args[0] if node.args else next(
                        (keyword.value for keyword in node.keywords
                         if keyword.arg in ('name', 'target', 'mod_name')), None)
                    target = None if first is None else _literal(tree, first, binding)
                    if target is not None:
                        modules.append((target, None))
                    elif through & _COMPUTED_IMPORTS:
                        return True, frozenset()
                if through & _RUNNING_CALLS:
                    strings, computed = _flowing_strings(
                        list(node.args) + [keyword.value for keyword in node.keywords], path, binding)
                    if computed or any(_IMPORT_TEXT.search(text) for text in strings):
                        return True, frozenset()
                    for text in strings:
                        if _DOTTED_NAME.match(text) and _module_file(text) is not None:
                            modules.append((text, None))
                        elif _PATH_TEXT.match(text):
                            files.update(_paths_named(text))
            elif _compares_interpreter(node) and defined and id(node) not in skips:
                return True, frozenset()
            elif isinstance(node, (ast.List, ast.Tuple)):
                # ``[sys.executable, '-m', 'dictdumper']``, the module spelt or held by a name
                values = [_literal(tree, element, binding) for element in node.elts]
                for first, element in zip(values, node.elts[1:]):
                    if first == '-m' and any(map(_is_package, _flowing_strings([element], path, binding)[0])):
                        return True, frozenset()

    regions: set[_Region] = {(file, None) for file in files}
    for module, taken in modules:
        if _is_package(module):
            return True, frozenset()
        found = _module_file(module)
        if found is not None:
            regions.add((found, taken))
    regions.discard((path, names))
    return False, frozenset(regions)


@functools.lru_cache(maxsize=None)
def varies_by_interpreter(path: pathlib.Path | str) -> bool:
    """Whether running the module at ``path``, absolute or relative to :data:`ROOT`, may
    give another answer on another interpreter.

    By the AST of the module and of the repository code it runs: whether any of it
    imports :data:`PROJECT_PIN_PACKAGE` -- an ``import`` at any depth, an
    ``import_module``, ``__import__``, ``mock.patch``, ``find_spec`` or ``runpy.run_module``
    naming it, first or by keyword, a child's ``import dictdumper`` or ``-m dictdumper``,
    the module spelt or held by a name, each call made by any name
    :func:`call_aliases` finds for it -- or compares
    ``sys.version_info``, ``sys.implementation`` or the like, but for the
    ``sys.version_info`` comparison in a skip :data:`_LATEST_SKIPS` names. A module taken names
    from runs as far as they need, and on import into each function of its own it
    calls by name, a parameter the call passes a string literal holding that string;
    a function it imports runs as a name taken, and a method it calls is not followed.
    A file or directory a string names runs whole when the string flows into a call
    that runs one, e.g. ``spec_from_file_location`` or ``subprocess.run``. A computed
    ``import_module`` or ``__import__`` argument, a computed ``.py`` name, or a file
    that cannot be parsed counts as importing the package; a computed ``patch``,
    ``find_spec`` or ``run_module`` target does not. Code computed for ``exec`` or
    ``eval`` is not read.

    """
    start = pathlib.Path(path)
    if not start.is_absolute():
        start = ROOT / start
    seen: set[_Region] = set()
    todo: list[_Region] = [(start.resolve(), None)]
    while todo:
        region = todo.pop()
        if region in seen:
            continue
        seen.add(region)
        reaches, regions = _region_reach(*region)
        if reaches:
            return True
        todo.extend(regions - seen)
    return False


def is_project_pin(path: pathlib.Path | str) -> bool:
    """Whether ``path``, absolute or relative to :data:`ROOT`, is a project pin: a test
    module under :file:`tests/`:data:`PROJECT_PINS_DIR` whose run does not
    :func:`vary by interpreter <varies_by_interpreter>`, so ``project-tests`` runs it
    once. Any other there runs in ``test``, on every leg and under coverage on one."""
    candidate = pathlib.Path(path)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    try:
        relative = candidate.relative_to(TESTS_ROOT / PROJECT_PINS_DIR)
    except ValueError:
        return False
    return (relative.name.startswith('test_') and relative.suffix == '.py' and candidate.is_file()
            and not varies_by_interpreter(candidate))


@functools.lru_cache(maxsize=1)
def project_pin_paths() -> tuple[str, ...]:
    """Every :func:`project pin <is_project_pin>`, relative to :data:`ROOT`, sorted: what
    :data:`PROJECT_PINS_SELECTOR` prints."""
    return tuple(sorted(path.relative_to(ROOT).as_posix()
                        for path in (TESTS_ROOT / PROJECT_PINS_DIR).rglob('test_*.py')
                        if is_project_pin(path)))
