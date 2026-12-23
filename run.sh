#!/usr/bin/env bash
# usage: ./run.sh <case> <library version or git ref>
#   ./run.sh cancel-waiting-begin 4.1.1                         (postgres.js, npm)
#   ./run.sh cancel-waiting-begin 18c462947be677b721fdef222479cdef0d7b690d
#   ./run.sh pgqueuer-lost-health-probe 2.1.0                   (pgqueuer, PyPI)
#   ./run.sh pgqueuer-lost-health-probe 930177110ea4676dc1c646a2dbd034c64373179a
# A case with repro.mjs runs on Node and postgres.js. A case with repro.py runs
# on Python in a venv of its own, with the pins in the case's requirements.txt.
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

if [ $# -ne 2 ]; then echo "usage: ./run.sh <case> <library version or git ref>" >&2; exit 2; fi
slug=$1; ref=$2
case_dir="cases/$slug"
[[ "$slug" =~ ^[0-9A-Za-z._-]+$ ]] || { echo "bad case name: $slug" >&2; exit 2; }
if [ -f "$case_dir/repro.mjs" ]; then runtime=node
elif [ -f "$case_dir/repro.py" ]; then runtime=python
else echo "unknown case: $slug (see cases/)" >&2; exit 2; fi
if [ -z "${PGPORT:-}" ]; then
  echo "PGPORT is not set. Refusing to run: there is no default port, so this cannot hit a server you did not pick." >&2
  exit 2
fi
[[ "$PGPORT" =~ ^[0-9]+$ ]] || { echo "PGPORT must be a number: $PGPORT" >&2; exit 2; }
export PGHOST="${PGHOST:-127.0.0.1}" PGUSER="${PGUSER:-postgres}" PGDATABASE="${PGDATABASE:-postgres}"

if [ "$runtime" = python ]; then
  # A version like 2.2.0 comes from PyPI (wheels only). Anything else is a git ref of janbjorge/pgqueuer.
  onlybin=()
  if [[ "$ref" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
    spec="pgqueuer==$ref"; dir="pypi-$ref"; onlybin=(--only-binary=:all:)
  else
    [[ "$ref" =~ ^[0-9A-Za-z][0-9A-Za-z._/-]*$ ]] || { echo "bad ref: $ref" >&2; exit 2; }
    spec="pgqueuer @ git+https://github.com/janbjorge/pgqueuer@$ref"; dir="git-${ref//\//_}"
  fi
  python=${PYTHON:-python3}
  command -v "$python" >/dev/null || { echo "$python not found" >&2; exit 2; }
  if ! "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)'; then
    echo "note: the Python cases were tested on Python 3.14 only; $python is older, so the result is untested and the install may fail. Set PYTHON to a newer one, for example PYTHON=python3.14." >&2
  fi
  work="$case_dir/versions/$dir"
  mkdir -p "$work"
  py="$PWD/$work/venv/bin/python"   # always use "$py" -m pip: a venv script's shebang breaks in a path with a space
  # Build it again if an earlier install failed or used a different Python.
  this='import sys; print(sys.version)'
  if [ "$("$py" -c "$this" 2>/dev/null)" != "$("$python" -c "$this")" ] || ! "$py" -c 'import pgqueuer' 2>/dev/null; then
    "$python" -m venv --clear "$work/venv" >&2 || { echo "venv creation failed" >&2; exit 2; }
    "$py" -m pip install --quiet --disable-pip-version-check ${onlybin[@]+"${onlybin[@]}"} "$spec" -r "$case_dir/requirements.txt" >&2 || { echo "install failed: $spec" >&2; exit 2; }
  fi
  installed=$("$py" -c 'from importlib.metadata import version; print(version("pgqueuer"))') || exit 2
  echo "case: $slug | pgqueuer: $installed ($spec)"
  exec "$py" -I "$case_dir/repro.py"
fi

# A version like 4.2.0 comes from npm. Anything else is a git ref (tag, branch or SHA) of porsager/postgres.
if [[ "$ref" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
  spec="postgres@$ref"; dir="npm-$ref"
else
  [[ "$ref" =~ ^[0-9A-Za-z][0-9A-Za-z._/-]*$ ]] || { echo "bad ref: $ref" >&2; exit 2; }
  spec="github:porsager/postgres#$ref"; dir="git-${ref//\//_}"
fi

work="$case_dir/versions/$dir"
mkdir -p "$work"
if [ ! -d "$work/node_modules/postgres" ]; then
  [ -f "$work/package.json" ] || printf '{"private":true,"type":"module"}\n' > "$work/package.json"
  (cd "$work" && npm install --ignore-scripts --no-audit --no-fund --silent "$spec") >&2 || { echo "install failed: $spec" >&2; exit 2; }
fi
cp "$case_dir/repro.mjs" "$work/repro.mjs"

installed=$(node -p "require('./$work/node_modules/postgres/package.json').version")
echo "case: $slug | postgres.js: $installed ($spec)"
cd "$work" && node repro.mjs
