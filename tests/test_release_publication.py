# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Regression tests for release and test-build publication (CIR-006, CIR-012)."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import homeassistant

ROOT = Path(__file__).parents[1]
HARNESS = ROOT / "tests" / "helpers" / "release_publication_harness.js"
TARGET = "a" * 40
OTHER = "b" * 40
ASSET = b"PK\x05\x06" + b"\x00" * 18
DIGEST = f"sha256:{hashlib.sha256(ASSET).hexdigest()}"
ZIP_HACS = json.dumps({"name": "FMI Weather", "zip_release": True, "filename": "fmi.zip"})


def _run(
    call: str,
    *,
    state: dict[str, Any] | None = None,
    args: dict[str, Any] | None = None,
    context: dict[str, Any] | None = None,
    faults: dict[str, str] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Run one module export against the in-memory GitHub repository."""
    scenario = {
        "call": call,
        "state": state or {},
        "args": args or {},
        "context": context or {},
        "faults": faults or {},
        **extra,
    }
    completed = subprocess.run(
        ["node", str(HARNESS)],
        input=json.dumps(scenario),
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def _asset() -> dict[str, str]:
    return {"name": "fmi.zip", "base64": base64.b64encode(ASSET).decode()}


def _release(**overrides: Any) -> dict[str, Any]:
    return {
        "tag": "1.4.1",
        "name": "1.4.1",
        "body": "Notes",
        "target": TARGET,
        "prerelease": False,
        **overrides,
    }


def _uploaded(asset_id: int = 1, **overrides: Any) -> dict[str, Any]:
    return {
        "id": asset_id,
        "name": "fmi.zip",
        "size": len(ASSET),
        "state": "uploaded",
        "digest": DIGEST,
        **overrides,
    }


def _stored(release_id: int, tag: str, **overrides: Any) -> dict[str, Any]:
    return {
        "id": release_id,
        "tag_name": tag,
        "target_commitish": TARGET,
        "name": tag,
        "body": "Notes",
        "draft": False,
        "prerelease": False,
        "assets": [],
        **overrides,
    }


WRITES = {
    "createRelease",
    "updateRelease",
    "deleteRelease",
    "uploadReleaseAsset",
    "deleteReleaseAsset",
    "deleteRef",
}


def test_publication_attaches_the_verified_asset_to_a_draft_before_publishing() -> None:
    """Nothing is installable until the draft carries the verified asset."""
    outcome = _run("publishRelease", args={"release": _release(), "asset": _asset()})

    assert outcome["ok"], outcome["error"]
    calls = outcome["calls"]
    assert calls.index("createRelease") < calls.index("uploadReleaseAsset")
    assert calls.index("uploadReleaseAsset") < calls.index("updateRelease")
    (release,) = outcome["state"]["releases"]
    assert release["draft"] is False
    assert release["prerelease"] is False
    assert [asset["state"] for asset in release["assets"]] == ["uploaded"]
    assert release["assets"][0]["digest"] == DIGEST
    assert outcome["state"]["tags"] == {"1.4.1": TARGET}


def test_failed_upload_leaves_only_an_unpublished_draft() -> None:
    """A failed upload publishes nothing that Marketplace or HACS could install."""
    for fault in ("error", "starter"):
        outcome = _run(
            "publishRelease",
            args={"release": _release(), "asset": _asset()},
            faults={"upload": fault},
        )
        assert not outcome["ok"]
        (release,) = outcome["state"]["releases"]
        assert release["draft"] is True
        assert outcome["state"]["tags"] == {}


def test_rerun_repairs_a_broken_draft_and_retargets_it() -> None:
    """A rerun deletes interrupted uploads and duplicate drafts, then publishes once."""
    state = {
        "releases": [
            _stored(
                7,
                "1.4.1",
                draft=True,
                target_commitish=OTHER,
                assets=[_uploaded(70, state="starter", size=3)],
            ),
            _stored(8, "1.4.1", draft=True),
        ]
    }
    outcome = _run("publishRelease", state=state, args={"release": _release(), "asset": _asset()})

    assert outcome["ok"], outcome["error"]
    (release,) = outcome["state"]["releases"]
    assert release["id"] == 7
    assert release["draft"] is False
    assert release["target_commitish"] == TARGET
    assert [asset["state"] for asset in release["assets"]] == ["uploaded"]
    assert "deleteReleaseAsset" in outcome["calls"]
    assert "createRelease" not in outcome["calls"]
    assert outcome["state"]["tags"] == {"1.4.1": TARGET}


def test_matching_publication_is_a_read_only_no_op() -> None:
    """Rerunning a completed publication changes nothing."""
    state = {
        "releases": [_stored(7, "1.4.1", assets=[_uploaded()])],
        "tags": {"1.4.1": TARGET},
    }
    outcome = _run("publishRelease", state=state, args={"release": _release(), "asset": _asset()})

    assert outcome["ok"], outcome["error"]
    assert WRITES.isdisjoint(outcome["calls"])


def test_published_release_is_never_modified_on_conflict() -> None:
    """Missing or different assets, moved tags, and changed notes fail without writes."""
    conflicts: list[dict[str, Any]] = [
        {"releases": [_stored(7, "1.4.1")], "tags": {"1.4.1": TARGET}},
        {
            "releases": [_stored(7, "1.4.1", assets=[_uploaded(digest="sha256:" + "0" * 64)])],
            "tags": {"1.4.1": TARGET},
        },
        {
            "releases": [_stored(7, "1.4.1", body="Other", assets=[_uploaded()])],
            "tags": {"1.4.1": TARGET},
        },
        {"tags": {"1.4.1": OTHER}},
    ]
    for state in conflicts:
        outcome = _run(
            "publishRelease", state=state, args={"release": _release(), "asset": _asset()}
        )
        assert not outcome["ok"]
        assert WRITES.isdisjoint(outcome["calls"]), outcome["calls"]


def _release_state(state: dict[str, Any]) -> dict[str, Any]:
    return _run(
        "releaseRequired",
        state={"contents": {f"{TARGET}:.version": "1.4.1\n"}, **state},
        args={"expectedRepository": "kogeler/fmi-hass-custom"},
        context={"sha": TARGET},
    )


def test_release_state_runs_gates_until_a_complete_publication_exists() -> None:
    """Missing and draft-only releases publish; complete ones skip."""
    assert _release_state({})["result"] is True
    assert _release_state({"releases": [_stored(7, "1.4.1", draft=True)]})["result"] is True

    complete = _release_state(
        {
            "releases": [_stored(7, "1.4.1", assets=[_uploaded()])],
            "tags": {"1.4.1": TARGET},
            "contents": {
                f"{TARGET}:.version": "1.4.1\n",
                f"{TARGET}:hacs.json": ZIP_HACS,
            },
        }
    )
    assert complete["ok"], complete["error"]
    assert complete["result"] is False


def test_release_state_fails_for_a_published_release_without_its_asset() -> None:
    """A published zip release without a usable asset is reported, not skipped."""
    for assets in ([], [_uploaded(state="starter")]):
        outcome = _release_state(
            {
                "releases": [_stored(7, "1.4.1", assets=assets)],
                "tags": {"1.4.1": TARGET},
                "contents": {
                    f"{TARGET}:.version": "1.4.1\n",
                    f"{TARGET}:hacs.json": ZIP_HACS,
                },
            }
        )
        assert not outcome["ok"]
        assert "lacks a usable fmi.zip" in outcome["error"]


def test_release_state_accepts_a_release_whose_tag_installs_from_the_tree() -> None:
    """Releases published before zip_release keep installing from their tagged tree."""
    outcome = _release_state(
        {
            "releases": [_stored(7, "1.4.1")],
            "tags": {"1.4.1": TARGET},
            "contents": {
                f"{TARGET}:.version": "1.4.1\n",
                f"{TARGET}:hacs.json": json.dumps({"name": "FMI Weather"}),
            },
        }
    )
    assert outcome["ok"], outcome["error"]
    assert outcome["result"] is False


def _local_inputs(tmp_path: Path) -> dict[str, str]:
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "fmi.zip").write_bytes(ASSET)
    (tmp_path / ".version").write_text("1.4.1\n", encoding="utf-8")
    (tmp_path / "hacs.json").write_text(ZIP_HACS, encoding="utf-8")
    (tmp_path / "notes.md").write_text("Notes", encoding="utf-8")
    return {
        "EXPECTED_REPOSITORY": "kogeler/fmi-hass-custom",
        "VERSION_PATH": str(tmp_path / ".version"),
        "HACS_PATH": str(tmp_path / "hacs.json"),
        "ARTIFACTS_PATH": str(artifacts),
        "RELEASE_NOTES_PATH": str(tmp_path / "notes.md"),
        "TARGET_SHA": TARGET,
    }


def _test_build(release_id: int, tag: str, pull: int, **overrides: Any) -> dict[str, Any]:
    return _stored(
        release_id,
        tag,
        name=f"{tag} (PR #{pull})",
        body=f"Automatic test build\n\n<!-- fmi-pr-test-build:{pull} -->\n",
        prerelease=True,
        assets=[_uploaded(release_id * 10)],
        **overrides,
    )


def test_test_build_publishes_a_pre_release_and_replaces_older_builds(tmp_path: Path) -> None:
    """Only the newest build of the pull request remains; other releases are untouched."""
    state = {
        "releases": [
            _stored(1, "1.4.0", assets=[_uploaded(11)]),
            _test_build(2, "1.4.1-beta.5", 18),
            _test_build(3, "1.4.1-beta.6", 19),
        ],
        "tags": {"1.4.0": OTHER, "1.4.1-beta.5": OTHER, "1.4.1-beta.6": OTHER},
        "pulls": {"18": {"state": "open", "head": {"sha": TARGET}}},
    }
    outcome = _run(
        "publishTestBuild",
        state=state,
        args={"environment": _local_inputs(tmp_path)},
        context={
            "runNumber": 7,
            "payload": {"pull_request": {"number": 18, "head": {"sha": TARGET}}},
        },
    )

    assert outcome["ok"], outcome["error"]
    assert outcome["result"] == "1.4.1-beta.7"
    tags = {release["tag_name"]: release for release in outcome["state"]["releases"]}
    assert set(tags) == {"1.4.0", "1.4.1-beta.6", "1.4.1-beta.7"}
    build = tags["1.4.1-beta.7"]
    assert build["prerelease"] is True
    assert build["draft"] is False
    assert build["name"] == "1.4.1-beta.7 (PR #18)"
    assert "<!-- fmi-pr-test-build:18 -->" in build["body"]
    assert [asset["state"] for asset in build["assets"]] == ["uploaded"]
    assert outcome["state"]["tags"] == {
        "1.4.0": OTHER,
        "1.4.1-beta.6": OTHER,
        "1.4.1-beta.7": TARGET,
    }
    assert any("version: 1.4.1-beta.7" in text for text in outcome["summary"])


def test_superseded_test_build_is_not_published(tmp_path: Path) -> None:
    """A run for an outdated or closed head publishes nothing."""
    environment = _local_inputs(tmp_path)
    for pull in (
        {"state": "open", "head": {"sha": OTHER}},
        {"state": "closed", "head": {"sha": TARGET}},
    ):
        outcome = _run(
            "publishTestBuild",
            state={"pulls": {"18": pull}},
            args={"environment": environment},
            context={
                "runNumber": 7,
                "payload": {"pull_request": {"number": 18, "head": {"sha": TARGET}}},
            },
        )
        assert outcome["ok"], outcome["error"]
        assert outcome["result"] is None
        assert WRITES.isdisjoint(outcome["calls"])


def test_closing_a_pull_request_removes_only_its_test_builds() -> None:
    """Stable releases, other pull requests, and unmarked tags are never removed."""
    state = {
        "releases": [
            _stored(1, "1.4.0", body="<!-- fmi-pr-test-build:18 -->"),
            _test_build(2, "1.4.1-beta.5", 18),
            _test_build(3, "1.4.1-beta.6", 18, draft=True),
            _test_build(4, "1.4.1-beta.8", 19),
            _test_build(5, "1.4.1-rc.1", 18),
        ],
        "tags": {"1.4.0": OTHER, "1.4.1-beta.5": OTHER, "1.4.1-beta.8": OTHER},
    }
    outcome = _run(
        "removePullTestBuilds",
        state=state,
        args={"environment": {"EXPECTED_REPOSITORY": "kogeler/fmi-hass-custom"}},
        context={"payload": {"pull_request": {"number": 18}}},
    )

    assert outcome["ok"], outcome["error"]
    assert sorted(outcome["result"]) == ["1.4.1-beta.5", "1.4.1-beta.6"]
    remaining = {release["tag_name"] for release in outcome["state"]["releases"]}
    assert remaining == {"1.4.0", "1.4.1-beta.8", "1.4.1-rc.1"}
    assert outcome["state"]["tags"] == {"1.4.0": OTHER, "1.4.1-beta.8": OTHER}


def test_stable_publication_removes_leftover_test_builds_of_its_version(tmp_path: Path) -> None:
    """The stable release cleans up test builds of the same version only."""
    state = {
        "releases": [
            _test_build(2, "1.4.1-beta.5", 18),
            _test_build(3, "1.5.0-beta.9", 20),
        ],
        "tags": {"1.4.1-beta.5": OTHER, "1.5.0-beta.9": OTHER},
    }
    outcome = _run("publishStable", state=state, args={"environment": _local_inputs(tmp_path)})

    assert outcome["ok"], outcome["error"]
    remaining = {release["tag_name"] for release in outcome["state"]["releases"]}
    assert remaining == {"1.4.1", "1.5.0-beta.9"}
    assert outcome["state"]["tags"] == {"1.4.1": TARGET, "1.5.0-beta.9": OTHER}


def test_publication_refuses_another_repository(tmp_path: Path) -> None:
    """A copied workflow cannot publish elsewhere."""
    outcome = _run(
        "publishStable",
        args={"environment": _local_inputs(tmp_path)},
        context={"repo": {"owner": "someone", "repo": "fork"}},
    )
    assert not outcome["ok"]
    assert "unexpected repository someone/fork" in outcome["error"]
    assert WRITES.isdisjoint(outcome["calls"])


def test_marketplace_orders_test_builds_below_their_stable_release() -> None:
    """Marketplace offers the stable release over an installed test build of it."""
    source = Path(homeassistant.__file__).parent / "components/marketplace/utils/version.py"
    spec = importlib.util.spec_from_file_location("fmi_marketplace_version", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.is_newer_version("1.4.1", "1.4.1-beta.7") is True
    assert module.is_newer_version("1.4.1-beta.8", "1.4.1-beta.7") is True
    assert module.is_newer_version("1.4.1-beta.7", "1.4.0") is True
    assert module.is_newer_version("1.4.0", "1.4.1-beta.7") is False
