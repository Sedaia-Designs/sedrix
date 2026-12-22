# Sedrix Architecture Plan

Sedrix is a Gradle-style build tool for Python-centric projects. It uses UV for package and project management, Python as the build-script language, and a plugin system that treats pure-Python plugins as first-class.

## Goals

- **Extreme extensibility** via Python and Rust plugins, with pure-Python plugins first-class.
- **UV integration**, delivered through plugins.
- **Declarative, Gradle-like build DSL** written in Python syntax, in `build.sedrix.pyb`. `settings.sedrix.toml` plays the role of Gradle's `settings.gradle.kts`; UV's `pyproject.toml` can act as the settings file through `[tool.sedrix]`.
- **Custom build logic** as a supported, ordinary use case.

## Overview

Rust owns the engine: project model, task graph, scheduling, caching, and the daemon. Python owns the DSL and the plugin API. A Python worker subprocess runs inside the project's UV-managed environment and talks to the Rust core over a typed protocol (JSON-RPC over stdio).

```
sedrix CLI (Rust)
 ├─ 1. Init       settings files -> project tree (uv workspace members or `include` = subprojects)
 ├─ 2. Bootstrap  AST-scan `plugins` in build.sedrix.pyb -> uv resolves a cached buildscript venv
 ├─ 3. Configure  Python worker runs each build.sedrix.pyb and registers tasks lazily
 └─ 4. Execute    Rust schedules the task DAG: up-to-date checks, parallelism, build cache
```

### Why a subprocess worker (not an embedded interpreter)

- Runs in the project's own UV-managed venv, so the Python version and plugin dependencies match the project.
- Avoids libpython linking and ABI problems in the Rust binary.
- Plugin dependencies never conflict with the host process.
- Fits a long-lived daemon naturally.
- Cost: protocol overhead per call. Mitigated by batching registration and graph data.

The `sedrix-py` crate (PyO3/maturin) remains the native half of the `sedrix` Python package, sharing core types and hashing with the engine.

## Lifecycle

1. **Init.** Parse the root settings: `settings.sedrix.toml`, `pyproject.toml`, or both. Subprojects come from `[tool.uv.workspace].members` in a UV workspace, or from `include` in any other project. An `include` entry is a path or glob, or `{ name = "...", path = "..." }` to name a subproject explicitly.
2. **Bootstrap.** Statically read the `plugins` declaration from each `build.sedrix.pyb` (via the AST, without executing user code). Resolve those plugins with `uv` into a cached buildscript venv keyed by a hash of the plugin set. This mirrors Gradle's `plugins {}` block and buildscript classpath.
3. **Configure.** The worker executes each `build.sedrix.pyb` in the buildscript environment. Plugins are applied, extensions configured, tasks registered lazily. Properties and providers are lazy, so declaration order does not matter.
4. **Execute.** Rust builds the task DAG for the requested tasks, checks up-to-dateness from input/output hashes, and runs tasks in parallel. Task actions run in the worker; native tasks run in-process.

## The Build DSL (`build.sedrix.pyb`)

Python syntax, declarative style. Python has no braces, so blocks become context managers and decorators.

```python
plugins = ["sedrix.python", "sedrix.blender"]   # static list, read before execution

version = project.version

with dependencies():
    implementation("requests>=2")

@task(depends_on=["build"], inputs=["dist/**"])
def package(ctx):
    ...
```

Design rules:

- `plugins` must be statically extractable (literal list/dict of strings).
- Everything else is ordinary Python, evaluated lazily where it describes configuration.
- Ship `.pyi` stubs for the DSL so editors and type checkers provide autocomplete and checking.
- Typed properties (`Property[T]`, `Provider[T]`) for task inputs/outputs and extension values.

## Settings Mapping

`settings.sedrix.toml` overrides `[tool.sedrix]` in `pyproject.toml` key by key. Only the build root may set either one.

Loading a project directory warns about each key set in both files, even if the values match. It also warns if `name` or `version` is in neither file, unless `python.dynamic` lists `version`; every other setting is optional or has a default.

Settings that apply to any language sit at the root: `name`, `description`, `version`, `readme` and `license`. Python-only settings sit in `[python]`: `requires-python`, `classifiers`, `scripts` and `dynamic`. Keeping them apart leaves room to move Python support into a plugin and support other languages. Both groups use the names and meanings from `[project]`, which supplies any that `[tool.sedrix]` and `[tool.sedrix.python]` leave out. Dependencies are declared in `build.sedrix.pyb`, not in the settings.

| Gradle                 | `settings.sedrix.toml` | `pyproject.toml`                                            |
| ---------------------- | ---------------------- | ----------------------------------------------------------- |
| `rootProject.name`     | `name`                 | `[project].name`                                            |
| `include(":sub")`      | `include`              | `[tool.uv.workspace].members`, else `[tool.sedrix].include` |
| `pluginManagement`     | `[plugins]`            | `[tool.sedrix.plugins]`                                     |
| Python metadata        | `[python]`             | `[project]`, `[tool.sedrix.python]`                         |
| build cache / daemon   | `[cache]`, `[daemon]`  | `[tool.sedrix.cache]`, `[tool.sedrix.daemon]`               |
| Gradle wrapper version | not set here           | the `sedrix` dependency, resolved by `uv`                   |

## Plugin System

### Python plugins (first-class)

- A plugin is a Python package registered under the `sedrix.plugins` entry-point group.
- It implements `apply(project)`: register tasks, extensions, conventions, and dependency configurations.
- Distributed and versioned like any Python dependency; resolved by `uv`.

### Rust plugins

- Shipped as maturin wheels (PyO3) exposing the same `sedrix.plugins` entry point, so users and UV see one kind of plugin.
- Avoids a Rust dylib ABI contract.
- Heavy-lifting tasks can run natively while still being declared through the common plugin API.

### Built-in plugins

Compiled into or bundled with core, under `plugins/`:

- `sedrix.uv`: `sync`, `lock`, `build`, `publish`, `run` as tasks.
- `sedrix.python`: lint, test, package conventions.
- `sedrix.blender`: Blender extensions, themes, add-ons.

## UV Integration

- Shell out to the `uv` CLI (no stable library API).
- Plugin resolution and the buildscript venv go through `uv`.
- The `sedrix.uv` plugin exposes UV operations as cacheable tasks with declared inputs/outputs (`pyproject.toml`, `uv.lock`, venv state).
- Workspaces: UV workspace members map directly onto Sedrix subprojects. They take priority over `include`, which is ignored with a warning in a UV workspace, so a build has a single tree.

## Custom Build Logic

Ordered from simplest to most structured:

1. Inline `@task` functions in `build.sedrix.pyb`.
2. Typed custom task classes declaring inputs, outputs, and an action.
3. A `build-logic/` Python package, put on the path automatically (Gradle's `buildSrc` analogue).
4. Included builds for sharing logic across repositories.
5. Extensions, conventions, and task-graph hooks for plugin authors.

## Task Engine

- DAG built from `depends_on`, `must_run_after`, `finalized_by`, and input/output wiring.
- Up-to-date checks from content hashes of declared inputs and outputs.
- Parallel scheduler with per-project and global limits.
- Local build cache, keyed by task identity plus input hashes; remote cache later.
- Long-lived daemon that keeps the worker and parsed model warm.
- Wrapper (`sedrixw`) pinning the Sedrix version per project.

## Workspace Layout

```
crates/
  sedrix/            `sedrix` binary (clap)
  sedrix-core/       engine: project model, task graph, scheduler, cache, uv driver, protocol
  sedrix-py/         PyO3 native module; ships inside the `sedrix` Python package
plugins/
  uv/  python/  blender/    built-in plugins
docs/
  ARCHITECTURE.md
```

The public Python API (`Project`, `Task`, `Property`, DSL helpers) lives in the `sedrix` Python package under `crates/sedrix-py/python/sedrix`.

## Phases

1. **Project model.** Parse `settings.sedrix.toml` and `pyproject.toml`, discover the project tree.
2. **Worker protocol.** Rust-to-Python JSON-RPC over stdio, the Python `sedrix` API package, and `.pyb` evaluation that registers tasks.
3. **Task engine.** DAG, parallel scheduler, input/output hashing, up-to-date checks, and a working `sedrix <task>` command.
4. **Plugin system.** Entry-point discovery, buildscript venv via `uv`, extensions, and the `sedrix.uv` plugin.
5. **Rust plugin path and Blender plugin.** Maturin wheel template, then the built-in Blender plugin.
6. **Polish.** Daemon, build cache, wrapper, `.pyi` stubs, documentation.

## Open Questions

- Exact protocol schema and versioning between core and worker.
- Granularity of caching for Python task actions (arbitrary code vs. declared inputs only).
- How strictly to restrict `.pyb` evaluation (sandboxing vs. trust, as in Gradle).
- Remote build cache design and authentication.
