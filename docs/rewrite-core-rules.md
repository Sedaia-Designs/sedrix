# Sedrix rewrite: core rules

The rewrite of the core Sedrix project extends [uv](https://docs.astral.sh/uv/) with a build
system similar to [Gradle](https://gradle.org/). These rules are set before design starts. How
each one is implemented still needs research.

This is an internal design document, not part of the published docs in `sedrix/`.

## Rules

1. **Extend uv.** Sedrix does not replace or disable any uv commands or functions.
2. **Build on `pyproject.toml`.** It is Sedrix's equivalent of Gradle's `settings.gradle.kts`.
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
6. **Python first.** Sedrix is built as a uv package, so Python is the primary language. Rust is
   a consideration if uv will support extensions written in Rust.
