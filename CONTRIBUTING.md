# Contributing to Marsad

Thanks for your interest in Marsad. This guide explains how to propose a change.

## Before you start

- For anything larger than a typo, open an issue first so we can agree on the approach.
- Keep each pull request focused on one change.
- Be kind and constructive in issues and reviews.
- If you work with a coding agent, point it at [AGENTS.md](AGENTS.md): it sums up the
  commands, layout and rules of this guide.

## Workflow

1. Fork the repository and create a branch from `main`, named after the change:
   `feat/next-passes`, `fix/depth-on-land`, `docs/readme-install`.
2. Make your change, with tests when you change behaviour.
3. Run the checks locally (see below).
4. Open a pull request against `main` and describe what changed and why.

How work is split between the maintainer and coding agents, the automated checks and the
AI assistance policy are described in [docs/development-process.md](docs/development-process.md).

`main` must always pass CI. Pull requests are merged with squash, so the pull request title
must itself follow the commit convention below.

## Commit messages

Marsad follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/):

```
<type>(<optional scope>): <short summary>

<optional body: what and why, wrapped at 72 characters>

<optional footer: Refs #12, BREAKING CHANGE: ...>
```

Rules:

- Write in English, in the imperative mood: "add", not "added" or "adds".
- Summary in lower case, no final period, 72 characters at most.
- One logical change per commit.
- Reference the related issue in the footer when there is one: `Refs #12` or `Closes #12`.
- Mark breaking changes with `!` after the type (`feat(api)!: ...`) and a
  `BREAKING CHANGE:` footer.

Types:

| Type | Use for |
| --- | --- |
| `feat` | a new feature for users |
| `fix` | a bug fix |
| `docs` | documentation only |
| `test` | adding or fixing tests |
| `refactor` | code change that neither fixes a bug nor adds a feature |
| `perf` | performance improvement |
| `build` | packaging, dependencies, Docker |
| `ci` | continuous integration |
| `chore` | maintenance that fits none of the above |

Suggested scopes: `passes`, `orbits`, `bathymetry`, `zones`, `mcp`, `db`, `api`, `web`, `data`.

Examples:

```
feat(passes): compute sentinel-2 passes over a polygon
fix(bathymetry): return null depth for points on land
docs: describe the demonstration area
build(db): add postgis to docker compose
```

## Running the checks locally

Set up the environment as described in the README, then:

```bash
pre-commit install           # once: runs ruff and the commit message check
docker compose up -d --wait  # for the database tests
ruff check .
ruff format --check .
mypy
pytest
```

CI runs the same checks on every push and pull request.

## Dependencies

No bot opens dependency pull requests, so that every commit on `main` keeps a human
author. Once a month, the Dependency watch workflow lists known vulnerabilities and
outdated packages in the issue "Dependency report"; updates are then made by hand, in
`build(deps): ...` pull requests. Security fixes do not wait for the report.

## Data

- Never commit downloaded datasets. Scripts download them into `data/`, which is ignored.
- Any new data source must come with its licence and required attribution in
  `DATA_LICENSES.md`.

## Secrets

Never commit credentials. Local settings go in `.env`, which is ignored; document new
variables in `.env.example`.

## Licence

By contributing, you agree that your contributions are released under the
[Apache License 2.0](LICENSE).
