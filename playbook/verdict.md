# Verdict and drafts

## Verdict

| Verdict | Meaning |
|---|---|
| PASS | every proof is current and passed, cases and review passed (or the user accepted what they found), and no problem the change causes is open |
| FAIL | something is wrong; name it |
| BLOCKED | a main test or a required review couldn't run; say why, and the user decides what's next |

- [rule] Only the tester marks a ticket passed.
- [rule] A blocked test never hides inside a pass.
- [rule] Before the verdict, ask of each required step: did it happen, and where is the proof?
- [rule] Before you say something is still running or already posted, check it now.

## Problems found

- [rule] A problem the change causes is fixed (back to build, then review again) or accepted by the user, before the verdict. This holds whoever finds it (builder, reviewer, tester, PM or user) and at whatever step, including after review. Until then the verdict isn't PASS and the ticket isn't `passed`.
- [rule] Only the user can accept it. The PM asks in plain words: what now goes wrong, for whom, and what fixing means. Silence, or a yes to something else, isn't acceptance.
- [rule] "Known issues" holds only older problems: seen on the commit before the change, or otherwise proved, for every kind of change. If you can't show a problem was there before, treat it as caused by the change.
- [rule] A problem the user accepted goes on its own "Accepted by you:" line in the test report, the draft pull request and the draft Jira update. It never goes under Known issues.
- [rule] A style remark with no effect isn't a problem.

## A screen state that isn't a pass

| The problem | Verdict |
|---|---|
| the ticket asks for that state, or the change caused the problem | FAIL, unless the user accepts it |
| it was there before the change and is outside the ticket | may be PASS, only if it's listed as a known issue in the test report, the draft pull request and the draft Jira update |

- [rule] "There before" and accepting: see "Problems found" above.
- [rule] A state you couldn't reach is blocked, not a known issue.

## Proof files

One file per proof: `proofs/<name>.md`, in the folder that holds the task page. `<name>` is the second column of the risk table.

```
commit: <commit hash the proof ran on>
result: pass
file: <path from the repo root>
file: <another path>

<command and the lines of output that show the result>
```

- The header is the lines before the first blank line. Only `commit:`, `result:` and `file:` lines are allowed there.
- One `commit:` (7 or more hex characters), one `result:`, and at least one `file:`.
- `result:` is `pass`, `fail` or `blocked`. Only `pass` is accepted.
- List one regular file per line: no folders, links or wildcards. A deleted file can be listed.

## Check the proofs

```
factory/gates/check-proof.sh <task page>
```

Run it from the project root, by that path or its full path, with nothing added before it. Exit 0 means every check passed, 1 means a proof was refused, and 2 means it couldn't check.

- [script] Each risk row has a proof file.
- [script] Each proof names a commit that exists and at least one file.
- [script] The recorded result is `pass`.
- [script] No listed file differs from that commit: committed, staged, unstaged, deleted or untracked.
- [script] A git error fails the check.
- [rule] The PM checks that each file list is complete: the code and the test the proof depends on. The script can't know a file is missing.
- [rule] The script doesn't run the test or read its output. A person or agent does.

## Draft pull request

```markdown
<title with the ticket key>

What changed and why.
How it was proved: <risk -> proof -> result>
Verdict: <PASS, FAIL or BLOCKED>
Not tested: <list>
Accepted by you: <problems the change causes that the user accepted, or none>
Known issues: <older problems only, or none>
Review: <who reviewed; "weaker: same model family" if so>
```

## Draft Jira update

[rule] Write plain words for the person who asked: what now works, how to try it, what's left, any known issue, any question for them and, on its own "Accepted by you:" line, each accepted problem. Leave out code paths and internal detail.

## Posting

- [rule] Show both drafts. Ask before you post, comment, push or merge.
- [rule] A yes covers only the action asked about.
- [rule] If a post or push times out, check whether it happened before trying again.
