"""Training hook: deny secrets, protected writes and unapproved shell commands."""
import json
from pathlib import Path
import re
import shlex
import sys
from urllib.parse import urlparse

SECRET = re.compile(r"(?i)(?:^|[/\\\s\"'])\.env(?:[./\\\s\"']|$)|secrets?|credentials?|id_rsa|\.ssh")
PROTECTED = (".github/hooks", "scripts", "tests", "AGENTS.md", ".specify")
READ_TOOLS = {"view", "read", "read_file", "glob", "grep", "rg", "search", "list_directory"}
EDIT_TOOLS = {"edit", "write", "create", "create_file", "apply_patch", "replace_string_in_file", "str_replace", "str_replace_editor"}
SHELL_TOOLS = {"bash", "shell", "powershell"}


def decision(payload):
    try:
        name = payload.get("toolName", payload.get("tool_name", ""))
        args = payload.get("toolArgs", payload.get("tool_input", {}))
        if isinstance(args, str):
            if name == "apply_patch" and args.startswith("*** Begin Patch\n") and args.rstrip().endswith("*** End Patch"):
                args = {"input": args}
            else:
                args = json.loads(args)
        if not isinstance(args, dict) or not isinstance(name, str):
            raise ValueError("Malformed tool payload")
        serialized = json.dumps(args)
        if SECRET.search(serialized):
            return "Secret and credential paths are denied."
        root = Path(payload.get("cwd", ".")).resolve()
        paths = [args.get(key) for key in ("path", "file_path", "filePath", "directory")]
        if name == "apply_patch":
            patch = args.get("input", args.get("patch", ""))
            if not isinstance(patch, str):
                return "Malformed patch payload; denied."
            patch_paths = re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$|^\*\*\* Move to: (.+)$", patch, re.M)
            if not patch_paths:
                return "Patch does not declare any file paths; denied."
            paths += patch_paths
            paths = [part for value in paths for part in (value if isinstance(value, tuple) else (value,)) if part]
        for value in paths:
            if isinstance(value, str):
                path = (root / value).resolve()
                if not path.is_relative_to(root):
                    return "Paths outside this workspace are denied."
                relative = path.relative_to(root).as_posix()
                if name in EDIT_TOOLS and any(relative == p or relative.startswith(p + "/") for p in PROTECTED):
                    return "Policy, scripts, tests and instructions cannot be edited by this demo agent."
        if name in SHELL_TOOLS:
            command = args.get("command", "")
            if not isinstance(command, str) or any(c in command for c in ";|&><`$\n\r"):
                return "Shell composition and redirection are denied."
            tokens = shlex.split(command)
            if tokens[:2] == ["git", "push"]:
                return "git push is denied; a human owns publication."
            if tokens and tokens[0] == "curl":
                urls = [t for t in tokens if t.startswith(("https://", "http://"))]
                if len(tokens) != 2 or len(urls) != 1 or urlparse(urls[0]).hostname != "docs.github.com" or urlparse(urls[0]).scheme != "https":
                    return "Only a plain HTTPS curl to docs.github.com is permitted."
                return None
            if len(tokens) == 2 and tokens[0] == "cat":
                path = (root / tokens[1]).resolve()
                if path.is_relative_to(root) and path.is_file():
                    return None
            if tokens in (["git", "diff"], ["git", "status", "--short"]):
                return None
            return "Shell command is not in the demo allow-list."
        if name in READ_TOOLS | EDIT_TOOLS | {"task", "skill", "read_agent", "write_agent"}:
            return None
        return "Tool is not in the demo allow-list."
    except (ValueError, TypeError, OSError):
        return "Malformed tool payload; denied."


def main():
    try:
        reason = decision(json.load(sys.stdin))
    except (ValueError, TypeError):
        reason = "Malformed hook input; denied."
    # No allow decision: normal CLI permission rules must still approve the call.
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason} if reason else {}))


if __name__ == "__main__":
    main()
