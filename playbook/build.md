# Build

Goal: the change on the task page, and nothing else.

Input: the task page, the project's rules, and `roles/builder.md`.

## Before editing

- [rule] Read the code you'll change and one existing test for it.
- [rule] Follow the project's rules and patterns. Where it's silent, check current official docs for the version in use.
- [rule] Check facts before stating them: run it, read it or open the official page. If you can't, say "unverified".
- [rule] If the page lacks a decision that changes behavior or data, stop and ask the PM.

## While building

- [rule] Stay inside "In". Note other problems you find; don't fix them. A problem your change causes isn't one of these: fix it or tell the PM (`playbook/verdict.md`, "Problems found").
- [rule] Run quick checks while editing. Run the full set once the change is stable.
- [rule] If a test run is long, split it. Rerun only what failed, then the affected set once.
- [rule] Commit in small steps on a work branch. Don't push or merge.
- [rule] Run a step that writes to a shared system once. If its output is cut off, look at the target before trying again.

## Stop and ask when

[rule] Stop and ask the PM when:

- two real attempts failed,
- the code, the ticket and a test disagree,
- the work needs a new dependency, a data change or files outside the task.

Send: why you stopped, what you saw, the options and the one you'd pick.

## Proofs

[rule] Commit the code first, then run each proof on that commit and write its file in the format in `playbook/verdict.md`. A proof you couldn't run is recorded as `blocked`, with the reason.

[rule] To record a proof again, run its command again on the new commit and paste the fresh output. Never edit the hash or counts of old output.

## Handoff back

```markdown
Commit: <hash>
Changed files: <list>
| Task item | Done? | Proof or reason |
Commands run: <command and result>
Decided by me: <local choices>
Not done or unverified: <list>
```

## Common failures

- Code edited after its proof ran, so the proof is out of date.
- A test that passes with or without the change.
- "Should work" written where a command was never run.
