// postgres.js: a begin() or reserve() that is waiting for a connection cannot be cancelled.
// Needs PGHOST / PGPORT / PGUSER / PGDATABASE (run.sh checks them).
// Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run (timeout, no connection, unexpected error).
import postgres from 'postgres'

setTimeout(() => { console.log('TIMEOUT'); process.exit(2) }, 20000).unref()
const cannotRun = e => { console.log('COULD NOT RUN: ' + (e && (e.code ? e.code + ' ' : '') + e.message)); process.exit(2) }
process.on('uncaughtException', cannotRun)
process.on('unhandledRejection', cannotRun)

const sql = postgres({ max: 1, onnotice() {} })
await sql`select 1`.catch(cannotRun)
const wait = ms => new Promise(r => setTimeout(r, ms))
const settle = p => p.then(() => 'resolved', e => 'rejected ' + (e.code || e.message))

async function hold() {
  // takes the only connection until release() is called
  let release
  const gate = new Promise(r => release = r)
  const holding = sql.begin(async () => { await gate })
  await wait(200)
  return { release, holding }
}

// 1. begin() waiting for the only connection
{
  const { release, holding } = await hold()
  let ran = false
  const waiting = sql.begin(async s => { ran = true; await s`select 1` })
  const hasCancel = typeof waiting.cancel === 'function'
  let outcome = 'no .cancel() method on the promise'
  if (hasCancel) {
    waiting.cancel()
    outcome = await Promise.race([settle(waiting), wait(500).then(() => 'still pending')])
  }
  release()
  await holding
  const settled = await Promise.race([settle(waiting), wait(1000).then(() => 'still pending')])
  console.log('begin():   cancel ->', outcome + '; after the connection freed:', settled + '; callback ran:', ran)
  var beginBug = ran
}

// 2. reserve() waiting for the only connection
{
  const { release, holding } = await hold()
  const waiting = sql.reserve()
  const hasCancel = typeof waiting.cancel === 'function'
  let outcome = 'no .cancel() method on the promise'
  if (hasCancel) {
    waiting.cancel()
    outcome = await Promise.race([settle(waiting), wait(500).then(() => 'still pending')])
  }
  release()
  await holding
  const settled = await Promise.race([settle(waiting), wait(1000).then(() => 'still pending')])
  console.log('reserve(): cancel ->', outcome + '; after the connection freed:', settled)
  var reserveBug = settled === 'resolved'
  if (settled === 'resolved') (await waiting).release()
}

await sql.end({ timeout: 1 })
console.log(beginBug || reserveBug ? 'REPRODUCED' : 'not reproduced')
process.exit(beginBug || reserveBug ? 1 : 0)
