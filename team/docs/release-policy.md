# Release policy (example team)

Except for a hotfix (see the dev process), a build is released only if QA recorded a PASS for that exact build, or the lead waived its failing case in writing (see Waivers).
The release check compares the build id with the QA record.
The developer ships the checked build to production.
A build other than a hotfix with neither a PASS record nor a written waiver is refused and nothing is shipped.

## Reviews

The case list needs two reviewers before the run.

## Uploads

The file that is shipped must be the file QA tested.
The shipped file is chosen by hand today; nothing compares its bytes with the tested file.

## Release notes

The developer who ships a build writes its release notes.
Where the notes are published is not written down yet.

## Waivers

Only the lead may waive a failing case. This line wins over any other document.
A waived build is released on the written waiver, which the release check reads together with the QA record of that build; it covers one release.
