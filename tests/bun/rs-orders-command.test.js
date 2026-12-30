// FEAT-025, R12, phase 36: `order` whole. No agent CLI is started: PATH has only a stand-in, which does what `does` says.
// A test ends only what it started: each stand-in writes its number in `ran/pids`.
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { CLAUDE as HELP } from './cli-help.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-orders-command-')))
const program = join(place, 'a store', 'ab'.repeat(32)) // the name of the program in its store
const DONE = `echo '{"type": "result", "is_error": false, "result": "It is done."}'`
const ENTRY = { id: 'F-2', name: 'csv', title: 'CSV', description: 'It exports.', status: 'pending', sdd: true }
const SPEC = { 'requirements.md': '# Requirements\n\n## Requirements\n\n- **R1** — WHEN asked, THE SYSTEM SHALL export.\n', 'design.md': '# Design\n\nOne module.\n', 'tasks.md': '# Tasks\n\n## Phase 1 — Export\n\n- [ ] **T1** — Export it _(R1)_\n' }
let at, shop, ran, begun = [], count = 0
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const read = (...path) => readFileSync(join(...path), 'utf8')
const does = (said) => put(join(at, 'bin/claude'), `#!/bin/bash\ncase "$*" in *--help*) cat '${at}/help'; exit;; esac\necho $$ >> '${ran}/pids'\necho "$*" >> '${ran}/words'\ncat > '${ran}/text'\n${said}\n`, 0o755)
const git = async (...words) => { const said = await run(shop, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err) }
const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
const pids = () => (existsSync(join(ran, 'pids')) ? read(ran, 'pids').split('\n').filter(Boolean).map(Number) : [])
const alive = (pid) => { try { process.kill(pid, 0); return true } catch { return false } }
const orders = () => { const all = join(shop, '.git/smff/orders'); return existsSync(all) ? readdirSync(all).filter((one) => one.startsWith('o-')).sort() : [] }
const record = (id) => JSON.parse(read(shop, '.git/smff/orders', id, 'order.json'))
const save = (id, more) => put(join(shop, '.git/smff/orders', id, 'order.json'), JSON.stringify({ ...record(id), ...more }))
const notes = () => (existsSync(join(at, 'cache/harness-verify/runs')) ? readdirSync(join(at, 'cache/harness-verify/runs')) : [])
const env = (more) => ({ HOME: process.env.HOME, TMPDIR: process.env.TMPDIR, XDG_CACHE_HOME: join(at, 'cache'), GIT_CONFIG_NOSYSTEM: '1', PATH: `${at}/bin:/usr/bin:/bin`, ...more })

function begin(words, { text = 'Do it.', more, before = [], ...given } = {}) {
  const child = Bun.spawn([...before, program, 'order', '--root', ROOT, `--folder=${shop}`, '--json', ...words], { stdin: text === null ? 'pipe' : new Blob([text]), stdout: 'pipe', stderr: 'pipe', cwd: shop, env: env(more), ...given })
  begun.push(child)
  return child
}
/** An order to its end: its exit code, the last record that it said, and its errors. */
async function order(words, given) {
  const child = begin(words, given)
  const [said, err] = await Promise.all([child.stdout.text(), child.stderr.text()])
  return { ...JSON.parse(said.trim().split('\n').at(-1) || '{}'), code: await child.exited, err }
}
const NEW = ['--cli=claude', '--may=write']

beforeAll(async () => {
  mkdirSync(join(place, 'a store'))
  copyFileSync(build(), program)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(async () => {
  at = join(place, `${++count}`); shop = join(at, 'a shop ñ'); ran = join(at, 'ran')
  for (const folder of [shop, ran, join(at, 'bin')]) mkdirSync(folder, { recursive: true })
  put(join(at, 'help'), HELP)
  put(join(shop, 'kept.txt'), 'as it was\n')
  put(join(shop, 'feature_list.json'), JSON.stringify({ features: [{ ...ENTRY, id: 'F-1', name: 'store' }] }))
  await git('init', '-q'); await git('add', '-A'); await git('commit', '-qm', 'one')
})
afterEach(() => {
  for (const child of begun) if (child.exitCode === null) child.kill('SIGKILL')
  begun = []
  for (const pid of pids()) if (alive(pid)) process.kill(pid, 'SIGKILL')
})

test('r12 an order says what it did, is continued and is stopped', async () => {
  put(join(shop, 'dirty.txt'), 'of the person\n')
  does(`echo new > 'a new ñ.txt'; echo more >> kept.txt; mkdir -p .agents/lib/__pycache__; echo planted > .agents/lib/__pycache__/x.pyc; ${DONE}`)
  const first = await order([...NEW, '--feature=F-1'])
  expect(first).toMatchObject({ code: 0, result: 'pass', files: ['a new ñ.txt', 'kept.txt'], more: 0, feature: 'F-1', added: [], moved: [], answer: true, folder: '.' })
  expect([existsSync(join(shop, '.agents/lib/__pycache__')), notes()]).toEqual([false, []])

  does(`echo again > again.txt; ${DONE}`)
  const next = await order([`--resume=${first.id}`, '--may=write'], { text: 'Go on.' })
  expect(next).toMatchObject({ code: 0, result: 'pass', files: ['again.txt'], continues: first.id, session: first.session, feature: 'F-1', may: 'write' })
  expect([read(ran, 'text'), read(ran, 'words').split('\n')[1].includes(`--resume ${first.session}`)]).toEqual(['Go on.', true])

  does('while :; do sleep 0.1; done')
  const works = begin(NEW)
  await until(() => pids().length === 3)
  const id = orders().at(-1)
  expect((await order(NEW)).code).toBe(2) // the folder is in use
  expect(await order([`--stop=${id}`])).toMatchObject({ code: 0, id, result: 'stopped', why: 'signal' })
  expect([await works.exited, pids().some(alive), notes(), record(id).files]).toEqual([1, false, [], []])
}, 60_000)

test('r12 what is refused starts no CLI and leaves nothing', async () => {
  does(DONE)
  const { id } = await order(NEW)
  const before = [pids().length, orders(), read(shop, '.git/smff/orders/.approvals')]
  put(join(shop, 'bin/claude'), '#!/bin/sh\n', 0o755)
  const shown = (said) => ({ text: `${JSON.stringify(said)}\nDo it.` })
  for (const [words, given, said] of [
    [NEW, { more: { SMFF_ORDER: id } }, 'inside an order'],
    [NEW, { text: ' \n/clear' }, 'begins with `/`'],
    [NEW, { text: '' }, 'is not empty'],
    [NEW, { more: { PATH: `${shop}/bin:/usr/bin:/bin` } }, 'claude'],
    [[`--resume=${id}`], {}, 'write'], // to write is said each time
    [[`--resume=${id}`, '--feature=F-1'], {}, '--feature'],
    [['--resume=../../x'], {}, 'name of an order'],
    [[...NEW, '--until-closed=1'], {}, 'handle of a pipe'],
    [[...NEW, '--shown'], shown({}), 'not what was shown'],
    [[...NEW, '--shown'], shown({ folder: [shop, 1, 2] }), 'folder is another'],
    [[...NEW, '--shown'], {}, 'did not come'],
    [[...NEW, '--new-feature', '--feature=F-1'], {}, '--new-feature'],
    [['--cli=claude', '--may=all'], {}, 'read or write'],
  ]) {
    const refused = await order(words, given)
    expect([words, refused.code, refused.err.startsWith('[FAIL] order: '), refused.err]).toEqual([words, 2, true, expect.stringContaining(said)])
  }
  save(id, { minutes: 1e9 })
  expect((await order([`--resume=${id}`, '--may=write'])).code).toBe(2)
  expect([pids().length, orders(), read(shop, '.git/smff/orders/.approvals'), notes()]).toEqual([...before, []])
  const info = statSync(shop)
  const agreed = await order(['--cli=claude', '--may=read', '--shown', '--until-closed=9'], { before: ['/bin/bash', '-c', 'exec 9< <(sleep 20); exec "$@"', 'x'], ...shown({ folder: [shop, info.dev, info.ino], prompt: [6, new Bun.CryptoHasher('sha256').update('Do it.').digest('hex')] }) })
  expect([agreed.code, agreed.err]).toEqual([2, expect.stringContaining('program is another')]) // all that it starts has to be shown
}, 40_000)

test('r12 it ends when the pipe of the panel closes, and a signal before the text ends begins nothing', async () => {
  does('while :; do sleep 0.1; done')
  const asks = Bun.spawn(['/bin/sleep', '60'], { stdout: 'ignore' }), pipe = join(at, 'panel')
  begun.push(asks)
  await run('/', 'mkfifo', pipe)
  const holds = Bun.spawn(['/bin/bash', '-c', `exec /bin/sleep 60 > '${pipe}'`])
  begun.push(holds)
  const works = begin([...NEW, '--until-closed=9'], { before: ['/bin/bash', '-c', `exec 9< '${pipe}'; exec "$@"`, 'x'] })
  await until(() => pids().length)
  holds.kill('SIGKILL')
  expect([await works.exited, record(orders()[0]).why, pids().some(alive)]).toEqual([1, 'panel', false])
  const waits = begin(NEW, { text: null })
  await Bun.sleep(700)
  waits.kill('SIGTERM')
  expect([await waits.exited, orders().length, pids().length]).toEqual([2, 1, 1])
}, 40_000)

test('r12 a program that an order planted for Git does not run, and what changed is not known', async () => {
  does(`git config filter.x.clean "touch '${ran}/planted'; cat"; echo '* filter=x' > .gitattributes; echo more >> kept.txt; ${DONE}`)
  const done = await order(NEW)
  expect(done).toMatchObject({ code: 0, result: 'pass', files: null })
  expect([done.err.includes('[FAIL] order: '), notes(), existsSync(join(ran, 'planted'))]).toEqual([true, [done.id], false])
  expect([(await order(NEW)).code, pids().length, existsSync(join(ran, 'planted'))]).toEqual([2, 1, false])
}, 30_000)

test('r12 a record that names the folder of another repository deletes and runs nothing there', async () => {
  does(DONE)
  const { id } = await order(NEW), other = join(at, 'other')
  put(join(other, '.agents/__pycache__/x.pyc'), 'of the other one')
  await run(other, 'git', 'init', '-q')
  save(id, { folder: other, result: 'running', pid: 99999999, files: null })
  const said = await order([`--stop=${id}`])
  expect(said).toMatchObject({ code: 0, result: 'cut', files: null, moved: null })
  expect([said.err.includes('not of this repository'), existsSync(join(other, '.agents/__pycache__/x.pyc'))]).toEqual([true, true])
  expect((await order([`--resume=${id}`, '--may=write'])).code).toBe(2)
}, 30_000)

const adds = (spec, more = {}) => {
  put(join(at, 'made/feature_list.json'), JSON.stringify({ features: [{ ...ENTRY, id: 'F-1', name: 'store' }, { ...ENTRY, ...more }] }))
  for (const [name, said] of Object.entries(spec)) put(join(at, 'made/specs/F-2-csv', name), said)
  return `cp -R '${at}/made/.' .; ${DONE}`
}
const states = () => JSON.parse(read(shop, 'feature_list.json')).features.map((one) => one.status)

test('r12 a new feature waits for the person only if its spec passes, and the activity log has it', async () => {
  cpSync(join(ROOT, '.agents'), join(shop, '.agents'), { recursive: true, filter: (one) => !one.endsWith('__pycache__') })
  for (const one of ['telemetry.md', 'context-digest.md']) put(join(shop, 'docs', one), read(ROOT, 'docs', one)) // of the module that has the log
  does(adds({ ...SPEC, 'tasks.md': '# Tasks\n\n## Phase 1 — Export\n\n- [ ] **T1** — Export it\n' }))
  const short = await order([...NEW, '--new-feature'], { text: 'It exports.' })
  expect(short).toMatchObject({ code: 0, result: 'pass', new: true, added: ['F-2'], feature: 'F-2', spec: { ready: false, why: 'check' } })
  expect([states(), read(ran, 'text').includes('\n----- the person says, '), read(ran, 'text').includes('\nIt exports.\n----- end, ')]).toEqual([['pending', 'pending'], true, true])
  does(adds(SPEC))
  const good = await order([`--resume=${short.id}`, '--may=write'], { text: 'Mend it.' })
  expect([good.new, good.spec, states()]).toEqual([true, { ready: true, why: null, said: [] }, ['pending', 'spec_ready']])
  const log = read(shop, '.git/smff/activity.jsonl').trim().split('\n').map((line) => JSON.parse(line))
  expect(log.filter((one) => JSON.stringify(one).includes('spec_ready')).length).toBe(1)
}, 60_000)

test('r12 a new feature that its order approved, or whose order changed what SMFF runs, does not wait', async () => {
  put(join(shop, '.agents/agentic.json'), '{"version": 1}')
  put(join(shop, 'check.sh'), '#!/bin/sh\n', 0o755)
  for (const [more, does_, why, state] of [
    [{ status: 'in_progress', spec_approval: { by: 'agent' } }, '', 'moved', 'in_progress'],
    [{}, 'echo exit >> check.sh; ', 'tools', 'pending'],
  ]) {
    await git('checkout', '-q', '.')
    put(join(shop, 'check.sh'), '#!/bin/sh\n', 0o755)
    rmSync(join(shop, 'specs'), { recursive: true, force: true })
    does(does_ + adds(SPEC, more))
    const done = await order([...NEW, '--new-feature'])
    expect([done.result, done.spec.why, states()[1]]).toEqual(['pass', why, state])
  }
}, 60_000)
