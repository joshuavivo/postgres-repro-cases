// postgres.js: sql.batch sends a sql.file query or a nested batch as the text "undefined",
// and a query listed twice makes the batch never settle.
// Needs PGHOST / PGPORT / PGUSER / PGDATABASE (run.sh checks them).
// Exit code: 0 = not reproduced, 1 = reproduced, 2 = could not run (timeout, no connection, unexpected error).
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import postgres from 'postgres'

setTimeout(() => { console.log('TIMEOUT'); process.exit(2) }, 20000).unref()
const cannotRun = e => { console.log('COULD NOT RUN: ' + (e && (e.code ? e.code + ' ' : '') + e.message)); process.exit(2) }
process.on('uncaughtException', cannotRun)
process.on('unhandledRejection', cannotRun)

const options = { max: 1, onnotice() {} }
const sql = postgres(options)
await sql`select 1`.catch(cannotRun)
const wait = ms => new Promise(r => setTimeout(r, ms))

// Calls sql.batch and reports what happened: a synchronous throw, a rejection, a result, or nothing within ms.
async function attempt(make, ms) {
  let p
  try { p = make() } catch (e) { return 'threw ' + (e.code || e.message) }
  return Promise.race([
    p.then(r => 'resolved ' + JSON.stringify(r), e => 'rejected ' + (e.code || e.message)),
    wait(ms).then(() => 'still pending after ' + ms / 1000 + 's')
  ])
}

// 1. A sql.file query in a batch. The file holds a valid statement.
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'batch-repro-'))
const file = path.join(dir, 'q.sql')
fs.writeFileSync(file, 'select 7 as x')
const fileOutcome = await attempt(() => sql.batch([sql`select 1 as a`, sql.file(file)]), 3000)
fs.rmSync(dir, { recursive: true, force: true })
console.log('sql.file in a batch:     ', fileOutcome)

// 2. A batch inside a batch.
const nestedOutcome = await attempt(() => sql.batch([sql`select 1 as a`, sql.batch([sql`select 2 as b`])]), 3000)
console.log('batch inside a batch:    ', nestedOutcome)
await sql.end({ timeout: 1 })

// 3. The same query listed twice, on a client of its own, since on the old versions it never settles.
const sql2 = postgres(options)
const q = sql2`select 1 as a`
const twiceOutcome = await attempt(() => sql2.batch([q, q]), 3000)
console.log('same query listed twice: ', twiceOutcome)
await Promise.race([sql2.end({ timeout: 1 }), wait(2000)])

const fixed = fileOutcome === 'threw BATCH_UNSUPPORTED'
  && nestedOutcome === 'threw BATCH_UNSUPPORTED'
  && twiceOutcome === 'threw BATCH_EXECUTED'
const old = fileOutcome === 'rejected 42601'
  || nestedOutcome === 'rejected 42601'
  || twiceOutcome.startsWith('still pending')
if (fixed) { console.log('not reproduced'); process.exit(0) }
if (old) { console.log('REPRODUCED'); process.exit(1) }
console.log('UNEXPECTED: neither the old behaviour nor the new one')
process.exit(2)
