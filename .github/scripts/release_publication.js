// Copyright (c) 2026 kogeler
// SPDX-License-Identifier: MIT

"use strict";

// GitHub Release publication shared by the trusted release workflow (CIR-006)
// and pull-request test builds (CIR-012). Workflows load this module with
// actions/github-script and pass its github, context, and core objects.

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const VERSION_PATTERN = /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$/;
const TEST_BUILD_TAG = /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-beta\.([1-9][0-9]*)$/;
const TEST_BUILD_MARKER = /<!-- fmi-pr-test-build:[1-9][0-9]* -->/;
const ASSET_FILENAME = /^[a-z0-9_]+\.zip$/;

function testBuildMarker(pullNumber) {
  return `<!-- fmi-pr-test-build:${pullNumber} -->`;
}

function isMissing(error) {
  return Boolean(error) && (error.status === 404 || error.status === 422);
}

function requireRepository(context, expected) {
  const repository = `${context.repo.owner}/${context.repo.repo}`;
  if (repository !== expected) {
    throw new Error(`Refusing to publish to unexpected repository ${repository}`);
  }
}

function parseVersion(value, source) {
  const version = String(value).trim();
  if (!VERSION_PATTERN.test(version)) {
    throw new Error(`${source} is not a stable X.Y.Z version`);
  }
  return version;
}

// The asset hacs.json names, or null when that tree installs without one.
function zipAssetName(manifest, source) {
  if (manifest === null || typeof manifest !== "object" || manifest.zip_release !== true) {
    return null;
  }
  if (typeof manifest.filename !== "string" || !ASSET_FILENAME.test(manifest.filename)) {
    throw new Error(`${source} declares zip_release without a usable .zip filename`);
  }
  return manifest.filename;
}

function digestOf(data) {
  return `sha256:${crypto.createHash("sha256").update(data).digest("hex")}`;
}

function assetMatches(asset, size, digest) {
  return (
    asset.state === "uploaded" &&
    asset.size === size &&
    (asset.digest === undefined || asset.digest === null || asset.digest === digest)
  );
}

async function tagCommit(github, repo, tag) {
  let response;
  try {
    response = await github.rest.git.getRef({ ...repo, ref: `tags/${tag}` });
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
  if (response.data.ref !== `refs/tags/${tag}` || response.data.object.type !== "commit") {
    throw new Error(`Tag ${tag} is not a lightweight tag of a commit`);
  }
  return response.data.object.sha;
}

async function publishedRelease(github, repo, tag) {
  try {
    return (await github.rest.repos.getReleaseByTag({ ...repo, tag })).data;
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
}

async function repositoryJson(github, repo, filePath, ref) {
  let response;
  try {
    response = await github.rest.repos.getContent({ ...repo, path: filePath, ref });
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
  const data = response.data;
  if (Array.isArray(data) || data.type !== "file" || data.encoding !== "base64") {
    throw new Error(`${filePath} at ${ref} is not a base64-encoded repository file`);
  }
  return Buffer.from(data.content.replace(/\n/g, ""), "base64").toString("utf8");
}

function listReleases(github, repo) {
  return github.paginate(github.rest.repos.listReleases, { ...repo, per_page: 100 });
}

function listAssets(github, repo, releaseId) {
  return github.paginate(github.rest.repos.listReleaseAssets, {
    ...repo,
    release_id: releaseId,
    per_page: 100,
  });
}

// Create or reuse an unpublished draft, attach the verified asset, and only
// then publish. A failure anywhere before the last step leaves a draft that
// nobody can install and that the next run reuses.
async function publishRelease({ github, context, core, release, asset }) {
  const repo = context.repo;
  const { tag, name, body, target, prerelease } = release;
  const size = asset.data.length;
  const digest = digestOf(asset.data);
  if (size === 0) throw new Error(`${asset.name} is empty`);

  const tagged = await tagCommit(github, repo, tag);
  if (tagged !== null && tagged !== target) {
    throw new Error(`Tag ${tag} already points to another commit`);
  }

  const published = await publishedRelease(github, repo, tag);
  if (published !== null) {
    if (
      tagged === null ||
      published.tag_name !== tag ||
      published.name !== name ||
      published.body !== body ||
      published.target_commitish !== target ||
      published.draft ||
      published.prerelease !== prerelease
    ) {
      throw new Error(`Release ${tag} metadata does not match this build`);
    }
    const attached = (await listAssets(github, repo, published.id)).filter(
      (candidate) => candidate.name === asset.name,
    );
    if (attached.length !== 1 || !assetMatches(attached[0], size, digest)) {
      throw new Error(
        `Published release ${tag} lacks the matching ${asset.name}; published releases are never modified`,
      );
    }
    core.notice(`Release ${published.html_url} already carries the matching ${asset.name}`);
    return published.html_url;
  }

  const drafts = (await listReleases(github, repo)).filter(
    (candidate) => candidate.draft && candidate.tag_name === tag,
  );
  const fields = { tag_name: tag, target_commitish: target, name, body, prerelease, draft: true };
  let draft;
  if (drafts.length === 0) {
    draft = (await github.rest.repos.createRelease({ ...repo, ...fields })).data;
  } else {
    for (const extra of drafts.slice(1)) {
      await github.rest.repos.deleteRelease({ ...repo, release_id: extra.id });
    }
    draft = (
      await github.rest.repos.updateRelease({ ...repo, release_id: drafts[0].id, ...fields })
    ).data;
  }

  let ready = false;
  for (const existing of await listAssets(github, repo, draft.id)) {
    if (existing.name !== asset.name) continue;
    if (!ready && assetMatches(existing, size, digest)) {
      ready = true;
    } else {
      await github.rest.repos.deleteReleaseAsset({ ...repo, asset_id: existing.id });
    }
  }
  if (!ready) {
    const response = await github.rest.repos.uploadReleaseAsset({
      ...repo,
      release_id: draft.id,
      name: asset.name,
      data: asset.data,
      headers: { "content-type": "application/zip", "content-length": size },
    });
    if (
      response.status !== 201 ||
      response.data.name !== asset.name ||
      !assetMatches(response.data, size, digest)
    ) {
      throw new Error(`Uploading ${asset.name} to draft ${tag} failed`);
    }
  }
  const attached = (await listAssets(github, repo, draft.id)).filter(
    (candidate) => candidate.name === asset.name,
  );
  if (attached.length !== 1 || !assetMatches(attached[0], size, digest)) {
    throw new Error(`Draft ${tag} does not carry exactly one verified ${asset.name}`);
  }

  const result = (
    await github.rest.repos.updateRelease({
      ...repo,
      release_id: draft.id,
      draft: false,
      make_latest: prerelease ? "false" : "true",
    })
  ).data;
  if (result.draft || result.tag_name !== tag || result.prerelease !== prerelease) {
    throw new Error(`Publishing release ${tag} returned an unexpected state`);
  }
  if ((await tagCommit(github, repo, tag)) !== target) {
    throw new Error(`Published release ${tag} is not tagged at ${target}`);
  }
  core.notice(`Published ${result.html_url} with ${asset.name} (${digest})`);
  return result.html_url;
}

// Remove test-build pre-releases, their drafts, and their tags. Stable
// releases and tags that are not test-build tags are never selected.
async function removeTestBuilds({ github, context, core, select }) {
  const repo = context.repo;
  const removed = [];
  for (const release of await listReleases(github, repo)) {
    if (!release.prerelease && !release.draft) continue;
    if (!TEST_BUILD_TAG.test(release.tag_name)) continue;
    if (!TEST_BUILD_MARKER.test(release.body || "")) continue;
    if (!select(release)) continue;
    try {
      await github.rest.repos.deleteRelease({ ...repo, release_id: release.id });
    } catch (error) {
      if (error.status !== 404) throw error;
    }
    try {
      await github.rest.git.deleteRef({ ...repo, ref: `tags/${release.tag_name}` });
    } catch (error) {
      if (!isMissing(error)) throw error;
    }
    removed.push(release.tag_name);
    core.notice(`Removed test build ${release.tag_name}`);
  }
  return removed;
}

// Release state for a direct master push: true when gates and publish must run.
async function releaseRequired({ github, context, core, expectedRepository }) {
  requireRepository(context, expectedRepository);
  const repo = context.repo;
  const versionText = await repositoryJson(github, repo, ".version", context.sha);
  if (versionText === null) throw new Error(".version is missing");
  const version = parseVersion(versionText, ".version");

  const release = await publishedRelease(github, repo, version);
  if (release === null) {
    core.notice(`No published release exists for ${version}; running release gates`);
    return true;
  }
  if (
    release.tag_name !== version ||
    release.name !== version ||
    release.draft ||
    release.prerelease
  ) {
    throw new Error(`Existing release ${version} is not a published stable release`);
  }
  const tagged = await tagCommit(github, repo, version);
  if (tagged === null) {
    throw new Error(`Published release ${version} has no matching Git tag`);
  }
  if (tagged !== release.target_commitish) {
    throw new Error(`Published release ${version} has a conflicting Git tag or target`);
  }

  const manifestText = await repositoryJson(github, repo, "hacs.json", tagged);
  const assetName = zipAssetName(
    manifestText === null ? null : JSON.parse(manifestText),
    `hacs.json at ${version}`,
  );
  if (assetName !== null) {
    const attached = (await listAssets(github, repo, release.id)).filter(
      (candidate) => candidate.name === assetName,
    );
    if (attached.length !== 1 || attached[0].state !== "uploaded" || !(attached[0].size > 0)) {
      throw new Error(
        `Published release ${version} lacks a usable ${assetName}; published releases are never modified`,
      );
    }
  }
  core.notice(`Release ${release.html_url} already exists; skipping release gates`);
  return false;
}

function readLocalInputs(environment) {
  const version = parseVersion(
    fs.readFileSync(environment.VERSION_PATH, "utf8"),
    environment.VERSION_PATH,
  );
  const assetName = zipAssetName(
    JSON.parse(fs.readFileSync(environment.HACS_PATH, "utf8")),
    environment.HACS_PATH,
  );
  if (assetName === null) {
    throw new Error(`${environment.HACS_PATH} must declare the zip release asset`);
  }
  const data = fs.readFileSync(path.join(environment.ARTIFACTS_PATH, assetName));
  return { version, asset: { name: assetName, data } };
}

// Publish the stable release of .version, then remove its leftover test builds.
async function publishStable({ github, context, core, environment = process.env }) {
  requireRepository(context, environment.EXPECTED_REPOSITORY);
  const { version, asset } = readLocalInputs(environment);
  const body = fs.readFileSync(environment.RELEASE_NOTES_PATH, "utf8");
  const url = await publishRelease({
    github,
    context,
    core,
    release: { tag: version, name: version, body, target: environment.TARGET_SHA, prerelease: false },
    asset,
  });
  await removeTestBuilds({
    github,
    context,
    core,
    select: (release) => release.tag_name.startsWith(`${version}-beta.`),
  });
  return url;
}

function pullRequest(context) {
  const pull = context.payload.pull_request;
  if (!pull || !Number.isInteger(pull.number) || pull.number < 1) {
    throw new Error("This event has no pull request");
  }
  return pull;
}

// Publish the pull request head as a test-build pre-release and remove the
// test builds it supersedes.
async function publishTestBuild({ github, context, core, environment = process.env }) {
  requireRepository(context, environment.EXPECTED_REPOSITORY);
  const pull = pullRequest(context);
  if (!Number.isInteger(context.runNumber) || context.runNumber < 1) {
    throw new Error("The workflow run number is not a positive integer");
  }
  const { version, asset } = readLocalInputs(environment);
  const tag = `${version}-beta.${context.runNumber}`;
  const target = pull.head.sha;
  const marker = testBuildMarker(pull.number);
  const current = (
    await github.rest.pulls.get({ ...context.repo, pull_number: pull.number })
  ).data;
  if (current.state !== "open" || current.head.sha !== target) {
    core.notice(`Pull request #${pull.number} moved on from ${target}; not publishing ${tag}`);
    return null;
  }
  const body = [
    `Automatic test build of pull request #${pull.number} at ${target}.`,
    "",
    "This is not a supported release. Install it only to test the pull request; it is " +
      "removed when the pull request is updated or closed.",
    "",
    marker,
    "",
  ].join("\n");
  await publishRelease({
    github,
    context,
    core,
    release: { tag, name: `${tag} (PR #${pull.number})`, body, target, prerelease: true },
    asset,
  });
  await removeTestBuilds({
    github,
    context,
    core,
    select: (release) => release.body.includes(marker) && release.tag_name !== tag,
  });
  await core.summary
    .addHeading(`Test build ${tag}`, 2)
    .addRaw(
      `Pull request #${pull.number} is published as the pre-release ${tag}. ` +
        "Install it on Home Assistant with this action, then restart:",
      true,
    )
    .addCodeBlock(
      [
        "action: update.install",
        "target:",
        "  entity_id: update.fmi_update",
        "data:",
        `  version: ${tag}`,
      ].join("\n"),
      "yaml",
    )
    .write();
  return tag;
}

// Remove every test build of the pull request, when it closes or stops
// raising the version.
async function removePullTestBuilds({ github, context, core, environment = process.env }) {
  requireRepository(context, environment.EXPECTED_REPOSITORY);
  const marker = testBuildMarker(pullRequest(context).number);
  return removeTestBuilds({
    github,
    context,
    core,
    select: (release) => release.body.includes(marker),
  });
}

module.exports = {
  publishRelease,
  publishStable,
  publishTestBuild,
  releaseRequired,
  removePullTestBuilds,
  removeTestBuilds,
  testBuildMarker,
  zipAssetName,
};
