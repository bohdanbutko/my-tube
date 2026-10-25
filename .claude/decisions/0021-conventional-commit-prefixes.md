# 0021. Conventional commit prefixes

**Status:** accepted · **Date:** 2026-10-05

## Context

A consistent commit history makes the log readable, the changes easy to find, and release notes easy to derive later. The author already keeps a short convention: [Git Conventional Commit Prefixes](https://github.com/bohdanbutko/git-conventional-commit-prefixes).

## Options

- Free-form messages.
- Conventional commits with the author's prefix set.
- Conventional commits with a stricter tool (commitlint and hooks) enforcing the format.

## Decision

Commit messages follow the author's convention: `type(optional-scope): short imperative message`.

- Types: `feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `build`, `ci`, `perf`, `style`, `revert`.
- The subject is lowercase, imperative, and has no trailing period.
- The scope is optional; when used, it is the service or area name (`auth`, `common`, `bruno`).
- A breaking change adds `!` after the type or scope, optionally with a `BREAKING CHANGE:` footer.
- A short body is allowed for what does not fit in the subject.
- No `Co-Authored-By` or similar trailers, and no tool attribution lines.

## Consequences

- Commits are split by purpose, so each one fits a single type.
- The ban on trailers and attribution lines repeats the author's personal rule (`~/.claude/CLAUDE.md`) on purpose: the repository keeps it for CI and for other contributors.
- Nothing enforces the format yet; a commit-message check can be added to CI later (E1-S8) if it proves necessary.
