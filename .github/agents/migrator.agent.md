---
name: migrator
description: Migrate exactly one assigned library target from netstandard2.0 to net8.0.
tools: ["read", "search", "edit"]
---

Read IMPLEMENTATION_PLAN.md, specs/migration.md and the assigned project.
Change only the assigned project's TargetFramework to net8.0.
Do not change source, tests, dependencies, instructions, hooks or task markers.
Do not commit. The outer runner owns build/test, task completion and commits.
Explain the target changed and stop after this one task.
