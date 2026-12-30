// FEAT-025, R12: an order can write its own record, and it is still at work, is stopped, and stops no other. No agent CLI is started:
// PATH has only a stand-in, which does what `does` says and writes its number in `ran/pids`.
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { CLAUDE as HELP } from './cli-help.js'
import { run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-orders-stop-')))
const probe = join(place, 'a store', 'ab'.repeat(32)) // the name of the program in its store
let at, begun = [], count = 0
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
const alive = (pid) => { try { process.kill(pid, 0); return true } catch { return false } }
const WORKS = 'while :; do sleep 0.1; done'

/** A repository with a CLI of its own. */
async function shop(name, does, help = '') {
  const root = join(at, name), ran = join(at, `${name}-ran`), bin = join(at, `${name}-bin`), all = join(root, '.git/smff/orders')
  mkdirSync(ran, { recursive: true })
  put(join(root, 'kept.txt'), 'as it was\n')
  put(join(bin, 'help'), HELP)
  put(join(bin, 'claude'), `#!/bin/bash\ncase "$*" in *--help*) ${help} cat '${bin}/help'; exit;; esac
echo $$ >> '${ran}/pids'\nrecord=.git/smff/orders/$SMFF_ORDER/order.json
change() { sed "$1" $record > '${ran}/new' 2>/dev/null && [ -s '${ran}/new' ] && mv '${ran}/new' $record; }\n${does}\n`, 0o755)
  for (const words of [['init', '-q'], ['add', '-A'], ['-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'one']]) await run(root, 'git', ...words)
  const env = { HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR, XDG_CACHE_HOME: join(at, 'cache'), GIT_CONFIG_NOSYSTEM: '1', PATH: `${bin}:/usr/bin:/bin` }
  const start = (words, before = []) => {
    const child = Bun.spawn([...before, probe, 'order', `--root=${root}`, '--json', ...words], { stdin: new Blob(['Do it.']), stdout: 'pipe', stderr: 'pipe', cwd: root, env })
    begun.push(child)
    return child
  }
  return {
    ran, start,
    pids: () => (existsSync(join(ran, 'pids')) ? readFileSync(join(ran, 'pids'), 'utf8').split('\n').filter(Boolean).map(Number) : []),
    id: () => (existsSync(all) ? readdirSync(all).filter((one) => one.startsWith('o-')).at(-1) : undefined),
    record: (id) => { try { return JSON.parse(readFileSync(join(all, id, 'order.json'), 'utf8')) } catch { return null } },
    stop: async (id) => { const child = start([`--stop=${id}`]); const [said, err] = await Promise.all([child.stdout.text(), child.stderr.text()]); return { exit: await child.exited, err, ...JSON.parse(said || '{}') } },
  }
}
const people = []
const made = async (...given) => { const one = await shop(...given); people.push(one); return one }
const BEGINS = ['--cli=claude', '--may=write']

beforeAll(() => {
  mkdirSync(join(place, 'a store'))
  copyFileSync(built('examples/orders_probe', ['-p', 'orders', '--features', 'probe', '--example', 'orders_probe']), probe)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(() => { at = join(place, `${++count}`); mkdirSync(join(at, 'home'), { recursive: true }) })
afterEach(() => {
  for (const child of begun.splice(0)) if (child.exitCode === null) child.kill('SIGKILL')
  for (const one of people.splice(0)) for (const pid of one.pids()) if (alive(pid)) process.kill(pid, 'SIGKILL')
})

const ENDS = `change 's/"running"/"pass"/'`, BREAKS = 'echo "{}" > $record', GOES = 'rm -rf .git/smff/orders/$SMFF_ORDER'
test('r12 a record that its order ends, breaks or deletes is written again while it works', async () => {
  for (const [name, harm] of [['ends', ENDS], ['breaks', BREAKS], ['goes', GOES]]) {
    const one = await made(name, `${harm}\ntouch '${join(at, `${name}-ran`)}/done'\n${WORKS}`)
    const order = one.start(BEGINS)
    await until(() => existsSync(join(one.ran, 'done')))
    const id = one.id() ?? JSON.parse(new TextDecoder().decode((await order.stdout.getReader().read()).value).split('\n')[0]).id
    expect([name, await until(() => one.record(id)?.result === 'running', 5)]).toEqual([name, true])
    expect([name, one.record(id).child.pid, await one.stop(id)]).toMatchObject([name, one.pids()[0], { exit: 0, result: 'stopped', why: 'signal' }])
    expect([await order.exited, one.pids().some(alive)]).toEqual([1, false])
  }
}, 60_000)

test('r12 an order that never stops changing its record is stopped', async () => {
  for (const [name, harm] of [['ends', ENDS], ['breaks', BREAKS]]) {
    const one = await made(name, `while :; do ${harm}; sleep 0.02; done`)
    const order = one.start(BEGINS)
    await until(() => one.pids().length)
    await Bun.sleep(300)
    expect([name, await one.stop(one.id())]).toMatchObject([name, { exit: 0, result: 'stopped' }])
    expect([await order.exited, one.pids().some(alive)]).toEqual([1, false])
  }
}, 60_000)

test('r12 a record that names who follows another order does not stop that one', async () => {
  const other = await made('other', WORKS)
  other.start(BEGINS)
  await until(() => other.pids().length && other.record(other.id())?.child)
  const { pid, since } = other.record(other.id())
  const one = await made('one', `while :; do change 's/"pid": [0-9]*, "since": "[^"]*", "from"/"pid": ${pid}, "since": "${since}", "from"/'; sleep 0.02; done`)
  const order = one.start(BEGINS)
  expect(await until(() => one.record(one.id())?.pid === pid)).toBe(true)
  expect(await one.stop(one.id())).toMatchObject({ exit: 0, result: 'stopped' })
  expect([await order.exited, one.pids().some(alive)]).toEqual([1, false])
  expect([other.pids().every(alive), other.record(other.id()).result]).toEqual([true, 'running'])
}, 60_000)

test('r12 when who asks is gone while the help of the CLI is read, the CLI does not start', async () => {
  const one = await made('one', WORKS, `touch '${join(at, 'one-ran')}/helps'; sleep 1.5;`), pipe = join(at, 'panel')
  await run('/', 'mkfifo', pipe)
  const holds = Bun.spawn(['/bin/bash', '-c', `exec /bin/sleep 60 > '${pipe}'`])
  begun.push(holds)
  const order = one.start([...BEGINS, '--until-closed=9'], ['/bin/bash', '-c', `exec 9< '${pipe}'; exec "$@"`, 'x'])
  expect(await until(() => existsSync(join(one.ran, 'helps')))).toBe(true)
  holds.kill('SIGKILL')
  expect([await order.exited, one.pids(), one.id()]).toEqual([2, [], undefined])
}, 30_000)
