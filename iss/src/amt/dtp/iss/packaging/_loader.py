"""The behavior script loader (`ModuleLoader`): imports a script file as a module, with the package hierarchy it
lives in and hot reloading. Private (the leading underscore, ADR-0049): only the extension loads scripts; the
loader lives in the lib so that plain Python tests it (`iss/tests/test_packaging_scripts.py`). The model a prim
stores to name its script is the public `packaging.scripts.BehaviorModel`.

Split out of `packaging/scripts.py` on 2026-11-10; moved from the extension's `entity/behavior.py` the same day
(`load` takes the path alone since then; its two other arguments were unused).
"""
import importlib
import importlib.machinery
import importlib.util
import os
import sys
import types
from pathlib import Path
from typing import ClassVar, Dict, List


class ModuleLoader:
    """Imports behavior script files as modules, under a synthetic top-level package so that two scripts with the
    same name in different folders never collide, with the real package hierarchy (every folder with an
    `__init__.py` above the script) imported beneath it so relative imports resolve, including ones that climb to a
    parent package. Every module it loads carries `__last_modified_time__`, which `get_modified_modules` compares
    with the file for hot reloading."""

    _package_prefix: ClassVar[str] = "amt_dtp_"

    @staticmethod
    def get_loaded() -> Dict[str, types.ModuleType]:
        """The modules this loader has loaded (and the packages it created), by name."""
        loaded_modules = {}
        for name in list(sys.modules.keys()):
            if ModuleLoader._package_prefix in name:
                loaded_modules[name] = sys.modules[name]
        return loaded_modules

    @staticmethod
    def unload(module_name: str) -> bool:
        if not isinstance(module_name, str):
            raise TypeError("module_name must be a str")

        if not module_name.startswith(ModuleLoader._package_prefix):
            return False
        if module_name in sys.modules:
            del sys.modules[module_name]
            return True
        return False

    @staticmethod
    def unload_all() -> None:
        for module_name in ModuleLoader.get_loaded():
            ModuleLoader.unload(module_name)

    @staticmethod
    def package_name(script_path: str) -> str:
        """The flat package name of a script outside any package: its folder, as one identifier segment."""
        if not isinstance(script_path, str):
            raise TypeError("script_path must be a str")
        return ModuleLoader._flatten_path(str(Path(script_path).parent))

    @staticmethod
    def module_name(script_path: str) -> str:
        """The module name of a script: its file name without the extension, dashes as underscores."""
        if not isinstance(script_path, str):
            raise TypeError("script_path must be a str")
        return str(Path(script_path).stem).replace("-", "_")

    @staticmethod
    def load(module_path: str) -> types.ModuleType:
        """Import the script at ``module_path`` as a module (again, if it was loaded before: a reload) and return
        it. A script that fails to import raises what Python raised (a `SyntaxError`, an `ImportError`, ...)."""
        if not isinstance(module_path, str):
            raise TypeError("module_path must be a str")
        if not os.path.exists(module_path):
            raise FileNotFoundError(f"no file at {module_path}")
        if not os.path.isfile(module_path):
            raise IsADirectoryError(f"{module_path} is not a file")

        # The directory where the module is located
        module_dir = os.path.dirname(module_path)
        module_name = ModuleLoader.module_name(module_path)

        # Discover the package hierarchy the script lives in by walking up the
        #   directory tree for as long as each directory is a package (contains
        #   an __init__.py). This is what lets relative imports that traverse
        #   PARENT packages resolve (e.g. `from .._global.parts import x` in
        #   assets/mill/mill.py reaching its sibling assets/_global/), not just
        #   single-level relative imports.
        package_dirs: List[str] = []
        search_dir = module_dir
        while os.path.isfile(os.path.join(search_dir, "__init__.py")):
            package_dirs.insert(0, search_dir)
            parent = os.path.dirname(search_dir)
            if parent == search_dir:
                break
            search_dir = parent

        if package_dirs:
            # `source_root` is the directory just above the top-most package; it
            #   is where the on-disk package hierarchy is rooted.
            source_root = os.path.dirname(package_dirs[0])
            # A synthetic, collision-free namespace package anchored at the
            #   source root (two different testbeds may both contain an `assets`
            #   package, so the real names cannot live at the top of sys.modules).
            #   The real directory names hang beneath it, so the dotted module
            #   path mirrors the on-disk layout and relative imports resolve.
            root_ns = ModuleLoader._package_prefix + ModuleLoader._flatten_path(source_root)
            if root_ns not in sys.modules:
                ModuleLoader._make_namespace_package(root_ns, source_root)
            # Import each real package in the chain so their __init__.py modules
            #   execute and they register under their true dotted names.
            package_name = root_ns
            for package_dir in package_dirs:
                package_name = f"{package_name}.{os.path.basename(package_dir)}"
                if package_name not in sys.modules:
                    importlib.import_module(package_name)
        else:
            # Script is not part of a package: expose its own directory as a flat
            #   namespace package so single-level relative imports still work.
            package_name = ModuleLoader._package_prefix + ModuleLoader.package_name(module_path)
            if package_name not in sys.modules:
                ModuleLoader._make_namespace_package(package_name, module_dir)

        full_module_name = f"{package_name}.{module_name}"

        # Load the module from the path
        spec = importlib.util.spec_from_file_location(full_module_name, module_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load module from {module_path}")
        module = importlib.util.module_from_spec(spec)
        module.__package__ = package_name
        module.__file__ = module_path
        module.__last_modified_time__ = os.path.getmtime(module_path)

        # Remove __pycache__ .pyc files for default + optimization levels: a stale one would be used by a hot reload
        # instead of the newest .py
        for opt in (None, "1", "2"):
            try:
                pyc = importlib.util.cache_from_source(module_path, optimization=opt)
                if pyc and os.path.exists(pyc):
                    os.remove(pyc)
            except Exception:
                pass  # best-effort

        # Register the module before executing it, as import does, so that the script's own relative imports and
        # a module that imports it by name find it
        sys.modules[full_module_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[full_module_name]
            raise

        # Make sure each module has a last loaded time assigned
        for loaded_module in ModuleLoader.get_loaded().values():
            if hasattr(loaded_module, "__last_modified_time__"):
                continue
            if getattr(loaded_module, "__file__", None) is None:
                continue
            if not os.path.isfile(loaded_module.__file__):
                continue
            loaded_module.__last_modified_time__ = os.path.getmtime(loaded_module.__file__)

        return module

    @staticmethod
    def get_modified_modules() -> List[str]:
        """The paths of the loaded modules whose file changed since they were loaded (empty when none did)."""
        modified: List[str] = []
        for module in ModuleLoader.get_loaded().values():
            if not hasattr(module, "__last_modified_time__"):
                continue
            module_path = getattr(module, "__file__", None)
            if module_path is None or not os.path.isfile(module_path):
                continue
            if os.path.getmtime(module_path) <= module.__last_modified_time__:
                continue
            modified.append(module_path)
        return modified

    @staticmethod
    def reload_modified_modules() -> List[str]:
        """Reload every modified module (`get_modified_modules`) and return their paths."""
        modified = ModuleLoader.get_modified_modules()
        for module_path in modified:
            ModuleLoader.load(module_path)
        return modified

    @staticmethod
    def _flatten_path(path: str) -> str:
        # Collapse a filesystem path into a single, valid package-name segment.
        #   Dots must be replaced too, otherwise they read as package separators
        #   and break relative-import resolution.
        return (path.replace("/", "_").replace("-", "_").replace("\\", "_")
                    .replace(":", "_").replace(".", "_"))

    @staticmethod
    def _make_namespace_package(name: str, dir_path: str) -> types.ModuleType:
        # Create a namespace package whose submodules are searched for in dir_path,
        #   so that imports of its children (relative or absolute) resolve.
        pkg = types.ModuleType(name)
        pkg.__path__ = [dir_path]
        pkg.__package__ = name
        spec = importlib.machinery.ModuleSpec(name, loader=None, is_package=True)
        spec.submodule_search_locations = [dir_path]
        pkg.__spec__ = spec
        sys.modules[name] = pkg
        return pkg
