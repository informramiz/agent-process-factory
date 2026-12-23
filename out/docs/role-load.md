<!-- factory-revision: b8d3e0adab26 -->

# Minimum load per role

For each role: the skills, rule files, scripts and documents that its stages and its rules cite. A role reads these and nothing else to do its part. Derived from the model on every build; agent/role-load.json holds the same list. A source with no rule or stage naming the role is not on its list.

## Team lead (lead)

2 stages and 2 rules name this role; 2 sources are cited.

| Documents | Source | Stages | Rules |
|---|---|---|---|
| docs/dev-process.md | ex-dev | 2 | 1 |
| docs/qa-process.md | ex-qa | 0 | 1 |

## Developer (dev)

3 stages and 4 rules name this role; 4 sources are cited.

| Documents | Source | Stages | Rules |
|---|---|---|---|
| docs/dev-process.md | ex-dev | 2 | 1 |
| docs/proposals.md | ex-proposals | 0 | 1 |
| docs/qa-process.md | ex-qa | 0 | 1 |
| docs/release-policy.md | ex-release | 1 | 1 |

## QA engineer (qa-engineer)

2 stages and 5 rules name this role; 3 sources are cited.

| Scripts | Source | Stages | Rules |
|---|---|---|---|
| scripts/qa-gate.sh | ex-gate | 1 | 1 |

| Documents | Source | Stages | Rules |
|---|---|---|---|
| docs/factory-defaults.md | ex-defaults | 0 | 1 |
| docs/qa-process.md | ex-qa | 2 | 4 |

## Gate script (gate-script)

2 stages and 3 rules name this role; 5 sources are cited.

| Scripts | Source | Stages | Rules |
|---|---|---|---|
| scripts/qa-gate.sh | ex-gate | 0 | 1 |

| Documents | Source | Stages | Rules |
|---|---|---|---|
| docs/factory-defaults.md | ex-defaults | 1 | 0 |
| docs/proposals.md | ex-proposals | 1 | 1 |
| docs/qa-process.md | ex-qa | 0 | 1 |
| docs/release-policy.md | ex-release | 1 | 1 |
