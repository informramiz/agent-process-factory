<!-- factory-revision: b8d3e0adab26 -->

# Gate script

The team's checker scripts: they decide by code and answer with an exit code.

Source: ex-qa:9-10

## Stages owned

- [configurable default] Release check: the build is checked against the QA record (release)
- [proposed improvement] Compare the checksum of the shipped file with the tested file (release)

## Hand-offs

None recorded.

## Outcomes at the stages it owns

- Release check: the build is checked against the QA record: PASS: a PASS is recorded for this exact build: the developer ships it -> The developer ships the checked build to production
- Release check: the build is checked against the QA record: WAIVE: no PASS record but a written waiver of the lead for the failing case: the developer ships it, for this one release -> The developer ships the checked build to production by Team lead
- Release check: the build is checked against the QA record: FAIL-nodefect: no PASS record and no written waiver: refused, nothing is shipped -> Refused: nothing was shipped

## Rules that apply to this role

- r.one-verdict: [observed practice] Every build that is run gets one recorded verdict, PASS or FAIL; BLOCKED is a separate outcome that a person decides, and a run that failed for no code reason is RETRY, which is not a verdict. (ex-qa:5) Enforced by script ex-gate:13-29. The script records the build and the verdict, accepts PASS and FAIL, refuses any other word and refuses a second verdict for the same build in its records folder; BLOCKED is decided by a person and never recorded by the script.
- r.release-needs-pass: [observed practice] Except for a hotfix, a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in writing. (ex-release:3) No enforcing script in this model.
- r.checksum-compare: [proposed improvement] Record the checksum of the tested file and compare it at upload. (ex-proposals:5) No enforcing script or workflow found.
