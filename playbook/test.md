# Test

Goal: show that what changed works, and that the main flow still does.

The tester runs this and didn't build the change. Use the project's own test setup.

## Input

The task page, the reviewed commit and the screen check results.

- [rule] Test the exact commit that was reviewed. Write its hash down before you start.

## Cases

[rule] Write one case for each change in "In", one for each risk, and a short smoke test of the main flow (up to five steps). Each case has one result you can observe.

```markdown
| Case | Start state | Action | Expected | Actual | Result |
```

A case that a current proof file already covers points to it instead of running again.

## Run

- [rule] Check that nothing unlisted changed: every changed file maps to the task. An unexplained code change is a FAIL.
- [rule] Keep going after a failure and list them all.
- [rule] After saving, reopen the app or reload, then read the saved value.
- [rule] Passing only after a retry, restart or workaround is a FAIL.
- [rule] Set a time limit. Unfinished cases are blocked, not passed.
- [rule] A crash or timeout of the test tool isn't a result. Find out why and run it again.

## Before and after

- [rule] Before the first comparison run, name the commands that may need the user's approval (exporting both commits, running the comparison script) and ask for them all once, up front. If the export needs approval, ask the user for it; never get round a refused command with a script or another tool. If a command is refused, report the comparison as "not run" and why.
- [rule] For every command, screen, input or stored data that the changed code handles, run the same real inputs on the commit before the change and on the tested commit. Compare what comes out and what is kept. Any difference the ticket did not ask for is a problem the change causes ("Problems found" in `playbook/verdict.md`).
- [rule] Include inputs the change gives a new meaning: a new option, name, field, route or format, used as ordinary input the way someone could have used it before.
- [rule] Don't touch the working tree or the user's real data: for example, export the commit before the change into a folder under the task's evidence, and give each run its own copy of test data.
- [rule] Save the inputs and both outputs as evidence.

## After a fix

- [rule] Rerun the cases and proofs the fix affects, plus the smoke test. Keep the others.

## Evidence

- [rule] Save all evidence in `factory/tasks/<id>/evidence/` (`<id>` is the ticket key): logs, screenshots, each script you used to test and its output.
- [rule] Leave nothing only in `/tmp` or another temporary folder.

## Output

One page, saved as `factory/tasks/<id>/evidence/test-report.md`:

```markdown
Version tested: <commit>
Setup: <device or browser, data, settings>
Cases: <the table above>
Before and after: <commits compared, inputs and both outputs saved, differences>
Evidence: <log, screenshot, script and output paths under factory/tasks/<id>/evidence/>
Not tested: <what and why>
Accepted by you: <problems the change causes that the user accepted, or none>
Known issues: <problems that were there before and are outside the ticket, or none>
```

[rule] What goes on each line, and what an open problem does to the verdict: "Problems found" in `playbook/verdict.md`.

## Common failures

- Testing a build made from a different commit.
- Treating a toast or a filled input as proof of a save.
- Leaving "Not tested" empty when something was skipped.

[rule] When a bug gets past this step, write down why the process missed it and add the case.
