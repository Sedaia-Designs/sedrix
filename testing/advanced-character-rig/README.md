> [!WARNING]
> This branch is a static, unchanged branch for testing with Sedrix, no changes should be made to this branch

<img src="./.assets/sacr_basic.png" alt="SACR Logo" aria-hidden width="400px" />

This repository contains the SACR Blender rig and its companion Blender extension. The extension source and manifest are in [`src/`](src/), which is exactly what gets packaged; the current rig and its assets are in [`src/lib/`](src/lib/). [`scripts/`](scripts/) contains standalone scripts used to set custom enum properties on newer rigs.


| Path                        | Contents                                                                  |
|-----------------------------|---------------------------------------------------------------------------|
| `src/`                      | Blender extension package: everything here is built into the extension   |
| `src/blender_manifest.toml` | Extension identity, compatibility, permissions, and packaging; generated from `build.py` |
| `src/lib/`                  | Current SACR `.blend` file and source assets                              |
| `build.py`                  | Sedrix build and release configuration (extension, toolchain, rig version) |
| `build_logic/`              | Helpers for `build.py`, such as the rig release wiring                    |
| `tests/`                    | Blender-free unit tests                                                   |
| `.scripts/`                 | Interactive Blender & Repository helpers, separate from extension runtime |
| `docs/wiki/`                | Generated GitHub Wiki pages for the extension API                         |
| `CHANGELOG.md`              | Rig and extension release notes                                           |

The manifest currently requires Blender 5.2 or newer. Install a packaged extension through **Edit > Preferences > Get Extensions > Install from Disk**, or use the repository's Blender Development for PyCharm workflow. Open `src/lib/SACR.B7.5.0.blend` to work on the current rig. See [SACR documentation](https://docs.sakura-sedaia.com) for usage and compatibility guidance.

## Development

Install [uv](https://docs.astral.sh/uv/) and run from the repository root:

```sh
uv sync --group dev
uv run python -m compileall -q src tests
uv run pyright
uv run python -m unittest discover -s tests
uv run python .scripts/generate_api_docs.py
```

The API generator uses import stand-ins for Blender so it runs outside Blender. It writes a [GitHub Wiki export](docs/wiki/Home.md) with `Home.md`, `_Sidebar.md`, flat API pages, and the [v1 skin API map](src/features/skins/README.md). Copy the contents of `docs/wiki/` into the wiki repository to publish them.

`fake-bpy-module-5.2` supplies Blender 5.2 API stubs to Pyright and the IDE. It is a development-only type package, not Blender itself. The Pyright check catches type and API issues against those stubs; validate registration, operators, and UI behavior in Blender. The shared `blender-workspace.toml` points the PyCharm plugin at the `src/` package and current rig.

To build the package locally, run `uv run sedrix build` from the repository root. The zip is written to `dist/`. Building with Blender directly still works: `blender --command extension build --source-dir src --output-dir dist`.

Releases are made by hand from the **Release extension** workflow, on `main`: [`.github/workflows/release.yml`](.github/workflows/release.yml) on GitHub, or [`.forgejo/workflows/release.yml`](.forgejo/workflows/release.yml) on Forgejo. The workflow runs the Sedrix tasks configured in [`build.py`](build.py) and publishes one release that ships the rig and the extension together. To check a release locally before running the workflow, run `uv run sedrix release-plan --dry-run`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution and validation guidance, and [AGENTS.md](AGENTS.md) for repository rules.

## License

See [LICENSE](LICENSE).
