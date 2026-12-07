# postgres.js: unlisten() rejects with ECONNREFUSED while the server is unreachable

Library: [postgres](https://www.npmjs.com/package/postgres) (postgres.js). Case slug: `unlisten-server-unreachable`.

## What you see

If the connection used for `sql.listen()` drops and the server then refuses new connections, calling the `unlisten()` function from `sql.listen()` rejects with the raw connect error (`ECONNREFUSED` in my script; the upstream changelog entry names other connect errors too, which I did not reproduce). It should resolve, since there is nothing left to unlisten on. It reproduces on 4.0.0 to 4.1.1. It does not reproduce on 3.4.9, which has different listen code.

```js
const { unlisten } = await sql.listen('some_channel', () => {})
// ...the server goes away and refuses connections...
await unlisten() // rejects with ECONNREFUSED on 4.1.1; resolves on 4.2.0
```

## Run it

Requirements are in the [root README](../../README.md). Use a PostgreSQL you can reach and set `PGPORT`.

```sh
export PGPORT=5432   # your server's port; there is no default
./run.sh unlisten-server-unreachable 4.1.1   # exit code 1: reproduced
./run.sh unlisten-server-unreachable 4.2.0   # exit code 0: not reproduced
```

Exit codes: 0 = not reproduced, 1 = reproduced, 2 = could not run (for example no connection or no such role). Your server is never stopped or changed. The script puts an in-process TCP proxy between the library and your server, then closes the proxy to make the server "unreachable". It creates no tables and no roles.

Captured on 2026-12-07 with Node v26.3.0 and PostgreSQL 16.14 (macOS, arm64). Files in [`expected/`](expected/). The last line, `exit code: N`, is the shell exit code added when the output was saved; `run.sh` does not print it.

postgres 4.1.1 ([`expected/npm-4.1.1.txt`](expected/npm-4.1.1.txt)):

```
case: unlisten-server-unreachable | postgres.js: 4.1.1 (postgres@4.1.1)
unlisten() while the server is unreachable: rejected ECONNREFUSED
REPRODUCED
exit code: 1
```

postgres 4.2.0 ([`expected/npm-4.2.0.txt`](expected/npm-4.2.0.txt)):

```
case: unlisten-server-unreachable | postgres.js: 4.2.0 (postgres@4.2.0)
unlisten() while the server is unreachable: resolved
not reproduced
exit code: 0
```

Also run: 3.4.9 does not reproduce it ([`expected/npm-3.4.9.txt`](expected/npm-3.4.9.txt)). 4.0.0 and 4.1.0 reproduce it ([`expected/npm-4.0.0.txt`](expected/npm-4.0.0.txt), [`expected/npm-4.1.0.txt`](expected/npm-4.1.0.txt)). Four git commits are saved as `expected/git-*.txt`: the parent of the pull request (`094fc98`, reproduces it), the pull request as merged (`cc84db5`, does not), the maintainer's follow-up (`7880a63`, does not) and master on 2026-12-07 (`79a3f68`, does not). The git runs report "postgres.js: 4.1.1" for the first three because the package version in the repository had not been bumped yet.

## Why

When the listener connection is down, `unlisten()` sends `UNLISTEN` through the pool. The server refuses the connection, so that query rejects with the connect error. The check in `unlisten()` only swallowed errors whose code starts with `CONNECTION_`, so `ECONNREFUSED` was rethrown ([`src/index.js#L479-L482`](https://github.com/porsager/postgres/blob/094fc983e97e67fc7a8526920a83fe7d6f4942e7/src/index.js#L479-L482)).

Permalink is at commit `094fc98`, the parent of the pull request.

## Upstream

- Pull request: [porsager/postgres#1359](https://github.com/porsager/postgres/pull/1359) (mine), merged 2026-11-29 at 23:03 UTC. State checked 2026-12-07 with `gh api`.
- Released in 4.2.0 (npm, 2026-11-29 UTC, shortly after the merge). 4.1.1 and earlier do not have it. Upstream lists the entry under Fixed in the 4.2.0 changelog.
- Who changed what: my pull request changed the check to rethrow only errors the server sent (`e instanceof PostgresError`) and added a test. The maintainer merged it, then rewrote the fix in a follow-up commit right after the merge, [`7880a63`](https://github.com/porsager/postgres/commit/7880a633d0ccef2096e4323b3de42f0d33461241). The follow-up tracks whether the listener connection is open and skips `UNLISTEN` while it is down, clears the channel's retry timer, and no longer rethrows (`.catch(() => {})`). The reason given in the pull request thread was that a server that answers with an error (57P03 while restarting) still made `unlisten()` reject. So the code that ships in 4.2.0 and on master is the maintainer's, not the pull request's. The pull request's test, `unlisten while the server refuses connections resolves`, is still on master unchanged, and this script covers the same scenario.
