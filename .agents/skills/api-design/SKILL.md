---
name: api-design
description: Designs or reviews HTTP, RPC, and event APIs for clear contracts, compatibility, validation, authorization, errors, and operability. Use when adding, changing, versioning, or reviewing an endpoint, RPC method, event, or service boundary. Not for internal function signatures inside one module.
---

# API design

## When to use

- Adding or changing an endpoint, RPC method, webhook, or event that another service, client, or team consumes.
- Reviewing an API proposal or a pull request that changes a contract.
- Deciding whether a change is breaking and how to version or migrate it.

Do not use it for functions, classes, or modules that never cross a process or team boundary; follow the project's normal code conventions there. For storage schemas behind the API, use `database-design`.

## Workflow

1. Inspect the project's existing APIs first: naming, error format, pagination, auth, and versioning. Follow them unless there is a stated reason to differ.
2. Identify consumers, use cases, data sensitivity, and compatibility requirements.
3. Define operation names, request and response schemas, validation rules, errors, pagination, idempotency, and versioning.
4. Specify authentication and object- and action-level authorization. Do not rely on obscurity.
5. Classify every change to an existing contract as additive or breaking. For a breaking change, define the version or migration path and how current consumers are told.
6. Consider rate limits, retries, timeouts, abuse resistance, and observability.
7. Define contract tests and acceptance criteria, including unauthorized, invalid, boundary, and failure cases.

## Example

Weak contract, which leaves every decision to the implementer:

```text
POST /orders  -> creates an order, returns the order
```

Reviewable contract:

```text
POST /v1/orders
Auth: user token; caller may only create orders for their own account (403 otherwise)
Headers: Idempotency-Key required; a repeated key returns the original 201 response
Request: { items: [{ sku: string, qty: int 1..99 }] (1..50 items), note?: string <= 500 chars }
201: { id, status: "pending", items, total: { amount: int (minor units), currency }, created_at }
400: validation error, using the project's standard error body with a field path per error
409: SKU out of stock      429: rate limited, Retry-After header
Compatibility: new endpoint, additive
Tests: happy path, other user's account (403), qty 0 and 100 (400), replayed key (same 201), unknown SKU
```

## Output

Add the contract to the API section of `templates/specification.md` when the project uses it. Otherwise produce, for each operation:

- Operation, consumers, and whether the change is additive or breaking.
- Request and response schemas with validation rules and limits.
- Authentication, authorization rule, and error responses in the project's format.
- Idempotency, pagination, rate limits, and timeouts where they apply.
- Version or migration plan for breaking changes.
- Contract tests and acceptance criteria.
- Open questions with a decision owner.

## Done when

- Every operation has defined request, response, and error schemas.
- Authorization is stated per operation, or marked as an open decision with an owner.
- Each change to an existing contract is labelled additive or breaking, and each breaking change has a migration path.
- Contract tests cover success, invalid input, unauthorized access, and at least one failure case.
- The design follows the project's existing API conventions, or the difference is explained.

## Boundaries

- Do not expose internal fields or sensitive data by default.
- Do not invent authorization requirements; flag missing policy for an owner decision.
- Treat API changes as compatibility and migration decisions, not only code edits.
