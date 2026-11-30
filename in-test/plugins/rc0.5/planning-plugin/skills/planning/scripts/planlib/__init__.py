"""planning's plan tool: create, move and check a plan folder; a plan nested in a task is checked on its own.

Modules, from the bottom up:

    names        every name, format and option list the code reads, each named once
    markdown     frontmatter, sections and tables of a markdown file
    agents       the review agents and executors found in the plugin's agents/ folder
    model        Plan, Task, Row, FileEntry: what is on disk, and lookups over it
    state        where work continues (also `next:`), what can run now, the task counts, the handoff
    drafts       files created from the hidden templates, each stamped
    transitions  every status change: approve for documents, start/block/done/drop for tasks
    checks       the read-only check across the whole tree
    prompts      the prompt library in the skill's prompts/ folder
    cli          the command line

Standard library only.
"""
