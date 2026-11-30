# AMT Digital Testbed Platform (DTP) Isaac Sim Service (ISS): the lib

`amt-dtp-iss` (import package `amt.dtp.iss`) is the Python interface to the AMT DTP Isaac Sim Service: pure Python,
no Isaac Sim dependency, so it runs in any Python 3.11+ environment, inside or outside Isaac Sim. The Isaac Sim
extension (`ise/` in this repository) carries it in its `pip_prebundle`, the co-processor (`iscp/`) depends on it as a
package, and client programs install it on their own. `amt` and `amt.dtp` are namespace packages shared by every
`amt-dtp-*` distribution.

Its modules, by domain:

- **`models`**: the shared pydantic models: the service configuration (`configuration`), workpieces and their
  materials (`workpiece`), the geometry workpieces are spawned from (`geometry`); all re-exported by the package.
- **`control`**: the control APIs: the server base every API is built on (`host`), automation components, the core
  and segment APIs with their clients, frame merging, the robot API with pose models and trajectory compiling, the
  kinematics service, transducer models, the generator that emits typed Python clients from an API's schema
  (`codegen`), and the segment servers that serve a segment over MQTT, Kafka (the `kafka` extra) and Modbus (the
  `modbus` extra) in place of the HTTP Segment API (`segment.servers`, `segment.mqtt`, `segment.kafka`, `segment.modbus`).
- **`client`**: the Management API's client (`client.management`, `ManagementClient`) and for the co-processor
  (`client.coprocessor`, with its request and response models).
- **`packaging`**: environment and asset packages (`environment`, `asset`), validation (`validation`), cleanup
  (`cleanup`), and the behavior script model (`scripts`).
- **`iiot`**: the adapters behavior scripts use to connect a simulated cell to the plant's data: MQTT (`mqtt`, on
  `paho-mqtt`) and MTConnect (`mtconnect`).
- **`coprocessor`**: the launcher that starts and supervises the co-processor process (`_launcher`); the host
  application supplies the folder, the platform and its interpreter.

A module with a leading underscore (`models._editing`, `packaging._loader`, `coprocessor._launcher`) is **private**:
code only the extension uses, kept here so that plain Python tests it; not part of the lib's interface.
- **`geometry`**, **`devices`** (the SpaceMouse HID reader) and **`logging`**.

Online documentation: [https://iss.amt.onl/](https://iss.amt.onl/).

## Installation

Wheels are attached to the releases of the
[DTP-Isaac-Sim-Service](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/) repository:

```bash
pip install amt_dtp_iss-<version>-py3-none-any.whl            # clients
pip install "amt_dtp_iss-<version>-py3-none-any.whl[server]"  # hosting the control APIs (FastAPI, uvicorn)
```

For development, from this directory:

```bash
pip install -e ".[dev]"
```

## Build and test

`make` (Linux, or WSL on Windows) builds `dist/amt_dtp_iss-<version>-py3-none-any.whl`; `make test` installs the
wheel with the `server` extra into a throwaway environment and runs `tests/`. On Windows, `test.bat` runs the tests.
The version comes from the extension's `extension.toml`, through a build-time `VERSION` file (not tracked) into the
wheel's metadata; at runtime `amt.dtp.iss.__version__` reads it from the installed package.

## License

Apache License 2.0. The wheel carries `LICENSE.TXT` and `NOTICE`; the packages it depends on are listed, with their
licenses, in `THIRD-PARTY-NOTICES.md`.
