import { mkdir, readFile, realpath, writeFile } from "node:fs/promises";
import { dirname, isAbsolute, relative, resolve } from "node:path";
import type { PermissionHandler } from "@microsoft/copilot-sdk";

export interface Story {
  id: string;
  title: string;
  description: string;
  acceptance: string[];
}

function object(value: unknown): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Tool arguments must be an object.");
  }
  return value as Record<string, unknown>;
}

export function artifactPath(root: string, path: unknown): string {
  if (typeof path !== "string" ||
      !["specs/STORY-142/spec.md", "specs/STORY-142/tasks.md"].includes(path)) {
    throw new Error("Only STORY-142 spec.md and tasks.md under specs/ may be written.");
  }
  const target = resolve(root, path);
  if (isAbsolute(relative(root, target)) || relative(root, target).startsWith("..")) {
    throw new Error("Artifact escapes workspace.");
  }
  return target;
}

export async function getStory(fixture: string, args: unknown): Promise<Story> {
  const input = object(args);
  if (input.id !== "STORY-142") throw new Error("Unknown story id.");
  const story: unknown = JSON.parse(await readFile(fixture, "utf8"));
  const value = object(story);
  if (value.id !== input.id || typeof value.title !== "string" ||
      typeof value.description !== "string" || !Array.isArray(value.acceptance) ||
      !value.acceptance.every((a: unknown) => typeof a === "string")) {
    throw new Error("Invalid story fixture.");
  }
  return {
    id: value.id, title: value.title, description: value.description,
    acceptance: value.acceptance,
  };
}

export async function writeArtifact(root: string, args: unknown): Promise<string> {
  const input = object(args);
  const target = artifactPath(root, input.path);
  if (typeof input.content !== "string" || !input.content.trim() || input.content.length > 20000) {
    throw new Error("Artifact must be nonempty Markdown within 20,000 characters.");
  }
  // Refuse symlinked parents before creating any nested directory.
  const canonicalRoot = await realpath(root);
  const specs = resolve(root, "specs");
  const canonicalSpecs = await realpath(specs);
  if (canonicalSpecs !== resolve(canonicalRoot, "specs")) {
    throw new Error("Symlinked artifact directories are denied.");
  }
  await mkdir(dirname(target), { recursive: true });
  if (await realpath(dirname(target)) !== resolve(canonicalRoot, "specs/STORY-142")) {
    throw new Error("Symlinked artifact directories are denied.");
  }
  await writeFile(target, input.content, { flag: "wx" });
  return `Written ${input.path}`;
}

export const permissionHandler: PermissionHandler = (request) => {
  if (request.managedApprovalRequired) {
    return { kind: "reject", feedback: "Managed approval requires the owning user." };
  }
  if (request.kind === "custom-tool") {
    try {
      const args = object(request.args);
      if (request.toolName === "get_story" && args.id === "STORY-142") {
        return { kind: "approve-once" };
      }
      if (request.toolName === "write_artifact") {
        artifactPath("/workspace", args.path);
        return { kind: "approve-once" };
      }
    } catch {
      return { kind: "reject", feedback: "Invalid or out-of-scope custom-tool arguments." };
    }
  }
  return { kind: "reject", feedback: "Only scoped story/artifact tools are permitted." };
};

export function renderArtifacts(story: Story): { spec: string; tasks: string } {
  return {
    spec: `# ${story.id}: ${story.title}\n\n${story.description}\n\n## Acceptance criteria\n${story.acceptance.map((a, i) => `- AC${i + 1}: ${a}`).join("\n")}\n\n## Clarification\nCumulative cap; reject fractional cents. In-memory audit only in this demo.\n`,
    tasks: `# ${story.id} tasks\n\n- [ ] T1: Characterize full refunds and rejection invariants (AC1, AC3).\n- [ ] T2: Test and implement cumulative partial-refund policy and decimal precision (AC2, AC5).\n- [ ] T3: Validate null input and audit identity before mutation (AC3, AC4).\n- [ ] T4: Review AC1-AC5 and run characterization tests.\n`,
  };
}
