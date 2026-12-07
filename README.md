# Nagarro Champions: applied agentic demos

Six synthetic, local-first demos from the attached Session 2 deck and speaker
notes. **Start with [the ordered presenter runbook](docs/runbook.md).**

1. Spec-driven brownfield feature with official, pinned Spec Kit commands.
2. Delivery review skill, read-only subagent and a policy hook.
3. Assessed .NET migration: specialist handoffs, real serializer remediation,
   independent review and script-owned characterization checkpoints.
4. Read-only Copilot review in GitLab CI; script-owned MR note posting.
5. Morning brief and spec-drift automations using local GitLab/Jira fixtures.
6. Delivery copilot app using the real Microsoft Copilot SDK.

```bash
npm --prefix sdk ci
bash scripts/preflight.sh
# All six deterministic rehearsals (Spec Kit template download needs network):
bash scripts/rehearse.sh
```

Rehearsals do not call a model. Explicit `--mode live` / `--live` commands need
Copilot sign-in, an allowed model and credits. The runbook distinguishes verified
local runs from GitLab runner and native scheduling setup that requires your
environment. Nothing pushes or merges; migration commits exist only in disposable
`.demo-workspaces/` repositories.