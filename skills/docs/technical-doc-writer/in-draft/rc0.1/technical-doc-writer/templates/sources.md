# Sources

> Every claim in the documents is proved by a row here. Code is not copied: its row holds the
> local repository path and the commit the documents were written against, and `docs.py status`
> compares that commit with the repository's HEAD. Other files are copied to sources/files/.
> An answer of the user is a source too: kind `human`, location = the date and the question.
> The documents state what it proves as a fact, never as the user's decision.
> A website is a source only through a link the user gave: kind `web`, location = the link.
> Registering a link does not allow the documents to link to it; only work/trusted-sources.md
> does.
> Kind is one of: code, requirements, document, api-description, human, web, other.

| ID | Kind | Location | Commit | Covers |
|---|---|---|---|---|
| {{SRC-01}} | {{kind}} | {{absolute repository path, or files/<name>, or date + question, or the link}} | {{commit sha for code; — otherwise}} | {{what this source proves}} |
