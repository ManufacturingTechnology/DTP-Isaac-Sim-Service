# Third-Party Notices: the extension (`amt.dtp.ise`)

The extension's own code is licensed under the Apache License 2.0 (`LICENSE.TXT`; attribution in `NOTICE`). The build
copies `LICENSE.TXT` and `NOTICE` into the extension zip, and writes the zip's `THIRD-PARTY-NOTICES.md` from this
file plus a generated section, "Bundled coprocessor packages (platform zips only)", for the coprocessor's Python
packages that the platform zips carry (`.github/scripts/generate-notices.py`, from the packages' metadata and
`notices-extra.toml`).

## Included in every extension zip

| Component | Where in the zip | License |
|---|---|---|
| Eclipse Paho MQTT Python Client 2.1.0 | `pip_prebundle/paho` | Eclipse Distribution License 1.0 (chosen from its dual EPL-2.0 / EDL-1.0 licensing); text below |
| kafka-python 3.0.13 (the lib's `kafka` extra: the Kafka transport) | `pip_prebundle/kafka` | Apache License 2.0 (the same text as `LICENSE.TXT`); notice below |
| pymodbus 3.16.2 (the lib's `modbus` extra: the Modbus transport) | `pip_prebundle/pymodbus` | BSD-3-Clause; text below |
| The documentation site | `docs/` | see `docs/THIRD-PARTY-NOTICES.md` in the zip (the theme and its bundled scripts) |
| The co-processor wheel and its installer scripts | `coprocessor/` | AMT, Apache-2.0; the wheel includes no third-party code (see `coprocessor/THIRD-PARTY-NOTICES.md`); its dependencies are in a platform zip's bundle (the generated section at the end) or installed from PyPI on first start from the unbundled zip |
| The library (`amt.dtp.iss`, the lib wheel) | `pip_prebundle/amt/dtp/iss/` (and a copy of the wheel in `coprocessor/`) | AMT, Apache-2.0 |

Eclipse Paho MQTT Python Client (https://github.com/eclipse-paho/paho.mqtt.python), redistributed under:

```text
Eclipse Distribution License - v 1.0

Copyright (c) 2007, Eclipse Foundation, Inc. and its licensors.

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

  Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

  Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

  Neither the name of the Eclipse Foundation, Inc. nor the names of its
  contributors may be used to endorse or promote products derived from this
  software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

kafka-python (https://github.com/dpkp/kafka-python), Copyright the kafka-python authors, redistributed under the
Apache License, Version 2.0: the license text is the extension's own `LICENSE.TXT`; the package ships no NOTICE file.

pymodbus (https://github.com/pymodbus-dev/pymodbus), redistributed under:

```text
Copyright 2008-2025 Pymodbus

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:
1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.
3. The name of the author may not be used to endorse or promote products
   derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE AUTHOR ``AS IS'' AND ANY EXPRESS OR
IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES
OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.
IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT,
INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT
NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF
THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Referenced, not included

The extension needs these at run time; they are not in the zip. Users obtain them from their publishers, under the
publishers' terms.

| Component | How it is obtained | License |
|---|---|---|
| NVIDIA Isaac Sim (the version in `config/isaac-sim.toml`, the environment record), Omniverse Kit, and the Kit extensions listed in `config/extension.toml` (`isaacsim.*`, `omni.*`) | NVIDIA's Isaac Sim download | NVIDIA Isaac Sim Additional Software and Materials License / NVIDIA Omniverse License Agreement (Isaac Sim's source code: Apache-2.0) |
| NVIDIA cuMotion and Lula (through `isaacsim.robot_motion.*`) | part of Isaac Sim | NVIDIA proprietary |
| Python packages the extension imports from Isaac Sim's environment (e.g. FastAPI, uvicorn, pydantic, numpy, requests, OpenUSD `pxr`, Warp) | bundled with Isaac Sim | each package's own license, as distributed by NVIDIA |
