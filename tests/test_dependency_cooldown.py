# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Regression tests for the dependency release-age cooldown (DEP-009)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "dependency_cooldown.py"
SPEC = importlib.util.spec_from_file_location("fmi_dependency_cooldown", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
COOLDOWN = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = COOLDOWN
SPEC.loader.exec_module(COOLDOWN)

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
BASE_URL = "https://base.test/"


def _days_ago(days: int) -> str:
    return (NOW - timedelta(days=days)).isoformat().replace("+00:00", "Z")


def _files(days: int, *, yanked: bool = False) -> list[dict[str, Any]]:
    return [{"upload_time_iso_8601": _days_ago(days), "yanked": yanked}]


class FakeIndex:
    """Serve PyPI, OSV, and base-branch files from memory."""

    def __init__(
        self,
        releases: dict[str, dict[str, list[dict[str, Any]]]],
        *,
        requires: dict[str, list[str]] | None = None,
        advisories: dict[str, list[str]] | None = None,
        base: dict[str, str] | None = None,
    ) -> None:
        self.releases = releases
        self.requires = requires or {}
        self.advisories = advisories or {}
        self.base = base or {}

    def __call__(self, url: str, data: bytes | None) -> bytes:
        if url == COOLDOWN.OSV_QUERY_URL:
            assert data is not None
            query = json.loads(data)
            key = f"{query['package']['name']}=={query['version']}"
            return json.dumps(
                {"vulns": [{"id": item} for item in self.advisories.get(key, [])]}
            ).encode()
        if url.startswith(BASE_URL):
            path = url.removeprefix(BASE_URL)
            if path not in self.base:
                raise COOLDOWN.urllib.error.HTTPError(url, 404, "Not Found", Message(), None)
            return self.base[path].encode()
        parts = url.removeprefix(f"{COOLDOWN.PYPI_URL}/").split("/")
        if len(parts) == 3:
            name, version, _ = parts
            return json.dumps(
                {"info": {"requires_dist": self.requires.get(f"{name}=={version}", [])}}
            ).encode()
        name, _ = parts
        return json.dumps({"releases": self.releases[name]}).encode()


def _lock(pins: dict[str, str]) -> str:
    digest = "0" * 64
    return "".join(
        f"{name}=={version} \\\n    --hash=sha256:{digest}\n" for name, version in pins.items()
    )


def _repository(
    tmp_path: Path,
    *,
    dev: dict[str, str],
    lint: dict[str, str] | None = None,
    runtime: dict[str, str] | None = None,
    bootstrap: dict[str, str] | None = None,
    exceptions: list[dict[str, str]] | None = None,
) -> tuple[Path, dict[str, str]]:
    """Write a minimal repository and return it with its file contents."""
    runtime = runtime or {}
    lint = lint or {}
    bootstrap = bootstrap or {}
    files = {
        COOLDOWN.EXCEPTIONS: json.dumps({"exceptions": exceptions or []}),
        "pyproject.toml": (
            "[project]\nname = 'x'\nversion = '0'\n"
            f"dependencies = {json.dumps([f'{n}=={v}' for n, v in runtime.items()])}\n"
            "[project.optional-dependencies]\n"
            f"dev = {json.dumps([f'{n}=={v}' for n, v in dev.items()])}\n"
        ),
        "tools/lint/pyproject.toml": (
            "[project]\nname = 'lint'\nversion = '0'\n"
            f"dependencies = {json.dumps([f'{n}=={v}' for n, v in lint.items()])}\n"
        ),
        "requirements.txt": _lock(runtime),
        "requirements-dev.txt": _lock({**runtime, **dev}),
        "requirements-lint.txt": _lock(lint),
        "containers/toolbox/Containerfile": (
            "FROM python AS base\n\nFROM base AS lock\n\nRUN python -m pip install \\\n"
            + "".join(f"        {n}=={v} \\\n" for n, v in bootstrap.items())
            + "\nFROM base AS dev\n"
        ),
    }
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    return tmp_path, files


HA_DEV = {"homeassistant": "2026.12.2", "pytest-homeassistant": "2026.12.2"}
HA_RELEASES = {
    "homeassistant": {"2026.12.2": _files(9)},
    "pytest-homeassistant": {"2026.12.2": _files(9)},
}


def _run(
    tmp_path: Path,
    index: FakeIndex,
    *,
    bundled: dict[str, list[str]] | None = None,
    **repository: Any,
) -> Any:
    root, _ = _repository(tmp_path, **repository)
    components = tmp_path / "components"
    for domain, requirements in (bundled or {}).items():
        (components / domain).mkdir(parents=True)
        (components / domain / "manifest.json").write_text(
            json.dumps({"domain": domain, "requirements": requirements}), encoding="utf-8"
        )
    return COOLDOWN.run(
        root, fetch=index, base_url=BASE_URL, now=NOW, days=10, components=components
    )


def test_new_pin_inside_the_cooldown_is_a_violation(tmp_path: Path) -> None:
    """A release younger than the cooldown cannot enter the repository."""
    index = FakeIndex({**HA_RELEASES, "mypy": {"2.4.0": _files(40), "2.5.0": _files(3)}})
    result = _run(tmp_path, index, dev={**HA_DEV, "mypy": "2.5.0"})

    (finding,) = result.findings
    assert (finding.source, finding.name, finding.version) == (
        "requirements-dev.txt",
        "mypy",
        "2.5.0",
    )
    assert str(finding.eligible.version) == "2.4.0"
    assert result.security_fixes == []


def test_old_releases_and_pins_already_on_the_base_pass(tmp_path: Path) -> None:
    """The cooldown judges only new pins, and releases past it are accepted."""
    _, files = _repository(tmp_path / "base", dev={**HA_DEV, "pip": "26.3.1"})
    index = FakeIndex(
        {
            **HA_RELEASES,
            "pip": {"26.3.1": _files(9)},
            "packaging": {"26.4": _files(26)},
        },
        base=files,
    )
    result = _run(tmp_path / "head", index, dev={**HA_DEV, "pip": "26.3.1", "packaging": "26.4"})

    assert result.findings == []
    assert result.security_fixes == []


def test_hold_never_goes_below_the_base_pin(tmp_path: Path) -> None:
    """A young base pin stays acceptable, so the suggested hold does not downgrade it."""
    _, files = _repository(tmp_path / "base", dev={**HA_DEV, "filelock": "4.4.2"})
    index = FakeIndex(
        {
            **HA_RELEASES,
            "filelock": {"4.4.1": _files(30), "4.4.2": _files(8), "4.7.0": _files(1)},
        },
        base=files,
    )
    result = _run(tmp_path / "head", index, dev={**HA_DEV, "filelock": "4.7.0"})

    (finding,) = result.findings
    assert str(finding.eligible.version) == "4.4.2"


def test_home_assistant_pins_are_exempt(tmp_path: Path) -> None:
    """Versions that Home Assistant or its test helper fix follow the reference release."""
    index = FakeIndex(
        {
            **HA_RELEASES,
            "pytest-xdist": {"3.8.0": _files(2)},
            "habluetooth": {"7.2.1": _files(1)},
        },
        requires={
            "pytest-homeassistant==2026.12.2": [
                "pytest-xdist==3.8.0",
                'habluetooth==7.2.1; extra == "bluetooth"',
            ]
        },
    )
    result = _run(
        tmp_path,
        index,
        dev={**HA_DEV, "pytest-xdist": "3.8.0", "habluetooth": "7.2.1"},
    )

    assert [finding.name for finding in result.findings] == ["habluetooth"]


def test_security_fix_inside_the_cooldown_is_accepted(tmp_path: Path) -> None:
    """A release that removes an advisory of the newest older release is not held back."""
    index = FakeIndex(
        {**HA_RELEASES, "filelock": {"3.20.0": _files(30), "3.20.1": _files(2)}},
        advisories={"filelock==3.20.0": ["GHSA-1", "GHSA-2"], "filelock==3.20.1": ["GHSA-2"]},
    )
    result = _run(tmp_path, index, dev={**HA_DEV, "filelock": "3.20.1"})

    assert result.findings == []
    (fix,) = result.security_fixes
    assert fix.fixes == frozenset({"GHSA-1"})


def test_release_without_a_fixed_advisory_stays_inside_the_cooldown(tmp_path: Path) -> None:
    """Advisories that the new release still has do not make it a security fix."""
    index = FakeIndex(
        {**HA_RELEASES, "filelock": {"3.20.0": _files(30), "3.20.1": _files(2)}},
        advisories={"filelock==3.20.0": ["GHSA-2"], "filelock==3.20.1": ["GHSA-2", "GHSA-3"]},
    )
    result = _run(tmp_path, index, dev={**HA_DEV, "filelock": "3.20.1"})

    assert [finding.name for finding in result.findings] == ["filelock"]
    assert result.security_fixes == []


def test_reviewed_security_fix_without_an_advisory_is_accepted(tmp_path: Path) -> None:
    """An exact reviewed exception admits a security fix that OSV does not know yet."""
    index = FakeIndex({**HA_RELEASES, "pip-licenses": {"6.0.1": _files(20), "6.0.2": _files(7)}})
    reason = "Security fix for path traversal"
    result = _run(
        tmp_path,
        index,
        dev={**HA_DEV, "pip-licenses": "6.0.2"},
        exceptions=[{"package": "pip-licenses", "version": "6.0.2", "reason": reason}],
    )

    assert result.findings == []
    (fix,) = result.security_fixes
    assert fix.fixes == frozenset({reason})
    assert result.stale_exceptions == []


def test_unused_exceptions_are_stale_and_malformed_ones_fail(tmp_path: Path) -> None:
    """Exceptions expire once the pin is on the base or past the cooldown."""
    index = FakeIndex({**HA_RELEASES, "pip-licenses": {"6.0.2": _files(12)}})
    result = _run(
        tmp_path / "stale",
        index,
        dev={**HA_DEV, "pip-licenses": "6.0.2"},
        exceptions=[{"package": "pip-licenses", "version": "6.0.2", "reason": "fix"}],
    )
    assert result.stale_exceptions == ["pip-licenses==6.0.2"]
    assert COOLDOWN._report(result, 10) == 1

    with pytest.raises(COOLDOWN.CooldownError, match="exactly package, version, and reason"):
        _run(
            tmp_path / "malformed",
            index,
            dev=HA_DEV,
            exceptions=[{"package": "pip-licenses", "version": "6.0.2"}],
        )


def test_bootstrap_and_lint_pins_are_judged_and_reported(tmp_path: Path) -> None:
    """Resolver bootstrap and Ruff pins follow the same rule as the locks."""
    index = FakeIndex(
        {
            **HA_RELEASES,
            "ruff": {"0.16.1": _files(60), "0.17.0": _files(20), "0.17.8": _files(2)},
            "wheel": {"0.48.0": _files(90), "0.49.0": _files(1)},
            "fmi-weather-client": {"1.0.0": _files(200), "1.1.0": _files(30)},
        }
    )
    result = _run(
        tmp_path,
        index,
        dev=HA_DEV,
        runtime={"fmi-weather-client": "1.0.0"},
        lint={"ruff": "0.16.1"},
        bootstrap={"wheel": "0.49.0"},
    )

    assert [(item.source, item.name) for item in result.findings] == [
        ("containers/toolbox/Containerfile", "wheel")
    ]
    assert ("lint", "ruff", "0.16.1", "0.17.0") in result.updates
    assert ("runtime", "fmi-weather-client", "1.0.0", "1.1.0") in result.updates
    assert not [update for update in result.updates if update[1] in HA_DEV]


def test_packages_pinned_by_bundled_integrations_follow_home_assistant(tmp_path: Path) -> None:
    """A runtime package that a bundled integration pins is never offered as an update."""
    index = FakeIndex(
        {**HA_RELEASES, "xmltodict": {"1.0.4": _files(200), "1.1.1": _files(1)}},
    )
    result = _run(
        tmp_path,
        index,
        bundled={"startca": ["xmltodict==1.0.4"], "other": ["not a requirement ==="]},
        dev={**HA_DEV, "xmltodict": "1.1.1"},
        runtime={"xmltodict": "1.0.4"},
    )

    assert result.findings == []
    assert not [update for update in result.updates if update[1] == "xmltodict"]


def test_installed_home_assistant_must_match_the_lock() -> None:
    """A stale toolbox cannot supply the bundled integration pins of another release."""
    with pytest.raises(COOLDOWN.CooldownError, match="does not match the locked 0.0.1"):
        COOLDOWN.installed_components("0.0.1")
    components = COOLDOWN.installed_components(COOLDOWN.importlib.metadata.version("homeassistant"))
    assert COOLDOWN.bundled_integration_pins(components)


def test_prereleases_and_yanked_releases_are_never_eligible() -> None:
    """Only final, available releases count as the newest eligible version."""
    index = COOLDOWN.Index(
        FakeIndex(
            {
                "tool": {
                    "1.0.0": _files(40),
                    "1.1.0": _files(30, yanked=True),
                    "1.2.0rc1": _files(20),
                    "1.2.0": _files(1),
                }
            }
        )
    )
    releases = index.releases("tool")
    eligible = COOLDOWN.newest_eligible(releases, NOW - timedelta(days=10))
    assert str(eligible.version) == "1.0.0"
    assert sorted(str(release.version) for release in releases) == ["1.0.0", "1.2.0"]


def test_report_exit_status_and_hold_command(capsys: pytest.CaptureFixture[str]) -> None:
    """Violations fail with a hold command; accepted fixes and updates only inform."""
    eligible = COOLDOWN.Release(COOLDOWN.Version("1.0.0"), NOW - timedelta(days=30))
    violation = COOLDOWN.Finding(
        "requirements-dev.txt", "astroid", "4.1.0", NOW - timedelta(days=2), eligible
    )
    fix = COOLDOWN.Finding(
        "requirements-dev.txt", "filelock", "3.20.1", NOW, eligible, frozenset({"GHSA-1"})
    )
    result = COOLDOWN.Result([violation], [fix], [("development", "mypy", "2.4.0", "2.4.1")])

    assert COOLDOWN._report(result, 10) == 1
    output = capsys.readouterr()
    assert "update available: development mypy 2.4.0 -> 2.4.1" in output.out
    assert "security fix accepted inside the cooldown" in output.out
    assert "cooldown violation: requirements-dev.txt astroid==4.1.0" in output.err
    assert '--upgrade-package=astroid==1.0.0"' in output.err

    assert COOLDOWN._report(COOLDOWN.Result([], [fix], []), 10) == 0


def test_make_target_runs_the_online_cooldown_check() -> None:
    """The cooldown check uses the supported online toolbox contour."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "COOLDOWN_DAYS ?= 10\n" in makefile
    target = makefile.split("\ndependency-cooldown: toolbox-image\n", maxsplit=1)[1]
    assert target.startswith(
        "\t$(BOX_RUN_ONLINE) python .github/scripts/dependency_cooldown.py --days $(COOLDOWN_DAYS)"
    )
    assert not (ROOT / ".github" / "dependabot.yml").exists()
