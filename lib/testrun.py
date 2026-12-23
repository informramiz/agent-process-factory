"""Run the factory tests the way publish needs them judged: a skipped test is not a pass.

`python3 -m lib.testrun` (from the factory folder, or a snapshot of it) discovers tests/ and exits
0 only when tests ran and none failed, errored or was skipped. 1: a failure or error. 3: one or more
tests were skipped (the skip reasons are printed). 4: no tests were found."""
import sys
import unittest

OK, FAILED, SKIPPED, NONE_RUN = 0, 1, 3, 4


def main():
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
    if result.testsRun == 0:
        print("no tests ran", file=sys.stderr)
        return NONE_RUN
    if not result.wasSuccessful():
        return FAILED
    if result.skipped:
        print("skipped %d test(s):" % len(result.skipped), file=sys.stderr)
        for test, why in result.skipped:
            print("  %s: %s" % (test.id(), why), file=sys.stderr)
        return SKIPPED
    return OK


if __name__ == "__main__":
    sys.exit(main())
