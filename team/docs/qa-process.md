# QA process (example team)

QA tests one candidate build at a time.
Before the run QA reads the change notes and writes the case list.
Every build that is run gets one recorded verdict, PASS or FAIL; BLOCKED is a separate outcome that a person decides when a run cannot start, and a run that failed for no code reason is RETRY, which is not a verdict.

## The run

QA runs the gate script scripts/qa-gate.sh with the build id and the verdict; the script writes one record per build in its records folder (QA_GATE_RECORDS, default ./qa-records) and refuses a second verdict for a build that already has a record there.
The script exits 0 for PASS, 1 for FAIL and 2 for a usage error, a second verdict of the same build, or a record that could not be written (nothing is recorded then).
A FAIL goes back to the developer with the failing case.
A run that cannot start because the test device is down is BLOCKED, and the lead is told.
A run that failed for no code reason is a RETRY, not a verdict: nothing is recorded for it, and it is run again at most twice; the re-run that finishes gets the one verdict.

## Reviews

The case list needs one reviewer before the run.
The lead may waive a failing case for one release, in writing.
