# Review gate

Goal: someone who didn't build the change reads it before it's tested.

## Input

The task page, the commit and its diff, the test output and the proof files.

## How deep

| Change | Review |
|---|---|
| Small: one clear behavior, no new data, no sensitive area | one fresh sub-agent |
| Normal feature | a fresh sub-agent, then a second model |
| Payments, passwords, keys or user data | the above plus a security review |

- [rule] No second model, or it can't run: use a new Claude Code session that hasn't seen the work (command below), and write "weaker: same model family" in the verdict.
- [rule] A crash or timeout isn't a pass. Say "passed" only after you ran the review and read its result.

## New session

Save the reviewer prompt below, filled in, as `factory/review-request.md`. Then run this from the project folder, exactly as written:

```
claude -p "Read factory/review-request.md and follow it. Do not edit, create or delete any file."
```

If setup added the allow rule (`start-here.md`), it runs without asking. If not, Claude Code may ask the user to approve it: ask them to. Set the time limit on the tool call, because words added to the command can stop the rule from matching. Check `git status` afterward as for any reviewer (`roles/pm.md`).

- [rule] Before you start the second session, name the commands it may need approval for (exporting both commits, running a comparison script) and ask the user once, up front. Never run a refused command another way (script, other tool): report the comparison as "not run" with the reason.
- [rule] If the command is refused, or the session can't run or can't read the diff, the verdict is BLOCKED and names the review as not run. Never skip this review or replace it without saying so.

## Reviewer prompt

```
Review this change read-only. Do not edit anything.
Task page: <path>. Commit: <hash>. Diff: git diff <base>..<hash>. Test output: <path>.
Check:
1. Scope: every changed file and hunk belongs to the task.
2. Behavior: it does what "In" says, including edge and error cases.
3. Tests: they would fail without the change.
4. Proofs: each matches its risk and lists the files it depends on.
5. Regressions: shared code, stored data, permissions, navigation. Ask which
   inputs that worked before now mean something else or are refused. Try them
   on both commits where you can without editing anything. If a command is
   refused, do not run it another way. Report the comparison as not run and why.
6. Honesty: the builder's claims match the diff and output.
Tag each finding Important, Nit or Pre-existing, with file:line, what the user
would see and why.
- Important: a problem this change causes that affects what people see or what
  data is kept. Breaking something that worked before is always Important, never
  Nit, even in an edge case. Example: the page now goes blank when browser
  storage refuses writes, and it showed fine before.
- Nit: small, and breaks nothing.
- Pre-existing: it was there before this change. If you can't show that, tag
  it as caused by this change.
List at most 3 Nits.
Open with a count for each tag, for example "Important: 1, Nit: 2, Pre-existing: 0".
State "scope: clean" or list what is out of scope.
End with one line: PASS or FAIL.
```

If the project has written review rules of its own, add their text to the prompt.

## Severity

| Tag | Meaning |
|---|---|
| Important | a problem the change causes that affects what people see or what data is kept |
| Nit | small, and breaks nothing |
| Pre-existing | it was there before the change |

- [rule] A regression is Important, never Nit: the change breaks something that worked before, even in an edge case. Example: the page now goes blank when browser storage refuses writes, and it showed fine before.

## What fails a review

- [rule] Only an Important problem that the change causes, including an out-of-scope change. It counts even if the breakage shows in unchanged code: point to the changed line that causes it.
- [rule] A finding with no file and line, or about style alone, doesn't count.
- [rule] A finding below Important that the change causes doesn't fail the review, but it still has to be fixed or accepted before the verdict (`playbook/verdict.md`, "Problems found").

## After the result

1. [rule] The PM confirms each finding in the code before sending it back. Fix only what's confirmed.
2. [rule] Round two reads only the fix, and doesn't repeat earlier findings.
3. [rule] After two failed rounds, stop. The user chooses: fix, accept (`playbook/verdict.md`, "Problems found") or drop.

[rule] Save any problem that gets past review. Keep its diff and expected finding, and try your next reviewer prompt on it.
