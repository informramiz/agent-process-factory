# The loop

One ticket goes in. A verdict, a draft pull request and a draft Jira update come out. The PM is your main session; it plans, checks and reports, and doesn't write the code.

| Step | Who | Page | Output |
|---|---|---|---|
| 1. Read the ticket | PM | `playbook/ticket.md` | what's asked, and what's unclear |
| 2. Write the task page | PM | `playbook/task.md` | goal, scope, risks, one proof per risk |
| 3. Build | builder | `playbook/build.md` | committed change and proof files |
| 4. Review | reviewer | `gates/review-gate.md` | PASS or FAIL with findings |
| 5. Screen check, only if the UI changed | tester | `playbook/screen-check.md` | what each screen showed |
| 6. Test | tester | `playbook/test.md` | each case passed, failed or blocked |
| 7. Verdict and drafts | tester marks, PM drafts | `playbook/verdict.md` | PASS, FAIL or BLOCKED, and two drafts |

Each role other than the PM is a new built-in `general-purpose` sub-agent, given its role page under `factory/roles/` and the task inputs (`roles/pm.md`).

- [rule] The reviewer and the tester may not edit; tell them so. After each, the PM checks that `git status` is unchanged.

## When a step fails

- [rule] A fix goes back to step 3, then through review again.
- [rule] A problem found at any step, or after review, follows "Problems found" in `playbook/verdict.md`.
- [rule] A fix makes only the affected proof out of date. Rerun that proof and leave the rest.
- [rule] The reviewer looks only at what the fix changed.
- [rule] After two failed review rounds, stop and ask the user to fix, accept or drop it.
- [rule] After two tries fail the same way, change the method. Don't run it a third time unchanged.

## Small change

[rule] One clear behavior, no new data and no sensitive area: write a short task page, build, one review, then test and verdict. The screen check still applies if the UI changed.

## State

- [rule] Keep the task page's status line current: `queued`, `building`, `ready for test`, `passed`, `returned` or `blocked`. Only the tester sets `passed`.
- [rule] Every role uses only these status words. A failed test is `returned`.
- [rule] In a new session, check the task page against the repo before you go on. Check whether a step already happened before you repeat it.
- [rule] A run you expect to take more than five minutes gets a log file and a time limit. A timeout is neither a pass nor a fail.
