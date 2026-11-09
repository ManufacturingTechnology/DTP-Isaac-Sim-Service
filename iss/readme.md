# AMT Digital Testbed Platform (DTP) Isaac Sim Service (ISS): the lib

`amt-dtp-iss` (import package `amt.dtp.iss`) is the Python interface to the AMT DTP Isaac Sim Service: pure Python,
no Isaac Sim dependency, so it runs in any Python 3.11+ environment, inside or outside Isaac Sim. The Isaac Sim
extension (`ise/` in this repository) carries it in its `pip_prebundle`, the co-processor (`iscp/`) depends on it as a
package, and client programs install it on their own. `amt` and `amt.dtp` are namespace packages shared by every
`amt-dtp-*` distribution.

Its modules, by domain:

- **`models`**: the shared pydantic models (assets, environments, workpieces, the service configuration) and
  `models.editing`, helpers for editing models in a UI.
- **`control`**: the control APIs: the server base every API is built on (`host`), automation components, the core
  and segment APIs with their clients, frame merging, the robot API with pose models and trajectory compiling, the
  kinematics service, transducer models, and the generator that emits typed Python clients from an API's schema
  (`codegen`).
- **`clients`**: the clients for the service's web APIs (`clients.service`) and for the co-processor
  (`clients.coprocessor`, with its request and response models).
- **`packaging`**: environment and asset packages (`environment`, `asset`), validation (`validation`) and cleanup
  (`cleanup`).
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
