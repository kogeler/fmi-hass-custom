<!-- Copyright (c) 2026 kogeler. SPDX-License-Identifier: MIT. -->

# Changelog

All notable changes to this project are documented in this file.

## 1.4.1 - 2026-12-19

### Runtime operation

- Verified the integration on Home Assistant 2026.12. No runtime code change was required, and the
  minimum supported Home Assistant release is unchanged.

### Security

- Updated filelock in the hash locks to a release that fixes newly published vulnerabilities, and
  the lock resolver no longer runs a pip release with a known vulnerability. This affects only the
  development and test environment; the integration does not use either package.
- The development and test audit accepts four newly published orjson advisories only for the exact
  orjson release that Home Assistant pins and redirects to its patched replacement. No fixed orjson
  release exists yet. This affects only the development and test environment; the integration does
  not use orjson.

### Development and maintenance

- Updated the reproducible development and test reference to the latest stable Home Assistant with
  its matching test helper and test tools, and regenerated the hash locks.
- Restored current pip-tools and pip in the lock resolver now that pip-tools again reads
  PyPI-published digests instead of downloading every distribution file to hash it.
- CI no longer requires every pull request to increase the integration version. An unchanged
  version is accepted as a change without a release, and a changed version must still be higher;
  the manifest and a dated changelog section must match the version either way. Maintenance pull
  requests therefore pass the required check without a bypass.
- Pull-request descriptions are generated from this changelog again. GitHub now blocks the
  privileged pull-request trigger in public repositories by default, so the description update runs
  on the ordinary pull-request event, only for branches of this repository. Descriptions of pull
  requests from forks are no longer updated.
- Each release now includes an `fmi.zip` package that Home Assistant Marketplace and HACS install,
  so Marketplace shows a download count for FMI Weather. The installed integration files are
  unchanged, and manual installation now extracts that package.
- Pull requests that raise the version publish a temporary `X.Y.Z-beta.N` pre-release for testing
  on Home Assistant, removed when the pull request closes. Home Assistant offers these test builds
  only if you enabled beta versions for FMI Weather.
- Added a weather warnings screenshot to the README.
- Updated the CI actions, the validator and base images, and the resolver bootstrap packages to
  their latest releases.

## 1.4.0 - 2026-11-09

### User-facing features

- Added opt-in official FMI weather warnings for the configured location, with active warning
  count, severity, and presence entities plus original message text and upcoming warnings for
  dashboards and automations. Messages are available in Finnish, Swedish, and English.
- Added a complete Swedish interface translation. Existing entities, customized entity IDs,
  settings, and the minimum supported Home Assistant release are preserved.

### Runtime operation

- Lightning and sea-level timeout log lines now name the expired connect, read, or total limit and
  its value.
- Removed the setup flow's obsolete connection-class constant, which Home Assistant reports as
  deprecated and will remove. The manifest's cloud-polling classification is unchanged, and the
  startup deprecation warning no longer appears.

### Development and maintenance

- Added offline and live tests for weather warnings. Updated the container base image and
  resolver bootstrap packages to their latest releases.

## 1.3.3 - 2026-11-05

### User-facing features

- **FMI Weather** is now in the default catalog. The README and user guide describe installing it
  by searching for **FMI Weather** in **Settings > Marketplace** on Home Assistant 2026.11 and newer,
  or in HACS on older releases; adding a custom repository is no longer needed. Existing
  installations added as a custom repository keep working and keep receiving updates without any
  change.

### Development and maintenance

- Updated the Python base image to its latest build.

## 1.3.2 - 2026-11-05

### User-facing features

- Renamed the repository's display name in HACS and the Home Assistant Marketplace from **FMI** to
  **FMI Weather**, so it is easier to recognize next to other FMI repositories. Only the listed
  name changes: the `fmi` domain, config entries, devices, entity IDs, and the integration name
  under **Settings > Devices & services** stay the same, and no action is needed.
- Updated the installation, switching, upgrade, removal, and dashboard-card guidance for the
  Marketplace that replaces HACS in Home Assistant 2026.11, with a My Home Assistant link that opens
  the Marketplace or HACS, whichever the installed release provides. The minimum supported Home
  Assistant release is unchanged.
- Added screenshots of the location's sensors and of its forecast in the optional Detailed Weather
  Forecast Card to the README, which the Marketplace shows before installation.
- Declared the **Weather & alerts > Forecasts** integration category in the manifest, so the
  Marketplace can list the integration under that category. Older Home Assistant releases ignore
  the key.

### Runtime operation

- Verified the integration on Home Assistant 2026.11, which builds HACS in as the Marketplace. No
  runtime behavior change was required, and the minimum supported Home Assistant release is
  unchanged.

### Security

- Diagnostics downloads now also redact the entry's display name and the configured observation
  station ID, because either can reveal the approximate configured location. Coordinates and
  coordinate-derived identity were already redacted.
- Updated certifi, filelock, and Pillow in the hash locks to releases that fix newly published
  vulnerabilities; Pillow follows the Home Assistant 2026.11 reference. This affects only the
  development and test environment; the integration does not declare these packages, and Home
  Assistant provides its own.

### Development and maintenance

- Updated the reproducible development and test reference to Home Assistant 2026.11 and regenerated
  the hash locks.
- Replaced the discontinued community test helper with the `pytest-homeassistant` package that Home
  Assistant now publishes with each release. Moving compatibility checks install the helper with
  exactly the same version as the Home Assistant release under test.
- Updated the CI's GitHub Actions, the hassfest and HACS validator images, the Python base image,
  and resolver bootstrap packages to their latest releases. The HACS validation now runs the
  current check set, including the license and integration-category checks.
- Declared the weather entity's device with Home Assistant's `DeviceInfo` type, which newer Home
  Assistant type checking requires. The device and its identifiers are unchanged.
- Pull-request descriptions and GitHub release notes generated from this changelog now join its
  wrapped lines, because GitHub showed every wrap as a line break there. The bug-report form's
  introduction is folded the same way and names the Marketplace as a place to read the version.
- Removed the archive of completed implementation plans from the repository. The contracts under
  `docs/contracts/` remain the documentation of current behavior.

## 1.3.1 - 2026-10-14

### Runtime operation

- Verified the integration on Home Assistant 2026.10, which replaces voluptuous with
  probatio-based validation. On 2026.10 and newer, setup, reconfiguration, and options forms are
  validated by probatio; weather, forecasts, sensors, and optional sources run unchanged. No runtime
  code change was required, older supported releases keep using voluptuous, and the minimum
  supported Home Assistant release is unchanged.
- Declared `xmltodict`, which Home Assistant's own integrations also pin, as a minimum requirement
  instead of an exact pin. Home Assistant now decides the installed version, so a future Home
  Assistant update of that library cannot conflict with the integration's requirement and stop it
  from loading. Every supported Home Assistant release still installs the same version as before.

### Security

- Removed the temporary cryptography vulnerability exception after Home Assistant selected a fixed
  cryptography release. This affected only the development and test environment; the integration
  does not use cryptography. The raw dependency audit now reports no known vulnerabilities.

### Development and maintenance

- Updated the reproducible development and test reference to the latest stable Home Assistant with
  its matching test helper and current type-checking and linting tools, and fully regenerated the
  hash locks.
- Typed config-flow schemas against the probatio validation objects that Home Assistant now
  substitutes for voluptuous. This is a static-typing change only; the runtime still imports
  voluptuous as required by older supported Home Assistant releases.
- Removed copied dependency version literals from repository tests; the owning project manifests
  and resolver bootstrap remain the only version sources.
- Held the lock resolver at the last pip-tools/pip pair that reads PyPI-published digests. Newer
  pip-tools releases silently downloaded every distribution file of the development graph to hash
  it, so a lock or freeze check took about six minutes instead of under one. The upstream fix is
  tracked in `TODO.md`.
- Updated the CI's GitHub Actions, validator and base container images, and resolver bootstrap
  packages to their latest releases.
- Added a fixed-name `meta` CI job that waits for every other CI job and fails if any blocking job
  fails. Branch protection now requires only this check, so renamed or added jobs no longer drift
  from the required status checks, and the informational prerelease check no longer blocks merges.

## 1.3.0 - 2026-08-20

### User-facing features

- Added dedicated **Feels like**, **Dew point**, **Atmospheric pressure**, low/medium/high cloud
  cover, **Precipitation probability**, and **Thunderstorm probability** sensors to the existing
  location device, with native Home Assistant units, translations, history-friendly numeric
  states, and independent missing-data recovery.
- Added apparent temperature to current weather and hourly/daily forecast output, plus FMI hourly
  PoP to Home Assistant's standard precipitation-probability forecast field. Daily PoP remains
  omitted because hourly event probabilities cannot be combined without an unavailable dependence
  model.
- Added an optional Detailed Weather Forecast dashboard example that exposes more of those FMI
  values than Home Assistant's fixed standard weather-card layout: current metric chips, expandable
  cloud-layer details, hourly apparent temperature, and additional hourly/daily forecast details.
- Made **Best time of day** choose a remaining current-day hour using transparent thunder risk,
  feels-like comfort, rain chance/amount, and earliest-time priorities under the user's configured
  limits.

### Changed

- Consolidated normative integration and repository behavior in a test-traceable contract catalog;
  audited user and maintainer documentation against the current code, Make surface, and CI graph;
  and added automated checks for documentation links, command references, translation structure,
  and the completed-plan archive boundary.
- Kept the Best-time entity, registry/unique IDs, customized entity ID, `HH:MM` selected state, and
  existing attributes/options, while interpreting its stored temperature range as acceptable
  feels-like temperature instead of air temperature.
- Replaced the misleading current-time and warmest-hour fallback with a translated
  `no_suitable_time` result for a healthy day with no matching hour. Missing or unusable forecast
  data remains `unavailable`, and both outcomes clear stale selection attributes.
- Added apparent temperature, precipitation probability, and thunderstorm probability to selected
  Best-time attributes without exposing an opaque comfort score or making a medical/safety claim.

### Fixed

- Kept PoP and thunder-probability values aligned to their aware forecast timestamps and cleared
  them with their owning current/forecast data, preventing stale values after replacement or
  failure without adding another FMI request or runtime dependency.
- Preserved customized and disabled entity-registry records through upgrade/reload while adding
  the complete sensor set exactly once on the existing location device.

## 1.2.0 - 2026-08-19

### User-facing features

- Made a successful FMI lightning response with no qualifying strikes an available, translated
  `no_strikes` state instead of reporting the sensor unavailable.
- Replaced best-effort lightning addresses with a concise locally calculated state such as
  `42.3 km · SE`, relative to the coordinates stored by that specific FMI entry. Primary and
  retained observation attributes now include numeric `distance`, `bearing`, and stable compass
  `direction` without claiming storm motion or arrival.
- Improved lightning privacy and reliability: FMI, the integration's primary read-only source for
  weather and geospatial observations, is now the only external data service needed at runtime.
  After an FMI response arrives, strike coordinates remain inside Home Assistant and all distance
  and direction calculations happen locally. This keeps subsequent data processing under the
  user's control while eliminating disclosure to a secondary provider and removing Nominatim's
  availability, usage-policy, and rate-limit failure modes.

### Changed

- Restricted normal HACS downloads to published releases instead of offering the moving default
  branch alongside them, while keeping manual source installation available.
- **Compatibility migration:** the lightning sensor no longer stores a reverse-geocoded address or
  raw-coordinate fallback as its native state, and primary/`OBSERVATIONS` rows no longer contain
  `location`. Templates and automations using those values must migrate to `direction`, `bearing`,
  or `distance`. Existing entity-registry records, unique IDs, customized entity IDs, devices,
  config entries, options, and Recorder history remain unchanged.
- Enforced the configured lightning radius as an inclusive circle after FMI's square bounding-box
  request prefilter while retaining the five-nearest/newest presentation order.
- Added a structured bug-report form that requests reproducible versioned evidence and explicitly
  requires coordinates, secrets, and raw FMI responses to be removed.
- Split HACS and hassfest into separately visible CI checks while retaining immutable validator
  image digests, private tar-streamed source snapshots, and read-only workflow permissions.

### Fixed

- Cleared every stale lightning state and dynamic attribute on empty or failed refreshes, kept
  optional-source failures independent from weather/forecast/observation/sea-level availability,
  and allowed later valid refreshes to recover without reloading the entry.

### Security

- Removed Nominatim, OpenStreetMap address attribution, strike-coordinate disclosure to a second
  service, geocoder caches/rate limiting, and the unused geopy/geographiclib dependency graph.
  Lightning geometry is now local and network-free after the bounded FMI response is received.

## 1.1.0 - 2026-08-17

### User-facing features

- Added map-based setup and reconfiguration together with FMI place-name search and explicit map confirmation, so a location can be selected or moved without entering raw coordinates and without replacing the existing integration entry or its entity identities.

### Added

- Added a content-addressed rootless Podman toolbox with tar-streamed source, read-only filesystems, private namespaces, dropped capabilities, no-new-privileges, bounded resources, and offline networking by default.
- Added containerized Bandit and ShellCheck gates while retaining Pylint, mypy, pip-audit, actionlint, hassfest, HACS, Dependency Review, and CodeQL checks.
- Added trusted `master`-only Dependency Submission for the complete runtime, development, and Ruff hash locks using the job-scoped standard GitHub token.

### Changed

- Moved all direct Python dependencies to PEP 621 metadata and replaced the legacy requirement inputs with three generated SHA-256 hash locks for runtime review, the container toolbox, and host-only Ruff.
- Made every offline, network-block, live FMI, and moving-compatibility pytest run use automatic xdist workers while preserving one shared twelve-request live budget.
- Serialized Make orchestration around shared locks, images, and reports; made failed exports return an atomic empty archive; and prevented partial coverage output from being published as a completed report.
- Consolidated read-only GitHub checks into one reusable CI workflow, retained isolated PR metadata and release write boundaries, and aligned Dependabot with the pip and GitHub Actions manifests.
- Updated the reproducible development and test reference to Home Assistant 2026.8.1 with its matching test helper and regenerated development hash lock, while retaining the existing HACS minimum because no functional incompatibility was found.
- Retained version-free latest-stable and prerelease CI compatibility resolution because it already selects and tests the current Home Assistant channels independently of the reference lock.
- Removed concrete Home Assistant and test-helper version assertions from repository tests; compatibility is established by behavior, while exact selections remain in PEP 621 and the generated development lock.
- Documented a repeatable Home Assistant stable-release maintenance flow that keeps reference-only updates unreleased until the distributed integration contract changes.
- Clarified how to switch HACS from another FMI repository to this fork without deleting the existing Home Assistant integration entry or registry state.
- Made the informational prerelease compatibility job skip successfully when no newer installable Home Assistant prerelease exists, while retaining failures for actual prerelease regressions.
- Made the `master` release workflow finish successfully without repeating release gates when `.version` already has a published stable GitHub Release with its exact lightweight tag still attached to the recorded release commit.

### Fixed

- Kept reusable release CI read-only by moving Dependency Submission to its own trusted master-push workflow, and allowed workflow-only recovery commits to retain a release version until that version is actually published.
- Prevented valid live daily-precipitation checks from failing when Home Assistant independently rounds hourly values and their daily total for forecast service responses.
- Preserved the existing CodeQL SARIF identities after workflow consolidation so pull requests remain comparable with the `master` code-scanning baseline.

### Security

- Replaced integration-owned standard-library XML parsing with maintained `xmltodict==1.0.4`, explicit entity disabling, a 2 MiB parser ceiling, and an Expat 2.7.2 minimum; also made bounding-box input validation effective even when Python assertions are optimized away.
- Removed the Pillow and PyJWT vulnerability exceptions after Home Assistant selected their fixed releases, and documented an exact temporary exception for the vulnerable cryptography release still pinned by Home Assistant.

## 1.0.1 - 2026-08-01

### Added

- Added repository-wide code ownership for `@kogeler`.

### Changed

- Simplified local Podman environment updates by using stable development image and cache-stamp names while keeping Home Assistant and transitive dependency versions in the reviewed requirements freezes.

## 1.0.0 - 2026-08-01

### Fixed

- Preserved observations during forecast-current outages by falling back to place observations, keeping configured station observations independent, clearing stale forecast/current data, and recovering automatically on later successful refreshes.
- Corrected daily forecasts with timezone-aware aggregation: hourly precipitation is summed, temperatures use daily highs/lows, and condition, wind, pressure, humidity, cloud, and dew-point values follow documented deterministic policies.
- Restored forecast wind gusts by requesting FMI's available hourly maximum gust while preserving observation gusts, valid zero values, and missing-data availability.
- Grouped fresh-entry sensors under location devices and generated location-aware entity IDs; exact legacy defaults migrate conservatively without changing customized IDs or overwriting collisions.
- Added a validated location reconfigure flow that reloads the moved entry while preserving config, device, and entity identity, including customized entity IDs.
- Prevented polar-day/night crashes with a deterministic daytime fallback for incomplete sun events.
- Fixed best-time selection across month/year boundaries and made forecast output reject malformed timestamps, unknown symbols, missing fields, and non-finite values without crashing.
- Kept optional lightning bounding boxes inside valid WGS84 limits at the geographic poles and across the antimeridian.
- Corrected weather entity naming under current Home Assistant semantics so fresh daily and observation entities no longer duplicate their device names or generated entity IDs, while retaining their existing unique IDs.
- Kept transport and malformed-response failures inside their individual FMI source boundaries, preserving place fallback and current weather when only forecast parsing fails, and removed the integration's global logging configuration side effect.

### Added

- Added a translated lightning maximum-age option with a backward-compatible 24-hour default and exact inclusive age filtering.
- Added a reproducible rootless Podman development and test environment targeting Home Assistant 2026.7.4 on Python 3.14.2.
- Added deterministic offline FMI fixtures, dependency contract tests, full Home Assistant config-flow/lifecycle and public-entity coverage, realistic v0.6.2 registry migration tests, entity characterization tests, and explicit regression cases for the known maintenance issues.
- Added bounded live FMI dependency and Home Assistant probes for southern/northern forecasts, station observations, dashboard-facing entity/forecast output, and daily precipitation semantics.
- Added Ruff formatting/linting, coverage, type checking, network-blocking tests, hassfest/HACS validation, and pinned GitHub Actions checks.
- Added a verified maintenance baseline, dependency/license inventory, session handoffs, and repository guidance for future maintenance work.
- Added privacy-safe Home Assistant diagnostics with configured coordinates and legacy coordinate-derived identities redacted.
- Added production pull-request, dependency, CodeQL, event/manual current stable and prerelease compatibility, and release workflows with a mandatory version increase, 95% coverage gate, and required bounded live FMI probes after offline tests.
- Added automatic PR-body synchronization from the source branch's latest changelog section while preserving manually written PR context.
- Added a local Home Assistant brand icon and clean-distribution smoke tests for the exact HACS/manual installation tree.
- Added a focused end-user guide with HACS/manual installation, configuration, upgrade, removal, troubleshooting, and standard Home Assistant dashboard examples.

### Changed

- Moved lightning and sea-level HTTP to Home Assistant's shared async session with bounded connect/read/total timeouts, response-size limits, validated aware timestamps, isolated availability, and cached rate-limited address enrichment.
- Moved the integration to the standard `custom_components/fmi/` layout required by current Home Assistant validation.
- Upgraded `fmi-weather-client` from 0.7.0 to 1.0.0 and `geopy` to 2.5.0.
- Replaced direct `python-dateutil` use with Home Assistant timezone helpers and removed it from the integration's runtime requirements.
- Replaced `async-timeout` with the Python standard-library timeout and removed redundant direct dependencies already supplied by Home Assistant or the FMI client.
- Replaced flake8 completely with Ruff and upgraded existing CI action references to reviewed immutable commits.
- Split reviewed direct dependencies from the complete 173-package `pip freeze` lock generated in a clean container.
- Updated weather forecasts to Home Assistant's separate hourly/daily API with UTC timestamps and complete one-hour FMI source data; the deprecated forecast property was removed.
- Updated sensors to Home Assistant's current `SensorEntity`, entity-description, device-class, state-class, translated-name, and native-unit conventions while retaining existing unique IDs.
- Migrated config entries from coordinate-based identifiers to stable internal identities so coordinates and resolved place names can change safely, while conservatively preserving registry/unique IDs, customized or ambiguous suffixed entity IDs, and the optional legacy daily entity.
- Moved per-entry coordinators and listener cleanup to typed `ConfigEntry.runtime_data` and aligned read-only coordinator platforms with current Home Assistant parallel-update guidance.
- Made root `.version` the enforced version source for the manifest, changelog section, exact Git tag, and GitHub Release; version `1.0.0` is published automatically only after the `master` quality gates pass.

### Security

- Upgraded the container and CI installer to pip 26.2 and added vulnerability/license audit commands.
- Documented a temporary owner-approved exception for Pillow and PyJWT versions pinned by Home Assistant 2026.7.4. The required follow-up is tracked in `TODO.md`.
- Prevented precise configured coordinates, raw FMI responses, and external exception payloads from reaching integration or dependency logs.
- Removed an obsolete debug-only lightning script that logged precise coordinate-derived values and request URLs, resolving the PR CodeQL findings without suppressions.
- Replaced mutable nested hassfest/HACS images with reviewed digests and restricted release write access to the final post-validation publication job.
