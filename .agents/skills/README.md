# Agent Factory skills

Skills are focused workflows loaded when relevant. Keep the description and instructions scoped; do not treat a skill as a substitute for project-specific requirements, approved architecture, or enforced security controls.

This library uses the open `SKILL.md` folder pattern. Product discovery differs: verify the supported project skill directory for the agent and client surface. For example, Copilot documents `.agents/skills`, while Claude Code documents `.claude/skills`; see [agent compatibility](../../docs/AGENT-COMPATIBILITY.md).

Every skill needs `##` sections named `When to use`, `Example`, and `Done when`, plus a boundaries section whose heading contains "Boundaries" or "safety". Headings inside code blocks do not count. `scripts/validate.py` fails when one is missing.

Skills that mention factory templates include a standalone output fallback. Use a template only when it is available in the current project or factory checkout. Discovery and automatic selection are best-effort; do not treat a skill as a mandatory policy gate.

Skills in this library:

- `karpathy-guidelines`
- `requirements-discovery`
- `specification-design`
- `context-engineering`
- `harness-engineering`
- `testing-evaluation`
- `ai-security-threat-modeling`
- `pr-ticket-quality`
- `api-design`
- `database-design`
- `ui-ux-accessibility`
- `debugging`
- `code-review`
- `release`
