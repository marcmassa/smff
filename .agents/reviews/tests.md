---
name: tests
use_when: Always worth a pass; essential when the feature's value is in edge cases or failure handling.
---
- For each requirement pick the behaviour most likely to regress, break it in the code, and run the tests that cover it, one test process at a time (never parallel copies of the suite or the workspace). A surviving mutation is a finding: name the mutation and the tests that should have failed.
- Tests that cannot fail: assertions on what the test itself set up, mocks returning the expected value, broad `any` matches, caught exceptions that pass.
- Failure paths: timeouts, unavailable dependencies, partial writes, retries, duplicates, out-of-order events, concurrency. Are they exercised or only the happy path?
- Determinism: time, randomness, ordering and shared state under the test's control; run the suite twice and in a different order.
- The requirement-to-test map names tests that exist and that test what it says.
- Tests that add nothing: for each test or case the change adds, name the real defect that it alone would catch. If there is none, or only a refactor that keeps the behaviour would break it, it is a finding. First look at whether the behaviour in its name is covered at all: if not, the finding is the missing coverage.
- To correct a weak test, prefer in this order: its assertion, its scope, the level where it runs, and only then deleting it, with the reason. A small or repeated-looking test stays when it holds a limit, another branch, a real input or output, or a contract that others read.
