"""Disposable exercise preparation and bounded migration runner."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PLAN = "IMPLEMENTATION_PLAN.md"
PROJECTS = [
    "src/OrderDomain/OrderDomain.csproj",
    "src/RefundRules/RefundRules.csproj",
    "src/AuditTrail/AuditTrail.csproj",
]
CODEC = "src/AuditTrail/RefundAuditCodec.cs"
MIGRATION_TASKS = [
    {"id": "M1", "project": PROJECTS[2], "writable": [PROJECTS[2], CODEC]},
    {"id": "M2", "project": PROJECTS[1], "writable": [PROJECTS[1]]},
    {"id": "M3", "project": PROJECTS[0], "writable": [PROJECTS[0]]},
]
GUARD = "        if (order is null) throw new ArgumentNullException(nameof(order));\n"
TRAILER = "Co-authored-by: Copilot App <223556219+Copilot@users.noreply.github.com>"


def run(args, cwd, **kwargs):
    return subprocess.run(args, cwd=cwd, check=True, timeout=kwargs.pop("timeout", 180), **kwargs)


def run_agent(args, workspace, log, timeout):
    # Stream to disk so a timeout still leaves useful evidence and no orphaned child.
    with log.open("w") as output:
        process = subprocess.Popen(args, cwd=workspace, stdout=output, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            import signal
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
            raise
        if code:
            raise subprocess.CalledProcessError(code, args)
    return log.read_text()


def gate(workspace):
    run(["dotnet", "build", "tests/Delivery.Tests/Delivery.Tests.csproj", "--nologo", "--verbosity", "quiet"], workspace)
    run(["dotnet", "test", "tests/Delivery.Tests/Delivery.Tests.csproj", "--no-build", "--nologo", "--verbosity", "quiet"], workspace)


def prepare(kind):
    base = ROOT / ".demo-workspaces"
    base.mkdir(exist_ok=True)
    import tempfile
    workspace = Path(tempfile.mkdtemp(prefix=kind + "-", dir=base))
    for name in ("src", "tests", "specs", "fixtures", "scripts", ".github", ".specify"):
        shutil.copytree(ROOT / name, workspace / name, ignore=shutil.ignore_patterns("bin", "obj", "__pycache__"))
    for name in ("AGENTS.md", ".gitignore", PLAN):
        shutil.copy2(ROOT / name, workspace / name)
    if kind == "review":
        for name in ("src/AuditTrail/OrderService.cs", "src/RefundRules/RefundPolicy.cs"):
            path = workspace / name
            path.write_text(path.read_text().replace(GUARD, "", 1))
        path = workspace / "specs/001-partial-refunds/tasks.md"
        path.write_text(path.read_text().replace("[x] T3", "[ ] T3"))
    if kind == "spec":
        # Demo 1 precedes the policy demo; official framework scripts need shell.
        (workspace / ".github/hooks/policy.json").unlink()
    for path in PROJECTS:
        file = workspace / path
        file.write_text(file.read_text().replace("<TargetFramework>net8.0</TargetFramework>", "<TargetFramework>netstandard2.0</TargetFramework>"))
    if kind == "migration":
        shutil.copy2(ROOT / "fixtures/migration/RefundAuditCodec.legacy.cs.txt",
                     workspace / "src/AuditTrail/RefundAuditCodec.cs")
        shutil.copy2(ROOT / "fixtures/migration/MigrationCodecTests.cs.txt",
                     workspace / "tests/Delivery.Tests/MigrationCodecTests.cs")
    (workspace / ".demo-owned").write_text("Synthetic exercise; local commits only.\n")
    run(["git", "init", "--quiet", "--initial-branch", "demo"], workspace)
    run(["git", "config", "user.name", "Demo Presenter"], workspace)
    run(["git", "config", "user.email", "demo@example.invalid"], workspace)
    run(["git", "add", "."], workspace)
    run(["git", "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", f"Synthetic {kind} baseline\n\n{TRAILER}"], workspace)
    return workspace


def require_workspace(path):
    workspace = Path(path).resolve()
    if not workspace.is_relative_to(ROOT / ".demo-workspaces") or not (workspace / ".demo-owned").is_file():
        raise ValueError("Use a disposable workspace produced by prepare; never run against your main checkout.")
    return workspace


def fix_review(workspace):
    for name, anchor in [
        ("src/AuditTrail/OrderService.cs", "    public void Refund(Order order, decimal amount, string actor, string reason)\n    {\n"),
        ("src/RefundRules/RefundPolicy.cs", "    public bool CanRefund(Order order, decimal amount)\n    {\n"),
    ]:
        path = workspace / name
        source = path.read_text()
        if GUARD not in source:
            if anchor not in source:
                raise ValueError("Unexpected review fixture")
            path.write_text(source.replace(anchor, anchor + GUARD, 1))
    gate(workspace)
    diff = run(["git", "--no-pager", "diff"], workspace, capture_output=True, text=True).stdout
    (workspace / "review-fixed.patch").write_text(diff)


def live_review(workspace, model):
    if not model:
        raise ValueError("Live review exercise requires --model.")
    reports = workspace / "reports"
    reports.mkdir(exist_ok=True)
    paths = ["src/AuditTrail/OrderService.cs", "src/RefundRules/RefundPolicy.cs"]
    prompt = (
        "Implement task T3 from specs/001-partial-refunds/tasks.md in this staged exercise. "
        "Restore explicit null guards in OrderService.Refund and RefundPolicy.CanRefund. "
        "Do not edit tests. Then delegate to the reviewer custom subagent to review the "
        "changed files using nagarro-review. Address relevant findings. "
        "Do not claim tests passed; the outer script runs them."
    )
    output = run_agent(cli_args("implementer", model, prompt, workspace, paths), workspace,
                       reports / "review-live.log", 300)
    print(output)
    gate(workspace)
    (reports / "review-fixed.patch").write_text(run(["git", "--no-pager", "diff"], workspace, capture_output=True, text=True).stdout)


def compilation_inputs(workspace):
    paths = set()
    for directory in ("src", "tests"):
        for root, directories, files in os.walk(workspace / directory):
            directories[:] = [name for name in directories if name.lower() not in ("bin", "obj")]
            for name in files:
                path = Path(root) / name
                if path.suffix.lower() in (".cs", ".csproj", ".props", ".targets", ".resx"):
                    paths.add(path.relative_to(workspace).as_posix())
    return paths


def snapshot(workspace):
    tracked = run(["git", "ls-files", "-z"], workspace, capture_output=True).stdout.decode().split("\0")
    paths = set(filter(None, tracked)) | compilation_inputs(workspace)
    return {p: (workspace / p).read_bytes() for p in paths}


def check_migration(before, workspace, project):
    after = snapshot(workspace)
    expected = before[project].replace(b"<TargetFramework>netstandard2.0</TargetFramework>", b"<TargetFramework>net8.0</TargetFramework>")
    if expected == before[project] or after[project] != expected:
        raise ValueError("Migration must be the exact assigned target-framework change.")
    allowed = {project}
    if project == PROJECTS[2]:
        allowed.add(CODEC)
        source = after.get(CODEC, b"")
        if source == before.get(CODEC) or b"System.Text.Json" not in source or b"DataContractJsonSerializer" in source:
            raise ValueError("M1 must replace the legacy serializer with System.Text.Json.")
    if set(after) != set(before) or any(after[p] != content for p, content in before.items() if p not in allowed):
        raise ValueError("Agent changed files outside the assigned migration target.")
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"], workspace, capture_output=True, text=True).stdout.strip()
    if untracked:
        raise ValueError("Unexpected untracked files: " + untracked)


def restore_attempt(workspace, before):
    # Restore only this runner's isolated workspace, never the user's checkout.
    for path, content in before.items():
        (workspace / path).parent.mkdir(parents=True, exist_ok=True)
        (workspace / path).write_bytes(content)
    run(["git", "restore", "--staged", "."], workspace)
    untracked = run(["git", "ls-files", "--others", "--exclude-standard", "-z"], workspace, capture_output=True).stdout.decode().split("\0")
    extra = set(filter(None, untracked)) | (compilation_inputs(workspace) - set(before))
    for name in extra:
        path = (workspace / name).resolve()
        if path.is_relative_to(workspace) and path.is_file():
            path.unlink()


def cli_args(agent, model, prompt, workspace, writable=()):
    args = ["copilot", "-p", prompt, "--agent", agent, "--model", model,
            "--no-ask-user", "--silent", "--trust-folder", "--no-auto-update",
            "--disable-builtin-mcps", "--deny-tool=shell", "--deny-tool=read(.env)",
            "--secret-env-vars=GITLAB_TOKEN,GH_TOKEN,GITHUB_TOKEN",
            "--usage-output-file", str(workspace / "reports/usage.json")]
    args += [f"--allow-tool=write({workspace / path})" for path in writable]
    if not writable:
        args.append("--deny-tool=write")
    return args


def validate_stage(report, stage, task_id=None):
    if not isinstance(report, dict) or report.get("stage") != stage:
        raise ValueError("Invalid migration stage report.")
    evidence = report.get("evidence")
    if not isinstance(evidence, list) or not evidence or any(not isinstance(e, str) or not e.strip() for e in evidence):
        raise ValueError("Migration report requires nonempty evidence strings.")
    decisions = {"assessment": ("ready", "blocked"), "plan": ("ready", "blocked"),
                 "implementation": ("implemented", "blocked"), "review": ("approve", "changes_requested")}
    if report.get("decision") not in decisions[stage]:
        raise ValueError("Invalid migration report decision.")
    if task_id is not None and report.get("task") != task_id:
        raise ValueError("Migration report refers to the wrong task.")
    if stage == "assessment" and (not isinstance(report.get("risks"), list) or
                                any(not isinstance(r, str) for r in report["risks"])):
        raise ValueError("Assessment report requires a risks list.")
    if stage == "plan" and report.get("tasks") != MIGRATION_TASKS:
        raise ValueError("Plan tasks must match the approved consumer-first tasks and write boundaries.")
    if stage == "review":
        for key in ("findings", "missing_tests"):
            if not isinstance(report.get(key), list) or any(not isinstance(f, str) for f in report[key]):
                raise ValueError("Review report requires findings and missing_tests lists.")
        if report["decision"] == "approve" and (report["findings"] or report["missing_tests"]):
            raise ValueError("Review cannot approve unresolved findings or missing tests.")


def check_readonly_stage(workspace, before, start_commit):
    if run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip() != start_commit:
        raise ValueError("Agent created a commit; inspect this isolated workspace.")
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"], workspace,
                    capture_output=True, text=True).stdout.strip()
    try:
        changed = snapshot(workspace) != before
    except FileNotFoundError:
        changed = True
    if changed or untracked:
        restore_attempt(workspace, before)
        raise ValueError("A read-only migration stage changed workspace files.")


def migration_stage(workspace, mode, model, stage, report_name, prompt, timeout,
                    task_id=None, writable=()):
    agents = {"assessment": "migration-assessor", "plan": "migration-planner",
              "implementation": "migrator", "review": "migration-reviewer"}
    before = snapshot(workspace)
    start_commit = run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip()
    report_path = workspace / "reports" / f"{report_name}.json"
    log = report_path.with_suffix(".log")
    if mode == "live":
        try:
            output = run_agent(cli_args(agents[stage], model, prompt, workspace, writable), workspace, log, timeout)
        finally:
            if not writable:
                check_readonly_stage(workspace, before, start_commit)
    else:
        report = {"stage": stage, "decision": {"assessment": "ready", "plan": "ready",
                  "implementation": "implemented", "review": "approve"}[stage],
                  "evidence": ["specs/migration.md", "tests/Delivery.Tests/MigrationCodecTests.cs"]}
        if task_id:
            report["task"] = task_id
        if stage == "assessment":
            report["risks"] = ["Serializer field/decimal/error compatibility; consumer-first mixed targets."]
        elif stage == "plan":
            report["tasks"] = MIGRATION_TASKS
        elif stage == "review":
            report.update(findings=[], missing_tests=[])
        log.write_text("Deterministic rehearsal; no model or independent agent review executed.\n")
    if run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip() != start_commit:
        raise ValueError("Agent created a commit; inspect this isolated workspace.")
    if not writable and mode != "live":
        check_readonly_stage(workspace, before, start_commit)
    if mode == "live":
        text = output.strip()
        if text.startswith("```json\n") and text.endswith("\n```"):
            text = text[8:-4]
        try:
            report = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON migration report; inspect {log.name}.") from exc
    if not isinstance(report, dict):
        raise ValueError("Migration report must be a JSON object.")
    report["execution"] = mode
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    validate_stage(report, stage, task_id)
    if report["decision"] in ("blocked", "changes_requested"):
        raise ValueError(f"{stage} report stopped migration: {report_path.name}")
    return report


def migrate(workspace, mode, model, max_tasks, attempts, timeout, fail_first=False):
    if max_tasks not in range(1, 4) or attempts not in range(1, 4) or timeout not in range(1, 301):
        raise ValueError("Limits: 1-3 tasks, 1-3 attempts/task, 1-300 seconds/agent.")
    if mode == "live" and not model:
        raise ValueError("Live mode requires --model (pin a model available to your account).")
    if run(["git", "status", "--porcelain"], workspace, capture_output=True, text=True).stdout.strip():
        raise ValueError("Migration workspace must be clean.")
    report_dir = workspace / "reports"
    report_dir.mkdir(exist_ok=True)
    gate(workspace)
    migration_stage(workspace, mode, model, "assessment", "assessment",
                    "Assess the current migration fixture against specs/migration.md and the constitution. "
                    "Inspect targets, references, legacy codec and characterization coverage. Return only the "
                    "assessment JSON contract from your agent instructions. Do not edit or run shell.", timeout)
    migration_stage(workspace, mode, model, "plan", "plan",
                    "Read reports/assessment.json, specs/migration.md and IMPLEMENTATION_PLAN.md. "
                    "Plan compatibility remediation and consumer-first checkpoints using the approved task "
                    "manifest in the spec. Return only the plan JSON contract. Do not edit or run shell.", timeout)
    for task in range(max_tasks):
        plan = (workspace / PLAN).read_text()
        match = re.search(r"^- \[ \] (M[123]) (src/\S+\.csproj)$", plan, re.M)
        if not match:
            print("DONE: no pending migration tasks")
            return
        task_id, project = match.groups()
        if project not in PROJECTS:
            raise ValueError("Unrecognized project in task plan.")
        assignment = next(t for t in MIGRATION_TASKS if t["id"] == task_id)
        if assignment["project"] != project:
            raise ValueError("Task project does not match the approved migration plan.")
        completed = re.findall(r"^- \[x\] (M[123]) (src/\S+\.csproj)$", plan, re.M)
        if completed != [(t["id"], t["project"]) for t in MIGRATION_TASKS[:int(task_id[1]) - 1]]:
            raise ValueError("Migration tasks must complete in consumer-first order.")
        before = snapshot(workspace)
        start_commit = run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip()
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            try:
                if mode == "live":
                    prompt = (f"Read reports/assessment.json, reports/plan.json, specs/migration.md and "
                              f"IMPLEMENTATION_PLAN.md. Implement only {task_id} for {project}. "
                              f"Allowed writes: {json.dumps(assignment['writable'])}. "
                              "M1 must replace the legacy audit serializer with System.Text.Json, preserving "
                              "the codec API and wire/decimal/error contract. M2/M3 change only TargetFramework. "
                              "Read prior attempt failure reports if present. Do not tick tasks, edit tests, "
                              "run shell or commit. Return only the implementation JSON contract.")
                    migration_stage(workspace, mode, model, "implementation", f"{task_id}-{attempt}",
                                    prompt, timeout, task_id, assignment["writable"])
                else:
                    path = workspace / project
                    path.write_bytes(before[project].replace(b"netstandard2.0", b"net8.0"))
                    if task_id == "M1":
                        shutil.copy2(workspace / "fixtures/migration/RefundAuditCodec.modern.cs.txt", workspace / CODEC)
                    migration_stage(workspace, mode, model, "implementation", f"{task_id}-{attempt}",
                                    "", timeout, task_id, assignment["writable"])
                    if fail_first and task == 0 and attempt == 1:
                        path.write_text(path.read_text().replace("net8.0", "not-a-framework"))
                current_commit = run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip()
                if current_commit != start_commit:
                    raise ValueError("Agent created a commit; stop and inspect this isolated workspace.")
                check_migration(before, workspace, project)
                gate(workspace)
                patch_path = report_dir / f"{task_id}-{attempt}.patch"
                patch_path.write_text(run(["git", "--no-pager", "diff", "--", *assignment["writable"]],
                                          workspace, capture_output=True, text=True).stdout)
                migration_stage(workspace, mode, model, "review", f"{task_id}-{attempt}-review",
                                f"Use nagarro-review to inspect reports/{patch_path.name}, "
                                f"reports/{task_id}-{attempt}.json, reports/plan.json and characterization tests. "
                                f"Review task {task_id}: source/API/wire compatibility, decimal precision, "
                                "error behavior and approved scope. Trusted build/test gates already passed; "
                                "you must inspect the diff independently. Return only the review JSON contract. "
                                "Report findings without editing or running shell.", timeout, task_id)
                (workspace / PLAN).write_text(plan.replace(f"- [ ] {task_id} {project}", f"- [x] {task_id} {project}", 1))
                run(["git", "add", "--", *assignment["writable"], PLAN], workspace)
                run(["git", "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", f"Migrate {task_id} to net8.0\n\n{TRAILER}"], workspace)
                print(f"DONE-TASK {task_id}; attempt={attempt}; elapsed={time.monotonic()-started:.1f}s", flush=True)
                break
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, OSError) as exc:
                (report_dir / f"{task_id}-{attempt}-failure.txt").write_text(str(exc))
                print(f"FAILED {task_id} attempt={attempt}: {exc}", file=sys.stderr, flush=True)
                if run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip() != start_commit:
                    raise
                restore_attempt(workspace, before)
                if attempt == attempts:
                    raise RuntimeError(f"Retry budget exhausted for {task_id}; no task completion recorded.") from exc
    print("STOP: configured task budget reached", flush=True)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("kind", choices=["spec", "review", "migration"])
    p = sub.add_parser("review-fix")
    p.add_argument("--workspace", required=True)
    p = sub.add_parser("review-live")
    p.add_argument("--workspace", required=True)
    p.add_argument("--model", default=os.environ.get("COPILOT_MODEL"))
    p = sub.add_parser("migrate")
    p.add_argument("--workspace", required=True)
    p.add_argument("--mode", choices=["rehearsal", "live"], default="rehearsal")
    p.add_argument("--model", default=os.environ.get("COPILOT_MODEL"))
    p.add_argument("--max-tasks", type=int, default=1)
    p.add_argument("--attempts", type=int, default=3)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--fail-first", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare(args.kind))
    elif args.command == "review-fix":
        fix_review(require_workspace(args.workspace))
    elif args.command == "review-live":
        live_review(require_workspace(args.workspace), args.model)
    else:
        migrate(require_workspace(args.workspace), args.mode, args.model, args.max_tasks, args.attempts, args.timeout, args.fail_first)


if __name__ == "__main__":
    main()
