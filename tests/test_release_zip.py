# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Regression tests for the fmi.zip release asset that Marketplace installs."""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
INTEGRATION = ROOT / "custom_components" / "fmi"
SCRIPT = ROOT / ".github" / "scripts" / "release_zip.py"
SPEC = importlib.util.spec_from_file_location("fmi_release_zip", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
RELEASE_ZIP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RELEASE_ZIP)


def _repository(tmp_path: Path, *, version: str | None = None) -> Path:
    """Copy the real integration and version into an isolated repository."""
    root = tmp_path / "repo"
    shutil.copytree(
        INTEGRATION,
        root / "custom_components" / "fmi",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (root / "custom_components" / "__init__.py").write_text("", encoding="utf-8")
    current = (ROOT / ".version").read_text(encoding="utf-8")
    (root / ".version").write_text(version or current, encoding="utf-8")
    return root


def _rewrite(data: bytes, changes: dict[str, bytes | None]) -> bytes:
    """Return a copy of an archive with entries replaced, added, or removed."""
    source = zipfile.ZipFile(io.BytesIO(data))
    entries = {name: source.read(name) for name in source.namelist()}
    for name, content in changes.items():
        if content is None:
            entries.pop(name)
        else:
            entries[name] = content
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in sorted(entries):
            archive.writestr(name, entries[name])
    return buffer.getvalue()


def test_asset_holds_the_integration_at_its_root_and_matches_the_release(
    tmp_path: Path,
) -> None:
    """The real tree builds a root-level payload whose manifest carries .version."""
    data = RELEASE_ZIP.build_archive(ROOT)
    version = RELEASE_ZIP.verify_archive(ROOT, data)
    assert version == (ROOT / ".version").read_text(encoding="utf-8").strip()

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("manifest.json"))
        infos = archive.infolist()
    assert "manifest.json" in names
    assert "__init__.py" in names
    assert "translations/en.json" in names
    assert "brand/icon.png" in names
    assert not [name for name in names if name.startswith("custom_components/")]
    assert not [name for name in names if "__pycache__" in name or name.endswith(".pyc")]
    assert manifest["domain"] == "fmi"
    assert manifest["version"] == version
    assert {info.date_time for info in infos} == {(1980, 1, 1, 0, 0, 0)}
    assert {info.external_attr >> 16 for info in infos} == {0o100644}

    tracked = {
        path.relative_to(INTEGRATION).as_posix()
        for path in INTEGRATION.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    assert set(names) == tracked


def test_build_is_reproducible_and_drops_generated_files(tmp_path: Path) -> None:
    """Interpreter caches and editor files never ship, and rebuilds are identical."""
    root = _repository(tmp_path)
    integration = root / "custom_components" / "fmi"
    clean = RELEASE_ZIP.build_archive(root)

    for junk in (
        "__pycache__/const.cpython-314.pyc",
        "translations/__pycache__/x.pyc",
        "stray.pyc",
        ".DS_Store",
        "translations/.DS_Store",
    ):
        path = integration / junk
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"junk")

    assert RELEASE_ZIP.build_archive(root) == clean
    assert RELEASE_ZIP.verify_archive(root, clean)
    with zipfile.ZipFile(io.BytesIO(clean)) as archive:
        assert archive.namelist() == sorted(archive.namelist())


@pytest.mark.parametrize(
    "development_file",
    [
        "tests/helper.py",
        "test_mode.py",
        "translations/test_strings.json",
        "x_test.py",
        "conftest.py",
    ],
)
def test_build_refuses_test_files_instead_of_dropping_them(
    tmp_path: Path, development_file: str
) -> None:
    """A test-looking file in the integration fails loudly; it is never silently omitted."""
    root = _repository(tmp_path)
    path = root / "custom_components" / "fmi" / development_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="test file in the integration"):
        RELEASE_ZIP.build_archive(root)


def test_asset_name_matches_the_hacs_filename() -> None:
    """The builder, Make target, and hacs.json name the same asset."""
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert hacs["filename"] == RELEASE_ZIP.ASSET_NAME
    assert f"RELEASE_ZIP := {RELEASE_ZIP.ASSET_NAME}\n" in makefile


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"manifest.json": None}, "manifest.json is not at the archive root"),
        ({"custom_components/fmi/x.py": b""}, "payload must sit at the archive root"),
        ({"__pycache__/x.pyc": b""}, "development-only file"),
        ({"const.py": b"tampered"}, "content differs from source"),
        ({"extra.py": b""}, "entries differ from the integration files"),
        ({"../escape.py": b""}, "unsafe or directory archive entry"),
        ({"./const.py": b""}, "unsafe or directory archive entry"),
        ({".": b""}, "unsafe or directory archive entry"),
        ({"manifest.json": b"{not json"}, "content differs from source"),
    ],
)
def test_verification_rejects_a_broken_asset(
    tmp_path: Path, changes: dict[str, bytes | None], message: str
) -> None:
    """Marketplace would extract a wrong layout or stale payload into custom_components/fmi."""
    root = _repository(tmp_path)
    broken = _rewrite(RELEASE_ZIP.build_archive(root), changes)
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match=message):
        RELEASE_ZIP.verify_archive(root, broken)


def test_verification_rejects_a_version_other_than_the_release(tmp_path: Path) -> None:
    """The asset manifest must carry the version the publish workflow tags."""
    root = _repository(tmp_path, version="99.0.0\n")
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="does not match .version 99.0.0"):
        RELEASE_ZIP.verify_archive(root, RELEASE_ZIP.build_archive(root))


def test_verification_rejects_a_non_reproducible_archive(tmp_path: Path) -> None:
    """Same entries with other metadata are not the build of this tree."""
    root = _repository(tmp_path)
    repacked = _rewrite(RELEASE_ZIP.build_archive(root), {})
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="not the reproducible build"):
        RELEASE_ZIP.verify_archive(root, repacked)
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="not a readable ZIP archive"):
        RELEASE_ZIP.verify_archive(root, b"not a zip")


def test_verification_reports_corrupt_data_and_sources_cleanly(tmp_path: Path) -> None:
    """Damaged entries and unreadable source metadata raise the module error, not a traceback."""
    root = _repository(tmp_path)
    data = bytearray(RELEASE_ZIP.build_archive(root))
    with zipfile.ZipFile(io.BytesIO(bytes(data))) as archive:
        info = archive.getinfo("manifest.json")
    data[info.header_offset + 30 + len(info.filename)] ^= 0xFF
    with pytest.raises(RELEASE_ZIP.ReleaseZipError):
        RELEASE_ZIP.verify_archive(root, bytes(data))

    (root / "custom_components" / "fmi" / "manifest.json").write_text("{", encoding="utf-8")
    broken_manifest = _rewrite(RELEASE_ZIP.build_archive(root), {"manifest.json": b"{"})
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="cannot be verified"):
        RELEASE_ZIP.verify_archive(root, broken_manifest)

    root = _repository(tmp_path / "binary-version")
    (root / ".version").write_bytes(b"\xff\xfe")
    with pytest.raises(RELEASE_ZIP.ReleaseZipError, match="cannot be verified"):
        RELEASE_ZIP.verify_archive(root, RELEASE_ZIP.build_archive(root))


def test_cli_builds_checks_and_reports_failures(tmp_path: Path) -> None:
    """The Make target's command writes a verified asset and fails closed."""
    root = _repository(tmp_path)
    output = tmp_path / "out" / "fmi.zip"
    built = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "build", "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    assert built.stdout.startswith("fmi.zip ")
    assert output.read_bytes() == RELEASE_ZIP.build_archive(root)

    checked = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "check", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert checked.returncode == 0, checked.stderr

    (root / ".version").write_text("99.0.0\n", encoding="utf-8")
    failed = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "check", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert failed.returncode == 1
    assert "release zip error:" in failed.stderr


def test_extracted_asset_imports_as_the_installed_integration(tmp_path: Path) -> None:
    """Extract the asset where Marketplace does and import it from an empty config."""
    installed = tmp_path / "config" / "custom_components" / "fmi"
    installed.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(RELEASE_ZIP.build_archive(ROOT))) as archive:
        archive.extractall(installed)
    assert json.loads((installed / "manifest.json").read_text(encoding="utf-8"))["domain"] == "fmi"

    package_name = "fmi_release_zip_smoke"
    spec = importlib.util.spec_from_file_location(
        package_name,
        installed / "__init__.py",
        submodule_search_locations=[str(installed)],
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[package_name] = module
    try:
        spec.loader.exec_module(module)
        assert module.PLATFORMS
    finally:
        for name in tuple(sys.modules):
            if name == package_name or name.startswith(f"{package_name}."):
                del sys.modules[name]
