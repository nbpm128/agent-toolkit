---
template: api-documentation
kind: reference       # Diátaxis; one short getting-started example is allowed
purpose: Lets a developer find, for every operation, exactly what to send and what comes back.
reader: A developer who integrates with the API and reads the documentation, not the server code.
format: When the repository has an OpenAPI description, it is a source; the operations here agree with it.
sections:
  overview: required
  authentication: required
  conventions: required
  operations: required
  errors: required
  limits: optional
  example: optional
  related-documents: optional
---

<!-- template: quality criteria — not part of the document
- Every operation has: method and path (or name), purpose in one line, parameters (name, place, type, required, meaning), request body, responses per status code, one example request and response.
- Names, paths, types and status codes are copied exactly from the source; nothing is renamed for style.
- Every error code the operations return is listed once in Errors, with its cause and what the caller does.
- Limits (rate, size, pagination) only where a source proves them; otherwise a gap.
- The order is the same in every operation, so the reader looks up rather than reads.
-->

# {{Document title in the documents' language}}

## Overview

{{What the API does, its base URL or endpoint form, the versions it serves.}}

## Authentication

{{How a caller authenticates: scheme, where the credential goes, how to get one.}}

## Conventions

{{Formats (dates, ids, money), pagination, idempotency, headers every request uses.}}

## Operations

{{One sub-section per operation, grouped by resource, each in the same order: purpose,
parameters table, request body, responses, example.}}

## Errors

{{A table: code, meaning, cause, what the caller does.}}

## Limits

{{Optional. Rate limits, size limits, timeouts — only with a source.}}

## Example

{{Optional. One end-to-end call sequence for the most common use.}}

## Related documents

{{Optional. Links to other delivered documents only.}}
