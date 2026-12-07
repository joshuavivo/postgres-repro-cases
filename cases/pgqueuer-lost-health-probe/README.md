# pgqueuer: the listener health check stops after one unanswered probe (FailingListenerError)

Library: [pgqueuer](https://pypi.org/project/pgqueuer/) (PyPI package `pgqueuer`, `janbjorge/pgqueuer`). Case slug: `pgqueuer-lost-health-probe`.

## What you see

A pgqueuer `QueueManager` probes its own LISTEN connection about every 10 seconds. It sends a NOTIFY and waits for it to come back. On the versions listed below, one probe that gets no answer within the interval raises `FailingListenerError`, and the task that does the probing ends. With `shutdown_on_listener_failure=True` the whole `run()` then stops with that error. It reproduces on 1.0.0 to 2.1.0. It does not reproduce on 2.2.0 and later, where the check retries and reports a dead listener after three unanswered probes in a row. This script forces the unanswered probe with a proxy; see What is forced. The issue measured it the same way ("drop only the first probe's NOTIFY").

```python
qm = QueueManager(Queries(PsycopgDriver(conn)))
await qm.run(shutdown_on_listener_failure=True)
# one probe NOTIFY never arrives -> about 10 s later:
# FailingListenerError, run() has stopped
```

## Run it

Requirements are in the [root README](../../README.md). Use a throwaway PostgreSQL you can reach and set `PGPORT`.

```sh
export PGPORT=5432   # your server's port; there is no default
export PGUSER=you    # a role that may create a database
./run.sh pgqueuer-lost-health-probe 2.1.0   # exit code 1: REPRODUCED, takes about 15 s
./run.sh pgqueuer-lost-health-probe 2.2.0   # exit code 0: not reproduced, takes about 30 s
```

Exit codes: 0 = not reproduced, 1 = REPRODUCED, 2 = could not run (no connection, wrong role, no right to create a database, install failed, timeout, any error).

What a run does to your server, exactly:

1. It connects as `PGUSER` to `PGDATABASE` and runs `select 1`.
2. It runs `CREATE DATABASE pgq_repro_<10 random hex digits>`. This needs the `CREATEDB` right or a superuser. Without it the run stops with exit code 2.
3. In that new database only, it installs pgqueuer's schema (tables, types, functions and a trigger), starts a worker, and runs LISTEN, NOTIFY and pgqueuer's own queries.
4. It runs `DROP DATABASE ... WITH (FORCE)` on that database when it ends, including after an error, a timeout, Ctrl-C, a plain `kill` (SIGTERM) or a closed terminal (SIGHUP); those exit with code 2. If the process is killed with `kill -9`, or the 120 second backstop fires, the database stays: drop `pgq_repro_*` by hand.

It creates no roles and never stops or reconfigures the server. Your own databases are only touched by the `select 1` and the create and drop.

What is forced: an in-process TCP proxy sits between the worker and PostgreSQL and drops the first NOTIFY message the server sends to the worker. That is the first health probe's NOTIFY. It stands in for one NOTIFY that is lost or arrives too late. Everything else is forwarded unchanged, and the real server is not touched. The proxy does the same thing on every version, and the output prints how many NOTIFYs it dropped. The code path does not depend on the proxy: on the older versions any single probe with no answer within 10 seconds ends the check. How often that happens on a real server is not claimed here. The proxy only makes it happen once, on demand. The script prints REPRODUCED only if the proxy dropped exactly one NOTIFY and exactly one probe timed out; otherwise it exits 2. The script runs the real `QueueManager.run()` with its default 10 second interval and watches for up to 28 seconds.

Captured on 2026-12-07 with PostgreSQL 16.14, psycopg 3.3.9 and Python 3.14.6 (macOS, arm64). Files in [`expected/`](expected/). The last line, `exit code: N`, is the shell exit code added when the output was saved; `run.sh` does not print it.

pgqueuer 2.1.0 ([`expected/pypi-2.1.0.txt`](expected/pypi-2.1.0.txt)):

```
case: pgqueuer-lost-health-probe | pgqueuer: 2.1.0 (pgqueuer==2.1.0)
pgqueuer 2.1.0, psycopg 3.3.9, Python 3.14.6
NOTIFYs dropped by the proxy: 1
health probes answered: 0, timed out: 1
worker, watched for up to 28 s: run() stopped with FailingListenerError
REPRODUCED
exit code: 1
```

pgqueuer 2.2.0 ([`expected/pypi-2.2.0.txt`](expected/pypi-2.2.0.txt)):

```
case: pgqueuer-lost-health-probe | pgqueuer: 2.2.0 (pgqueuer==2.2.0)
pgqueuer 2.2.0, psycopg 3.3.9, Python 3.14.6
NOTIFYs dropped by the proxy: 1
health probes answered: 2, timed out: 1
worker, watched for up to 28 s: still running
not reproduced
exit code: 0
```

Every version I ran for this page, 3 times each in the final check:

| pgqueuer | result |
|---|---|
| 1.0.0, 1.6.0, 2.0.0, 2.1.0 | REPRODUCED |
| 2.2.0, 2.3.1 | not reproduced |
| git `c13529c` (parent of my pull request) | REPRODUCED |
| git `9301771` (my pull request as merged) | not reproduced |

Outputs are in `expected/` as `pypi-<version>.txt` and `git-<sha>.txt`. The git runs report "pgqueuer: 2.1.0" for both commits because the version string comes from the packaging metadata, not from the commit. I did not run other versions. This script does not run on 0.24.3, 0.25.3 and 0.26.3 (it stops with exit code 2 because the API differs) and I did not look at other 0.x versions. Only the driver is pinned; pgqueuer's other dependencies resolve to their newest release at install time, so an old version may stop installing later (exit code 2). Without the drop, the same worker keeps running on every version in the table: I checked this with the drop disabled in a private copy, not in the committed script. 2.2.0 also contains #1119, a change to the first probe that is sent before LISTEN, which has the same symptom; the two git commits in the table differ only by my pull request. The behaviour without `shutdown_on_listener_failure` is not covered by this script.

## Why

`_run_periodic_health_check` calls `listener_healthy`, which raises `FailingListenerError` when a probe is not answered in time, and the loop does not retry. At commit `c13529c` it logs the failure and re-raises on the first miss. In 2.1.0 the error propagates without the log. Either way the first unanswered probe ends the task ([`pgqueuer/core/qm.py#L124-L143`](https://github.com/janbjorge/pgqueuer/blob/c13529c75fd74ba43a1c7eb2db82da6e3975519f/pgqueuer/core/qm.py#L124-L143)).

Permalink is at commit `c13529c`, the parent of my pull request.

## Upstream

- Issue: [janbjorge/pgqueuer#1120](https://github.com/janbjorge/pgqueuer/issues/1120), "Health check stops for good after one lost probe". Reported by the maintainer, labelled `bug`, closed 2026-11-27. State checked 2026-12-07 with `gh api`.
- Pull request: [janbjorge/pgqueuer#1165](https://github.com/janbjorge/pgqueuer/pull/1165) (mine), merged 2026-11-27 as commit `9301771`. Released in 2.2.0 (PyPI, 2026-11-27). 2.1.0 and earlier do not have it. The 2.2.0 release notes list it under Changed, not Fixed: "The listener health check reports a dead listener after three unanswered probes in a row, about 30 s, instead of after one (#1120)."
- Who changed what: my pull request counts misses in a row and raises only after `max_misses` (default 3), so a failure shows after about three intervals instead of one. The maintainer merged it as one commit, and the added and removed lines of that commit are identical to my pull request's diff.
