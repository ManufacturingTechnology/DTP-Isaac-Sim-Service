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

# The lib is a declared dependency (`amt-dtp-iss==<version>`, pyproject.toml / setup.py), never a copied subtree
# (ADR-0031). Development installs it editable from its source folder; the test venv installs the lib wheel the root
# `make` built next to this one (a sibling's artifact, never its source tree: spec R1).
lib_src = ../iss
lib_wheel = $(lib_src)/dist/amt_dtp_iss-*.whl

# Venvs are per OS (ADR-0029): venv-linux/ here, venv-windows/ for the .bat scripts.
# `clean` removes build outputs; `distclean` also removes the venvs. The venvs are kept between builds and only
# updated (venv-linux/touchfile reinstalls when the dependency file changes), so a build doesn't reinstall everything.
.PHONY: all build dev run test lint clean distclean
all: build

# `build` always rebuilds the wheel from source (the root makefile runs it on every `make`; nothing reuses an
# existing wheel). It cleans its own outputs first, inside the recipe, not as a prerequisite next to the build
# (which `make -j` would run at the same time).
#
# The version reaches the wheel through the gitignored VERSION file (`[tool.setuptools.dynamic]` in pyproject.toml;
# setup.py also reads it to pin the lib dependency exactly); no tracked file is written (ADR-0035). At runtime the
# package reads its version from its own metadata (`importlib.metadata`), so nothing is stamped into the source.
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

# Run the coprocessor from source, as the extension does in dev mode (the editable install in venv-linux)
run: venv-linux/touchfile
	venv-linux/bin/python -m amt.dtp.iscp.coprocessor

# Test the built wheel, not the source tree, in its own venv (venv-linux-test; `run` starts the server itself). The
# lib wheel it depends on must have been built by the root `make` (it is never built or reused from here).
test: build
	@test -n "$$(ls $(lib_wheel) 2>/dev/null)" \
		|| { echo "coprocessor: no lib wheel in $(lib_src)/dist/; run \`make\` at the repository root (it builds the lib first)" >&2; exit 1; }
	test -d venv-linux-test || python3 -m venv venv-linux-test
	venv-linux-test/bin/pip install $(lib_wheel) "$$(ls dist/*.whl)" pytest pytest-timeout
#	Same version number, new contents: reinstall our packages themselves (the test venv is kept between runs)
	venv-linux-test/bin/pip install --force-reinstall --no-deps $(lib_wheel) "$$(ls dist/*.whl)"
	venv-linux-test/bin/pytest tests

# Lint, format check and type check this subproject with the tools from the `dev` extra, as the root `make
# quality-ruff` / `quality-mypy` do over every tree (not enforced yet, ADR-0046): ruff reads the root ruff.toml,
# mypy this pyproject's [tool.mypy] (`packages`, so no path argument)
lint: venv-linux/touchfile
	venv-linux/bin/ruff check .
	venv-linux/bin/ruff format --check .
	venv-linux/bin/mypy

clean:
#	Recursively remove pycache files
	find . -type d -name "__pycache__" -exec rm -rf {} +
#	Recursively remove pytest caches files
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
#	The lib copy or link from before the lib was a dependency (phase 3 of the build spec); drop once no clone has it
	rm -f src/amt/dtp/iscp/lib || rm -rf src/amt/dtp/iscp/lib
	rm -rf src/*.egg-info
	rm -rf dist/ amt_dtp_*-*/
	rm -f VERSION LICENSE.TXT NOTICE

distclean: clean
#	Both OSes' venvs (ADR-0029: distclean leaves no venv; distclean.bat does the same from Windows)
	rm -rf venv-linux-test/ venv-linux/
	rm -rf venv-windows-test/ venv-windows/
#	Venvs from before the per-OS names (ADR-0029); drop these once no clone has them
	rm -rf venv-test/ venv/

# Update venv-linux when pyproject.toml (or the lib's) changes: the lib editable from its source folder, then this
# package with its dev dependencies
venv-linux/touchfile: pyproject.toml setup.py $(lib_src)/pyproject.toml
	echo "Setting up virtual environment..."
#	Create a virtual environment if it doesn't exist
	test -d venv-linux || python3 -m venv venv-linux
#	Install the lib and this package editable, with the dev dependencies from pyproject.toml
	venv-linux/bin/pip install -e "$(lib_src)" -e ".[dev]"
#	Signal that venv-linux has been updated due to pyproject.toml change
	touch venv-linux/touchfile
