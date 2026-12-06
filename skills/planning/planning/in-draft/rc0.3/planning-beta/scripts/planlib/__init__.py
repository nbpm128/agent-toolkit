"""planning-beta's plan tool: create, move and check a plan folder and every plan nested in it.

Modules, from the bottom up:

    spec         every name, format and option list the code reads, each named once
    markdown     frontmatter, sections, tables and generated blocks of a markdown file
    model        Plan, Task, Row, FileEntry: what is on disk, and lookups over it
    state        where work continues (also `next:`), what can run now, the index, the handoff
    drafts       files created from the hidden templates, each stamped
    transitions  every status change: approve for documents, start/block/done/drop for tasks
    checks       the read-only check across the whole tree
    prompts      the prompt library in the skill's prompts/ folder
    cli          the command line

Standard library only.
"""
