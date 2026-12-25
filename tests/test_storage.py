import gzip
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import CommandError, call_command
from esbuild_bin import find_esbuild_bin
from servestatic.storage import MissingFileError

from django_static_bundle.storage import HashedStaticFilesStorage


class Project:
    """A static files directory with one entry script, and the directory it is collected to."""

    def __init__(self, settings, source, root):
        self.settings, self.source, self.root = settings, source, root

        settings.DEBUG = False
        settings.STATIC_ROOT = root
        settings.STATICFILES_DIRS = [source]

        self.options(bundle=["js/app.js"])
        self.write("js/app.js", 'import { part } from "./part.mjs";\npart();\n')
        self.write("js/part.mjs", 'export const part = () => alert("first");\n')

    def options(self, **options):
        backend = "django_static_bundle.storage.HashedStaticFilesStorage"
        self.settings.STORAGES = {"staticfiles": {"BACKEND": backend, "OPTIONS": options}}

    def write(self, name, text):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def rewrite(self, name, text):
        # Django copies a file again if its source is newer, and compares whole seconds.
        later = time.time() + 10
        os.utime(self.write(name, text), (later, later))

    def collect(self, **options):
        call_command("collectstatic", interactive=False, verbosity=0, **options)

    def collected(self, name="js/app.js"):
        manifest = json.loads((self.root / "staticfiles.json").read_text())
        return self.root / manifest["paths"][name]


@pytest.fixture
def project(settings, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    return Project(settings, source, tmp_path / "root")


def test_modules_import_hashed_names_in_every_copy(project):
    project.options()
    # Large enough that servestatic keeps the compressed copy.
    comment = f"// {'part ' * 200}\n"
    project.write("js/part.mjs", f'{comment}export {{ part }} from "./deep/other.mjs";\n')
    project.write("js/deep/other.mjs", "export const part = 1;\n")

    project.collect()

    for name, target in (("js/app.js", "part"), ("js/part.mjs", "deep/other")):
        module = project.collected(name)
        found = re.search(rf'from "(\./{target}\.[0-9a-f]{{12}}\.mjs)"', module.read_text())
        assert found, module.read_text()
        assert (module.parent / found[1]).is_file()

    # The compressed copy holds the rewritten module, not the source.
    compressed = module.with_name(f"{module.name}.gz")
    assert gzip.decompress(compressed.read_bytes()) == module.read_bytes()


@pytest.mark.parametrize(
    "statement",
    [
        'import { part } from "./part.mjs"',
        "import part from './part.mjs'",
        'import*as $ from"./part.mjs";',
        'import { part, // the "part"\n  other } from "./part.mjs"',
        'import x from "bare"\nimport "./part.mjs"\nimport y from "bare"',
        'import("./part.mjs")',
        'import(\n  "./part.mjs",\n)',
        'export { part as "a-part" } from "./part.mjs"',
        'export*from"./part.mjs";',
        'export const a = 1\nimport "./part.mjs"',
        '// See src/**/*.js\nimport "./part.mjs"',
        'const web=/^https?:\\/\\//i;import("./part.mjs")',
        "const quote = /[/'\"]/; import('./part.mjs')",
        'const half = 1 / 2; import("./part.mjs"); const rest = 1 / 2',
    ],
)
def test_every_form_of_import_gets_the_hashed_name(project, statement):
    project.options()
    project.write("js/app.js", statement)
    project.collect()

    module = project.collected().read_text()
    assert re.search(r"""["']\./part\.[0-9a-f]{12}\.mjs["']""", module), module
    assert "./part.mjs" not in module


def test_a_dynamic_import_may_have_any_name(project):
    project.options()
    project.write("js/app.js", 'import("./name.mjs")')
    project.write("js/name.mjs", "alert(1);\n")
    project.collect()
    assert re.search(r"name\.[0-9a-f]{12}\.mjs", project.collected().read_text())


@pytest.mark.parametrize(
    "text",
    [
        '// import "./nope.mjs"\n',
        '/**\n * import { x } from "./nope.mjs";\n */\n',
        "const a = `import { x } from './nope.mjs';`\n",
        "const a = 'import \"./nope.mjs\";'\n",
        "export const a = 1\n/* import { x } from './nope.mjs' */\n",
    ],
)
@pytest.mark.parametrize("options", [{}, {"bundle": ["js/app.js"]}])
def test_an_import_in_a_string_or_comment_stays(project, text, options):
    project.options(**options)
    project.write("js/app.js", f'{text}import "./part.mjs";\nalert("app");\n')
    project.write("js/part.mjs", f'{text}alert("part");\n')
    project.collect()

    if not options:
        assert text in project.collected().read_text()
        assert text in project.collected("js/part.mjs").read_text()


def test_a_long_chain_of_modules_gets_hashed_names(project):
    project.options()
    project.write("js/app.js", 'import "./m0.mjs";\n')
    for i in range(12):
        project.write(f"js/m{i}.mjs", f'import "./m{i + 1}.mjs";\n')
    project.write("js/m12.mjs", "alert(1);\n")

    project.collect()

    module = project.collected()
    for _ in range(13):
        found = re.search(r'"\./(.+)"', module.read_text())
        assert found
        module = module.parent / found[1]
        assert module.is_file()


def write_cycle(project):
    project.write("js/app.js", 'import "./a.mjs";\n')
    project.write("js/a.mjs", 'import { b } from "./b.mjs";\nexport const a = () => b;\n')
    project.write("js/b.mjs", 'import { a } from "./a.mjs";\nexport const b = 1;\nalert(a());\n')


def test_modules_in_a_bundle_may_import_each_other(project):
    write_cycle(project)
    project.collect()
    assert "alert" in project.collected().read_text()


def test_modules_outside_a_bundle_must_not_import_each_other(project):
    write_cycle(project)
    project.write("js/admin.js", 'import "./a.mjs";\n')
    with pytest.raises((CommandError, RuntimeError), match=r"passes exceeded"):
        project.collect()


def test_a_missing_file_in_a_bundled_module_stops_collectstatic(project):
    project.write("js/part.mjs", 'import("./missing.mjs").catch(alert);\n')
    project.write("js/app.js", 'import "./part.mjs";\n')
    with pytest.raises((CommandError, MissingFileError), match=r"missing\.mjs"):
        project.collect()


def test_a_package_json_removes_no_module_from_the_bundle(project):
    (project.root.parent / "package.json").write_text('{"sideEffects": false}')
    project.write("js/app.js", 'import "./part.mjs";\n')
    project.write("js/part.mjs", 'alert("first");\n')
    project.collect()
    assert "first" in project.collected().read_text()


def test_without_entries_esbuild_is_not_needed(project, monkeypatch):
    monkeypatch.setitem(sys.modules, "esbuild_bin", None)
    project.options()
    project.collect()
    assert "part()" in project.collected().read_text()


def test_the_entry_is_one_file_that_imports_nothing(project):
    project.collect()
    script = project.collected()
    assert re.fullmatch(r"app\.[0-9a-f]{12}\.js", script.name)
    assert "first" in script.read_text()
    assert not re.search(r"\b(import|from)\b", script.read_text())


def test_the_compressed_copy_holds_the_bundle(project):
    # Large enough that servestatic keeps the compressed copy.
    project.write("js/part.mjs", f'export const part = () => alert("{"first " * 200}");\n')
    project.collect()
    script = project.collected()
    compressed = gzip.decompress(script.with_name(f"{script.name}.gz").read_bytes())
    assert compressed == script.read_bytes()


def test_every_entry_becomes_a_bundle_of_its_own(project):
    project.options(bundle=["js/app.js", "js/admin.js"])
    project.write("js/admin.js", 'import { part } from "./part.mjs";\npart("admin");\n')
    project.collect()

    assert "first" in project.collected("js/app.js").read_text()
    admin = project.collected("js/admin.js").read_text()
    assert "first" in admin
    assert "admin" in admin


def test_a_changed_module_changes_the_name_of_the_bundle(project):
    project.collect()
    before = project.collected().name
    project.rewrite("js/part.mjs", 'export const part = () => alert("second");\n')
    project.collect()
    assert project.collected().name != before


def test_the_banner_starts_the_bundle(project):
    banner = "// SPDX-License-Identifier: MIT"
    project.options(bundle=["js/app.js"], banner=banner)
    project.collect()
    assert project.collected().read_text().startswith(f"{banner}\n")


def test_a_run_after_a_failed_one_bundles_the_current_modules(project):
    broken = project.write("broken.css", "a { background: url(missing.png) }")

    # Django before 6.1 raises the storage's error itself.
    with pytest.raises((CommandError, MissingFileError)):
        project.collect()

    broken.unlink()
    (project.root / "broken.css").unlink()
    project.rewrite("js/part.mjs", 'export const part = () => alert("second");\n')
    project.collect()

    assert "second" in project.collected().read_text()


def test_linked_files_are_bundled_and_their_sources_stay(project, tmp_path):
    # An installed package's modules lie beside the entry in STATIC_ROOT only.
    package = tmp_path / "package"
    (package / "package").mkdir(parents=True)
    (package / "package/other.mjs").write_text('alert("other");\n')
    project.settings.STATICFILES_DIRS = [project.source, package]

    source = 'import "../package/other.mjs";\nimport { part } from "./part.mjs";\npart();\n'
    entry = project.write("js/app.js", source)

    project.collect(link=True)

    script = project.collected().read_text()
    assert "first" in script
    assert "other" in script
    assert entry.read_text() == source


def test_a_dry_run_writes_nothing(project):
    project.options(bundle=["js/app.js"], esbuild="/missing/esbuild")
    project.collect(dry_run=True)
    assert not project.root.exists() or not any(project.root.iterdir())


def test_a_missing_entry_stops_collectstatic(project):
    project.options(bundle=["js/typo.js"])
    with pytest.raises(CommandError, match=r"js/typo\.js"):
        project.collect()


def test_a_failed_build_stops_collectstatic(project):
    project.write("js/app.js", 'import "./missing.mjs";\n')
    with pytest.raises(CommandError, match=r"js/app\.js"):
        project.collect()


def test_an_import_of_css_stops_collectstatic(project):
    project.write("js/app.css", "a { color: red }")
    project.write("js/app.js", 'import "./app.css";\n')
    with pytest.raises(CommandError, match="CSS"):
        project.collect()


def test_a_missing_package_names_the_extra(project, monkeypatch):
    monkeypatch.setitem(sys.modules, "esbuild_bin", None)
    with pytest.raises(CommandError, match=r"django-static-bundle\[esbuild\]"):
        project.collect()


def test_a_missing_binary_stops_collectstatic(project):
    project.options(bundle=["js/app.js"], esbuild="/missing/esbuild")
    with pytest.raises(CommandError, match="/missing/esbuild"):
        project.collect()


def test_the_esbuild_option_replaces_the_package(project, monkeypatch):
    binary = find_esbuild_bin()
    monkeypatch.setitem(sys.modules, "esbuild_bin", None)
    project.options(bundle=["js/app.js"], esbuild=binary)
    project.collect()
    assert "first" in project.collected().read_text()


def test_a_relative_esbuild_starts_at_the_working_directory(project, monkeypatch):
    binary = Path(find_esbuild_bin())
    monkeypatch.chdir(binary.parent)
    project.options(bundle=["js/app.js"], esbuild=f"./{binary.name}")
    project.collect()
    assert "first" in project.collected().read_text()


def test_an_esbuild_without_a_path_is_found_on_path(project, monkeypatch):
    binary = Path(find_esbuild_bin())
    monkeypatch.setenv("PATH", str(binary.parent), prepend=os.pathsep)
    project.options(bundle=["js/app.js"], esbuild=binary.name)
    project.collect()
    assert "first" in project.collected().read_text()


def test_bundle_must_be_a_list():
    with pytest.raises(ImproperlyConfigured, match="bundle"):
        HashedStaticFilesStorage(bundle="js/app.js")
