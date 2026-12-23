# postgres-repro-cases

**Problems I helped fix in open-source Postgres libraries. Run each one yourself.**

![The same script runs on two versions of postgres.js. On 4.1.1 a waiting job cannot be cancelled. On 4.2.0 it can.](docs/demo.gif)

*Real output of two runs, trimmed and slowed down. Drawings and captions added.*

| What went wrong | Library | Fixed in |
|---|---|---|
| [A waiting job could not be cancelled](cases/cancel-waiting-begin/) | postgres.js | 4.2.0 |
| [`unlisten()` failed while the server was down](cases/unlisten-server-unreachable/) | postgres.js | 4.2.0 |
| [A health check gave up after one lost reply](cases/pgqueuer-lost-health-probe/) | pgqueuer | 2.2.0 |
| [A new listener could miss every message](cases/pgqueuer-listener-add-race/) | pgqueuer | 2.3.0 |
| [A batch query failed or never finished](cases/batch-file-nested-or-repeated/) | postgres.js | 4.3.0 |

[The full list](#cases) has the pull requests, and says who reported and who fixed what.

## Try it

```sh
git clone https://github.com/joshuavivo/postgres-repro-cases.git
cd postgres-repro-cases
export PGPORT=5432                        # your server's port
export PGUSER=$(whoami)                   # Homebrew or Postgres.app; otherwise leave this out
./run.sh cancel-waiting-begin 4.1.1       # before
./run.sh cancel-waiting-begin 4.2.0       # after
```

Needs Node.js, npm and a PostgreSQL server you can test against. [How to run](#how-to-run) says what a run does to your server.

## More detail

Click a line to open it.

<details>
<summary><a name="cases"></a><b>Cases</b></summary>

| Symptom | Library | Upstream | Status (checked 2026-12-23) |
|---|---|---|---|
| [`sql.begin()` or `sql.reserve()` waiting for a connection cannot be cancelled](cases/cancel-waiting-begin/) | postgres.js | [#1345](https://github.com/porsager/postgres/pull/1345), issue [#1322](https://github.com/porsager/postgres/issues/1322) | Merged 2026-11-23. Released in 4.2.0, listed under New in its changelog. |
| [`unlisten()` rejects with `ECONNREFUSED` while the server is unreachable](cases/unlisten-server-unreachable/) | postgres.js | [#1359](https://github.com/porsager/postgres/pull/1359) | Merged 2026-11-29, then rewritten by the maintainer in a follow-up commit. Released in 4.2.0, listed under Fixed in its changelog. |
| [The listener health check stops after one unanswered probe (`FailingListenerError`)](cases/pgqueuer-lost-health-probe/) | pgqueuer | [#1165](https://github.com/janbjorge/pgqueuer/pull/1165), issue [#1120](https://github.com/janbjorge/pgqueuer/issues/1120) | Merged 2026-11-27. Released in 2.2.0, listed under Changed in its release notes. The issue is labelled `bug`. |
| [A callback added with `add_listener` while another add or remove is running never receives NOTIFY (`PsycopgDriver`)](cases/pgqueuer-listener-add-race/) | pgqueuer | [#1225](https://github.com/janbjorge/pgqueuer/pull/1225), issue [#1224](https://github.com/janbjorge/pgqueuer/issues/1224) | Merged 2026-11-30. Released in 2.3.0, listed under Highlights in its release notes. |
| [`sql.batch` fails with `42601` for a `sql.file` query or a nested batch, and never settles for a query listed twice](cases/batch-file-nested-or-repeated/) | postgres.js | [#1386](https://github.com/porsager/postgres/pull/1386) | Merged 2026-12-08. Released in 4.3.0, listed under Fixed in its changelog. |

All the pull requests listed here are mine. #1345 answers issue [#1322](https://github.com/porsager/postgres/issues/1322), which was reported by someone else with their own reproduction and analysis. The postgres.js maintainer merged #1345, #1359 and #1386 and rewrote the fix for #1359 himself. I opened issue #1224 myself. Issue #1120 was reported by the pgqueuer maintainer, who merged #1165 and #1225 as I wrote them.

</details>

<details>
<summary><a name="background"></a><b>Background</b></summary>

Runnable reproductions of behaviour I reported or changed upstream in open-source PostgreSQL libraries. Each case is one script and one command. You run it against a version before the change and a version after it, and you see the difference yourself. It is for anyone who searched for an error message, wants to know if they hit the same thing, and wants to know which version changed it. Every case links to the upstream pull request. Where that pull request is still open, the case is a proposal, not an accepted bug.

</details>

<details>
<summary><a name="how-to-run"></a><b>How to run</b></summary>

```sh
export PGPORT=5432                        # required. Your PostgreSQL's port. No default.
# optional: PGHOST (127.0.0.1), PGUSER (postgres), PGDATABASE (postgres), PGPASSWORD
# optional: PYTHON (python3), for the pgqueuer cases
./run.sh <case> <library version or git ref>
./run.sh cancel-waiting-begin 4.1.1       # npm version of postgres.js
./run.sh cancel-waiting-begin 18c462947be677b721fdef222479cdef0d7b690d   # a commit of porsager/postgres
./run.sh pgqueuer-listener-add-race 2.2.0 # PyPI version of pgqueuer
./run.sh pgqueuer-listener-add-race 98ab15bc46516e9b43cdb4e4bb66667a97c206b1   # a commit of janbjorge/pgqueuer
```

`run.sh` installs the version you name into `cases/<case>/versions/<version>/`, so two versions can sit side by side. A case with `repro.mjs` runs on Node; a case with `repro.py` runs on Python in a virtualenv of its own, with the driver pinned in the case's `requirements.txt`. It prints a result line, `REPRODUCED` or `not reproduced`.

Exit code: **0 = not reproduced, 1 = reproduced, 2 = it could not run** (bad arguments, install failed, cannot connect to the server, wrong role, no right to create a database, timeout, unexpected error). It refuses to run if `PGPORT` is unset or not a number, so it never lands on a server you did not choose. Use a commit SHA for a git ref, not a branch name: a ref is installed once and not refreshed.

Requirements:

- bash, and git for git refs. Windows is not supported.
- For the postgres.js cases: Node.js and npm. Tested on Node 26 only (v26.3.0 by hand, the current 26 release in CI).
- For the pgqueuer cases: `python3` with `venv` and pip. Tested on Python 3.14 only (3.14.6 by hand, the current 3.14 release in CI); on an older `python3`, such as the one that comes with a Mac, the runner prints a note that the result is untested, and the install may fail. Set `PYTHON=python3.14` to choose another. The driver is pinned to the version I tested: `psycopg[binary]==3.3.9`. pgqueuer's other dependencies are not pinned. PyPI versions are installed as wheels only.
- A PostgreSQL server you can reach. Set `PGPORT`. Tested on PostgreSQL 16 only; other versions are not tested. No Docker setup is included.
- `PGUSER` defaults to `postgres`. A Homebrew or Postgres.app server usually has no such role: set `PGUSER` to your own user. `PGPASSWORD` is read if your server needs one.
- Network access to npm and PyPI, and to GitHub for git refs. npm installs run with `--ignore-scripts`. A pgqueuer git ref is built by pip from source, which runs that repository's build backend.

What a run does to your server: it connects to `PGHOST:PGPORT` as `PGUSER` and the database `PGDATABASE`. The postgres.js cases send only `begin`, `select`, `listen` and `unlisten`; on the versions before its change, `batch-file-nested-or-repeated` also sends the text `undefined`, which the server rejects with a syntax error. That case also writes a one-line `.sql` file to a new folder in your temporary directory and removes it. `pgqueuer-listener-add-race` sends `select 1`, `LISTEN`, `UNLISTEN` and `pg_notify()` on channels with a unique name. `pgqueuer-lost-health-probe` is the one case that creates something: it runs `CREATE DATABASE pgq_repro_<random>` (needs the `CREATEDB` right), installs pgqueuer's schema in that database only, and drops the database at the end, also after an error or a timeout. If the process is killed with `kill -9`, or the 120 second backstop fires, the database stays: drop `pgq_repro_*` by hand. Ctrl-C, a plain `kill` and a closed terminal drop it and exit with code 2. No case creates roles or changes settings, and none stops or reconfigures the server. The cases that need a lost message or an unreachable server put a pass-through TCP proxy inside the script; the case page says what the proxy does. Each script has a hard timeout and always exits.

Each case folder has `expected/`, the output captured for each version run: on 2026-12-07, and on 2026-12-08 for `batch-file-nested-or-repeated`.

</details>

<details>
<summary><a name="scope-and-limits"></a><b>Scope and limits</b></summary>

- Five cases in two libraries: postgres.js (npm package `postgres`) and pgqueuer (PyPI package `pgqueuer`, used with psycopg). No other library yet.
- Tested by hand on one machine: macOS (arm64), Node v26.3.0, Python 3.14.6, PostgreSQL 16.14. The `expected/` files come from that machine.
- CI runs each case on Linux (GitHub's `ubuntu-latest`, Node 26, Python 3.14, the `postgres:16` image) on every pull request and every push to `main`; it can also be started by hand. For each case it runs one version before the upstream change and one after it, and fails unless the first exits 1 and the second exits 0. The pairs are in [`.github/workflows/cases.yml`](.github/workflows/cases.yml). It does not run the other versions in `expected/` and it does not run git refs.
- A result of `0` or `1` means: on this machine, with this server, this script saw or did not see the behaviour on that version. It does not prove the behaviour is absent in your application, and it does not prove a change is complete. Each script checks one scenario, except `batch-file-nested-or-repeated`, which checks three inputs to `sql.batch` and reports reproduced if any of them shows the old behaviour.
- Statuses were read from GitHub on 2026-12-23 and will go stale. The upstream links are the source of truth.
- This repository's history was assembled on 2026-12-07, the day it was published. The upstream work is dated in the linked pull requests.
- The git runs install a commit from porsager/postgres or janbjorge/pgqueuer. They print the version the package reports for that commit, which can lag the release.
- `pgqueuer-lost-health-probe` forces one lost NOTIFY with a proxy, and `pgqueuer-listener-add-race` starts two calls together; each page says exactly what is forced.

</details>

<details>
<summary><a name="license"></a><b>License</b></summary>

MIT, see [LICENSE](LICENSE). The files here are my own scripts and text. postgres.js is not included; it is installed from npm or GitHub when you run a case, under its own license. The "Why" section of the cancel case follows the code analysis in the issue's report. pgqueuer is installed from PyPI or GitHub when you run a case, under its own license.

</details>

<details>
<summary><a name="found-something-wrong-here"></a><b>Found something wrong here?</b></summary>

Open an issue at https://github.com/joshuavivo/postgres-repro-cases/issues. Cases are added by the author; corrections are welcome as issues.

</details>

## Credit

Architected and directed by Joshua Vivo (Shadow Vivo LLC), built with AI assistance (Claude). The design and the judgment are mine.

If you want your own system checked for this kind of failure, my Postgres and payments reliability review is described at https://shadowvivo.com/reliability-review/.
