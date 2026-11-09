# hooks/dev_stage.py
"""Assemble the developer build's docs tree (``mkdocs.dev.yml`` only).

MkDocs renders one ``docs_dir``. The public site is built straight from ``docs/public/`` (``mkdocs.yml``). The
developer site also shows the agent knowledge base (``docs/agents/``) and the local, gitignored working docs
(``docs/scratch/``), which are *siblings* of ``public/``, so ``mkdocs.dev.yml`` points ``docs_dir`` at a staging
tree, ``docs/.dev/docs/`` (gitignored), that this hook assembles before every build:

    .dev/docs/                <- public/     the user docs at the root, so every relative link works as in the
                                             public build
    .dev/docs/Agent Docs/     <- agents/     the knowledge base; the folder name is the nav label
    .dev/docs/Scratch Docs/   <- scratch/    the working docs; absent in a clone, then the folder stays empty

Copies, not links: Windows file symlinks need privileges, and MkDocs' file watcher must see edits. The sync is
incremental (size and mtime), removes what no source has any more, and skips ``__pycache__``.

``on_pre_build`` syncs the tree (every ``mkdocs serve`` rebuild runs it again). ``on_serve`` swaps the watcher:
MkDocs watches ``docs_dir`` by default, which here is the staging tree the sync itself writes, so the hook unwatches
it and watches the three sources instead (one rebuild per edit, not two). Nothing else is needed: no ``--watch``
flags, no plugin.

One thing the hook cannot do: MkDocs checks that ``docs_dir`` exists while it loads the config, before any hook is
imported (``config_options.Dir(exists=True)``), so the staging folder must exist before ``mkdocs`` starts.
``make dev`` / ``make dev-check`` and ``dev.bat`` create it (``mkdir -p .dev/docs``); by hand, do the same.

Hooks are plain Python files listed under ``hooks:`` (https://www.mkdocs.org/user-guide/configuration/#hooks);
``on_serve`` may add and remove watched paths (https://www.mkdocs.org/dev-guide/plugins/#on_serve).
"""

import logging
import os
import shutil
from pathlib import Path

log = logging.getLogger("mkdocs.hooks.dev_stage")

DOCS = Path(__file__).resolve().parent.parent
STAGE = DOCS / ".dev" / "docs"
# (destination inside the stage, source folder under docs/); "" is the stage root
SOURCES = (("", "public"), ("Agent Docs", "agents"), ("Scratch Docs", "scratch"))
SKIP_DIRS = {"__pycache__"}


def _same(src: Path, dst: Path) -> bool:
    try:
        a, b = src.stat(), dst.stat()
    except FileNotFoundError:
        return False
    return a.st_size == b.st_size and int(a.st_mtime) == int(b.st_mtime)


def stage() -> tuple[int, int]:
    """Mirror the sources into the stage. Returns (files copied, files removed)."""
    STAGE.mkdir(parents=True, exist_ok=True)
    wanted: set[Path] = set()
    copied = 0
    for dest, name in SOURCES:
        root = DOCS / name
        if not root.is_dir():
            continue  # scratch/ is local and may be absent
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            rel = Path(dirpath).relative_to(root)
            for filename in filenames:
                src = Path(dirpath) / filename
                dst = STAGE / dest / rel / filename
                wanted.add(dst)
                if not _same(src, dst):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)  # keeps the mtime, so the next sync sees it as unchanged
                    copied += 1
    removed = 0
    for dirpath, dirnames, filenames in os.walk(STAGE, topdown=False):
        for filename in filenames:
            path = Path(dirpath) / filename
            if path not in wanted:
                path.unlink()
                removed += 1
        for dirname in dirnames:
            path = Path(dirpath) / dirname
            if not any(path.iterdir()):
                path.rmdir()
    # The two folders exist even when empty (a clone has no scratch/), so the nav entries always resolve.
    for dest, _ in SOURCES:
        if dest:
            (STAGE / dest).mkdir(parents=True, exist_ok=True)
    return copied, removed


def on_pre_build(config, **kwargs):
    copied, removed = stage()
    log.info(f"dev_stage: {STAGE.relative_to(DOCS)} synced from "
             f"{', '.join(name for _, name in SOURCES)} ({copied} copied, {removed} removed)")


def on_serve(server, config, builder, **kwargs):
    server.unwatch(config.docs_dir)
    for _, name in SOURCES:
        source = DOCS / name
        if source.is_dir():
            server.watch(str(source))
    return server


if __name__ == "__main__":
    copied, removed = stage()
    print(f"{STAGE}: {copied} copied, {removed} removed")
