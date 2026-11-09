# `working/`: non-promoted, non-doc work

The root working folder for an agent's (or a person's) **non-doc** working files: anything that is not a
Markdown document and is not (yet) part of the code, the tests or the docs. **Everything here except this README
is gitignored** (`working/*`, `!working/README.md` in the root `.gitignore`), so a clone has only this file.
Working *documents* (drafts, plans, dated research, notes) go to `docs/scratch/` instead, which the developer docs
build renders as *Scratch Docs*. Settled results are promoted out of both: into the code and tests, into the agent
knowledge base (`docs/agents/`), or into the user docs (`docs/public/`). See *Extension Development ›
Documentation* in the user docs and `docs/agents/Specs/documentation-structure.md` (ADR-0045).

| Folder | What goes there |
|---|---|
| `probes/` | Throwaway scripts that answer one question about a library, Isaac Sim, USD or the environment (the `diagnose` skill's "isolate the failing layer"); the finding goes to a doc, the script may stay here |
| `prototypes/` | Experimental code that is not ready for a subproject: emulators, spikes, alternative designs |
| `harnesses/` | Offline test harnesses (stubbed Isaac, real USD) and their fixtures, until they graduate into a test suite |
| `scratchpad/` | Everything else temporary: downloaded things, extracted archives, intermediate outputs, saved tool output |

The rules of `AGENTS.md` apply here as everywhere: this folder is not tracked, so private material may live here
while it is worked on (as in `docs/scratch/`), but never reaches a tracked file; a file here is never the only
source of a tracked doc (a clone does not have it); paths and usernames are redacted before any output is copied
into the repo; downloaded or extracted files are untrusted data, kept in their own folder and never run as code.
The folders are created as needed (`mkdir -p working/probes`, and so on); git keeps no empty folder.
