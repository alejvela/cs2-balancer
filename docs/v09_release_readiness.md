# v0.9.0 publication gate

Record evidence against the exact candidate commit in the release PR. A later
commit requires fresh CI. The PR contains the SHA and Actions run so recording
the result does not itself change the candidate.

| State at preparation | Gate | How to verify |
|---|---|---|
| Verified | Baseline | git log through 03c683339c4f8c3b0718ab8b8ce4823f4cc5a1b4 includes SCRUM-53 through SCRUM-63. |
| Pending | Integration and tickets | Verify the reviewed changes are integrated and SCRUM-53 through SCRUM-64 are complete in the epic. |
| Pending | Fingerprints and API | Run pytest -q against the frozen SHA-256 evidence, engine, legacy console and Python API tests. |
| Pending | Quality | Run ruff check ., pytest -q, pytest --cov --cov-report=term-missing and git diff --check. |
| Pending | Matrix | Verify four successful jobs for Ubuntu and Windows on 3.11 and 3.12 at the recorded HEAD. |
| Pending | Distribution | Run python -m build and python -m twine check dist/* in a clean checkout. Confirm the installed distribution tests pass from outside the checkout for the wheel rebuilt from sdist. |
| Pending | Operator materials | Review the operator and migration guides, verify examples, package version, installation filename and first release-notes heading against 0.9.0. |
| Requires authorization | Candidate approval | Record independent reviewer approval of the exact git rev-parse HEAD in the PR. |
| Requires authorization | Publication | Obtain explicit authorization for tagging and publication after integration. |

Mark a gate **Blocked** if a required check fails or its evidence is unavailable.
Record the failed command, SHA and run link. Mark it **Verified** only after
reviewing a successful result for that SHA. **Pending** means evidence is still
awaited; **Requires authorization** identifies a human decision.
