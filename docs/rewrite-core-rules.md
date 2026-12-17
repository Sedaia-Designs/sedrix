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

## Decisions

- **Each project pins its own `sedrix-core` version**, in the style of the Gradle wrapper. Core is
  resolved into the project's build environment and runs configuration and execution there. The
  installed CLI is a launcher: it performs initialization and hands off to the pinned core, so
  upgrading the CLI does not change how a project builds.
- **The CLI is a thin pass-through launcher.** The CLI and core can be different versions, so the
  contract between them is only:
  1. the shape of the `[tool.sedrix]` keys needed to create the build environment;
  2. `python -m sedrix.core`, run in the build environment, as the entry point;
  3. arguments passed to core unparsed, and core's exit code returned unchanged.

  The CLI never parses task names or build flags, does not depend on or import `sedrix-core`, and
  owns only what must work without a usable build environment, such as `sedrix init`,
  `sedrix --version` and recreating `.sedrix/env`.
- **`[tool.sedrix]` holds only what the CLI needs to create the build environment.** Everything
  else about the build belongs in `build.sedrix.py`.

  ```toml
  [tool.sedrix]
  python = "3.13"
  core = "==0.3.0"
  plugins = [
      "sedrix-plugin-blender==0.3.0",
      "some-external-plugin>=1.2,<2",
  ]

  [[tool.sedrix.repositories]]
  name = "sedaia"
  url = "https://packages.example.com/simple"

  [tool.sedrix.sources]
  some-external-plugin = { path = "../my-plugin" }
  ```

  `core` is a PEP 440 specifier for `sedrix-core`, and `plugins` are PEP 508 requirements; uv does
  all the resolving. `repositories` become `[[tool.uv.index]]` and `sources` become
  `[tool.uv.sources]` in the build environment, with paths given relative to the project root and
  rewritten by the CLI.

  `python` is required and names one Python minor version, in the style of a Gradle toolchain.
  `sedrix init` writes it, and it has no default, so upgrading the CLI cannot change it. The CLI
  generates `requires-python = "==3.13.*"` from it for the build environment. It is one version
  rather than a floor because uv resolves separately for each Python version a range allows: with
  a floor of 3.13, a single lockfile can hold one core version for 3.13 and another for 3.14. If
  locking fails on a Python requirement, the CLI shows uv's error and suggests changing `python`;
  it never parses the error to choose a version.

- **The project lifecycle has three phases**, following Gradle's. Plugins and build logic run in a
  separate build environment.[^build-env]
  1. **Initialization** (CLI): read `[tool.sedrix]`, then lock and sync the build environment.
  2. **Configuration** (core), in two steps:
     - **Declare:** evaluate `build.sedrix.py`, which applies plugins and sets their settings.
     - **Wire:** once the whole script has been evaluated, plugins read their finished settings,
       contribute to other plugins' settings and register tasks. Settings are frozen afterwards.
  3. **Execution** (core), in two steps:
     - **Plan:** select the requested tasks, order them and check that required secrets exist.
     - **Run:** do the work.

  What each step may do:

  |                                           | Declare | Wire                                  | Plan          | Run |
  |-------------------------------------------|---------|---------------------------------------|---------------|-----|
  | Write settings                            | yes     | only of plugins that have not wired   | no            | no  |
  | Read settings                             | no      | yes                                   | yes           | yes |
  | Register tasks                            | no      | yes                                   | no            | no  |
  | Know which tasks were requested           | no      | no                                    | yes           | yes |
  | Read a secret's value                     | no      | no                                    | presence only | yes |
  | Network, git, subprocesses, writing files | no      | no                                    | no            | yes |

  Only what cannot be known before execution, such as a git commit or a file that another task
  generates, is deferred; it is the output of a task.
- **Plugins declare which plugins they contribute to**, for example `contributes_to = (Release,)`.
  Core sorts the wire step topologically from these declarations, so a contributor wires before the
  plugin it contributes to and the order of `apply` calls does not matter. A cycle, or a write to a
  plugin that was not declared, is an error. Fully lazy settings and `after_evaluate` hooks were
  considered instead: the first puts laziness into every plugin, and the second makes the build
  depend on registration order.

- **Settings have fixed precedence**, independent of wiring order. A setting records who set it, so
  "never set" and "set to the default value" are different states.

  | Situation                               | Result                              |
  |-----------------------------------------|-------------------------------------|
  | Only a plugin sets it                   | The plugin's value                  |
  | `build.sedrix.py` and a plugin set it   | The script's value                  |
  | Two plugins set it, and the script not  | An error naming both plugins        |
  | Several add to a list                   | All of the entries                  |
  | Nobody sets it                          | The default, or an error if required |

  Two plugins setting one value is an error even when one declares that it contributes to the
  other. The user resolves it by setting the value in `build.sedrix.py`.

- **Tasks depend on each other's outputs.** A task is a typed function with a name. Its inputs are
  settings and other tasks' outputs, its result is its return value, and it fails by raising.
  Registering a task returns a typed handle to its result (`Output[T]`), and using that handle as an
  input is what creates the dependency. `depends_on` exists only for ordering where no data passes.
  `Output[T]` is the lazy value for results not known until execution; there is no separate `lazy()`.

  Depending by name alone was considered instead: it declares the dependency and locates the data
  separately, so the two can disagree. Up-to-date checking and parallel execution are out of scope
  for 0.3.0.

- **Tasks are declared as classes.** A task is a dataclass whose `Output[T]` fields are its inputs
  from other tasks, with a `run` method that does the work:

  ```python
  @dataclass
  class ReleasePlan:
      package: Output[Path]

      def run(self, get: Get) -> str:
          return f"plan for {get(self.package).name}"

  plan = task(ReleasePlan(package=build))
  ```

  `get` turns an `Output[T]` into a `T` and exists only inside `run`. It refuses any output that the
  task did not declare as an input, since such a read would otherwise succeed whenever the other
  task happened to have run already. Names here are illustrative.

  Two alternatives were prototyped under Pyright strict. Outputs as default arguments
  (`package: Path = build.value`) type-check even when read before execution. Binding outputs to a
  function's parameters (`task(release_plan, build)`) lets two inputs of the same type be swapped
  silently, and needs an overload per number of inputs.

## Open questions

- **What is the rest of the task API?** Task classes are decided, but not how a task is named, how
  it declares command-line flags, or how it takes secrets as inputs.
- **What does "supported" mean for external plugins?** They run arbitrary code on a user's machine,
  possibly near release tokens, so both trust and API compatibility need an answer.

[^build-env]: Gradle keeps separate classpaths for build logic and for the project being built,
    while uv gives a project or workspace one resolution and one virtual environment. Two options
    were considered. Research and work proceed with B.

    - **A. Shared environment.** Plugins are a dependency group in the project's own `uv.lock` and
      `.venv`. Much simpler, but Sedrix can only build projects compatible with its own Python and
      dependencies: on uv 0.11.7, a project with `requires-python = "==3.11.*"` cannot lock a
      plugin that requires Python 3.13. Plugin dependencies can also conflict with the project's.
    - **B. Separate build environment.** Sedrix resolves plugins into their own uv-managed virtual
      environment with their own lockfile, and the project's `.venv` stays purely the project's.
      More work during initialization, but it matches Gradle's model, and nothing of Sedrix's
      enters the project's resolution, which supports rule 9.
