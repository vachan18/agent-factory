---
paths:
  - "tests/**/*"
  - "**/test_*.py"
  - "**/*_test.py"
  - "**/*.test.*"
  - "**/*.spec.*"
---

# Tests

- Do not weaken, skip or delete a test to make it pass. If a test looks wrong, say why and ask before changing what it checks.
- A new test must fail without the change it covers. Check that it does when you can.
- Keep tests independent: no shared state, real network calls or wall-clock timing unless the test is about that.
- Run the tests you changed and report the command and the result. Do not claim they pass unless you ran them.
