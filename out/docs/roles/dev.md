<!-- factory-revision: b8d3e0adab26 -->

# Developer

Works one ticket on one branch, fixes what QA sends back, ships the checked build.

Source: ex-dev:8, ex-release:5

## Stages owned

- [observed practice] The developer ships the checked build to production (release)
- [observed practice] BYPASS, not enforced: hotfix straight to production (release)
- [observed practice] A developer works the ticket on one branch (build)

## Hand-offs

None recorded.

## Outcomes at the stages it owns

- BYPASS, not enforced: hotfix straight to production: BYPASS, skips the QA lane: goes to production without QA -> The build is in production

## Rules that apply to this role

- r.review-before-qa: [observed practice] Every change is reviewed by the lead before it goes to QA. (ex-dev:9) Done by a person: the team lead, in the review.
- r.fail-returns: [observed practice] A FAIL goes back to the developer with the failing case. (ex-qa:11) No enforcing script or workflow found.
- r.release-needs-pass: [observed practice] Except for a hotfix, a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in writing. (ex-release:3) No enforcing script in this model.
- r.checksum-compare: [proposed improvement] Record the checksum of the tested file and compare it at upload. (ex-proposals:5) No enforcing script or workflow found.
