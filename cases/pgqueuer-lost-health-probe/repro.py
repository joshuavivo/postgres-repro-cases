"""pgqueuer: one lost health probe ends the listener health check (upstream issue #1120).

Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run (no connection,
wrong role, no CREATE DATABASE right, install failure, timeout, any error).
Needs PGPORT. PGHOST (127.0.0.1), PGUSER (postgres), PGDATABASE (postgres),
PGPASSWORD are optional.

What it does to the server: creates one database named pgq_repro_<random>,
installs pgqueuer's schema in it, runs a worker against it, and drops it again.
It never stops or reconfigures the server and creates no roles.
"""

from __future__ import annotations

import asyncio
import os
import platform
import signal
import struct
import sys
import uuid
from datetime import timedelta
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
signal.alarm(120)  # backstop; the normal limit below lets cleanup run first

if not os.environ.get("PGPORT", "").isdigit():
    cannot_run("PGPORT must be set to your server's port number. There is no default.")

import psycopg  # noqa: E402
from psycopg import sql  # noqa: E402
from pgqueuer import PsycopgDriver, Queries, QueueManager  # noqa: E402
from pgqueuer.errors import FailingListenerError  # noqa: E402

HOST = os.environ.get("PGHOST", "127.0.0.1")
PORT = int(os.environ["PGPORT"])
USER = os.environ.get("PGUSER", "postgres")
ADMIN_DB = os.environ.get("PGDATABASE", "postgres")
WATCH_SECONDS = 28  # long enough for the 10 s probe to time out and a retry to run
LIMIT = 75


class DropFirstNotify:
    """TCP pass-through proxy that drops the first NOTIFY the server sends.

    That stands in for one health-check NOTIFY that is lost or never arrives.
    Every other byte, in both directions, is forwarded unchanged.
    """

    def __init__(self) -> None:
        self.seen = 0
        self.dropped = 0
        self.server: asyncio.Server | None = None
        self.port = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def _client(self, cr: asyncio.StreamReader, cw: asyncio.StreamWriter) -> None:
        ur, uw = await asyncio.open_connection(HOST, PORT)

        async def up() -> None:
            while data := await cr.read(65536):
                uw.write(data)
                await uw.drain()

        async def down() -> None:
            buf = b""
            while data := await ur.read(65536):
                buf += data
                out = b""
                while len(buf) >= 5:
                    (length,) = struct.unpack("!I", buf[1:5])
                    if len(buf) < 1 + length:
                        break
                    frame, buf = buf[: 1 + length], buf[1 + length :]
                    if frame[:1] == b"A":  # NotificationResponse
                        self.seen += 1
                        if self.seen == 1:
                            self.dropped += 1
                            continue
                    out += frame
                if out:
                    cw.write(out)
                    await cw.drain()

        tasks = [asyncio.create_task(up()), asyncio.create_task(down())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:
                t.cancel()
            cw.close()
            uw.close()

    async def stop(self) -> None:
        if self.server:
            self.server.close()


def connect(host: str, port: int, dbname: str):
    return psycopg.AsyncConnection.connect(
        host=host, port=port, user=USER, dbname=dbname, autocommit=True,
        sslmode="disable", connect_timeout=10,
    )


async def scenario(admin: psycopg.AsyncConnection, dbname: str) -> int:
    proxy = DropFirstNotify()
    conn = setup = None
    try:
        setup = await connect(HOST, PORT, dbname)
        await Queries(PsycopgDriver(setup)).install()
        await setup.close()

        await proxy.start()
        conn = await connect("127.0.0.1", proxy.port, dbname)
        qm = QueueManager(Queries(PsycopgDriver(conn)))

        @qm.entrypoint("noop")
        async def noop(job) -> None:  # noqa: ANN001
            return None

        answered = failed = 0
        real = qm.listener_healthy

        async def counted(timeout: timedelta = timedelta(seconds=10)):
            nonlocal answered, failed
            try:
                result = await real(timeout=timeout)
            except FailingListenerError:
                failed += 1
                raise
            answered += 1
            return result

        qm.listener_healthy = counted  # type: ignore[method-assign]

        run = asyncio.create_task(
            qm.run(dequeue_timeout=timedelta(seconds=5), shutdown_on_listener_failure=True)
        )
        outcome = "still running"
        try:
            await asyncio.wait_for(asyncio.shield(run), timeout=WATCH_SECONDS)
        except asyncio.TimeoutError:
            pass
        except FailingListenerError:
            outcome = "run() stopped with FailingListenerError"
        if not run.done():
            qm.shutdown.set()
            try:
                await asyncio.wait_for(run, timeout=15)
            except Exception:  # noqa: BLE001
                pass

        print(f"NOTIFYs dropped by the proxy: {proxy.dropped}")
        print(f"health probes answered: {answered}, timed out: {failed}")
        print(f"worker, watched for up to {WATCH_SECONDS} s: {outcome}")
        if proxy.dropped != 1:
            print("COULD NOT RUN: inconclusive, the proxy did not drop exactly one NOTIFY")
            return 2
        if outcome != "still running":
            if failed != 1:
                print("COULD NOT RUN: inconclusive, the worker stopped without exactly one timed-out probe")
                return 2
            print("REPRODUCED")
            return 1
        if answered < 2:
            print("COULD NOT RUN: inconclusive, fewer than 2 probes were answered")
            return 2
        print("not reproduced")
        return 0
    finally:
        await proxy.stop()
        for c in (conn, setup):
            if c is not None and not c.closed:
                await c.close()


async def main() -> int:
    try:
        admin = await connect(HOST, PORT, ADMIN_DB)
        await admin.execute("select 1")
    except Exception as e:  # noqa: BLE001
        first = (str(e).strip().splitlines() or [""])[0]
        cannot_run(f"cannot connect to {HOST}:{PORT} as {USER}: {type(e).__name__}: {first}")
    for sig in (signal.SIGTERM, signal.SIGHUP):  # a plain kill or a closed terminal still drops the database
        asyncio.get_running_loop().add_signal_handler(sig, asyncio.current_task().cancel)
    dbname = "pgq_repro_" + uuid.uuid4().hex[:10]
    try:
        try:
            await admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))
        except psycopg.Error as e:
            first = (str(e).strip().splitlines() or [""])[0]
            cannot_run(f"cannot create a database as {USER} (needs CREATEDB): {first}")
        async with asyncio.timeout(LIMIT):
            return await scenario(admin, dbname)
    finally:
        try:
            await admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(dbname))
            )
        finally:
            await admin.close()


if __name__ == "__main__":
    print(
        f"pgqueuer {version('pgqueuer')}, psycopg {version('psycopg')}, "
        f"Python {platform.python_version()}"
    )
    sys.exit(asyncio.run(main()))
