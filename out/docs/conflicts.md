<!-- factory-revision: b8d3e0adab26 -->

# Conflicts between sources

Each is recorded, not decided. A decision belongs to the owner or the owning role. Status words: undecided (both sides re-read, still disagree); changed (the re-read found the claim moved or was worded wrongly); wrong (a side could not be found); owner-decided (whoever owns the process decided; quote the decision); settled (a source line itself says which side wins, cited; closed, not open).

## c1: Reviewers needed for the case list

Status: undecided (re-read 2001-01-15). Question: How many reviewers does the case list need?

What the re-read found: Both sides re-read: the QA process says one reviewer, the release policy says two.

- Source A (ex-qa:17): The case list needs one reviewer before the run.
- Source B (ex-release:10): The case list needs two reviewers before the run.
- Affects: r.review-count

## c2: Who may waive a failing case

Status: settled (re-read 2001-01-15). Question: Who may waive a failing case?

What the re-read found: The release policy says in its own words that its line wins over other documents, so the lead alone waives.

- Source A (ex-dev:20): The developer may waive a failing case when the lead is away.
- Source B (ex-qa:18, ex-release:24): Only the lead waives a failing case, in writing.
- Affects: o.run-waive
- Settled by ex-release:24
