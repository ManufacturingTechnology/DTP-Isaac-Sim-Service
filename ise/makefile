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
build_basename = amt_dtp_ise-$(build_version)
ext = exts/amt.dtp.ise
# The root folder inside every zip (spec §7.3, ADR-0044): the extension id with its version, so several versions can
# sit side by side in one of Isaac Sim's extension search folders (Kit takes the version from extension.toml, never
# from the folder name, and names the extension `<id>-<version>` either way). The checkout's folder stays
# exts/amt.dtp.ise; the zips are written through a symlink of the versioned name in build/zip/, made for the zip step
# and removed again (`zip -r` follows a directory symlink unless -y is given).
zip_root = amt.dtp.ise-$(build_version)
zip_stage = build/zip
prebundle = $(ext)/pip_prebundle
# The lib: its wheel (built by the root `make` before this runs) is installed into pip_prebundle by `build`; in
# development, `dev` links its source package there instead (spec D1: one link, in a gitignored folder).
# lib_src_rel is relative to lib_dst's parent folder.
lib_src = ../iss/src/amt/dtp/iss
lib_src_rel = ../../../../../$(lib_src)
lib_dst = $(prebundle)/amt/dtp/iss
lib_wheel_dir = ../iss/dist
lib_wheel = $(lib_wheel_dir)/amt_dtp_iss-*.whl
# Our own wheels are installed BY NAME from their dist/ folders (`--no-index --find-links`), never by path: for a
# path or a URL pip writes a direct_url.json into the .dist-info with the wheel's absolute path on the build host
# (PEP 610, https://peps.python.org/pep-0610/), which would ship the builder's home folder in every zip (found
# 2026-11-30). The root `make check` verifies it (`artifact-check`). pip normalizes the version (0.1.0-alpha.4 is
# 0.1.0a4), and an exact pin admits a pre-release.
lib_requirement = amt-dtp-iss==$(build_version)
coproc_requirement = amt-dtp-iscp==$(build_version)
# coprocessor source (master copy) and destination
# coproc_src_rel is relative to coproc_dst
coproc_src = ../iscp
coproc_src_rel = ../../$(coproc_src)
coproc_dst = $(ext)/coprocessor
coproc_wheel = $(coproc_src)/dist/amt_dtp_iscp-*.whl
# docs source (master copy) and destination
# docs_src_rel is relative to docs_dst
docs_src = ../docs/dist
docs_src_rel = ../../$(docs_src)
docs_dst = $(ext)/docs

# The Isaac Sim environment record (spec §6, ADR-0036), shipped in the extension's config/ next to extension.toml:
# written only by `make isaac-record` at the root (or `ise\isaac-record.bat`); `dev` here only compares the installed
# Isaac Sim with it and prints the diff. The constraints file is rendered from the committed record (gitignored).
record_script = ../.github/scripts/isaac-record.py
record = $(ext)/config/isaac-sim.toml
constraints = $(ext)/config/isaac-constraints.txt

# The coprocessor bundles (spec §7.2 C1, ADR-0037): one folder per platform, coprocessor/site-<os>-<arch>/, holding
# the coprocessor's whole closure (the coprocessor and lib wheels and their dependencies) unpacked from wheels for
# Isaac Sim's Python version, the record's `isaac_sim.python`. Nothing is compiled: `pip download --platform` fetches
# the wheels for a foreign platform from any host and `pip install --target` unpacks them, so one Linux build makes
# every platform's bundle (B1). The extension runs a bundle on Isaac Sim's own interpreter (launch.py, copied in).
#
# PLATFORMS is the ONE list, kept in isaac-record.py (`--platforms`; the record's `platforms` list has the same
# entries): `make PLATFORMS=windows-x86_64` builds one bundle and one platform zip for a quick local check; a release
# build (the root `make`, CI) builds them all, and CI asserts every platform zip exists.
PLATFORMS ?= $(shell python3 $(record_script) --platforms)
ifeq ($(strip $(PLATFORMS)),)
$(error could not read the platform list -- run `python3 $(record_script) --platforms` to see why)
endif
record_python := $(shell python3 $(record_script) --get isaac_sim.python)
ifeq ($(strip $(record_python)),)
$(error could not read isaac_sim.python from the environment record -- run `python3 $(record_script) --get isaac_sim.python` to see why)
endif
# pip's platform tags per platform. A wheel matches one tag exactly, so every manylinux level a dependency is built
# for must be listed (a `manylinux_2_17` wheel does not match a bare `manylinux_2_28`; pip's `--platform` is given
# "multiple times to specify multiple platforms supported by the target interpreter",
# https://pip.pypa.io/en/stable/cli/pip_install/). Levels seen in the closure on 2026-11-03: 2_17/2014, 2_27, 2_28
# (x86_64); the same plus 2_24 (scikit-image) and 2_26 (manifold3d) on aarch64. The floor shipped is manylinux_2_28
# (glibc 2.28); Isaac Sim's Linux platforms (Ubuntu 22.04 / 24.04, DGX OS 7) are above it.
pip_tags_linux-x86_64 = --platform manylinux_2_28_x86_64 --platform manylinux_2_27_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64
pip_tags_linux-aarch64 = --platform manylinux_2_28_aarch64 --platform manylinux_2_27_aarch64 --platform manylinux_2_26_aarch64 --platform manylinux_2_24_aarch64 --platform manylinux_2_17_aarch64 --platform manylinux2014_aarch64
pip_tags_windows-x86_64 = --platform win_amd64
# Select wheels for Isaac Sim's CPython (the ABI, cp312 for 3.12, follows from the version and the implementation),
# never a source distribution, and hold the shared packages to the record's versions (the constraints file; the
# coprocessor pins click, pydantic and requests to the same versions, so nothing fights)
pip_select = --python-version $(record_python) --implementation cp --only-binary=:all: -c $(constraints)
pip = python3 -m pip --disable-pip-version-check
# The wheel cache, one folder per platform (gitignored): a rebuild resolves from it without the network when it is
# complete (`pip download --no-index` first; the index only when that fails); `clean` keeps it, `distclean` removes it.
wheel_cache = build/wheels
site = $(coproc_dst)/site-
launcher = launch.py

# Proof that a bundle is complete, run after each install: every file each distribution's RECORD lists exists in the
# folder (the console scripts under ../../bin are removed on purpose and skipped). pip's exit status alone is not
# taken as proof: the folder is written through a mounted drive under WSL, in parallel with the other bundles.
define bundle_complete
import csv, pathlib, sys
site = pathlib.Path(sys.argv[1]); missing = []
for record in site.glob("*.dist-info/RECORD"):
    for row in csv.reader(record.read_text(encoding="utf-8").splitlines()):
        if row and not row[0].startswith("../") and not row[0].endswith("/") and not (site / row[0]).is_file():
            missing.append(row[0])
if missing:
    sys.exit("extension: the bundle %s is incomplete: %d files listed in RECORD are missing, e.g. %s" % (site, len(missing), missing[:3]))
print("extension: bundle %s is complete: every RECORD entry of its %d distributions is present" % (site.name, len(list(site.glob("*.dist-info")))))
endef
export bundle_complete

# The shipped notices (spec §7.4, ADR-0040 P2): the tracked THIRD-PARTY-NOTICES.md plus a generated section for the
# bundles, written from the bundles' wheel metadata and notices-extra.toml by the generator; the root `make check`
# verifies it with `--check`.
notices_script = ../.github/scripts/generate-notices.py

# The VS Code settings (spec §9 D3, ADR-0041): .vscode/settings.json is GENERATED (gitignored) by `dev` from the
# tracked template .vscode/settings.template.json and the installed Isaac Sim's own .vscode/settings.json (its
# extension folders, each prefixed isaac-sim/, those missing in the install dropped), with the interpreter per OS.
vscode_script = ../.github/scripts/vscode-settings.py
vscode_settings = .vscode/settings.json

# This makefile builds only the extension (spec R2). The lib wheel, the coprocessor wheel and the docs site it embeds
# are built by the root makefile before it runs (lib -> coprocessor -> docs -> extension); they are never built here
# and never reused if stale: `package` stops when they are missing, and the root rebuilds them on every `make`.
.PHONY: all build package bundles dev vscode-settings isaac-record-check clean distclean
all: build

$(constraints): $(record) $(record_script)
	python3 $(record_script) --constraints

# Compare the installed Isaac Sim (ise/isaac-sim) with the committed record; prints the diff, never writes, never
# fails (a developer with another Isaac Sim must still be able to set up; `make isaac-record` at the root rewrites)
isaac-record-check:
	python3 $(record_script) --check || true

# `build` always rebuilds: `clean` first, then `package`, as two sequential steps of one recipe (not as
# prerequisites, which `make -j` would run at the same time as pip_prebundle).
build:
	$(MAKE) clean
	$(MAKE) package

package: $(prebundle) $(constraints)
#	The inputs built by siblings must exist (see the header): exactly one lib wheel and one coprocessor wheel, and
#	the docs site
	@test "$$(ls $(lib_wheel) 2>/dev/null | wc -l)" = "1" \
		|| { echo "extension: expected exactly one lib wheel in $(lib_wheel_dir)/; run \`make\` at the repository root (it builds the lib first)" >&2; exit 1; }
	@test "$$(ls $(coproc_wheel) 2>/dev/null | wc -l)" = "1" \
		|| { echo "extension: expected exactly one coprocessor wheel in $(coproc_src)/dist/; run \`make\` at the repository root (it builds the coprocessor first)" >&2; exit 1; }
	@test -f "$(docs_src)/index.html" \
		|| { echo "extension: $(docs_src)/ has no built site; run \`make\` at the repository root (it builds the docs first)" >&2; exit 1; }
#	Install the lib wheel into pip_prebundle next to the prebundled packages, without its dependencies (Isaac Sim
#	bundles them). pip writes the .dist-info too, so `importlib.metadata.version("amt-dtp-iss")` works in Isaac.
#	By name, from the lib's dist/ folder (see lib_requirement above: no direct_url.json).
	$(pip) install --no-deps --no-index --find-links "$(lib_wheel_dir)" "$(lib_requirement)" --target "$(prebundle)"
#	Create the coprocessor directory
	mkdir "$(coproc_dst)"
#	Copy the docs site into the extension
	rsync -a --exclude='__pycache__' "$(docs_src)/" "$(docs_dst)"
#	Copy the wheels into the coprocessor directory: the coprocessor's and the lib's, which it depends on (the
#	first-start installer, install.sh / install.bat, resolves `amt-dtp-iss==<version>` from the wheel next to it)
	cp $(coproc_wheel) $(lib_wheel) "$(coproc_dst)/"
#	Copy installer files into the coprocessor directory (every zip carries them: they are the unbundled zip's only
#	path and a platform zip's fallback, taken when its bundle folder is removed)
	cp $(coproc_src)/install/* "$(coproc_dst)/"
#	The per-platform bundles (a sub-make, so `make -j` builds them in parallel; see `bundles`)
	$(MAKE) bundles
#	Ship the repo's license and NOTICE, and the generated third-party notices (the tracked file plus the bundles)
	cp ../LICENSE.TXT ../NOTICE $(ext)/
	cp $(coproc_src)/THIRD-PARTY-NOTICES.md "$(coproc_dst)/"
	python3 $(notices_script) $(foreach p,$(PLATFORMS),--site "$(site)$(p)")
#	Make the directory for output files
	mkdir -p "dist"
#	The zips (spec §7.3, ADR-0038), each unpacking to `$(zip_root)/` (ADR-0044; see zip_root above). The UNBUNDLED
#	zip first, from the extension folder without any bundle folder (pycache, the git ignore files, the prebundle
#	requirements and the rendered constraints file excluded too). Then each PLATFORM zip is a copy of it with that
#	platform's bundle folder added, so a platform zip is exactly the unbundled zip plus one
#	`coprocessor/site-<os>-<arch>/`, and the extension folder is zipped once, not per platform.
	rm -rf "$(zip_stage)" && mkdir -p "$(zip_stage)" && ln -s "../../$(ext)" "$(zip_stage)/$(zip_root)"
	cd "$(zip_stage)" && zip -9 -q -r "../../dist/$(build_basename).zip" "$(zip_root)" \
		-x "*__pycache__*" -x "*.gitignore*" -x "$(zip_root)/config/requirements.txt" -x "$(zip_root)/config/isaac-constraints.txt" \
		-x "$(zip_root)/coprocessor/site-*"
	for p in $(PLATFORMS); do \
		cp "dist/$(build_basename).zip" "dist/$(build_basename)-$$p.zip" && \
		(cd "$(zip_stage)" && zip -9 -q -r "../../dist/$(build_basename)-$$p.zip" "$(zip_root)/coprocessor/site-$$p" -x "*__pycache__*") || exit 1; \
	done
	rm -rf "$(zip_stage)"
	@ls -la dist/
	@echo "extension: every zip unpacks to $(zip_root)/"
#	No coprocessor venv is created here: the bundle runs on Isaac Sim's interpreter (ADR-0037), and the unbundled
#	zip's install.bat / install.sh create a venv on the coprocessor's first start (ADR-0030)

# One bundle per platform, in parallel under `make -j` (the root's jobserver reaches this sub-make)
bundles: $(addprefix bundle-,$(PLATFORMS))

# One platform's bundle: resolve and download its closure into the cache (offline from the cache when it is
# complete, else from the index; our own wheels are copied in by pip and removed again: they change with every build
# and are taken from the siblings' dist/ folders), then unpack it into the bundle folder, drop the console scripts
# (they carry the build host's interpreter path and are never used) and copy the launcher in.
bundle-%: $(constraints)
	@test -n "$(pip_tags_$*)" || { echo "extension: no pip platform tags for '$*': add pip_tags_$* to ise/makefile" >&2; exit 1; }
	mkdir -p "$(wheel_cache)/$*"
	$(pip) download -q --no-index --find-links "$(wheel_cache)/$*" --find-links "$(lib_wheel_dir)" --find-links "$(coproc_src)/dist" \
		"$(coproc_requirement)" $(pip_tags_$*) $(pip_select) -d "$(wheel_cache)/$*" \
	|| $(pip) download --find-links "$(wheel_cache)/$*" --find-links "$(lib_wheel_dir)" --find-links "$(coproc_src)/dist" \
		"$(coproc_requirement)" $(pip_tags_$*) $(pip_select) -d "$(wheel_cache)/$*"
	rm -f "$(wheel_cache)/$*"/amt_dtp_*.whl
	rm -rf "$(site)$*"
	$(pip) install -q --no-index --find-links "$(wheel_cache)/$*" --find-links "$(lib_wheel_dir)" --find-links "$(coproc_src)/dist" --no-compile \
		"$(coproc_requirement)" $(pip_tags_$*) $(pip_select) --target "$(site)$*"
	rm -rf "$(site)$*/bin" "$(site)$*/Scripts"
#	(An EMPTY scipy-1.17.1-cp312-cp312-win_amd64.whl file sits in the Windows bundle: scipy's own Windows wheel
#	contains that zero-byte entry and lists it in its RECORD, V 2026-11-03. It is the wheel's content, so it stays.)
	python3 -c "$$bundle_complete" "$(site)$*"
	cp "$(launcher)" "$(site)$*/"
	@echo "extension: bundle $* ($$(ls -d $(site)$*/*.dist-info | wc -l) distributions, $$(du -sh $(site)$* | cut -f1))"

# Development setup of the extension (the same clean-then-do sequence as `build`, for the same `make -j` reason):
# the lib's source package linked into pip_prebundle (so `amt.dtp.iss` imports from there, as from a built zip, and
# edits are live), the coprocessor's source folder linked in place of the built coprocessor folder, the VS Code
# settings generated, the environment record compared. The siblings' own dev setups (the lib's and the coprocessor's
# venvs, which the extension's dev mode launches the coprocessor from) are run by the root `make dev` (spec R2: a
# subproject makefile never calls a sibling's). The isaac-sim link is required (spec D2): the record check and the
# VS Code generation read the install through it.
dev:
	@test -d isaac-sim || { echo "extension: isaac-sim is missing. Link your Isaac Sim install there first:" >&2; \
		echo "  Linux:   ln -s <Isaac Sim install directory> ise/isaac-sim" >&2; \
		echo "  Windows: mklink /D ise\\isaac-sim <Isaac Sim install directory>   (or mklink /J, which needs no privilege)" >&2; exit 1; }
	$(MAKE) clean
	$(MAKE) $(prebundle)
#	The lib link, as a relative symlink inside the (gitignored) pip_prebundle; the namespace folders have no
#	__init__.py (spec N2), so Python merges amt/dtp/ here with the extension's own amt/dtp/ise
	mkdir -p "$(prebundle)/amt/dtp"
	ln -s "$(lib_src_rel)" "$(lib_dst)"
	ln -s "$(coproc_src_rel)" "$(coproc_dst)"
#	Generate the VS Code settings from the template and the installed Isaac Sim
	$(MAKE) vscode-settings
#	Compare the installed Isaac Sim with the environment record (printed, never written, never fatal)
	$(MAKE) isaac-record-check

# Write .vscode/settings.json (see vscode_script above); re-run after an Isaac Sim upgrade or a template change
vscode-settings:
	python3 $(vscode_script)

$(prebundle): $(ext)/config/requirements.txt
#	Install python pip dependencies in prebundled virtual environment
	mkdir -p "$(prebundle)/"
	$(pip) install -r "$(ext)/config/requirements.txt" --target "$(prebundle)"

clean:
#	Recursively remove pycache files
	find . -type d -name "__pycache__" -exec rm -rf {} +
#	Recursively remove pytest caches files
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
#	Remove the lib copy or link from before the lib was a dependency (phase 3 of the build spec); drop once no clone has it
	rm -f "$(ext)/amt/dtp/ise/lib" || rm -rf "$(ext)/amt/dtp/ise/lib"
#	Remove the coprocessor (a link in dev mode; the wheels, scripts and bundles after a build)
	rm -f "$(coproc_dst)" || rm -rf "$(coproc_dst)"
#	Remove the docs
	rm -f "$(docs_dst)" || rm -rf "$(docs_dst)"
#	Remove the prebundled packages. The lib inside is a symlink in dev mode (WSL presents a Windows junction as a
#	symlink too, probed 2026-11-03) and a real folder after a build installed the wheel: remove the link itself,
#	never its target, or the folder.
	if [ -L "$(lib_dst)" ]; then rm -f "$(lib_dst)"; else rm -rf "$(lib_dst)"; fi
	rm -rf "$(prebundle)/"
#	Remove the copied license files, the generated notices and the rendered constraints file (the record itself is
#	tracked and stays)
	rm -f $(ext)/LICENSE.TXT $(ext)/NOTICE $(ext)/THIRD-PARTY-NOTICES.md "$(constraints)"
#	Remove existing build files (the wheel cache in build/ is kept: `distclean` removes it) and the zip staging link
	rm -rf "dist/"
	rm -rf "$(zip_stage)"
	rm -rf src/*.egg-info

distclean: clean
#	The wheel cache (the next build downloads the closures again)
	rm -rf build/
#	The generated VS Code settings (`dev` writes them again)
	rm -f "$(vscode_settings)"
