# postgres.js: sql.batch fails with `42601 syntax error at or near "undefined"` for a sql.file query or a nested batch, and never settles for a query listed twice

Library: [postgres](https://www.npmjs.com/package/postgres) (postgres.js). Case slug: `batch-file-nested-or-repeated`.

## What you see

Three inputs to `sql.batch` fail in ways that do not point at the cause. Before 4.3.0:

- A `sql.file` query in a batch is sent without its file being read. The batch rejects with `42601 syntax error at or near "undefined"`, although the file holds a valid statement.
- A batch inside a batch fails the same way, with `42601`.
- The same query object listed twice makes the batch never settle. The statements run, but the promise stays pending.

From 4.3.0, `sql.batch` throws before anything is sent: `BATCH_UNSUPPORTED` for a file query or a nested batch, `BATCH_EXECUTED` for a query listed twice.

```js
const sql = postgres({ max: 1 })
sql.batch([sql`select 1 as a`, sql.file('q.sql')])               // rejects 42601 on 4.2.0; throws BATCH_UNSUPPORTED on 4.3.0
sql.batch([sql`select 1 as a`, sql.batch([sql`select 2 as b`])]) // rejects 42601 on 4.2.0; throws BATCH_UNSUPPORTED on 4.3.0
const q = sql`select 1 as a`
sql.batch([q, q])                                                 // never settles on 4.2.0; throws BATCH_EXECUTED on 4.3.0
```

## Run it

Requirements are in the [root README](../../README.md). Use a PostgreSQL you can reach and set `PGPORT`.

```sh
export PGPORT=5432   # your server's port; there is no default
./run.sh batch-file-nested-or-repeated 4.2.0   # exit code 1: reproduced
./run.sh batch-file-nested-or-repeated 4.3.0   # exit code 0: not reproduced
```

Exit codes: 0 = not reproduced, 1 = reproduced, 2 = could not run (for example no connection or no such role, or an outcome that is neither the old behaviour nor the new one). The script creates no tables and writes nothing to the database: the server receives `select` statements and, on the old versions, the text `undefined`, which it rejects. It writes a one-line `.sql` file to a new folder in your temporary directory and removes it. A query listed twice is given 3 seconds to settle; on the old versions the script then reports it as still pending.

Captured on 2026-12-08 with Node v26.3.0 and PostgreSQL 16.14 (macOS, arm64). Files in [`expected/`](expected/). The last line, `exit code: N`, is the shell exit code added when the output was saved; `run.sh` does not print it.

postgres 4.2.0 ([`expected/npm-4.2.0.txt`](expected/npm-4.2.0.txt)):

```
case: batch-file-nested-or-repeated | postgres.js: 4.2.0 (postgres@4.2.0)
sql.file in a batch:      rejected 42601
batch inside a batch:     rejected 42601
same query listed twice:  still pending after 3s
REPRODUCED
exit code: 1
```

postgres 4.3.0 ([`expected/npm-4.3.0.txt`](expected/npm-4.3.0.txt)):

```
case: batch-file-nested-or-repeated | postgres.js: 4.3.0 (postgres@4.3.0)
sql.file in a batch:      threw BATCH_UNSUPPORTED
batch inside a batch:     threw BATCH_UNSUPPORTED
same query listed twice:  threw BATCH_EXECUTED
not reproduced
exit code: 0
```

Other runs captured: `4.1.1` reproduces it (same output as 4.2.0). The pull request was merged as two commits, and three git commits are saved as `expected/git-*.txt`: the parent of the first (`1998fb6`) reproduces all three; the first commit (`4e7a599`) throws `BATCH_UNSUPPORTED` for the file query and the nested batch, but a query listed twice is still pending, so it still reproduces; the second commit (`40c6ddd`) does not reproduce. The git runs report "postgres.js: 4.2.0" because the package version in the repository had not been bumped yet. I did not run 3.x.

## Why

`sql.batch` builds a new query from the parts it was given and does not call each part's own handler. A `sql.file` query reads its file in its handler and only then sets its text ([`src/index.js#L159-L172`](https://github.com/porsager/postgres/blob/1998fb64220f5515a36132eb88650516722c68ef/src/index.js#L159-L172)), so in a batch it is built from no text and the server receives `undefined`; a missing file gives the same `42601` instead of `ENOENT` (checked by hand on 4.2.0; the script does not run it). A nested batch has no text of its own either. The pool builds every part as it is ([`src/pool.js#L127-L148`](https://github.com/porsager/postgres/blob/1998fb64220f5515a36132eb88650516722c68ef/src/pool.js#L127-L148)).

For a query listed twice, `sql.batch` checks every item for `executed` before it marks any of them ([`src/index.js#L140-L151`](https://github.com/porsager/postgres/blob/1998fb64220f5515a36132eb88650516722c68ef/src/index.js#L140-L151)), so the repeat passes. The connection then gives each slot its own `resolve` and `reject` on the part ([`src/connection.js#L274-L276`](https://github.com/porsager/postgres/blob/1998fb64220f5515a36132eb88650516722c68ef/src/connection.js#L274-L276)). With the same object in two slots, the second assignment overwrites the first, the first slot is never settled, and the batch waits for it.

Permalinks are at commit `1998fb6`, the parent of the pull request's first commit.

## Upstream

- Pull request: [porsager/postgres#1386](https://github.com/porsager/postgres/pull/1386) (mine), merged 2026-12-08 by the maintainer as two commits, [`4e7a599`](https://github.com/porsager/postgres/commit/4e7a599aa5075fc70ad91171d71b12bb8ca180b2) and [`40c6ddd`](https://github.com/porsager/postgres/commit/40c6ddd2b57977effd09bbeed78aea9a9f68700b). State checked 2026-12-08 with `gh api`.
- Released in 4.3.0 (npm, 2026-12-08 UTC). 4.2.0 and earlier do not have it. Upstream lists it under Fixed in the 4.3.0 changelog.
- Who changed what: my pull request made `sql.batch` throw `BATCH_UNSUPPORTED` for an item with no text of its own (a file query or a batch) and `BATCH_EXECUTED` for an item listed twice, before any item is marked as run, so the other queries can still be awaited on their own. It also updated the README sentences for both codes and added tests. I rejected file queries rather than supporting them in a batch; the pull request offers the maintainer the other option. The two commits on master have the same messages and the same changes as the pull request's two commits (compared file by file with `gh api`).
