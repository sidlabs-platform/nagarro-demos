import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, symlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import test from "node:test";
import { artifactPath, getStory, permissionHandler, renderArtifacts, writeArtifact } from "./tools.js";

test("story produces traceable spec and ordered test-first tasks", async () => {
  const story = await getStory(resolve("../fixtures/story.json"), { id: "STORY-142" });
  const artifacts = renderArtifacts(story);
  assert.match(artifacts.spec, /AC4/);
  assert.match(artifacts.tasks, /T1: Characterize/);
  await assert.rejects(getStory(resolve("../fixtures/story.json"), { id: "UNKNOWN" }), /Unknown/);
});

test("artifact writer rejects traversal, absolute paths, empty content and overwrite", async () => {
  const root = await mkdtemp(resolve(tmpdir(), "delivery-tools-"));
  try {
    await mkdir(resolve(root, "specs"));
    assert.throws(() => artifactPath(root, "../escape.md"), /Only/);
    assert.throws(() => artifactPath(root, "/tmp/escape.md"), /Only/);
    assert.throws(() => artifactPath(root, "specs/other/spec.md"), /Only/);
    await assert.rejects(writeArtifact(root, { path: "specs/STORY-142/spec.md", content: "" }), /nonempty/);
    await writeArtifact(root, { path: "specs/STORY-142/spec.md", content: "# Story\n" });
    await assert.rejects(writeArtifact(root, { path: "specs/STORY-142/spec.md", content: "replace" }), /EEXIST/);
    assert.equal(await readFile(resolve(root, "specs/STORY-142/spec.md"), "utf8"), "# Story\n");
  } finally {
    await rm(root, { recursive: true });
  }
});

test("symlink parent cannot escape artifact root", async () => {
  const root = await mkdtemp(resolve(tmpdir(), "delivery-symlink-"));
  const outside = await mkdtemp(resolve(tmpdir(), "delivery-outside-"));
  try {
    await symlink(outside, resolve(root, "specs"));
    await assert.rejects(writeArtifact(root, { path: "specs/STORY-142/spec.md", content: "bad" }), /Symlinked/);
  } finally {
    await rm(root, { recursive: true });
    await rm(outside, { recursive: true });
  }
});

test("permission handler approves only scoped custom calls and rejects built-ins", () => {
  const invocation = { sessionId: "test", managedSettingsEnabled: false };
  assert.deepEqual(permissionHandler({ kind: "custom-tool", toolName: "get_story", toolDescription: "", args: { id: "STORY-142" } }, invocation), { kind: "approve-once" });
  assert.deepEqual(permissionHandler({ kind: "custom-tool", toolName: "write_artifact", toolDescription: "", args: { path: "specs/STORY-142/tasks.md" } }, invocation), { kind: "approve-once" });
  assert.match(JSON.stringify(permissionHandler({ kind: "custom-tool", toolName: "write_artifact", toolDescription: "", args: { path: "../escape.md" } }, invocation)), /reject/);
  assert.match(JSON.stringify(permissionHandler({ kind: "custom-tool", toolName: "shell", toolDescription: "", args: {} }, invocation)), /reject/);
});
