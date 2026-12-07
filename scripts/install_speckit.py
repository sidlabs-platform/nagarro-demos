"""Install pinned upstream templates in a disposable spec exercise only."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile
from demo import require_workspace

VERSION = "v0.0.90"
SHA256 = "f9ab84e4de2dc531987f50f0af80e2dd134d72f2ebb689700a3587e6974b5855"


def main():
    workspace = require_workspace(sys.argv[1])
    archive = workspace / "reports/spec-kit.zip"
    archive.parent.mkdir(exist_ok=True)
    subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                    f"https://github.com/github/spec-kit/releases/download/{VERSION}/spec-kit-template-copilot-sh-{VERSION}.zip",
                    "-o", str(archive)], check=True, timeout=120)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Upstream template checksum changed.")
    prefixes = (".github/agents/speckit.", ".github/prompts/speckit.", ".specify/scripts/", ".specify/templates/")
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir() or not info.filename.startswith(prefixes) or "taskstoissues" in info.filename:
                continue
            target = (workspace / info.filename).resolve()
            if not target.is_relative_to(workspace):
                raise ValueError("Unsafe archive path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
            if target.suffix == ".sh":
                target.chmod(0o755)
    print(f"Installed official Spec Kit {VERSION}; constitution preserved: {workspace}")


if __name__ == "__main__":
    main()
