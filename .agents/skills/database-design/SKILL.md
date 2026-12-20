---
name: database-design
description: Designs or reviews relational and document data models, constraints, indexes, migrations, retention, and access patterns. Use when changing persistence schemas or data lifecycle.
---

# Database design

## Workflow

1. Gather access patterns, consistency needs, volume/latency assumptions, ownership, and data classification.
2. Model entities, relations, keys, constraints, indexes, and lifecycle; justify normalization/denormalization.
3. Define migration, backfill, rollback/forward-recovery, and compatibility with deployed application versions.
4. Address authorization, encryption, retention, deletion, audit, backup, and data residency as applicable.
5. Verify query plans and performance against representative volumes; include migration and integrity tests.
6. Document assumptions and validate uncertain workload/data requirements with owners.

## Output

A schema proposal and safe migration/test plan for the project's specification or review.

## Boundaries

- Never run destructive or production data changes without explicit approval and an approved recovery plan.
- Do not include real secrets or personal data in examples or test fixtures.
- Do not assume a migration is reversible unless its data effects are actually recoverable.
