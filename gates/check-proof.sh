#!/usr/bin/env bash
# Usage: check-proof.sh <task page>   (run inside the project's git repo)
# Exit 0: every risk has a current, passed proof. 1: refused. 2: could not check.
# The file formats are in playbook/verdict.md. Needs bash 3.2+ and git only.

export LC_ALL=C
export GIT_LITERAL_PATHSPECS=1
export GIT_NO_REPLACE_OBJECTS=1

TAB=$(printf '\t')
CR=$(printf '\r')
refused=0
broken=0

die() { echo "CANNOT CHECK: $1" >&2; exit 2; }
refuse() { echo "REFUSED $1: $2"; refused=1; }
git_error() { echo "CANNOT CHECK $1: git failed ($2)"; broken=1; }

trim() {
  T=$1
  T="${T#"${T%%[![:space:]]*}"}"
  T="${T%"${T##*[![:space:]]}"}"
}

[ $# -eq 1 ] || die "usage: check-proof.sh <task page>"
[ -f "$1" ] && [ -r "$1" ] || die "no readable task page at $1"
task_dir=$(cd "$(dirname "$1")" && pwd) || die "cannot open the task page folder"
task="$task_dir/$(basename "$1")"
root=$(git rev-parse --show-toplevel) || die "not inside a git work tree"
cd "$root" || die "cannot enter $root"
git rev-parse --verify --quiet 'HEAD^{commit}' >/dev/null || die "cannot read HEAD"
filemode=$(git config --bool core.filemode)
rc=$?
[ $rc -le 1 ] || die "cannot read git config"
[ -n "$filemode" ] || filemode=true

# Sets ENTRY to "<mode> <sha>" for a path in a commit, or "" if it is not there.
tree_entry() {
  local out meta mode type sha
  ENTRY=
  out=$(git ls-tree "$1" -- "$2") || return 1
  [ -n "$out" ] || return 0
  meta=${out%%"$TAB"*}
  read -r mode type sha <<EOF
$meta
EOF
  [ "$type" = blob ] || mode=$type
  ENTRY="$mode $sha"
}

# Sets ENTRY the same way for the index. A merge conflict gives "unmerged".
index_entry() {
  local out meta mode sha stage
  ENTRY=
  out=$(git ls-files -s -- "$1") || return 1
  [ -n "$out" ] || return 0
  meta=${out%%"$TAB"*}
  read -r mode sha stage <<EOF
$meta
EOF
  if [ "$stage" = 0 ]; then ENTRY="$mode $sha"; else ENTRY=unmerged; fi
}

# Refuses the proof if the file differs between the commit and HEAD, the index or disk.
check_file() {
  local name=$1 commit=$2 f=$3 at_commit mode sha now history
  case "/$f/" in
    //* | *//* | */./* | */../*) refuse "$name" "use a plain path from the repo root: $f"; return ;;
  esac

  tree_entry "$commit" "$f" || { git_error "$name" "ls-tree $f"; return; }
  at_commit=$ENTRY
  case "$at_commit" in
    "" | "100644 "* | "100755 "*) ;;
    *) refuse "$name" "not a regular file: $f"; return ;;
  esac
  if [ -z "$at_commit" ]; then
    # a deleted file may be listed, but a path git has never seen is a mistake
    history=$(git log -1 --format=%H "$commit" -- "$f") || { git_error "$name" "log $f"; return; }
    [ -n "$history" ] || { refuse "$name" "not in commit $commit: $f"; return; }
  fi

  tree_entry HEAD "$f" || { git_error "$name" "ls-tree HEAD $f"; return; }
  [ "$ENTRY" = "$at_commit" ] || { refuse "$name" "changed in a later commit: $f"; return; }
  index_entry "$f" || { git_error "$name" "ls-files $f"; return; }
  [ "$ENTRY" = "$at_commit" ] || { refuse "$name" "staged change: $f"; return; }

  if [ -z "$at_commit" ]; then
    if [ -e "$f" ] || [ -L "$f" ]; then refuse "$name" "untracked file, not in the proved commit: $f"; fi
    return
  fi
  if [ -L "$f" ] || [ ! -f "$f" ]; then refuse "$name" "deleted or replaced on disk: $f"; return; fi
  read -r mode sha <<EOF
$at_commit
EOF
  now=$(git hash-object --path="$f" -- "$f") || { git_error "$name" "hash-object $f"; return; }
  [ "$now" = "$sha" ] || { refuse "$name" "uncommitted change: $f"; return; }
  if [ "$filemode" = true ]; then
    if [ -x "$f" ]; then now=100755; else now=100644; fi
    [ "$now" = "$mode" ] || refuse "$name" "file mode changed: $f"
  fi
}

check_proof() {
  local name=$1 path="$task_dir/proofs/$1.md"
  local line commit= result= files= commits=0 results=0 count=0 full before
  [ -f "$path" ] && [ -r "$path" ] || { refuse "$name" "no proof file proofs/$name.md"; return; }
  before="$refused$broken"

  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%"$CR"}
    trim "$line"
    [ -n "$T" ] || break
    case "$T" in
      commit:*) trim "${T#commit:}"; commit=$T; commits=$((commits + 1)) ;;
      result:*) trim "${T#result:}"; result=$T; results=$((results + 1)) ;;
      file:*)
        trim "${T#file:}"
        [ -n "$T" ] || { refuse "$name" "empty file: line"; return; }
        files="$files$T
"
        count=$((count + 1)) ;;
      *) refuse "$name" "unknown header line: $T"; return ;;
    esac
  done < "$path"

  [ $commits -eq 1 ] && [ -n "$commit" ] || { refuse "$name" "needs exactly one commit: line"; return; }
  [ $results -eq 1 ] || { refuse "$name" "needs exactly one result: line"; return; }
  [ "$result" = pass ] || { refuse "$name" "result is '$result', not pass"; return; }
  [ $count -gt 0 ] || { refuse "$name" "names no files"; return; }
  case "$commit" in
    *[!0-9a-f]*) refuse "$name" "not a commit hash: $commit"; return ;;
  esac
  [ ${#commit} -ge 7 ] || { refuse "$name" "commit hash shorter than 7 characters"; return; }
  full=$(git rev-parse --verify --quiet "$commit^{commit}") || { refuse "$name" "unknown commit $commit"; return; }
  case "$full" in
    "$commit"*) ;;
    *) refuse "$name" "unknown commit $commit"; return ;;
  esac

  local refused_before=$refused broken_before=$broken
  refused=0
  broken=0
  while IFS= read -r line; do
    [ -n "$line" ] && check_file "$name" "$full" "$line"
  done <<EOF
$files
EOF
  [ "$refused$broken" = 00 ] && echo "ok $name"
  [ $refused_before -eq 1 ] && refused=1
  [ $broken_before -eq 1 ] && broken=1
}

# Read the "Risks and proofs" table: | Risk | Proof | ... |
in_section=0
row=0
risks=0
while IFS= read -r line || [ -n "$line" ]; do
  line=${line%"$CR"}
  trim "$line"
  case "$T" in
    "## Risks and proofs") in_section=1; row=0; continue ;;
    "# "* | "## "*) in_section=0; continue ;;
  esac
  [ $in_section -eq 1 ] || continue
  case "$T" in
    "|"*) ;;
    *"|"*) refuse "task page" "table row must start with '|': $T"; continue ;;
    *) continue ;;
  esac
  row=$((row + 1))
  rest=${T#|}
  risk=${rest%%|*}
  case "$rest" in
    *"|"*) rest=${rest#*|} ;;
    *) rest= ;;
  esac
  proof=${rest%%|*}
  trim "$risk"
  risk=$T
  trim "$proof"
  proof=${T#\`}
  proof=${proof%\`}
  if [ $row -eq 1 ]; then
    [ "$risk" = Risk ] && [ "$proof" = Proof ] || refuse "task page" "the table must start with | Risk | Proof |"
    continue
  fi
  if [ $row -eq 2 ]; then
    case "$risk$proof" in
      *[!:\ -]* | "") refuse "task page" "missing the |---|---| line under the table header" ;;
    esac
    continue
  fi
  risks=$((risks + 1))
  case "$proof" in
    "" | [!A-Za-z0-9]* | *[!A-Za-z0-9._-]*) refuse "risk '$risk'" "has no proof name" ;;
    *) check_proof "$proof" ;;
  esac
done < "$task"

[ $risks -gt 0 ] || refuse "task page" "no risks found under '## Risks and proofs'"

if [ $broken -eq 1 ]; then echo "RESULT: could not check"; exit 2; fi
if [ $refused -eq 1 ]; then echo "RESULT: refused"; exit 1; fi
echo "RESULT: all $risks risks have a current, passed proof"
