# Write the task page

Goal: one page a builder can work from without your conversation. Aim for two screens at most.

Input: the ticket notes and the project's own rules. See `examples/save-for-later/task.md` for a filled one.

## Template

```markdown
# <key>: <title>

Status: queued
Source: <Jira key, issue link or "from the user">

## Goal
<what a person can do afterward, in one or two sentences>

## In
- <behavior to build>

## Out
- <what must not change>

## Open questions
- <question> -> <answer and who gave it>

## Decisions
- PM decided: <choices the builder must follow>
- Builder may decide: <local choices that change no behavior, risk or scope>

## Risks and proofs

| Risk | Proof | What it checks |
|---|---|---|
| <what could go wrong> | <proof name> | <test or check, and the expected result> |

## Files and commands
- Likely files: <exact paths>
- Test command: <the project's own>
```

The proof check reads the "Risks and proofs" table, so keep its heading and column order. The second column is a short name such as `p1-merge`: letters, digits, `.`, `_` and `-`.

## Rules

- [script] Each risk row names a proof, and that proof has a file.
- [rule] One proof per risk, at the lowest level that would catch it. A proof that catches nothing new is removed.
- [rule] Don't prove the same thing twice.
- [rule] Saved data gets tested on real storage, read back after a restart.
- [rule] A bug fix gets a test that fails without the fix.
- [rule] Decide now how the tester will reach hard states, such as an empty list or a failed request.
- [rule] If the whole change hangs on one unproven piece, prove that small piece first.

## Output

The task page, saved where the project keeps such notes (or `factory/tasks/<key>/task.md`). Proof files go in a `proofs/` folder next to it.
