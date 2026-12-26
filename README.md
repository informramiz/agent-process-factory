# Jira Ticket Factory

A daily loop for Claude Code: one Jira ticket in; a verdict, a draft pull request and a draft Jira update out. It covers one
feature or fix at a time and is one part of a larger way of working. It doesn't promise that every ticket in every project
will work.

**You need:** Claude Code, a project in a git repository, and `bash` and `git`. To read tickets directly, Atlassian's MCP
server signed in to your Jira (without it, paste the ticket). For UI changes, a browser, emulator, simulator or phone. A
second model for review is optional; without one the review is marked weaker.

**Start:** keep this folder on your machine, open Claude Code in your own project and say:

> Read start-here.md from the factory folder and set up the factory in this project.

**Example input:** the made-up ticket SHOP-12, "save items for later from the cart"
([ticket](examples/save-for-later/ticket.md), [filled task page](examples/save-for-later/task.md)). Expected output:

| Stage | Output for SHOP-12 |
|---|---|
| Read the ticket | five acceptance criteria, the two later comments, open questions such as "what if a saved item is out of stock?" |
| Task page | scope in and out, six risks, one proof for each |
| Build | a commit on a work branch and six proof files that name it |
| Review | a finding count, "scope: clean" or the out-of-scope lines, then PASS or FAIL |
| Screen check | screenshots of the cart and the saved list, with what each one showed |
| Test | a table of cases with expected and actual results, and what wasn't tested |
| Verdict and drafts | PASS, FAIL or BLOCKED, a draft pull request and a draft Jira update; nothing is posted without your yes |

**Script-enforced:** only the proof check, [`gates/check-proof.sh`](gates/check-proof.sh), and only when it's run. It
refuses a risk without a proof, a proof without a commit or files, an unknown commit, a result other than pass, and listed
files that changed since that commit. It can't tell whether a proof is a good one.

**Rule-only:** everything else, including the roles, review, screen check, testing and asking before a post or merge. The
pages mark each rule `[script]` or `[rule]`.

**What was tested:** All tests used Claude Code with one Claude model, an isolated configuration and an existing account
(not a clean account). The test harness allowed common commands (git, test runners) and file edits in advance. The second
review is a new session of the same model family, the weaker kind. Claude Code refused to write the approvals file, so the
user created it from the shown text. With the current pages (a small Python command-line notes tool, made-up ticket), a
fresh project went from setup to PASS. In the first review round the factory found by itself that note text starting
"--tag=", which saved before the change, was now refused. It asked the user to fix or accept it, and the user accepted. Two
review rounds failed before the fixes and acceptances. The tester returned it once more for two differences, which the
user accepted. Three planted faults each got FAIL from a neutral prompt: an out-of-scope command (review), a broken list
filter (tester), and an environment variable silently ignored while all unit tests passed (tester). A side-by-side run of
the old and new commit happened in the PASS run and in the environment-variable run only, the latter only through a
workaround: the tester got round a refused tar command by running it from a script. The broken-filter run could not compare
because tar needed approval. The out-of-scope review did not compare. A separate observer session checked these four runs
and passed them. It found three small things the PASS run missed: list crashes on a stored accented tag when output
encoding is ASCII, hand-typed duplicate tags show twice, and matching ignores case only partly (STRASSE does not find
straße). After those tests a wording change was added: ask for comparison approvals once, and never go round a refused
command. One rerun of the broken-filter fault with it got FAIL, reported the comparison as not run and did not export the
old code another way. It named the approval only after the refusal. The reviewer half of the change was not tested.
That rerun's copy had no task page or proof files and the first broken-filter run had both, so the two setups differed.

With earlier pages, two runs on the same project did not catch the "--tag=" refusal: one passed it, and one ended
returned for other reasons. Planted faults on the sample shop cart (JavaScript, SHOP-12) failed correctly with earlier
pages: a blank cart page when storage refuses writes (this exact fault is the worked example inside the reviewer prompt,
so it proves little), an out-of-scope change, and a broken "Move to cart" flow. With the current pages, one run on the
shop cart, in a separate folder on our machine, went from setup to PASS. The second review failed two rounds; the user
had the first finding fixed and accepted a narrower remainder and other listed behaviour. The old and new code were
compared. The user did not create the approvals file and approved commands when asked. The script that ran the sessions
added its own test instructions and, in the setup turn only, a hook that trims long command output; the hook was
blocked. Seen in two runs: the browser tool left its output folder in the project root. The repository's tests, check,
build, publish and the proof check's own tests passed in a Linux container with no sign-in; no Claude session ran there.
Not tested: a clean account, live Jira, other models, posting a real pull request or Jira update.

Pages: [start-here.md](start-here.md), [the loop](loop/loop.md), `playbook/`, `roles/`, `gates/`, `examples/`.

# The map tool: a checked model of how your team builds, tests and releases

The rest of this page is about a second tool in this repository. Its map doesn't cover the Jira Ticket Factory pages yet.

The factory turns one hand-edited model of your delivery process into pictures, pages and short
per-role texts for people and agents. Every claim in the model cites a line of one of your own
documents (a process page, a script, a policy). The tool re-reads those documents and tells you when
they drift from the model, so the pages cannot go stale without somebody being told.

This map-and-check tool is one part of a larger way of working. The daily loop of that way of working (playbook
pages, agent roles, review and test gates) is in this repository too, described above; other parts are not.

Python 3.11+ and the standard library only; no package to install. The bundled example needs no network (it has file roots only);
a git root makes `./check` ask its remote, read-only (see below).

## Try it (about a minute)

An example team ships with this repository: made-up documents in `team/`, and a model of them in `model/`.

```
./build                    # validate the model, write out/ (same input, same bytes)
./check                    # compare the model with the documents it cites: exit 0 clean, 1 drift, 2 could not check
python3 -m lib.testrun     # the test suite, judged the way ./publish judges it: a skipped test is not a pass
./publish                  # rebuild, run the tests, run the check, write releases/<revision>/ (nothing is uploaded)
./load lead                # print what the role "lead" must know, from the current release
```

Open `out/factory.html` (made for a 390 px phone) or read `out/docs/guide.md`. Per-role texts are in `out/agent/`.

## Walk-through: four cases

Run these in a clean clone of this repository (`git clone <repository> clone; cd clone`). Outputs below are shortened;
the revision (`b8d3e0adab26` here) is the one this model builds to. Start with `./build` and `./publish`, then:

**1. A normal change, intake to release.** Role briefs show the path, one role at a time.

```
./load dev              # build lane: "A developer works the ticket on one branch" -> lead review -> release lane: ships the checked build
./load qa-engineer      # PASS: PASS recorded for this build: hand-off to the release lane
sh team/scripts/qa-gate.sh b100 PASS      # exit 0, writes qa-records/b100
./load gate-script      # PASS: a PASS is recorded for this exact build: the developer ships it -> The build is in production
```

Route: ticket (`b.plan`) -> change (`b.implement`) -> lead review (`g.review`, `o.review-ok`) -> QA run (`g.run`, `o.run-pass`, exit 0)
-> release check (`g.verify`, `o.verify-pass`) -> `rel.ship` -> shipped. `./check` prints `Result: clean`.

**2. QA FAIL and QA BLOCKED.**

```
sh team/scripts/qa-gate.sh b101 FAIL      # exit 1, records b101
sh team/scripts/qa-gate.sh b101 PASS      # exit 2: "build b101 already has a verdict", nothing changes
sh team/scripts/qa-gate.sh b102 BLOCKED   # exit 2: "unknown verdict: BLOCKED", nothing recorded
./load qa-engineer
```

`./load qa-engineer` shows the routes: `FAIL-defect ... -> A developer works the ticket on one branch` (`o.run-fail`, exit 1: the build goes
back with the failing case); `BLOCKED (device) ... -> Raised to the lead as a decision` (`o.run-blocked`: a person decides it, the script
never records it); `RETRY ... max 2, then Raised to the lead` (`o.run-retry`: a run that failed for no code reason is not a verdict, the
re-run gets the one verdict). The one-verdict rule is enforced by the script (second verdict: exit 2); the FAIL going back is not
enforced by anything (`./load --rev b8d3e0adab26 --rules r.fail-returns` says "No enforcing script").

**3. A waiver.** The lead waives the failing case of `b101` in writing. The script has no waiver option; the model gives the route.

```
./load qa-engineer      # WAIVE: the lead waives a failing case for one release, in writing ... -> Hand-off to the release lane by Team lead [conflict c2]
./load gate-script      # WAIVE: no PASS record but a written waiver of the lead ... -> The developer ships the checked build to production by Team lead
./load --rev b8d3e0adab26 --rules r.release-needs-pass
```

The last command prints: "Except for a hotfix, a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in
writing." The waiver is accepted by the release check (`o.verify-waiver`), not routed to a step that needs a PASS. Conflict `c2` (the dev process
lets the developer waive) is settled by the release policy line that says only the lead waives. Test it: delete the waiver clause from
`team/docs/release-policy.md` and `./check` exits 1 (`Result: drift`, `changed: ex-release (docs/release-policy.md)`), and `./load lead` starts
with `Source check: ... 1 drifted (not clean)`. `git checkout team` and it is clean again.

**4. A missing approval: the release step with nothing recorded.** The example has no separate release approval step; the nearest case is
a build that reaches the release check with no QA record and no waiver. Build `b200` has no file in `qa-records/`.

```
./load gate-script      # FAIL-nodefect: no PASS record and no written waiver: refused, nothing is shipped -> Refused: nothing was shipped
```

Route: `g.verify`, `o.verify-refuse`, terminal `t.refused`. No script does this check: the release check is a `rule-only` gate, so the model
marks `r.release-needs-pass` "No enforcing script in this model", and `./check` stays clean because the documents still say it. A team that
needs a release approval models it as a stage with a hand-off and a gate of its own.

The same cases are covered by `python3 -m lib.testrun` (gate script: exit codes, second verdict, BLOCKED not recorded).

## Model your own team

1. **Keep your documents where they are.** Point a root at them in `factory.toml`:
   `[roots.file]` maps a root id to a folder (relative to `factory.toml`, or absolute, or `~/...`).
   A root can also be a git repository. A complete example (a repository `handbook` that sits next to this one):

   ```toml
   # factory.toml
   [roots]
   git_base = ".."                    # folder that holds the repositories; a root's `dir` is relative to it and must stay inside it
   [roots.git_dirs]                   # optional: a folder per root, instead of git_base + dir
   code = "../handbook"
   [guard]
   shared_roots = ["code"]            # every root id the model uses

   # model/sources.toml
   [[root]]
   id = "code"
   kind = "git"
   dir = "handbook"
   ref = "origin/main"                # a remote-tracking branch (<remote>/<branch>): ./check compares it with the remote tip

   [[source]]
   id = "handbook-qa"
   root = "code"
   path = "docs/qa.md"
   sha256 = "<sha256 of that file at read_ref>"
   read_ref = "<the full 40-hex commit the file was read at>"
   ```

   Git roots are read from a pinned commit with `git cat-file`. `./check` also runs a read-only `git ls-remote` per git root
   and expects the local remote-tracking branch (`origin/main` here) to equal the remote tip: a branch without a remote part,
   a different sha, a failure or a timeout is "could not check" (exit 2), never clean. Fetching is yours to do, not the tool's.
   A git root's `dir` must resolve inside `git_base`; to read a folder elsewhere set `[roots.git_dirs]` or `FACTORY_ROOT_<ID>`.
   Environment overrides, strongest first: `FACTORY_ROOT_<ID>` for one root, `FACTORY_SRC_ROOT` for the
   git base, `FACTORY_CONFIG` for the config file itself (the settings in force are part of the revision, and `./publish`
   freezes the settings, the config folder and every root override once, at the start, and uses that frozen set in every phase; a change of any of them while it runs refuses the publish).
2. **List your sources** in `model/sources.toml`: id, root, path, sha256 of the file as you read it.
   A `[[discover]]` entry makes `./check` report any new file that matches its globs and that nobody
   modelled; a file you decide not to model goes in `[[ignored]]` with a hash and a reason (the check matches it by path; editing it does not block a publish, removing it does).
3. **Describe the people and the lanes**: `model/roles.toml`, `model/lanes.toml`. Put each lane's
   stages, gates, outcomes, terminals and hand-offs in a file of your own (`model/<lane>.toml`; the example uses
   `build.toml`, `qa.toml` and `release.toml`). A gate is `scripted` (a script returns exit codes), `rule-only`,
   `habit` or `bypass`; an outcome says where the work goes next (PASS, FAIL-defect, BLOCKED, RETRY, WAIVE, ESCALATE, ...).
4. **Write the rules** in `model/rules.toml`: a short title, the text, the cite, who it applies to, and how it is
   enforced (`script`, `workflow`, `none-found`, `none-in-model`, `not-read`, `human`). Nothing is upgraded:
   a rule counts as enforced only where a line you read refuses.
5. **Record disagreement, do not resolve it.** Where two documents disagree, add a conflict
   (`model/conflicts.toml`) with both cites. Where the documents say nothing, add a gap (`model/gaps.toml`).
6. Run `./build`. Errors print as `invalid: <code>: <message>`. Then `./check`, then `./publish`.

Edit `model/` and `factory.toml` only. Never edit `out/` or `releases/`.

The tests that describe the example (its counts, its title, its documents) run against a bundled copy in
`tests/fixtures/example/`, never against your `model/`. The engine tests build their own small models in a temporary
folder. The tests that read your own model (the size of the role texts, rule reachability) make no assumption about its
content: no rule needs a mark, and `load_command` may stay at its default. `tests/test_second_model.py` builds,
checks and publishes a second, minimal model end to end.

### A minimal model of your own, start to finish

This is the smallest model that builds, checks, publishes and loads (it is the one `tests/test_second_model.py` runs).
It has one file root, one document, one role, one stage with one gate, and one rule. Start from a copy of this repository.

1. Delete the example's `model/*.toml` (every file; the example is kept apart in `tests/fixtures/example/`) and, if you like, `team/`.
2. Write your document, `docs/process.md`:

   ```
   A release needs a signed-off ticket.
   The owner signs off the ticket.
   ```

3. Generate its hash. The `sha256` of a source is the hash of the exact bytes of the file as you read it; any later edit changes it,
   and `./check` then reports the source as `changed` until you have re-read the file and updated the hash:

   ```
   shasum -a 256 docs/process.md        # or: python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" docs/process.md
   ```

4. `factory.toml` (replace its contents):

   ```toml
   [project]
   name = "My team"
   about = "How my team ships"
   [roots.file]
   docs = "docs"
   [guard]
   shared_roots = ["docs"]
   ```

5. The model. `model/sources.toml` (paste the hash from step 3):

   ```toml
   [[root]]
   id = "docs"
   kind = "file"

   [[discover]]
   root = "docs"
   globs = ["*.md"]

   [[source]]
   id = "doc"
   root = "docs"
   path = "process.md"
   sha256 = "<the hash from step 3>"
   ```

   `model/roles.toml` and `model/lanes.toml`:

   ```toml
   [[role]]
   id = "owner"
   name = "Owner"
   does = "Signs off tickets."
   cite = "doc:2"

   [[lane]]
   id = "ship"
   name = "Ship"
   order = 1
   modelled = true
   ```

   `model/qa.toml` (any file name works for a lane; this one holds the stage, its gate and the two endings):

   ```toml
   [[terminal]]
   id = "t.done"
   name = "The release is out"
   cite = "doc:1"

   [[terminal]]
   id = "t.stopped"
   name = "Nothing is released"
   cite = "doc:1"

   [[stage]]
   id = "s.signoff"
   lane = "ship"
   order = 1
   name = "The owner signs off the ticket"
   owner = "owner"
   inputs = ["a ticket"]
   outputs = ["a signed-off ticket, or a refusal"]
   cite = "doc:2"
   entry = true
   gate = "g.signoff"

   [[gate]]
   id = "g.signoff"
   stage = "s.signoff"
   name = "Sign-off"
   kind = "rule-only"
   cite = "doc:1-2"

     [[gate.outcome]]
     id = "o.signed"
     label = "signed off: the release goes out"
     kind = "PASS"
     to = "t.done"
     cite = "doc:2"

     [[gate.outcome]]
     id = "o.refused"
     label = "not signed off: nothing is released"
     kind = "FAIL-nodefect"
     to = "t.stopped"
     cite = "doc:1"
   ```

   `model/rules.toml`, plus two empty files, `model/conflicts.toml` and `model/gaps.toml` (the engine reads them even when empty):

   ```toml
   [[rule]]
   id = "r.ticket"
   title = "A release needs a signed-off ticket"
   text = "A release needs a signed-off ticket."
   owner = "model-owned"
   cite = "doc:1"
   roles = ["owner"]
   lanes = ["ship"]
   enforcement = { kind = "human", by = "the owner, in the ticket" }
   ```

6. `./build && ./check && python3 -m lib.testrun && ./publish && ./load owner`. Every command exits 0 on this model.
   Every `cite` is `<source id>:<line>` or `<source id>:<first>-<last>` and must name a declared source and lines that exist.

## The three kinds of content

Every rule, stage, gate and hand-off carries `basis = "..."`, and the pages, the per-role texts and `./load` print it:

| `basis` | label | meaning | what its cite points at |
|---|---|---|---|
| `observed` | observed practice | your team's own sources say it | the source document line |
| `default` | configurable default | a setting this factory ships; change it in your model | the document that states the default (list those documents in `default_sources` of `model/sources.toml`: a default that cites anything else is refused) |
| `proposed` | proposed improvement | nobody does this yet | the document that proposes it |

In the example, "observed" means: observed in the example team's sources (`team/docs/dev-process.md`,
`qa-process.md`, `release-policy.md`). Set `[schema] require_basis = false` in `factory.toml` to make the
label optional; a label that is present must always be one of the three.

## What the tool checks

Grounding is a heuristic. `./check` compares the text of every rule with the lines it cites (numbers and units, code-like tokens,
must/never/only/every/may words, before/after-type ordering words, and how many of its content words the lines contain), and
refuses a rule that does not follow its lines. It finds text that has drifted from its source; it does not prove that a text
is right, and a rule can pass while a careful reader would still disagree. Treat a pass as "no mismatch found", not as review.
Every citation, of every rule and every other item, is parsed by one strict parser: `<source id>:<line>` or `<source id>:<first>-<last>`, naming a declared source. An unknown source, text that is not a citation, or a dangling range such as `ex-qa:11-` fails the build and the check. It must also name lines that exist in the pinned file (a line past the end, or a range written backwards, is a finding).

- `./build` validates the model (cites resolve, ids exist, every gate has a pass and a non-pass outcome,
  every scripted gate lists its exit codes, every rule has a title, a role or a reason, and an enforcement kind)
  and writes `out/` the same way every time.
- `./check` compares recorded hashes with the live documents (exit 0 clean, 1 drift, 2 could not check; 2 is never
  clean), reports undeclared and missing ignored files, checks every cite range against the pinned bytes and runs the grounding
  heuristic above. A source path must be relative and stay inside its root: an absolute path, `..` or a symlink that leaves the
  root is refused. A folder that cannot be listed makes the result "could not check".
- `./publish` rebuilds in a temporary copy, refuses if `out/` differs, runs the tests, runs the check, and only
  then writes `releases/<revision>/` with a certificate of the inputs it read and of the test suite it ran. A test file
  changed while publish runs prevents activation. There is no flag to skip a step.
- `./load <role>` prints a role's text from the current release, with a line saying whether the last check was clean,
  and a line `Job revision: <revision>`. Exit 0 served, 2 unknown role, 3 no valid release.
  `./load --rev <revision> --rules <id>,<id>` (or `--rev <revision> --role <role> --lane <lane>`) prints full rules from that
  exact release and from no other.

## Releases, fallback and rollback

`./publish` writes `releases/<revision>/` and then moves one pointer, `releases/CURRENT`, which names the revision and keeps the
list of every revision that was ever current (the activation history). A release carries a certificate (`RELEASE.json`): the commit
of every git root and the hash of every file the check read, the hash of the test suite that ran, and a binding over all of it
and the manifest. A certificate is written once and never overwritten: publishing the same revision again re-proves the
release and repoints `CURRENT` but leaves its certificate as it is.

- **Fallback.** `./load` serves `CURRENT` after verifying every file against the manifest. If that release fails
  verification, it serves the newest older release from the history that does verify and prints `factory-load: falling back to <revision>`
  on stderr. A release that was never current (a crashed publish) is never served. With no `CURRENT`, an unreadable one, a
  symlinked `releases/` folder or no valid release, `./load` exits 3 and serves nothing.
- **Rollback.** `./publish --rollback <revision>` points `CURRENT` back at a verified release from the history. It never edits a release.
- **Revision-pinned loads.** The first `./load <role>` of a job prints `Job revision: <revision>`. Every later load of that job
  passes `--rev <revision>` and reads only that release, so the parts of one job never mix two releases. If that release is
  missing or corrupt the load exits 3; it does not switch to another release, the job starts again with a fresh `./load`.

## What is a gate here

The engine models gates; it does not run them. A gate in the model is `scripted` (a script returns exit codes), `rule-only` (a
document says it, nothing enforces it) or `habit`; a `bypass` is a path that skips one. `./check` only compares your documents with
the model. In the example, `scripts/qa-gate.sh` records a QA verdict (PASS or FAIL) per build in a records folder and refuses
a second verdict for the same build in that folder; the record is written whole under a temporary name and linked to the
build id, so it is complete or absent. BLOCKED is a separate outcome that a person decides when a run cannot start; the script
does not record it. Whether a build may be released is a policy of the example (`team/docs/release-policy.md`), modelled as
a `rule-only` gate: no script enforces it.

## Gaps of the example

`model/gaps.toml` records what the example's own documents leave open. They are about the example team, not
obligations of the engine or of your team; keep a gap of your own only where your documents leave one open:

- **G1**, no document says what QA does with a hotfix after it shipped.
- **G2**, nothing verifies that the shipped file byte-matches the file QA tested: the release policy requires it, but the release check compares build ids only and the shipped file is chosen by hand.
- **G3**, the example's release policy says who writes the release notes, but not where they are published.

## Layout

```
start-here.md                       Jira Ticket Factory: the file you give Claude Code
loop/ playbook/ roles/ gates/       its loop, stage pages, role pages, review page and proof check
examples/                           its made-up ticket and task page
build check publish load baseline   entry points
factory.toml                        where the roots are, project name, guard lists, schema switches
lib/                                the engine (standard library only)
model/                              your model: roles, lanes, sources, stages, rules, conflicts, gaps
team/                               the example team's documents (replace with a root of your own)
LICENSE                             MIT
tests/                              standalone tests of the engine and of the example
hooks/pre-commit                    shipped, not installed. For a repository that keeps the factory in a `factory/` folder:
                                    copy it to .git/hooks/ and it refuses a commit whose staged out/ is not a clean build
out/  releases/  reports/           generated; out/ is committed, releases/ and reports/ are local
```
