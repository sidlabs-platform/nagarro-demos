from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[4]
subprocess.run(
    ["dotnet", "test", "tests/Delivery.Tests/Delivery.Tests.csproj", "--nologo"],
    cwd=root, check=True, timeout=180,
)
