---
template: installation-guide
kind: how-to          # Diátaxis
purpose: Takes the reader from nothing to a working, verified installation.
reader: An administrator or developer who installs and configures the product.
sections:
  purpose: required
  system-requirements: required
  before-you-start: required
  install: required
  configure: required
  verify: required
  upgrade: optional
  uninstall: optional
  related-documents: optional
---

<!-- template: quality criteria — not part of the document
- Every requirement has a number or a version: OS, runtime, memory, disk, ports, accounts.
- Every command is complete, with its flags, in a code block, for each supported platform.
- Each configuration key: name exactly as in the product, what it controls, allowed values, default — only defaults a source proves.
- Verify gives one observable check (a command and its expected output, or what the screen shows).
- No step relies on a tool or an access the reader was not told to prepare in "Before you start".
-->

# {{Document title in the documents' language}}

## Purpose

{{What gets installed, on what, and what the reader has at the end.}}

## System requirements

{{A table: requirement, minimum, recommended where a source gives it.}}

## Before you start

{{Accounts, access rights, downloads, network openings the reader prepares first.}}

## Install

{{Numbered steps, one action each, commands in code blocks; one sub-section per supported
platform when steps differ.}}

## Configure

{{A table of configuration keys the installation needs: key, meaning, values, default. Then the
steps to set them.}}

## Verify

{{The command or check that proves the installation works, and the expected result.}}

## Upgrade

{{Optional. Steps from the previous version, with what to back up first.}}

## Uninstall

{{Optional. Steps and what remains on the system afterwards.}}

## Related documents

{{Optional. Links to other delivered documents only.}}
