# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Enforce the release-age cooldown for project-owned Python dependencies (DEP-009).

Every pinned Python version that is not fixed by Home Assistant, its bundled integrations, or its
test helper must have been published at least the cooldown period ago when it enters the
repository. A security fix is exempt: a newer pin is accepted when the newest release outside the
cooldown has an OSV advisory that the pin no longer has, or when the exact pin is a reviewed entry
in the exceptions file. Exceptions that no longer match a new pin inside the cooldown are stale and
fail. Pins already on the published base branch are not judged again. The report also lists
project-owned selections that can move to a newer release past the cooldown.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import re
import sys
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DAYS = 10
DEFAULT_BASE_URL = "https://raw.githubusercontent.com/kogeler/fmi-hass-custom/master/"
PYPI_URL = "https://pypi.org/pypi"
OSV_QUERY_URL = "https://api.osv.dev/v1/query"
HOME_ASSISTANT_ROOTS = ("homeassistant", "pytest-homeassistant")
LOCKS = ("requirements.txt", "requirements-dev.txt", "requirements-lint.txt")
CONTAINERFILE = "containers/toolbox/Containerfile"
LINT_PROJECT = "tools/lint/pyproject.toml"
EXCEPTIONS = ".github/dependency-cooldown-exceptions.json"
LOCK_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)", re.MULTILINE)
BOOTSTRAP_PIN = re.compile(r"^\s+([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+)", re.MULTILINE)


class CooldownError(RuntimeError):
    """Raised when release metadata cannot be read."""


@dataclass(frozen=True)
class Release:
    """A final, non-yanked release and the time its first file was uploaded."""

    version: Version
    uploaded: datetime


@dataclass(frozen=True)
class Finding:
    """A pin that entered the repository before its cooldown ended."""

    source: str
    name: str
    version: str
    uploaded: datetime | None
    eligible: Release | None
    fixes: frozenset[str] = frozenset()


Fetch = Callable[[str, bytes | None], bytes]


class Index:
    """Read release metadata from PyPI and advisories from OSV."""

    def __init__(self, fetch: Fetch) -> None:
        self._fetch = fetch

    def _json(self, url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        try:
            data = json.loads(self._fetch(url, body))
        except (OSError, ValueError) as err:
            raise CooldownError(f"cannot read {url}: {err}") from err
        if not isinstance(data, dict):
            raise CooldownError(f"{url} did not return a JSON object")
        return data

    def advisories(self, name: str, version: str) -> frozenset[str]:
        """Return the OSV advisory IDs that affect one release."""
        data = self._json(
            OSV_QUERY_URL,
            {"package": {"name": name, "ecosystem": "PyPI"}, "version": version},
        )
        vulnerabilities = data.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            raise CooldownError(f"OSV returned malformed advisories for {name}")
        return frozenset(
            str(item["id"]) for item in vulnerabilities if isinstance(item, dict) and "id" in item
        )

    def releases(self, name: str) -> list[Release]:
        """Return the final, non-yanked releases of a project."""
        data = self._json(f"{PYPI_URL}/{name}/json")
        found: list[Release] = []
        releases = data.get("releases")
        if not isinstance(releases, dict):
            raise CooldownError(f"PyPI metadata for {name} has no releases")
        for raw_version, files in releases.items():
            try:
                version = Version(raw_version)
            except InvalidVersion:
                continue
            if version.is_prerelease or not isinstance(files, list) or not files:
                continue
            if all(item.get("yanked") for item in files):
                continue
            uploaded = min(
                datetime.fromisoformat(item["upload_time_iso_8601"].replace("Z", "+00:00"))
                for item in files
            )
            found.append(Release(version, uploaded))
        return found

    def requires_dist(self, name: str, version: str) -> list[str]:
        """Return the declared requirements of one release."""
        info = self._json(f"{PYPI_URL}/{name}/{version}/json").get("info")
        requirements = info.get("requires_dist") if isinstance(info, dict) else None
        return [item for item in requirements or [] if isinstance(item, str)]


def parse_lock(text: str) -> dict[str, str]:
    """Return the exact pins of a generated hash lock."""
    return {canonicalize_name(name): version for name, version in LOCK_PIN.findall(text)}


def parse_bootstrap(text: str) -> dict[str, str]:
    """Return the resolver bootstrap pins from the Containerfile lock stage."""
    if "FROM base AS lock" not in text:
        return {}
    stage = text.split("FROM base AS lock", maxsplit=1)[1].split("\nFROM ", maxsplit=1)[0]
    return {canonicalize_name(name): version for name, version in BOOTSTRAP_PIN.findall(stage)}


def _exact_pins(requirements: Iterable[str]) -> dict[str, str]:
    pins: dict[str, str] = {}
    for item in requirements:
        requirement = Requirement(item)
        (specifier,) = requirement.specifier
        if specifier.operator == "==":
            pins[canonicalize_name(requirement.name)] = specifier.version
    return pins


def direct_selections(root: Path) -> dict[str, dict[str, str]]:
    """Return the exact direct selections of both PEP 621 projects by audience."""
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lint = tomllib.loads((root / LINT_PROJECT).read_text(encoding="utf-8"))["project"]
    return {
        "runtime": _exact_pins(project.get("dependencies", [])),
        "development": _exact_pins(project.get("optional-dependencies", {}).get("dev", [])),
        "lint": _exact_pins(lint.get("dependencies", [])),
    }


def home_assistant_pins(index: Index, development_lock: dict[str, str]) -> set[str]:
    """Return the packages whose versions Home Assistant or its test helper fix exactly."""
    pinned = set(HOME_ASSISTANT_ROOTS)
    for root in HOME_ASSISTANT_ROOTS:
        version = development_lock.get(root)
        if version is None:
            raise CooldownError(f"requirements-dev.txt does not pin {root}")
        for item in index.requires_dist(root, version):
            try:
                requirement = Requirement(item)
            except InvalidRequirement:
                continue
            if requirement.marker is not None and "extra" in str(requirement.marker):
                continue
            if any(specifier.operator == "==" for specifier in requirement.specifier):
                pinned.add(canonicalize_name(requirement.name))
    return pinned


def bundled_integration_pins(components: Path) -> set[str]:
    """Return the packages that integrations bundled with Home Assistant pin exactly."""
    pinned: set[str] = set()
    for path in components.glob("*/manifest.json"):
        for item in json.loads(path.read_text(encoding="utf-8")).get("requirements", []):
            try:
                requirement = Requirement(item)
            except InvalidRequirement:
                continue
            if any(specifier.operator == "==" for specifier in requirement.specifier):
                pinned.add(canonicalize_name(requirement.name))
    return pinned


def installed_components(expected_version: str) -> Path:
    """Return the bundled integrations of the installed reference Home Assistant."""
    try:
        installed = importlib.metadata.version("homeassistant")
        spec = importlib.util.find_spec("homeassistant")
    except importlib.metadata.PackageNotFoundError as err:
        raise CooldownError("Home Assistant is not installed in this environment") from err
    if installed != expected_version or spec is None or spec.origin is None:
        raise CooldownError(
            f"installed Home Assistant {installed} does not match the locked {expected_version}; "
            "rebuild the toolbox"
        )
    return Path(spec.origin).parent / "components"


def newest_eligible(releases: Iterable[Release], cutoff: datetime) -> Release | None:
    """Return the newest release published before the cutoff."""
    eligible = [release for release in releases if release.uploaded <= cutoff]
    return max(eligible, key=lambda release: release.version, default=None)


def _release_map(index: Index, names: Iterable[str]) -> dict[str, list[Release]]:
    ordered = sorted(set(names))
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(ordered, pool.map(index.releases, ordered), strict=True))


@dataclass(frozen=True)
class Result:
    """Cooldown violations, accepted security fixes, and possible selection updates."""

    findings: list[Finding]
    security_fixes: list[Finding]
    updates: list[tuple[str, str, str, str]]
    stale_exceptions: list[str] = field(default_factory=list)


def load_exceptions(path: Path) -> dict[tuple[str, str], str]:
    """Load reviewed security fixes that may enter before the cooldown ends."""
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise CooldownError(f"cannot read {path.name}: {err}") from err
    entries = config.get("exceptions") if isinstance(config, dict) else None
    if not isinstance(entries, list):
        raise CooldownError(f"{path.name} must contain an exceptions list")
    reviewed: dict[tuple[str, str], str] = {}
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"package", "version", "reason"}
            or not all(isinstance(entry[key], str) and entry[key] for key in entry)
        ):
            raise CooldownError(f"{path.name} entries need exactly package, version, and reason")
        reviewed[(canonicalize_name(entry["package"]), entry["version"])] = entry["reason"]
    return reviewed


def evaluate(
    *,
    current: dict[str, dict[str, str]],
    base: dict[str, dict[str, str]],
    selections: dict[str, dict[str, str]],
    exempt: set[str],
    releases: dict[str, list[Release]],
    advisories: Callable[[str, str], frozenset[str]],
    cutoff: datetime,
    reviewed: dict[tuple[str, str], str] | None = None,
) -> Result:
    """Judge new pins against the cutoff and list selections that can move forward."""
    reviewed = reviewed or {}
    used: set[tuple[str, str]] = set()
    findings: list[Finding] = []
    security_fixes: list[Finding] = []
    for source, pins in current.items():
        for name, version in sorted(pins.items()):
            if name in exempt or base.get(source, {}).get(name) == version:
                continue
            known = {str(release.version): release for release in releases.get(name, [])}
            release = known.get(str(Version(version)))
            if release is not None and release.uploaded <= cutoff:
                continue
            eligible = newest_eligible(releases.get(name, []), cutoff)
            # The base pin is already accepted, so a hold never goes below it.
            base_version = base.get(source, {}).get(name)
            base_release = None if base_version is None else known.get(str(Version(base_version)))
            if base_release is not None and (
                eligible is None or base_release.version > eligible.version
            ):
                eligible = base_release
            fixes: frozenset[str] = frozenset()
            if (name, version) in reviewed:
                used.add((name, version))
                fixes = frozenset({reviewed[(name, version)]})
            elif release is not None and eligible is not None:
                fixes = advisories(name, str(eligible.version)) - advisories(name, version)
            finding = Finding(
                source,
                name,
                version,
                None if release is None else release.uploaded,
                eligible,
                fixes,
            )
            (security_fixes if fixes else findings).append(finding)

    updates: list[tuple[str, str, str, str]] = []
    for audience, pins in selections.items():
        for name, version in sorted(pins.items()):
            if name in exempt:
                continue
            eligible = newest_eligible(releases.get(name, []), cutoff)
            if eligible is not None and eligible.version > Version(version):
                updates.append((audience, name, version, str(eligible.version)))
    stale = sorted(f"{name}=={version}" for name, version in set(reviewed) - used)
    return Result(findings, security_fixes, updates, stale)


def _read_base(fetch: Fetch, base_url: str, path: str) -> str:
    try:
        return fetch(base_url + path, None).decode("utf-8")
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return ""
        raise CooldownError(f"cannot read base {path}: {err}") from err
    except OSError as err:
        raise CooldownError(f"cannot read base {path}: {err}") from err


def run(
    root: Path,
    *,
    fetch: Fetch,
    base_url: str,
    now: datetime,
    days: int,
    components: Path | None = None,
) -> Result:
    """Collect pins, read release metadata, and evaluate the cooldown."""
    cutoff = now - timedelta(days=days)
    current = {path: parse_lock((root / path).read_text(encoding="utf-8")) for path in LOCKS}
    current[CONTAINERFILE] = parse_bootstrap((root / CONTAINERFILE).read_text(encoding="utf-8"))
    base = {path: parse_lock(_read_base(fetch, base_url, path)) for path in LOCKS}
    base[CONTAINERFILE] = parse_bootstrap(_read_base(fetch, base_url, CONTAINERFILE))
    selections = direct_selections(root)
    selections["bootstrap"] = current[CONTAINERFILE]

    reviewed = load_exceptions(root / EXCEPTIONS)
    index = Index(fetch)
    development = current["requirements-dev.txt"]
    exempt = home_assistant_pins(index, development)
    if components is None:
        components = installed_components(development["homeassistant"])
    exempt |= bundled_integration_pins(components)
    names = {name for pins in (*current.values(), *selections.values()) for name in pins}
    releases = _release_map(index, names - exempt)
    return evaluate(
        current=current,
        base=base,
        selections=selections,
        exempt=exempt,
        releases=releases,
        advisories=index.advisories,
        cutoff=cutoff,
        reviewed=reviewed,
    )


def _fetch(url: str, data: bytes | None) -> bytes:
    headers = {"User-Agent": "dependency-cooldown"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:  # nosec B310
        body: bytes = response.read()
        return body


def _report(result: Result, days: int) -> int:
    for audience, name, current, newest in result.updates:
        note = " (runtime: release-bearing, update deliberately)" if audience == "runtime" else ""
        print(f"update available: {audience} {name} {current} -> {newest}{note}")
    for finding in result.security_fixes:
        print(
            f"security fix accepted inside the cooldown: {finding.source} "
            f"{finding.name}=={finding.version} fixes {', '.join(sorted(finding.fixes))}"
        )
    for stale in result.stale_exceptions:
        print(
            f"stale cooldown exception: {stale} is no longer a new pin inside the cooldown; "
            f"remove it from {EXCEPTIONS}",
            file=sys.stderr,
        )
    if not result.findings:
        if result.stale_exceptions:
            return 1
        print(f"Dependency cooldown satisfied: no new pin is younger than {days} days")
        return 0
    holds: list[str] = []
    for finding in result.findings:
        age = "unknown upload" if finding.uploaded is None else f"uploaded {finding.uploaded:%F}"
        newest = "none" if finding.eligible is None else str(finding.eligible.version)
        print(
            f"cooldown violation: {finding.source} {finding.name}=={finding.version} "
            f"({age}); newest eligible: {newest}",
            file=sys.stderr,
        )
        if finding.eligible is not None and finding.source in LOCKS:
            holds.append(f"--upgrade-package={finding.name}=={finding.eligible.version}")
    if holds:
        print(
            'Hold the pins with: make lock LOCK_UPGRADE="' + " ".join(sorted(set(holds))) + '"',
            file=sys.stderr,
        )
    return 1


def main() -> int:
    """Run the cooldown check and return a process exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()
    try:
        result = run(
            args.root.resolve(),
            fetch=_fetch,
            base_url=args.base_url,
            now=datetime.now(UTC),
            days=args.days,
        )
    except CooldownError as err:
        print(f"dependency cooldown error: {err}", file=sys.stderr)
        return 2
    return _report(result, args.days)


if __name__ == "__main__":
    raise SystemExit(main())
