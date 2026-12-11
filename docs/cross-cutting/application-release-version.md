# Application Release Version

`pyproject.toml` owns the application version. Stable releases use
`YYYY.M.D.N`, where the date is the UTC release date and `N` starts at one for
releases on that date. The CLI, OpenAPI, version-info API, and release update
check use the same value and ordering contract. `package.json` keeps the pinned
package manager but does not define an application version.

## Version Bump

`uv.lock` records the project's own version, so a bump of `pyproject.toml`
without the matching lock update leaves the lock stale and locked installs
fail. Change both in the same release commit: edit the version, run `uv lock`,
and commit `pyproject.toml` and `uv.lock` together before tagging.

## Release Tags and GitHub Releases

The administrator update check reads the latest GitHub Release and parses its
`tag_name` with the same canonical version parser as the application version.
This makes the release tag part of the version contract.

- The tag name equals the `pyproject.toml` version exactly. A `v` prefix, zero
  padded month, day, or sequence, or any other decoration is not a valid
  version, so the update check reports the source as unavailable instead of
  failing loudly.
- Each stable release is a published GitHub Release for that tag. Drafts and
  prereleases are ignored by the update check.
- The update check follows the release GitHub marks as latest, which is the most
  recently published stable release, not the highest version. Publish releases
  in version order.
- The release URL must belong to this repository's release pages; releases that
  point elsewhere are ignored.

`lint:repo:release-tag` owns the tag contract. Without arguments it requires
`pyproject.toml` to hold a canonical version; with `--tag` it also requires the
tag to parse canonically and equal that version. The release workflow runs it
with the pushed tag before creating the GitHub Release, so a malformed or
mismatched tag publishes nothing.

## Branching

Releases are cut from commits on `main`. No long-lived release branch is
maintained. If an older version ever needs a backport, create a branch from its
tag at that time and record the decision here.
