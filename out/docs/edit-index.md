<!-- factory-revision: b8d3e0adab26 -->

# Where do I edit this

Edit the model files only. Never edit anything under out/ or releases/.

| I want to change | Edit |
|---|---|
| A role or what it does | model/roles.toml |
| Which lanes exist, and whether modelled | model/lanes.toml |
| Stages, gates, outcomes, hand-offs | the lane's file in model/ |
| A rule, and who owns it | model/rules.toml |
| A disagreement between sources | model/conflicts.toml |
| Which files are watched, how fresh | model/sources.toml |
| The minimum load list of a role (derived, edit its cites) | model/rules.toml |
| Outcome o.run-pass | the lane's file in model/ (gate g.run) |
| Outcome o.run-fail | the lane's file in model/ (gate g.run) |
| Outcome o.run-usage | the lane's file in model/ (gate g.run) |
| Outcome o.run-blocked | the lane's file in model/ (gate g.run) |
| Outcome o.run-retry | the lane's file in model/ (gate g.run) |
| Outcome o.run-waive | the lane's file in model/ (gate g.run) |
| Outcome o.verify-pass | the lane's file in model/ (gate g.verify) |
| Outcome o.verify-waiver | the lane's file in model/ (gate g.verify) |
| Outcome o.verify-refuse | the lane's file in model/ (gate g.verify) |
| Outcome o.hotfix-go | the lane's file in model/ (gate g.hotfix) |
| Outcome o.review-ok | the lane's file in model/ (gate g.review) |
| Outcome o.review-changes | the lane's file in model/ (gate g.review) |
