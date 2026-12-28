# Writing the JavaScript

Development has no build step, so the browser must understand the source files:

- Import by relative path with the file extension: `import { part } from "./part.mjs"`.
- Bare names such as `import "htmx.org"` do not work. Neither do TypeScript and JSX.
- Every entry becomes a bundle of its own. Two entries that import one module each hold a copy, with its own state.
- `import.meta.url` names the bundle in production, not the module. Pass the URL of an asset from the template instead.
- Modules in a bundle may import each other in a circle. `collectstatic` rejects a circle outside a bundle.

If you need npm packages, TypeScript or code splitting, use [django-vite](https://github.com/MrBin99/django-vite).

Development never runs the bundle. Test the output of `collectstatic` in a browser before a release.
