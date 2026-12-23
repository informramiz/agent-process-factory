#!/bin/sh
# qa-gate.sh BUILD VERDICT: records the QA verdict of one build; a build gets one recorded verdict per records folder
# The record is one file per build in $QA_GATE_RECORDS (default ./qa-records): its name is the build id, its content the verdict.
# The record is written whole under a temporary name and then linked to the build id: it is complete or absent, never partial, and the first writer wins.
# Only that folder is consulted (a build recorded in another folder has no verdict here). BLOCKED is not recorded by this script.
# exit 0: PASS recorded; exit 1: FAIL recorded; exit 2: usage error, unknown verdict, a second verdict for the build, or a record that could not be written (nothing is recorded)
[ $# -eq 2 ] || { echo "usage: qa-gate.sh BUILD VERDICT" >&2; exit 2; }
build=$1
verdict=$2
case "$build" in
  ""|.*|*[!A-Za-z0-9._-]*) echo "bad build id: $build" >&2; exit 2 ;;
esac
case "$verdict" in
  PASS|FAIL) ;;
  *) echo "unknown verdict: $verdict" >&2; exit 2 ;;
esac
dir=${QA_GATE_RECORDS:-qa-records}
mkdir -p "$dir" || exit 2
tmp=$(mktemp "$dir/.new.XXXXXX") || exit 2
trap 'rm -f "$tmp"' EXIT
if ! printf '%s\t%s\n' "$build" "$verdict" > "$tmp"; then
  echo "could not write the record of build $build" >&2
  exit 2
fi
# ln fails when the build already has a record, so two verdicts for one build cannot both succeed
if ! ln "$tmp" "$dir/$build" 2>/dev/null; then
  if [ -e "$dir/$build" ]; then echo "build $build already has a verdict" >&2; else echo "could not record the verdict of build $build" >&2; fi
  exit 2
fi
[ "$verdict" = PASS ] && exit 0
exit 1
