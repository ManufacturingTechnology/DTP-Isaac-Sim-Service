---
title: 'Code Quality'
---

# Code Quality

The repository carries a set of code-quality tools, configured for its three code trees (the lib `iss/`, the
coprocessor `iscp/` and the extension `ise/exts/amt.dtp.ise/amt`) and runnable with one command, but **none of them
is enforced yet**: the code does not meet their requirements today, and the refactor that would make it is not
scheduled. The tools are there so that each one can be switched on when its findings have been fixed, one tool at
a time, without any further setup.

!!! note "Status"
    Built (2026-11-04): every tool below is installed by the `dev` extras, configured in one place each, and run
    by `make quality` (report only) and `make quality-<tool>` (fails on findings). `make check` and CI enforce
    none of them: `QUALITY_ENFORCE` is empty.

## The tools

| Tool | What it does | Why it is needed here | Run it | Enforced |
|---|---|---|---|---|
| [ruff](https://docs.astral.sh/ruff/) | Lints (pycodestyle, pyflakes, isort, pyupgrade, bugbear, pep8-naming, two annotation rules, no `print` in library code, double quotes) and checks formatting | Three trees written by several people and agents, in two visibly different styles; one rule set and one formatter are what keeps them readable together. Line length 120, the editor rulers. | `make quality-ruff` | no |
| [mypy](https://mypy.readthedocs.io/) | Static type checking of the lib and the coprocessor | The lib is the typed Python interface client programs code against, and the generated clients are built from its models; type errors there reach users. Non-strict baseline now; the strict flags are written out, commented, in each `pyproject.toml`. The extension is not configured: its imports are Isaac Sim's, whose stubs are in no virtual environment. | `make quality-mypy` | no |
| [vulture](https://github.com/jendrikseipp/vulture) | Finds dead code (unused functions, classes, variables, imports) | The build refactor moved modules and retired components (the external SpaceMouse backend, the copied lib sources); leftovers accumulate silently. Route handlers, Kit callbacks and pytest fixtures are excluded by decorator. | `make quality-vulture` | no |
| [bandit](https://bandit.readthedocs.io/) | Security lint (subprocess use, binding every interface, `assert` as a guard, unsafe deserialization, …) | The service exposes four HTTP APIs on ports 8011-8014, launches the coprocessor as a subprocess and loads user packages; those are exactly bandit's subjects. Tests are excluded, so `assert` there never counts. | `make quality-bandit` | no |
| [interrogate](https://interrogate.readthedocs.io/) | Docstring coverage | The docstring policy is an open style decision (the hand-written files document about one public function in ten, the agent-written about one in three); the tool measures it so the decision is made on numbers. The threshold (80 %) is a placeholder. | `make quality-interrogate` | no |
| [radon](https://radon.readthedocs.io/) + [xenon](https://github.com/rubik/xenon) | Cyclomatic complexity and maintainability index; xenon turns radon's metrics into pass/fail thresholds | The transducer, entity and router code has long methods; complexity is where bugs hide and where a refactor should start. Thresholds: no block worse than B, no module worse than B, average A. | `make quality-radon` | no |
| [pip-audit](https://github.com/pypa/pip-audit) | Known vulnerabilities (the PyPI advisory database and OSV) in installed packages | The platform zips **redistribute** 29 third-party distributions ([Build and Release](04-Build-and-Release.md)); what we ship must not carry a known vulnerability. Audited: the lib's and the coprocessor's development environments (the venv's own `pip` counts), the extension's prebundled packages and the docs tooling. Needs network access. | `make quality-audit` | no |
| [deptry](https://deptry.com/) | Declared vs. used dependencies (missing, unused, transitive, misplaced) | The coprocessor bundle is built from the declared dependencies alone: an import of an undeclared, transitively installed package (deptry found `numpy` in the coprocessor) works by accident until a resolver changes. The coprocessor's dependencies are dynamic (`setup.py`), so the driver writes them from the editable install's metadata into a generated config. | `make quality-deptry` | no |
| [import-linter](https://import-linter.readthedocs.io/) | Architecture contracts between packages (`.importlinter`) | The lib must stay pure Python (nothing from Isaac Sim, the extension or the coprocessor) and the coprocessor may import from the lib only `geometry`, `models`, `client` and `logging`. Both invariants are checked by hand-written tests today; the contracts state them declaratively, in a form that grows (layers, independence) as packages are added. | `make quality-imports` | no |
| [coverage](https://coverage.readthedocs.io/) + [pytest-cov](https://pytest-cov.readthedocs.io/) | Test coverage of the lib and the coprocessor, with branch coverage | Tiers 1 and 2 are the only gate on every PR; knowing what they do not cover is how the next tests are chosen. The threshold (80 %) is a placeholder. | `make quality-coverage` | no |
| [pytest-timeout](https://github.com/pytest-dev/pytest-timeout) | Fails a test that hangs (300 s per test, `[tool.pytest.ini_options] timeout`) | The API tests start servers and the watchdog test waits on a process; a hang would block CI silently. The only entry here that is active in `make test` (it is a guard, not a finding). | part of `make test` | active |

`make quality` runs every tool over the three trees and **never fails**: it prints each tool's output and ends with
one table of finding counts per tool and tree. `make quality-<tool>` runs one tool and **fails on findings**, which
is what enforcing means. On Windows, `quality.bat` (no argument: the report; tool names: those tools, failing on
findings) runs the same driver, `.github/scripts/quality.py`, from the `venv-windows` environments.

### Where each tool is configured

One place per tool, shared by the three trees:

| File | Tools |
|---|---|
| `ruff.toml` (root) | ruff: `line-length = 120`, `target-version = "py311"` (the lib's and the coprocessor's `requires-python`), the rule set, and an `ignore` list that records, with a reason each, the rules the coding-style draft says must stay off (`TRY002`, `TRY003`, `BLE001`, `D1xx`, `ERA001`, `UP006` with `UP035`, `UP007` with `UP045`, `A002`), so the open style decisions are visible in the config. Neither subproject's `pyproject.toml` has a `[tool.ruff]` section (one there would take precedence for its tree). |
| `pyproject.toml` (root; **not a package**, configuration only) | vulture, bandit, interrogate: the tools that read `[tool.*]` tables from the working directory and run over all three trees at once. |
| `.importlinter` (root) | import-linter: the two contracts, with the lib, the coprocessor and the extension as root packages. |
| `iss/pyproject.toml`, `iscp/pyproject.toml` | mypy (`[tool.mypy]`, non-strict baseline, the strict block commented), pytest (`timeout`), coverage (`[tool.coverage.run]`, `[tool.coverage.report]`), deptry (`[tool.deptry]`). The `dev` extras list the tools. |
| `.github/scripts/quality.py` | The driver: which tree each tool runs over, from which environment, how its findings are counted; the radon and xenon thresholds (xenon has no config file). |

## Licenses

Every tool was checked with `.github/scripts/check-licenses.py`, the same policy `make check` applies to everything
we depend on ([Build and Release](04-Build-and-Release.md)): the full dependency closure of each is permissive
(MIT, BSD, Apache-2.0, PSF; `certifi` and `pathspec` are the reviewed MPL-2.0 entries that were already in the dev
closure). Three candidates were **rejected** by that policy and are not used:

| Rejected | License (from its package metadata, `check-licenses.py`, 2026-11-04) | What it would have done |
|---|---|---|
| [codespell](https://github.com/codespell-project/codespell) | GPL-2.0-only | spelling in code and docs |
| [pylint](https://github.com/pylint-dev/pylint) | GPL-2.0-or-later (and `astroid`, LGPL-2.1-or-later) | a second linter; ruff covers the rules in use |
| [hypothesis](https://github.com/HypothesisWorks/hypothesis) | MPL-2.0 | property-based testing |

Development tools are never shipped, so the policy is stricter than the law requires; it is applied uniformly on
purpose ([Contributing](05-Contributing.md#licensing-of-contributions)).

## Enabling a tool

Nothing changes in `make check` or CI until a tool is named in `QUALITY_ENFORCE`, a space-separated list in the root
`makefile` (empty by default):

```sh
make check QUALITY_ENFORCE="imports ruff"   # enforce two tools for this run
make quality-imports                        # the same, one tool, by hand
```

`check` depends on the named tools' failing targets, so a finding fails the build exactly as a license or content
violation does; CI runs `make check`, so editing the default in the `makefile` is what makes it permanent. The
rule: **enabling a tool means fixing its findings first.** A tool is added to `QUALITY_ENFORCE` in the same change
that brings its count to zero (or, for the threshold tools, interrogate and coverage, that sets the threshold the
code meets and the project wants), never before; the build must stay green at every commit. The intended order is
the cheap, mechanical tools first (`imports`, which already passes; `ruff` with `ruff check --fix` and `ruff format`
doing most of the work; `deptry`; `bandit`), then the ones that need design work (`mypy`, `vulture`, `radon`), and
the threshold tools once their thresholds are decided.

## Baseline

The finding counts on 2026-11-04, when the tools were set up (`make quality` on the Linux build under WSL; the
numbers are what each tool would have to reach zero, or the threshold, before it is enabled):

| Tool | lib (`iss`) | coprocessor (`iscp`) | extension (`ise`) |
|---|---|---|---|
| ruff | 764 lint findings (161 auto-fixable); 76 of 92 files to reformat | 156 (43); 11 of 14 files | 1422 (690); 42 of 46 files |
| mypy (non-strict) | 313 errors in 26 of 61 files | 65 errors in 3 of 5 files | not configured |
| vulture | 194 | 9 | 223 |
| bandit | 52 | 0 | 31 |
| interrogate | 268 of 704 without a docstring (61.9 % covered) | 34 of 34 (0.0 %) | 479 of 629 (23.8 %) |
| radon | 64 blocks rank C or worse, 3 modules MI rank C; average A (3.35) | 1 block, 0 modules; average A (3.29) | 75 blocks, 3 modules; average A (3.55) |
| pip-audit | 16 known vulnerabilities in the dev environment (the venv's own `pip` 25.1.1 among them) | 12 | 0 in the prebundled packages; 7 in the docs tooling (`mkdocs-material`, `pymdown-extensions`, `mkdocs-include-markdown-plugin`) |
| deptry | 6 (`starlette` transitive; `python-multipart` undeclared) | 10 (`numpy` transitive; seven declared packages not imported directly) | not applicable (no package metadata) |
| import-linter | 2 contracts kept, 0 broken | | not a source in a contract (a root package only) |
| coverage (branch) | 77.37 % (threshold 80 %) | 27.14 % | not applicable (needs Isaac Sim) |

The ruff counts come from the rule set as configured (the `E`, `F`, `W`, `I`, `UP`, `B`, `N`, `ANN001`, `ANN201`,
`T201` and `Q` families); with the style decisions below taken, both the set and the counts change.

## The coding-style decision

A coding-style specification is being worked out with the user from the code as written (two style populations, a
dozen rules, each to be kept, changed or dropped); it is a local draft and not yet a decision. The ruff rule set
above is the conservative subset that does not pre-empt it: the rules the draft says must stay off are in
`ruff.toml`'s `ignore` list with their reason, and the rules it marks as open (import order, star imports) are on
so that the baseline shows their weight. When the specification is confirmed, `ruff.toml` changes with it (and a
custom check for the rules no linter has, such as member order, would join `make check`); until then, the numbers
in the baseline measure the distance to a rule set that is itself provisional.
