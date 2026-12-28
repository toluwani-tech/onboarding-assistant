// PostgreSQL + pgvector compiled to WebAssembly. For local development without Docker.
// Usage: node server.mjs <port> [data-folder]   (no folder = in memory)
//
// This PostgreSQL has ONE session. To serve several clients, each one gets the session
// to itself until its transaction ends, and the others queue. Production uses normal PostgreSQL.
import net from 'node:net'
import { PGlite } from '@electric-sql/pglite'
import { vector } from '@electric-sql/pglite-pgvector'

const [port = '5433', dir] = process.argv.slice(2)
const db = await PGlite.create({ dataDir: dir, extensions: { vector } })

let owner = null
let lastClient = null
const queue = []
const acquire = (client) => new Promise((resolve) => {
  if (owner === null || owner === client) { owner = client; resolve() } else queue.push({ client, resolve })
})
const release = () => {
  const next = queue.shift()
  owner = next ? next.client : null
  next?.resolve()
}

// A new client must not inherit anything from the previous one, and must have only the rights of
// the role it signed in as. Returns PostgreSQL's error if that role does not exist.
const becomeClient = async (client, user) => {
  if (lastClient === client) return null
  lastClient = null
  for (const sql of ['DISCARD ALL', `SET SESSION AUTHORIZATION "${user.replaceAll('"', '""')}"`]) {
    const reply = Buffer.from(await db.execProtocolRaw(message('Q', Buffer.from(`${sql}\0`))))
    if (reply[0] === 0x45) return reply
  }
  lastClient = client
  return null
}

const message = (type, body) => {
  const head = Buffer.alloc(5)
  head.write(type)
  head.writeInt32BE(body.length + 4, 1)
  return Buffer.concat([head, body])
}
const int = (n) => { const b = Buffer.alloc(4); b.writeInt32BE(n); return b }
const version = (await db.query('SHOW server_version')).rows[0].server_version
const welcome = Buffer.concat([
  message('R', int(0)), // no password: this server listens on this computer only
  ...Object.entries({
    server_version: version, server_encoding: 'UTF8', client_encoding: 'UTF8',
    DateStyle: 'ISO, MDY', integer_datetimes: 'on', standard_conforming_strings: 'on', TimeZone: 'GMT',
  }).map(([k, v]) => message('S', Buffer.from(`${k}\0${v}\0`))),
  message('K', Buffer.concat([int(1), int(1)])),
  message('Z', Buffer.from('I')),
])

// The reply ends with ReadyForQuery ('Z'); its last byte is 'I' when no transaction is open.
const isIdle = (reply) => {
  let at = 0, status = null
  while (at + 5 <= reply.length) {
    if (reply[at] === 0x5a) status = String.fromCharCode(reply[at + 5])
    at += 1 + reply.readInt32BE(at + 1)
  }
  return status === 'I'
}

const server = net.createServer((socket) => {
  let data = Buffer.alloc(0), batch = [], started = false, closed = false, user = 'postgres'
  let work = Promise.resolve()

  const run = (bytes) => {
    work = work.then(async () => {
      if (closed && owner !== socket) return
      // A flush with nothing before it has no answer, so it must not take the session.
      if (owner !== socket && bytes.length === 5 && bytes[0] === 0x48) return
      await acquire(socket)
      const refused = await becomeClient(socket, user)
      if (refused) { socket.end(refused); closed = true; release(); return }
      const reply = Buffer.from(await db.execProtocolRaw(bytes))
      if (!closed) socket.write(reply)
      if (isIdle(reply)) release()
    }).catch((error) => { console.error(error); socket.destroy() })
  }

  socket.on('data', (part) => {
    data = Buffer.concat([data, part])
    while (true) {
      if (!started) {
        if (data.length < 8 || data.length < data.readInt32BE(0)) return
        const code = data.readInt32BE(4)
        const settings = data.subarray(8, data.readInt32BE(0)).toString().split('\0')
        data = data.subarray(data.readInt32BE(0))
        if (code === 80877103 || code === 80877104) socket.write('N') // no encryption offered
        else if (code === 80877102) return socket.end() // cancel requests are not supported
        else { user = settings[settings.indexOf('user') + 1]; started = true; socket.write(welcome) }
        continue
      }
      if (data.length < 5 || data.length < data.readInt32BE(1) + 1) return
      const size = data.readInt32BE(1) + 1
      const type = String.fromCharCode(data[0])
      const whole = Buffer.from(data.subarray(0, size))
      data = data.subarray(size)
      if (type === 'X') return socket.end()
      batch.push(whole)
      // Q = simple query, S = sync, H = flush: the client now expects an answer.
      if ('QSH'.includes(type)) { run(Buffer.concat(batch)); batch = [] }
    }
  })
  socket.on('error', () => {})
  socket.on('close', () => {
    closed = true
    work = work.then(async () => {
      if (owner !== socket) return
      await db.execProtocolRaw(message('Q', Buffer.from('ROLLBACK\0'))) // never leave a transaction open
      release()
    })
  })
})

server.listen(Number(port), '127.0.0.1', () => console.log(`database ready on ${port}`))
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, async () => { await db.close(); process.exit(0) })
}
