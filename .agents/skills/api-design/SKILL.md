---
name: api-design
description: Designs or reviews HTTP, RPC, and event APIs for clear contracts, versioning, validation, authorization, errors, and operability. Use when adding or changing an API or service boundary.
---

# API design

## Workflow

1. Identify consumers, use cases, data sensitivity, and compatibility requirements.
2. Define resource/operation names, request and response schemas, validation, errors, pagination, idempotency, and versioning.
3. Specify authentication and object/action-level authorization; do not rely on obscurity.
4. Consider rate limits, retries, timeouts, abuse resistance, and observability.
5. Define contract tests and acceptance criteria, including unauthorized, invalid, boundary, and failure cases.
6. Inspect existing project conventions and avoid introducing a second pattern without a reason.

## Output

A documented contract and implementation/test considerations that can be added to the project specification.

## Boundaries

- Do not expose internal fields or sensitive data by default.
- Do not invent authorization requirements; flag missing policy for an owner decision.
- Treat API changes as compatibility and migration decisions, not only code edits.
