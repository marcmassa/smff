// FEAT-025, phase 39: the panel of the program from outside: its page, its projects and its list. A home and a port of its own.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { connect } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'panel-')))
let program
beforeAll(() => { program = build() }, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

/** A person with one project, `code/shop`, and nothing in the list. */
function person(name) {
  const home = join(place, name), shop = join(home, 'code/shop')
  const schemas = '.agents/schemas'
  mkdirSync(join(shop, schemas), { recursive: true })
  // The entry of the program serves only a folder that has SMFF.
  writeFileSync(join(shop, schemas, 'modules.json'), '{"format_version": 1, "modules": {}}')
  writeFileSync(join(shop, schemas, 'versions.json'), readFileSync(join(import.meta.dir, '../..', schemas, 'versions.json')))
  writeFileSync(join(shop, '.agents/agentic.json'), '{"version": 1}')
  writeFileSync(join(shop, 'feature_list.json'), '{"features": [{"id": "F-1", "status": "done"}]}')
  const { XDG_CONFIG_HOME, XDG_CACHE_HOME, ...env } = process.env
  const start = (...words) => [[program, 'panel', ...words], { cwd: home, env: { ...env, HOME: home, GIT_CONFIG_GLOBAL: '/dev/null' }, stdout: 'pipe', stderr: 'pipe' }]
  const run = (...words) => {
    const done = Bun.spawnSync(...start(...words))
    return { code: done.exitCode, out: done.stdout.toString(), err: done.stderr.toString() }
  }
  return { home, shop, start, run, kept: join(home, '.config/smff/panel.json') }
}

/** The bytes of a request as they are: `fetch` would put the address and the headers right. */
const ask = (port, first, headers) => new Promise((done, failed) => {
  let said = ''
  const to = connect(port, '127.0.0.1', () => to.write(`${first} HTTP/1.1\r\n${headers}\r\n`))
  to.setEncoding('utf8').on('data', (part) => { said += part }).on('end', () => done(said)).on('error', failed)
})

test('r1 the page and the projects are given only to the page of this machine with its secret', async () => {
  const { start, shop } = person('served')
  const panel = Bun.spawn(...start('--root', 'code/shop', '--port', '0'))
  try {
    let said = ''
    for await (const part of panel.stdout) if ((said += new TextDecoder().decode(part)).includes('\n')) break
    const [, address, port, key] = said.match(/^panel: http:\/\/(127\.0\.0\.1:(\d+))\/#(\S+)\n/)
    const host = `Host: ${address}\r\n`, secret = `X-Panel-Secret: ${key}\r\n`
    const page = await ask(port, 'GET /', host)
    // Every module of this checkout that adds a view is whole and is the one that was compiled: rs/inputs names its files.
    for (const file of ['/measures/measures.js', '/orders/orders.js', '/create/create.js', '/room/room.js', '/talk/talk.js', '/app.js']) expect(page).toContain(`src="${file}"`)
    const data = JSON.parse((await ask(port, 'GET /data', host + secret)).split('\r\n\r\n')[1])
    expect(data.projects.map(({ root, name }) => ({ root, name }))).toEqual([{ root: shop, name: 'shop' }])
    for (const [first, headers, code] of [
      ['GET /act.js', host, 200], ['GET /measures/chart.css', host, 200], ['GET /room/room.css', host, 200], ['GET /chart.css', host, 404], ['GET /reports', host, 404],
      ['GET /data', host, 403], ['GET /data', `${host}X-Panel-Secret: x\r\n`, 403], ['GET /data', `Host: evil.example\r\n${secret}`, 403],
      ['GET /data', secret, 403], ['GET /data', `${host}${secret}Origin: http://evil.example\r\n`, 403],
      ['GET /data', `${host}${secret}Origin: http://${address}\r\n`, 200], ['POST /data', host + secret, 405],
      ['GET /../Cargo.toml', host + secret, 404], ['GET /agents?day=x', host + secret, 400],
    ]) expect([first, headers, (await ask(port, first, headers)).slice(9, 12)]).toEqual([first, headers, `${code}`])
  } finally {
    panel.kill('SIGINT')
  }
  expect(await panel.exited).toBe(0)
}, 60_000)

test('r1 the list is kept under the home and never written over', () => {
  const { home, run, kept } = person('list')
  expect(run('--add', 'code/shop', 'code/../code/shop').out).toBe(`${kept}: 1 project\n  ~/code/shop\n`)
  expect(readFileSync(kept, 'utf8')).toBe('{\n  "version": 1,\n  "projects": [\n    "~/code/shop"\n  ]\n}\n')
  expect(run('--add', 'code')).toMatchObject({ code: 1, err: '[FAIL] panel: SMFF is not installed in code; the list is as it was\n' })
  expect(run('--find', '.').out).toBe(`${join(home, 'code/shop')}\n`)
  expect(run('--remove', 'code/shop').out).toBe(`${kept}: 0 projects\n`)
  writeFileSync(kept, '{')
  for (const words of [['--add', 'code/shop'], ['--remove', 'code/shop'], ['--port', '0']]) {
    expect([words, run(...words).code, readFileSync(kept, 'utf8')]).toEqual([words, 1, '{'])
  }
  expect(run('--nothing').code).toBe(2)
}, 60_000)

test('r1 a name is shown without what it hides, and kept as it is', () => {
  const { home, shop, run } = person('visible'), name = 'code/a\nb\u202e'
  renameSync(shop, join(home, name))
  expect(run('--add', name).out).toEndWith('  ~/code/a␊b<U+202E>\n')
  expect(run('--find', 'code').out).toEndWith('/code/a␊b<U+202E>\n')
  expect(run('--remove', '\u001b').err).toContain('␛ is not in the list')
  expect(run('--remove', name).code).toBe(0)
}, 60_000)
