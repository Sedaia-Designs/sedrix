# sedrix-py

The Python bindings for Sedrix, built with PyO3 and maturin. This crate is the native half of the `sedrix` Python package: it wraps [`sedrix-core`](../sedrix-core) and is imported from Python as `sedrix._sedrix`.

The Python source lives in `python/sedrix`, including type stubs (`_sedrix.pyi`).

## Development

Build and install into the active environment from this directory:

```sh
uv run maturin develop
```
