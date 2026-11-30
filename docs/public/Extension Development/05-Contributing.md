---
title: 'Contributing'
---

# Contributing

!!! note "Status"
    Moved here verbatim from the repository's `CONTRIBUTING.md` on 2026-11-03, which now points at this page. It
    describes the branch model and release process **as they work today**. [Build and Release](04-Build-and-Release.md)
    describes the build the repository is moving to; where the two differ on build details (version stamping, artifact
    names), that page is the target and this one is the present.

This document describes the branch model, version conventions, release process, and branch
    protection rules for the **AMT DTP Isaac Sim Service (ISS)**. It's organized by what you're
    trying to do: start with [Overview](#overview) for the mental model, then jump to the section
    that matches your task:

- [Licensing of contributions](#licensing-of-contributions)
- [Adding a feature](#adding-a-feature)
- [Creating a bug fix](#creating-a-bug-fix)
- [Creating a new release](#creating-a-new-release)
- [Branch protection rules](#branch-protection-rules)


## Overview

### What the build produces

What `make` produces, the targets, the tests and CI are described in [Build and Release](04-Build-and-Release.md);
    this page is about the branch model, the version conventions and the release procedure. The release workflow
    uploads **everything in `dist/`** to the GitHub Release — there is no per-artifact allowlist, so anything `make`
    emits ships.

### Branch naming conventions

| Branch | Lifetime | Purpose |
|---|---|---|
| `main` | long-lived, protected | Staging area for the next minor release. All new features land here first. |
| `release/X.Y` | long-lived, protected | Published release branch for version line `X.Y`. Every push here runs the release workflow; it ships `vX.Y.Z` unless that tag already exists. |
| `dev/X.Y` | long-lived, protected | Staging area for `X.Y.x` patches (`X.Y.1`, `X.Y.2`, …). Created automatically by the release workflow when the first stable `X.Y.0` ships. |
| `feature/<short-name>` | short-lived | Feature work, branched off `main`, merged back via PR. |
| `bugfix/<short-name>` | short-lived | Bug fixes for an existing release line, branched off `dev/X.Y`, merged back via PR. |
| `forwardport/<short-name>` | short-lived | Forward-ports a bug fix from `dev/X.Y` to `main`. |

### Version naming conventions

Versions follow [semver](https://semver.org/): `MAJOR.MINOR.PATCH[-PRERELEASE]`.

- `0.2.0-alpha.1` — early prerelease, internal testing
- `0.2.0-beta.1` — feature-complete prerelease, broader testing
- `0.2.0-rc.1` — release candidate, expected to become the stable release
- `0.2.0` — stable release (no suffix)

The `-` suffix is the semver pre-release marker. Any value matching `X.Y.Z-<anything>` produces a
    prerelease on GitHub; a bare `X.Y.Z` produces a stable release.

The `version` field in
    [`ise/exts/amt.dtp.ise/config/extension.toml`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/ise/exts/amt.dtp.ise/config/extension.toml)
    is the **single source of truth**. Every sub-makefile and both CI workflows read it through
    [`.github/scripts/read-version.sh`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/.github/scripts/read-version.sh), the one reader.
    Bumping that field *is*
    cutting the release. (The various `__version__.py` / `__init__.py` files in the source tree are
    *stamped from* this value during `make` and reset to `0.0.0` afterward — they are build outputs,
    not things you edit.)

```mermaid
flowchart LR
    V["extension.toml<br/><b>version = 0.2.0-rc.1</b>"]
    V -->|"stamped into the extension,<br/>docs site, and wheel<br/>during make"| BIN["dist/ artifacts<br/>(carry the version)"]
    V -->|"workflow derives<br/>tag = v{version}"| T["git tag<br/><b>v0.2.0-rc.1</b><br/>(created by CI)"]
    T -->|"contains '-'?<br/>yes → prerelease<br/>no → release"| P["GitHub Release<br/>prerelease flag"]
    V -->|"used in artifact names"| N["amt_dtp_ise-0.2.0-rc.1*.zip<br/>amt_dtp_ise_docs-0.2.0-rc.1.zip<br/>*.whl"]
```

The `version` value drives:

1. **The version stamped into each built component** (extension, docs site title, wheel metadata),
    applied by the makefiles at build time.
2. **The git tag created by the workflow**, formatted as `v{version}`.
3. **The artifact filenames** in `dist/` (`amt_dtp_ise-{version}*.zip`,
    `amt_dtp_ise_docs-{version}.zip`, the wheel version).
4. **Whether GitHub marks the release as a prerelease**, determined by whether the version contains
    a `-`.

### Branch flow

```mermaid
flowchart LR
    F["feature/&lt;name&gt;<br/>(short-lived)"] -->|PR| M["main<br/>(staging for next version)"]
    M -->|"cut + PR<br/>(new minor)"| RL["release/X.&lt;new&gt;<br/>(published)"]
    B["bugfix/&lt;name&gt;<br/>(short-lived)"] -->|PR| D["dev/X.Y<br/>(staging for X.Y patches)"]
    D -->|"PR<br/>(ships patch)"| RX["release/X.Y<br/>(published)"]
    RX -.->|"any push"| W["release.yml<br/>workflow"]
    RL -.->|"any push"| W
    W -->|"creates tag<br/>+ GitHub Release"| GR["v{version}"]
    W -.->|"creates on first<br/>stable X.Y.0"| D
```

Every published release flows through a staging branch (`main` for the next version, `dev/X.Y` for
    older lines) into the corresponding protected `release/*` branch. The push that lands the
    version change on `release/*` is what triggers the workflow.

### Triggering a release

The workflow fires on **every push to a `release/*` branch**. What decides whether a release is
    actually published is not which files the push touched, but whether the tag implied by the
    version already exists on the remote — if it does, the workflow skips itself in ~15 seconds
    with a `::notice::` and builds nothing.

> **The trigger has no `paths` filter, deliberately.**
>
> It used to fire only on pushes that modified
>     [`extension.toml`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/ise/exts/amt.dtp.ise/config/extension.toml). That made merging `main`
>     into `release/0.1` *without* a version bump a **completely silent no-op** — GitHub evaluates a
>     push's `paths` filter against a two-dot diff of the push's before/after SHAs, so when both tips
>     carried the same version the filter matched nothing, no run was queued, and nothing was
>     reported anywhere. A release that does not happen must not look identical to one that was
>     never requested.
>
> ⚠️ **Consequence:** a push to a release branch whose version is **not yet tagged** will publish,
>     whatever files it touched. Doc fixes and dependency bumps are no longer automatically
>     release-free — land them on `main` (or after the release) rather than on a release branch
>     sitting at an unreleased version.

```mermaid
flowchart LR
    A["PR merge to release/0.1<br/>(any push)"] -->|push| B["release.yml<br/>workflow"]
    B --> C{"Tag v0.1.1<br/>already exists?"}
    C -->|yes| Skip["Skip — already released"]
    C -->|no| D["build-linux"]
    D --> E["Create and push tag v0.1.1"]
    E --> F["GitHub Release v0.1.1<br/>(uploads all of dist/)"]
    F --> G{"stable (no '-')<br/>and dev/0.1 missing?"}
    G -->|yes| H["Create dev/0.1<br/>at this commit"]
    G -->|no| Done["Done"]
```

Before building, the workflow validates two things:

- **The version is valid semver** (`MAJOR.MINOR.PATCH[-PRERELEASE]`).
- **The branch name matches the version's `X.Y`** — `release/0.1` must hold a `0.1.x` version, not
    `0.2.x`. This catches the "merged the wrong PR into the wrong branch" mistake.

The PR gate checks two more things, **before** the merge:

- **A PR into `main`, `dev/X.Y` or `release/X.Y` whose version is already tagged on the remote is
    refused.**
    A released version must never be the *current* version on a staging or release branch. Into
    `release/*`, merging it could only produce a run that skips itself. Into `main`, the stale
    number would ride the next forward-merge into `release/*` and silently produce nothing there.
    Refusing it at the door is what stops a released version from trickling anywhere.
- ⚠️ **Two consequences.** The first PR into `main` after a release must carry the version bump —
    until someone bumps it, `main` sits at a released version and the gate stays red. And syncing a
    release branch with `main` *without* releasing is no longer a single merge: bump the version, or
    push the sync commits some other way.

Every protected branch is covered: `main`, `dev/X.Y` and `release/X.Y`. `dev/X.Y` is the `main` of
    its patch line, so the same reasoning applies one level down — a fix landing on `dev/1.0` while
    it still reads `1.0.0` would forward into `release/1.0` and release nothing.

**Only the first PR after a release has to bump.** Once a branch reads an unreleased version, later
    PRs onto it pass without bumping again, so several fixes accumulate under one pending number —
    which is what ships when the branch is forwarded. Concretely, after `v1.0.0`:

| PR | Version on the branch | Gate |
|---|---|---|
| bugfix A into `dev/1.0`, no bump | `1.0.0` (released) | ❌ refused — bump it |
| bugfix A into `dev/1.0`, bumped | `1.0.1` | ✅ |
| bugfix B into `dev/1.0`, no bump needed | `1.0.1` | ✅ |
| bugfix C into `dev/1.0`, no bump needed | `1.0.1` | ✅ |
| `dev/1.0` → `release/1.0` | `1.0.1` | ✅ ships `v1.0.1` with A + B + C |
| bugfix D into `dev/1.0`, no bump | `1.0.1` (now released) | ❌ refused — bump to `1.0.2` |

Short-lived branches (`feature/*`, `bugfix/*`, `forwardport/*`) are not PR targets, so nothing
    changes for them.

If the tag implied by the version already exists on the remote, the workflow skips (preventing
    re-runs on a non-version commit, or on the same commit being pushed twice). To re-run a release
    — for example if the artifact upload flaked — invoke the workflow manually via the **Run
    workflow** button on the Actions tab, selecting the appropriate `release/X.Y` branch; manual
    runs proceed even when the tag already exists, and the existing GitHub Release is updated in
    place.

After publishing, the workflow creates the line's `dev/X.Y` staging branch if it doesn't already
    exist — but **only for stable releases** (a version without a `-` suffix). It's seeded from
    the just-released commit, so a freshly created `dev/X.Y` is identical to `release/X.Y`.
    Prereleases skip this step, and once `dev/X.Y` exists the workflow never touches it again. For
    this to work, branch protection on `dev/*` must allow the workflow to create branches (see
    [Branch protection rules](#branch-protection-rules)).


## Licensing of contributions

This repository is licensed under the Apache License 2.0 (`LICENSE.TXT`). By submitting a pull
    request or any other contribution, you agree that it is licensed under the Apache License 2.0,
    as section 5 of that license provides, and that you have the right to submit it. No separate
    contributor agreement is required.

Every commit must carry a `Signed-off-by:` line with your real name and email, certifying the
    [Developer Certificate of Origin](https://developercertificate.org/) (`git commit -s` adds it).
    Third-party code, models or assets in a contribution must be identified in the pull request with
    their source and license, and must be compatible with the Apache License 2.0 (see the licensing
    rules in `AGENTS.md` and the `THIRD-PARTY-NOTICES.md` files).

## Adding a feature

New features always land on `main` first via a short-lived feature branch. They ship in the next
    minor release.

```mermaid
gitGraph
    commit id: "main"
    branch feature/my-feature
    commit id: "implement"
    commit id: "tests + docs"
    checkout main
    merge feature/my-feature
```

```bash
git fetch origin
git switch main
git pull --ff-only

# Create a feature branch off main
git switch -c feature/short-description

# ... make changes ...
git add -A
git commit -m "describe the change"

git push -u origin feature/short-description
```

On GitHub, open a PR with **base: `main`** and **compare: `feature/short-description`**. After
    review and merge, delete the feature branch.

The feature is now on `main` but does not appear in any release until either:

- a new minor is cut (see [Creating a new release](#creating-a-new-release)), or
- the feature is forward-ported into an existing `dev/X.Y` branch (uncommon — usually new features
    aren't backported to older lines).


## Creating a bug fix

Bug fixes for an existing released line flow through `dev/X.Y` (staging) → `release/X.Y`
    (published), then are forward-ported to `main` so future minor releases inherit the fix.

Assume `v1.0.0` is shipped, `v1.1.0-rc.1` is in development on `main`, and a bug is found in 1.0.0
    that also exists on `main`.

```mermaid
gitGraph
    commit id: "main at 1.1 dev"
    branch release/1.0
    commit id: "v1.0.0" tag: "v1.0.0"
    branch dev/1.0
    branch bugfix/issue
    commit id: "fix bug"
    commit id: "bump to 1.0.1"
    checkout dev/1.0
    merge bugfix/issue
    checkout release/1.0
    merge dev/1.0 tag: "v1.0.1"
    checkout main
    branch forwardport/issue
    cherry-pick id: "fix bug"
    checkout main
    merge forwardport/issue
```

`dev/1.0` already exists here — the release workflow created it from `release/1.0` when `v1.0.0`
    shipped, so you branch straight off it.

### 1. Create a bugfix branch off `dev/X.Y`

```bash
git fetch origin
git switch dev/1.0
git pull --ff-only

git switch -c bugfix/issue-summary

# ... make the fix ...
# Bump the version in ise/exts/amt.dtp.ise/config/extension.toml to "1.0.1" —
# this is what triggers the release on merge.
git add -A
git commit -m "fix: short description, bump to 1.0.1"

git push -u origin bugfix/issue-summary
```

### 2. PR the bugfix into `dev/X.Y`

Open a PR with **base: `dev/1.0`** and **compare: `bugfix/issue-summary`** and merge. Nothing
    ships yet — `dev/X.Y` is staging, not published.

### 3. Forward `dev/X.Y` into `release/X.Y` to ship

On GitHub, open a PR with **base: `release/1.0`** and **compare: `dev/1.0`** and merge. The merge
    brings the version bump into `release/1.0`, fires the release workflow, and publishes
    `v1.0.1`.

### 4. Forward-port the fix to `main`

If the bug also exists on `main`, cherry-pick the fix commit(s) into a forwardport branch off
    `main`. You want to bring the fix across but **not** the version bump (`main`'s version line is
    independent of `1.0.x`).

```bash
git fetch origin
git switch main
git pull --ff-only
git switch -c forwardport/issue-summary
```

For a single-commit fix, cherry-pick the SHA:

```bash
git cherry-pick <fix-commit-sha>
```

For multiple fix commits, list them or cherry-pick a range:

```bash
# List individually (oldest first):
git cherry-pick <c1> <c2> <c3>

# Or as a range. `A^..B` means commit A inclusive through commit B inclusive:
git cherry-pick <first-fix>^..<last-fix>

# Or, if `bugfix/issue-summary` is structured as [fix commits...] + [version bump],
# cherry-pick everything new on the bugfix branch except its last commit:
git cherry-pick dev/1.0..bugfix/issue-summary~1
```

Conflicts can surface on any commit in a multi-commit cherry-pick. Resolve files, stage them with
    `git add`, and continue with `git cherry-pick --continue` (or `git cherry-pick --abort` to bail
    entirely).

```bash
git push -u origin forwardport/issue-summary
```

Open a PR with **base: `main`** and **compare: `forwardport/issue-summary`** and merge.

### Reverse direction (fix on `main` first)

If the bug is easier to reproduce on `main`, develop the fix there first, then cherry-pick the fix
    commit onto a bugfix branch off `dev/1.0` (which also bumps the version), and PR into
    `dev/1.0`. Pick whichever direction lets you reproduce and verify the bug most easily.

### Backporting across multiple older lines

If the same bug needs to ship in multiple older lines (e.g. `1.0.x` and `1.1.x`), repeat steps 1–3
    for each `dev/X.Y` independently. Each line needs its own version bump (`1.0.1` for
    `dev/1.0`, `1.1.1` for `dev/1.1`), so each backport is its own bugfix branch and PR pair.

### Squash-merge alternative

If multi-commit forward-ports become routine, consider configuring `dev/*` to use **Squash and
    merge** for bugfix PRs — every bugfix then lands on the dev branch as a single commit, and
    forward-porting is always a single `git cherry-pick`. Trade-off: the granular history of how
    the fix was built up is collapsed. If you also want to keep the version bump out of the
    squashed commit, split the bugfix into two PRs — but **bump first, then fix**. The version
    gate refuses a PR onto `dev/X.Y` while the branch still reads the version that just
    shipped, so a fix-only PR is red until the bump has landed. Reversing the order avoids it.


## Creating a new release

"New release" here means cutting a new minor version (e.g. `1.0` → `1.1`): a new `release/X.Y`
    branch with its initial `X.Y.0` release. Patch releases on an existing line are covered in
    [Creating a bug fix](#creating-a-bug-fix).

Mechanically: land the version bump on `main`, then forward `main` into `release/X.Y` with a
    **merge commit**. If the line is brand new, you create `release/X.Y` first. Both cases are below.

You no longer create `dev/X.Y` by hand. The release workflow creates `dev/X.Y` automatically when
    the **first stable `X.Y.0`** of the line ships, seeded from that released commit (see
    [Triggering a release](#triggering-a-release)). Prereleases (`-rc`, `-beta`, …) don't create it,
    so `dev/X.Y` never lags behind `release/X.Y` at a prerelease commit.

```mermaid
gitGraph
    commit id: "main: 1.0 leading edge"
    branch release/1.1
    checkout main
    commit id: "bump to 1.1.0-rc.1"
    checkout release/1.1
    merge main tag: "v1.1.0-rc.1"
    checkout main
    commit id: "bump to 1.1.0"
    checkout release/1.1
    merge main tag: "v1.1.0"
    branch dev/1.1
    checkout main
    commit id: "next feature"
```

`dev/1.1` above is created by the workflow off `release/1.1` at the `v1.1.0` commit — not by you.

### Before a PR

The checks CI runs (`make`, `make test`, `make check`) gate every PR, so they are green by the time anything
merges. What CI cannot run is the real Isaac Sim ([Build and Release](04-Build-and-Release.md#tests), Tier 3):
there are no GPU runners. So Tier 3 is asked of you as a **best effort**, never as a gate:

- **Before a PR into `main`**, run Tier 3 from your checkout on the platforms you have (`ise\isaac-test.bat` on
  Windows, `make isaac-test` on Linux; it needs a GPU machine with the `ise/isaac-sim` link and ports 8011-8014
  free) and say in the PR which platforms you ran and the result, or that you could not run it and why. The pull
  request template has the line. Not everyone has every platform, and a PR is not held for a platform nobody can
  run; a reviewer who has it may run it.
- **While working, test what you touch**: one test file or a `-k` expression from the subproject's development
  environment (`dev.bat` / `make dev` install the package editable with pytest), then the subproject's suite
  (`iss\test.bat` / `make -C iss test`, `make -C iscp test`) or `make test` when the change spans subprojects, as the
  final pass. AI agents follow the same loop (`AGENTS.md`), and they never run Tier 3 on their own: an agent whose
  change touches the extension asks you to run it before you commit.

The release checklist then adds:

- [ ] **Tier 3 run from each platform zip someone can run**: `make isaac-test
      ZIP=dist/amt_dtp_ise-<version>-<os>-<arch>.zip` (Linux) or `isaac-test.bat dist\amt_dtp_ise-<version>-windows-x86_64.zip`
      (Windows), on a machine of that platform. The platforms it ran on go in the release notes; the others ship as
      built (the Install page says so in general terms, and the extension warns at start only on a platform it does
      not ship for).
- [ ] The version bump (`extension.toml`), and release notes that name the Isaac Sim version from the record and
      the platforms Tier 3 ran on.

### 1. Initial release — `release/X.Y` does not exist yet

1. Land all changes, **including the version bump**, on `main`.

1. Create `release/X.Y` pointing at a commit *behind* the bump, then push it:

    ```bash
    # Branch off main, then move it back to a commit that predates the version bump.
    # Update this SHA to the current pre-bump baseline each time a new line is cut.
    git switch -c release/X.Y origin/main
    git reset --hard <pre-bump-baseline-sha>
    git push -u origin release/X.Y
    ```

    Only admins can create the branch (*Release Create and Approve*). Pushing it runs the release
    workflow if the start commit contains it (`release.yml` fires on every push to `release/*`): at a
    pre-bump commit the version's `X.Y` doesn't match the branch, so the run fails and publishes
    nothing. Expect that red run.

1. Open a PR **base: `release/X.Y`**, **compare: `main`** and merge with **Create a merge commit** —
    this fires the pipeline and publishes `vX.Y.Z`.

*Why start the branch behind the bump?* The release fires on the `main → release/X.Y` PR, and only
    if that PR actually changes the version on `release/X.Y`. If `release/X.Y` already equalled
    `main` the PR would be empty and nothing would ship — so the branch starts behind the bump and
    the forward carries the version change.

### 2. Subsequent release — `release/X.Y` already exists

1. Land all changes, **including the version bump**, on `main`.

1. Open a PR **base: `release/X.Y`**, **compare: `main`** and merge with **Create a merge commit** —
    this fires the pipeline and publishes `vX.Y.Z`.

The first **stable** `X.Y.0` shipped this way also makes the workflow create `dev/X.Y` (prereleases
    don't).

### One thing to watch

Forwarding `main` into `release/X.Y` ships **everything on `main` ahead of `release/X.Y`**, not just
    the version bump. If there's unrelated work-in-flight on `main`, hold it until the release lands —
    there's no way to forward *only* the bump.


## Branch protection rules

Protection is configured with **Rulesets** (Settings → Rules → Rulesets), not classic branch
    protection. Repository-wide pull-request settings enable all three merge methods; the per-branch
    rulesets below then narrow them and layer on the protections. Rulesets are **additive** — when
    more than one targets a branch, every rule applies and bypasses are evaluated per-ruleset (so an
    actor in one ruleset's bypass list is still bound by every other ruleset that lacks it).

### Repository pull request settings

`Settings > General > Pull Requests`

| Setting | Value |
|---|---|
| Allow merge commits | true (Pull request title) |
| Allow squash merging | true (Pull request title) |
| Allow rebase merging | true |

All three are enabled because a ruleset can only *narrow* the allowed merge methods, never add one.
    The per-branch rulesets restrict the actual choice: **Merge** into `release/*`, **Squash** into
    `main`/`dev/*`.

### Branch Ruleset: Release

| Setting | Value |
|---|---|
| Bypass List | [] |
| Target Branches | [release/*] |
| Restrict Creations | false |
| Restrict Updates | false |
| Restrict Deletions | true |
| Require Linear History | false |
| Require deployments to succeed | false |
| Require signed commits | false |
| Require a pull request before merging | true |
| Required approvals | 0 |
| Dismiss Stale pull request approvals when new commits are pushed | true |
| Require review from specific teams | false |
| Require review from Code Owners | false |
| Require approval of the most recent reviewable push | false |
| Require conversation resolution before merging | true |
| Allowed merge methods | [Merge] |
| Require status checks to pass | true |
| Require branches to be up to date before merging | false |
| Do not require status checks on creation | true |
| Status checks that are required | [build-linux, test, version-check] |
| Block force pushes | true |

Rationale:

- **Linear history off + merge methods = [Merge]** is the heart of the release flow: forwarding
    `main` into `release/X.Y` lands as a *merge commit*, so `release/X.Y` keeps main's real commit
    SHAs as ancestors and future forwards stay conflict-free. Squash or rebase would fork the
    history under new SHAs and re-introduce conflicts on every forward.
- **Require branches up to date = off** — leaving it on would force `main` (the PR head) to contain
    `release/*`'s accumulated merge commits before each forward, demanding back-merges of `release/*`
    into `main`. Off avoids that.
- **`version-check` is required here** (and only here): it validates that the version's `X.Y`
    matches the target `release/X.Y` *before* merge, catching the "wrong version on the wrong branch"
    mistake pre-merge. A new release branch must be cut from a commit that already contains the
    `version-check` job (i.e. current `main`), or the required check can't report and the PR hangs.
- **Restrict Creations = false here**; creation is restricted in the separate *Release Create and
    Approve* ruleset so that restriction can carry an admin bypass without also exempting admins
    from this ruleset's checks and merge-method rules.
- **Do not require status checks on creation = true.** This ruleset has no bypass list, so with it
    off nobody, admins included, can push a new `release/X.Y`: the start commit has never had the
    required checks run on it (`ci.yml` runs on pull requests, not pushes), and GitHub refuses the
    creation as a rule violation. The admin bypass on *Release Create and Approve* doesn't help,
    because a bypass exempts an actor only from the ruleset that lists it. Creation stays limited to
    admins, and every later change still arrives by a PR that must pass the checks.

### Branch Ruleset: Release Create and Approve

| Setting | Value |
|---|---|
| Bypass List | [Organization admin (Always allow), Repository admin (Always allow)] |
| Target Branches | [release/*] |
| Restrict Creations | true |
| Require a pull request before merging | true |
| Required approvals | 1 |

All other settings false.

This overlays `release/*` with the rules that should be **admin-bypassable**. Restrict Creations
    limits who can cut a new `release/X.Y` to admins (the release workflow never creates release
    branches — you do). Required approvals = 1 means collaborators need a review, while an admin can
    self-merge. Because bypass is per-ruleset, an admin bypasses *only* creation + approval here and
    is still bound by the base *Release* ruleset's PR requirement, status checks, and Merge-only
    method.

> **Why "Require approval of the most recent reviewable push" is off everywhere.** That setting
> lives on the base *Release* / *Main and Dev* rulesets, which have **no bypass list** — so it
> applies even to admins, and it requires an approval from someone *other than* the last pusher.
> With a solo maintainer (you can't approve your own PR) and no bypass, it makes every `release/*`
> forward unmergeable. The approval gate for collaborators is kept via *Required approvals = 1* on
> this ruleset (which admins **can** bypass); don't re-enable "most recent reviewable push" on the
> base rulesets unless you also move it onto a ruleset that admins can bypass.

### Branch Ruleset: Main and Dev

| Setting | Value |
|---|---|
| Bypass List | [] |
| Target Branches | [main, dev/*] |
| Restrict Creations | false |
| Restrict Updates | false |
| Restrict Deletions | true |
| Require Linear History | true |
| Require deployments to succeed | false |
| Require signed commits | false |
| Require a pull request before merging | true |
| Required approvals | 0 |
| Dismiss Stale pull request approvals when new commits are pushed | true |
| Require review from specific teams | false |
| Require review from Code Owners | false |
| Require approval of the most recent reviewable push | false |
| Require conversation resolution before merging | true |
| Allowed merge methods | [Squash] |
| Require status checks to pass | true |
| Require branches to be up to date before merging | true |
| Do not require status checks on creation | true |
| Status checks that are required | [build-linux, test, version-check] |
| Block force pushes | true |

Rationale:

- **Linear history on + merge methods = [Squash]** keeps `main` and `dev/X.Y` a clean, linear
    staging history; features and bugfixes squash in.
- **Restrict Creations = false is intentional and must stay off.** The release workflow's
    `github-actions[bot]` auto-creates `dev/X.Y` on the first stable `X.Y.0`, and the default
    `GITHUB_TOKEN` **cannot be added to a ruleset bypass list** (the built-in Actions identity isn't
    a selectable bypass actor). `main` already exists and can't be recreated (deletion is blocked),
    so leaving creation open costs nothing — and pushes to *existing* branches are still PR-gated.
    Adding a creation restriction here (even with an admin bypass) would block the bot and fail the
    release job on its final step. If you ever need creation locked down, give the workflow a
    bypassable identity (a GitHub App token or admin PAT) instead of restricting it for the bot.
- **Do not require status checks on creation = true**, for the same bot: it creates `dev/X.Y` at
    the release merge commit, which carries only the release workflow's own runs, not every
    required check, and its token can't be a bypass actor. Creating a `dev/*` branch skips the
    checks; every change after that still arrives by a PR that must pass them.
- **`version-check` is required here too**: on PRs into `main` and `dev/X.Y` it refuses a version that is
    already released, so a merge can't leave the branch unable to ship. Its `X.Y`-against-branch
    check runs only on `release/*`.

### Tag Ruleset: Tags

| Setting | Value |
|---|---|
| Bypass List | [Organization admin (Always allow), Repository admin (Always allow)] |
| Target Tags | All Tags |
| Restrict creations | false |
| Restrict updates | false |
| Restrict deletions | true |
| Require linear history | false |
| Require deployments to succeed | false |
| Require signed commits | false |
| Require status checks to pass | false |
| Block force pushes | true |

**Creations are open** so the release workflow can push `v*` tags; it only ever *creates* a tag
    (never force-updates one — see [`release.yml`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/.github/workflows/release.yml), which reuses an
    existing tag rather than moving it), so **Block force pushes = true** doesn't interfere.
    **Restrict deletions = true with an admin bypass** keeps tags immutable to everyone except
    admins, who can still delete a botched tag to re-release.

### Pre-merge build check (`ci.yml`)

[`.github/workflows/ci.yml`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/.github/workflows/ci.yml) runs on **`pull_request` events targeting
    `main`, `dev/*`, and `release/*`**, with three jobs:

| Job | What it does |
|---|---|
| `build-linux` | Builds the project on Linux via `make build` and fails if `dist/` does not hold exactly the release artifacts (one platform zip per platform, the unbundled zip, the docs zip, the two wheels), then runs `make check` (the license, notices, content and docs checks; [Build and Release](04-Build-and-Release.md#what-is-checked-and-where)) — catching build, packaging, import and licensing breakage *before* a PR merges. It does **not** upload artifacts to a release. |
| `test` | Runs `make test`: the lib's and the coprocessor's test suites, Tiers 1 and 2 ([Build and Release](04-Build-and-Release.md#tests)). Tier 3, the real Isaac Sim, is not a CI job: it is asked of the contributor, best effort ([Before a PR](#before-a-pr)). |
| `version-check` | Always validates that the version parses and is semver. For PRs into `release/*` it additionally checks the `X.Y` line against the branch and refuses a version that is already tagged (above); for PRs into `main` / `dev/*` those two are skipped. |

`version-check` reads the version through
    [`.github/scripts/read-version.sh`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/.github/scripts/read-version.sh) rather than inlining a
    parse; `release.yml` calls the same script. That is deliberate — the two workflows used to carry
    their own copy of the parse, and two copies of a parse drift. Required status-check names appear
    in a ruleset's search box after the workflow has run once on a PR.

The release workflow itself is **not** a required status check: it runs *after* merge (its trigger
    is the resulting push to `release/*`), so it can't be a pre-merge gate — which is exactly why
    build/version validation lives in `ci.yml`.

### Workflow permissions

The release workflow pushes tags and creates the `dev/X.Y` branch. The default `GITHUB_TOKEN`
    already has `contents: write` (set in
    [`.github/workflows/release.yml`](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service/blob/main/.github/workflows/release.yml) under `permissions:`). Tag
    pushes are allowed by the Tags ruleset (creations open); the `dev/X.Y` push relies on creations
    being open on the *Main and Dev* ruleset. If you've globally restricted workflow token
    permissions under **Settings → Actions → General → Workflow permissions**, ensure "Read and
    write permissions" is selected (or that the per-workflow `permissions: contents: write` override
    is honored).

### Things to verify

- **No conflicting org-level ruleset.** An org-wide ruleset that restricts branch creation would
    override these repo settings and block `dev/X.Y` auto-creation regardless of the *Main and Dev*
    setting above.
- **`dev/X.Y` auto-creation is untested until the first stable release.** When you cut `X.Y.0` (no
    `-` suffix), watch the release job's final step to confirm `dev/X.Y` is actually created.
- **`dev/X.Y` creation and linear history ❓.** The workflow creates `dev/X.Y` at the release merge
    commit, a merge commit already on `release/X.Y`. The status-check rule no longer applies to
    that push (above), and the pull-request rule doesn't block creating a branch (cutting
    `release/0.1` passed it). GitHub's docs don't say whether *Require linear history* refuses a
    new branch whose tip is an existing merge commit, so watch that step on the first stable
    `X.Y.0`. If it is refused, disable *Main and Dev* briefly, push `dev/X.Y` from the release
    commit, and enable it again.
- **The `make` build runs green on a clean `ubuntu-latest` runner.** The build pip-installs the
    extension dependencies, builds the coprocessor wheel and the MkDocs site, and zips the
    extension — all of which need network access and the standard Linux toolchain (`make`, `rsync`,
    `zip`, `python3`). Confirm the first CI run on a PR goes green before relying on the gate.
