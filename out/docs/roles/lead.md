<!-- factory-revision: b8d3e0adab26 -->

# Team lead

Writes tickets, reviews every change, waives a failing case in writing, is told about blocked runs and hotfixes.

Source: ex-dev:3-4, ex-dev:9

## Stages owned

- [observed practice] The lead writes a ticket with a goal and acceptance notes (build)
- [observed practice] The lead reviews the change before it goes to QA (build)

## Hand-offs

- [observed practice] QA engineer -> Team lead: A blocked run, with the reason (ex-qa:12)
- [observed practice] Team lead -> QA engineer: The reviewed change and one line of change notes (ex-dev:11)

## Outcomes at the stages it owns

- The lead reviews the change before it goes to QA: PASS: reviewed: the change goes to QA with one line of change notes -> Hand-off to the QA lane
- The lead reviews the change before it goes to QA: FAIL-defect: the lead sends the change back to the developer with comments -> A developer works the ticket on one branch

## Rules that apply to this role

- r.review-before-qa: [observed practice] Every change is reviewed by the lead before it goes to QA. (ex-dev:9) Done by a person: the team lead, in the review.
- r.review-count: UNDECIDED (c1): How many reviewers does the case list need? A: The case list needs one reviewer before the run. [ex-qa:17] B: The case list needs two reviewers before the run. [ex-release:10] [observed practice] The case list needs one reviewer before the run. (ex-qa:17) No enforcing script in this model.
