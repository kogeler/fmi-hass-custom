<!-- Copyright (c) 2026 kogeler. SPDX-License-Identifier: MIT. -->

# HACS Repository And Release Maintenance

Normative HACS layout, release version, metadata synchronization, workflow gate, and publication
requirements are owned by [the CI and release contract](../contracts/CI.md), especially `CIR-005`,
`CIR-006`, `CIR-008`, `CIR-011`, and `CIR-012`.

## Release Preparation

1. Read the current release only from `.version` and verify the manifest is its generated mirror.
2. Decide whether the change is release-bearing under `HA_RELEASE_MAINTENANCE.md`.
3. For a release-bearing change, increment `.version`, run `make version-sync`, and add one matching
   dated changelog section whose entries follow the classes below.
4. Run `make version-check` and `make release-notes`; inspect the generated notes and full-changelog
   link.
5. Complete all local, live, dependency, security, and final moving-compatibility gates before the
   owner pushes.
6. Do not create a tag or Release manually. Verify the trusted direct-`master` workflow and its
   exact resulting publication.

## Testing A Release Pull Request On Home Assistant

Since releases install from the `fmi.zip` asset, Marketplace and HACS can install only versions
that have a published Release; a commit SHA no longer works. A pull request that raises `.version`
therefore gets a temporary test-build pre-release from the **PR test build** workflow (`CIR-012`).
This is manual acceptance only; it does not replace any repository gate. A pull request that keeps
the version gets no test build.

1. Push the release branch from this repository and wait for the **PR test build** workflow. Its
   run summary names the test-build tag, `X.Y.Z-beta.<run number>`, and shows the action to use.
   Every push replaces the previous test build of the pull request.
2. Create and download a Home Assistant backup.
3. In **Developer tools > Actions**, switch to YAML mode and perform:

   ```yaml
   action: update.install
   target:
     entity_id: update.fmi_update
   data:
     version: <test-build tag>
   ```

   Use the FMI update entity of the installation if its ID differs.
4. Restart Home Assistant and confirm that `custom_components/fmi/manifest.json` contains the
   candidate `.version`.
5. Return with the same action and `version: <latest release tag>`, then restart, or wait for the
   merge: the stable release of the same version is offered as an update over its test build. If
   the candidate migrated config-entry or registry state, restore the backup instead of
   downgrading. Entities that only the candidate created remain in the registry as unavailable
   and can be removed.

Test builds are public pre-releases. Home Assistant offers them only to installations that enabled
beta versions for FMI Weather, and GitHub notifies repository watchers who subscribed to releases.
Closing the pull request removes its test builds and their tags. If that cleanup fails, rerun the
failed job; the stable release also removes leftover test builds of its version.

## Changelog Classes

The changelog section becomes the published Release body, so classify each entry by its effect on
an installed integration rather than by the files it touches. Use only the classes that have
entries, in this order:

- `User-facing features`: new or changed behavior a user can see or use, such as entities, states,
  attributes, forecasts, configuration, options, or dashboard guidance.
- `Fixed`: corrected behavior that users could observe as wrong.
- `Runtime operation`: no visible UI or feature change, but the installed integration runs
  differently or is newly verified to keep running — Home Assistant platform compatibility,
  runtime dependency behavior, FMI request cadence, timeouts, availability, recovery, or resource
  use. State whether runtime code changed or the existing code was verified unchanged.
- `Security`: vulnerability, privacy, or disclosure changes. State whether the installed
  integration or only the development and test environment is affected.
- `Development and maintenance`: repository, test, CI, lock, toolchain, documentation, and
  type-only changes with no effect on a running installation, including shipped files whose
  runtime behavior is unchanged.

## Writing Changelog Entries

The changelog is written for a person reading the release notes in the Marketplace, HACS, or on
GitHub, who should understand within seconds what changed for them. Maintainers and agents get the
details from the Git history, contracts, and maintenance documentation, so the changelog does not
repeat them.

- State each change once, in the class of its main effect. Do not describe the same update again in
  another class; for example, a Home Assistant reference update is either verified runtime
  compatibility or development maintenance, not both.
- Keep an entry to one line where possible and never longer than two. Lead with what changed and,
  when it matters, what it means for the reader.
- Leave out mechanisms, reasons, internal history, and names of workflows, jobs, files, or tools,
  unless the reader needs one to act. Phrases such as "again", "now that", or "instead of" usually
  mark detail that belongs in the Git history.
- Merge related maintenance into one entry, such as all dependency, image, and action updates, and
  do not list their versions.
- Keep every fact the reader needs: anything they must do, may notice, or may be offered, and
  whether the installed integration or only the development environment is affected.
- Describe a feature that ships for the first time in one entry saying what was added.
- Before finishing, reread the section as that reader. Shorten or merge any entry that needs more
  than a quick read to tell what changed for them.

## Remote Repository Settings

The owner reviews remote settings before release because they are not stored in the checkout:

- repository remains public with issues enabled and appropriate Home Assistant/HACS topics;
- `master` protection uses the required checks from `CI.md`;
- Actions default token remains read-only;
- only the dedicated dependency-submission, final release, and PR test-build jobs receive
  contents-write;
- if immutable releases are enabled, they remain compatible because assets are attached to the
  draft before it is published;
- the separately visible HACS job validates the exact head repository/ref.

A release-branch push cannot publish. HACS, and the Marketplace that replaces it in Home Assistant
2026.11 and newer, consume the latest published GitHub Release/tag rather than treating the moving
hidden default branch as an ordinary downloadable version. Both read the same `hacs.json`.

Each Release carries the `fmi.zip` asset defined by `CIR-011`, and `hacs.json` names it, so HACS and
Marketplace install that asset and Marketplace shows its GitHub download count. Both read
`hacs.json` from the tag being installed, so Releases published before the asset existed keep
installing from their tagged tree and need no backfill.

After a release, confirm that the Release is published with `fmi.zip` attached and that the publish
log names the asset digest. If the publish job failed, the Release is still an unpublished draft:
rerun the failed jobs, and the workflow reuses and repairs that draft. Never upload, replace, or
delete an asset by hand. If the release state reports a published Release without its asset, which
only happens after a manual change, delete that Release and its tag, then rerun the workflow so it
publishes the version again through the normal gates.

## References

- [HACS repository and version rules](https://www.hacs.xyz/docs/publish/start/)
- [Marketplace publishing guide](https://contributors.home-assistant.io/marketplace/)
- [HACS integration layout and releases](https://www.hacs.xyz/docs/publish/integration/)
- [Home Assistant custom integration layout](https://developers.home-assistant.io/docs/creating_integration_file_structure/)
- [GitHub release API](https://docs.github.com/en/rest/releases/releases#create-a-release)
- [GitHub release asset API](https://docs.github.com/en/rest/releases/assets#upload-a-release-asset)
- [GitHub workflow-token behavior](https://docs.github.com/en/actions/concepts/security/github_token)
