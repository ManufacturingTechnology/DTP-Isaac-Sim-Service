"""The behavior script model (`amt.dtp.iss.packaging.scripts`) and the module loader (`amt.dtp.iss.packaging._loader`) on script files in a temp
folder: loading, the package hierarchy and relative imports, reloading after an edit, errors, and no collisions
between same-named scripts in different folders."""
import os
import sys
import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from amt.dtp.iss.packaging._loader import ModuleLoader
from amt.dtp.iss.packaging.scripts import BehaviorModel


@pytest.fixture(autouse=True)
def unload_everything():
    ModuleLoader.unload_all()
    yield
    ModuleLoader.unload_all()


def write(path: Path, source: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return str(path)


def touch_later(path: str) -> None:
    """Make the file look edited: a modification time after the one the loader recorded."""
    later = os.path.getmtime(path) + 2.0
    os.utime(path, (later, later))


# ---- the model -----------------------------------------------------------------------------------------------


def test_behavior_model_keys_and_schema():
    model = BehaviorModel(script_path="scripts/mill.py")
    assert model.script_path == Path("scripts/mill.py")
    assert BehaviorModel.custom_data_key == "amt:dtp:behavior:data"
    assert BehaviorModel.config_custom_data_key == "amt:dtp:behavior:config"
    assert BehaviorModel.model_name == "Behavior"
    assert BehaviorModel.model_json_schema()["properties"]["script_path"]["extensions"] == [".py"]
    with pytest.raises(ValidationError):
        BehaviorModel()
    with pytest.raises(ValidationError):
        model.script_path = 3


# ---- loading --------------------------------------------------------------------------------------------------


def test_load_a_standalone_script(tmp_path):
    path = write(tmp_path / "mill.py", "VALUE = 1\n\nclass Mill:\n    pass\n")
    module = ModuleLoader.load(path)
    assert module.VALUE == 1 and module.Mill.__module__ == module.__name__
    assert module.__name__.startswith("amt_dtp_") and module.__name__.endswith(".mill")
    assert module.__file__ == path and module.__last_modified_time__ == os.path.getmtime(path)
    assert sys.modules[module.__name__] is module
    assert module.__name__ in ModuleLoader.get_loaded()


def test_names_from_paths():
    assert ModuleLoader.module_name("/testbeds/cell-1/mill-cell.py") == "mill_cell"
    assert ModuleLoader.package_name("C:/testbeds/cell.v2/mill.py") == "C__testbeds_cell_v2"
    with pytest.raises(TypeError):
        ModuleLoader.module_name(Path("x.py"))


def test_relative_imports_across_the_package_hierarchy(tmp_path):
    """A script in assets/mill/ importing from its sibling package assets/_global/ (the testbeds' layout)."""
    write(tmp_path / "assets" / "__init__.py", "")
    write(tmp_path / "assets" / "_global" / "__init__.py", "")
    write(tmp_path / "assets" / "_global" / "parts.py", "BOLT = 'M8'\n")
    write(tmp_path / "assets" / "mill" / "__init__.py", "PACKAGE_LOADED = True\n")
    write(tmp_path / "assets" / "mill" / "helpers.py", "def speed():\n    return 42\n")
    path = write(tmp_path / "assets" / "mill" / "mill.py",
                 "from .._global.parts import BOLT\nfrom .helpers import speed\nRESULT = (BOLT, speed())\n")
    module = ModuleLoader.load(path)
    assert module.RESULT == ("M8", 42)
    assert module.__name__.endswith(".assets.mill.mill")
    package = sys.modules[module.__package__]
    assert package.PACKAGE_LOADED is True, "the real packages' __init__ modules ran"
    loaded = ModuleLoader.get_loaded()
    assert all(name.startswith("amt_dtp_") for name in loaded)
    assert any(name.endswith(".assets._global.parts") for name in loaded)


def test_single_level_relative_import_outside_any_package(tmp_path):
    write(tmp_path / "helpers.py", "GAIN = 2\n")
    path = write(tmp_path / "cell.py", "from .helpers import GAIN\nDOUBLE = GAIN * 2\n")
    assert ModuleLoader.load(path).DOUBLE == 4


def test_same_named_scripts_in_different_folders_do_not_collide(tmp_path):
    a = write(tmp_path / "testbed_a" / "cell.py", "WHO = 'a'\n")
    b = write(tmp_path / "testbed_b" / "cell.py", "WHO = 'b'\n")
    module_a = ModuleLoader.load(a)
    module_b = ModuleLoader.load(b)
    assert module_a.WHO == "a" and module_b.WHO == "b"
    assert module_a.__name__ != module_b.__name__
    assert sys.modules[module_a.__name__].WHO == "a"


def test_reload_after_an_edit(tmp_path):
    path = write(tmp_path / "cell.py", "VALUE = 1\n")
    first = ModuleLoader.load(path)
    assert ModuleLoader.get_modified_modules() == []
    write(tmp_path / "cell.py", "VALUE = 2\n")
    touch_later(path)
    assert ModuleLoader.get_modified_modules() == [path]
    reloaded = ModuleLoader.reload_modified_modules()
    assert reloaded == [path]
    second = sys.modules[first.__name__]
    assert second is not first and second.VALUE == 2
    assert ModuleLoader.get_modified_modules() == []


def test_an_edited_helper_module_is_also_detected(tmp_path):
    helper = write(tmp_path / "helpers.py", "GAIN = 2\n")
    path = write(tmp_path / "cell.py", "from .helpers import GAIN\n")
    ModuleLoader.load(path)
    assert ModuleLoader.get_modified_modules() == []
    touch_later(helper)
    assert ModuleLoader.get_modified_modules() == [helper]


def test_a_stale_bytecode_cache_is_not_used(tmp_path):
    path = write(tmp_path / "cell.py", "VALUE = 1\n")
    ModuleLoader.load(path)
    import importlib.util
    pyc = Path(importlib.util.cache_from_source(path))
    pyc.parent.mkdir(exist_ok=True)
    pyc.write_bytes(b"stale")
    write(tmp_path / "cell.py", "VALUE = 2\n")
    assert ModuleLoader.load(path).VALUE == 2
    # The stale cache is gone; Python may have written a fresh one in its place (it does on Linux, V 2026-11-30)
    assert not pyc.exists() or pyc.read_bytes() != b"stale"


# ---- errors ---------------------------------------------------------------------------------------------------


def test_a_syntax_error_in_the_script_is_raised_and_leaves_nothing_registered(tmp_path):
    path = write(tmp_path / "broken.py", "def (:\n")
    with pytest.raises(SyntaxError):
        ModuleLoader.load(path)
    assert not any(name.endswith(".broken") for name in ModuleLoader.get_loaded())


def test_an_error_while_the_script_runs_is_raised(tmp_path):
    path = write(tmp_path / "failing.py", "raise RuntimeError('no robot')\n")
    with pytest.raises(RuntimeError, match="no robot"):
        ModuleLoader.load(path)


def test_path_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        ModuleLoader.load(str(tmp_path / "missing.py"))
    with pytest.raises(IsADirectoryError):
        ModuleLoader.load(str(tmp_path))
    with pytest.raises(TypeError):
        ModuleLoader.load(tmp_path / "x.py")


# ---- unloading ------------------------------------------------------------------------------------------------


def test_unload_and_unload_all(tmp_path):
    module = ModuleLoader.load(write(tmp_path / "cell.py", "VALUE = 1\n"))
    assert ModuleLoader.unload("os") is False, "only this loader's modules"
    assert ModuleLoader.unload(module.__name__) is True
    assert module.__name__ not in sys.modules
    assert ModuleLoader.unload(module.__name__) is False
    ModuleLoader.load(write(tmp_path / "other.py", "VALUE = 1\n"))
    ModuleLoader.unload_all()
    assert ModuleLoader.get_loaded() == {}
    with pytest.raises(TypeError):
        ModuleLoader.unload(3)
