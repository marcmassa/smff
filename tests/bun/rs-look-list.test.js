// FEAT-025, phase 41: projects enter and leave the list of the panel, by rs/look alone. Each test has a home and settings of its own.
import { afterAll, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, rmSync, statSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { ROOT } from './git.js'
import { put } from './setup.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-list-')))
let probe, at, env, count = 0
beforeAll(async () => {
  probe = built('examples/look-probe', ['-p', 'look', '--example', 'look-probe'])
}, 280_000)
beforeEach(() => {
  at = join(place, `t${count++}`)
  mkdirSync(join(at, 'home'), { recursive: true })
  env = { PATH: process.env.PATH, HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR ?? '/tmp', XDG_CONFIG_HOME: join(at, 'settings'), PROBE_SMFF: ROOT, PROBE_STARTED: join(at, 'home') }
})
afterAll(() => rmSync(place, { recursive: true, force: true }))

async function ran(words, more) {
  const child = Bun.spawn(words, { cwd: at, env: { ...env, ...more }, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
  const [out, err, code] = await Promise.all([child.stdout.text(), child.stderr.text(), child.exited])
  return { out, err, code }
}
const list = (what, ...folders) => ran([probe, what, ...folders])
const file = () => join(at, 'settings/smff/panel.json')
const text = () => readFileSync(file(), 'utf8')
const kept = () => JSON.parse(text()).projects
const write = (said) => put(at, 'settings/smff/panel.json', typeof said === 'string' ? said : JSON.stringify(said))
function project(name) {
  put(join(at, name), '.agents/agentic.json', '{"subagents": ["one"]}')
  put(join(at, name), '.harness/installed.json', '{}')
  return join(at, name)
}
/** In place of `orders`: a script that gets the folder and says the name of the order. */
function orders(does) {
  put(at, 'orders', `#!/bin/sh\n${does}\n`)
  chmodSync(join(at, 'orders'), 0o755)
  env.PROBE_RUNS = join(at, 'orders')
}

test('to add and to take away: what it says, and the list that is left', async () => {
  const [shop, api, first] = [project('home/code/shop'), project('api'), project('first')]
  symlinkSync(shop, join(at, 'alias'))
  symlinkSync(api, join(at, 'home/again'))
  mkdirSync(join(at, 'none'))
  const steps = [
    ['add', shop, api], ['add', `${shop}/`, join(at, 'alias')], ['remove', join(at, 'alias')], ['add', 'home/code/shop'], ['add', shop, join(at, 'none')], ['remove', api, join(at, 'none')],
    ['remove', first, api, shop], ['remove', shop],
    [{ version: 1, name: 'Ana', more: { a: [1.5] }, projects: ['~/again', '/dead/web', api] }, 'remove', api], ['remove', '/dead/web/'], ['add', api],
  ]
  const through = async (words) => {
    env.XDG_CONFIG_HOME = join(at, 'settings')
    rmSync(join(at, 'settings'), { recursive: true, force: true })
    const all = []
    for (const [before, ...rest] of steps.map((step) => typeof step[0] === 'string' ? [null, ...step] : step)) {
      if (before) write(before)
      const said = await ran(words(...rest))
      all.push([rest.join(' '), said.code, said.out, said.err, existsSync(file()) && text()])
    }
    return all
  }
  env.PROBE_STARTED = first
  const mine = await through((what, ...folders) => [probe, what, ...folders])
  for (const name of ['panel.json', 'panel.lock']) expect(statSync(join(at, 'settings/smff', name)).mode & 0o777).toBe(0o600)
  expect(mine.map((one) => one[1])).toEqual([0, 0, 0, 0, 1, 1, 0, 1, 0, 0, 0])
  expect(JSON.parse(mine[0][4]).projects).toEqual([first, '~/code/shop', api])
  expect(JSON.parse(text())).toEqual({ version: 1, name: 'Ana', more: { a: [1.5] }, projects: [first, api] })
}, 60_000)

test('a list that cannot be read is never written over', async () => {
  const shop = project('shop')
  for (const said of ['{', '', '[]', '{"version": 2, "projects": []}', '{"version": 1, "projects": ["x"]}', `{"version": 1, "projects": [${' '.repeat(1_000_000)}]}`]) {
    write(said)
    for (const what of ['add', 'remove']) expect(await list(what, shop)).toMatchObject({ code: 1, out: '', err: expect.stringContaining('[FAIL] panel: ') })
    expect(text()).toBe(said)
    expect(readdirSync(join(at, 'settings/smff'))).toEqual(['panel.json'])
  }
  write({ version: 1, projects: [shop] })
  chmodSync(file(), 0)
  try { for (const what of ['add', 'remove']) expect((await list(what, shop)).code).toBe(1) } finally { chmodSync(file(), 0o600) }
  expect(kept()).toEqual([shop])
})

test('twenty programs at once lose nothing', async () => {
  const all = Array.from({ length: 20 }, (_, number) => project(`many/p${number}`)), [enter, leave] = [all.slice(0, 10), all.slice(10)]
  write({ version: 1, projects: ['~/shop', ...leave], name: 'Ana' })
  const done = await Promise.all([...enter.map((one) => list('add', one)), ...leave.map((one) => list('remove', one))])
  expect(done.map((one) => [one.code, one.err])).toEqual(all.map(() => [0, '']))
  expect([kept()[0], kept().slice(1).sort(), JSON.parse(text()).name]).toEqual(['~/shop', enter.sort(), 'Ana'])
}, 30_000)

test('a write that is cut leaves the old list whole, also through a link, and the next one works', async () => {
  const shop = project('shop'), said = JSON.stringify({ version: 1, projects: Array.from({ length: 200 }, (_, number) => `/dead/p${number}`) })
  put(at, 'dotfiles/panel.json', said)
  mkdirSync(join(at, 'settings/smff'), { recursive: true })
  symlinkSync(join(at, 'dotfiles/panel.json'), file())
  for (const what of [['add', shop], ['remove', '/dead/p7']]) {
    const cut = await ran(['/bin/sh', '-c', 'ulimit -c 0; ulimit -f 1; exec "$@"', 'sh', probe, ...what])
    expect(cut.code).not.toBe(0)
    expect(text()).toBe(said)
  }
  // Each one was cut in the middle of its writing: its part is there, beside the list.
  expect(readdirSync(join(at, 'dotfiles')).length).toBe(3)
  expect((await list('add', shop)).code).toBe(0)
  expect([kept().length, kept().at(-1), realpathSync(file())]).toEqual([201, shop, join(at, 'dotfiles/panel.json')])
})

test('where an order runs, all stay; one that begins once they are out brings them back to their places', async () => {
  const [shop, api, web] = ['shop', 'api', 'web'].map(project), before = [shop, '/dead/x', api]
  write({ version: 1, projects: before })
  orders(`[ "$1" != "${api}" ] || printf 'o-\\033[2J1'`)
  expect(await list('remove', shop, api)).toEqual({ code: 3, out: '', err: `[FAIL] panel: the order o-\u241b[2J1 runs in ${api}: wait for it or stop it. The list is as it was\n` })
  expect(kept()).toEqual(before)
  // It begins between the two questions, while another program adds one.
  orders(`grep -q '"${api}"' "${file()}" && exit 0\n[ "$1" = "${api}" ] || exit 0\nPROBE_RUNS= "${probe}" add "${web}" >/dev/null || exit 1\necho o-2`)
  expect(await list('remove', shop, api)).toMatchObject({ code: 3, err: expect.stringContaining('the order o-2') })
  expect(kept()).toEqual([...before, web])
}, 20_000)

test('when it is not known whether an order runs, that is said and the project leaves', async () => {
  const [shop, api] = ['shop', 'api'].map(project)
  write({ version: 1, projects: [shop, api] })
  orders(`[ "$1" = "${shop}" ] && exec sleep 7\nexit 1`)
  const began = Date.now(), said = await list('remove', shop, api)
  expect([said.code, kept()]).toEqual([0, []])
  expect(Date.now() - began).toBeLessThan(6900)
  expect(said.err).toBe(`panel: it is not known whether an order runs in ${shop}: it does not answer\npanel: it is not known whether an order runs in ${api}: its record is broken\n`)
}, 20_000)

test('only a folder that is as the page saw it can be added', async () => {
  const shop = project('code/shop'), api = project('code/api')
  for (const root of [shop, api]) {
    put(root, '.git/HEAD', 'ref: refs/heads/main\n')
    put(root, '.git/config', '')
    for (const name of ['objects', 'refs', 'hooks']) mkdirSync(join(root, '.git', name), { recursive: true })
  }
  const page = Bun.spawn([probe, 'turns'], { cwd: at, env, stdin: 'pipe', stdout: 'pipe', stderr: 'inherit' })
  const reader = page.stdout.getReader()
  const ask = async (line) => {
    page.stdin.write(`${line}\n`)
    page.stdin.flush()
    let said = ''
    while (!said.endsWith('\n')) said += new TextDecoder().decode((await reader.read()).value)
    return said.trim()
  }
  const look = (asked) => ask(JSON.stringify(asked)), [good, gone, done] = ['Ok(Ok(()))', 'Ok(Err("gone"))', 'Ok(Err("done"))']
  expect(await ask(shop)).toBe(`${gone} 0`)
  await look({ search: join(at, 'code') })
  expect([await ask(shop), await ask(api)]).toEqual([`${good} 2`, `${good} 2`])
  const changes = [
    () => put(shop, '.git/config', '[core]\npager = other\n'), () => put(shop, '.git/hooks/pre-push', 'x'), () => put(shop, '.agents/agentic.json', '{'),
    () => { put(shop, '.agents/agentic.json', '{"subagents": ["one"]}'); renameSync(shop, join(at, 'old')); project('code/shop') },
  ]
  for (const change of changes) {
    change()
    expect([String(change), await ask(shop)]).toEqual([String(change), `${gone} 2`])
    await look({ folder: shop })
  }
  expect(await ask(shop)).toBe(`${good} 2`)
  await list('add', shop)
  expect(await ask(shop)).toBe(`${done} 2`)
  write('{')
  expect(await ask(api)).toContain('is not a list of projects')
  page.stdin.end()
  expect(await page.exited).toBe(0)
}, 30_000)
