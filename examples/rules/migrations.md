---
paths:
  - "**/migrations/**/*"
  - "db/migrate/**/*"
  - "**/alembic/versions/**/*"
---

# Database migrations

- Do not edit a migration that may already have run in a shared environment. Add a new migration instead.
- Make each migration reversible, or say in it why it cannot be.
- For a large or busy table, avoid long locks: add first, backfill in batches, switch reads, and remove the old column or table in a later release.
- Keep large data backfills out of schema migrations.
- Do not run migrations against a shared or production database. Ask first.
