# Screen check

Run this only when the change shows on screen. The tester does it; the builder doesn't approve their own screens.

## Input

The task page, the design or screenshot attached to the ticket (if any), and the exact commit built.

Use your own browser, emulator, simulator or phone.

## Steps

1. [rule] Note the commit, the device or window size and the settings.
2. [rule] Open each changed screen and take a screenshot.
3. [rule] Compare it with the design, then with two similar screens in the same app. A different pattern for the same job is a finding unless the task page says why.
4. [rule] Check the states that apply: empty, loading, error, long text, small screen, large text and dark mode.
5. [rule] Press each new control and check the result, not only the tap. After a save, reopen or reload and look again.
6. [rule] Open every screenshot and write what you see. A file that exists isn't a checked screen.

## Output

```markdown
| Screen and state | Expected | Seen | Result | Screenshot |
```

- [rule] A screenshot of an error isn't a pass.
- [rule] Without a design or a similar screen, say what you compared against.
- [rule] Save screenshots in `factory/tasks/<id>/evidence/`.
- [rule] Keep large screenshots and videos out of git.
- [rule] Browser tool output goes in that evidence folder too. Set the tool's output folder to it; if you can't, move the files there. Leave nothing in the project root (for example a `.playwright-mcp/` folder).

[rule] If a state can't be reached, mark it blocked and say why.

What a finding, or a state that isn't a pass, does to the verdict: `playbook/verdict.md`.
