---
title: 'Overview'
---

# Extension Development

This chapter is for people who work on the **Isaac Sim Service (ISS)** itself: the Isaac Sim extension, the Python
library that is its interface, the coprocessor, the documentation and the container deployment. Building testbeds or
reusable assets *for* the service is covered by [Testbed Development](../Testbed%20Development/01-Overview.md) and
[Asset Development](../Asset%20Development/index.md); using the service from a program is covered by
[Getting Started](../Getting%20Started/010-Overview.md).

| Page | What it covers |
|---|---|
| [Threading Model](02-Threading-Model.md) | The one rule every line of extension code follows: Isaac Sim's main thread runs the simulation, so each API runs on its own thread and hands only the calls that must touch Isaac Sim to Isaac Sim's event loop. Read this before writing any code that runs inside the extension. |
| [Repository Structure](03-Repository-Structure.md) | The subprojects, what each produces, how they depend on each other, the package and distribution names, where the version and the supported Isaac Sim version live, and how to set up a checkout for development. |
| [Build and Release](04-Build-and-Release.md) | What `make` builds and checks, the artifacts, how the coprocessor is packaged, the test tiers, CI, and how a release is made. |
| [Contributing](05-Contributing.md) | The branch model, version conventions, how to trigger a release, how to add a feature or fix a bug, the branch rulesets, and the contribution license. |
| [Upgrading Isaac Sim](06-Upgrading-Isaac-Sim.md) | The checklist for moving the service to a new Isaac Sim version. |
| [Documentation](07-Documentation.md) | How this documentation is organized: the public user docs, the agent knowledge base and the local working docs, the two site builds and how to serve each, where work in progress lives and how it is promoted, and the strict check. |
| [Code Quality](08-Code-Quality.md) | The code-quality tools (lint and format, types, dead code, security, docstrings, complexity, vulnerabilities, dependencies, import contracts, coverage): what each is for, where it is configured, `make quality`, the license policy's verdicts, today's baseline, and how a tool is enabled (its findings are fixed first). |

The source is on [GitHub](https://github.com/ManufacturingTechnology/DTP-Isaac-Sim-Service); the repository's
`AGENTS.md` is the entry point for coding agents and carries the rules that apply to every change.
