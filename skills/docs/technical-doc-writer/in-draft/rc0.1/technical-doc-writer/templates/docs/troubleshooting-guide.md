---
template: troubleshooting-guide
kind: how-to          # Diátaxis; organised by symptom (Minimalism: error recognition and recovery)
purpose: Lets the reader go from what they see to the action that fixes it.
reader: A user or an administrator who meets a problem and searches for its symptom.
sections:
  purpose: required
  find-your-problem: required
  problems: required
  collect-diagnostics: optional
  get-help: optional
---

<!-- template: quality criteria — not part of the document
- Every problem is named by its symptom as the reader sees it: the message copied exactly, or the behaviour in plain words.
- Each problem has: symptom, cause, action (numbered steps), check that it is fixed.
- One cause per entry; a symptom with two causes gets two entries or a test that tells them apart.
- Causes and actions only where a source proves them (code paths that raise the error, the human's answer, a ticket).
- A quoted stack trace or log line is copied exactly in a code block; it is the reader's own output, not an internal reference.
-->

# {{Document title in the documents' language}}

## Purpose

{{Which product area and which kinds of problems this guide covers.}}

## Find your problem

{{A table of symptoms, each linking to its entry below.}}

## Problems

{{One sub-section per problem, named by the symptom. In each: Symptom, Cause, Action (numbered
steps), Check.}}

## Collect diagnostics

{{Optional. What to gather (logs, versions, settings) and the commands that gather it.}}

## Get help

{{Optional. Where to send a problem this guide does not solve, and what to include.}}
