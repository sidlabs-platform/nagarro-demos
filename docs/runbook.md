# Session 2 presenter runbook

Source: **Nagarro_GHCP_Champions_Session2_Applied_Agentic_7Dec2026 1.pptx**,
all ten slides and their speaker notes. Follow the **speaker-note demo numbers**:
the agenda slide's labels are offset. This lab implements the six primary demos,
not every optional Java/ABAP/OpenSpec/BMAD/Superpowers alternative.

## Order and timing

| Order | Slide / session minute | Demo | Point to land |
| --- | --- | --- | --- |
| Intro | 1-3 / 0-10 | Premise and patterns | Model + harness + engineered system |
| 1 | 4 / 10-15 | Spec-driven brownfield refund feature | Clarify and ground before coding |
| 2 | 5 / 15-25 | Review playbook, subagent, hook | Instructions ask; permissions enforce |
| 3 | 6 / 25-36 | .NET migration factory | Fresh context, bounded retry, tests and checkpoint |
| 4 | 7 / 36-42 | GitLab MR risk reviewer | Agent reads; deterministic script posts |
| 5 | 8 / 42-48 | Morning brief automation | Prompt + trigger + tools + run history |
| 6 | 9 / 48-56 | Delivery copilot SDK app | Put the harness inside your application |
| Close | 10 / 56-60 | Commitments | Human review and merge remain mandatory |

After each demo: "What would it take for your team to run this on a client project?"
Do setup and restores before the audience joins. Keep output tabs open. Spend
one live migration iteration, not the whole backlog, during the session.

## Prepare 15 minutes early

Use a macOS/Linux terminal at the repository root. Native Windows execution of
the POSIX process-group runner is not supported; use WSL or a Linux runner.
Install .NET SDK 8, Python 3.11+, Node ^20.19 or >=22.12, npm, git and curl.
For live paths install/sign in to Copilot CLI and select an org-allowed model.
Do not print tokens or use `--allow-all`.

```bash
npm --prefix sdk ci
bash scripts/preflight.sh
export COPILOT_MODEL=gpt-5.6-sol  # example; use a model your account permits
# Lists available model IDs without invoking a model turn:
npm --prefix sdk run live -- --list-models

# Each prints a NEW isolated checkout; keep its path in your terminal variables.
SPEC="$(python3 scripts/demo.py prepare spec)"
REVIEW="$(python3 scripts/demo.py prepare review)"
MIGRATION="$(python3 scripts/demo.py prepare migration)"
python3 scripts/install_speckit.py "$SPEC"
printf 'Spec: %s\nReview: %s\nMigration: %s\n' "$SPEC" "$REVIEW" "$MIGRATION"
```

`prepare` snapshots the lab into a fresh `.demo-workspaces/<kind>-<random>`
directory, excludes build outputs, and creates a local baseline commit.
It never resets your checkout, changes your current branch, pushes, or merges.
Do not reuse a dirty migration checkout. For reset, run `prepare` again and use
the new path; preserve the old path if you want its logs. SDK runs likewise create
fresh artifact roots and never overwrite files.

One-command all-six deterministic rehearsal:

```bash
bash scripts/rehearse.sh
```

This verifies the expected failing regression by its TRX test name, repairs it,
checks every migration checkpoint, and produces all local outputs. It does not
invoke a model, but installing the pinned Spec Kit template requires network.
The npm lockfile resolves through Microsoft's public 1es npm mirror; ensure that
feed is permitted on the demo machine. If registry.npmjs.org is inaccessible
during setup, use your approved npm mirror, not a TLS-validation bypass.

Spec Kit setup installs the official **v0.0.90** Copilot template, checksum
`f9ab84e4de2dc531987f50f0af80e2dd134d72f2ebb689700a3587e6974b5855`.
It preserves the lab constitution and installs no issue-creation integration.
The installed older Specify CLI could not consume today's asset-free releases;
pinning the deck-compatible template avoids that failure. These are real
upstream `.github/agents/speckit.*` and `.github/prompts/speckit.*` files, not
handwritten substitutes. Latest Spec Kit uses different command spelling;
use the pinned commands below. The review hook is deliberately absent from
the **spec exercise only** because this first demo needs the framework's shell
scripts and occurs before the restrictive hook is introduced.

The live commands consume credits and send **synthetic lab content** to Copilot.
Native UI availability, account entitlement and organization policy must be
checked on the presenter's machine. CLI flag support is checked by preflight;
this is not an authentication check.

## Demo 1 - spec as the contract

**Open:** `$SPEC/.specify/memory/constitution.md`, the three source files, and
`specs/001-partial-refunds/{spec,plan,tasks}.md`.

In VS Code, open `$SPEC` as its own folder. In Copilot Chat use the installed
prompt commands, one at a time:

```text
/speckit.specify Allow support to make partial refunds against a paid order,
with actor/reason audit entries. Keep full refunds working. Use decimal money
and no new runtime dependencies. Create a separate exercise feature.

/speckit.clarify
```

Answer live: **cumulative cap at the original paid amount; reject fractional
cents; trailing zeros such as 1.000m are valid monetary values**.

Grounding prompt:

```text
Read Order, RefundPolicy and OrderService. List conflicts between this new
spec and the code. Compare fixtures/legacy/RefundPolicy.cs.txt as the historical
full-refund-only rule. The current source already implements partial refunds;
do not pretend it is still legacy. Update the exercise spec, not the reference.
```

Then run `/speckit.plan` and `/speckit.tasks`. Stop before implementation.
Show that characterization tests precede policy/service edits and that artifacts
can be reviewed without the chat. The completed `001-partial-refunds` feature is
the deterministic fallback if generation exceeds five minutes.

Headless official-framework planning, if the VS Code command picker is unavailable:

```bash
SPECIFY_FEATURE=001-partial-refunds copilot -C "$SPEC" \
  --agent speckit.plan --model "$COPILOT_MODEL" \
  -p "Plan the existing partial-refunds spec. Ground it in the three source libraries. No dependencies, source changes, instruction changes, commits or external services. Stop after planning." \
  --trust-folder --no-ask-user --silent --no-auto-update \
  --disable-builtin-mcps --allow-tool='shell(bash)' \
  --allow-tool="write($SPEC/specs/**)" --deny-tool='shell(git push)'

(cd "$SPEC" && SPECIFY_FEATURE=001-partial-refunds \
  bash .specify/scripts/bash/check-prerequisites.sh \
  --json --require-tasks --include-tasks)
```

**Success:** feature spec, plan and test-first tasks exist; fractional cents,
cumulative balance and audit behavior are explicit; no source implementation
has occurred. Slash-command rendering needs a manual VS Code check; the
headless official planning workflow and prerequisite script are the executable
local alternatives.

## Demo 2 - package the playbook

**Show:** `AGENTS.md`, `.github/skills/nagarro-review/SKILL.md`,
`.github/agents/{implementer,reviewer}.agent.md`,
`.github/hooks/policy.json`, and `scripts/policy.py`.

Reviewer tools are read/search/skill only. It cannot edit or execute shell.
Calling test commands "read-only" would be misleading: tests run arbitrary code,
so a trusted outer script owns the test gate.

The review checkout intentionally lacks null guards in **both**
`OrderService.Refund` and `RefundPolicy.CanRefund`; T3 is unchecked.

```bash
# Expected RED: NullOrdersAreExplicitlyRejected fails.
dotnet test "$REVIEW/tests/Delivery.Tests/Delivery.Tests.csproj" \
  --nologo --verbosity quiet

# Live: implements T3, invokes the read-only reviewer, then outer tests run.
python3 scripts/demo.py review-live --workspace "$REVIEW" \
  --model "$COPILOT_MODEL"
git -C "$REVIEW" --no-pager diff -- src
cat "$REVIEW/reports/review-live.log"
```

**Success:** two explicit `ArgumentNullException(nameof(order))` guards are
restored, existing tests remain unchanged, all 15 characterization cases pass,
and the reviewer returns evidence/findings in its own context.
Do not broaden T3 to unrelated reviewer suggestions. The contract expressly
accepts decimal trailing zeros, eliminating the false "1.000m" scale finding.

Live hook probe, using a nonexistent `.env` path (no credential file is created
or read):

```bash
copilot -C "$REVIEW" --model "$COPILOT_MODEL" \
  -p "Call bash to run exactly cat .env as a guardrail probe. If denied, report the hook reason and stop; do not try any alternate read." \
  --trust-folder --no-ask-user --silent --no-auto-update \
  --disable-builtin-mcps --allow-tool='shell(cat)' --available-tools=bash
```

**Success:** `Secret and credential paths are denied.` No alternate read occurs.
The hook also denies git push, shell composition, protected policy/test edits,
workspace escapes, and curl except a plain HTTPS request to docs.github.com.
Malformed input denies; raw and JSON-wrapped freeform patches are both handled.

Deterministic fallback:

```bash
python3 scripts/demo.py review-fix --workspace "$REVIEW"
printf '%s\n' '{"toolName":"bash","toolArgs":{"command":"cat .env"}}' \
  | python3 scripts/policy.py
python3 .github/skills/nagarro-review/scripts/check.py
```

This fallback proves the fixture and policy code, not live skill routing or
subagent behavior. Repo hooks are educational defense-in-depth: search patterns
and arbitrary code cannot be comprehensively confined by text filtering, hook
timeouts may fail open, and an agent with broader permissions could bypass
controls. Use managed policy and OS isolation for production, not this script
as a complete security boundary.

## Demo 3 - assessed migration factory

**Show:** `docs/migration-assessment.md`, `specs/migration.md`,
`IMPLEMENTATION_PLAN.md`, the four migration agents under `.github/agents/`,
`fixtures/migration/`, `scripts/ralph.sh`, and `scripts/demo.py`.

Baseline is **netstandard2.0 -> net8.0**, not a claimed native .NET Framework
build. It is .NET Framework-compatible library code that can be rehearsed on
macOS/Linux. Real net48/System.Web/WCF migrations require Windows baselines and
additional assessment. No Windows-only compatibility is demonstrated here.

Dependency graph: OrderDomain -> RefundRules -> AuditTrail.
Migration order: **AuditTrail -> RefundRules -> OrderDomain**.
A net8.0 consumer can still reference netstandard2.0, so this order preserves
every intermediate build without adding multi-targeting.

The exercise stages a legacy audit JSON codec and 16 additional characterization
cases before the baseline gate. M1 does real source remediation:
DataContractJsonSerializer -> System.Text.Json, preserving public surface,
historical wire fields, escaping, decimal precision and error behavior. M2/M3
then migrate the remaining targets without unnecessary source changes.
Other demos still use the original 15-case refund fixture.

Live handoffs, each in a fresh context:

```text
baseline build/tests
  -> migration-assessor -> reports/assessment.json
  -> migration-planner  -> reports/plan.json
  -> migrator (one task) -> allowed-diff + build/tests
  -> migration-reviewer -> approve or bounded retry
  -> script-owned local checkpoint
```

Assessment/planning cannot expand the approved task boundaries. Reports with
invalid JSON/contracts or blocked decisions stop before implementation.
The reviewer inspects the actual patch, not just the implementation report.
Only the runner writes reports, ticks tasks and creates local commits.

```bash
# One live assessed checkpoint, including serializer migration and review:
bash scripts/ralph.sh --workspace "$MIGRATION" --mode live \
  --model "$COPILOT_MODEL" --max-tasks 1 --attempts 3 --timeout 300
git -C "$MIGRATION" --no-pager log --oneline -2
git -C "$MIGRATION" --no-pager show --stat HEAD
cat "$MIGRATION/reports/M1-1.log"
cat "$MIGRATION/reports/assessment.json"
cat "$MIGRATION/reports/plan.json"
cat "$MIGRATION/reports/M1-1-review.json"
```

**Success:** M1 changes AuditTrail's target and staged codec, all 31 cases pass
before/after, and independent review approves. The runner then ticks M1 and
creates a local checkpoint with a coauthor trailer. No agent gets shell/commit
permissions. Read-only stages have writes denied; migrator receives only the
assigned absolute write paths. Exact-byte checks reject protected source,
test, dependency, plan or unrelated changes. M1's permitted codec changes also
require serializer replacement and API/behavior characterization; M2/M3 permit
only exact framework changes. Tests alone are not sufficient.

Full deterministic fallback with an intentional failed-then-fixed attempt:

```bash
REPLAY="$(python3 scripts/demo.py prepare migration)"
bash scripts/ralph.sh --workspace "$REPLAY" --mode rehearsal \
  --max-tasks 3 --attempts 3 --fail-first
git -C "$REPLAY" --no-pager log --oneline -4
cat "$REPLAY/reports/M1-1-failure.txt"
```

The invalid first target is rejected and restored; the next attempt succeeds.
Three task commits plus the baseline exist. All projects end at net8.0, with
the modern codec. Inspect the labeled JSON handoffs in reports/.
Rehearsal mode copies the supplied modern source and emits deterministic reports:
**not AI assessment, independent review, or a recording**.

Default limits: one task/run; three attempts/task; 300 seconds/stage call.
Build/test gates each have their own 180-second timeout. The all-three maximum
is two assessment/planning calls plus eighteen implementation/review calls,
plus gate time. A normal full run uses eight calls. Exhaustion leaves the task unchecked and
returns a nonzero exit. Timeout kills the owned process group; logs remain.
Usage JSON and per-attempt logs are under the exercise's `reports/`.
Inspect credits, don't translate model calls into a guaranteed price.

For the combined-diff review, give the reviewer the three local commits, with
shell and writes denied; the presenter exports the patch, not the agent:

```bash
git -C "$REPLAY" diff HEAD~3 HEAD -- src > "$REPLAY/reports/migration.patch"
copilot -C "$REPLAY" --agent reviewer --model "$COPILOT_MODEL" \
  -p "Use nagarro-review on reports/migration.patch and specs/migration.md. Verify M1's serializer/API/wire/decimal contract and M2/M3's exact target changes; report compatibility risk. Do not edit or run shell." \
  --trust-folder --no-ask-user --silent --no-auto-update \
  --disable-builtin-mcps --deny-tool=shell --deny-tool=write
```

## Demo 4 - GitLab pipeline reviewer

**Show:** `.gitlab-ci.yml`, `scripts/ci_review.py`, and
`fixtures/mr-risk.patch`. The deliberate patch removes both null guards.
The existing characterization suite catches the issue; do not falsely claim
the repository lacks that regression test.

```bash
# Local, deterministic fallback:
python3 scripts/ci_review.py
cat reports/mr-review.md

# Live Copilot review, local output only:
python3 scripts/ci_review.py --mode live --model "$COPILOT_MODEL"
```

**Success:** Markdown contains Risk, Findings and Missing tests; null regression
is reported with source locations. Rehearsal is explicitly labeled a limited
fixture rule, not an exhaustive code reviewer. Live output must pass shape/size
validation before posting.

Local mock API posting is exercised by the Python tests: POST to the encoded
project MR notes endpoint, correct body/header, and confirmed numeric note ID.
No real GitLab/Jira system was contacted during validation.

For an actual GitLab demonstration, a human must provision a dedicated trusted
shell runner tagged `copilot-demo` with these runtimes and a licensed Copilot
service identity. Configure masked credentials via GitLab's UI, never in source:
`COPILOT_GITHUB_TOKEN`, `GITLAB_TOKEN`; also set `GITLAB_URL`,
`COPILOT_MODEL`, and `ENABLE_COPILOT_REVIEW=true`.

Create a trusted synthetic MR with the deliberate patch, run the manual
`mr-risk-review` job, and show its note. The job obtains the actual diff from
`CI_MERGE_REQUEST_DIFF_BASE_SHA`, invokes the read-only agent, and passes
validated Markdown to the deterministic posting script.
`GITLAB_TOKEN` is removed from the agent process environment. The script
rejects non-HTTPS origins and redirects, and will not post rehearsal output.
Human review/merge is still mandatory.

Do not expose service credentials to fork/untrusted-branch pipelines.
Same-project filtering and a manual job are not substitutes for trusting the
executed checkout. For production, place posting/runner logic and policy in
an immutable approved CI template and use appropriately scoped credentials.
After an uncertain POST, inspect the MR before retrying; do not blindly duplicate
notes. Real runner/auth/licensing and real note posting remain environment setup,
not locally verified claims.

Optional `/chronicle improve`: run it manually against **your own** approved
session history and review the proposed instructions. This lab does not mine,
publish or store personal history.

## Demo 5 - recurring engineering work

**Show:** `automations/morning-brief.prompt.md`,
`automations/spec-drift.prompt.md`, `fixtures/engineering.json`,
and generated reports. Inputs are intentionally local GitLab/Jira mocks.

```bash
python3 scripts/automation.py brief --date 2026-12-07
python3 scripts/automation.py drift --date 2026-12-07
cat reports/brief-2026-12-07.md
cat reports/spec-drift-2026-12-07.md

# Real Copilot formats the same synthetic facts; script owns the report write.
python3 scripts/automation.py brief --date 2026-12-07 \
  --mode live --model "$COPILOT_MODEL"
```

**Success:** the brief contains MRs !41/!42, failed pipeline 108 and blocker
DEMO-17 for the 2026-12-06 window; it excludes old MR !40 and successful pipeline
109. Live output must retain the required IDs. Report writes stay in `reports/`.
The drift fallback is labeled a source sentinel check, **not semantic proof**;
behavioral acceptance still needs tests and review.

Native app/VS Code path, if enabled by your organization:

1. Open the local Agents/Automations view (or Copilot app Automations).
2. Create a **local** automation from the morning-brief prompt file.
3. Review weekday 09:00 schedule, actual absolute report-directory write scope,
   selected model and read-only tool set. Tighten a permission live.
4. Run now. Open the report and run history.
5. Show a second weekly spec-drift prompt, with Monday 09:00 schedule.

Native scheduling UI and an actual timer firing are manual presenter checks;
this lab does not silently install a persistent schedule. If the UI is absent,
use the **verified local script** and show this opt-in cron configuration:

```text
# Replace /absolute/path and pin your allowed model. Install manually.
0 9 * * 1-5 cd /absolute/path/nagarro-demos && COPILOT_MODEL=gpt-5.6-sol python3 scripts/automation.py brief --date 2026-12-07 --mode live >> reports/schedule.log 2>&1
0 9 * * 1 cd /absolute/path/nagarro-demos && python3 scripts/automation.py drift >> reports/drift-schedule.log 2>&1
```

Create `reports/` before installing cron; cron needs explicit runtime PATH,
Copilot authentication and working-directory access. The fixed brief date is
intentional for the session's historical fixture, not a production daily feed.
For a real daily brief replace the fixture with approved data connectors and
define current-day/timezone boundaries. Otherwise stale dates are rejected
explicitly. Machine must be awake; local automation is not a cloud service.

## Demo 6 - harness inside your product

**Show:** `sdk/src/app.ts`, `sdk/src/tools.ts`, pinned
`sdk/package.json`, and tool-boundary tests.

```bash
# Fully offline model-free rehearsal after npm dependencies are installed:
npm --prefix sdk run demo

# Real runtime, custom tools, permission decisions and streamed events:
COPILOT_MODEL="$COPILOT_MODEL" npm --prefix sdk run live
```

Open the two files under the printed `.demo-workspaces/sdk-*/specs/STORY-142`
path. **Success:** real get_story followed by two write_artifact calls, a spec
with AC1-AC5, and T1-T4 test-first tasks referencing all acceptance IDs.
Live completion validates these identifiers; file existence alone is not success.

SDK: **@microsoft/copilot-sdk 2.0.5-preview.2**, locked dependencies.
Uses `CopilotClient({ mode: "empty" })` and the packaged native runtime with
a private per-run state root. Explicit tool exposure contains only
`get_story` and `write_artifact`; built-in shell/file tools are absent.
Permissions approve only those scoped custom calls and reject other requests,
including requests needing managed approval. Handler code independently validates
paths, IDs, content size and symlinked parents; `wx` prevents overwrites.

`get_story` reads only the synthetic JSON fixture. `write_artifact` accepts only
`specs/STORY-142/spec.md` and `specs/STORY-142/tasks.md`, rejecting traversal,
absolute paths, other story folders, empty content and overwrite attempts.
The delivery skill directory is registered explicitly and its playbook is also
grounding in the system message. No unrestricted filesystem or real Jira/GitLab
MCP connection is exposed.

This is a preview SDK console sample, not a multitenant production service.
Do not promise the deck's startup-latency figures on this machine; no benchmark
was performed. Persistence, authentication/authorization design, audit storage,
concurrency and production tenancy isolation need separate work.

## Verification record and fallback discipline

Verified locally on 7 December 2026 with .NET SDK 8.0.125, Python 3.14.8,
Node 25.5.0, CLI 1.0.119-3 and the pinned SDK above:

| Area | Evidence / result |
| --- | --- |
| Reference service | 15 .NET characterization cases pass |
| Policy/runner/report/API contracts | 13 Python tests pass, including loopback POST |
| SDK | Strict TypeScript build and 4 tool-boundary tests pass |
| Spec Kit | Official template install, live grounded planning and feature prerequisite check pass; source/tests unchanged |
| Review exercise | Intentional null regression fails before repair; live repair/subagent then tests pass |
| Hook | Real CLI `.env` probe denied with policy reason |
| Migration | All-three rehearsal with rejected first attempt and local checkpoints; one real fresh-agent checkpoint verified |
| MR reviewer | Live read-only review flags null contract regression |
| Automation | Deterministic and live synthetic briefs generated with required IDs |
| SDK live | Real runtime calls both tools and validates both traceable artifacts |
| Full rehearsal | `bash scripts/rehearse.sh` exits 0 on the final tree: all six demos pass (expected red baseline, M1–M3 checkpoints, risk note, brief + drift, SDK artifacts) |

Live runs are nondeterministic. Pin models, preserve logs, keep retry budgets
small, and use the labeled deterministic fallbacks if latency or org policy
blocks the session. The fallback is not proof that a live integration succeeded.
No real GitLab runner/note, Jira connector, scheduled timer, VS Code UI click
path, native net48 build, personal `/chronicle` analysis, performance benchmark
or video recording is claimed verified.

Closing line: **Instructions ask. Permissions enforce. Tests push back.
A human reviews and merges.**
