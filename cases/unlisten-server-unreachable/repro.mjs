// postgres.js: unlisten() rejects with a raw connect error while the server is unreachable.
// Needs PGHOST / PGPORT / PGUSER / PGDATABASE (run.sh checks them).
// Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run (timeout, no connection, unexpected error).
import net from 'node:net'
import postgres from 'postgres'

setTimeout(() => { console.log('TIMEOUT'); process.exit(2) }, 20000).unref()
const cannotRun = e => { console.log('COULD NOT RUN: ' + (e && (e.code ? e.code + ' ' : '') + e.message)); process.exit(2) }
process.on('uncaughtException', cannotRun)
process.on('unhandledRejection', cannotRun)

const target = { host: process.env.PGHOST || '127.0.0.1', port: +process.env.PGPORT }

// Check the real server answers before anything else.
const probe = postgres({ host: target.host, port: target.port, user: process.env.PGUSER, database: process.env.PGDATABASE, max: 1, onnotice() {} })
await probe`select 1`.catch(cannotRun)
await probe.end()

// An in-process pass-through proxy. Closing it makes the "server" unreachable.
// Your real server is never touched.
const sockets = new Set()
const proxy = net.createServer(client => {
  const upstream = net.connect(target.port, target.host)
  sockets.add(client).add(upstream)
  client.pipe(upstream)
  upstream.pipe(client)
  for (const [a, b] of [[client, upstream], [upstream, client]]) {
    a.on('error', () => b.destroy())
    a.on('close', () => { b.destroy(); sockets.delete(a) })
  }
})
await new Promise(r => proxy.listen(0, '127.0.0.1', r))

const sql = postgres({
  host: '127.0.0.1',
  port: proxy.address().port,
  user: process.env.PGUSER,
  database: process.env.PGDATABASE,
  backoff: () => 0.2,
  onnotice() {}
})

const { unlisten } = await sql.listen('repro_channel', () => {})

// The server becomes unreachable: the listener connection drops and every reconnect is refused.
proxy.close()
sockets.forEach(s => s.destroy())
await new Promise(r => setTimeout(r, 500))

const outcome = await unlisten().then(() => 'resolved', e => 'rejected ' + (e.code || e.message))
console.log('unlisten() while the server is unreachable:', outcome)
await sql.end({ timeout: 1 })
console.log(outcome === 'resolved' ? 'not reproduced' : 'REPRODUCED')
process.exit(outcome === 'resolved' ? 0 : 1)
