---
title: 'Documentation structure'
audience: both
---

# Documentation structure

**Abstract.** The documentation is three sibling trees under `docs/` plus one root folder: `public/` (the user docs,
the only input of the public site), `agents/` (the knowledge base, tracked, developer build only), `scratch/`
(local working docs, gitignored) and `working/` (local non-doc work, gitignored except its README). The developer
build stages the three docs trees into one MkDocs `docs_dir` with a hook; its nav ends with *Agent Docs* and
*Scratch Docs*. Invariants: public never links to agents or scratch; an ignored folder is never the only source of
a tracked page. Verify against the code; may lag.

**Status:** **implemented** (2026-11-04, ADR-0045). **Backs:** *Extension Development › Documentation*
(`docs/public/Extension Development/07-Documentation.md`); the as-built commands are in
`Reference/dev-environment.md`, "Docs".

## 1. The layout

| Path | Contains | Tracked | Rendered by |
|---|---|---|---|
| `docs/public/` | the user docs: chapters as folders, `index.md`, `assets/`, `stylesheets/` | yes | the public build (at the root) and the developer build (at the root) |
| `docs/agents/` | `index.md`, `Reference/`, `Specs/`, `Research/` | yes | the developer build, as `Agent Docs/` (`Reference/` pruned from the nav and the build) |
| `docs/scratch/` | working docs by topic: drafts, plans, dated research and its `supporting/` material, topic `index.md` files; today also the offline harnesses and a prototype, until they move to `working/` | no (`docs/scratch/` in the root `.gitignore`) | the developer build, as `Scratch Docs/` |
| `working/` | `README.md` (tracked) and, locally, `probes/`, `prototypes/`, `harnesses/`, `scratchpad/` | README only (`working/*`, `!working/README.md`) | nothing |
| `docs/hooks/` | the MkDocs hooks: `nav_merge.py`, `exclude_theme_assets.py`, `isaac_record.py`, `dev_stage.py` | yes | – |
| `docs/.dev/docs/` | the developer build's staging tree | no (`docs/.gitignore`) | – |
| `docs/dist/` | the built public site | no | – |

What each folder may contain:

- `public/`: pages for users, testbed builders, asset developers and contributors; planned content marked
  (ADR-0019). No agent-only material, no working notes.
- `agents/`: as-built reference, specs, finished research, the decisions log, the glossary (`index.md` defines the
  genres and conventions). No project management, no personal reminders, no unsettled drafts (ADR-0017).
- `scratch/`: anything in progress that is a document. Private material may be read and drafted here (ADR-0026).
- `working/`: anything in progress that is not a document. Same confidentiality latitude; never run downloaded
  files as code.

## 2. Invariants

- **I1. One-way links.** A page in `public/` never links into `agents/` or `scratch/`. Physically enforced: the
  public build's `docs_dir` is `public/`, so the target is outside it, MkDocs' link validation (`validation:
  unrecognized_links: warn`) reports it, `hooks/nav_merge.py` adds a warning naming the rule, and `--strict` fails.
  Pages in `agents/` and `scratch/` link to `public/` pages with relative paths written as if their tree sat inside
  `public/` (`../Asset Development/…` from `agents/Specs/`), because that is where the developer build stages them.
- **I2. Nothing published depends on an ignored folder.** A tracked page may cite a `scratch/` or `working/` file
  as its source, but must stand on its own; no tracked index lists their files (ADR-0017).
- **I3. The public site is `public/` and nothing else.** No `exclude_docs` rule decides what is public; the folder
  does. The developer site is never shipped.
- **I4. Repo-relative paths, no confidential material** in any tracked file (AGENTS.md Rules); the hook
  `nav_merge.py` warns on absolute user paths in any page; `.github/scripts/check-content.py` scans tracked files.
- **I5. Folder names are nav labels** (`include_dir_to_nav`): capitalized inside `agents/` (`Reference/`, `Specs/`,
  `Research/`), lowercase for the trees and for topic folders inside `scratch/`.

## 3. The developer build's staging

`mkdocs.dev.yml` inherits `mkdocs.yml` and sets `docs_dir: .dev/docs`. The hook `hooks/dev_stage.py`:

- `on_pre_build`: mirrors `public/` → `.dev/docs/`, `agents/` → `.dev/docs/Agent Docs/`, `scratch/` →
  `.dev/docs/Scratch Docs/` (incremental by size and mtime, `shutil.copy2` keeps mtimes; deletes stage files no
  source has; skips `__pycache__`; creates the two folders even when a source is absent, as `scratch/` is in a clone).
  Copies, not links (Windows file symlinks need privileges; the watcher must see edits).
- `on_serve`: `server.unwatch(docs_dir)` and `server.watch(...)` on the three sources, so one edit is one rebuild
  (the rebuild re-syncs) instead of two (the sync writing into a watched stage).
- Not possible in a hook: MkDocs validates that `docs_dir` exists while loading the config, before hooks are imported
  (`config_options.Dir(exists=True)`), so `make dev`, `make dev-check` and `dev.bat` run `mkdir -p .dev/docs` first.
- `INHERIT` merges with `mergedeep` in replace mode, so the dev config repeats the parent's `hooks:` list and adds
  the stager.

No plugin is added: hooks, `docs_dir`, `nav` and `extra` are MkDocs' own (ask-first rule on dependencies).

## 4. The navigation rule

- Public build: the `nav:` list of `mkdocs.yml` (`index.md`, then the chapters, each a folder expanded by
  `include_dir_to_nav`).
- Developer build: the same, then `extra.nav_append.__root__` in `mkdocs.dev.yml` appends `Agent Docs: Agent Docs`
  and `Scratch Docs: Scratch Docs`, in this order, as the last two root-level entries; `extra.nav_exclude:
  [Agent Docs/Reference/]` prunes the agent-only reference pages from the nav and from the build (`nav_merge.py`,
  `on_config` + late `on_files`). An entry whose folder holds no page (`Scratch Docs` in a clone) is dropped by
  `nav_merge.py`, so strict mode does not fail on it.

## 5. Build outputs

- `make` in `docs/` → `docs/dist/` (the public site, with `LICENSE.TXT`, `NOTICE`, `THIRD-PARTY-NOTICES.md`); the
  root `make` zips it as `dist/amt_dtp_ise_docs-<v>.zip` and `ise/makefile` copies `../docs/dist/` into
  `exts/amt.dtp.ise/docs/`, served on port 8012 (`repository-and-build.md` §10 T1).
- `make check` in `docs/` → a strict build into a temporary directory; `make dev-check` → the same for the developer
  site; `make dev` / `dev.bat` → `mkdocs serve` on `127.0.0.1:4000`; nothing of the developer site is written to
  `dist/` or shipped.
- `make clean` removes `dist/` and `.dev/`; `clean.bat` the same.

## 6. Promotion

`scratch/` and `working/` are where things are worked out; settled results move, each to the folder of its kind:
decisions → `agents/Reference/decisions.md`; designs → `agents/Specs/`; as-built facts → `agents/Reference/`;
finished, reviewed research → `agents/Research/` (dated, immutable); user-facing knowledge → `public/`; code,
harnesses and prototypes that proved themselves → a subproject and its tests. Research drawing on private sources is
promoted only after a sanitizing pass the user confirms (ADR-0026). The `flush` and `garden` skills implement the
routine.

## 7. Acceptance checks

1. `make -C docs check` passes (public strict build; the root `make check` and CI run it).
2. `make -C docs dev-check` passes except for warnings inside `Scratch Docs/` (known on 2026-11-04: a prototype
   README outside the nav; a link to a probe folder); none under `Agent Docs/` or the public pages.
3. The developer site's root nav ends with *Agent Docs*, *Scratch Docs*, in that order, after the public chapters.
4. `git grep -n 'docs/src\|Agents/Scratch\|src/Agents'` shows only ADR history and deliberate "formerly" mentions.
5. `git check-ignore -v docs/scratch/<any file> working/probes/<any file>` reports both ignored;
   `git check-ignore -v working/README.md` reports nothing (tracked).
6. The privacy grep of AGENTS.md prints nothing; `python .github/scripts/check-content.py` passes.
7. `make -C ise` still finds `../docs/dist/index.html` (unchanged output path).
