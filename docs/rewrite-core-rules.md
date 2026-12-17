# Sedrix rewrite: core rules

The rewrite of the core Sedrix project extends [uv](https://docs.astral.sh/uv/) with a build
system similar to [Gradle](https://gradle.org/). These rules are set before design starts. How
each one is implemented still needs research.

The rewrite is Sedrix 0.3.0, a significant architectural refresh. 0.2.0 proved the concept; 0.3.0
is the start of writing Sedrix for real, as a legitimate tool.

This is an internal design document, not part of the published docs in `sedrix/`.

## Rules

1. **Extend uv.** Sedrix does not replace or disable any uv commands or functions.
2. **Build on `pyproject.toml`.** It is Sedrix's equivalent of Gradle's `settings.gradle.kts`, and
   declares everything Sedrix must know before running any project code, including which plugins
   to install. `build.sedrix.py` configures those plugins and the build.
3. **The build script is `build.sedrix.py`.** It is Sedrix's equivalent of Gradle's
   `build.gradle.kts`.
4. **Keep the core minimal.** The core package contains only what is necessary to facilitate
   the project lifecycle.
5. **Plugins are first class**, and come in three forms:
   1. **Built-in:** built into Sedrix and shipped with it. Blender extension support is one of
      these; it is not the core reason for the system.
   2. **Official:** distributed by Sedaia Designs through our own repository. In time most may be
      written by third-party developers, but they are approved and hosted by us.
   3. **External:** not explicitly approved or hosted by Sedaia Designs, but supported.
6. **Python first.** Sedrix is written in Python. Rust may be used for parts that justify it.
   Sedrix does not depend on uv offering an extension API.
7. **Build in packages.** The repository is structured as multiple packages, in the style of a
   Gradle multi-project build or a uv workspace.
8. **Built-in plugins use the same public API as external ones.** They get no access to core
   internals. If something can be a plugin, it is one.
9. **A Sedrix project is always a valid uv project.** `uv sync`, `uv run` and `uv build` work
   without Sedrix installed, and removing Sedrix never strands a project.
10. **Configuring is separate from executing.** Evaluating `build.sedrix.py` only declares tasks
    and settings. Work happens when a task runs.

## Scope

0.3.0 focuses on single-module builds. Once one build is stable enough, the infrastructure can
expand to support multi-project builds. This is about the projects Sedrix builds; rule 7 is about
how Sedrix's own repository is laid out.

## Open questions

- **What is the project lifecycle?** Rule 4 defines the core in terms of it, so its phases need
  naming. Starting point for research: Gradle's build lifecycle.
- **What does "supported" mean for external plugins?** They run arbitrary code on a user's machine,
  possibly near release tokens, so both trust and API compatibility need an answer.
