# Releasing

Marsad follows [Semantic Versioning](https://semver.org/) and keeps a
[changelog](../CHANGELOG.md) in the Keep a Changelog format. Releases are cut from `main`.

## Before the release

1. CI is green on `main` (lint, unit tests on Python 3.11 to 3.13, database and end to end
   tests, Docker image).
2. Everything the version promises is merged. For v0.1.0 (end of block 1):
   - the pass validation has run and its results are in `validation/` (OP-38), linked from
     the README and the [technical note](technical-note.md), whatever the verdict;
   - the public demo is reachable and its link is in the README (OP-40);
   - the open points at the top of the [release notes](release-notes/v0.1.0.md) are settled;
   - the installation check of [install-check.md](install-check.md) is up to date.
3. No open issue labelled as a blocker for the version.

## One-time setup for PyPI

The `Release` workflow (`.github/workflows/release.yml`) publishes with
[trusted publishing](https://docs.pypi.org/trusted-publishers/): no API token is stored.
Once, before the first release:

1. On PyPI, *Your account > Publishing > Add a new pending publisher*: project name
   `marsad`, owner `Fizioh`, repository `marsad`, workflow `release.yml`, environment
   `pypi`.
2. On GitHub, *Settings > Environments > New environment* named `pypi` (optionally with
   a required reviewer, so that every upload is approved by hand).

## Cut the release

1. On a branch `chore/release-x.y.z`:
   - set `__version__` in `src/marsad/__init__.py`, and check the versions in `server.json`;
   - in `CHANGELOG.md`, rename `[Unreleased]` to `[x.y.z] - YYYY-MM-DD`, add an empty
     `[Unreleased]` section above it and the comparison links at the bottom.
2. Open a pull request titled `chore(release): x.y.z`, wait for CI, squash merge.
3. Tag the merge commit and push the tag:

   ```bash
   git switch main && git pull
   git tag -a vx.y.z -m "Marsad x.y.z"
   git push origin vx.y.z
   ```

   The `Release` workflow checks that the tag matches `__version__`, builds, and uploads
   to PyPI. Then check `uvx marsad --help` from a clean machine.
   The same tag starts the `Deploy` workflow, which publishes the `marsad-mcp` and
   `marsad-web` images to GHCR. It does not update a server: run `Deploy` by hand with the
   version for that ([deploy.md](deploy.md)).
4. Once the package is on PyPI, run the `MCP registry` workflow on the tag to list the
   version in the official registry ([distribution.md](distribution.md)). A published
   version cannot be changed there.
5. Create the GitHub release from the tag, with `docs/release-notes/vx.y.z.md` as notes
   (or the changelog section of the version) and the link to the validation results.

## After the release

- Check that the README badges and links point to the new version.
- Announce it where the release plan says (see the distribution tickets).
