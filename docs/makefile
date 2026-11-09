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

site_name = AMT DTP Isaac Sim Service (ISS) v$(build_version)

# Two sites from one tree (ADR-0045; Extension Development > Documentation): `build` and `check` are the PUBLIC site,
# docs/public/ alone (mkdocs.yml), embedded in the extension; `dev` and `dev-check` are the DEVELOPER site, which adds
# the agent knowledge base docs/agents/ and the local, gitignored docs/scratch/ (mkdocs.dev.yml, staged into .dev/docs/
# by hooks/dev_stage.py) and is never shipped.
#
# Always rebuild: the site depends on every page, so a file-based rule would serve a stale site after edits.
.PHONY: all build check dev dev-check venv clean distclean
all: build

# The venv alone, without serving (the root `make dev` runs this; Windows: venv.bat)
venv: venv-linux/touchfile

build: venv-linux/touchfile
	rm -rf dist/
	export SITE_NAME="$(site_name)" && \
	echo "SITE_NAME: $${SITE_NAME}" && \
	venv-linux/bin/mkdocs build --site-dir dist/
#	Ship the repo's license, NOTICE, and third-party notices with the site
	cp ../LICENSE.TXT ../NOTICE THIRD-PARTY-NOTICES.md dist/

# Strict build of the public site (a broken link, anchor or nav entry fails it), run by the root `make check` and
# CI, into a temporary directory so dist/ is left alone.
check: venv-linux/touchfile
	export SITE_NAME="$(site_name)" && \
	site="$$(mktemp -d)" && \
	venv-linux/bin/mkdocs build --strict --site-dir "$$site"; status=$$?; rm -rf "$$site"; exit $$status

# The same for the developer site (the knowledge base included). Not part of `make check` or CI: it includes the
# gitignored scratch/ folder, so its result depends on the machine; run it by hand after editing docs/agents/.
dev-check: venv-linux/touchfile
	mkdir -p .dev/docs
	export SITE_NAME="$(site_name)" && \
	site="$$(mktemp -d)" && \
	venv-linux/bin/mkdocs build --strict -f mkdocs.dev.yml --site-dir "$$site"; status=$$?; rm -rf "$$site"; exit $$status

# `make dev` serves the DEVELOPER site (public/ + agents/ + scratch/, mkdocs.dev.yml); `make` builds the public site
# alone. The staging folder must exist before mkdocs reads the config (hooks/dev_stage.py explains); the hook fills
# it and keeps it in sync while serving. It binds 127.0.0.1, not 0.0.0.0: mkdocs writes the serve address into
# script URLs, and browsers refuse http://0.0.0.0/..., which stops Material's JavaScript (sidebars, search). WSL
# forwards 127.0.0.1 to Windows.
dev: venv-linux/touchfile
	mkdir -p .dev/docs
	export SITE_NAME="$(site_name)" && \
	echo "SITE_NAME: $${SITE_NAME}" && \
	venv-linux/bin/mkdocs serve --livereload -a 127.0.0.1:4000 -f mkdocs.dev.yml

# `clean` removes the built site and the developer build's staging tree; `distclean` also removes the venvs (kept
# between builds and only updated when requirements.txt changes). Venvs are per OS (ADR-0029): venv-linux/ here,
# venv-windows/ for the .bat scripts.
clean:
	@rm -rf dist/ .dev/

distclean: clean
#	Both OSes' venvs (ADR-0029: distclean leaves no venv; distclean.bat does the same from Windows)
	@rm -rf venv-linux/ venv-windows/
#	The venv from before the per-OS names (ADR-0029); drop this once no clone has it
	@rm -rf venv/

# Update venv-linux when requirements.txt changes. Every package is pinned there (no `-U`): the build must not pick
# up a newer sub-dependency on its own.
venv-linux/touchfile: requirements.txt
# 	Create a virtual environment if it doesn't exist
	test -d venv-linux || python3 -m venv venv-linux
#	Install python dependencies from requirements.txt
	venv-linux/bin/pip install -r requirements.txt
#	Signal that venv-linux has been updated for due to requirements.txt change
	touch venv-linux/touchfile
