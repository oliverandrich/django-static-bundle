# Storage

`HashedStaticFilesStorage` bundles the entry scripts with [esbuild](https://esbuild.github.io/) during `collectstatic`.
It also rewrites imports in `*.js` and `*.mjs` files to hashed names.

## Options

Set them in `settings.py`, under `OPTIONS` of the `staticfiles` storage:

| Option | Default | Meaning |
|---|---|---|
| `bundle` | `[]` | The entry scripts, by their names below `STATIC_URL`. Without entries, esbuild never runs. |
| `banner` | `""` | A comment that starts every bundle, such as a license line. Minifying drops all others except legal comments. |
| `esbuild` | `None` | The path of an esbuild binary. By default, the package `esbuild-bin` provides it. |

`collectstatic` stops with an error if an entry does not exist, esbuild is missing or a build fails.

[esbuild-bin](https://pypi.org/project/esbuild-bin/) repackages the official binary and is not part of the esbuild project.
Set `esbuild` to use a binary from another source.
