---
project: {{short name of the documentation project, kebab-case}}
language: {{language of the documents; default: the user's language}}
---

# Intake

> Fill each field from the code and the documents first. Ask the user only the fields marked
> `ask`, and only those the sources did not answer, in one round with options
> (references/questions.md). Replace every `{{…}}`.

## Product area

{{ask — which part of the product's functionality the documentation covers, in the user's words}}

## Documents

{{ask — which documents from the catalog: technical-specification, getting-started, user-guide,
installation-guide, api-documentation, troubleshooting-guide, release-notes; or a set of several.
A document outside the catalog is proposed to the user, not written.}}

## Readers

{{ask — for each document: who reads it, what they already know, what they must be able to do
after reading. One line per document.}}

## Sources

{{from code — repositories and paths that hold the area; requirements, specifications,
existing documents, OpenAPI descriptions found in the repository. ask — sources the user has
outside the repository (PDF, notes, tickets, links to websites). Every source found here goes
to sources/sources.md. A link the user gives is a source; whether documents may link to it is
asked at the gate.}}

## Customer template or style guide

{{ask — does the customer have a template, a sample document or a style guide for these
documents? If yes: where it is. "No" is a valid answer.}}

## Out of scope

{{ask — what the documentation must not cover. "Nothing named" is a valid answer.}}
