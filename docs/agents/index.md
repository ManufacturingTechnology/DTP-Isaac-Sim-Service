---
title: 'Agent Docs'
audience: both
---

# Agent Docs

The agent knowledge base for this repository: technical knowledge, designs, decisions, and
research that agents (and people) accumulate while working here. `AGENTS.md` at the repo root is the
**hub** (map, rules, environment) for every coding agent; `CLAUDE.md` imports it and adds the Claude Code specifics
(skills, hooks, memory). The depth lives here and is read on demand.

!!! warning "Not published to end users"

    This tree is `docs/agents/`, a **sibling** of the user docs `docs/public/` (ADR-0045). The public build (`make`
    in `docs/`, via `mkdocs.yml`) renders `public/` alone and cannot see it. Only the developer build (`make dev` /
    `dev.bat`, via `mkdocs.dev.yml`) shows it, staged as the nav's last-but-one root entry, *Agent Docs*, followed
    by *Scratch Docs* (the local `docs/scratch/`). `Reference/` is pruned even from the developer build: it is
    written for agents. Details: *Extension Development › Documentation* (user docs) and
    `Specs/documentation-structure.md`.

    **One-way links only.** Pages here may link to the user docs (`../<chapter>/<page>.md`, as if this folder sat
    inside `public/`, which is where the developer build stages it); **user docs must never link into `agents/` or
    `scratch/`** (the public build would have a broken link, and the target is outside its `docs_dir`). The build
    hook (`docs/hooks/nav_merge.py`) warns on violations; `mkdocs build --strict` makes that fatal.

!!! info "What does NOT go here"

    - **Project management:** no backlog, ledger, priorities, owners, or sprints. Work and bugs are tracked
      as GitHub issues (a bug: the observable symptom plus reproduction steps; the workflow is still being
      defined, ADR-0052).
    - **Personal reminders:** they apply to one person, so they live in that person's own Claude
      memory, not in the repo.
    - **An agent's own working plans** (step lists, session plans) stay local, in `~/.claude/plans/`
      or the session scratchpad. Shared technical plans are worked out in `docs/scratch/` and promoted into
      `Specs/` and `decisions.md` once settled (ADR-0017).
    - **Non-doc working files** (probes, prototypes, harnesses, downloads): the root `working/` folder, gitignored
      except its README.

## Layout

| Path | Genre | Cadence | Audience |
|---|---|---|---|
| `AGENTS.md` (repo root) | **Hub:** map, routing, rules, environment, for every coding agent ([agents.md](https://agents.md/) convention) | slow; auto-loaded every session | agent |
| `CLAUDE.md` (repo root) | Imports `AGENTS.md` (`@AGENTS.md`) and adds the Claude Code specifics: skills, hooks, memory | rarely | agent |
| `docs/agents/Reference/` | **As-built:** how it works *now*, plus the load-bearing *why*; includes `decisions.md` and `glossary.md` | tracks the code | agent |
| `docs/agents/Specs/` | **Leading technical design:** formats, protocols, internals the code will follow (ADR-0019) | per design change | both |
| `docs/agents/Research/` | **Finished research:** dated, cited reports promoted out of `docs/scratch/` when complete; immutable (corrections go in a new report) | per promotion | both |
| `docs/scratch/` | **The user's local working docs, gitignored on purpose** (ADR-0017, ADR-0045): exploration, drafts, plans, and research in progress, by topic; *Scratch Docs* in the developer build. Settled results are promoted into the folders above; no tracked index lists its files | churns | both |
| `working/` (repo root) | **Non-doc work in progress**, gitignored except its README: `probes/`, `prototypes/`, `harnesses/`, `scratchpad/`. Promoted into a subproject and its tests, or discarded | churns | agent |

Cross-cutting, single-authority files:
- `Reference/decisions.md`: the decisions log (ADRs). **Read it before reversing a deliberate design.**
- `Reference/glossary.md`: overloaded terms. The user-facing terminology is in the user docs
  ("Control Terminology").

!!! info "Personal vs project instructions"

    `~/.claude/CLAUDE.md` (or another agent's user-level file) is **personal** and applies to every project its
    owner opens. The repo's `AGENTS.md` is **project** scope, travels via git, and is about *how to work on this
    repo*. Test for the repo file: "would a new contributor need this to avoid breaking something?"

## Conventions

- **Three-tier index.**
  - Tier 1 is the one-line map in `AGENTS.md`.
  - Tier 2 is this page.
  - Tier 3 is a 2–4 sentence **abstract at the top of every `Reference/` and `Specs/` page and every plan
    file**, ending with "Verify against the code; may lag."
  - Tiers 1 and 2 are purpose-level and rarely change; only tier 3 tracks content.
- **Update the abstract on edit.** When you add, remove, or re-scope a file, update this page's index
  **and** the `AGENTS.md` map.
- **Front matter on every page:** `title`, `audience` (`agent` or `both`; default `agent` in
  `Reference/`, `both` elsewhere). Dated research reports (`docs/scratch/<topic>/YYYY-MM-DD_*.md`) also carry `date`, `sources` (or a "Sources"
  section), `method`, and `status`.
- **Folder names are navigation labels** (the `include_dir_to_nav` plugin uses them verbatim), so the folders
  inside this tree are capitalized: `Reference/`, `Specs/`, `Research/`; the trees themselves are lowercase
  (`public/`, `agents/`, `scratch/`; the developer build labels the last two *Agent Docs* and *Scratch Docs*), and so
  are the topic folders inside `scratch/`. New research starts in `docs/scratch/<topic>/` and is promoted to
  `Research/` when finished.
- **Repo-relative paths only (privacy).** No absolute paths, usernames, or machine-specific locations
  in any page, harness, or saved tool output; refer to other repositories by name and to per-user
  locations generically (`~/.claude/`, "the session scratchpad"). Redact before saving. This is the one
  permitted edit to an otherwise immutable research report; add a front-matter `note:` saying so. The
  docs build warns on absolute paths, and `flush`/`garden` grep for them (command in `AGENTS.md` Rules).
- **Cite code by concept anchor** (module, class, function, section), not by line number: files get
  edited, split, and re-folded.
- **Cite sources.** Mark claims verified in the source with V and unverified ones with ❓. A probe
  (code you ran) is a source; name what you ran and what it returned.
- **Docs lead the code (ADR-0019).** The user docs (the user's projected experience) and `Specs/` (the
  projected technical design) are written ahead of the code, using decided names as if they had landed;
  content ahead of the code carries a `!!! info "Planned"` marker. When code lands, correct the docs to
  what was built unless they have moved further ahead. `Reference/` stays as-built.
- **Living documentation.** After any non-trivial code change, update the matching `Reference/` page
  (and `decisions.md` if a decision changed) **in the same turn**, so the knowledge survives the
  session.
- **Instructions, not transcripts** (`AGENTS.md` Rules, ADR-0052). Every page records what to do and why, in the
  writer's own words, never the conversation that produced it. Worked example: feedback complains that the agent
  keeps reversing itself. The agent asks what is happening (settled decisions reversed? two implementations
  alternating? fixes that break other features?), and the answer is the third. The recorded instruction: *"After
  each fix, run the suite and the checks for neighboring features before reporting the work done; when a fix
  touches shared code, list the other features it affects."* The complaint itself is recorded nowhere.
- **Decisions.** If a change conflicts with an entry in `decisions.md`, surface the conflict and the
  entry's "Revisit if" condition rather than silently overriding or complying.
- **Diátaxis applies to the user docs, not this tree.** This tree is organized by its relationship to
  the code (tracks it, leads it, explores). Skills (`.claude/skills/*/SKILL.md`) are how-to procedures.

## Tooling

- **Skills** (`.claude/skills/`):
  - `flush`: before ending a session or compacting, write the session's durable knowledge here.
  - `garden`: periodic tidy with per-folder edit rights.
  - `diagnose`: this repo's debugging procedure.
  - `run`: running the app (Isaac Sim with the extension): the Tier 3 test `make isaac-test` / `ise\isaac-test.bat`,
    its guards, and what to run instead when Isaac Sim wasn't asked for.
- **Hooks** (`.claude/settings.json`), **warnings only**:
  - on Stop, warns when code is newer than every knowledge-base doc;
  - before compacting, warns if nothing was written to the knowledge base this session.

## Index

**`Reference/`** (as-built):

- `decisions.md`: the decisions log (ADRs) and the open questions.
- `glossary.md`: overloaded terms (component, segment, state, process, command…).
- `control-apis.md`: the control stack as built (`AutomationComponent`, `CoreApi` / `SegmentEngine` + `SegmentApi`,
  frames, generated clients, configuration) and its verification status.
- `robots.md`: the RobotAPI, the kinematics service (ADR-0010, port 8014), the KinematicsSolver, the
  MotionPlanner, execution semantics, end-effector combinations, cuMotion, tool changers, robot conventions and
  findings.
- `model-editor.md`: the pydantic form editor as built (matching, validation routing, list editing, the
  example window, offline tests).
- `spacemouse.md`: the native SpaceMouse support (the lib's dependency-free HID reader and `SpaceMouse` class,
  the Windows and Linux backends, the extension's camera backend and axis mapping, tested devices).
- `threading-model.md`: **the threading rule**: APIs run on their own thread and schedule only Isaac-touching
  calls on Isaac's main loop (the kinematics service is the exception).
- `dev-environment.md`: portable setup and commands (Isaac Sim Python, offline USD/cuMotion, tests,
  harnesses, docs builds).

**`Specs/`** (leading technical design): see `Specs/index.md`.

**`Research/`**: finished, promoted research; see `Research/index.md` (none promoted yet).

**`docs/scratch/`** and **`working/`**: local and gitignored, so not indexed here (see the Layout table).
