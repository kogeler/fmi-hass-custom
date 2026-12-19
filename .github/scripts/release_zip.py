# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Build and verify the reproducible fmi.zip release asset (CIR-011)."""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import zipfile
import zlib
from pathlib import Path, PurePosixPath

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
DOMAIN = "fmi"
ASSET_NAME = f"{DOMAIN}.zip"
# The earliest timestamp a ZIP entry can carry; fixed so rebuilds are byte-identical.
FIXED_DATE_TIME = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644
GENERATED_DIRECTORIES = frozenset({"__pycache__"})
GENERATED_NAMES = frozenset({".DS_Store"})
GENERATED_SUFFIXES = (".pyc", ".pyo")


class ReleaseZipError(ValueError):
    """Raised when the release asset violates the distribution contract."""


def _is_generated(relative: PurePosixPath) -> bool:
    """Return whether a path is an interpreter or editor by-product, never shipped."""
    return (
        any(part in GENERATED_DIRECTORIES for part in relative.parts[:-1])
        or relative.name in GENERATED_NAMES
        or relative.name.endswith(GENERATED_SUFFIXES)
    )


def _is_development(relative: PurePosixPath) -> bool:
    """Return whether a path looks like a test, which must not live in the integration."""
    name = relative.name
    return (
        "tests" in relative.parts[:-1]
        or name == "conftest.py"
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


def _integration(root: Path) -> Path:
    """Return the distributed integration directory."""
    return root / "custom_components" / DOMAIN


def payload_files(root: Path) -> dict[str, bytes]:
    """Return the sorted release payload keyed by its path below the zip root."""
    integration = _integration(root)
    if not (integration / "manifest.json").is_file():
        raise ReleaseZipError(f"{integration} has no manifest.json")
    files: dict[str, bytes] = {}
    for path in sorted(integration.rglob("*")):
        relative = PurePosixPath(path.relative_to(integration).as_posix())
        if _is_generated(relative):
            continue
        if path.is_symlink():
            raise ReleaseZipError(f"symbolic links are not distributable: {relative}")
        if not path.is_file():
            continue
        if _is_development(relative):
            raise ReleaseZipError(
                f"test file in the integration would be dropped or shipped: {relative}; "
                "move it out of custom_components/fmi or rename it"
            )
        files[str(relative)] = path.read_bytes()
    return dict(sorted(files.items()))


def build_archive(root: Path) -> bytes:
    """Build the asset bytes with sorted entries, fixed times, and fixed modes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in payload_files(root).items():
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FILE_MODE << 16
            archive.writestr(info, content, compresslevel=9)
    return buffer.getvalue()


def _source_tree(integration: Path) -> set[str]:
    """List shipped source paths with a traversal independent of payload_files."""
    found: set[str] = set()
    for directory, subdirectories, filenames in os.walk(integration):
        subdirectories[:] = [name for name in subdirectories if name not in GENERATED_DIRECTORIES]
        base = Path(directory)
        for filename in filenames:
            relative = PurePosixPath((base / filename).relative_to(integration).as_posix())
            if not _is_generated(relative):
                found.add(str(relative))
    return found


def _verify_archive(root: Path, data: bytes) -> str:
    """Verify an asset; callers translate library errors into ReleaseZipError."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if names != sorted(names) or len(names) != len(set(names)):
            raise ReleaseZipError("archive entries must be unique and sorted")
        for name in names:
            path = PurePosixPath(name)
            if (
                not path.parts
                or name.endswith("/")
                or path.is_absolute()
                or str(path) != name
                or ".." in path.parts
            ):
                raise ReleaseZipError(f"unsafe or directory archive entry: {name!r}")
            if path.parts[0] == "custom_components":
                raise ReleaseZipError(f"payload must sit at the archive root: {name}")
            if _is_generated(path) or _is_development(path):
                raise ReleaseZipError(f"development-only file in archive: {name}")
        if "manifest.json" not in names:
            raise ReleaseZipError("manifest.json is not at the archive root")

        integration = _integration(root)
        if set(names) != _source_tree(integration):
            raise ReleaseZipError("archive entries differ from the integration files")
        for name in names:
            if archive.read(name) != (integration / name).read_bytes():
                raise ReleaseZipError(f"archive content differs from source: {name}")

        manifest = json.loads(archive.read("manifest.json"))
    if not isinstance(manifest, dict) or manifest.get("domain") != DOMAIN:
        raise ReleaseZipError(f"archive manifest.json must declare domain {DOMAIN!r}")
    version = (root / ".version").read_text(encoding="utf-8").strip()
    if manifest.get("version") != version:
        raise ReleaseZipError(
            f"archive manifest version {manifest.get('version')!r} does not match "
            f".version {version}"
        )
    if build_archive(root) != data:
        raise ReleaseZipError("archive is not the reproducible build of this tree")
    return version


def verify_archive(root: Path, data: bytes) -> str:
    """Verify an asset against the source tree and return its release version."""
    try:
        return _verify_archive(root, data)
    except ReleaseZipError:
        raise
    except zipfile.BadZipFile as err:
        raise ReleaseZipError(f"{ASSET_NAME} is not a readable ZIP archive: {err}") from err
    except (zipfile.LargeZipFile, zlib.error, EOFError, KeyError, ValueError) as err:
        raise ReleaseZipError(f"{ASSET_NAME} cannot be verified: {err}") from err


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="write and verify the release asset")
    build.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("check", help="verify an existing release asset")
    check.add_argument("archive", type=Path)
    return parser


def main() -> int:
    """Run the CLI and return a process exit status."""
    args = _build_parser().parse_args()
    root = args.root.resolve()
    try:
        if args.command == "build":
            data = build_archive(root)
            version = verify_archive(root, data)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(data)
        else:
            version = verify_archive(root, args.archive.read_bytes())
    except (OSError, ReleaseZipError) as err:
        print(f"release zip error: {err}", file=sys.stderr)
        return 1
    print(f"{ASSET_NAME} {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
