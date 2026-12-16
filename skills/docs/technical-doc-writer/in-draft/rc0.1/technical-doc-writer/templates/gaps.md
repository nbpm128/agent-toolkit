# Gap register

> A gap is a fact a section needs that no source holds. Never fill it by inference.
> Decision is one of: `open` (not yet shown to the user), `answered` (the answer is a source in
> sources/sources.md), `marker` (the user allowed a marker in the text), `out-of-scope` (the user
> removed the need). The check fails while any row is `open`. Open gaps go to the user as one
> round of fact questions (references/questions.md).
>
> For `marker`: the document holds one line `<gap_marker from state.md> <Marker text>`, in plain
> words the reader understands, with no id. Example, with gap_marker `TBD:`:
> `TBD: The maximum file size for import is not yet defined.`

| ID | Question | Needed in | Decision | Marker text |
|---|---|---|---|---|
| {{GAP-01}} | {{what is unknown}} | {{document and section}} | {{open}} | {{only for marker; otherwise —}} |
