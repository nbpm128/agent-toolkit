# Approaches to structure

> Read before drawing the first documentation plan in a session. These three approaches decide
> what goes into a section and where a section ends; the templates already apply them, so this
> file matters most when the plan departs from a template or a customer template is used.

## Diátaxis — one kind of need per section

Diátaxis (Daniele Procida) sorts documentation by the reader's need into four kinds. A section
that mixes two kinds serves neither reader fully.

| Kind | The reader wants to | A section of this kind | Not in it |
|---|---|---|---|
| Tutorial | learn by doing, guided | leads through one safe, complete exercise | choices, alternatives, full reference |
| How-to | reach a goal they already have | gives steps to the goal, assumes competence | teaching, background |
| Reference | look up a fact | describes the thing completely, in a fixed order | instructions, opinion |
| Explanation | understand why | gives context, reasons, trade-offs | steps, exhaustive detail |

Catalog mapping: Getting Started is a tutorial; User Guide, Installation Guide and
Troubleshooting Guide are how-to; API
Documentation and Release Notes are reference; the Technical Specification is reference with
explanation in its overview and decisions. When a section needs another kind, link to it
instead of mixing it in.

## Minimalism — action, error, nothing extra

Minimalism (John M. Carroll) comes from studying people who learn software by using it:

1. Start from the reader's real tasks, named by their goals.
2. Let the reader act early; put explanation where the action needs it.
3. Help the reader notice an error and recover from it: say what they see when a step works and
   when it fails.
4. Cut what the reader does not need for the task.

Consequences in the templates: tasks named by goals, a check after each task, a troubleshooting
guide organised by symptom.

## Every Page is Page One — the reader arrives in the middle

Every Page is Page One (Mark Baker): readers arrive from search, from a link, from a message,
seldom from the start. Each topic must work alone:

1. It is self-contained: it holds what its purpose needs, or links to it.
2. It has one specific, limited purpose.
3. It follows the pattern of its type, so the reader knows where to look.
4. It establishes its context: for whom, which product area, what must be true first.
5. It assumes a qualified reader and stays on one level of detail.
6. It links richly to the topics around it.

Consequence: every task and every problem entry says what is needed first, even when an earlier
section said it, with a link instead of a repeat where the text would be long.

## Known formats used by templates

| Document | Format | What it fixes |
|---|---|---|
| Release Notes | Keep a Changelog | Change groups: Added, Changed, Deprecated, Removed, Fixed, Security; newest first. |
| API Documentation | OpenAPI description, when the product has one | A source for operations, parameters and responses; the document agrees with it. |
| Technical Specification | arc42 (light form) | The section set: scope, context, requirements, constraints, solution, runtime, deployment, decisions, risks, glossary. |
