<!-- factory-revision: b8d3e0adab26 -->

# Who owns what

Model-owned rules live in model/rules.toml. Referenced rules point at the file that owns them; the model never copies them.

| Id | Owned by | Where it lives | Applies to |
|---|---|---|---|
| r.review-before-qa | model-owned | model/rules.toml |  |
| r.one-verdict | model-owned | model/rules.toml |  |
| r.fail-returns | model-owned | model/rules.toml |  |
| r.review-count | model-owned | model/rules.toml |  |
| r.release-needs-pass | model-owned | model/rules.toml |  |
| r.retry-not-verdict | model-owned | model/rules.toml |  |
| r.retry-twice | model-owned | model/rules.toml |  |
| r.checksum-compare | model-owned | model/rules.toml |  |

## Sources

| Id | Root | Path |
|---|---|---|
| ex-dev | team | docs/dev-process.md |
| ex-qa | team | docs/qa-process.md |
| ex-release | team | docs/release-policy.md |
| ex-defaults | team | docs/factory-defaults.md |
| ex-proposals | team | docs/proposals.md |
| ex-gate | team | scripts/qa-gate.sh |
