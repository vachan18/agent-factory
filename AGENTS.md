# Agent Factory shared instructions

- Treat this repository as a reusable guidance library. Templates are incomplete until a project owner supplies and approves project-specific facts and decisions.
- Before editing, read the relevant section of `docs/AI-SDLC.md`, the artifact matrix, and the specific template or skill involved. Load only material relevant to the task.
- Keep stage artifacts traceable: requirements link to design decisions; design decisions link to acceptance criteria and tests; risks link to controls, owners, and verification.
- Mark assumptions, proposals, decisions, unknowns, and approvals distinctly. Do not invent project facts to fill a template.
- Instructions and skills are guidance, not enforcement. Never claim that a Markdown rule provides sandboxing, permissions, secret protection, scanning, or approval gates.
- Skill discovery and activation can vary by agent, client surface, and version. For important workflows, verify activation in the target client; for mandatory behavior, use an enforceable control.
- Preserve project-local conventions and user changes. Do not overwrite or delete files as part of adoption without explicit review and approval.
- When adding, renaming, removing, or changing the purpose of a skill, template, or user-facing workflow in this repository, update `docs/GETTING-STARTED.md` in the same change so newcomers see current information. `scripts/validate.py` fails if its skill or template tables are out of date; other sections need a manual check.
- `instructions/AGENTS.md` and `instructions/CLAUDE.md` are what `adopt.py` copies into projects. Keep rules about maintaining this repository out of them; put those here.
- Make narrow changes, validate links/frontmatter/structure, and report checks and any unverified agent behavior honestly.
- Do not delegate a single continuous code/document trace. For separate tasks, parallelize only when the work is genuinely independent and repository instructions allow it.
