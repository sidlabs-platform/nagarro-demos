"""Disposable exercise preparation and bounded migration runner."""
import argparse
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


def snapshot(workspace):
    tracked = run(["git", "ls-files", "-z"], workspace, capture_output=True).stdout.decode().split("\0")
    return {p: (workspace / p).read_bytes() for p in tracked if p}


def check_migration(before, workspace, project):
    after = snapshot(workspace)
    expected = before[project].replace(b"<TargetFramework>netstandard2.0</TargetFramework>", b"<TargetFramework>net8.0</TargetFramework>")
    if expected == before[project] or after[project] != expected:
        raise ValueError("Migration must be the exact assigned target-framework change.")
    if any(after[p] != content for p, content in before.items() if p != project) or set(after) != set(before):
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
    for name in filter(None, untracked):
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
    return args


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
    for task in range(max_tasks):
        plan = (workspace / PLAN).read_text()
        match = re.search(r"^- \[ \] (M[123]) (src/\S+\.csproj)$", plan, re.M)
        if not match:
            print("DONE: no pending migration tasks")
            return
        task_id, project = match.groups()
        if project not in PROJECTS:
            raise ValueError("Unrecognized project in task plan.")
        before = snapshot(workspace)
        start_commit = run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip()
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            try:
                if mode == "live":
                    prompt = f"Read specs/migration.md and IMPLEMENTATION_PLAN.md. Implement only {task_id}: change only {project} TargetFramework from netstandard2.0 to net8.0. Do not tick tasks or commit. No other files may change."
                    run_agent(cli_args("migrator", model, prompt, workspace, [project]), workspace,
                              report_dir / f"{task_id}-{attempt}.log", timeout)
                else:
                    path = workspace / project
                    path.write_bytes(before[project].replace(b"netstandard2.0", b"net8.0"))
                    if fail_first and task == 0 and attempt == 1:
                        path.write_text(path.read_text().replace("net8.0", "not-a-framework"))
                current_commit = run(["git", "rev-parse", "HEAD"], workspace, capture_output=True, text=True).stdout.strip()
                if current_commit != start_commit:
                    raise ValueError("Agent created a commit; stop and inspect this isolated workspace.")
                check_migration(before, workspace, project)
                gate(workspace)
                (workspace / PLAN).write_text(plan.replace(f"- [ ] {task_id} {project}", f"- [x] {task_id} {project}", 1))
                run(["git", "add", "--", project, PLAN], workspace)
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
