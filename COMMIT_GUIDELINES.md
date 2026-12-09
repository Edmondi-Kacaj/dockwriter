# Commit guidelines

dockwriter uses [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/).
The history is the first thing a contributor reads after the README, and the
changelog is written from it, so each commit should say what changed and why
in a way someone can understand a year from now.

## Format

```text
<type>(<scope>): <summary>

<body: what and why, wrapped at 72 characters>

<footer: issue references, BREAKING CHANGE>
```

Example:

```text
fix(compose): don't add a second service for a marked package

A service with x-dockwriter-package already runs that package's image.
With the default package list, dockwriter also added a service named
after the package, so the stack started the image twice.

Fixes #42
```

## Summary line

- At most 72 characters, ideally under 60.
- Imperative mood, as if finishing "This commit will ...": `add`, `fix`,
  `remove`, not `added` or `adds`.
- Lower case after the colon, no full stop at the end.
- Say what the user or developer gets, not which file changed:
  `feat(docker): build with plain docker build` rather than
  `feat: update builders.py`.

## Types

| Type | Use it for | In the changelog |
|---|---|---|
| `feat` | a new feature or config option users can see | Added |
| `fix` | a bug fix users can notice | Fixed |
| `docs` | documentation only (`docs/`, README, docstrings) | no |
| `test` | adding or fixing tests only | no |
| `refactor` | code change that neither fixes a bug nor adds a feature | no |
| `perf` | faster or uses less memory, same behaviour | Changed |
| `build` | packaging, dependencies, `pyproject.toml`, `uv.lock` | no |
| `ci` | GitHub Actions workflows, dependabot | no |
| `chore` | anything else that doesn't touch the shipped code | no |
| `revert` | reverting an earlier commit (`revert: <its summary>`) | depends |

## Scopes

Optional, but use one when the change is about one part. Scopes follow the
source layout:

`core`, `config`, `engine`, `cli`, `api`, `plugins`, `hooks`, `templates`,
`docker`, `registry`, `compose`, `python`, `bundle`, `shell`, `workspace`,
`examples`, `docs`.

Leave the scope out when a change touches many parts at once.

## Body

- Explain **why** the change was needed and **what** it does differently.
  The diff already shows how.
- Mention behaviour that users will notice, config that changed, and anything
  surprising a reviewer should look at.
- Wrap at 72 characters. Bullet lists are fine.

## Footer

- `Fixes #12` or `Refs #12` to link issues.
- Breaking changes: add `!` after the type (`feat(config)!: ...`) **and** a
  footer that says what to change:

  ```text
  BREAKING CHANGE: [tool.dockwriter.python_package] is now
  [tool.dockwriter.python]. Rename the section.
  ```

  Before 1.0, breaking changes bump the minor version (0.1 → 0.2).
- No `Co-authored-by`, `Signed-off-by` or tool-generated trailers unless the
  maintainer asks for them.

## What goes in one commit

- One logical change per commit: a feature with its tests and docs is one
  commit; an unrelated fix found on the way is another.
- Every commit should pass `uv run pytest`, `uv run ruff check .` and
  `uv run mypy`, so `git bisect` works.
- Don't mix formatting-only changes with real changes.
- Never commit secrets, `.env` files, `target/`, `dist/`, `.venv/` or caches.

## Pull requests

Pull requests are squash-merged, so the PR title becomes the commit summary
and must follow the same format. Keep the commits inside the PR readable too;
reviewers read them.

## Changelog

User-visible changes (`feat`, `fix`, `perf`, breaking changes) also get a
line in `CHANGELOG.md` under **Unreleased**, in plain words for users. The
commit message is for developers; the changelog is for people upgrading.
