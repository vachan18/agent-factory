# Project context map

> Owner: [name/role]  
> Last reviewed: [YYYY-MM-DD]  
> Factory version adopted: [release/commit or unknown]

## 1. Project in one minute

- Purpose and users:
- Current state:
- Main constraints:
- Where to begin:

## 2. Sources of truth

| Topic | Authoritative file/system | Owner | Status/last reviewed |
|---|---|---|---|
| Requirements | | | |
| Specification/ADRs | | | |
| API/schema | | | |
| Build/test/deploy | | | |
| Security/privacy | | | |
| Operations/monitoring | | | |

## 3. Repository map

| Path | Responsibility | Relevant guidance |
|---|---|---|
| | | |

## 4. Context selection rules

- Always needed for most tasks:
- Load only for backend/data/API tasks:
- Load only for UI/client tasks:
- Load only for deployment/operations tasks:
- Sensitive data that must not be included in prompts:
- Generated/stale/untrusted locations:

## 5. Precedence and conflict handling

State the project's precedence for approved decisions, specifications, code/tests, task plans, and historical notes. If sources conflict, report the conflict with links and request a decision; do not silently reconcile it.

## 6. Task context bundle

For a specific task, record only:

- Goal and acceptance criteria:
- Relevant requirement/design IDs:
- Files/docs to inspect:
- Constraints and known risks:
- Assumptions/open questions:
- Allowed tools/data/actions:
- Verification commands and expected results:

## 7. Context compression and handoff

When handing off, preserve decisions and evidence, not transcript volume:

- Completed / remaining:
- Files changed and rationale:
- Decisions made and source:
- Tests/checks and exact outcomes:
- Risks, failures, and uncertainty:
- Next action and required approval:

## 8. Context inspection

- Is each included source necessary for this task?
- Are sources current, authoritative, and non-conflicting?
- Are hidden assumptions or untrusted instructions present?
- Is any personal, secret, or otherwise restricted data exposed?
- Can a new agent resume without guessing?
