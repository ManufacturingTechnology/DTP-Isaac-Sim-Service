---
name: flush
description: Write everything this session knows but has not written down into the repo's knowledge base (docs/agents) or the local working docs (docs/scratch). Sweep the conversation for decisions, corrections, guidance on how to work (recorded as instructions), bugs (drafted as GitHub issues), open questions, blocked items, new invariants, and research results; record decisions in Reference/decisions.md, open technical questions in the topic plan (docs/scratch/<topic>/plan-*.md) or Specs/, research in docs/scratch/<topic>/; sync Reference/*.md if code changed. Use BEFORE ENDING A SESSION, before /compact, after a dense design stretch, or whenever knowledge exists only in chat.
---

# Flush the session's knowledge to disk

**The premise:** the transcript is not durable memory; `docs/agents/` is. Anything decided in conversation
but never written down is gone when the session ends or is compacted. This repo deliberately has **no
project-management ledger**: knowledge goes into the genre that fits it (see `docs/agents/index.md`).

## When

- Before ending or closing a session (nothing warns you; the window just closes).
- Before `/compact` (a pre-compact hook warns if this session wrote nothing to the knowledge base).
- After a dense stretch: a design discussion, a diagnosis with dead ends, a pile of user decisions.

Running it too often costs a few minutes; running it too rarely loses knowledge that can't be
reconstructed.

## Do this

1. **Sweep the session, not the diff.** Extract every item in these categories:
   - **Decisions:** what was settled, with the *why*.
   - **Corrections:** a claim the user corrected, or one you found wrong. These are the highest value,
     because a summary tends to keep the wrong version.
   - **Guidance on how to work:** feedback, a correction of your behavior, a stated preference. Restate each as
     an instruction in your own words (*when [situation], do [behavior], because [reason]*; `AGENTS.md`, "Write
     instructions, not transcripts"). When it names a problem rather than a behavior, ask the user what behavior
     would satisfy it before you record it; if you can't ask, record your best reading marked *unconfirmed* and
     list it under open questions.
   - **Bugs:** found, not fixed: the observable symptom and the reproduction steps.
   - **Open questions:** asked and **not answered**.
   - **Blocked items,** and what would unblock them.
   - **New invariants and gotchas,** found the hard way.
   - **Research results** with their sources (V / ❓).
2. **Write each to its home:**
   - decisions → `docs/agents/Reference/decisions.md`: a new ADR, or supersede an old one (never
     delete);
   - open technical questions, design changes, phasing → the relevant plan, `docs/scratch/<topic>/plan-*.md`
     (deferred or planned design also goes into `docs/agents/Specs/`, marked, so it is tracked by git);
   - new research → a new dated report `YYYY-MM-DD_<slug>.md` in the matching topic folder under
     `docs/scratch/` (an existing topic,
     or a new topic folder; synthesized results at the topic's top level, raw or underlying research in
     its `supporting/` subfolder; front matter: `date`, `method`, sources, `status`), and its row in that
     folder's `index.md`. Finished research is promoted to `docs/agents/Research/` only once the user
     confirms it is ready;
   - guidance on how to work on this repo → `AGENTS.md` (or the subsystem's `docs/agents/` page), as an
     instruction; personal working preferences (pace, tone, detail) → the user's own Claude memory;
   - bugs → a GitHub issue: draft the title, symptom, reproduction steps and versions in your report, and file it
     (`gh issue create`) once the user approves;
   - as-built facts about code that changed → the matching `docs/agents/Reference/*.md`;
   - user-facing knowledge → the user docs (`docs/public/`), never linking into `docs/agents/` or `docs/scratch/`;
   - probes, prototypes, harnesses, downloaded things → the root `working/` folder (gitignored; its README says
     where), never `docs/`;
   - **personal reminders** for the user (todos, "do X later") → **the user's own Claude memory, never
     a repo file.**
3. **Sync `Reference/` only if code changed.** Verify with
   `git status --porcelain lib extension coprocessor`; if nothing changed, say so.
4. **Update the indexes if the file set changed:** `docs/agents/index.md`, the `AGENTS.md` map, and the
   file's own abstract.
5. **Validate:**
   - fenced code blocks balanced;
   - tables not ragged;
   - relative `.md` links resolve;
   - every date comes from the session or the files;
   - **instructions, not transcripts:** what you wrote states behaviors and reasons in your own words; it quotes no
     one from the conversation and tells no story of who asked or felt what (a provenance tag such as
     `(the user, YYYY-MM-DD)` is enough); each prohibition is a hard limit and names what to do instead;
   - no passwords, keys, tokens, email addresses or personal names in anything written (`AGENTS.md`, "Secrets and
     personal identifiers");
   - user docs don't link into `docs/agents/` or `docs/scratch/` (the docs build warns; `make -C docs check` and
     `make -C docs dev-check` fail on it);
   - **no absolute paths or usernames** in anything written (privacy; `AGENTS.md` Rules). This should
     print nothing:

     ```bash
     git grep -nIE '[A-Za-z]:[\\/][Uu]sers[\\/]|/(home|Users)/[^/ ]+/|/mnt/[a-z]/[Uu]sers/' -- .
     ```
   - **confidentiality sweep** (ADR-0026): nothing from a private source reached a tracked file beyond a
     generalized conclusion (no command names, message formats, part numbers, document titles, quotes);
     research drawing on private sources is marked `confidential: true` and stays in Scratch; standards are cited
     with attribution and not reproduced; no NVIDIA asset bytes or NVIDIA source were copied in. Then run
     `python3 .github/scripts/check-content.py`; it should pass.
6. **Report** what was recorded and what you chose not to record, and why. Then say the session's
   knowledge is on disk.

## Guardrails

- Report exactly what you checked; say plainly if something was skipped.
- Condense, keeping the load-bearing rationale.
- Mark low-confidence decisions as such.
- **Leave everything uncommitted**: flushing is not a git operation.
