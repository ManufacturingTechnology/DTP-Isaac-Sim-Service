#!/bin/bash

set -e

# Move to this directory
SCRIPTPATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPTPATH"

python3 -m venv venv-linux
# Both wheels sit next to this script: the coprocessor's and the lib's it depends on (amt-dtp-iss==<version>)
venv-linux/bin/pip install --find-links . amt_dtp_iscp-*.whl
