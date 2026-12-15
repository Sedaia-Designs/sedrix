---
title: Environment and secrets
description: Declare environment keys and secrets, where Sedrix reads them from, and how secret values are kept out of output.
sidebar:
    order: 3
---

Settings that differ between machines, such as a path or a token, come from the environment rather than from `build.py`. A project declares each key it reads, and a task names the keys it needs, so Sedrix can report every missing one before anything runs.

## Declare a key

```python
from sedrix import bool_flag

blender_home = project.env("BLENDER_HOME", description="Folder holding Blender installs")
verbose = project.env("SAMPLE_VERBOSE", default=False, parse=bool_flag)
```

`project.env` returns an `Env`, a [lazy value](../reference/python-api.md#lazy-values): nothing is read until a task asks for it with `resolve(blender_home)` or `blender_home.get()`.

- `default` is used when no source has the key. A key with a default is never missing; `default=None` makes it optional.
- `parse` turns the text into another type. `bool_flag` accepts `true`/`false`, `1`/`0`, `yes`/`no` and `on`/`off`, in any case.
- `description` is shown by the `env` task and in missing-key errors.

Declaring the same key twice with the same settings returns the same `Env`; declaring it differently is an error.

## Declare a secret

```python
token = project.secret("SAMPLE_TOKEN", description="Token for the sample service")
```

A secret is read like a key, from one more place (the macOS Keychain), and its value is guarded; see [How secrets are protected](#how-secrets-are-protected). The forge plugins declare their own tokens, `FORGEJO_TOKEN` and `GITHUB_TOKEN`, so you do not declare those.

## Name what a task needs

A task lists the keys it needs with `env` and `secrets`:

```python
@project.task(description="Upload the build", env=["BLENDER_HOME"], secrets=["SAMPLE_TOKEN"])
def upload() -> None:
    ...
```

Before the run starts, Sedrix checks the keys of every task it is about to run, dependencies included, and reports all the missing ones together:

```text
sedrix: error: missing environment keys: BLENDER_HOME (Folder holding Blender installs), SAMPLE_TOKEN (Token for the sample service)
```

A key a task names but the project never declared is a configuration error.

## Where values come from

Sedrix looks for each key in these places, in order, and uses the first it finds:

1. The process environment.
2. `.env.local` in the project root.
3. The macOS Keychain (secrets only, on macOS only).
4. The key's default (environment keys only).

### .env.local

`.env.local` holds one `KEY=value` per line:

```sh
# Local settings; never commit this file.
BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export SAMPLE_VERBOSE=yes
FORGEJO_TOKEN="..."
```

Blank lines and lines starting with `#` are skipped, and `export ` at the start is optional. The value is trimmed and one pair of matching quotes around it is removed. There are no escapes and no `$VAR` substitution. A malformed line is reported by its line number; the line itself is never shown.

Add `.env.local` to `.gitignore`.

### macOS Keychain

On macOS, Sedrix reads secrets from generic passwords in the login Keychain, with the service `sedrix` and the key as the account. To store a token:

```sh
security add-generic-password -s sedrix -a FORGEJO_TOKEN -w
```

`security` asks for the value, so it does not end up in your shell history. To replace an existing entry, add `-U`. Keys in the Keychain are only used for secrets, never for ordinary environment keys.

## List the keys

```sh
uv run sedrix env
```

`env` lists every key the project and its plugins declared, whether each is a plain key or a secret, and where its value would come from: `environment`, `.env.local`, `keychain`, `default` or `missing`. It never shows a value.

An excerpt, for a project that publishes to Forgejo:

```text
BLENDER_PATH   env     default   Path to the Blender executable (used when blender.Toolchain.runner is 'blender')
FORGEJO_TOKEN  secret  keychain  Forgejo token with write access to the repository
SEDRIX_CACHE   env     default   Folder for cached Blender build scripts (default: the user cache folder)
```

## How secrets are protected

A `Secret` is built so that its value cannot reach text or data by accident:

- `str(token)` and `repr(token)` give `Secret(SAMPLE_TOKEN=***)`.
- Putting a secret into an f-string or `format()`, pickling it, or writing it into Sedrix's JSON output raises `SecretLeakError`.
- The generated manifest, the release configuration and the release plan refuse to hold a secret at all, and the error names only the key and where it was found.
- `token.reveal()` is the only way to the value. Call it at the point of use, and nowhere else.

When a task fails, any secret value resolved so far is replaced with `***` in the error before it is printed.

In CI, when `GITHUB_ACTIONS` or `FORGEJO_ACTIONS` is set, Sedrix also writes an `::add-mask::` command for each secret the first time it is read, so the runner hides the value in its logs.

To use a secret in your own task, send it the way the built-in plugins do: to an HTTP service in an `Authorization` header, never in a URL, and to a subprocess through the child's environment, never on its command line.
