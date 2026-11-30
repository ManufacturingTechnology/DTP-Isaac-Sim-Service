import importlib
import subprocess
import sys

import pytest


@pytest.mark.parametrize("module", [
    "amt.dtp.iss.client.management",
    "amt.dtp.iss.client.coprocessor",
    "amt.dtp.iss.models",
    "amt.dtp.iss.logging",
    "amt.dtp.iss.control.component",
    "amt.dtp.iss.control.codegen",
    "amt.dtp.iss.control.core.models",
    "amt.dtp.iss.control.core.client",
    "amt.dtp.iss.control.transducer.models",
    "amt.dtp.iss.control.segment.models",
    "amt.dtp.iss.control.segment.engine",
    "amt.dtp.iss.control.segment.client",
    "amt.dtp.iss.devices.spacemouse",
    "amt.dtp.iss.devices.spacemouse.hid",
    "amt.dtp.iss.devices.spacemouse.linux",
    "amt.dtp.iss.iiot.mqtt",
    "amt.dtp.iss.iiot.mtconnect",
    "amt.dtp.iss.coprocessor._launcher",
    "amt.dtp.iss.packaging.scripts",
    "amt.dtp.iss.packaging._loader",
    "amt.dtp.iss.models.configuration",
    "amt.dtp.iss.models.workpiece",
    "amt.dtp.iss.models.geometry",
    "amt.dtp.iss.models._editing",
    "amt.dtp.iss.control.transducer.declarations",
    "amt.dtp.iss.control.segment.servers",
    "amt.dtp.iss.control.segment.registers",
    "amt.dtp.iss.control.segment.mqtt",
    "amt.dtp.iss.control.segment.kafka",
    "amt.dtp.iss.control.segment.modbus",
    "amt.dtp.iss.control._ros2",
])
def test_import(module):
    importlib.import_module(module)


def test_client_does_not_need_server_dependencies():
    # The client must work without the server extra (fastapi, uvicorn).
    code = (
        "import sys; import amt.dtp.iss.control.core.client, amt.dtp.iss.control.segment.client, "
        "amt.dtp.iss.control.segment.engine; "
        "sys.exit(1 if 'fastapi' in sys.modules or 'uvicorn' in sys.modules else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
