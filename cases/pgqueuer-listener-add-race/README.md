# pgqueuer PsycopgDriver: a callback added with add_listener during another add or remove never receives NOTIFY

Library: [pgqueuer](https://pypi.org/project/pgqueuer/) (PyPI package `pgqueuer`, `janbjorge/pgqueuer`). Case slug: `pgqueuer-listener-add-race`.

## What you see

You register two callbacks for the same new channel on a `PsycopgDriver` at the same time, for example with `asyncio.gather`. Both calls return without an error. Then another connection sends a NOTIFY, and only one callback gets it. The other is registered but silent. A second form: you add a callback while the channel's last callback is being removed. The add succeeds, but the `UNLISTEN` from the removal arrives after the add's `LISTEN`, so the new callback never hears the channel. It reproduces on every version I ran up to 2.2.0. It does not reproduce on 2.3.0 and later.

```python
await asyncio.gather(
    driver.add_listener("chan", lambda p: got["cb1"].append(p)),
    driver.add_listener("chan", lambda p: got["cb2"].append(p)),
)
# pg_notify('chan', 'hello') from another connection:
# on the versions below, one of got["cb1"], got["cb2"] stays empty
```

This script covers the driver-level behaviour only. It does not run two `QueueManager`s on one driver, and the issue notes that sharing a driver is not documented. A single manager and `PgQueuer.run` do not add listeners concurrently.

## Run it

Requirements are in the [root README](../../README.md). Use a PostgreSQL you can reach and set `PGPORT`.

```sh
export PGPORT=5432   # your server's port; there is no default
export PGUSER=you    # any role that can connect
./run.sh pgqueuer-listener-add-race 2.2.0   # exit code 1: REPRODUCED
./run.sh pgqueuer-listener-add-race 2.3.1   # exit code 0: not reproduced
```

Exit codes: 0 = not reproduced, 1 = REPRODUCED, 2 = could not run (no connection, wrong role, install failed, timeout, any error).

What a run does to your server, exactly: it connects as `PGUSER` to `PGDATABASE`, runs `select 1`, then opens three more connections and runs only `LISTEN`, `UNLISTEN` and `select pg_notify(...)` on channels named `repro_add_<random>` and `repro_rm_<random>`. It needs no right beyond connecting. It creates no database, role or table, and never stops or reconfigures the server.

What is forced: both `add_listener` calls are started together with `asyncio.gather` on one driver, and in the second scenario `remove_listener` and `add_listener` are started together. Nothing in the server or the network is slowed or changed. The window is the awaited `LISTEN` between the check and the registration, and it is always open on a real connection. On 2.2.0 it showed in 10 of 10 runs and on 2.3.1 in 0 of 10.

Captured on 2026-12-07 with PostgreSQL 16.14, psycopg 3.3.9 and Python 3.14.6 (macOS, arm64). Files in [`expected/`](expected/). The last line, `exit code: N`, is the shell exit code added when the output was saved; `run.sh` does not print it.

pgqueuer 2.2.0 ([`expected/pypi-2.2.0.txt`](expected/pypi-2.2.0.txt)):

```
case: pgqueuer-listener-add-race | pgqueuer: 2.2.0 (pgqueuer==2.2.0)
pgqueuer 2.2.0, psycopg 3.3.9, Python 3.14.6
two adds at once: callbacks that heard 'hello': 1 of 2
add while last callback is removed: new callback heard 'hello': False
REPRODUCED
exit code: 1
```

pgqueuer 2.3.1 ([`expected/pypi-2.3.1.txt`](expected/pypi-2.3.1.txt)):

```
case: pgqueuer-listener-add-race | pgqueuer: 2.3.1 (pgqueuer==2.3.1)
pgqueuer 2.3.1, psycopg 3.3.9, Python 3.14.6
two adds at once: callbacks that heard 'hello': 2 of 2
add while last callback is removed: new callback heard 'hello': True
not reproduced
exit code: 0
```

Every version I ran for this page, 3 times each in the final check:

| pgqueuer | result |
|---|---|
| 0.19.5, 0.24.3, 0.26.3, 1.0.0, 1.5.0 | REPRODUCED in the first scenario (these have no `remove_listener`, so the second is skipped) |
| 1.6.0, 2.0.0, 2.1.0, 2.2.0 | REPRODUCED in both scenarios |
| 2.3.0, 2.3.1 | not reproduced |
| git `98ab15b` (parent of my pull request) | REPRODUCED |
| git `cb0bf30` (my pull request as merged) | not reproduced |

Outputs are in `expected/` as `pypi-<version>.txt` and `git-<sha>.txt`. The git runs report "pgqueuer: 2.2.0" for both commits because the version string comes from the packaging metadata, not from the commit. I did not run other versions. Only the driver is pinned; pgqueuer's other dependencies resolve to their newest release at install time, so an old version may stop installing later (exit code 2). Which callback is lost differs between runs, so the output prints how many heard the NOTIFY, not which ones.

## Why

Before the change, `add_listener` checks `channel not in self._listeners`, awaits `LISTEN`, and only then sets `self._listeners[channel] = []`. Two concurrent adds both pass the check, and the second replaces the list the first appended to. In `remove_listener` the channel is deleted from the table first, and the watcher cancel and `UNLISTEN` are awaited afterwards, so an add can run in between.

- [`add_listener`, lines 81-94](https://github.com/janbjorge/pgqueuer/blob/98ab15bc46516e9b43cdb4e4bb66667a97c206b1/pgqueuer/adapters/drivers/psycopg.py#L81-L94)
- [`remove_listener`, lines 120-140](https://github.com/janbjorge/pgqueuer/blob/98ab15bc46516e9b43cdb4e4bb66667a97c206b1/pgqueuer/adapters/drivers/psycopg.py#L120-L140)

Permalinks are at commit `98ab15b`, the parent of my pull request.

## Upstream

- Issue: [janbjorge/pgqueuer#1224](https://github.com/janbjorge/pgqueuer/issues/1224), "PsycopgDriver: concurrent add_listener and remove_listener can leave a callback deaf". I opened it, with a reproduction. It has no labels. Closed 2026-11-30. State checked 2026-12-07 with `gh api`.
- Pull request: [janbjorge/pgqueuer#1225](https://github.com/janbjorge/pgqueuer/pull/1225) (mine), "fix(psycopg): serialise add and remove of listeners", merged 2026-11-30 as commit `cb0bf30`. Released in 2.3.0 (PyPI, 2026-12-03). 2.2.0 and earlier do not have it. The 2.3.0 release notes list it under Highlights: "`PsycopgDriver` no longer loses a callback when listeners are added or removed at the same time (#1224)."
- Who changed what: my pull request adds one `asyncio.Lock` to `PsycopgDriver` and holds it for the whole of `add_listener` and `remove_listener`, plus two tests. The maintainer merged it as one commit, and the added and removed lines of that commit are identical to my pull request's diff.
