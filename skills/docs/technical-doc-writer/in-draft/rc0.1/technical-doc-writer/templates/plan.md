---
status: draft   # draft | approved — only the user's explicit "approve" sets approved
---

# Documentation plan

> This is what the user approves. It draws the need → section mapping before any text exists.
> Show it together with work/gaps.md and artifacts/traceability.md.

## Documents

| File | Template | Reader |
|---|---|---|
| {{file name in artifacts/, e.g. user-guide.md}} | {{built-in template id, e.g. user-guide, or a project template path, e.g. templates/acme-guide.md}} | {{the reader from intake}} |

## Outline

> One block per document. Each line maps a template section id to the heading the document will
> use, in the document's language: `- <section-id>: <heading>`. Every required id of the
> template appears. A section the template does not name uses the id `extra`.

### {{file name}}

- {{section-id}}: {{heading as it will appear in the document}}
