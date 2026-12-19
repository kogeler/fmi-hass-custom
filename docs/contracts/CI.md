<!-- Copyright (c) 2026 kogeler. SPDX-License-Identifier: MIT. -->

# Continuous Integration And Release Contract

## Assertions

### `CIR-001` — Workflow topology is minimal, event-driven, and immutable

**Contract:** The repository MUST contain only the reviewed CI, dependency-submission, PR-body,
release, and PR test-build workflows; none MAY use a schedule. External actions MUST use full
commit SHAs and executable images MUST use immutable digests. Checkout credentials MUST NOT
persist.

**Evidence:**

- [`test_workflow_set_is_minimal_event_driven_and_fully_pinned`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_workflow_set_is_minimal_event_driven_and_fully_pinned`

### `CIR-002` — Quality and networked gates have separate failure boundaries

**Contract:** The aggregate quality job MUST run through `make ci`, which acquires immutable
validator images, executes the complete repository check graph, and enforces the reviewed online
dependency audit. Bounded live FMI, hassfest, HACS, dependency review, CodeQL, stable
compatibility, prerelease compatibility, and version checks MUST remain separately visible jobs.
Stable compatibility MUST block; prerelease MUST remain informational.

**Evidence:**

- [`test_ci_uses_make_rootless_podman_and_independent_image_caches`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_ci_uses_make_rootless_podman_and_independent_image_caches`
- [`test_ci_preserves_hacs_security_and_compatibility_gates`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_ci_preserves_hacs_security_and_compatibility_gates`

### `CIR-003` — CI write permissions are job-scoped and minimal

**Contract:** Reusable CI MUST request read-only contents and MUST NOT request `contents: write`.
Only the CodeQL matrix MAY receive `security-events: write`; dependency submission, final release
publication, and `CIR-012` test builds MAY receive `contents: write` only in their dedicated jobs.

**Evidence:**

- [`test_ci_write_permissions_are_confined_to_codeql`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_ci_write_permissions_are_confined_to_codeql`
- [`test_dependency_submission_has_a_separate_trusted_write_boundary`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_dependency_submission_has_a_separate_trusted_write_boundary`
- [`test_release_reuses_ci_and_writes_only_in_publish_job`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_release_reuses_ci_and_writes_only_in_publish_job`
- [`test_test_build_publishes_only_for_same_repository_version_raises`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_test_build_publishes_only_for_same_repository_version_raises`

### `CIR-004` — PR-body automation writes only for same-repository pull requests

**Contract:** No workflow MAY use `pull_request_target`. `pr-body.yml` MUST run on `pull_request`
only when the head repository is this repository, so the pull-request write token never reaches
fork code; fork pull-request bodies stay unchanged. It MUST hold only read-only contents and
pull-request write permission, use no secrets or package installs, build the managed section from
the exact head's bounded `CHANGELOG.md`, and recheck update races. The generated section MUST join
wrapped changelog lines, because GitHub renders single newlines in PR bodies as hard breaks.

**Evidence:**

- [`test_pr_body_is_a_same_repository_metadata_write_boundary`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_pr_body_is_a_same_repository_metadata_write_boundary`
- [`test_workflow_syncs_only_same_repository_heads_and_rechecks_races`](../../tests/test_pr_body.py) — `tests/test_pr_body.py::test_workflow_syncs_only_same_repository_heads_and_rechecks_races`
- [`test_rejects_body_above_github_limit`](../../tests/test_pr_body.py) — `tests/test_pr_body.py::test_rejects_body_above_github_limit`
- [`test_joins_wrapped_changelog_lines_for_github`](../../tests/test_pr_body.py) — `tests/test_pr_body.py::test_joins_wrapped_changelog_lines_for_github`

### `CIR-005` — Release version has one human-maintained owner

**Contract:** `.version` MUST be canonical `X.Y.Z` and is the only human-maintained release version;
manifest version MUST be its synchronized mirror, and the version MUST have a matching non-empty
dated changelog section. Every candidate MUST NOT have a lower version than its exact base. An
unchanged version is a non-release change; a greater version makes the candidate release-bearing.
The owner decides whether a change is released, so CI MUST NOT require an increase.

**Evidence:**

- [`test_rejects_noncanonical_versions`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_rejects_noncanonical_versions`
- [`test_requires_manifest_to_match_version`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_requires_manifest_to_match_version`
- [`test_requires_matching_nonempty_changelog_section`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_requires_matching_nonempty_changelog_section`
- [`test_rejects_version_decrease`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_rejects_version_decrease`
- [`test_accepts_unchanged_or_increased_version`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_accepts_unchanged_or_increased_version`
- [`test_unchanged_version_still_requires_synchronized_metadata`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_unchanged_version_still_requires_synchronized_metadata`
- [`test_version_job_compares_exact_base_and_head_through_make`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_version_job_compares_exact_base_and_head_through_make`

### `CIR-006` — Publication reuses exact gated state and never rewrites conflict

**Contract:** A version-incrementing direct `master` push MUST pass reusable CI before its sole
write-enabled publish job publishes the stable Release with an exact lightweight tag. Publication
MUST first create or reuse an unpublished draft at that commit, attach the `CIR-011` asset built
from it, and verify the asset's upload state, size, and digest; only then MAY the draft become a
published Release, so a failed upload leaves nothing installable. A rerun MUST reuse that draft,
replace its incomplete assets, remove duplicate drafts, and retarget it to the newly gated commit.
A matching published Release with its asset MUST be a read-only no-op; a conflicting tag, target,
title, notes, state, or asset on a published Release MUST fail without modifying it. The release
state MUST fail, rather than skip, for a published Release whose tagged `hacs.json` declares a ZIP
asset that is not attached and uploaded. Release notes MUST use only the matching changelog section,
with wrapped lines joined, and a tag-stable full-changelog link.

**Evidence:**

- [`test_release_reuses_ci_and_writes_only_in_publish_job`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_release_reuses_ci_and_writes_only_in_publish_job`
- [`test_release_publishes_the_built_asset_through_the_shared_module`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_release_publishes_the_built_asset_through_the_shared_module`
- [`test_publication_attaches_the_verified_asset_to_a_draft_before_publishing`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_publication_attaches_the_verified_asset_to_a_draft_before_publishing`
- [`test_failed_upload_leaves_only_an_unpublished_draft`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_failed_upload_leaves_only_an_unpublished_draft`
- [`test_rerun_repairs_a_broken_draft_and_retargets_it`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_rerun_repairs_a_broken_draft_and_retargets_it`
- [`test_matching_publication_is_a_read_only_no_op`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_matching_publication_is_a_read_only_no_op`
- [`test_published_release_is_never_modified_on_conflict`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_published_release_is_never_modified_on_conflict`
- [`test_release_state_runs_gates_until_a_complete_publication_exists`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_release_state_runs_gates_until_a_complete_publication_exists`
- [`test_release_state_fails_for_a_published_release_without_its_asset`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_release_state_fails_for_a_published_release_without_its_asset`
- [`test_release_state_accepts_a_release_whose_tag_installs_from_the_tree`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_release_state_accepts_a_release_whose_tag_installs_from_the_tree`
- [`test_publication_refuses_another_repository`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_publication_refuses_another_repository`
- [`test_release_notes_use_only_matching_section_and_full_link`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_release_notes_use_only_matching_section_and_full_link`
- [`test_release_notes_join_wrapped_changelog_lines`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_release_notes_join_wrapped_changelog_lines`
- [`test_repository_metadata_is_release_ready`](../../tests/test_release_version.py) — `tests/test_release_version.py::test_repository_metadata_is_release_ready`

### `CIR-007` — Dependency submission is a direct-master-only write boundary

**Contract:** Dependency submission MUST trigger only on direct `master` push, generate three
validated manifests offline without a token, and submit them with only its job-scoped standard
`GITHUB_TOKEN`. PR, manual, and reusable release invocation MUST NOT enter this boundary.

**Evidence:**

- [`test_dependency_submission_has_a_separate_trusted_write_boundary`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_dependency_submission_has_a_separate_trusted_write_boundary`
- [`test_snapshot_contains_all_three_exact_lock_graphs`](../../tests/test_dependency_snapshot.py) — `tests/test_dependency_snapshot.py::test_snapshot_contains_all_three_exact_lock_graphs`

### `CIR-008` — HACS distribution metadata and payload layout remain stable

**Contract:** HACS metadata MUST retain the reviewed repository name/country, hidden default
branch, rendered README, current installation floor, and standard `custom_components/fmi` payload,
and MUST declare a ZIP release whose filename is the domain followed by `.zip`.
The manifest MUST declare the reviewed Home Assistant integration category.
Only a published stable GitHub Release tag MAY represent an offered integration version; the only
other published Releases MAY be the `CIR-012` test-build pre-releases. Distributed code MUST
import from a clean copied integration tree.

**Evidence:**

- [`test_hacs_repository_metadata_and_brand`](../../tests/test_distribution.py) — `tests/test_distribution.py::test_hacs_repository_metadata_and_brand`
- [`test_marketplace_orders_test_builds_below_their_stable_release`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_marketplace_orders_test_builds_below_their_stable_release`
- [`test_standard_custom_component_layout`](../../tests/test_layout.py) — `tests/test_layout.py::test_standard_custom_component_layout`
- [`test_copied_distribution_imports_from_empty_config`](../../tests/test_distribution.py) — `tests/test_distribution.py::test_copied_distribution_imports_from_empty_config`

### `CIR-009` — OCI caches are independent, atomic, and verified

**Contract:** Toolbox and resolver OCI archives MUST use separate OS-, architecture-, and
content-addressed cache keys. Saving MUST publish an archive only after a successful temporary
write, and loading MUST verify the expected content-derived image tag. Immutable external
validator images MUST NOT enter those writable caches.

**Evidence:**

- [`test_ci_uses_make_rootless_podman_and_independent_image_caches`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_ci_uses_make_rootless_podman_and_independent_image_caches`
- [`test_image_archives_are_content_addressed_atomic_and_verified`](../../tests/test_dependency_policy.py) — `tests/test_dependency_policy.py::test_image_archives_are_content_addressed_atomic_and_verified`
- [`test_workflow_set_is_minimal_event_driven_and_fully_pinned`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_workflow_set_is_minimal_event_driven_and_fully_pinned`

### `CIR-010` — One fixed-name job aggregates every required CI result

**Contract:** CI MUST contain one job named `meta` that needs every other CI job and always runs.
It MUST fail unless every needed job succeeded or was skipped, except that the informational
prerelease compatibility result MUST NOT block it. Branch protection MUST require only this check
so that it does not depend on individual job labels.

**Evidence:**

- [`test_meta_job_is_the_single_aggregate_required_check`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_meta_job_is_the_single_aggregate_required_check`

### `CIR-011` — The release asset is the reproducible root-level integration payload

**Contract:** `make release-zip` MUST build `fmi.zip` from every file of `custom_components/fmi`,
with those files at the archive root. Interpreter caches and editor metadata MUST be left out; a
test-looking file inside the integration MUST fail the build instead of being dropped silently.
Entries MUST be sorted with fixed timestamps and modes so the same tree always yields the same
bytes. Verification MUST compare the archive with an independent listing of the source tree, MUST
fail unless the archived manifest declares the `fmi` domain and the `.version` release version, and
MUST report malformed archives as a verification error. The asset name MUST equal the `hacs.json`
filename, and `make check` MUST run the build.

**Evidence:**

- [`test_asset_holds_the_integration_at_its_root_and_matches_the_release`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_asset_holds_the_integration_at_its_root_and_matches_the_release`
- [`test_build_is_reproducible_and_drops_generated_files`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_build_is_reproducible_and_drops_generated_files`
- [`test_build_refuses_test_files_instead_of_dropping_them`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_build_refuses_test_files_instead_of_dropping_them`
- [`test_asset_name_matches_the_hacs_filename`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_asset_name_matches_the_hacs_filename`
- [`test_verification_rejects_a_broken_asset`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_verification_rejects_a_broken_asset`
- [`test_verification_rejects_a_version_other_than_the_release`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_verification_rejects_a_version_other_than_the_release`
- [`test_verification_rejects_a_non_reproducible_archive`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_verification_rejects_a_non_reproducible_archive`
- [`test_verification_reports_corrupt_data_and_sources_cleanly`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_verification_reports_corrupt_data_and_sources_cleanly`
- [`test_cli_builds_checks_and_reports_failures`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_cli_builds_checks_and_reports_failures`
- [`test_extracted_asset_imports_as_the_installed_integration`](../../tests/test_release_zip.py) — `tests/test_release_zip.py::test_extracted_asset_imports_as_the_installed_integration`
- [`test_release_publishes_the_built_asset_through_the_shared_module`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_release_publishes_the_built_asset_through_the_shared_module`

### `CIR-012` — Release pull requests publish temporary test-build pre-releases

**Contract:** `test-build.yml` MUST run only on `pull_request` events for heads in this repository,
so forks never receive its write token. When the head's `.version` differs from the base, the job
MUST pass `make version-check` against the base version, `make test-fast`, and `make release-zip`,
then publish the asset through the `CIR-006` draft-first path as a pre-release tagged
`X.Y.Z-beta.<run number>` at the head commit and marked with its pull request. It MUST NOT publish
for a head that is no longer the open pull request's head. Home Assistant Marketplace MUST order a
test build below the stable release of the same version, so merging offers that release as an
update. Publishing a test build MUST remove the earlier test builds of the same pull request;
closing the pull request or dropping the version raise MUST remove all of them, and publishing a
stable release MUST remove leftover test builds of that version. Removal MUST select only marked
pre-releases or drafts with test-build tags and MUST delete only their tags.

**Evidence:**

- [`test_test_build_publishes_only_for_same_repository_version_raises`](../../tests/test_ci_policy.py) — `tests/test_ci_policy.py::test_test_build_publishes_only_for_same_repository_version_raises`
- [`test_test_build_publishes_a_pre_release_and_replaces_older_builds`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_test_build_publishes_a_pre_release_and_replaces_older_builds`
- [`test_superseded_test_build_is_not_published`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_superseded_test_build_is_not_published`
- [`test_closing_a_pull_request_removes_only_its_test_builds`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_closing_a_pull_request_removes_only_its_test_builds`
- [`test_stable_publication_removes_leftover_test_builds_of_its_version`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_stable_publication_removes_leftover_test_builds_of_its_version`
- [`test_marketplace_orders_test_builds_below_their_stable_release`](../../tests/test_release_publication.py) — `tests/test_release_publication.py::test_marketplace_orders_test_builds_below_their_stable_release`
