"""The coprocessor's boundary is engine-neutral (build spec C5, ADR-0032): its own code imports from the lib only the
`geometry` domain, the models it serves (`models`), the coprocessor client types (`client`) and `logging`; never
`control`, `packaging` or `devices`, never a private module (a leading underscore, ADR-0049); and nothing from Isaac Sim (`pxr`, `omni`, `isaacsim`, `carb`). Enforced here
by reading the installed package's sources."""
import ast
from pathlib import Path

import amt.dtp.iscp

ALLOWED_LIB_MODULES = {"geometry", "models", "client", "logging"}
ISAAC_MODULES = {"pxr", "omni", "isaacsim", "carb"}


def _imports(tree: ast.AST):
    """Every imported dotted name anywhere in the module (module level or nested)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module


def _sources():
    root = Path(next(iter(amt.dtp.iscp.__path__)))
    for path in sorted(root.rglob("*.py")):
        yield path.relative_to(root).as_posix(), ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_coprocessor_imports_only_allowed_lib_domains():
    offenders = []
    for name, tree in _sources():
        for module in _imports(tree):
            if module == "amt.dtp.iss" or module.startswith("amt.dtp.iss."):
                domain = module[len("amt.dtp.iss."):].split(".")[0] if module != "amt.dtp.iss" else ""
                if domain not in ALLOWED_LIB_MODULES or any(part.startswith("_") for part in module.split(".")):
                    offenders.append(f"{name}: {module}")
    assert not offenders, "\n".join(offenders)


def test_coprocessor_uses_the_lib_at_all():
    """Guards the test above against an empty match: the coprocessor does import the lib."""
    assert any(module.startswith("amt.dtp.iss") for _, tree in _sources() for module in _imports(tree))


def test_coprocessor_imports_nothing_from_isaac_sim():
    offenders = []
    for name, tree in _sources():
        for module in _imports(tree):
            if module.split(".")[0] in ISAAC_MODULES:
                offenders.append(f"{name}: {module}")
    assert not offenders, "\n".join(offenders)
