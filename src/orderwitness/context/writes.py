"""Find the shared state a test writes, by reading its source with ``ast``.

Source is data: files are parsed, never imported or executed. Only literal
facts are recorded (environment key names, attribute targets, line numbers),
never the values a test assigns. Static findings are candidates, not evidence:
dynamic imports, fixtures and indirect calls are invisible here.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from orderwitness.models.base import StrictModel

MAX_SOURCE_BYTES = 2 * 1024 * 1024
_ENV_ITEM_METHODS = frozenset({"setdefault", "pop", "__setitem__", "__delitem__"})
_ENV_BULK_METHODS = frozenset({"update", "clear", "popitem"})
_ENV_FUNCTIONS = frozenset({"putenv", "unsetenv"})
_NOT_SHARED = frozenset({"self", "cls"})
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")


class WriteKind(StrEnum):
    ENV_KEY = "env_key"
    """Sets or removes one environment variable named by a string literal."""
    ENV_COMPUTED = "env_computed"
    """Changes the environment through a computed key or a bulk operation."""
    IMPORTED_ATTRIBUTE = "imported_attribute"
    """Assigns an attribute (or item) of something imported: a module, class or object."""
    MODULE_GLOBAL = "module_global"
    """Rebinds or mutates a global of the test module itself."""


class StateWrite(StrictModel):
    kind: WriteKind
    target: str | None = None
    """The key name or ``name.attr``; None when the key is computed."""
    line: int = Field(ge=1)
    via: str | None = None
    """The helper the write was found in, when it was not in the test itself."""


@dataclass(frozen=True)
class TestSource:
    """What the static reading of one test found."""

    found: bool
    writes: tuple[StateWrite, ...] = ()
    strings: frozenset[str] = frozenset()
    note: str | None = None


@dataclass
class _Module:
    tree: ast.Module
    os_names: frozenset[str]
    environ_names: frozenset[str]
    env_function_names: frozenset[str]
    getenv_names: frozenset[str]
    imported: frozenset[str]
    globals: frozenset[str]
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef]
    classes: dict[str, ast.ClassDef]


@dataclass
class SourceReader:
    """Reads tests under one project root, parsing each file once."""

    project: Path
    _modules: dict[Path, _Module | str] = field(default_factory=dict)

    def read(self, nodeid: str) -> TestSource:
        path_part, *names = nodeid.split("::")
        if not names:
            return TestSource(found=False, note="not a test function node ID")
        module = self._module(path_part)
        if isinstance(module, str):
            return TestSource(found=False, note=module)
        names[-1] = names[-1].split("[", 1)[0]
        located = _locate(module, names)
        if located is None:
            return TestSource(found=False, note="definition not found")
        function, owner = located
        writes: list[StateWrite] = []
        strings: set[str] = set()
        for setup_name, setup in _implicit_setup(module, owner):
            writes.extend(_writes(module, setup, via=setup_name))
            strings.update(_strings(setup))
        writes.extend(_writes(module, function, via=None))
        strings.update(_strings(function))
        for helper_name, helper in _helpers(module, function, owner):
            writes.extend(_writes(module, helper, via=helper_name))
            strings.update(_strings(helper))
        return TestSource(found=True, writes=tuple(writes), strings=frozenset(strings))

    def _module(self, relative: str) -> _Module | str:
        root = self.project.resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            return "outside the project"
        if path in self._modules:
            return self._modules[path]
        result: _Module | str
        if not path.is_file():
            result = "file not found"
        elif path.stat().st_size > MAX_SOURCE_BYTES:
            result = "file too large to read"
        else:
            try:
                result = _index(ast.parse(path.read_bytes(), filename=str(path)))
            except (SyntaxError, ValueError):
                result = "file does not parse under this Python"
        self._modules[path] = result
        return result


@dataclass(frozen=True)
class EnvRead:
    key: str
    line: int


class ModuleReading:
    """The static reading of one parsed module, for any function in it.

    Each function's findings are its own: nested functions and classes are read on their own.
    """

    def __init__(self, tree: ast.Module) -> None:
        self._module = _index(tree)

    def writes(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[StateWrite, ...]:
        return tuple(_writes(self._module, function, via=None))

    def env_reads(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[EnvRead, ...]:
        """Environment variables the function reads by a literal name, in source order."""
        found = (
            read
            for statement in _own_statements(function.body)
            for node in _shallow_walk(statement)
            if (read := _env_read(self._module, node)) is not None
        )
        return tuple(sorted(found, key=lambda read: (read.line, read.key)))

    def names(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
        """Identifier-like string literals in the function, such as a key passed to a helper."""
        found = (
            node.value
            for statement in _own_statements(function.body)
            for node in _shallow_walk(statement)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and _NAME.fullmatch(node.value)
        )
        return tuple(sorted(set(found)))


def _own_statements(statements: list[ast.stmt]) -> Iterator[ast.stmt]:
    for statement in statements:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        yield statement
        for body in _child_bodies(statement):
            yield from _own_statements(body)


def _env_read(module: _Module, node: ast.AST) -> EnvRead | None:
    """``os.environ[K]`` read, ``os.environ.get(K)``, ``os.getenv(K)`` or ``K in os.environ``."""
    key: ast.expr | None = None
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.ctx, ast.Load)
        and _is_environ(module, node.value)
    ):
        key = node.slice
    elif isinstance(node, ast.Call) and node.args:
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "get"
            and _is_environ(module, func.value)
        ) or _is_getenv(module, func):
            key = node.args[0]
    elif (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.In | ast.NotIn)
        and _is_environ(module, node.comparators[0])
    ):
        key = node.left
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return EnvRead(key=key.value, line=getattr(node, "lineno", 1))
    return None


def _is_getenv(module: _Module, func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id in module.getenv_names
    return isinstance(func, ast.Attribute) and func.attr == "getenv" and _is_os(module, func.value)


def _index(tree: ast.Module) -> _Module:
    os_names, environ_names, env_functions, imported = set(), set(), set(), set()
    getenv_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                imported.add(bound)
                if alias.name == "os":
                    os_names.add(bound)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound = alias.asname or alias.name
                imported.add(bound)
                if node.module == "os" and alias.name == "environ":
                    environ_names.add(bound)
                if node.module == "os" and alias.name in _ENV_FUNCTIONS:
                    env_functions.add(bound)
                if node.module == "os" and alias.name == "getenv":
                    getenv_names.add(bound)
    module_globals = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign)
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }
    return _Module(
        tree=tree,
        os_names=frozenset(os_names),
        environ_names=frozenset(environ_names),
        env_function_names=frozenset(env_functions),
        getenv_names=frozenset(getenv_names),
        imported=frozenset(imported),
        globals=frozenset(module_globals - imported),
        functions={
            n.name: n for n in tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        },
        classes={n.name: n for n in tree.body if isinstance(n, ast.ClassDef)},
    )


def _locate(
    module: _Module, names: list[str]
) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.ClassDef | None] | None:
    *class_path, function_name = names
    if not class_path:
        function = module.functions.get(function_name)
        return (function, None) if function else None
    scope: ast.ClassDef | None = module.classes.get(class_path[0])
    for name in class_path[1:]:
        if scope is None:
            return None
        scope = next(
            (n for n in scope.body if isinstance(n, ast.ClassDef) and n.name == name), None
        )
    if scope is None:
        return None
    for owner in _class_and_bases(module, scope, depth=5):
        method = _method(owner, function_name)
        if method is not None:
            return method, scope
    return None


def _class_and_bases(module: _Module, cls: ast.ClassDef, depth: int) -> Iterator[ast.ClassDef]:
    yield cls
    if depth == 0:
        return
    for base in cls.bases:
        if isinstance(base, ast.Name) and base.id in module.classes:
            yield from _class_and_bases(module, module.classes[base.id], depth - 1)


def _method(cls: ast.ClassDef, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    return next(
        (
            n
            for n in cls.body
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == name
        ),
        None,
    )


_MODULE_SETUP = ("setUpModule", "setup_module")
_CLASS_SETUP = ("setUpClass", "setup_class", "setUp", "setup_method", "setup")
SETUP_NAMES = frozenset(_MODULE_SETUP + _CLASS_SETUP)
"""Setup that runs before a test without the test calling it, for modules and classes."""


def _implicit_setup(
    module: _Module, owner: ast.ClassDef | None
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Setup that runs before the test without the test calling it: the module's, then the class's.

    A class's setup counts for every test in it, although ``setUpClass`` runs only before the
    first one; like every finding here, it is a hint for ordering suspects, not evidence.
    """
    for name in _MODULE_SETUP:
        function = module.functions.get(name)
        if function is not None:
            yield name, function
    if owner is None:
        return
    for name in _CLASS_SETUP:
        for cls in _class_and_bases(module, owner, depth=5):
            method = _method(cls, name)
            if method is not None:
                yield name, method
                break


def _helpers(
    module: _Module,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    owner: ast.ClassDef | None,
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Functions of the same module, and methods of the test's class, that the test calls."""
    seen: set[str] = set()
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        helper: ast.FunctionDef | ast.AsyncFunctionDef | None = None
        name = ""
        if isinstance(node.func, ast.Name):
            name = node.func.id
            helper = module.functions.get(name)
        elif (
            owner is not None
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in _NOT_SHARED
        ):
            name = node.func.attr
            for cls in _class_and_bases(module, owner, depth=5):
                helper = _method(cls, name)
                if helper is not None:
                    break
        if helper is not None and helper is not function and name not in seen:
            seen.add(name)
            yield name, helper


def _strings(function: ast.AST) -> Iterator[str]:
    for node in ast.walk(function):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def _writes(
    module: _Module, function: ast.FunctionDef | ast.AsyncFunctionDef, via: str | None
) -> Iterator[StateWrite]:
    env_restored = any(_restores_environ(module, d) for d in function.decorator_list)
    declared_global = {
        name for node in ast.walk(function) if isinstance(node, ast.Global) for name in node.names
    }
    local = _locals(function) - declared_global
    yield from _walk_writes(module, function.body, env_restored, declared_global, local, via)


def _walk_writes(
    module: _Module,
    statements: list[ast.stmt],
    env_restored: bool,
    declared_global: set[str],
    local: set[str],
    via: str | None,
) -> Iterator[StateWrite]:
    for statement in statements:
        if isinstance(statement, ast.With | ast.AsyncWith):
            restored = env_restored or any(
                _restores_environ(module, item.context_expr) for item in statement.items
            )
            yield from _walk_writes(module, statement.body, restored, declared_global, local, via)
            continue
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        for node in _shallow_walk(statement):
            yield from _node_writes(module, node, env_restored, declared_global, local, via)
        for body in _child_bodies(statement):
            yield from _walk_writes(module, body, env_restored, declared_global, local, via)


def _child_bodies(statement: ast.stmt) -> list[list[ast.stmt]]:
    """Nested statement blocks, in source order: body, handlers or cases, else, finally."""

    def block(name: str) -> list[list[ast.stmt]]:
        value = getattr(statement, name, None)
        if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
            return [value]
        return []

    bodies = block("body")
    bodies += [handler.body for handler in getattr(statement, "handlers", []) or []]
    bodies += [case.body for case in getattr(statement, "cases", []) or []]
    return bodies + block("orelse") + block("finalbody")


def _shallow_walk(statement: ast.stmt) -> Iterator[ast.AST]:
    """The statement's own expressions, without descending into nested statement bodies."""
    stack: list[ast.AST] = [statement]
    while stack:
        node = stack.pop()
        yield node
        for name, value in ast.iter_fields(node):
            nested_block = name in ("body", "orelse", "finalbody", "handlers", "cases")
            if nested_block and isinstance(value, list):
                continue
            children = value if isinstance(value, list) else [value]
            stack.extend(child for child in children if isinstance(child, ast.AST))


def _node_writes(
    module: _Module,
    node: ast.AST,
    env_restored: bool,
    declared_global: set[str],
    local: set[str],
    via: str | None,
) -> Iterator[StateWrite]:
    line = getattr(node, "lineno", 1)
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = list(node.targets)
    elif isinstance(node, ast.AugAssign | ast.AnnAssign) and getattr(node, "value", True):
        targets = [node.target]
    elif isinstance(node, ast.Delete):
        targets = list(node.targets)
    for target in _flatten(targets):
        if isinstance(target, ast.Subscript) and _is_environ(module, target.value):
            if not env_restored:
                yield _env_write(target.slice, line, via)
            continue
        root = _root_name(target)
        if root is None or root in _NOT_SHARED:
            continue
        if isinstance(target, ast.Name):
            if root in declared_global:
                yield StateWrite(kind=WriteKind.MODULE_GLOBAL, target=root, line=line, via=via)
        elif root in declared_global or (root in module.globals and root not in local):
            yield StateWrite(kind=WriteKind.MODULE_GLOBAL, target=root, line=line, via=via)
        elif root in module.imported and root not in local:
            yield StateWrite(
                kind=WriteKind.IMPORTED_ATTRIBUTE, target=_dotted(target), line=line, via=via
            )
    if isinstance(node, ast.Call):
        yield from _call_writes(module, node, env_restored, local, line, via)


def _call_writes(
    module: _Module,
    call: ast.Call,
    env_restored: bool,
    local: set[str],
    line: int,
    via: str | None,
) -> Iterator[StateWrite]:
    func = call.func
    if isinstance(func, ast.Attribute) and _is_environ(module, func.value):
        if env_restored:
            return
        if func.attr in _ENV_ITEM_METHODS and call.args:
            yield _env_write(call.args[0], line, via)
        elif func.attr == "update" and call.args and isinstance(call.args[0], ast.Dict):
            for key in call.args[0].keys:
                yield _env_write(key, line, via) if key is not None else _computed(line, via)
        elif func.attr == "update" and not call.args and call.keywords:
            for keyword in call.keywords:
                if keyword.arg is None:
                    yield _computed(line, via)
                else:
                    yield StateWrite(kind=WriteKind.ENV_KEY, target=keyword.arg, line=line, via=via)
        elif func.attr in _ENV_BULK_METHODS:
            yield _computed(line, via)
        return
    if _is_env_function(module, func) and call.args and not env_restored:
        yield _env_write(call.args[0], line, via)
        return
    if (
        isinstance(func, ast.Name)
        and func.id == "setattr"
        and len(call.args) >= 2
        and isinstance(call.args[0], ast.Name)
        and call.args[0].id in module.imported
        and call.args[0].id not in local
    ):
        attr = call.args[1]
        name = attr.value if isinstance(attr, ast.Constant) and isinstance(attr.value, str) else "?"
        yield StateWrite(
            kind=WriteKind.IMPORTED_ATTRIBUTE,
            target=f"{call.args[0].id}.{name}",
            line=line,
            via=via,
        )


def _env_write(key: ast.expr | None, line: int, via: str | None) -> StateWrite:
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return StateWrite(kind=WriteKind.ENV_KEY, target=key.value, line=line, via=via)
    return _computed(line, via)


def _computed(line: int, via: str | None) -> StateWrite:
    return StateWrite(kind=WriteKind.ENV_COMPUTED, line=line, via=via)


def _is_environ(module: _Module, node: ast.expr) -> bool:
    if isinstance(node, ast.Name):
        return node.id in module.environ_names
    return isinstance(node, ast.Attribute) and node.attr == "environ" and _is_os(module, node.value)


def _is_env_function(module: _Module, func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id in module.env_function_names
    return (
        isinstance(func, ast.Attribute)
        and func.attr in _ENV_FUNCTIONS
        and _is_os(module, func.value)
    )


def _is_os(module: _Module, node: ast.expr) -> bool:
    """``os`` itself, or ``pkg.os``: the os module reached through an imported module."""
    if isinstance(node, ast.Name):
        return node.id in module.os_names
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "os"
        and isinstance(node.value, ast.Name)
        and node.value.id in module.imported
    )


def _restores_environ(module: _Module, expr: ast.expr) -> bool:
    """Whether ``expr`` is ``patch.dict(os.environ, ...)``, which restores on exit."""
    if not isinstance(expr, ast.Call):
        return False
    func = expr.func
    if not (isinstance(func, ast.Attribute) and func.attr == "dict"):
        return False
    if not (
        (isinstance(func.value, ast.Name) and func.value.id == "patch")
        or (isinstance(func.value, ast.Attribute) and func.value.attr == "patch")
    ):
        return False
    if not expr.args:
        return False
    first = expr.args[0]
    return _is_environ(module, first) or (
        isinstance(first, ast.Constant) and first.value == "os.environ"
    )


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names = {a.arg for a in [*function.args.args, *function.args.kwonlyargs]}
    names.update(a.arg for a in (function.args.vararg, function.args.kwarg) if a)
    names.update(a.arg for a in function.args.posonlyargs)
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add((node.asname or node.name).split(".")[0])
    return names


def _flatten(targets: list[ast.expr]) -> Iterator[ast.expr]:
    for target in targets:
        if isinstance(target, ast.Tuple | ast.List):
            yield from _flatten(list(target.elts))
        elif isinstance(target, ast.Starred):
            yield from _flatten([target.value])
        else:
            yield target


def _root_name(target: ast.expr) -> str | None:
    node = target
    while isinstance(node, ast.Attribute | ast.Subscript):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _dotted(target: ast.expr) -> str:
    parts: list[str] = []
    node = target
    while isinstance(node, ast.Attribute | ast.Subscript):
        parts.append(node.attr if isinstance(node, ast.Attribute) else "[]")
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts)).replace(".[]", "[]")
