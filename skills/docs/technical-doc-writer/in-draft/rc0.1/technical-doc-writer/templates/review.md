---
document: {{file name in artifacts/}}
doc_sha256: {{filled by docs.py review}}
sources_sha256: {{filled by docs.py review}}
open: {{number of findings below that are not fixed — 0 when every list is None.}}
accepted: no   # yes only on the user's explicit word that the remaining findings stay
---

# Review

## Would guess

{{Pass 1, the document alone. One item per line: where, what the reader cannot tell, what they
would need. `None.` when empty.}}

## Claims

{{Pass 2, against the sources. One item per line: the claim, where it is, the source and place
that proves it, or "no source" / "contradicts <source and place>". List every claim checked,
not only the failed ones.}}

## Internal references

{{Any mention of code lines, source paths, working files, ids or documents the reader cannot
open. `None.` when empty.}}
