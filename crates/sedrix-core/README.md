# sedrix-core

The Sedrix engine. It holds the logic shared by every frontend (the [`sedrix`](../sedrix) CLI and the [`sedrix-py`](../sedrix-py) Python module) so they behave identically.

It currently provides basic project file reading. The project model, task graph, scheduler, and cache described in [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md) will live here.

## Features

- `testing`: exposes `sedrix_core::test`, shared helpers such as `fixture_path` for locating files in the workspace's `test_fixtures` directory. Enable it from other crates' `dev-dependencies`.
