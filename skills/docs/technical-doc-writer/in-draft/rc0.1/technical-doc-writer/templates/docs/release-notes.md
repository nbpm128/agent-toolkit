---
template: release-notes
kind: reference       # Diátaxis
purpose: Tells the reader what changed in a release and what they must do about it.
reader: A user or an administrator deciding whether and how to upgrade.
format: Change groups follow Keep a Changelog — Added, Changed, Deprecated, Removed, Fixed, Security — with headings in the documents' language.
sections:
  release: required
  summary: required
  changes: required
  upgrade-notes: optional
  known-issues: optional
---

<!-- template: quality criteria — not part of the document
- Version and release date are exact; newest release first when the document holds several.
- Each change is one line, written as what the reader can now see or do, not as what the developers did.
- Empty change groups are left out.
- Every breaking change and every required action is in Upgrade notes, not only in the change list.
- Every change has a source: a commit range, a ticket, a merged change, or the human's answer.
-->

# {{Document title in the documents' language}}

## Release

{{Version and date.}}

## Summary

{{Two or three sentences: the main changes for this reader.}}

## Changes

{{Sub-sections per change group that has entries: Added, Changed, Deprecated, Removed, Fixed,
Security. One line per change.}}

## Upgrade notes

{{Optional. Breaking changes and the actions the reader must take, as numbered steps.}}

## Known issues

{{Optional. Problems known at release, with a workaround where one exists.}}
