from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import automation
import ci_review
import demo
import policy


def remove_workspace(workspace):
    def clear_readonly(function, path, error):
        if not isinstance(error[1], PermissionError):
            raise error[1]
        os.chmod(path, 0o700)
        function(path)
    shutil.rmtree(workspace, onerror=clear_readonly)


class PolicyTests(unittest.TestCase):
    def payload(self, name, args):
        return {"toolName": name, "toolArgs": args, "cwd": str(demo.ROOT)}

    def test_secret_and_composed_shell_denied(self):
        for command in ("cat .env", "cat .env.local", "git push origin demo",
                        "curl https://evil.example", "cat README.md; git push",
                        "cat README.md > out", "bash -c 'cat README.md'"):
            with self.subTest(command=command):
                self.assertIsNotNone(policy.decision(self.payload("bash", {"command": command})))

    def test_read_only_and_docs_host(self):
        self.assertIsNone(policy.decision(self.payload("view", {"path": "README.md"})))
        self.assertIsNone(policy.decision(self.payload("bash", {"command": "curl https://docs.github.com/en/copilot"})))
        self.assertIsNotNone(policy.decision(self.payload("bash", {"command": "curl -d @README.md https://docs.github.com"})))

    def test_traversal_and_policy_edit_denied(self):
        for name, args in [
            ("view", {"path": "../outside"}),
            ("edit", {"path": "scripts/policy.py"}),
            ("apply_patch", {"input": "*** Begin Patch\n*** Update File: .github/hooks/policy.json\n@@\n-x\n+y\n*** End Patch"}),
            ("apply_patch", {"input": "*** Begin Patch\n*** Update File: src/file.cs\n*** Move to: scripts/escape.py\n@@\n-x\n+y\n*** End Patch"}),
        ]:
            with self.subTest(args=args):
                self.assertIsNotNone(policy.decision(self.payload(name, args)))

    def test_string_payload_and_invalid_json(self):
        self.assertIsNone(policy.decision(self.payload("view", json.dumps({"path": "README.md"}))))
        raw = "*** Begin Patch\n*** Update File: src/AuditTrail/OrderService.cs\n@@\n-old\n+new\n*** End Patch"
        self.assertIsNone(policy.decision(self.payload("apply_patch", raw)))
        self.assertIsNotNone(policy.decision(self.payload("apply_patch", raw.replace("src/AuditTrail/OrderService.cs", "scripts/policy.py"))))
        self.assertIsNotNone(policy.decision(self.payload("bash", "{broken")))
        result = subprocess.run([sys.executable, "scripts/policy.py"], cwd=demo.ROOT, input="{", text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout)["permissionDecision"], "deny")


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.workspace = demo.prepare("migration")
        self.before = demo.snapshot(self.workspace)

    def tearDown(self):
        remove_workspace(self.workspace)

    def test_stages_legacy_codec_and_characterization_before_migration(self):
        codec = self.workspace / "src/AuditTrail/RefundAuditCodec.cs"
        self.assertTrue(codec.is_file(), "Migration must stage real legacy serializer source")
        self.assertIn("DataContractJsonSerializer", codec.read_text())
        self.assertTrue((self.workspace / "tests/Delivery.Tests/MigrationCodecTests.cs").is_file())
        review = demo.prepare("review")
        try:
            self.assertFalse((review / "src/AuditTrail/RefundAuditCodec.cs").exists())
            self.assertFalse((review / "tests/Delivery.Tests/MigrationCodecTests.cs").exists())
        finally:
            remove_workspace(review)

    def test_retry_then_three_checkpoint_commits(self):
        with patch.object(demo, "gate") as gate:
            demo.migrate(self.workspace, "rehearsal", None, 3, 3, 300, fail_first=True)
        self.assertEqual(gate.call_count, 4)
        self.assertNotIn("- [ ] M", (self.workspace / demo.PLAN).read_text())
        count = demo.run(["git", "rev-list", "--count", "HEAD"], self.workspace, capture_output=True, text=True).stdout.strip()
        self.assertEqual(count, "4")
        after = demo.snapshot(self.workspace)
        for path in self.before:
            if path not in demo.PROJECTS + [demo.PLAN, "src/AuditTrail/RefundAuditCodec.cs"]:
                self.assertEqual(after[path], self.before[path])
        self.assertTrue((self.workspace / "reports/M1-1-failure.txt").is_file())
        self.assertIn("System.Text.Json", after["src/AuditTrail/RefundAuditCodec.cs"].decode())
        self.assertNotIn("DataContractJsonSerializer", after["src/AuditTrail/RefundAuditCodec.cs"].decode())
        assessment = json.loads((self.workspace / "reports/assessment.json").read_text())
        self.assertEqual(assessment["execution"], "rehearsal")
        self.assertTrue((self.workspace / "reports/M3-1-review.json").is_file())

    def test_framework_only_first_task_is_rejected(self):
        project = "src/AuditTrail/AuditTrail.csproj"
        path = self.workspace / project
        path.write_bytes(self.before[project].replace(b"netstandard2.0", b"net8.0"))
        with self.assertRaisesRegex(ValueError, "serializer"):
            demo.check_migration(self.before, self.workspace, project)

    def test_invalid_assessment_never_reaches_implementation(self):
        for output in ('{"stage":"assessment"}', '[]', 'not JSON'):
            with self.subTest(output=output), patch.object(demo, "gate"), \
                    patch.object(demo, "run_agent", return_value=output):
                with self.assertRaisesRegex(ValueError, "report"):
                    demo.migrate(self.workspace, "live", "test-model", 1, 1, 300)
        self.assertEqual(demo.snapshot(self.workspace), self.before)

    def test_live_reports_handoff_and_readonly_review_veto(self):
        def agent(args, workspace, log, timeout):
            name = args[args.index("--agent") + 1]
            if name == "migration-assessor":
                return json.dumps({"stage": "assessment", "decision": "ready",
                                   "evidence": ["src/AuditTrail/RefundAuditCodec.cs:18"],
                                   "risks": ["Serializer wire compatibility"]})
            if name == "migration-planner":
                return json.dumps({"stage": "plan", "decision": "ready",
                                   "evidence": ["reports/assessment.json"],
                                   "tasks": demo.MIGRATION_TASKS})
            if name == "migrator":
                project = "src/AuditTrail/AuditTrail.csproj"
                (workspace / project).write_bytes(self.before[project].replace(b"netstandard2.0", b"net8.0"))
                shutil.copy2(demo.ROOT / "fixtures/migration/RefundAuditCodec.modern.cs.txt",
                             workspace / "src/AuditTrail/RefundAuditCodec.cs")
                return json.dumps({"stage": "implementation", "decision": "implemented", "task": "M1",
                                   "evidence": ["src/AuditTrail/RefundAuditCodec.cs"]})
            return json.dumps({"stage": "review", "decision": "changes_requested", "task": "M1",
                               "evidence": ["reports/M1-1.patch"], "findings": ["Wire compatibility risk"],
                               "missing_tests": []})
        with patch.object(demo, "gate"), patch.object(demo, "run_agent", side_effect=agent):
            with self.assertRaisesRegex(RuntimeError, "Retry budget exhausted"):
                demo.migrate(self.workspace, "live", "test-model", 1, 1, 300)
        self.assertEqual(demo.snapshot(self.workspace), self.before)
        report = json.loads((self.workspace / "reports/M1-1-review.json").read_text())
        self.assertEqual(report["decision"], "changes_requested")
        self.assertTrue((self.workspace / "reports/M1-1.patch").is_file())

    def test_plan_cannot_reorder_or_expand_approved_tasks(self):
        report = {"stage": "plan", "decision": "ready", "evidence": ["assessment"],
                  "tasks": list(reversed(demo.MIGRATION_TASKS))}
        with self.assertRaisesRegex(ValueError, "tasks"):
            demo.validate_stage(report, "plan")

    def test_readonly_stage_cannot_change_source(self):
        def agent(args, workspace, log, timeout):
            (workspace / "src/OrderDomain/Order.cs").write_text("// drift")
            return json.dumps({"stage": "assessment", "decision": "ready",
                               "evidence": ["source"], "risks": []})
        with patch.object(demo, "gate"), patch.object(demo, "run_agent", side_effect=agent):
            with self.assertRaisesRegex(ValueError, "read-only"):
                demo.migrate(self.workspace, "live", "test-model", 1, 1, 300)
        self.assertEqual(demo.snapshot(self.workspace), self.before)

    def test_readonly_failure_restores_deleted_source(self):
        for stage in ("migration-assessor", "migration-planner"):
            def agent(args, workspace, log, timeout):
                name = args[args.index("--agent") + 1]
                if name == stage:
                    (workspace / "src/OrderDomain/Order.cs").unlink()
                    raise subprocess.TimeoutExpired(args, timeout)
                return json.dumps({"stage": "assessment", "decision": "ready",
                                   "evidence": ["source"], "risks": []})
            with self.subTest(stage=stage), patch.object(demo, "gate"), \
                    patch.object(demo, "run_agent", side_effect=agent):
                with self.assertRaises((ValueError, subprocess.TimeoutExpired)):
                    demo.migrate(self.workspace, "live", "test-model", 1, 1, 300)
            self.assertEqual(demo.snapshot(self.workspace), self.before)

    def test_blocked_or_invalid_stage_reports_leave_no_checkpoint(self):
            cases = [
                ("migration-assessor", {"decision": "blocked"}),
                ("migration-planner", {"decision": "blocked"}),
                ("migrator", {"decision": "blocked"}),
                ("migrator", "not JSON"),
                ("migration-reviewer", "not JSON"),
                ("migration-reviewer", {"task": "M3"}),
                ("migration-reviewer", {"findings": ["Unresolved compatibility issue"]}),
            ]
            for blocked_stage, override in cases:
                def agent(args, workspace, log, timeout):
                    name = args[args.index("--agent") + 1]
                    reports = {
                        "migration-assessor": {"stage": "assessment", "decision": "ready", "risks": []},
                        "migration-planner": {"stage": "plan", "decision": "ready", "tasks": demo.MIGRATION_TASKS},
                        "migrator": {"stage": "implementation", "decision": "implemented", "task": "M1"},
                        "migration-reviewer": {"stage": "review", "decision": "approve", "task": "M1",
                                               "findings": [], "missing_tests": []},
                    }
                    if name == "migrator":
                        project = "src/AuditTrail/AuditTrail.csproj"
                        (workspace / project).write_bytes(self.before[project].replace(b"netstandard2.0", b"net8.0"))
                        shutil.copy2(demo.ROOT / "fixtures/migration/RefundAuditCodec.modern.cs.txt",
                                     workspace / demo.CODEC)
                    report = dict(reports[name], evidence=["Inspected source and assigned patch"])
                    if name == blocked_stage:
                        if isinstance(override, str):
                            return override
                        report.update(override)
                    return json.dumps(report)
                with self.subTest(stage=blocked_stage, output=override), patch.object(demo, "gate"), \
                        patch.object(demo, "run_agent", side_effect=agent):
                    with self.assertRaises((ValueError, RuntimeError)):
                        demo.migrate(self.workspace, "live", "test-model", 1, 1, 300)
                self.assertEqual(demo.snapshot(self.workspace), self.before)
            self.assertEqual(demo.run(["git", "rev-list", "--count", "HEAD"], self.workspace,
                                     capture_output=True, text=True).stdout.strip(), "1")

    def test_ignored_compilation_input_is_rejected_and_restored(self):
        project = "src/AuditTrail/AuditTrail.csproj"
        (self.workspace / project).write_bytes(self.before[project].replace(b"netstandard2.0", b"net8.0"))
        shutil.copy2(demo.ROOT / "fixtures/migration/RefundAuditCodec.modern.cs.txt", self.workspace / demo.CODEC)
        injected = self.workspace / "src/AuditTrail/reports/Injected.cs"
        injected.parent.mkdir()
        injected.write_text("public sealed class Injected { }\n")
        with self.assertRaisesRegex(ValueError, "outside"):
            demo.check_migration(self.before, self.workspace, project)
        demo.restore_attempt(self.workspace, self.before)
        self.assertFalse(injected.exists())
        self.assertEqual(demo.snapshot(self.workspace), self.before)

    def test_exhausted_budget_never_ticks_or_commits(self):
        with patch.object(demo, "gate"):
            with self.assertRaisesRegex(RuntimeError, "Retry budget exhausted"):
                demo.migrate(self.workspace, "rehearsal", None, 1, 1, 300, fail_first=True)
        self.assertEqual(demo.snapshot(self.workspace), self.before)

    def test_rejects_changes_to_tests_even_when_build_green(self):
        file = self.workspace / demo.PROJECTS[0]
        file.write_bytes(file.read_bytes().replace(b"netstandard2.0", b"net8.0"))
        tests = self.workspace / "tests/Delivery.Tests/RefundTests.cs"
        tests.write_text(tests.read_text() + "\n// drift\n")
        with self.assertRaisesRegex(ValueError, "outside"):
            demo.check_migration(self.before, self.workspace, demo.PROJECTS[0])

    def test_dirty_workspace_and_invalid_budgets_stop(self):
        with self.assertRaises(ValueError):
            demo.migrate(self.workspace, "rehearsal", None, 4, 3, 300)
        with self.assertRaisesRegex(ValueError, "requires --model"):
            demo.migrate(self.workspace, "live", None, 1, 3, 300)
        (self.workspace / "src/OrderDomain/Order.cs").write_text("// dirty\n")
        with self.assertRaisesRegex(ValueError, "clean"):
            demo.migrate(self.workspace, "rehearsal", None, 1, 3, 300)


class ReportsTests(unittest.TestCase):
    def test_brief_exact_window_and_ids(self):
        data = json.loads((demo.ROOT / "fixtures/engineering.json").read_text())
        body = automation.morning_brief(data, date(2026, 12, 7))
        for expected in ("!41", "!42", "Pipeline 108", "DEMO-17", "2026-12-06"):
            self.assertIn(expected, body)
        self.assertNotIn("!40", body)
        self.assertNotIn("Pipeline 109", body)

    def test_drift_detects_missing_guard(self):
        workspace = demo.prepare("review")
        try:
            self.assertIn("DRIFT: AC4", automation.drift_report(workspace))
        finally:
            remove_workspace(workspace)

    def test_reports_stay_in_reports_directory(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            target = automation.write_report(root, "brief.md", "first")
            automation.write_report(root, "brief.md", "second")
            self.assertEqual(target.read_text(), "second")
            with self.assertRaises(ValueError):
                automation.write_report(root, "../escape.md", "bad")

    def test_review_and_local_gitlab_note_contract(self):
        diff = (demo.ROOT / "fixtures/mr-risk.patch").read_text()
        subprocess.run(["git", "apply", "--check", "fixtures/mr-risk.patch"], cwd=demo.ROOT, check=True, capture_output=True)
        body = ci_review.rehearsal_review(diff)
        self.assertIn("High", body)
        ci_review.validate_review(body)
        received = {}
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received["path"] = self.path
                received["token"] = self.headers["PRIVATE-TOKEN"]
                received["body"] = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())["body"][0]
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"id":123}')
            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            note = ci_review.post_note(origin, "delivery/orders", "42", "mock-token", body, mock=True)
            self.assertEqual(note, 123)
            self.assertEqual(received["path"], "/api/v4/projects/delivery%2Forders/merge_requests/42/notes")
            self.assertEqual(received["body"], body)
            self.assertEqual(received["token"], "mock-token")
            with self.assertRaises(ValueError):
                ci_review.post_note(origin, "1", "42", "real-token", body)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_invalid_review_not_posted(self):
        with self.assertRaises(ValueError):
            ci_review.validate_review("")
        with self.assertRaises(ValueError):
            ci_review.validate_review("## Risk\nHigh")
        body = ci_review.rehearsal_review("")
        with self.assertRaises(ValueError):
            ci_review.post_note("https://user:pass@gitlab.example", "1", "42", "mock-token", body)


if __name__ == "__main__":
    unittest.main()
