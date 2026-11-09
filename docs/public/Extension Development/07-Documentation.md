---
title: 'Documentation'
---

# Documentation

This site is one of the repository's subprojects, `docs/` ([Repository Structure](03-Repository-Structure.md)): a
[MkDocs](https://www.mkdocs.org/) site with the [Material](https://squidfunk.github.io/mkdocs-material/) theme,
built once, published online and embedded in the extension, so an installed extension always carries the docs for
its own version. This page explains how the documentation is laid out, which parts are public, how each build is
produced and served, and where work in progress lives before it becomes documentation.

## The folders

```
docs/
  public/       # the user docs: this site. Tracked. The ONLY input of the public build.
  agents/       # the agent knowledge base: Reference/ (as-built), Specs/ (leading design), Research/,
                # index.md. Tracked. Rendered only by the developer build, as "Agent Docs".
  scratch/      # local working docs: drafts, plans, dated research in progress, by topic. Gitignored.
                # Rendered only by the developer build, as "Scratch Docs".
  hooks/        # MkDocs hooks (plain Python files; no plugins beyond the pinned ones)
  mkdocs.yml    # the public build
  mkdocs.dev.yml# the developer build
  dist/         # the built public site (gitignored); the extension embeds it
  .dev/         # the developer build's staging tree (gitignored)
working/        # at the repository root: non-doc working files (probes, prototypes, harnesses, downloads).
                # Gitignored except its README, which says what goes where.
```

| Folder | What belongs there | Who reads it |
|---|---|---|
| `docs/public/` | What a user of the service, a testbed builder, an asset developer or a contributor needs: concepts, workflows, API usage, the development process. Written ahead of the code where a design is decided (marked *Planned*), corrected to what was built when the code lands. | everyone; published |
| `docs/agents/` | What a coding agent (or a developer) needs to work on the repository without breaking it: the as-built reference (`Reference/`, including the decisions log and the glossary), the leading technical specifications (`Specs/`), finished research (`Research/`). Terse and dense by design. | agents and contributors; developer build only |
| `docs/scratch/` | Work that is not settled: explorations, drafts, plans, dated research reports and their supporting material, organized by topic. Local to one checkout. | the person and agents working on that checkout |
| `working/` | Work that is not a document: throwaway probe scripts, prototypes, offline test harnesses, downloaded or extracted things, saved tool output. Local to one checkout. | the same |

The repository's `AGENTS.md` (the entry point for coding agents) carries the rules behind this split; `docs/agents/`
starts at its own `index.md`.

## Two builds from one tree

MkDocs renders one documentation directory. The two builds differ in which folders that directory holds:

| | Public build | Developer build |
|---|---|---|
| Config | `docs/mkdocs.yml`, `docs_dir: public` | `docs/mkdocs.dev.yml` (inherits the public config), `docs_dir: .dev/docs` |
| Content | `public/` only | `public/` at the root, plus `agents/` as *Agent Docs* and `scratch/` as *Scratch Docs* |
| Build | `make` in `docs/` (Linux, or WSL on Windows), into `docs/dist/`; the root `make` runs it before building the extension | `make dev` in `docs/` or `docs\dev.bat` (Windows, no WSL), served on `http://127.0.0.1:4000/` with live reload |
| Strict check | `make check` in `docs/` (the root `make check` and CI run it) | `make dev-check` in `docs/`, by hand |
| Shipped | yes: online, and inside every extension zip | never |

The developer build cannot point MkDocs at three sibling folders, so a hook, `docs/hooks/dev_stage.py`, assembles a
staging tree `docs/.dev/docs/` before every build: a copy of `public/` at its root (so every relative link resolves
exactly as in the public build), `agents/` copied to `Agent Docs/`, `scratch/` copied to `Scratch Docs/`. The copy is
incremental and removes what no longer exists in the sources. While serving, the hook watches the three source
folders instead of the staging tree, so an edit anywhere rebuilds the site once. The staging folder must exist
before MkDocs reads the config, which is why `make dev`, `make dev-check` and `dev.bat` create it (`mkdir -p
.dev/docs`) first; `make clean` removes it with `dist/`. Copies rather than links: creating file symlinks on Windows
needs privileges, and the file watcher must see edits on every platform.

## Navigation

The public build's navigation is the chapter list in `mkdocs.yml` (Getting Started, Testbed Development, Asset
Development, Extension Development), each chapter expanded from its folder. The developer build appends two
root-level entries after them, always last: **Agent Docs** (the `agents/` tree; its `Reference/` folder is left
out, because those pages are written for agents and read from the files) and **Scratch Docs** (the `scratch/`
tree). Folder names become navigation labels, so the folders inside `agents/` are capitalized (`Specs/`,
`Research/`) and the topic folders inside `scratch/` are lowercase. A fresh clone has no `scratch/`; the
entry is then dropped rather than left empty.

## Links: one way only

Pages in `agents/` and `scratch/` may link to pages in `public/` with relative paths, written as if their folder sat
inside `public/` (`../Asset Development/050-Segments-and-Control-APIs.md` from `agents/Specs/`), which is where the
developer build stages them. **Pages in `public/` never link to `agents/` or `scratch/`:** the public site does not
contain them, and with the folders side by side the target is outside the public build's documentation directory,
so MkDocs reports the link, a hook adds a warning that names the rule, and the strict build fails. Content that a
user needs moves into `public/`; a link does not.

## From scratch to documentation

Nothing in `scratch/` or `working/` is published or committed; both are the place where something is worked out
before it is settled. Settled results are **promoted** into tracked files, each to the folder of its kind:

| Result | Goes to |
|---|---|
| a decision | `docs/agents/Reference/decisions.md` (an ADR) |
| a design the code will follow | `docs/agents/Specs/` |
| a fact about how the code works now | `docs/agents/Reference/` |
| finished, reviewed research | `docs/agents/Research/` (dated, immutable; corrections go in a new report) |
| knowledge a user needs | `docs/public/` |
| a harness or prototype that proved itself | a subproject and its tests |

A tracked page may name a scratch or working file as its source, but must stand on its own: a clone has neither.
Confidential material may be read and worked on in `scratch/` and `working/` (both outside git), but only
generalized conclusions reach a tracked file; `make check` scans every tracked file for confidentiality markings and
NVIDIA-owned content.

## The embedded copy and the strict build

`make` at the repository root builds the public site first and then the extension, which copies `docs/dist/` into
`exts/amt.dtp.ise/docs/`; the extension serves it on port 8012, so the docs of the installed version are always
at hand, also offline. The site is self-contained: fonts, the diagram renderer and the search worker are downloaded
at build time and shipped with it ([Build and Release](04-Build-and-Release.md)).

The build is checked strictly: a broken link, a missing anchor, a navigation entry without a page, or a public page
linking into the agent docs fails `make check` (and CI). Run it after editing the user docs; run `make dev-check`
after editing the knowledge base. The developer check is not part of CI, because it includes the local `scratch/`
folder, whose content differs per machine.
