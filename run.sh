#!/usr/bin/env bash
# usage: ./run.sh <case> <postgres.js version or git ref>
#   ./run.sh cancel-waiting-begin 4.1.1
#   ./run.sh cancel-waiting-begin 18c462947be677b721fdef222479cdef0d7b690d
#
# Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run
# (bad usage, install failed, cannot connect, timeout, unexpected error).
#
# Server: PGPORT is required (there is no default, so this never lands on a
# server you did not choose). PGHOST defaults to 127.0.0.1, PGUSER to postgres,
# PGDATABASE to postgres. PGPASSWORD is read if set.
#
# A git ref is installed once per folder and not refreshed, so use a commit SHA,
# not a branch name.
set -u
cd "$(dirname "$0")"

if [ $# -ne 2 ]; then echo "usage: ./run.sh <case> <postgres.js version or git ref>" >&2; exit 2; fi
slug=$1; ref=$2
case_dir="cases/$slug"
[ -f "$case_dir/repro.mjs" ] || { echo "unknown case: $slug (see cases/)" >&2; exit 2; }
if [ -z "${PGPORT:-}" ]; then
  echo "PGPORT is not set. Refusing to run: there is no default port, so this cannot hit a server you did not pick." >&2
  exit 2
fi
[[ "$PGPORT" =~ ^[0-9]+$ ]] || { echo "PGPORT must be a number: $PGPORT" >&2; exit 2; }
export PGHOST="${PGHOST:-127.0.0.1}" PGUSER="${PGUSER:-postgres}" PGDATABASE="${PGDATABASE:-postgres}"

# A version like 4.2.0 comes from npm. Anything else is a git ref (tag, branch or SHA) of porsager/postgres.
if [[ "$ref" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
  spec="postgres@$ref"; dir="npm-$ref"
else
  [[ "$ref" =~ ^[0-9A-Za-z._/-]+$ ]] || { echo "bad ref: $ref" >&2; exit 2; }
  spec="github:porsager/postgres#$ref"; dir="git-${ref//\//_}"
fi

work="$case_dir/versions/$dir"
mkdir -p "$work"
if [ ! -d "$work/node_modules/postgres" ]; then
  [ -f "$work/package.json" ] || printf '{"private":true,"type":"module"}\n' > "$work/package.json"
  (cd "$work" && npm install --ignore-scripts --no-audit --no-fund --silent "$spec") >&2 || { echo "install failed: $spec" >&2; exit 2; }
fi
cp "$case_dir/repro.mjs" "$work/repro.mjs"
[ -f "$case_dir/q.sql" ] && cp "$case_dir/q.sql" "$work/q.sql"

installed=$(node -p "require('./$work/node_modules/postgres/package.json').version")
echo "case: $slug | postgres.js: $installed ($spec)"
cd "$work" && node repro.mjs
