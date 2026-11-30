# The version comes from ONE reader, shared with the CI workflows, instead of a
# per-makefile `grep "version"` -- that grep was unanchored, so any line that
# merely CONTAINED the word (a comment, a description, a dependency name) would
# have silently corrupted every artifact filename. See the script for details.
#
# `:=` not `=`: expand once, so the guard below is meaningful and the reader is
# not re-run on every reference.
build_version := $(shell bash ../.github/scripts/read-version.sh)
ifeq ($(strip $(build_version)),)
$(error could not read the version -- run `bash ../.github/scripts/read-version.sh` to see why)
endif

# The Isaac Sim environment record's pip constraints file (spec I2): the test venv installs with `-c` so that the
# packages Isaac Sim bundles, and usd-core, are at exactly Isaac's versions. Rendered from the committed record by the
# shared script when missing or stale (gitignored; the record itself is written only by `make isaac-record`).
record_script = ../.github/scripts/isaac-record.py
constraints = ../ise/exts/amt.dtp.ise/config/isaac-constraints.txt

# Venvs are per OS (ADR-0029): venv-linux/ here, venv-windows/ for the .bat scripts.
# `clean` removes build outputs; `distclean` also removes the venvs. The venvs are kept between builds and only
# updated (venv-linux/touchfile reinstalls when the dependency file changes), so a build doesn't reinstall everything.
.PHONY: build dev test lint upload clean distclean

# `build` always rebuilds the wheel from source. It cleans its own outputs first, inside the recipe, not as a
# prerequisite next to the build (which `make -j` would run at the same time).
#
# The version reaches the wheel through the gitignored VERSION file (`[tool.setuptools.dynamic]` in pyproject.toml;
# setuptools normalizes `0.1.0-alpha.4` to `0.1.0a4`); no tracked file is written (ADR-0035). At runtime the package
# reads its version from its own metadata (`importlib.metadata`), so nothing is stamped into the source.
build: venv-linux/touchfile
	$(MAKE) clean
#	Create version file
	echo "$(build_version)" > VERSION
#	Ship the repo's license and NOTICE in the package (listed in pyproject.toml `license-files`)
	cp ../LICENSE.TXT ../NOTICE .
#	Build the python package
	venv-linux/bin/python -m build
#	Remove version file and the license copies, and the sdist unpack folder `python -m build` leaves behind on a
#	mounted Windows drive under WSL ("Directory not empty", non-fatal)
	rm VERSION LICENSE.TXT NOTICE
	rm -rf amt_dtp_*-*/

dev: venv-linux/touchfile

# The constraints file, rendered from the committed record when missing or stale (see the header; after `build`,
# which must stay this makefile's default goal)
$(constraints): ../ise/exts/amt.dtp.ise/config/isaac-sim.toml $(record_script)
	python3 $(record_script) --constraints

# Test the built wheel, not the source tree, in its own venv (venv-linux-test; Windows: test.bat, venv-windows-test),
# with the `server` extra the API tests need and the `usd` extra (usd-core, so the USD tests run: Tier 2), under the
# record's constraints (Tier 1 then also checks the pins against the record: tests/test_isaac_record.py).
test: build $(constraints)
	test -d venv-linux-test || python3 -m venv venv-linux-test
	venv-linux-test/bin/pip install "$$(ls dist/*.whl)[server,usd,kafka,modbus]" pytest pytest-timeout -c $(constraints)
#	Same version number, new contents: reinstall our package itself (the test venv is kept between runs)
	venv-linux-test/bin/pip install --force-reinstall --no-deps "$$(ls dist/*.whl)"
	venv-linux-test/bin/pytest tests

# Lint, format check and type check this subproject with the tools from the `dev` extra, as the root `make
# quality-ruff` / `quality-mypy` do over every tree (not enforced yet, ADR-0046): ruff reads the root ruff.toml,
# mypy this pyproject's [tool.mypy] (`packages`, so no path argument)
lint: venv-linux/touchfile
	venv-linux/bin/ruff check .
	venv-linux/bin/ruff format --check .
	venv-linux/bin/mypy

upload: build
	venv-linux/bin/twine upload --repository testpypi dist/*

clean:
#	Recursively remove pycache directories
	find . -type d -name "__pycache__" -exec rm -rf {} +
#	Recursively remove pytest caches directories
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	rm -rf src/*.egg-info
	rm -rf dist/ amt_dtp_*-*/
	rm -f VERSION LICENSE.TXT NOTICE

distclean: clean
#	Both OSes' venvs (ADR-0029: distclean leaves no venv; distclean.bat does the same from Windows)
	rm -rf venv-linux-test/ venv-linux/
	rm -rf venv-windows-test/ venv-windows/
#	Venvs from before the per-OS names (ADR-0029); drop these once no clone has them
	rm -rf venv-test/ venv/

# Update venv-linux when pyproject.toml changes
venv-linux/touchfile: pyproject.toml
	echo "Setting up virtual environment..."
#	Create a virtual environment if it doesn't exist
	test -d venv-linux || python3 -m venv venv-linux
#	Install package with regular and dev dependencies from pyproject.toml
	venv-linux/bin/pip install -e ".[dev,kafka,modbus]"
#	Signal that venv-linux has been updated due to pyproject.toml change
	touch venv-linux/touchfile
