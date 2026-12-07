# postgres.js: sql.begin() or sql.reserve() waiting for a connection cannot be cancelled (callback still runs, no .cancel())

Library: [postgres](https://www.npmjs.com/package/postgres) (postgres.js). Case slug: `cancel-waiting-begin`.

## What you see

When every connection in the pool is busy, `sql.begin(fn)` and `sql.reserve()` wait in a queue. Before 4.2.0 the promise they returned had no `.cancel()`, so a caller with a deadline could not give up its place. The transaction callback still ran, or the reserved connection was still handed over, once a connection freed up. This is a missing capability, not a crash: on the old versions the script reports "no .cancel() method" and that the callback ran anyway.

```js
const sql = postgres({ max: 1 })
// ...the only connection is busy...
const waiting = sql.begin(async s => { /* runs later, even if the caller gave up */ })
waiting.cancel() // TypeError on 4.1.1 and earlier; rejects with 57014 on 4.2.0
```

## Run it

Requirements are in the [root README](../../README.md). Use a PostgreSQL you can reach and set `PGPORT`.

```sh
export PGPORT=5432   # your server's port; there is no default
./run.sh cancel-waiting-begin 4.1.1   # exit code 1: reproduced
./run.sh cancel-waiting-begin 4.2.0   # exit code 0: not reproduced
```

Exit codes: 0 = not reproduced, 1 = reproduced, 2 = could not run (for example no connection or no such role). The script creates no tables and writes nothing.

Captured on 2026-12-07 with Node v26.3.0 and PostgreSQL 16.14 (macOS, arm64). Files in [`expected/`](expected/). The last line, `exit code: N`, is the shell exit code added when the output was saved; `run.sh` does not print it.

postgres 4.1.1 ([`expected/npm-4.1.1.txt`](expected/npm-4.1.1.txt)):

```
case: cancel-waiting-begin | postgres.js: 4.1.1 (postgres@4.1.1)
begin():   cancel -> no .cancel() method on the promise; after the connection freed: resolved; callback ran: true
reserve(): cancel -> no .cancel() method on the promise; after the connection freed: resolved
REPRODUCED
exit code: 1
```

postgres 4.2.0 ([`expected/npm-4.2.0.txt`](expected/npm-4.2.0.txt)):

```
case: cancel-waiting-begin | postgres.js: 4.2.0 (postgres@4.2.0)
begin():   cancel -> rejected 57014; after the connection freed: rejected 57014; callback ran: false
reserve(): cancel -> rejected 57014; after the connection freed: rejected 57014
not reproduced
exit code: 0
```

Other runs captured: `3.4.9` and `3.4.10` reproduce it (same output as 4.1.1), and the two commits either side of the merge: the parent `cab92fe` reproduces it and the merge commit `18c4629` does not (`expected/git-*.txt`). The git runs report "postgres.js: 4.1.1" because the package version in the repository had not been bumped yet.

## Why

A waiting begin or reserve is a "lease" job in the pool's queue. The job is pushed with no query attached ([`src/pool.js#L688`](https://github.com/porsager/postgres/blob/cab92fe61422cc2b56502c09265aa1450f90d241/src/pool.js#L688)), and cancelling only removes a waiting job whose query matches ([`src/pool.js#L753`](https://github.com/porsager/postgres/blob/cab92fe61422cc2b56502c09265aa1450f90d241/src/pool.js#L753)). `reserve()` and `begin()` call `pool.lease(...)` and return plain promises ([`src/index.js#L184`](https://github.com/porsager/postgres/blob/cab92fe61422cc2b56502c09265aa1450f90d241/src/index.js#L184), [`src/index.js#L220`](https://github.com/porsager/postgres/blob/cab92fe61422cc2b56502c09265aa1450f90d241/src/index.js#L220)), so there was nothing to cancel with and nothing in the queue that cancel could find.

Permalinks are at commit `cab92fe`, the parent of the merge commit.

## Upstream

- Issue: [porsager/postgres#1322](https://github.com/porsager/postgres/issues/1322), closed 2026-11-23. Reported by the issue's author, with a reproduction and the code analysis that the Why section above follows.
- Pull request: [porsager/postgres#1345](https://github.com/porsager/postgres/pull/1345) (mine), merged 2026-11-23 by the maintainer. State checked 2026-12-07 with `gh api`.
- Released in 4.2.0 (npm, 2026-11-29 UTC). 4.1.1 and earlier do not have it, and neither does 3.4.10. The changelog dates 4.2.0 as 30 November; npm published it on 2026-11-29 at 23:14 UTC.
- Upstream lists this under New, not Fixed, in the 4.2.0 changelog.
- Who changed what: my pull request added `.cancel()` and `.signal()` to the promises returned by `begin()` and `reserve()`. It was merged as one commit (same files and line counts as the pull request). It only cancels a lease that is still waiting; once the lease has its connection, cancel does nothing.
