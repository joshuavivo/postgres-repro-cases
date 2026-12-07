"""pgqueuer PsycopgDriver: concurrent add_listener / remove_listener (upstream issue #1224).

Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run (no connection,
wrong role, timeout, any error). Needs PGPORT. PGHOST (127.0.0.1), PGUSER
(postgres), PGDATABASE (postgres), PGPASSWORD are optional.

What it does to the server: LISTEN and pg_notify() on a channel with a unique
name, in PGDATABASE. It creates no database, role or table.
"""

from __future__ import annotations

import asyncio
import os
import platform
import signal
import sys
import uuid
from importlib.metadata import version


def cannot_run(message: str) -> None:
    print(f"COULD NOT RUN: {message}")
    sys.stdout.flush()
    os._exit(2)


def _excepthook(kind: type, exc: BaseException, _tb: object) -> None:
    first = (str(exc).strip().splitlines() or [""])[0]
    cannot_run(f"{kind.__name__}: {first}")


sys.excepthook = _excepthook
signal.signal(signal.SIGALRM, lambda *_: cannot_run("TIMEOUT"))
signal.alarm(60)

if not os.environ.get("PGPORT", "").isdigit():
    cannot_run("PGPORT must be set to your server's port number. There is no default.")

import psycopg  # noqa: E402
from pgqueuer import PsycopgDriver  # noqa: E402

CONN = dict(
    host=os.environ.get("PGHOST", "127.0.0.1"),
    port=int(os.environ["PGPORT"]),
    user=os.environ.get("PGUSER", "postgres"),
    dbname=os.environ.get("PGDATABASE", "postgres"),
    autocommit=True,
    sslmode="disable",
    connect_timeout=10,
)


async def two_adds_at_once(channel: str) -> dict[str, list[str]]:
    """Scenario 1: two add_listener calls for one new channel at the same time."""
    got: dict[str, list[str]] = {"cb1": [], "cb2": []}
    async with (
        await psycopg.AsyncConnection.connect(**CONN) as listener_conn,
        PsycopgDriver(listener_conn) as driver,
        await psycopg.AsyncConnection.connect(**CONN) as sender,
    ):
        await asyncio.gather(
            driver.add_listener(channel, lambda p: got["cb1"].append(str(p))),
            driver.add_listener(channel, lambda p: got["cb2"].append(str(p))),
        )
        await sender.execute(f"select pg_notify('{channel}', 'hello')")
        await asyncio.sleep(0.5)
    return got


async def add_while_last_is_removed(channel: str) -> dict[str, list[str]]:
    """Scenario 2: add a callback while the channel's last callback is being removed."""
    got: dict[str, list[str]] = {"old": [], "new": []}

    def old(p: object) -> None:
        got["old"].append(str(p))

    def new(p: object) -> None:
        got["new"].append(str(p))

    async with (
        await psycopg.AsyncConnection.connect(**CONN) as listener_conn,
        PsycopgDriver(listener_conn) as driver,
        await psycopg.AsyncConnection.connect(**CONN) as sender,
    ):
        await driver.add_listener(channel, old)
        await asyncio.gather(driver.remove_listener(channel, old), driver.add_listener(channel, new))
        await sender.execute(f"select pg_notify('{channel}', 'hello')")
        await asyncio.sleep(0.5)
    return got


async def main() -> int:
    try:
        async with await psycopg.AsyncConnection.connect(**CONN) as probe:
            await probe.execute("select 1")
    except Exception as e:  # noqa: BLE001
        first = (str(e).strip().splitlines() or [""])[0]
        cannot_run(
            f"cannot connect to {CONN['host']}:{CONN['port']} as {CONN['user']}: "
            f"{type(e).__name__}: {first}"
        )
    tag = uuid.uuid4().hex[:10]
    got1 = await two_adds_at_once(f"repro_add_{tag}")
    heard1 = sum(v == ["hello"] for v in got1.values())
    print(f"two adds at once: callbacks that heard 'hello': {heard1} of 2")
    shown1 = heard1 != 2
    shown2 = False
    if hasattr(PsycopgDriver, "remove_listener"):
        got2 = await add_while_last_is_removed(f"repro_rm_{tag}")
        print(f"add while last callback is removed: new callback heard 'hello': {got2['new'] == ['hello']}")
        shown2 = got2["new"] != ["hello"]
    else:
        print("add while last callback is removed: skipped, this version has no remove_listener")
    if shown1 or shown2:
        print("REPRODUCED")
        return 1
    print("not reproduced")
    return 0


if __name__ == "__main__":
    print(
        f"pgqueuer {version('pgqueuer')}, psycopg {version('psycopg')}, "
        f"Python {platform.python_version()}"
    )
    sys.exit(asyncio.run(asyncio.wait_for(main(), 40)))
