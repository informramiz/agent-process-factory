<!-- factory-revision: b8d3e0adab26 -->

# Example team factory guide

How the example team builds, tests and releases its product, as the model records it today. Where sources disagree the page says so and does not choose. Anything not confirmed at source is listed on the not-confirmed page.

## Overview

Picture: overview (see the matching file under svg/).

## Lanes

| Lane | Layer | State |
|---|---|---|
| Build | 1 | modelled |
| QA | 2 | modelled |
| Release | 3 | modelled |

## Build lane

Main line only, then the detail.

Picture: main-build (see the matching file under svg/).

## Detail: Build

Picture: lane-build (see the matching file under svg/).

| Stage | Owner | Gate | Source |
|---|---|---|---|
| [observed practice] The lead writes a ticket with a goal and acceptance notes | Team lead | - | ex-dev:3-4 |
| [observed practice] A developer works the ticket on one branch | Developer | - | ex-dev:8 |
| [observed practice] The lead reviews the change before it goes to QA | Team lead | [observed practice] Lead review | ex-dev:9-11 |

## Failure loops: Build

Picture: failure-loops-build (see the matching file under svg/).

## Rules that apply: Build

- r.review-before-qa: [observed practice] Every change is reviewed by the lead before it goes to QA. (ex-dev:9) Done by a person: the team lead, in the review.
- r.fail-returns: [observed practice] A FAIL goes back to the developer with the failing case. (ex-qa:11) No enforcing script or workflow found.

[observed practice] Lead review (rule-only). Source: ex-dev:9-11

- PASS: reviewed: the change goes to QA with one line of change notes -> Hand-off to the QA lane
- FAIL-defect: the lead sends the change back to the developer with comments -> A developer works the ticket on one branch

## QA lane

Main line only, then the detail.

Picture: main-qa (see the matching file under svg/).

## Detail: QA

Picture: lane-qa (see the matching file under svg/).

| Stage | Owner | Gate | Source |
|---|---|---|---|
| [observed practice] QA reads the change notes and writes the case list | QA engineer | - | ex-qa:3-4 |
| [observed practice] QA runs the gate script and records one verdict | QA engineer | [observed practice] qa-gate.sh: records one verdict per build | ex-qa:5, ex-qa:9-10 |

## Failure loops: QA

Picture: failure-loops-qa (see the matching file under svg/).

## Rules that apply: QA

- r.one-verdict: [observed practice] Every build that is run gets one recorded verdict, PASS or FAIL; BLOCKED is a separate outcome that a person decides, and a run that failed for no code reason is RETRY, which is not a verdict. (ex-qa:5) Enforced by script ex-gate:13-29. The script records the build and the verdict, accepts PASS and FAIL, refuses any other word and refuses a second verdict for the same build in its records folder; BLOCKED is decided by a person and never recorded by the script.
- r.fail-returns: [observed practice] A FAIL goes back to the developer with the failing case. (ex-qa:11) No enforcing script or workflow found.
- r.review-count: UNDECIDED (c1): How many reviewers does the case list need? A: The case list needs one reviewer before the run. [ex-qa:17] B: The case list needs two reviewers before the run. [ex-release:10] [observed practice] The case list needs one reviewer before the run. (ex-qa:17) No enforcing script in this model.
- r.retry-not-verdict: [observed practice] A run that failed for no code reason is a RETRY, not a verdict: nothing is recorded for it, and it is run again at most twice; the re-run that finishes gets the one verdict. (ex-qa:13) No enforcing script or workflow found.
- r.retry-twice: [configurable default] A run that failed for no code reason is retried at most 2 times. A team may change the number in its own model. (ex-defaults:3, ex-defaults:6) No enforcing script in this model.

[observed practice] qa-gate.sh: records one verdict per build (scripted). Script: ex-gate. Exit codes: [0, 1, 2]. Source: ex-qa:9-10

- PASS: PASS recorded for this build: hand-off to the release lane -> Hand-off to the release lane
- FAIL-defect: FAIL recorded: the build goes back to the developer with the failing case -> A developer works the ticket on one branch
- ERROR: usage error, a second verdict for the same build, or a record that could not be written: nothing is recorded, the lead decides -> Raised to the lead as a decision
- BLOCKED (device): the test device is down: BLOCKED, the lead is told -> Raised to the lead as a decision
- RETRY: the run failed for no code reason: RETRY, not a verdict; run again, the re-run that finishes gets the one verdict -> QA runs the gate script and records one verdict; max 2, then Raised to the lead as a decision
- WAIVE: the lead waives a failing case for one release, in writing: the release check accepts the written waiver -> Hand-off to the release lane by Team lead [conflict c2]

## Release lane

Main line only, then the detail.

Picture: main-release (see the matching file under svg/).

## Detail: Release

Picture: lane-release (see the matching file under svg/).

| Stage | Owner | Gate | Source |
|---|---|---|---|
| [configurable default] Release check: the build is checked against the QA record | Gate script | [configurable default] Release check against the QA record | ex-defaults:7 |
| [observed practice] The developer ships the checked build to production | Developer | - | ex-release:5, ex-release:14-15 |
| [proposed improvement] Compare the checksum of the shipped file with the tested file | Gate script | - | ex-proposals:5 (inventory only, unverified) |
| [observed practice] BYPASS, not enforced: hotfix straight to production | Developer | [observed practice] Hotfix path: no gate | ex-dev:15-16 |

## Failure loops: Release

Picture: failure-loops-release (see the matching file under svg/).

## Rules that apply: Release

- r.release-needs-pass: [observed practice] Except for a hotfix, a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in writing. (ex-release:3) No enforcing script in this model.
- r.checksum-compare: [proposed improvement] Record the checksum of the tested file and compare it at upload. (ex-proposals:5) No enforcing script or workflow found.

[configurable default] Release check against the QA record (rule-only). Source: ex-defaults:7

- PASS: a PASS is recorded for this exact build: the developer ships it -> The developer ships the checked build to production
- WAIVE: no PASS record but a written waiver of the lead for the failing case: the developer ships it, for this one release -> The developer ships the checked build to production by Team lead
- FAIL-nodefect: no PASS record and no written waiver: refused, nothing is shipped -> Refused: nothing was shipped

[observed practice] Hotfix path: no gate (bypass). Source: ex-dev:15-16

- BYPASS, skips the QA lane: goes to production without QA -> The build is in production

## Bypass, not enforced

Paths that skip a gate today. Listed, not endorsed.

| Path | Skips | What the source says | Source |
|---|---|---|---|
| hotfix | the QA lane | A production outage may be fixed straight from the main branch; QA is skipped and the lead is told within one hour. | ex-dev:15-16 |

## Roles and hand-offs

Picture: roles (see the matching file under svg/).

## Open conflicts

2 conflicts between sources are recorded, 1 of them still open (not settled by a source, no recorded decision). See conflicts page.

3 gaps are recorded. See gaps page.

Every section of every traced playbook file, with its disposition, is on the playbook page (docs/playbook.md).

## Rules

| Id | Rule | Owned by | Source |
|---|---|---|---|
| r.review-before-qa | [observed practice] Every change is reviewed by the lead before it goes to QA. Done by a person: the team lead, in the review. | model-owned | ex-dev:9 |
| r.one-verdict | [observed practice] Every build that is run gets one recorded verdict, PASS or FAIL; BLOCKED is a separate outcome that a person decides, and a run that failed for no code reason is RETRY, which is not a verdict. Enforced by script ex-gate:13-29. The script records the build and the verdict, accepts PASS and FAIL, refuses any other word and refuses a second verdict for the same build in its records folder; BLOCKED is decided by a person and never recorded by the script. | model-owned | ex-qa:5 |
| r.fail-returns | [observed practice] A FAIL goes back to the developer with the failing case. No enforcing script or workflow found. | model-owned | ex-qa:11 |
| r.review-count | UNDECIDED (c1): How many reviewers does the case list need? A: The case list needs one reviewer before the run. [ex-qa:17] B: The case list needs two reviewers before the run. [ex-release:10] [observed practice] The case list needs one reviewer before the run. No enforcing script in this model. | model-owned | ex-qa:17 |
| r.release-needs-pass | [observed practice] Except for a hotfix, a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in writing. No enforcing script in this model. | model-owned | ex-release:3 |
| r.retry-not-verdict | [observed practice] A run that failed for no code reason is a RETRY, not a verdict: nothing is recorded for it, and it is run again at most twice; the re-run that finishes gets the one verdict. No enforcing script or workflow found. | model-owned | ex-qa:13 |
| r.retry-twice | [configurable default] A run that failed for no code reason is retried at most 2 times. A team may change the number in its own model. No enforcing script in this model. | model-owned | ex-defaults:3, ex-defaults:6 |
| r.checksum-compare | [proposed improvement] Record the checksum of the tested file and compare it at upload. No enforcing script or workflow found. | model-owned | ex-proposals:5 |
