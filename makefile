# The version comes from ONE reader, shared with the CI workflows, instead of a
# per-makefile `grep "version"` -- that grep was unanchored, so any line that
# merely CONTAINED the word (a comment, a description, a dependency name) would
# have silently corrupted every artifact filename. See the script for details.
#
# `:=` not `=`: expand once, so the guard below is meaningful and the reader is
# not re-run on every reference.
build_version := $(shell bash .github/scripts/read-version.sh)
ifeq ($(strip $(build_version)),)
$(error could not read the version -- run `bash .github/scripts/read-version.sh` to see why)
endif

# Only this makefile orchestrates (docs/agents/Specs/repository-and-build.md, R2): it builds the subprojects in
# dependency order, lib (iss/) -> coprocessor (iscp/) -> docs -> extension (ise/): the coprocessor depends on the
# lib wheel, and the extension embeds the lib wheel (in pip_prebundle), the coprocessor wheel and the docs site.
# Every subproject makefile builds its own subproject from its own inputs and never calls a sibling's makefile.
#
# Every target rebuilds its artifact on each run, and nothing is reused: the artifacts depend on many source files
# that file-based rules don't track, so "build only if missing" shipped stale content, and the former "reuse the
# coprocessor wheel if one exists" would have shipped a stale coprocessor (spec B2, finding S6). `build` does not
# depend on `clean`: each subproject's `build` removes its own outputs first, inside its recipe, so `make -j` is safe.
.PHONY: all build lib-wheel coprocessor-wheel docs-zip extension-zip
.PHONY: check license-check notices-check content-check binary-check artifact-check docs-check vscode-check lint test isaac-record isaac-test dev clean distclean

# The Isaac Sim environment record (spec §6, ADR-0036): the one statement of which Isaac Sim the service is built
# and tested against. `make isaac-record` regenerates it from the install behind ise/isaac-sim (never edit it by
# hand; committing the diff is the decision to support a new Isaac Sim version). The constraints file is rendered
# from the committed record (gitignored; regenerated here when missing or stale) and passed to pip with `-c` by the
# test venvs and the license check, so a pin that disagrees with Isaac is refused by pip itself.
record_script = .github/scripts/isaac-record.py
record = ise/exts/amt.dtp.ise/config/isaac-sim.toml
constraints = ise/exts/amt.dtp.ise/config/isaac-constraints.txt

# The platforms the extension ships a coprocessor bundle and a platform zip for (spec §7.3, ADR-0038): the one list is
# in isaac-record.py (`--platforms`); ise/makefile reads it the same way. `make PLATFORMS=windows-x86_64` builds and
# checks one platform for a quick local look (never a release: CI asserts every platform zip).
PLATFORMS ?= $(shell python3 $(record_script) --platforms)
ifeq ($(strip $(PLATFORMS)),)
$(error could not read the platform list -- run `python3 $(record_script) --platforms` to see why)
endif
bundle = ise/exts/amt.dtp.ise/coprocessor/site-

# The code-quality tools (`quality` and `quality-<tool>` below) and which of them `check` enforces: QUALITY_ENFORCE
# is a space-separated subset of QUALITY_TOOLS, EMPTY by default (ADR-0046: nothing enforced until its findings are
# fixed). `make check QUALITY_ENFORCE="ruff imports"` enforces for one run; editing the default here makes it
# permanent (CI runs `make check`). Defined here, before `check`, because prerequisites are expanded when read.
QUALITY_TOOLS = ruff mypy vulture bandit interrogate radon audit deptry imports coverage
QUALITY_ENFORCE ?=
ifneq ($(strip $(filter-out $(QUALITY_TOOLS),$(QUALITY_ENFORCE))),)
$(error QUALITY_ENFORCE names unknown tools: $(filter-out $(QUALITY_TOOLS),$(QUALITY_ENFORCE)); known: $(QUALITY_TOOLS))
endif
.PHONY: quality quality-venvs $(addprefix quality-,$(QUALITY_TOOLS))

# `make` = build everything, then run the checks, so a local build fails the same way CI does (ci.yml runs
# `make build` and `make check` as two steps). The checks run after the build completes (recursive make, not a
# prerequisite), so `make -j` can't start them before the wheels exist.
all: build
	$(MAKE) check

build: $(constraints) lib-wheel coprocessor-wheel docs-zip extension-zip

isaac-record:
	python3 $(record_script)

# Development setup, one command (spec §9 D1, ADR-0041; Windows: dev.bat at the root): each subproject's own dev
# target in dependency order (the lib and the coprocessor venvs with editable installs, the docs venv, then the
# extension: pip_prebundle with the lib linked in, the coprocessor linked, the VS Code settings generated from the
# installed Isaac Sim, and the environment record compared). Idempotent: a second run refreshes. It needs the
# ise/isaac-sim link (D2): everything that reads the install finds it there, so it refuses without it.
dev:
	@test -d ise/isaac-sim || { echo "dev: ise/isaac-sim is missing. Link your Isaac Sim install there first:" >&2; \
		echo "  Linux:   ln -s <Isaac Sim install directory> ise/isaac-sim" >&2; \
		echo "  Windows: mklink /D ise\\isaac-sim <Isaac Sim install directory>   (or mklink /J, which needs no privilege)" >&2; exit 1; }
	$(MAKE) -C iss dev
	$(MAKE) -C iscp dev
	$(MAKE) -C docs venv
	$(MAKE) -C ise dev

$(constraints): $(record) $(record_script)
	python3 $(record_script) --constraints

# The lib (the first, nothing in the repo before it): amt_dtp_iss-<version>-py3-none-any.whl
lib-wheel:
	$(MAKE) -C iss
	mkdir -p dist/
	rm -f dist/amt_dtp_iss-*.whl
	cp iss/dist/*.whl dist/

# Co-processor wheel, rebuilt from source every time, after the lib (its pyproject declares `amt-dtp-iss==<version>`,
# and its makefile needs the lib wheel for the test venv). The extension build picks it up from iscp/dist/; it is also
# a release artifact in its own right (spec B3): `pip install amt_dtp_iscp-<version>-py3-none-any.whl` installs a
# standalone coprocessor (the lib wheel next to it, or from PyPI once published).
coprocessor-wheel: lib-wheel
	$(MAKE) -C iscp
	mkdir -p dist/
	rm -f dist/amt_dtp_iscp-*.whl
	cp iscp/dist/*.whl dist/

# Docs (before the extension: the extension embeds the site)
docs-zip:
	$(MAKE) -C docs
	mkdir -p dist/
	rm -f dist/amt_dtp_ise_docs-*.zip
	cd docs/dist/ && zip -r ../../dist/amt_dtp_ise_docs-$(build_version).zip *

# Extension (embeds the lib wheel in pip_prebundle, the coprocessor wheel with its per-platform bundles, and the docs
# site, all built above; its makefile stops if they are missing rather than building or reusing anything). One zip
# per platform plus the unbundled one (spec §7.3), so dist/ then holds exactly B3's list: the extension zips, the docs
# zip, the lib wheel, the coprocessor wheel. The release workflow uploads everything in dist/.
extension-zip: lib-wheel coprocessor-wheel docs-zip
	$(MAKE) -C ise PLATFORMS="$(PLATFORMS)"
	mkdir -p dist/
	rm -f dist/amt_dtp_ise-*.zip
	cp ise/dist/amt_dtp_ise-*.zip dist/

# Checks (spec B2): the license check on what we ship, the generated notices, the content check on what git would
# commit, and a strict docs build. They build nothing: run `make build` (or `make`) first; `license-check` and
# `notices-check` say so if the wheels or the bundles are missing.
# The code-quality tools (`make quality`, below) are not part of `check` until a tool is named in QUALITY_ENFORCE.
check: license-check notices-check content-check binary-check artifact-check docs-check vscode-check $(addprefix quality-,$(QUALITY_ENFORCE))

# License check, two scopes (spec §5.4, ADR-0040). P1, everything we depend on, extras included, as two closures
# because they are two environments: (1) the lib wheel with every extra (`server`, `usd`, `dev`), the coprocessor
# wheel with its `dev` extra (not the opt-in `step` extra, which is excluded on purpose: cascadio) and the extension's
# prebundled packages, held to the record's versions with the constraints file (the versions Isaac Sim runs, the test
# venvs install and the bundles carry); (2) the docs tooling, whose closure is frozen on its own in
# docs/requirements.txt and never meets Isaac Sim (its own click and requests pins differ from the record's). P2,
# everything we redistribute: each platform's coprocessor bundle, read from the metadata the build unpacked (one run
# per platform; the Windows run prints the Microsoft runtime review). Policy and reviewed exceptions (`usd-core`,
# numpy's and scipy's bundled libraries, msvcp140.dll): .github/scripts/check-licenses.py. Both wheels go in one pip
# call, so the coprocessor's `amt-dtp-iss==<version>` resolves to the lib wheel next to it.
license-check: $(constraints)
	@test -n "$$(ls dist/amt_dtp_iss-*.whl 2>/dev/null)" && test -n "$$(ls iscp/dist/*.whl 2>/dev/null)" \
		|| { echo "license-check: no wheels in dist/ and iscp/dist/; run \`make build\` first" >&2; exit 1; }
	python3 .github/scripts/check-licenses.py "$$(ls dist/amt_dtp_iss-*.whl)[server,usd,dev]" "$$(ls iscp/dist/*.whl)[dev]" \
		-r ise/exts/amt.dtp.ise/config/requirements.txt -c $(constraints)
	python3 .github/scripts/check-licenses.py -r docs/requirements.txt
	for p in $(PLATFORMS); do python3 .github/scripts/check-licenses.py --installed "$(bundle)$$p" || exit 1; done

# The shipped notices (spec §7.4, ADR-0040 P2): the extension's THIRD-PARTY-NOTICES.md must be what the build
# generates from the bundles' metadata and ise/notices-extra.toml, name every bundled distribution and every native
# library and attribution of the extra file, and the extra file must name only packages the bundles contain.
notices-check:
	python3 .github/scripts/generate-notices.py --check $(foreach p,$(PLATFORMS),--site "$(bundle)$(p)")

# Content check: no confidentiality stamps, locally denylisted terms, or NVIDIA-owned content (copyright notices,
# .mdl files) in any file git would commit. CI runs it too (without the local denylist, which isn't in git). Agents
# get the same check as a hook before every file write. Policy: .github/scripts/check-content.py.
content-check:
	python3 .github/scripts/check-content.py

# Binary check: every image, archive, font, PDF and USD crate file git would commit is intact (a PNG's chunk CRCs, a
# ZIP's member CRCs, the other formats' magic bytes and end markers), so a file damaged by a text-mode copy or a
# line-ending conversion fails here instead of on the docs site. Policy: .github/scripts/check-binaries.py.
binary-check:
	python3 .github/scripts/check-binaries.py

# Artifact privacy check: nothing in dist/ identifies the machine or the person that built it: no direct_url.json
# (pip's record of a wheel installed by path, which holds that path) and none of the build host's own locations (the
# repository's path, the home folder, their Windows forms under WSL) in any zip or wheel, the wheels inside the zips
# included. Needs a build. Policy: .github/scripts/check-artifacts.py.
artifact-check:
	python3 .github/scripts/check-artifacts.py dist

# Strict docs build (broken links and anchors fail), into a temporary directory, leaving docs/dist/ alone
docs-check:
	$(MAKE) -C docs check

# The generated VS Code settings (ise/.vscode/settings.json, gitignored; spec D3): a WARNING when the file is missing,
# older than its template, or no longer what the template and the installed Isaac Sim would generate. Never fails:
# the file is a developer's, not an input of the build (CI has no Isaac Sim and no generated file).
vscode-check:
	python3 .github/scripts/vscode-settings.py --check

# Code-quality tools (ADR-0046; docs: Extension Development > Code Quality): ruff (lint + format), mypy, vulture
# (dead code), bandit (security), interrogate (docstrings), radon/xenon (complexity), pip-audit (known
# vulnerabilities), deptry (declared vs. used dependencies), import-linter (architecture contracts), coverage. All
# CONFIGURED, NONE ENFORCED (the user, 2026-11-04): the code doesn't meet them yet, and enabling a tool means fixing
# its findings first. `make quality` runs every tool over the three code trees (iss/, iscp/, ise/exts/amt.dtp.ise)
# and NEVER fails: each tool's output, then one table of finding counts. `make quality-<tool>` runs one tool and
# DOES fail on findings. To enforce a tool, name it in QUALITY_ENFORCE (space-separated: `make check
# QUALITY_ENFORCE="ruff imports"`, or edit the default below to make it permanent, which is what CI then runs):
# `check` depends on the named tools' failing targets. The tools come from the `dev` extras of both pyprojects and
# run from the dev venvs (created or refreshed here through the subprojects' `dev` targets; Windows: quality.bat).
# Configuration, one place per tool: ruff.toml, .importlinter and pyproject.toml at the root (vulture, bandit,
# interrogate), iss/pyproject.toml and iscp/pyproject.toml (mypy, pytest, coverage, deptry); the driver is
# .github/scripts/quality.py; QUALITY_TOOLS and QUALITY_ENFORCE are defined at the top (before `check`).
# `make lint` is kept as the ruff + mypy pair it always was.
quality_script = .github/scripts/quality.py

quality: quality-venvs
	python3 $(quality_script) --report --enforced "$(QUALITY_ENFORCE)"

$(addprefix quality-,$(QUALITY_TOOLS)): quality-%: quality-venvs
	python3 $(quality_script) $*

quality-venvs:
	$(MAKE) -C iss dev
	$(MAKE) -C iscp dev

lint: quality-ruff quality-mypy

# Test suites, each against its freshly built wheel in a throwaway venv: the lib (iss/tests, with the `server` and
# `usd` extras under the record's constraints, so the USD tests run on usd-core at Isaac's OpenUSD version: Tier 2)
# and the co-processor (iscp/tests, with the lib wheel it depends on). Both suites check their pins against the
# record (Tier 1). ci.yml runs this as a REQUIRED status check. The extension needs Isaac Sim (Tier 3, by hand).
test:
	$(MAKE) -C iss test
	$(MAKE) -C iscp test

# Tier 3 (spec §11, §13, §14 check 6; ADR-0042): Isaac Sim itself, headless, from the install behind ise/isaac-sim,
# with the extension enabled from the checkout's ise/exts (or from a built zip: `make isaac-test ZIP=dist/<zip>`,
# unzipped into the gitignored ise/build/isaac-test/). The checks run inside Kit (.github/scripts/isaac-test-kit.py):
# the extension starts, amt.dtp.iss imports from pip_prebundle at the extension's version, the running Isaac Sim,
# Python and OpenUSD equal the record (I4), the platform is one the record lists, the four APIs (8011-8014) answer
# and the coprocessor's version equals the extension's within the budget of its launch path (10 s from a bundle).
# Kit's log is collected into the output folder; exit 1 on any FAIL. Needs a GPU machine and a Linux Isaac Sim: it
# is NOT run from WSL against a Windows install (Windows: ise\isaac-test.bat, with Isaac Sim's own Python).
# Slow (minutes) and it owns ports 8011-8014 meanwhile, so it is a release-checklist step for a developer, never a CI
# job; agents run it only when asked (AGENTS.md). A pass is stated in the PR or the release notes, never in a file
# (ADR-0047: contributors run it best effort on the platforms they have).
isaac-test:
	@test -d ise/isaac-sim || { echo "isaac-test: ise/isaac-sim is missing. Link your Isaac Sim install there first:" >&2; \
		echo "  Linux:   ln -s <Isaac Sim install directory> ise/isaac-sim" >&2; \
		echo "  Windows: mklink /D ise\\isaac-sim <Isaac Sim install directory>   (or mklink /J, which needs no privilege)" >&2; exit 1; }
	python3 .github/scripts/isaac-test.py $(if $(ZIP),"$(ZIP)") $(ISAAC_TEST_ARGS)

# `clean` removes build outputs (the venvs and the extension's wheel cache are kept: the venvs are only updated when
# their dependency files change, and a complete cache lets the bundles rebuild without the network); `distclean` also
# removes the venvs and the wheel cache, for a completely fresh build.
clean:
	rm -rf dist/
	$(MAKE) -C ise clean
	$(MAKE) -C docs clean
	$(MAKE) -C iscp clean
	$(MAKE) -C iss clean

distclean: clean
	$(MAKE) -C ise distclean
	$(MAKE) -C docs distclean
	$(MAKE) -C iss distclean
	$(MAKE) -C iscp distclean
