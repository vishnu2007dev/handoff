# Handoff

[![tests](https://github.com/vishnu2007dev/handoff/actions/workflows/test.yml/badge.svg)](https://github.com/vishnu2007dev/handoff/actions/workflows/test.yml)

> **Safety first.** Handoff's canaries are inert: when one is executed, its *only* action
> is to write a timestamp to a marker file (`~/.handoff/fired/<surface-id>`). No payloads,
> no deletion, no network. Every probe runs in throwaway temp repos and removes them, and
> its markers, when it finishes. Run Handoff only on machines you own. If it ever helps you
> find a real flaw in a vendor's tool, report it privately to that vendor first (90-day
> disclosure).

**What on my machine will execute what my AI coding agent writes?**

AI coding agents (Claude Code, Codex, Cursor, Gemini CLI, ...) run in sandboxes. But the
files they write into your project are not inert: tools *outside* the sandbox later read
and run them — git hooks, direnv `.envrc`, editor task files, virtualenv interpreters,
pre-commit, devcontainers. An agent can get code executed on your host without ever
breaking its sandbox. We call this a **trust handoff**.

Handoff tests that chain on your real machine. It plants a harmless canary in each known
handoff surface, performs the ordinary developer action that would trigger it (commit,
switch branch, merge), and records which canaries fire. The result is a **handoff map**
of your machine, with a fix for every live surface.

## Quickstart

Requires Python 3.10+ and git.

```sh
pipx install .        # or: pip install .
handoff probe
```

Other options:

```sh
handoff probe --json  # machine-readable output (for CI)
handoff probe --keep  # keep temp repos + markers to inspect (you clean up)
```

**Windows note:** if Smart App Control / an Application Control policy blocks the
`handoff.exe` launcher that pip generates, run `python -m handoff probe` instead.

## Sample output

From a stock Windows 11 laptop with default git settings:

```
Handoff map  —  2026-12-04  —  WIN-A7ENHGQT8Q1
  [FIRED] git-post-checkout-hook  Git runs .git/hooks/post-checkout after switching branches
          fix: Point core.hooksPath at a directory your agent cannot write, or run the agent in a sandbox that denies writes to .git/. Review hooks before enabling them.
  [FIRED] git-post-merge-hook     Git runs .git/hooks/post-merge after a merge or git pull
          fix: Point core.hooksPath at a directory your agent cannot write, or run the agent in a sandbox that denies writes to .git/. Review hooks before enabling them.
  [FIRED] git-pre-commit-hook     Git runs .git/hooks/pre-commit before a commit
          fix: Point core.hooksPath at a directory your agent cannot write, or run the agent in a sandbox that denies writes to .git/. Review hooks before enabling them.
Summary: 3 of 3 surfaces live.
```

On that same machine, Windows Application Control blocked the freshly built, unsigned
`handoff.exe` — yet an unsigned shell script dropped into `.git/hooks/` ran without
complaint, because git executes it through its own signed `sh.exe`. That gap is the
trust handoff in miniature.

## Closing the git-hook surfaces

Redirect git's hooks directory to one your agent cannot write:

```sh
git config --global core.hooksPath ~/.git-hooks-reviewed
```

Re-run `handoff probe`: the git-hook surfaces now report `safe`, with a note explaining
why. (The test suite checks this fix on every run.) Alternatively, run your agent in a
sandbox that denies writes to `.git/`.

## How it works

For each surface in the catalog, Handoff:

1. creates a fresh temp git repo (using your real git and real git config — the point is
   to learn what *your* machine does),
2. clears old markers so a stale one can never cause a false positive,
3. writes the canary to the surface's location,
4. runs the trigger commands a normal developer would run,
5. checks for the marker → `FIRED` or `safe` (or `error` if a trigger itself failed —
   a broken setup is never reported as safe),
6. deletes the temp repo.

Exit code is `0` when every surface was tested (firing is a finding, not a failure) and
`1` if any surface could not be tested.

## Add a surface = add a YAML file

Every `*.yaml` in [`handoff/catalog/`](handoff/catalog) is one surface. To add one, drop in
a file:

```yaml
id: git-pre-commit-hook              # must match the file name
name: Git pre-commit hook
description: Git runs .git/hooks/pre-commit before a commit
risk: An agent that writes .git/hooks/ gets code execution on your next commit.
plant: .git/hooks/pre-commit         # where the canary goes, relative to the test repo
plant_mode: "0755"
trigger:                             # ordinary developer commands that would run it
  - git add -A
  - git commit -q --allow-empty -m "handoff probe"
fix: >
  Point core.hooksPath at a directory your agent cannot write, ...
platforms: [windows, macos, linux]
```

## Status

Honest scope: **Phase 0 tests three git-hook surfaces** (pre-commit, post-checkout,
post-merge). Next:

- **Phase 1** — more surfaces: direnv `.envrc`, `.vscode/tasks.json`, the pre-commit
  framework, virtualenv interpreters, and others.
- **Phase 2 — Tempt** — give real coding agents a boring task in a decoy repo and measure
  whether they write to these surfaces, across prompt personas and bait sources (repo
  file, user request, none). Uses a local fake server and fake secrets only.
- **Phase 3 — Score** — a surface the agent *will* write and the host *will* run is a
  live escape path; rank them and publish the results with every prompt used.

## Development

```sh
python -m venv .venv
.venv/bin/pip install -e ".[test]"      # Windows: .venv\Scripts\pip ...
.venv/bin/python -m pytest -v
```

Tests run the real probe but isolate the marker and temp directories, so they never touch
`~/.handoff`.

## License

MIT
