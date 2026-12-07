# postgres-repro-cases

Runnable reproductions of behaviour I reported or changed upstream in open-source PostgreSQL client libraries. Each case is one script and one command. You run it against a version before the change and a version after it, and you see the difference yourself. It is for anyone who searched for an error message, wants to know if they hit the same thing, and wants to know which version changed it. Every case links to the upstream pull request. Where that pull request is still open, the case is a proposal, not an accepted bug.

## Cases

| Symptom | Library | Upstream | Status (checked 2026-12-07) |
|---|---|---|---|
| [`sql.begin()` or `sql.reserve()` waiting for a connection cannot be cancelled](cases/cancel-waiting-begin/) | postgres.js | [#1345](https://github.com/porsager/postgres/pull/1345), issue [#1322](https://github.com/porsager/postgres/issues/1322) | Merged 2026-11-23. Released in 4.2.0, listed under New in its changelog. |
| [`unlisten()` rejects with `ECONNREFUSED` while the server is unreachable](cases/unlisten-server-unreachable/) | postgres.js | [#1359](https://github.com/porsager/postgres/pull/1359) | Merged 2026-11-29, then rewritten by the maintainer in a follow-up commit. Released in 4.2.0, listed under Fixed in its changelog. |

All the pull requests listed here are mine. #1345 answers issue [#1322](https://github.com/porsager/postgres/issues/1322), which was reported by someone else with their own reproduction and analysis. The postgres.js maintainer merged #1345 and #1359 and rewrote the fix for #1359 himself.

## How to run

```sh
export PGPORT=5432                        # required. Your PostgreSQL's port. No default.
# optional: PGHOST (127.0.0.1), PGUSER (postgres), PGDATABASE (postgres), PGPASSWORD
./run.sh <case> <postgres.js version or git ref>
./run.sh cancel-waiting-begin 4.1.1       # npm version
./run.sh cancel-waiting-begin 18c462947be677b721fdef222479cdef0d7b690d   # a commit of porsager/postgres
```

`run.sh` installs the version you name into `cases/<case>/versions/<version>/`, so two versions can sit side by side. It prints a result line, `REPRODUCED` or `not reproduced`.

Exit code: **0 = not reproduced, 1 = reproduced, 2 = it could not run** (bad arguments, install failed, cannot connect to the server, timeout, unexpected error). It refuses to run if `PGPORT` is unset or not a number, so it never lands on a server you did not choose. Use a commit SHA for a git ref, not a branch name: a ref is installed once and not refreshed.

Requirements:

- bash, Node.js and npm, and git for git refs. Tested on Node v26.3.0 only. Windows is not supported.
- A PostgreSQL server you can reach. Set `PGPORT`. Tested on PostgreSQL 16 only; other versions are not tested. No Docker setup is included.
- `PGUSER` defaults to `postgres`. A Homebrew or Postgres.app server usually has no such role: set `PGUSER` to your own user. `PGPASSWORD` is read if your server needs one.
- Network access to npm, and to GitHub for git refs. Installs run with `--ignore-scripts`.

What a run does to your server: it connects to `PGHOST:PGPORT` as `PGUSER` and the database `PGDATABASE`, and sends only `begin`, `select`, `listen` and `unlisten`. It creates no roles, tables or settings, and never stops or reconfigures the server. The cases that need the server to become unreachable put a pass-through TCP proxy inside the script and close it. Each script has a hard timeout and always exits.

Each case folder has `expected/`, the output captured on 2026-12-07 for each version run.

## Scope and limits

- Two cases so far, both in postgres.js (npm package `postgres`). No other library yet.
- Tested on one machine: macOS (arm64), Node v26.3.0, PostgreSQL 16.14.
- A result of `0` or `1` means: on this machine, with this server, this script saw or did not see the behaviour on that version. It does not prove the behaviour is absent in your application, and it does not prove a change is complete. Each script checks one scenario.
- Statuses were read from GitHub on 2026-12-07 and will go stale. The upstream links are the source of truth.
- This repository's history was assembled on 2026-12-07, the day it was published. The upstream work is dated in the linked pull requests.
- The git runs install a commit from porsager/postgres. They print the version in that commit's package.json, which can lag the release.

## License

MIT, see [LICENSE](LICENSE). The files here are my own scripts and text. postgres.js is not included; it is installed from npm or GitHub when you run a case, under its own license. The "Why" section of the cancel case follows the code analysis in the issue's report.

## Credit

Architected and directed by Joshua Vivo (Shadow Vivo LLC), built with AI assistance (Claude). The design and the judgment are mine.

## Found something wrong here?

Open an issue at https://github.com/joshuavivo/postgres-repro-cases/issues. Cases are added by the author; corrections are welcome as issues.
