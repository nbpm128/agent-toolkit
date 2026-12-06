---
status: not-started   # not-started | done | dropped — a meta task is never run; its parts are run, and done closes it
satisfies: [{{satisfies}}]
depends_on: [{{parts}}]   # its parts; a task naming this one waits for every part
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # set when this file was created
---

# Task {{N}}: {{Title}}

> Done when its parts are done: {{parts}}.

## Progress Log

{{progress}}
