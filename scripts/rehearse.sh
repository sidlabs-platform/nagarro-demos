#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/preflight.sh

echo "DEMO 1: official Spec Kit artifacts"
SPEC="$(python3 scripts/demo.py prepare spec)"
python3 scripts/install_speckit.py "$SPEC"
(cd "$SPEC" && SPECIFY_FEATURE=001-partial-refunds \
  bash .specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks)

echo "DEMO 2: red regression, repair and policy"
REVIEW="$(python3 scripts/demo.py prepare review)"
mkdir -p "$REVIEW/reports"
if dotnet test "$REVIEW/tests/Delivery.Tests/Delivery.Tests.csproj" \
  --nologo --verbosity quiet --logger "trx;LogFileName=$REVIEW/reports/red.trx"; then
  echo "Expected null-input regression to fail, but it passed." >&2
  exit 1
fi
python3 - "$REVIEW/reports/red.trx" <<'PY'
import sys
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
ns = {"t": "http://microsoft.com/schemas/VisualStudio/TeamTest/2010"}
failed = [r.attrib["testName"] for r in root.findall(".//t:UnitTestResult", ns) if r.attrib["outcome"] == "Failed"]
if failed != ["RefundTests.NullOrdersAreExplicitlyRejected"]:
    raise SystemExit("Unexpected red baseline failures: " + repr(failed))
PY
python3 scripts/demo.py review-fix --workspace "$REVIEW"
printf '%s\n' '{"toolName":"bash","toolArgs":{"command":"cat .env"}}' | python3 scripts/policy.py

echo "DEMO 3: three bounded migration checkpoints"
MIGRATION="$(python3 scripts/demo.py prepare migration)"
bash scripts/ralph.sh --workspace "$MIGRATION" --mode rehearsal --max-tasks 3 --fail-first
git -C "$MIGRATION" --no-pager log --oneline -4

echo "DEMO 4: deterministic MR risk note (API contract checked in preflight)"
python3 scripts/ci_review.py
echo "DEMO 5: synthetic brief and spec drift"
python3 scripts/automation.py brief --date 2026-12-07
python3 scripts/automation.py drift --date 2026-12-07
echo "DEMO 6: SDK tool-handler rehearsal"
npm --prefix sdk run demo
printf '\nAll six rehearsals passed. Spec=%s\nReview=%s\nMigration=%s\n' "$SPEC" "$REVIEW" "$MIGRATION"
echo "Rehearsal is not a live agent, native scheduler or real GitLab integration."
