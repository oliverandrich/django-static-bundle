"""Static file storage: servestatic's compressed manifest storage for native JavaScript modules."""

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import django
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage
from django.core.management import CommandError
from servestatic.storage import CompressedManifestStaticFilesStorage

# Django's own pattern misses `export*from"./a.mjs"`, and before Django 6.1 also a statement
# without a semicolon. This one matches comments, strings and regular expressions first, so it
# finds no import there.
_COMMENT = r"(?>/\*[\s\S]*?\*/|//[^\n]*)"
_STRING = r"""'(?:[^'\\\n]|\\[\s\S])*+'|"(?:[^"\\\n]|\\[\s\S])*+"|`(?:[^`\\]|\\[\s\S])*+`"""
# A slash after an operator or `return` starts a regular expression; any other one divides.
_REGEX = r"""
    (?:(?<=[(,=:\[!&|?{;+>])|(?<=[(,=:\[!&|?{;+>]\s)|(?<=return)|(?<=return\s))
    /(?![*/])(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*+\])++/
"""
_CLAUSE = rf"(?:[\w$\s,*]|{_COMMENT}|\{{[^{{}}]*+\}})*?"
_IMPORT = rf"""(?x)
    {_COMMENT} | {_STRING} | {_REGEX}
    | (?P<matched>
        (?P<before>
            (?<![\w$.])
            (?:
                import \s*
                | (?:import|export) (?![\w$]) {_CLAUSE} from \s*
                | import\( \s* (?=["'][^"'\n]*["'] \s* [,)])
            )
        )
        ["'](?P<url>[./][^"'\n]*)["']
    )
"""
_IMPORT_TEMPLATE = '%(before)s"%(url)s"'
# Django 6.1 takes a third element: what to skip. The pattern skips it already.
_NOTHING = (r"(?!)",) if django.VERSION >= (6, 1) else ()


class HashedStaticFilesStorage(CompressedManifestStaticFilesStorage):
    """Rewrites imports in *.js and *.mjs to hashed names and bundles entries with esbuild.

    OPTIONS in STORAGES:
    `bundle` lists the entry scripts, by their names below STATIC_URL.
    `banner` is a comment that starts every bundle.
    `esbuild` is the path of the binary; the package esbuild-bin provides it by default.
    """

    # The longest chain of imports, which Django limits to five. Modules that import each other
    # in a circle always take every pass, and each pass rewrites all scripts and stylesheets.
    max_post_process_passes = 20

    def __init__(
        self,
        *args: Any,
        bundle: Sequence[str] = (),
        banner: str = "",
        esbuild: str | os.PathLike[str] | None = None,
        **kwargs: Any,
    ) -> None:
        if isinstance(bundle, str):
            raise ImproperlyConfigured('The storage option "bundle" must be a list of names.')

        # The finders join names with the separator of the system.
        self.bundle = tuple(os.path.normpath(entry) for entry in bundle)
        self.banner = banner
        self.esbuild = esbuild
        imports = ((_IMPORT, _IMPORT_TEMPLATE, *_NOTHING),)
        self.patterns = (*self.patterns, ("*.js", imports), ("*.mjs", imports))
        super().__init__(*args, **kwargs)

    def url_converter(self, name: str, *args: Any, **kwargs: Any) -> Callable[[re.Match[str]], str]:
        convert = super().url_converter(name, *args, **kwargs)
        # A bundle has no import left, and what _IMPORT matched to skip stays as it is.
        return lambda match: (
            match[0] if name in self.bundle or match["matched"] is None else convert(match)
        )

    def post_process(
        self, paths: dict[str, Any], **options: Any
    ) -> Iterator[tuple[str, str | None, bool | Exception]]:
        bundled: set[str] = set()
        if self.bundle and not options.get("dry_run"):
            if missing := [entry for entry in self.bundle if entry not in paths]:
                raise CommandError(f"No static file to bundle: {', '.join(missing)}")

            bundles, bundled = self._bundles()

            # Django hashes the file it finds here instead of the collected entry, which stays as
            # it is: a bundle in its place would count as up to date after a failed run.
            paths = paths | {entry: (bundles, entry) for entry in self.bundle}

        for name, hashed_name, processed in super().post_process(paths, **options):
            # Django gives up on modules that import each other, as they have no stable hash.
            # The bundle contains them and needs none.
            if isinstance(processed, RuntimeError) and bundled.issuperset(name.split(", ")):
                continue
            yield name, hashed_name, processed

    def _bundles(self) -> tuple[InMemoryStorage, set[str]]:
        """Return a storage with the bundles, and the names of the modules they contain.

        Every module they import is collected by now.
        """

        esbuild = self.esbuild or self._packaged_esbuild()
        storage = InMemoryStorage()
        bundled: set[str] = set()
        for entry in self.bundle:
            script, modules = self._build(esbuild, entry)
            storage.save(entry, ContentFile(script))
            bundled |= modules

        return storage, bundled

    def _packaged_esbuild(self) -> str:
        # Imported here: a production image can leave esbuild out after collectstatic.
        try:
            from esbuild_bin import find_esbuild_bin
        except ImportError as error:
            raise CommandError(
                "Bundling needs esbuild. Install django-static-bundle[esbuild], "
                'or set the storage option "esbuild" to the path of the binary.'
            ) from error
        return find_esbuild_bin()

    def _build(self, esbuild: str | os.PathLike[str], entry: str) -> tuple[bytes, set[str]]:
        """Return the bundle of `entry` and the names of the modules it contains."""

        binary = os.fspath(esbuild)
        # esbuild runs in STATIC_ROOT, so that it names the modules as Django does.
        if os.path.dirname(binary):
            binary = os.path.abspath(binary)

        command = [
            binary,
            f"./{entry}",
            "--bundle",
            "--format=esm",
            "--minify",
            "--log-level=warning",
            # collectstatic --link leaves links; the imports resolve beside them, not beside
            # the sources.
            "--preserve-symlinks",
            # "sideEffects": false in a package.json above drops modules that development runs.
            "--ignore-annotations",
        ]
        if self.banner:
            command.append(f"--banner:js={self.banner}")

        with tempfile.TemporaryDirectory() as directory:
            script, metafile = Path(directory, "bundle.js"), Path(directory, "meta.json")
            command += [f"--outfile={script}", f"--metafile={metafile}"]

            # esbuild writes its warnings and errors to stderr, which the terminal shows.
            try:
                subprocess.run(command, check=True, cwd=self.location)
            except OSError as error:
                raise CommandError(f"Cannot run esbuild at {esbuild}: {error.strerror}") from error
            except subprocess.CalledProcessError as error:
                raise CommandError(f"esbuild could not bundle {entry}.") from error

            meta = json.loads(metafile.read_text(encoding="utf-8"))
            if len(meta["outputs"]) > 1:
                raise CommandError(f"{entry} imports CSS, which a script cannot contain.")
            return script.read_bytes(), {os.path.normpath(name) for name in meta["inputs"]}
