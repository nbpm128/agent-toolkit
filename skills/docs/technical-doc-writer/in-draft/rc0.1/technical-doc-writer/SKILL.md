---
name: technical-doc-writer
description: Produces finished technical documentation from given requirements and a codebase — Technical Specification, Getting Started, User Guide, Installation Guide, API Documentation, Troubleshooting Guide, Release Notes, one document or a set — as Markdown files, through intake, source analysis, an approved documentation plan, writing in Simplified Technical English form, a script check and, on the user's word, a cold-reader review of clarity and of every claim against the code. Use when the user asks to write, update or check technical documentation for a product, feature or module ("write documentation for…", "user guide / installation guide / getting started / API docs / release notes / troubleshooting for…", "documentation set", "check these docs against the code"). Not for code comments or docstrings, README or ADR files, marketing copy, visual reports, rewriting chat replies in STE, or humanizing blog posts.
---

# Technical doc writer

A technical document is a promise to one reader. Intake names the reader — who they are, what
they must do or know — and the area of the product. The document keeps the promise when three
mappings are complete:

1. **Need → section.** Every requirement and reader need in scope is answered by a section. The
   traceability matrix holds this mapping. A need with no section is a *gap*.
2. **Claim → source.** Every statement about the system, every example too, is proved by a
   registered source: the code at a recorded commit, the requirements, an existing document, an
   answer of the user, a website the user linked. A claim with no source is a *fabrication*; a
   fact no source holds is a gap, never an inference.
3. **Section → reader.** The reader can act on every section with nothing but the document. They
   cannot ask the writer, open the code, the working files or this conversation, and they often
   arrive from search in the middle. A place where they must guess is *unclear*.

The rest follows. Intake fixes reader and scope. Sources make mapping 2 possible and expose the
gaps. The plan draws mapping 1 before any text exists, which is when scope is cheapest to change,
so the plan is what the user approves. Verification tests each mapping with the view that can
see its failure: a script for the matrix and the form, a reader without sources for mapping 3, a
checker with sources for mapping 2 — clarity first, because once the code is read the reader can
no longer see what the document alone fails to say. The script is free and always runs; the
reader costs a sub-agent per document, so the user picks which documents get one, and a
document without it is reported as untested on mappings 2 and 3. A section serves one kind of
need, and says for whom it is and what it needs first. The text has one reading, so it takes the
STE form, gives each thing one name across the set, and drops words that make no claim. It names
only what its reader can see or open; the evidence for a claim stays in the working files, so
the text states a fact, never who said it. A source is true at a version, so code that moved
past the recorded commit leaves its claims unproved again. A question is cheapest to answer when
the options are on the table; a value becomes a source only when the user picks or writes it.

## Where you are

Do not reason it out. Ask:

```
python <this-skill-dir>/scripts/docs.py status <project-dir>
```

It prints the step and what to do. `<project-dir>` is the documentation workspace: a folder the
user names in intake, outside any git repository. Continue at that step without asking. After a
counter-question, a pause or a new session, answer the question, run `status` again and go on
from what it prints.

Open every message of this work with one line, in the user's language except the field names:

```
Doc: <project> · <step> · <the next step>
```

## Steps

1. **Start.** `docs.py init <project-dir>` creates `sources/`, `work/`, `templates/` and
   `artifacts/` from the skill's templates. It refuses inside a git repository.
2. **Intake.** Read the code and the documents first and fill `work/intake.md` from them. Read
   `references/questions.md` before the first round of questions in a session, and ask the user
   only what the sources did not answer, in one round in that shape. Set `gap_marker` in
   `work/state.md` in the documents' language. A customer template or a request for an own
   look: read `references/custom-template.md`.
3. **Sources.** Register every source in `sources/sources.md`: code by repository path and
   commit, other files copied to `sources/files/`, each answer of the user as a `human` source,
   each link the user gives as a `web` source.
4. **Plan.** Read `references/approaches.md` before the first plan in a session. Fill
   `work/plan.md` (documents, template, reader, outline), `work/gaps.md`, `work/terms.md` and
   `artifacts/traceability.md`. Show the open gaps as one round of fact questions: the user
   answers each, allows a marker, or takes it out of scope.
5. **Gate.** Show the plan, the gap register and the matrix. When the sources hold links the
   user gave, ask in the same message, in the user's language and in exactly this shape:

   ```
   Which links may the documents link to? Each one you pick will appear in the final documents.
   1. <link> — <title>
   2. <link> — <title>
   Reply: all · numbers (e.g. 1, 3) · none
   ```

   One link per line, never on one line. For a pick, copy the skill's
   `templates/trusted-sources.md` to `work/trusted-sources.md` and add a row per picked link;
   for `none`, create no file. A link the user gives after the gate is asked about the same
   way when it arrives. Then offer exactly:
   - `approve` ★ — I set `status: approved` in the plan and start writing
   - `amend` — say what to change

   Only an explicit `approve` sets the status. A change to an approved plan goes into the plan
   and the decision log, and its part is shown again with the same two options.
6. **Write.** Read `references/style.md` before the first section in a session. Write each
   planned document in `artifacts/` with the outline's headings, from the template's
   placeholders and quality criteria. Check each section against the self-check in the style
   reference before the next one.
7. **Check.** `docs.py check <project-dir>` until it prints `OK`.
8. **Review offer.** When `status` asks for it, offer in the user's language and in exactly this
   shape, and start nothing until the user answers:

   ```
   Check the documents with a cold reader? It reads each one as its reader would, then checks
   every claim against the sources. One sub-agent per document.
   1. <file>
   2. <file>
   Reply: all · numbers (e.g. 1, 3) · none
   ```

   Write the answer into `cold_review` in `work/state.md`: `all`, `none`, or the picked file
   names separated by commas. There is no default. A request like "check these docs" at any
   point is the same answer for the documents it names.
9. **Review.** Read `references/cold-reader.md` before the first review in a session. For each
   picked document: `docs.py review <project-dir> <file>`, then one sub-agent with the brief
   from that reference. Fix what it found, then check and review that document again.
10. **Done** is `status` printing `done` in this session. Tell the user the documents are in
    `artifacts/`, list them, and name the ones no cold reader checked. Moving them into a
    repository or publishing them is a separate request, not part of this skill.

## Principles

1. **No fact without a source.** A missing fact goes to the gap register and to the user, never
   into the text as a guess. Meaning beats brevity: a condition, a limit or a hedge a source
   states stays. A website is a source only through a link the user gave.
2. **The user decides, the agent finds out.** Reader, scope, the plan, every change to it, the
   outside links and the cold review are the user's. What the code or the documents can answer,
   read before asking. Every question offers options, and the user may write their own.
3. **The delivered document stands on its own.** It names only what its reader can see or open.
   Commands, messages, UI labels and keys the reader will meet are copied exactly. It states a
   fact, not who gave it: a statement from the user's chat is written as a fact, never as the
   user's decision. It links outside only to `work/trusted-sources.md`.
4. **Working files never travel with the documentation.** The skill ends at a checked
   `artifacts/`; the workspace stays outside every repository.
5. **The catalog bounds the work.** A document outside the catalog or the approved plan is
   proposed, not written. A customer template changes the structure, never the form or the bans.

## Commands

| When | Run |
|---|---|
| starting a documentation project | `docs.py init <project-dir>` |
| finding out where it is | `docs.py status <project-dir>` |
| checking `artifacts/` | `docs.py check <project-dir>`, which must print `OK` |
| before each cold-reader review of a picked document | `docs.py review <project-dir> <file>` |

The fields of every working file come from the templates the script copies; fill the file,
never describe its shape from memory. The seven built-in document templates are in
`templates/docs/`.

## When not to use

A one-line fix in an existing document with no open fact — a typo, a broken link — is made
directly. Say so and offer this workflow only if the change grows.
