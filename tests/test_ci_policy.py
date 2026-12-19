# Copyright (c) 2026 kogeler
# SPDX-License-Identifier: MIT

"""Regression tests for CI topology, permissions, and container boundaries."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
ACTION_REFERENCE = re.compile(
    r"^\s*uses:\s*([^@\s]+)@([0-9a-f]{40})\s+#\s+(v[0-9][^\s]*)$",
    re.MULTILINE,
)


def _workflow(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def test_workflow_set_is_minimal_event_driven_and_fully_pinned() -> None:
    """Superseded workflow files cannot survive as a second execution path."""
    workflows = sorted(WORKFLOWS.glob("*.yml"))
    assert [path.name for path in workflows] == [
        "ci.yml",
        "dependency-submission.yml",
        "pr-body.yml",
        "release.yml",
        "test-build.yml",
    ]
    for path in workflows:
        content = path.read_text(encoding="utf-8")
        external_uses = [
            line for line in content.splitlines() if "uses:" in line and "uses: ./" not in line
        ]
        assert "\n  schedule:" not in content
        assert "runs-on: ubuntu-24.04" not in content
        assert len(ACTION_REFERENCE.findall(content)) == len(external_uses)
        assert content.count("uses: actions/checkout@") == content.count(
            "persist-credentials: false"
        )
        for image in re.findall(r"^\s*image:\s*(\S+)$", content, re.MULTILINE):
            assert re.fullmatch(r"\S+@sha256:[0-9a-f]{64}", image)
        assert "curl " not in content
        assert "gh api" not in content

    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    validator_images = re.findall(
        r"^[A-Z][A-Z0-9_]*_IMAGE\s*:=\s*(\S+)$",
        makefile,
        re.MULTILINE,
    )
    assert len(validator_images) == 3
    assert all(re.fullmatch(r"\S+@sha256:[0-9a-f]{64}", image) for image in validator_images)


def test_ci_uses_make_rootless_podman_and_independent_image_caches() -> None:
    """The workflow invokes the same confined Make contract used locally."""
    ci = _workflow("ci.yml")
    for event in ("pull_request:", "push:", "workflow_call:", "workflow_dispatch:"):
        assert event in ci
    assert "name: CI" in ci
    assert "- master" in ci
    assert "Set up Python for Ruff" in ci
    assert "cache-dependency-path: requirements-lint.txt" in ci
    assert "run: make doctor" in ci
    assert "run: make ci" in ci
    assert "run: make live" in ci
    assert "run: make validate-hassfest" in ci
    assert "run: make validate-hacs" in ci
    assert "run: make dependency-snapshot" not in ci
    assert "run: make compatibility-stable" in ci
    assert "run: make compatibility-prerelease" in ci
    assert "PYTEST_WORKERS" not in ci
    assert "pip install" not in ci
    assert "container:" not in ci

    cache_paths = re.findall(
        r"^\s+path: (\.artifacts/images/(?:toolbox|resolver)\.tar)$",
        ci,
        re.MULTILINE,
    )
    assert len(cache_paths) == ci.count("uses: actions/cache@")
    for image in ("toolbox", "resolver"):
        assert f"steps.images.outputs.{image}" in ci
        assert f".artifacts/images/{image}.tar" in ci
        assert "${{ runner.arch }}" in ci
        assert (
            f"key: podman-${{{{ runner.os }}}}-${{{{ runner.arch }}}}-{image}-"
            f"${{{{ steps.images.outputs.{image} }}}}"
        ) in ci
    assert "make image-load-toolbox" in ci
    assert "make image-load-resolver" in ci
    assert "make image-save-toolbox" in ci
    assert "make image-save-resolver" in ci


def test_ci_preserves_hacs_security_and_compatibility_gates() -> None:
    """HACS/HA-specific checks stay visible after workflow consolidation."""
    ci = _workflow("ci.yml")
    assert "name: Bounded live FMI" in ci
    assert "live-fmi:\n" in ci
    assert (
        "needs: quality"
        in ci.split("\n  live-fmi:\n", maxsplit=1)[1].split("\n  hassfest:\n", maxsplit=1)[0]
    )
    hassfest = ci.split("\n  hassfest:\n", maxsplit=1)[1].split(
        "\n  hacs-validation:\n", maxsplit=1
    )[0]
    assert "name: Hassfest" in hassfest
    assert "needs: quality" in hassfest
    assert "run: make validator-image-hassfest" in hassfest
    assert "run: make validate-hassfest" in hassfest

    hacs = ci.split("\n  hacs-validation:\n", maxsplit=1)[1].split(
        "\n  dependency-review:\n", maxsplit=1
    )[0]
    assert "name: HACS validation" in hacs
    assert "needs: quality" in hacs
    assert "INPUT_GITHUB_TOKEN: ${{ github.token }}" in ci
    assert "github.event.pull_request.head.repo.full_name || github.repository" in ci
    assert "github.event.pull_request.head.sha || github.sha" in ci
    assert "run: make validator-image-hacs" in hacs
    assert "run: make validate-hacs" in hacs
    assert "hacs/action@" not in ci
    assert "home-assistant/actions/hassfest@" not in ci

    prerelease = ci.split("\n  compatibility-prerelease:\n", maxsplit=1)[1].split(
        "\n  version:\n", maxsplit=1
    )[0]
    assert "continue-on-error: true" in prerelease
    stable = ci.split("\n  compatibility-stable:\n", maxsplit=1)[1].split(
        "\n  compatibility-prerelease:\n", maxsplit=1
    )[0]
    assert "continue-on-error" not in stable

    assert "queries: security-extended" in ci
    assert "- actions" in ci
    assert "- python" in ci
    assert "category: .github/workflows/codeql.yml:analyze/language:${{ matrix.language }}" in ci
    assert "security-events: write" in ci
    assert "actions/dependency-review-action@" in ci
    assert "if: github.event.pull_request.head.repo.full_name == github.repository" in ci
    assert "if: github.event.pull_request.head.repo.full_name != github.repository" in ci
    assert "github.event.repository.fork" not in ci
    assert "Audit the frozen fork environment" in ci
    assert "run: make audit" in ci


def test_meta_job_is_the_single_aggregate_required_check() -> None:
    """One fixed-name job waits for every CI job and fails unless each blocking job passed."""
    jobs = yaml.safe_load(_workflow("ci.yml"))["jobs"]
    meta = jobs["meta"]
    assert meta["name"] == "meta"
    assert meta["if"] == "always()"
    assert set(meta["needs"]) == set(jobs) - {"meta"}
    assert "permissions" not in meta
    assert "uses" not in meta

    (step,) = meta["steps"]
    assert step["env"] == {"NEEDS": "${{ toJSON(needs) }}"}
    script = step["run"]
    assert script.count("select(.key != ") == 1
    assert 'select(.key != "compatibility-prerelease")' in script
    assert '.value.result != "success" and .value.result != "skipped"' in script
    assert "exit 1" in script

    informational = {name for name, job in jobs.items() if job.get("continue-on-error")}
    assert informational == {"compatibility-prerelease"}


def test_ci_write_permissions_are_confined_to_codeql() -> None:
    """Reusable CI cannot request the contents-write permission denied by Release."""
    ci = _workflow("ci.yml")
    assert "permissions:\n  contents: read" in ci
    assert "pull-requests: write" not in ci
    assert ci.count("security-events: write") == 1
    assert "contents: write" not in ci
    assert "$GITHUB_STEP_SUMMARY" in ci
    assert "feat/map-location" not in ci
    assert "TEMPORARY" not in ci


def test_dependency_submission_has_a_separate_trusted_write_boundary() -> None:
    """Only a direct master push can upload the three validated lock manifests."""
    submission = _workflow("dependency-submission.yml")
    for proof in (
        "name: Dependency submission",
        "push:",
        "- master",
        "name: Submit dependency graph",
        "contents: write",
        "persist-credentials: false",
        "run: make dependency-snapshot",
        "sha: context.sha",
        "POST /repos/{owner}/{repo}/dependency-graph/snapshots",
        'correlator: "fmi-hass-custom-pip-locks"',
        '"X-GitHub-Api-Version": "2026-03-10"',
        "github-token: ${{ github.token }}",
        "response.status !== 201",
        "ref: context.ref",
        'response.data.result !== "SUCCESS"',
    ):
        assert proof in submission
    assert submission.count("contents: write") == 1
    assert "pull_request:" not in submission
    assert "workflow_call:" not in submission
    assert "workflow_dispatch:" not in submission
    assert 'new Set(["SUCCESS", "ACCEPTED"])' not in submission
    assert "BOX_" not in submission


def test_version_job_compares_exact_base_and_head_through_make() -> None:
    """The version job compares only the exact base and head, without Release lookups."""
    ci = _workflow("ci.yml")
    version = ci.split("\n  version:\n", maxsplit=1)[1].split("\n  meta:\n", maxsplit=1)[0]
    assert "github.event.pull_request.base.sha ||" in version
    assert "github.event.before ||" in version
    assert "inputs.base_ref" in version
    assert "github.event.pull_request.head.repo.full_name || github.repository" in version
    assert "github.event.pull_request.head.sha || github.sha" in version
    assert "github-script" not in version
    assert "github.rest." not in version
    assert "base_version=\"$(tr -d '\\r\\n' < ../base/.version)\"" in version
    assert 'make version-check VERSION_ARGS="--base-version $base_version"' in version

    job = yaml.safe_load(ci)["jobs"]["version"]
    assert "permissions" not in job
    assert [step["name"] for step in job["steps"]][-1] == (
        "Require synchronized metadata and no version decrease"
    )


def test_release_reuses_ci_and_writes_only_in_publish_job() -> None:
    """A new release publishes only after the exact pushed workflow gate succeeds."""
    release = _workflow("release.yml")
    jobs = yaml.safe_load(release)["jobs"]
    state = release.split("\n  release-state:\n", maxsplit=1)[1].split("\n  ci:\n", maxsplit=1)[0]
    assert "permissions" not in jobs["release-state"]
    assert "ref: ${{ github.sha }}" in state
    assert "sparse-checkout: .github/scripts" in state
    assert 'require("./.github/scripts/release_publication.js")' in state
    assert "publication.releaseRequired(" in state
    assert 'core.setOutput("release_required", String(required))' in state

    ci_gate = release.split("\n  ci:\n", maxsplit=1)[1].split("\n  publish:\n", maxsplit=1)[0]
    assert "uses: ./.github/workflows/ci.yml" in ci_gate
    assert "needs: release-state" in ci_gate
    assert "security-events: write" in ci_gate
    assert "contents: read" in ci_gate

    publish = release.split("\n  publish:\n", maxsplit=1)[1]
    assert "- release-state" in publish
    assert "- ci" in publish
    assert "contents: write" in publish
    assert "run: make release-notes" in publish
    assert "RELEASE_NOTES_PATH: .artifacts/release-notes.md" in publish
    assert release.count("contents: write") == 1


def test_release_publishes_the_built_asset_through_the_shared_module() -> None:
    """Publish builds the hacs.json-named asset and hands it to the tested module."""
    release = _workflow("release.yml")
    hacs_filename = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["filename"]

    publish_job = yaml.safe_load(release)["jobs"]["publish"]
    steps = {step["name"]: step for step in publish_job["steps"]}
    names = list(steps)
    assert names.index("Generate release notes in the toolbox") < names.index(
        "Publish the release with its asset"
    )
    assert names.index("Build the release asset in the toolbox") < names.index(
        "Publish the release with its asset"
    )
    assert steps["Build the release asset in the toolbox"]["run"] == "make release-zip"
    publish = steps["Publish the release with its asset"]
    assert publish["env"] == {
        "ARTIFACTS_PATH": ".artifacts",
        "EXPECTED_REPOSITORY": "kogeler/fmi-hass-custom",
        "HACS_PATH": "hacs.json",
        "RELEASE_NOTES_PATH": ".artifacts/release-notes.md",
        "TARGET_SHA": "${{ github.sha }}",
        "VERSION_PATH": ".version",
    }
    assert 'require("./.github/scripts/release_publication.js")' in publish["with"]["script"]
    assert "publication.publishStable({ github, context, core })" in publish["with"]["script"]

    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    check = makefile.split("\ncheck:", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]
    assert "release-zip" in check
    assert f"RELEASE_ZIP := {hacs_filename}" in makefile
    assert "node --check" in makefile


def test_test_build_publishes_only_for_same_repository_version_raises() -> None:
    """Pull-request test builds are a separate, same-repository write boundary."""
    text = _workflow("test-build.yml")
    workflow = yaml.safe_load(text)
    assert set(workflow[True]) == {"pull_request"}
    assert workflow[True]["pull_request"]["types"] == [
        "opened",
        "reopened",
        "synchronize",
        "closed",
    ]
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] is False
    assert "github.event.pull_request.number" in workflow["concurrency"]["group"]

    (job,) = workflow["jobs"].values()
    assert job["if"] == "github.event.pull_request.head.repo.full_name == github.repository"
    assert job["permissions"] == {"contents": "write", "pull-requests": "read"}
    steps = {step["name"]: step for step in job["steps"]}
    assert steps["Check out pull request head"]["with"]["ref"] == (
        "${{ github.event.pull_request.head.sha }}"
    )
    assert steps["Check out base version"]["with"]["ref"] == (
        "${{ github.event.pull_request.base.sha }}"
    )

    decide = steps["Decide whether the head raises the version"]["run"]
    assert 'if [[ "$EVENT_ACTION" == closed ]]' in decide
    assert 'if [[ "$head_version" != "$base_version" ]]' in decide
    build = steps["Check the version, run offline tests, and build the asset"]
    assert build["if"] == "steps.decide.outputs.build == 'true'"
    assert build["run"].split("\n")[:3] == [
        'make version-check VERSION_ARGS="--base-version $BASE_VERSION"',
        "make test-fast",
        "make release-zip",
    ]
    assert "${{" not in build["run"]

    publish = steps["Publish the test build"]
    assert publish["if"] == "steps.decide.outputs.build == 'true'"
    assert "publication.publishTestBuild({ github, context, core })" in publish["with"]["script"]
    remove = steps["Remove the test builds of this pull request"]
    assert remove["if"] == "steps.decide.outputs.build != 'true'"
    assert (
        "publication.removePullTestBuilds({ github, context, core })" in (remove["with"]["script"])
    )
    assert "secrets." not in text
    assert "actions/cache@" not in text


def test_pr_body_is_a_same_repository_metadata_write_boundary() -> None:
    """No workflow uses pull_request_target; only same-repository heads get the PR write token."""
    combined = "\n".join(_workflow(path.name) for path in sorted(WORKFLOWS.glob("*.yml")))
    assert "pull_request_target" not in combined

    pr_body_text = _workflow("pr-body.yml")
    pr_body = yaml.safe_load(pr_body_text)
    assert pr_body["permissions"] == {"contents": "read", "pull-requests": "write"}
    (job,) = pr_body["jobs"].values()
    assert job["if"] == "github.event.pull_request.head.repo.full_name == github.repository"
    assert "permissions" not in job
    assert "contents: write" not in pr_body_text
    assert "pip install" not in pr_body_text
    assert "secrets." not in pr_body_text
