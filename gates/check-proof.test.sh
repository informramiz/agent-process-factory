#!/usr/bin/env bash
# Usage: check-proof.test.sh [folder for temp repos]
# Builds throwaway git repos and runs check-proof.sh against each case.

here=$(cd "$(dirname "$0")" && pwd) || exit 1
check="$here/check-proof.sh"
tmp=$(mktemp -d "${1:-${TMPDIR:-/tmp}}/check-proof-test.XXXXXX") || exit 1
trap 'rm -rf "$tmp"' EXIT

export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.invalid
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.invalid
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

passed=0
failed=0
n=0

write_task() { # one row per argument: "risk|proof"
  {
    printf '# Task\n\n## Risks and proofs\n\n| Risk | Proof | What it checks |\n|---|---|---|\n'
    for r in "$@"; do printf '| %s | %s | x |\n' "${r%%|*}" "${r#*|}"; done
    printf '\n## Files\n\n| not | a risk |\n'
  } > task/task.md
}

write_proof() { # name, header lines...
  p="task/proofs/$1.md"
  shift
  { for l in "$@"; do printf '%s\n' "$l"; done; printf '\noutput\n'; } > "$p"
}

new_repo() {
  n=$((n + 1))
  repo="$tmp/repo$n"
  mkdir -p "$repo/src" "$repo/task/proofs" && cd "$repo" || exit 1
  git init -q . || exit 1
  echo one > src/a.txt
  echo two > "src/b b.txt"
  git add src && git commit -qm base || exit 1
  c=$(git rev-parse HEAD)
  write_task "lost data|p1" "wrong total|p2"
  write_proof p1 "commit: $c" "result: pass" "file: src/a.txt"
  write_proof p2 "commit: $(git rev-parse --short=7 HEAD)" "result: pass" "file: src/b b.txt"
}

expect() { # expected exit code, text the output must contain, case name
  out=$("$BASH" "$check" task/task.md 2>&1)
  got=$?
  case "$out" in *"$2"*) found=1 ;; *) found=0 ;; esac
  if [ "$got" = "$1" ] && [ $found = 1 ]; then
    passed=$((passed + 1))
    echo "pass - $3"
  else
    failed=$((failed + 1))
    echo "FAIL - $3 (exit $got, wanted $1 with '$2')"
    echo "$out"
  fi
}

new_repo
expect 0 "all 2 risks" "current proofs pass"
git add task && git commit -qm proofs
expect 0 "all 2 risks" "committing the proofs keeps them current"
echo other > src/c.txt
expect 0 "all 2 risks" "an unlisted new file changes nothing"

new_repo
rm task/proofs/p2.md
expect 1 "no proof file" "a risk without a proof file"
write_task "lost data|p1" "wrong total| "
expect 1 "has no proof name" "a risk with an empty proof cell"
write_task
expect 1 "no risks found" "a task page without risks"
printf '## Risks and proofs\n\n| Risk | Proof |\n|---|---|\n| lost data | p1 |\nwrong total | p9 |\n' > task/task.md
expect 1 "must start with" "a row without a leading pipe is not skipped"
printf '## Risks and proofs\n\n| lost data | p1 |\n| wrong total | p9 |\n' > task/task.md
expect 1 "must start with | Risk | Proof |" "a table without a header"

new_repo
write_proof p1 "result: pass" "file: src/a.txt"
expect 1 "exactly one commit" "a proof with no commit"
write_proof p1 "commit: $c" "result: pass"
expect 1 "names no files" "a proof with no files"
write_proof p1 "commit: 0123456789abcdef" "result: pass" "file: src/a.txt"
expect 1 "unknown commit" "an unknown commit"
write_proof p1 "commit: HEAD" "result: pass" "file: src/a.txt"
expect 1 "not a commit hash" "a ref name instead of a hash"
write_proof p1 "commit: $c" "result: fail" "file: src/a.txt"
expect 1 "result is 'fail'" "a failed result"
write_proof p1 "commit: $c" "result: blocked" "file: src/a.txt"
expect 1 "result is 'blocked'" "a blocked result"
write_proof p1 "commit: $c" "file: src/a.txt"
expect 1 "exactly one result" "no result"
write_proof p1 "commit: $c" "result: pass" "file: src/a.txt" "flie: src/b b.txt"
expect 1 "unknown header line" "a misspelled header line"
write_proof p1 "commit: $c" "result: pass" "file: src/nope.txt"
expect 1 "not in commit" "a file git has never seen"
write_proof p1 "commit: $c" "result: pass" "file: src"
expect 1 "not a regular file" "a folder instead of a file"

new_repo
echo changed > src/a.txt
git commit -qam change
expect 1 "changed in a later commit" "a committed change"
expect 1 "ok p2" "the other proof stays valid"
write_proof p1 "commit: $(git rev-parse HEAD)" "result: pass" "file: src/a.txt"
expect 0 "all 2 risks" "rerunning the affected proof is enough"

new_repo
echo changed > src/a.txt
git add src/a.txt
expect 1 "staged change" "a staged change"
echo one > src/a.txt
expect 1 "staged change" "a staged change hidden by an undone work file"

new_repo
echo changed > src/a.txt
expect 1 "uncommitted change" "an unstaged change"
git update-index --assume-unchanged src/a.txt
expect 1 "uncommitted change" "a change hidden with assume-unchanged"

new_repo
echo changed > src/a.txt
git commit -qam change
echo one > src/a.txt
expect 1 "changed in a later commit" "a committed change undone only on disk"

new_repo
rm src/a.txt
expect 1 "deleted or replaced" "a deleted file"
git rm -q src/a.txt
expect 1 "staged change" "a staged delete"
git commit -qm delete
expect 1 "changed in a later commit" "a committed delete"
c=$(git rev-parse HEAD)
write_proof p1 "commit: $c" "result: pass" "file: src/a.txt"
expect 0 "all 2 risks" "a proof made after the delete"
echo one > src/a.txt
expect 1 "untracked file" "an untracked file back at a deleted path"

new_repo
git rm -q --cached src/a.txt
expect 1 "staged change" "a file removed from the index and left untracked"

new_repo
echo new > src/new.txt
write_proof p1 "commit: $c" "result: pass" "file: src/new.txt"
expect 1 "not in commit" "a proof listing an untracked file"

new_repo
chmod +x src/a.txt
expect 1 "file mode changed" "a mode change"

new_repo
printf 'garbage' > .git/index
expect 2 "git failed" "a broken index"

new_repo
blob=$(git rev-parse HEAD:src/a.txt)
tree=$(git rev-parse "HEAD^{tree}")
rm -f ".git/objects/${tree%"${tree#??}"}/${tree#??}"
expect 2 "CANNOT CHECK" "a missing git object"

mkdir -p "$tmp/plain/task" && cd "$tmp/plain" || exit 1
echo x > task/task.md
export GIT_CEILING_DIRECTORIES="$tmp"
expect 2 "not inside a git work tree" "outside a repo"

echo
echo "$passed passed, $failed failed"
[ $failed -eq 0 ]
