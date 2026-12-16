---
template: technical-specification
kind: reference       # Diátaxis; the solution overview and decisions add explanation
purpose: States what the product area must do and how it is built, so that it can be built, tested and changed.
reader: A developer, tester or architect who works on the product area.
format: Section set is a light form of arc42.
sections:
  purpose-and-scope: required
  context: required
  functional-requirements: required
  quality-requirements: required
  constraints: required
  solution-overview: required
  runtime-scenarios: optional
  interfaces: optional
  data: optional
  deployment: optional
  decisions: optional
  risks: optional
  glossary: required
---

<!-- template: quality criteria — not part of the document
- Every requirement is one testable statement, with the customer's requirement id when there is one.
- Quality requirements carry a measure (time, rate, size, percentage), not an adjective.
- The context diagram (Mermaid) shows every external system and user the area talks to.
- The solution overview names components the way the code names them, and says what each is responsible for.
- Every term the reader may not know is in the glossary, defined once, and used with one meaning everywhere.
- For this reader, names of modules and public interfaces are visible things; code lines are still not.
-->

# {{Document title in the documents' language}}

## Purpose and scope

{{What the product area is for, what it covers, what it does not.}}

## Context

{{The area and its neighbours: users and external systems, what passes between them. A Mermaid
diagram.}}

## Functional requirements

{{A table: id, requirement (one testable statement), source requirement.}}

## Quality requirements

{{A table: quality, measure, how it is checked.}}

## Constraints

{{Technical, organisational and legal constraints the solution must keep.}}

## Solution overview

{{Main components and what each is responsible for; a Mermaid diagram.}}

## Runtime scenarios

{{Optional. Key scenarios as Mermaid sequence diagrams with a short description.}}

## Interfaces

{{Optional. Interfaces to other systems: protocol, data, owner. Link to the API documentation when
it is part of the set.}}

## Data

{{Optional. Main entities, their fields and rules.}}

## Deployment

{{Optional. Where the components run and how they connect.}}

## Decisions

{{Optional. Decisions that shape the solution: the decision, the alternative turned down, why.}}

## Risks

{{Optional. Known risks and technical debt, with their effect.}}

## Glossary

{{Every term, defined once.}}
