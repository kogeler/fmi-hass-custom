<!-- Copyright (c) 2026 kogeler. SPDX-License-Identifier: MIT. -->

# Dependency Ownership And Review

Normative manifest ownership, lock, resolver, confinement, audit, and Dependency Submission
requirements are owned exclusively by [the dependency contract](../contracts/DEPENDENCIES.md).
Workflow permissions and publication boundaries are in [the CI contract](../contracts/CI.md).

The authoritative direct selections live only in root `pyproject.toml` and
`tools/lint/pyproject.toml`; the integration manifest is a synchronized runtime mirror and the
three generated locks record resolved selections. Do not copy that mutable inventory into
documentation.

## Update Policy

The maintaining agent owns every version update; no dependency bot opens version updates, because
the hash locks are generated only by `make lock` and the Home Assistant pins cannot be separated
from the rest of one shared environment (`DEP-009`). Versions fall into three groups.

- **Home Assistant pins.** `homeassistant`, the `pytest-homeassistant` test helper of the same
  version, the test tools that helper pins exactly, every version Home Assistant or its bundled
  integrations fix, and the hassfest and HACS validator images follow the reference release without
  a cooldown. This includes runtime requirements shared with Home Assistant, which stay at its
  version under `DEP-001`. Change them only through
  [the Home Assistant refresh](HA_RELEASE_MAINTENANCE.md); never select a different version beside
  them.
- **Project-owned tooling.** Every other direct development selection, Ruff, transitive packages
  that Home Assistant does not pin, the resolver bootstrap, GitHub Actions, and the toolbox Python
  image exist only for this repository's scripts, checks, and tests. On every Home Assistant
  refresh and every release, move each one to its newest release that is at least ten days old and
  resolves together with the Home Assistant pins, without waiting for a specific reason.
- **Integration-owned runtime requirements.** Manifest requirements that Home Assistant does not
  pin are installed on every user's Home Assistant. Update them deliberately as a release-bearing
  change under `DEP-001`, not as part of a tooling refresh; the cooldown report lists them only for
  information.

A release that fixes a vulnerability skips the cooldown and is taken as soon as it exists. The
cooldown check recognizes it when the newest release outside the cooldown has an OSV advisory that
the fix removes; a fix without a published advisory needs an exact entry with its reason in
`.github/dependency-cooldown-exceptions.json`, which expires once the cooldown has passed.

Refresh the project-owned tooling in this order:

1. Run `make dependency-cooldown`. Its `update available` lines name each project-owned direct
   selection and resolver bootstrap pin that has a newer release past the cooldown.
2. Raise those selections in the owning PEP 621 manifest or the Containerfile. Read the release
   notes of major updates and fix new lint or type findings in the same change.
3. Run `make refresh-dependencies`, then `make dependency-cooldown` again. Hold each reported
   violation with the `make lock` command it prints, and repeat until it passes.
4. Check GitHub Actions and the toolbox Python image by hand: take the newest action release
   published at least ten days ago, and the newest Python patch release at least ten days old in
   its current flavour, whose latest image rebuild may be newer because rebuilds carry operating
   system security updates.
5. Hold a version back only while the newest one conflicts with a Home Assistant pin or fails a
   gate, and record that hold and its removal trigger in `TODO.md`.

## Dependency Change Procedure

1. Change only the owning PEP 621 project manifest; synchronize integration runtime requirements
   into `custom_components/fmi/manifest.json` when applicable, following `DEP-001` for packages
   that Home Assistant core also pins. Decide any HACS-floor and release metadata change before
   final verification.
2. Run `make refresh-dependencies` or `make lock` and review every changed direct/transitive pin,
   hash, source distribution, and audience; then require `make dependency-cooldown` to pass.
3. Run `make dev-build` and `make freeze-check`; the image build includes `pip check`.
4. Run `make dependency-snapshot` and inspect all three generated manifest counts/scopes.
5. Run `make audit-raw`, classify every finding, update only owner-approved exact exceptions and
   their `TODO.md` removal trigger, then require `make audit` to pass.
6. Run `make licenses`; unknown or incompatible licensing blocks the update even though this is a
   maintainer-reviewed inventory rather than a separate CI job.
7. Run format/lint/type/Bandit, full offline coverage, validators, network/confinement proofs,
   version checks, and live FMI if the runtime boundary changed.
8. Run moving stable/prerelease compatibility once, last, only after the candidate and every
   cheaper required gate are complete, as required by `AGENTS.md`.
9. After either moving target runs, do not change code, tests, dependency/release metadata, locks,
   or compatibility tooling; a required change invalidates the affected evidence under the
   protocol in `AGENTS.md`.

## Resolver Notes

Some Home Assistant transitive packages may publish source archives only. Their hashes and locally
built wheels are reviewed as part of the generated dev graph; removing a transitive package from
the lock would falsify the reference environment. The resolver bootstrap is intentionally small
because it cannot depend on the lock it generates; `DEP-003` is its complete normative boundary.

## Packages Shared With Home Assistant Core

Home Assistant decides the installed version of a package that its bundled integrations also pin,
and hassfest rejects an exact custom-integration pin for such a package. An exact manifest pin
would conflict as soon as Home Assistant moved its own pin, so `DEP-001` keeps the manifest at a
minimum while the root pin and locks test the reference core version. When a reference refresh
changes that core version, the dependency-policy test fails until the root pin follows it. Raise
the manifest minimum only deliberately, never above the version pinned by the Home Assistant
release in `hacs.json`, because users on that release would otherwise get the same conflict.

## References

- [Python XML security guidance](https://docs.python.org/3.14/library/xml.html)
- [`xmltodict` project metadata](https://pypi.org/project/xmltodict/)
- [`xmltodict` security policy](https://github.com/martinblech/xmltodict/security)
