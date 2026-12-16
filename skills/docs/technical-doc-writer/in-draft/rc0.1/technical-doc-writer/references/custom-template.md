# A template of the user's own

> Read when the user wants documents to look a way no built-in template gives, or names a
> customer template, sample document or style guide in intake.

A customer template changes the structure: which sections, their order, their names. It never
changes the form or the bans in `references/style.md`, and the delivered document still names
only what its reader can open.

## Getting the shape

Ask in one round, in the shape of `references/questions.md`. Skip any question a sample
answers.

1. Is there a sample document or a template file? A sample is the best source: derive the
   sections from its headings and ask only about what it leaves unclear.
2. Which sections, in which order? Which are required in every document of this type?
3. Who is the reader, and which Diátaxis kind is the document (`references/approaches.md`)?
4. What must every section hold to be complete — the quality criteria?

Put the sample into `sources/files/` and register it in `sources/sources.md`; do not copy its
wording style when it breaks the form.

## Writing it

1. Copy the closest built-in template from the skill's `templates/docs/` to
   `<project>/templates/<name>.md`.
2. Set `template:` to `<name>`, and `kind`, `purpose`, `reader`.
3. Under `sections:`, one line per section: `<id>: required` or `<id>: optional`. An id is the
   kebab-case form of the template's own heading, e.g. `Before you start` → `before-you-start`.
4. Write the quality criteria into the `<!-- template: … -->` comment block.
5. Write one `##` heading per section with a `{{…}}` placeholder saying what goes there.
6. In `work/plan.md`, set the document's Template cell to `templates/<name>.md`.
7. Log the decision in `work/state.md` with its source (the user's answer or the sample).

`docs.py check` treats the project template exactly like a built-in one.
