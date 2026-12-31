// FEAT-025: what the server of the panel gives to nobody else: another machine, another page, or a file that is not of a project.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { mkdirSync, readdirSync, readFileSync, renameSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { connect } from 'node:net'
import { networkInterfaces } from 'node:os'
import { dirname, join } from 'node:path'
import { SMFF, begin, end, open, person } from './rs-panel.js'
import { devtools } from './rs-page.js'

beforeAll(begin, 280_000)
afterAll(end)

test('a lost Chrome rejects every pending request and the next test immediately', async () => {
  const wire = { readyState: 1, send() {} }, ask = devtools(wire)
  const pending = Promise.allSettled([ask('Page.enable'), ask('Runtime.evaluate')])
  wire.onclose()
  expect((await pending).map(one => one.reason.message)).toEqual(['Chrome Page.enable: connection closed', 'Chrome Runtime.evaluate: connection closed'])
  await expect(ask('Target.createTarget')).rejects.toThrow('connection closed')
}, 1000)

test('a stalled Chrome names the unanswered command and ignores a late answer', async () => {
  const wire = { readyState: 1, send() {} }, ask = devtools(wire, 25)
  const first = ask('Page.enable')
  wire.onmessage({ data: '{"id":1,"result":{}}' })
  expect(await first).toEqual({})
  await expect(ask('Runtime.evaluate')).rejects.toThrow('Runtime.evaluate timed out')
  wire.onmessage({ data: '{"id":2,"result":{}}' })
  await expect(ask('Target.disposeBrowserContext')).rejects.toThrow('Runtime.evaluate timed out')
}, 1000)

const put = (path, said) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, said) }
/** Whether something listens there. */
const reached = (host, port) => new Promise((done) => {
  const to = connect({ host, port, timeout: 2000 }, () => { to.destroy(); done(true) })
  to.on('error', () => done(false)).on('timeout', () => { to.destroy(); done(false) })
})
/** The bytes as they are: `fetch` puts the Host right. The connection ends there, whatever the headers say. */
const raw = (address, said) => new Promise((done, failed) => {
  let back = ''
  const to = connect(new URL(address).port, '127.0.0.1', () => to.end(said))
  to.setEncoding('utf8').on('data', (part) => { back += part }).on('end', () => done(back)).on('error', failed)
})

test('no other machine reaches the panel: it listens on 127.0.0.1 and on no other address', async () => {
  const { address } = await open(person('alone')), port = Number(new URL(address).port)
  const others = Object.values(networkInterfaces()).flat().filter((one) => !(one.family === 'IPv4' && one.internal)).map((one) => (one.scopeid ? `${one.address}%${one.scopeid}` : one.address))
  expect(await reached('127.0.0.1', port)).toBe(true)
  expect(others.length).toBeGreaterThan(0)
  for (const host of others) expect([host, await reached(host.split('%')[0], port)]).toEqual([host, false])
}, 60_000)

test('no address gives data without the key, to another Host or from another page, and each page only runs its own files', async () => {
  const { address, key, send } = await open(person('key')), host = new URL(address).host
  const source = readFileSync(join(SMFF, 'rs/panel/src/answers.rs'), 'utf8').split('pub fn names')[1].split('_ => return None')[0]
  const all = [...source.matchAll(/"(\/\w+)"/g)].map(([, one]) => one)
  expect(all).toEqual(expect.arrayContaining(['/data', '/line', '/modules', '/action', '/place', '/create', '/measures', '/orders', '/order', '/agents', '/report', '/tip', '/update', '/plan', '/difference', '/spec']))
  const ask = async (path, headers) => (await raw(address, `GET ${path} HTTP/1.1\r\n${Object.entries(headers).map((one) => `${one.join(': ')}\r\n`).join('')}\r\n`)).slice(9, 12)
  const mine = { Host: host, 'X-Panel-Secret': key }
  for (const path of all) {
    expect([path, await ask(path, mine)]).not.toEqual([path, '403'])
    for (const more of [{ 'X-Panel-Secret': '' }, { 'X-Panel-Secret': key.slice(0, -1) }, { Host: `localhost:${new URL(address).port}` }, { Host: 'evil.example' }, { Origin: 'http://evil.example' }, { Origin: 'null' }]) {
      expect([path, more, await ask(path, { ...mine, ...more })]).toEqual([path, more, '403'])
    }
  }
  expect((await send('/look', { folder: '/' }, { Origin: 'http://evil.example' })).status).toBe(403)
  expect((await send('/look', { folder: '/' }, { 'X-Panel-Secret': 'x' })).status).toBe(403)
  for (const path of ['/', ...readdirSync(join(SMFF, '.agents/panel')).filter((one) => /\.(js|css)$/.test(one)).map((one) => `/${one}`)]) {
    const page = await fetch(address + path)
    expect([path, page.status, page.headers.get('Content-Security-Policy')]).toEqual([path, 200, expect.stringContaining("default-src 'none'; script-src 'self'; style-src 'self';")])
    expect(await page.text()).not.toContain(key)
    expect(await ask(path, { Host: 'evil.example' })).toBe('403')
  }
}, 60_000)

test('no file outside of a project is given: by its path, by a link, or by a link that comes later', async () => {
  const who = person('files'), { home, shop } = who, secret = join(home, 'secret.md'), reports = join(shop, '.git/smff/reports'), one = join(reports, '0000000001000-done.md')
  put(secret, 'of another place')
  put(one, '---\ntitle: Done\n---\nIt is done.\n')
  symlinkSync(secret, join(reports, '0000000002000-link.md'))
  symlinkSync(secret, join(shop, 'specs/F-1-sample/extra.md'))
  put(join(shop, '.env'), 'of another place')
  const { address, key, send } = await open(who), said = []
  const get = async (path) => { const found = await send(path); said.push(JSON.stringify(found)); return found }
  const [report, ...more] = (await get('/data')).said.projects[0].reports
  expect([report.title, more]).toEqual(['Done', []])
  expect((await get(`/report?id=${report.id}`)).said.text).toBe('It is done.\n')
  const spec = (feature) => get(`/spec?project=${encodeURIComponent(shop)}&feature=${encodeURIComponent(feature)}`)
  expect((await spec('F-1')).said.texts.design).toBe('- [ ] X\n')
  for (const id of ['../../../../../secret.md', secret, one, '0000000001000-done.md', '']) expect([id, (await get(`/report?id=${encodeURIComponent(id)}`)).status]).toEqual([id, 404])
  for (const feature of ['../../..', '../../../secret.md', secret]) expect([feature, (await spec(feature)).status]).toEqual([feature, 404])
  expect((await get(`/spec?project=${encodeURIComponent(home)}&feature=F-1`)).status).toBe(404)
  for (const path of ['/.env', '/../secret.md', '/%2e%2e/secret.md', '//etc/passwd', secret, '/panel/app.js', '/helper.py']) {
    const back = await raw(address, `GET ${path} HTTP/1.1\r\nHost: ${new URL(address).host}\r\nX-Panel-Secret: ${key}\r\n\r\n`)
    said.push(back)
    expect([path, back.slice(9, 12)]).toEqual([path, '404'])
  }
  // What was given a moment ago is a link now.
  unlinkSync(one)
  symlinkSync(secret, one)
  expect((await get(`/report?id=${report.id}`)).status).toBe(404)
  const design = join(shop, 'specs/F-1-sample/design.md')
  unlinkSync(design)
  symlinkSync(secret, design)
  expect((await spec('F-1')).said?.texts?.design ?? null).toBe(null)
  renameSync(join(shop, 'specs/F-1-sample'), join(home, 'F-1-sample'))
  unlinkSync(join(home, 'F-1-sample/design.md'))
  put(join(home, 'F-1-sample/design.md'), 'of another place')
  symlinkSync(join(home, 'F-1-sample'), join(shop, 'specs/F-1-sample'))
  await spec('F-1')
  expect(said.filter((back) => back.includes('of another place'))).toEqual([])
}, 60_000)

test('a yes that is cut, or that is too large, runs nothing', async () => {
  const who = person('cut'), { address, key, approve } = await open(who)
  const { code } = (await approve()).said, body = JSON.stringify({ codes: [code] })
  const post = (size, said) => raw(address, `POST /act HTTP/1.1\r\nHost: ${new URL(address).host}\r\nOrigin: ${address}\r\nX-Panel-Secret: ${key}\r\nContent-Type: application/json\r\nContent-Length: ${size}\r\n\r\n${said}`)
  expect((await post(body.length + 9, body)).slice(9, 12)).toBe('400')
  expect((await post(9e9, body)).slice(9, 12)).toBe('413')
  expect((await post(body.length - 2, body)).slice(9, 12)).toBe('400')
  await Bun.sleep(500)
  expect(who.ran()).toBe('')
}, 60_000)
