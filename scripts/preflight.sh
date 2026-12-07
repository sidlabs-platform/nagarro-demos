#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in python3 dotnet node npm git curl; do
  command -v "$tool" >/dev/null || { echo "Missing runtime: $tool" >&2; exit 1; }
done
dotnet --version
node --version
python3 --version
dotnet test tests/Delivery.Tests/Delivery.Tests.csproj --nologo --verbosity quiet
python3 -m unittest discover -s tests_python -v
npm --prefix sdk test
if command -v copilot >/dev/null; then
  copilot --version
  help="$(copilot --help)"
  for flag in --agent --allow-tool --no-ask-user --model --secret-env-vars --trust-folder; do
    printf '%s\n' "$help" | grep -q -- "$flag" || { echo "Missing CLI flag: $flag" >&2; exit 1; }
  done
else
  echo "Copilot CLI absent: rehearsal only; live demos are not ready."
fi
