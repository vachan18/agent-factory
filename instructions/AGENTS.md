# Shared agent instructions

These instructions come from Agent Factory. Edit them to fit this project; where they conflict with the project's own rules, the project's rules win.

## Project facts

Fill in each line, and delete the ones that do not apply. If a line you need is empty, look in the project's README, scripts and CI, and ask if they do not settle it. Do not guess a command.

- Run the tests for one file or area:
- Run the full test suite:
- Lint, format and type check:
- Build and run locally:
- Facts the code does not show, such as an outside system that still depends on an old endpoint:

## Working rules

- Before starting a task, read the relevant stage in `docs/AI-SDLC.md` and the artifact matrix in `docs/ARTIFACT-MATRIX.md`, then only the template or skill the task needs.
- The files in `templates/` are blank forms. A project document is incomplete until a project owner supplies and approves its facts and decisions. Do not invent project facts to fill a template.
- Keep stage artifacts traceable: requirements link to design decisions; design decisions link to acceptance criteria and tests; risks link to controls, owners, and verification.
- Mark assumptions, proposals, decisions, unknowns, and approvals distinctly.
- Instructions and skills are guidance, not enforcement. Never claim that a Markdown rule provides sandboxing, permissions, secret protection, scanning, or approval gates.
- Skill discovery and activation can vary by agent, client surface, and version. For mandatory behavior, rely on an enforceable control such as CI, required review, or the agent's permission settings.
- Preserve local conventions and user changes. Do not overwrite or delete files without explicit review and approval.
- Make narrow changes, run the relevant checks, and report what was verified, what was not run, and any remaining uncertainty.
- Do not delegate a single continuous code or document trace. Parallelize only work that is genuinely independent.
