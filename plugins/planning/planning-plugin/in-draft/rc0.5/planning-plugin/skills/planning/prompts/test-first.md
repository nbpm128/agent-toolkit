---
name: test-first
description: When a task is test-first — before writing the tests and the change for work whose result a test can check.
---

# Test first

The tests come before the change, so each one is seen to fail for the reason it names.

1. Write the tests the task's Proofs name, before anything else.
2. Run them, and record each under `- Before:` in the Progress Log, one line per criterion:
   `<#>: fails — <the last lines of its output>`, or `<#>: guard — <why it passes already>` for a
   test that keeps a behaviour the change must not break.
3. Make the least change that turns them green, and nothing the tests do not ask for.
4. Use a stand-in for a real part (a mock) only where the real part cannot run here, and say which.
5. A test that passes at once is a guard or a wrong test: say which, before going on.
6. Never edit a test to make it pass. A test that seems wrong is a question for the user.
