// FEAT-025, R12, phase 35: who follows an order and ends it. No agent CLI is started: PATH has only a stand-in, which does what `does` says.
// A test ends only what it started, by its number: each stand-in writes those of what it starts in `ran/pids`.
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { CLAUDE as HELP } from './cli-help.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-orders-follow-')))
const probe = join(place, 'a store', 'ab'.repeat(32)) // the name of the program in its store
const DETACH = readFileSync(join(ROOT, 'rs/factory/src/verify_cli.rs'), 'utf8').split('const DETACH: &str = r#"')[1].split('"#;')[0]
const HANDLES = 'said=$(for one in {0..99}; do [ -e /dev/fd/$one ] && echo $one; done); echo "$said"'
const DONE = '{"type": "result", "is_error": false, "result": "It is done."}'
let at, shop, ran, begun = [], count = 0
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const does = (said) => put(join(at, 'bin/claude'), `#!/bin/bash\ncase "$*" in *--help*) cat '${at}/help'; exit;; esac\nnote() { echo $1 >> '${ran}/pids'; }\nnote $$\n${said}\n`, 0o755)
const git = async (...words) => { const said = await run(shop, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err) }
const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
const pids = (file = 'pids') => (existsSync(join(ran, file)) ? readFileSync(join(ran, file), 'utf8').split('\n').filter(Boolean).map(Number) : [])
const alive = async (...all) => (all.length ? (await run('/', 'ps', '-o', 'pid=,stat=', '-p', all.join())).out : '').split('\n').map((line) => line.trim().split(/\s+/)).filter(([pid, state]) => pid && !state.startsWith('Z')).map(([pid]) => Number(pid))
const record = (id) => JSON.parse(readFileSync(join(shop, '.git/smff/orders', id, 'order.json'), 'utf8'))
const env = () => ({ HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR, GIT_CONFIG_NOSYSTEM: '1', VERIFIES: join(ran, 'verify'), PATH: `${at}/bin:/usr/bin:/bin` })

/** An order whose CLI works and has noted `many` numbers: its process, its record, and `end`, what it says at its end. */
async function start(many, asked = {}, words = [probe, 'order', 'follow', JSON.stringify({ cli: 'claude', may: 'read', root: shop, common: join(shop, '.git'), text: 'Do it.', minutes: 5, ...asked })]) {
  const child = Bun.spawn(words, { stdin: new Blob(['Do it.']), stdout: 'pipe', stderr: 'pipe', cwd: shop, env: env() })
  begun.push(child)
  let said = ''
  const read = (async () => { for await (const part of child.stdout) said += Buffer.from(part) })()
  const lines = () => said.split('\n').filter(Boolean).map((line) => JSON.parse(line))
  await until(() => lines().length && pids().length >= many || child.exitCode !== null)
  if (!lines().length) throw new Error(await child.stderr.text())
  return { child, id: lines()[0].id, first: lines()[0], end: async () => { await child.exited; await read; return lines().at(-1) } }
}
async function stop(id) {
  const asked = Bun.spawn([probe], { stdin: new Blob([JSON.stringify({ do: 'stop', common: join(shop, '.git'), id })]), stdout: 'pipe', stderr: 'pipe', env: env() })
  const [said, errors] = await Promise.all([asked.stdout.text(), asked.stderr.text()])
  return { ...JSON.parse(said), errors }
}

beforeAll(async () => {
  mkdirSync(join(place, 'a store'))
  copyFileSync(built('examples/orders_probe', ['-p', 'orders', '--features', 'probe', '--example', 'orders_probe']), probe)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(async () => {
  at = join(place, `${++count}`); shop = join(at, 'a shop ñ'); ran = join(at, 'ran')
  for (const folder of [shop, ran, join(at, 'home')]) mkdirSync(folder, { recursive: true })
  put(join(at, 'help'), HELP)
  put(join(shop, 'kept.txt'), 'as it was\n')
  await git('init', '-q'); await git('add', '-A'); await git('commit', '-qm', 'one')
})
afterEach(async () => {
  for (const child of begun) if (child.exitCode === null) child.kill('SIGKILL')
  begun = []
  for (const pid of await alive(...['pids', 'others', 'verify--queue', 'verify--drain'].flatMap((one) => pids(one)))) try { process.kill(pid, 'SIGKILL') } catch (error) { if (error.code !== 'ESRCH') throw error } // it can have ended
})

// One that does not hear, one of another session without the mark, one whose parent ended, and one that is born when the others end.
const EASY = `env -i '${probe}' session /bin/sleep 80 & note $!
(/bin/sleep 81 & note $!)
trap '/bin/sleep 82 & note $!; sleep 1; exit 3' TERM
note $$; while :; do sleep 0.1; done`
const HARD = `/bin/bash -c 'trap "" TERM; while :; do sleep 1; done' & note $!\n${EASY}`

test('r12 at its limit all that an order started ends, and nothing else does', async () => {
  const other = Bun.spawn(['/bin/sleep', '60'])
  begun.push(other)
  does(HARD)
  const order = await start(5, { minutes: 0.04 })
  expect(await order.end()).toMatchObject({ result: 'limit', why: null, code: 3, files: null })
  expect([order.child.exitCode, pids().length, await alive(...pids()), other.exitCode]).toEqual([1, 6, [], null])
  expect(record(order.id).result).toBe('limit')
}, 40_000)

test('r12 it ends when the pipe of who asked for it closes', async () => {
  does(EASY)
  const pipe = join(at, 'panel')
  await run('/', 'mkfifo', pipe)
  const asks = Bun.spawn(['/bin/sh', '-c', `exec /bin/sleep 60 > '${pipe}'`])
  begun.push(asks)
  const order = await start(4, { panel: pipe })
  expect(order.child.exitCode).toBe(null)
  asks.kill('SIGKILL')
  expect(await order.end()).toMatchObject({ result: 'stopped', why: 'panel' })
  expect(await alive(...pids())).toEqual([])
}, 30_000)

test('r12 the CLI gets the text, its three handles and the turn, and what it says is the end of the order', async () => {
  does(`cat > '${ran}/text'; ${HANDLES} > '${ran}/handles'; echo $SMFF_ORDER > '${ran}/mark'; sleep 0.3; echo '${DONE}'`)
  const text = 'ñ line\n'.repeat(60_000)
  const words = JSON.stringify({ cli: 'claude', may: 'write', root: shop, common: join(shop, '.git'), text: 'Do it.' })
  // Handles that this process was given open, as the pipe of the panel.
  const order = await start(1, {}, ['/bin/bash', '-c', 'exec 7<&0 12>&2; exec "$@"', 'x', probe, 'order', 'follow', words])
  expect(await order.end()).toMatchObject({ result: 'pass', code: 0, answer: true, added: [], moved: [] })
  const [zero, one, two, ...more] = readFileSync(join(ran, 'handles'), 'utf8').trim().split('\n').map(Number).sort((a, b) => a - b)
  expect([zero, one, two, more.length]).toEqual([0, 1, 2, 1])
  expect([readFileSync(join(ran, 'text'), 'utf8'), readFileSync(join(ran, 'mark'), 'utf8').trim()]).toEqual(['Do it.', order.id])
  expect(readFileSync(join(shop, '.git/smff/orders', order.id, 'answer.md'), 'utf8')).toBe('It is done.')
  const long = await start(1, { root: shop, text: text.slice(0, 40_000) })
  await long.end()
  expect(readFileSync(join(ran, 'text'), 'utf8')).toBe(text.slice(0, 40_000))
  does(`echo '${DONE.replace('false', 'true')}'`)
  const failed = await start(1)
  expect([(await failed.end()).result, failed.child.exitCode]).toEqual(['fail', 1])
}, 40_000)

test('r12 when who follows it is killed at any moment nothing stays at work, and its folder is free', async () => {
  for (const wait of [null, 0, 30, 1500]) {
    does(wait === 1500 ? HARD : EASY)
    rmSync(join(ran, 'pids'), { force: true })
    const words = JSON.stringify({ cli: 'claude', may: 'write', root: shop, common: join(shop, '.git'), text: 'x', minutes: 5 })
    const before = existsSync(join(shop, '.git/smff/orders')) ? readdirSync(join(shop, '.git/smff/orders')) : []
    const child = Bun.spawn([probe, 'order', 'follow', words], { stdout: 'ignore', stderr: 'ignore', env: env() })
    begun.push(child)
    let id
    // From when its record is there, before the guard or the CLI are; and later.
    await until(() => (id = readdirSync(join(shop, '.git'), { recursive: true }).map((one) => one.match(/(o-\d{13}-[0-9a-f]{6})\/order\.json$/)?.[1]).find((one) => one && !before.includes(one))))
    if (wait !== null) { await until(() => record(id).child); await Bun.sleep(wait) }
    child.kill('SIGKILL')
    await child.exited
    if (wait === null && !(await until(() => record(id).result !== 'running', 6))) expect((await stop(id)).over).toBe(true) // before there was a guard
    expect([wait, await until(() => record(id).result !== 'running', 25), record(id).result, await alive(...pids())]).toEqual([wait, true, 'cut', []])
    if (wait === 1500) expect(pids().length).toBeGreaterThan(4)
    does(`echo '${DONE}'`)
    expect((await (await start(1)).end()).result).toBe('pass')
  }
}, 120_000)

test('r12 a suspended one does not keep an order after its limit', async () => {
  does(EASY)
  const order = await start(4, { minutes: 0.03 })
  order.child.kill('SIGSTOP')
  expect(await until(() => record(order.id).result !== 'running', 45)).toBe(true)
  expect([record(order.id).result, await alive(...pids())]).toEqual(['limit', []])
  order.child.kill('SIGCONT')
  expect([(await order.end()).result, order.child.exitCode]).toEqual(['limit', 1])
}, 60_000)

test('r12 another process stops an order that is followed, and one that nobody follows', async () => {
  for (const [hard, killed] of [[false, false], [true, false], [false, true]]) {
    does(hard ? HARD : EASY)
    // macOS shows the environment of no program of its own, and without it nothing would say whose this one is.
    if (killed) put(join(at, 'bin/claude'), `#!${process.execPath}
const { spawn } = require('node:child_process'), { readFileSync, writeFileSync } = require('node:fs')
if (process.argv.includes('--help')) { console.log(readFileSync('${at}/help', 'utf8')); process.exit() }
const all = [1, 2, 3, 4].map(() => spawn(process.execPath, ['-e', 'setTimeout(() => {}, 80000)'], { detached: true, stdio: 'ignore' }).pid)
writeFileSync('${ran}/pids', [process.pid, ...all, ''].join('\\n'))
setTimeout(() => {}, 80000)\n`, 0o755)
    rmSync(join(ran, 'pids'), { force: true })
    const order = await start(4)
    if (killed) { // with its guard, so only `stop` is left
      const guard = (await run('/', 'ps', '-ax', '-o', 'pid=,ppid=,command=')).out.split('\n').map((line) => line.trim().split(/\s+/)).find(([, parent, ...said]) => Number(parent) === order.child.pid && said.at(-2) === '--step=guard')
      process.kill(Number(guard[0]), 'SIGKILL')
      order.child.kill('SIGKILL')
      await order.child.exited
    }
    const said = await stop(order.id)
    expect([said.over, said.record.result, said.record.why, said.errors.includes('goes on')]).toEqual([true, killed ? 'cut' : 'stopped', killed ? null : 'signal', false])
    expect(await alive(...pids())).toEqual([])
  }
}, 90_000)

test('r12 a verification whose folder is gone goes on, and all the others end', async () => {
  // Git says of one in the shop that it fails, and of the other that it is in no repository.
  for (const [side, ends] of [[join(shop, 'side'), (order) => order.child.kill('SIGTERM')], [join(at, 'side'), (order) => stop(order.id)]]) {
    await git('worktree', 'add', '-q', side)
    does(`'${probe}' session '${probe}' verify --root '${side}' --drain &\n${EASY}`)
    for (const one of ['pids', 'verify--drain']) rmSync(join(ran, one), { force: true })
    const order = await start(4)
    expect(await until(() => pids('verify--drain').length)).toBe(1)
    await git('worktree', 'remove', side)
    await ends(order)
    const end = await order.end(), works = pids('verify--drain')
    expect([side, end.result, end.why, await alive(...pids()), await alive(...works)]).toEqual([side, 'stopped', 'signal', [], works])
    process.kill(works[0], 'SIGKILL')
  }
}, 60_000)

// Only macOS asks `ps` for the environment.
test.if(process.platform === 'darwin')('r12 when nobody can say what has the mark, what is known ends', async () => {
  put(join(at, 'bin/ps'), '#!/bin/bash\ncase "$1" in *E*) kill -9 $$;; esac\nexec /bin/ps "$@"\n', 0o755)
  does(EASY)
  const order = await start(4, { minutes: 0.04 })
  expect([(await order.end()), await alive(...pids())]).toMatchObject([{ result: 'limit', why: 'left' }, []])
  expect(await order.child.stderr.text()).toContain('it is not known all that runs')
}, 60_000)

test('r12 what has the name of an order and more is of a verification, and goes on', async () => {
  does(EASY)
  const order = await start(4)
  const [own, other] = ['', ' '].map((more) => Bun.spawn([process.execPath, '-e', 'setTimeout(() => {}, 60000)'], { env: { SMFF_ORDER: more + order.id } }))
  begun.push(own, other)
  await Bun.sleep(500)
  order.child.kill('SIGTERM')
  expect((await order.end()).result).toBe('stopped')
  expect(await alive(own.pid, other.pid)).toEqual([other.pid])
}, 30_000)

test('r12 a process that a record names and nothing shows to be of its order is said, and it goes on', async () => {
  does(`echo '${DONE}'`)
  const order = await start(1), done = await order.end()
  const other = Bun.spawn(['/bin/sleep', '60'])
  begun.push(other)
  const since = new Date(`${(await run('/', 'env', 'LC_ALL=C', 'TZ=UTC0', 'ps', '-o', 'lstart=', '-p', `${other.pid}`)).out.trim()} UTC`).toISOString().replace('.000', '')
  const forge = (more) => put(join(shop, '.git/smff/orders', order.id, 'order.json'), JSON.stringify({ ...done, result: 'running', ...more }))
  for (const child of [{ pid: other.pid, since }, { pid: other.pid, since: null }]) {
    forge({ pid: other.pid, since, child })
    const said = await stop(order.id)
    expect([said.over, said.record.why, said.errors.includes(`kill ${other.pid}`)]).toEqual([false, 'left', true])
  }
  forge({ pid: other.pid, since, child: { pid: other.pid, since: '2020-01-01T00:00:00Z' } }) // the number is of another one now
  expect((await stop(order.id)).over).toBe(true)
  expect(await alive(other.pid)).toEqual([other.pid])
}, 60_000)

test('r12 a verification that a hook of the order started goes on, and the hook ends with the order', async () => {
  cpSync(join(ROOT, '.agents'), join(shop, '.agents'), { recursive: true })
  put(join(shop, 'check.sh'), `#!/bin/sh\necho $$ > '${ran}/new'; mv '${ran}/new' '${ran}/others'; exec /bin/sleep 90\n`, 0o755)
  put(join(at, 'detach'), DETACH)
  const rust = (commit) => `said=$(cat '${at}/detach'; echo x)
VERIFIES='${ran}/verify' '${probe}' session /bin/bash -pc "\${said%x}" verify '${commit}' '${probe}' "$PWD" > '${ran}/log' 2>&1 &`
  for (const [name, starts, verifies] of [
    ['a commit', rust(''), () => pids('verify--drain')],
    // The note of a commit that only what starts the verification has.
    ['just before it', rust('0a1b'), () => pids('verify--queue')],
  ]) {
    rmSync(join(ran, 'pids'), { force: true }); rmSync(join(ran, 'verify--drain'), { force: true })
    put(join(shop, '.git/hooks/post-commit'), `#!/bin/bash\n${starts}\necho $$ >> '${ran}/pids'\nwhile :; do sleep 1; done\n`, 0o755)
    does(`echo $RANDOM$RANDOM > more.txt; git add more.txt check.sh
git -c user.name=A -c user.email=a@example.invalid -c commit.gpgsign=false -c core.hooksPath=.git/hooks commit -qm more & note $!; wait`)
    const order = await start(3, { may: 'write' })
    expect([name, await until(() => verifies().length, 20)]).toEqual([name, 1])
    if (!name.includes('before')) await Bun.sleep(1200)
    order.child.kill('SIGTERM')
    const end = await order.end()
    expect([name, end.result, end.why, await alive(...pids())]).toEqual([name, 'stopped', 'signal', []])
    const works = await until(() => pids('verify--drain'), 1) && (await until(() => pids('verify--drain').length, 10), pids('verify--drain'))
    expect([name, works.length, await alive(...works)]).toEqual([name, 1, works])
    for (const pid of works) process.kill(pid, 'SIGKILL')
    await until(async () => !(await alive(...works)).length)
  }
}, 120_000)
