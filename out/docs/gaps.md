<!-- factory-revision: b8d3e0adab26 -->

# Gaps

Things the sources leave open. Each cites the lines it rests on, or says what was read and searched.

## G1

No source says what QA does with a hotfix after it shipped. The hotfix path skips QA and only the lead is told.

- Cites: ex-dev:15-16
- Touches: rel.hotfix

## G2

Nothing verifies that the file shipped to production byte-matches the file QA tested. The policy says the shipped file must be the tested file, but the release check compares build ids only, and the shipped file is chosen by hand. A team could close this by recording the checksum at QA and comparing it at upload.

- Cites: ex-release:14-15
- Proof, ex-release:15: "nothing compares its bytes with the tested file"
- Touches: rel.ship

## G3

No source says where release notes are published. The policy says the developer who ships a build writes them, and that the place is not written down yet.

- Cites: ex-release:19-20
- Proof, ex-release:20: "Where the notes are published is not written down yet"
- Touches: rel.ship
