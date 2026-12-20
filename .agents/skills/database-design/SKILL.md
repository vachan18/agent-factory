---
name: database-design
description: Designs or reviews relational and document data models, constraints, indexes, migrations, retention, and access patterns. Use when adding or changing tables, collections, columns, indexes, migrations, or data lifecycle rules. Not for writing a one-off query against an unchanged schema.
---

# Database design

## When to use

- Adding or changing tables, collections, columns, keys, constraints, or indexes.
- Writing or reviewing a migration or backfill.
- Defining retention, deletion, audit, or residency rules for stored data.

Do not use it for a one-off query or report against a schema that is not changing. For the API that exposes the data, use `api-design`.

## Workflow

1. Inspect the existing schema, migrations, and naming conventions first, and follow them unless there is a stated reason to differ.
2. Gather access patterns, consistency needs, volume and latency assumptions, ownership, and data classification.
3. Model entities, relations, keys, constraints, indexes, and lifecycle; justify normalization or denormalization.
4. Define migration, backfill, rollback or forward recovery, and compatibility with the application versions that will run during the rollout.
5. Address authorization, encryption, retention, deletion, audit, backup, and data residency as applicable.
6. Verify query plans and performance against representative volumes; include migration and integrity tests.
7. Document assumptions and validate uncertain workload or data requirements with owners.

## Example

Weak migration, which locks the table and breaks the running app:

```text
ALTER TABLE users RENAME COLUMN name TO full_name;
```

Safe plan:

```text
1. Add nullable column full_name; deploy app that writes both name and full_name.
2. Backfill full_name from name in batches of 10k rows; verify counts match.
3. Deploy app that reads full_name only.
4. Drop name in a later release, after confirming no reader uses it.
Rollback: before step 4, redeploy the previous app; name is still complete.
Tests: backfill on a copy of production-sized data, row-count and null checks.
```

## Output

A schema proposal and migration plan for the project's specification or review. When the project uses `templates/specification.md`, add it to the data model section. Otherwise include:

- Entities, fields and types, keys, constraints, indexes, and the access pattern each index serves.
- Data classification, retention, deletion, and audit rules.
- Migration steps in deploy order, backfill method, and rollback or forward-recovery path.
- Performance and integrity tests, with the data volume used.
- Assumptions and open questions with a decision owner.

## Done when

- Every new index names the query it serves, and every constraint names the rule it enforces.
- The migration can run while the current application version is live, or the required downtime is stated and approved.
- Recovery is defined for each step, and steps that cannot be undone are marked.
- Sensitive fields have a classification and retention rule.
- Migration and integrity tests are listed with the data volume they run against.

## Boundaries

- Never run destructive or production data changes without explicit approval and an approved recovery plan.
- Do not include real secrets or personal data in examples or test fixtures.
- Do not assume a migration is reversible unless its data effects are actually recoverable.
