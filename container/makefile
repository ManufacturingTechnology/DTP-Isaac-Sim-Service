# Fetch the extension zip the image installs (the Dockerfile copies build/exts/*.zip into /isaac-sim/exts/ and
# unzips it), then `docker compose up -d` builds and starts the container.
#
# The version comes from ONE reader, shared with the makefiles and the CI workflows (see the script).
version := $(shell bash ../.github/scripts/read-version.sh)
ifeq ($(strip $(version)),)
$(error could not read the version -- run `bash ../.github/scripts/read-version.sh` to see why)
endif

# The release to deploy: `make TAG=v0.1.0` picks another one. Default: the version this checkout carries, so a
# checkout deploys its own release. One named asset is downloaded from that release, never `releases/latest` (which
# skips prereleases: https://docs.github.com/rest/releases/releases#get-the-latest-release). The asset's direct
# download URL is GitHub's documented one, /releases/download/<tag>/<asset>
# (https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases).
TAG ?= v$(version)
tag_version = $(patsubst v%,%,$(TAG))
# The extension zip of that release: the Linux x86_64 PLATFORM zip (build spec §7.3, ADR-0038), which carries the
# coprocessor's packages, so the coprocessor starts on Isaac Sim's own interpreter with no install and no network
# access inside the container. `make ASSET=amt_dtp_ise-<version>.zip` installs the unbundled zip instead (its
# coprocessor installs a venv on first start, which the Dockerfile's python3 packages are for).
ASSET ?= amt_dtp_ise-$(tag_version)-linux-x86_64.zip
repo = ManufacturingTechnology/DTP-Isaac-Sim-Service

# The base image is NVIDIA's Isaac Sim container at the version of the Isaac Sim environment record (build spec I3,
# ADR-0036), read through the record's one reader; `make ISAAC_SIM_VERSION=<tag>` overrides it. `make` writes both
# values into .env (gitignored), which `docker compose` reads for the Dockerfile's build args: the image tag, and the
# major.minor line that names Isaac Sim's per-user config folder and its asset root.
ISAAC_SIM_VERSION ?= $(shell python3 ../.github/scripts/isaac-record.py --get isaac_sim.version)
ifeq ($(strip $(ISAAC_SIM_VERSION)),)
$(error could not read the Isaac Sim version from the environment record -- run `python3 ../.github/scripts/isaac-record.py --get isaac_sim.version` to see why)
endif
ISAAC_SIM_LINE = $(basename $(ISAAC_SIM_VERSION))

.PHONY: all dev env config clean
all: env
	rm -rf build/exts && mkdir -p build/exts
	curl -fSL --retry 3 -o "build/exts/$(ASSET)" "https://github.com/$(repo)/releases/download/$(TAG)/$(ASSET)"
	@echo "Downloaded $(ASSET) from release $(TAG) into build/exts/"

# Install the zip this checkout built instead of a release: `make` at the repository root builds it into
# ise/dist/ (this makefile never builds it: only the root makefile orchestrates a build).
dev: env
	@test -f "../ise/dist/amt_dtp_ise-$(version)-linux-x86_64.zip" \
		|| { echo "container: ../ise/dist/amt_dtp_ise-$(version)-linux-x86_64.zip is missing; run \`make\` at the repository root first" >&2; exit 1; }
	rm -rf build/exts && mkdir -p build/exts
	cp "../ise/dist/amt_dtp_ise-$(version)-linux-x86_64.zip" build/exts/

# The build arguments for docker compose, from the record (see ISAAC_SIM_VERSION above)
env:
	printf 'ISAAC_SIM_VERSION=%s\nISAAC_SIM_LINE=%s\n' "$(ISAAC_SIM_VERSION)" "$(ISAAC_SIM_LINE)" > .env
	@echo "Isaac Sim $(ISAAC_SIM_VERSION) (base image nvcr.io/nvidia/isaac-sim:$(ISAAC_SIM_VERSION)) written to .env"

config:
	docker cp amt-dtp-iss:"/isaac-sim/.local/share/ov/data/Kit/Isaac-Sim Streaming/$(ISAAC_SIM_LINE)/user.config.json" "build/user.config.json"

clean:
	rm -rf build/exts/ .env
	docker compose down || true
	docker image rm amt-dtp-iss || true
	docker volume rm amt-dtp-iss-cache-main || true
	docker volume rm amt-dtp-iss-cache-compute || true
	docker volume rm amt-dtp-iss-logs || true
	docker volume rm amt-dtp-iss-config || true
	docker volume rm amt-dtp-iss-data || true
	docker volume rm amt-dtp-iss-pkg || true
	docker volume rm amt-dtp-iss-files || true
