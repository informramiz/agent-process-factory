<!-- factory-revision: b8d3e0adab26 -->

# QA engineer

Writes the case list, runs the gate script and gives the one verdict of a build.

Source: ex-qa:3-5

## Stages owned

- [observed practice] QA reads the change notes and writes the case list (qa)
- [observed practice] QA runs the gate script and records one verdict (qa)

## Hand-offs

- [observed practice] QA engineer -> Team lead: A blocked run, with the reason (ex-qa:12)
- [observed practice] Team lead -> QA engineer: The reviewed change and one line of change notes (ex-dev:11)

## Outcomes at the stages it owns

- QA runs the gate script and records one verdict: PASS: PASS recorded for this build: hand-off to the release lane -> Hand-off to the release lane
- QA runs the gate script and records one verdict: FAIL-defect: FAIL recorded: the build goes back to the developer with the failing case -> A developer works the ticket on one branch
- QA runs the gate script and records one verdict: ERROR: usage error, a second verdict for the same build, or a record that could not be written: nothing is recorded, the lead decides -> Raised to the lead as a decision
- QA runs the gate script and records one verdict: BLOCKED (device): the test device is down: BLOCKED, the lead is told -> Raised to the lead as a decision
- QA runs the gate script and records one verdict: RETRY: the run failed for no code reason: RETRY, not a verdict; run again, the re-run that finishes gets the one verdict -> QA runs the gate script and records one verdict; max 2, then Raised to the lead as a decision
- QA runs the gate script and records one verdict: WAIVE: the lead waives a failing case for one release, in writing: the release check accepts the written waiver -> Hand-off to the release lane by Team lead [conflict c2]

## Rules that apply to this role

- r.one-verdict: [observed practice] Every build that is run gets one recorded verdict, PASS or FAIL; BLOCKED is a separate outcome that a person decides, and a run that failed for no code reason is RETRY, which is not a verdict. (ex-qa:5) Enforced by script ex-gate:13-29. The script records the build and the verdict, accepts PASS and FAIL, refuses any other word and refuses a second verdict for the same build in its records folder; BLOCKED is decided by a person and never recorded by the script.
- r.fail-returns: [observed practice] A FAIL goes back to the developer with the failing case. (ex-qa:11) No enforcing script or workflow found.
- r.review-count: UNDECIDED (c1): How many reviewers does the case list need? A: The case list needs one reviewer before the run. [ex-qa:17] B: The case list needs two reviewers before the run. [ex-release:10] [observed practice] The case list needs one reviewer before the run. (ex-qa:17) No enforcing script in this model.
- r.retry-not-verdict: [observed practice] A run that failed for no code reason is a RETRY, not a verdict: nothing is recorded for it, and it is run again at most twice; the re-run that finishes gets the one verdict. (ex-qa:13) No enforcing script or workflow found.
- r.retry-twice: [configurable default] A run that failed for no code reason is retried at most 2 times. A team may change the number in its own model. (ex-defaults:3, ex-defaults:6) No enforcing script in this model.
