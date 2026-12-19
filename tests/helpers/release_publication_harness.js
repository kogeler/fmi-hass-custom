// Copyright (c) 2026 kogeler
// SPDX-License-Identifier: MIT

"use strict";

// Runs one export of .github/scripts/release_publication.js against an
// in-memory GitHub repository. Reads a JSON scenario on stdin and writes the
// outcome, final state, and call log as JSON on stdout.

const crypto = require("node:crypto");
const path = require("node:path");

const publication = require(
  path.join(__dirname, "..", "..", ".github", "scripts", "release_publication.js"),
);

function failure(status, message) {
  return Object.assign(new Error(message), { status });
}

function digestOf(data) {
  return `sha256:${crypto.createHash("sha256").update(data).digest("hex")}`;
}

function fakeGitHub(state, faults, calls) {
  let nextId = 1000;
  const releases = () => state.releases;
  const byId = (id) => releases().find((release) => release.id === id);
  const publicRelease = (release) => {
    const { assets, ...rest } = release;
    return { ...rest, html_url: `https://github.test/releases/${release.tag_name}` };
  };
  const tagOnPublish = (release) => {
    if (!release.draft && !(release.tag_name in state.tags)) {
      state.tags[release.tag_name] = release.target_commitish;
    }
  };
  const record = (name, handler) => async (params) => {
    calls.push(name);
    return handler(params || {});
  };

  return {
    paginate: async (method, params) => (await method(params)).data,
    rest: {
      git: {
        getRef: record("getRef", ({ ref }) => {
          const tag = ref.replace(/^tags\//, "");
          if (!(tag in state.tags)) throw failure(404, "Not Found");
          return {
            data: { ref: `refs/tags/${tag}`, object: { type: "commit", sha: state.tags[tag] } },
          };
        }),
        deleteRef: record("deleteRef", ({ ref }) => {
          const tag = ref.replace(/^tags\//, "");
          if (!(tag in state.tags)) throw failure(422, "Reference does not exist");
          delete state.tags[tag];
          return { status: 204 };
        }),
      },
      pulls: {
        get: record("getPull", ({ pull_number }) => {
          const pull = (state.pulls || {})[String(pull_number)];
          if (!pull) throw failure(404, "Not Found");
          return { data: pull };
        }),
      },
      repos: {
        getContent: record("getContent", ({ path: filePath, ref }) => {
          const key = `${ref}:${filePath}`;
          if (!(key in state.contents)) throw failure(404, "Not Found");
          return {
            data: {
              type: "file",
              encoding: "base64",
              content: Buffer.from(state.contents[key]).toString("base64"),
            },
          };
        }),
        getReleaseByTag: record("getReleaseByTag", ({ tag }) => {
          const release = releases().find((item) => !item.draft && item.tag_name === tag);
          if (!release) throw failure(404, "Not Found");
          return { data: publicRelease(release) };
        }),
        listReleases: record("listReleases", () => ({
          data: releases().map(publicRelease),
        })),
        createRelease: record("createRelease", (params) => {
          const release = {
            id: nextId++,
            tag_name: params.tag_name,
            target_commitish: params.target_commitish,
            name: params.name,
            body: params.body,
            draft: Boolean(params.draft),
            prerelease: Boolean(params.prerelease),
            assets: [],
          };
          state.releases.push(release);
          tagOnPublish(release);
          return { data: publicRelease(release) };
        }),
        updateRelease: record("updateRelease", (params) => {
          const release = byId(params.release_id);
          if (!release) throw failure(404, "Not Found");
          for (const key of ["tag_name", "target_commitish", "name", "body", "draft", "prerelease"]) {
            if (key in params) release[key] = params[key];
          }
          tagOnPublish(release);
          return { data: publicRelease(release) };
        }),
        deleteRelease: record("deleteRelease", ({ release_id }) => {
          const index = releases().findIndex((release) => release.id === release_id);
          if (index < 0) throw failure(404, "Not Found");
          releases().splice(index, 1);
          return { status: 204 };
        }),
        listReleaseAssets: record("listReleaseAssets", ({ release_id }) => {
          const release = byId(release_id);
          if (!release) throw failure(404, "Not Found");
          return { data: release.assets.map((asset) => ({ ...asset })) };
        }),
        deleteReleaseAsset: record("deleteReleaseAsset", ({ asset_id }) => {
          for (const release of releases()) {
            const index = release.assets.findIndex((asset) => asset.id === asset_id);
            if (index >= 0) {
              release.assets.splice(index, 1);
              return { status: 204 };
            }
          }
          throw failure(404, "Not Found");
        }),
        uploadReleaseAsset: record("uploadReleaseAsset", ({ release_id, name, data, headers }) => {
          const release = byId(release_id);
          if (!release) throw failure(404, "Not Found");
          if (headers["content-type"] !== "application/zip") {
            throw failure(415, "Unexpected content type");
          }
          if (faults.upload === "error") throw failure(502, "Bad Gateway");
          const asset = {
            id: nextId++,
            name,
            size: data.length,
            state: faults.upload === "starter" ? "starter" : "uploaded",
            digest: digestOf(data),
          };
          release.assets.push(asset);
          if (faults.upload === "starter") throw failure(502, "Bad Gateway");
          return { status: 201, data: { ...asset } };
        }),
      },
    },
  };
}

function fakeCore(log) {
  const summary = {
    addHeading(text) {
      log.summary.push(text);
      return summary;
    },
    addRaw(text) {
      log.summary.push(text);
      return summary;
    },
    addCodeBlock(text) {
      log.summary.push(text);
      return summary;
    },
    async write() {
      return summary;
    },
  };
  return {
    notice: (message) => log.notices.push(String(message)),
    warning: (message) => log.warnings.push(String(message)),
    info: () => {},
    summary,
  };
}

async function main() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  const scenario = JSON.parse(Buffer.concat(chunks).toString("utf8"));
  const state = {
    releases: [],
    tags: {},
    contents: {},
    pulls: {},
    ...scenario.state,
  };
  const calls = [];
  const log = { notices: [], warnings: [], summary: [] };
  const github = fakeGitHub(state, scenario.faults || {}, calls);
  const core = fakeCore(log);
  const context = {
    repo: { owner: "kogeler", repo: "fmi-hass-custom" },
    sha: "0".repeat(40),
    runNumber: 1,
    payload: {},
    ...scenario.context,
  };
  const args = { github, context, core, ...(scenario.args || {}) };
  if (args.asset) {
    args.asset = { name: args.asset.name, data: Buffer.from(args.asset.base64, "base64") };
  }
  if (scenario.call === "removeTestBuilds") {
    const prefix = scenario.selectTagPrefix || "";
    args.select = (release) => release.tag_name.startsWith(prefix);
  }

  const outcome = { ok: true, result: null, error: null };
  try {
    outcome.result = await publication[scenario.call](args);
  } catch (error) {
    outcome.ok = false;
    outcome.error = error.message;
  }
  process.stdout.write(JSON.stringify({ ...outcome, state, calls, ...log }));
}

main().catch((error) => {
  process.stderr.write(`${error.stack}\n`);
  process.exitCode = 2;
});
