// FEAT-029, phase 7: a talk with Codex. No agent CLI is started: PATH has only an invented one, which answers as `codex app-server` did in
// tests/fixtures/talk/codex.jsonl, and as its source says: it asks for each command and patch, but for what a rule of the person allows.
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { built } from './built.js'
import { CODEX } from './cli-help.js'
import { ROOT, run } from './git.js'
import { INVENTED, SERVES } from './rs-talk-codex-cli.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-talk-codex-')))
const probe = join(place, 'store', 'ab'.repeat(32))
const put = (path, said, mode = 0o644) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '')
const lines = (path) => read(path).split('\n').filter(Boolean).map((line) => JSON.parse(line))
const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
const RULE = 'prefix_rule(pattern=["git"], decision="allow")\n'
let at, shop, begun = [], count = 0

const patch = (name, diff = 'new', kind = { type: 'add' }) => ({ path: join(shop, name), kind, diff })
const person = (said) => put(join(at, 'person'), JSON.stringify(said))
const ran = () => lines(join(at, 'ran'))
const got = (method) => lines(join(at, 'got')).filter((line) => line.method === method).map((line) => line.params)
const alive = async () => { const all = read(join(at, 'pids')).split('\n').filter(Boolean); return all.length ? (await run('/', 'ps', '-o', 'pid=,stat=', '-p', all.join())).out.split('\n').filter((line) => line.trim() && !/\sZ/.test(line)).map((line) => Number(line.trim().split(/\s+/)[0])) : [] }

async function talk(words, uses) {
  const child = Bun.spawn([probe, '1800000', 'talk', ...words], { stdin: 'pipe', stdout: 'pipe', stderr: 'pipe', cwd: shop, env: { HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR, GIT_CONFIG_NOSYSTEM: '1', PATH: `${at}/bin:/usr/bin:/bin` } })
  begun.push(child)
  let out = ''
  const errors = child.stderr.text()
  ;(async () => { for await (const part of child.stdout) out += Buffer.from(part) })()
  const one = {
    child,
    tell: (said) => { child.stdin.write(`${JSON.stringify(said)}\n`); child.stdin.flush() },
    use: (...all) => one.tell({ do: 'say', text: ` ${JSON.stringify(all)}` }),
    record: () => JSON.parse(read(join(shop, '.git/smff/talks', one.id, 'talk.json'))),
    lines: (kind) => lines(join(shop, '.git/smff/talks', one.id, 'lines.jsonl')).filter((line) => line.kind === kind),
    asked: async (not) => { const said = await until(() => { const { state, question } = one.record(); return state === 'asks' && question.digest !== not && question }); if (!said) throw new Error(`nothing is asked: ${JSON.stringify([ran(), one.lines('note')])}`); return said },
    answer: (question, yes, more = {}) => one.tell({ do: 'answer', digest: question.digest, yes, ...more }),
    is: (state) => until(() => one.record().state === state),
    end: () => { child.stdin.end(); return child.exited },
  }
  one.use(...uses)
  await until(() => out.includes('\n') || child.exitCode !== null)
  if (!out) throw new Error(await errors)
  one.id = JSON.parse(out).id
  return one
}
const begins = (may, ...uses) => talk(['--cli=codex', `--may=${may}`], uses)

beforeAll(() => {
  mkdirSync(join(place, 'store'))
  copyFileSync(built('examples/talk_probe', ['-p', 'talk', '--features', 'probe', '--example', 'talk_probe']), probe)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(async () => {
  at = join(place, `${++count}`); shop = join(at, 'a shop ñ')
  for (const folder of [shop, join(at, 'home')]) mkdirSync(folder, { recursive: true })
  put(join(at, 'help'), CODEX)
  put(join(at, 'serves'), SERVES)
  put(join(at, 'invented.js'), INVENTED.replaceAll('AT,', `${JSON.stringify(at)},`))
  put(join(at, 'bin/codex'), `#!/bin/bash\nexec '${process.execPath}' '${at}/invented.js' "$@"\n`, 0o755)
  person({})
  put(join(shop, 'run.sh'), 'echo checked\n')
  put(join(shop, '.agents/agentic.json'), '{"quality_checks": [{"id": "own", "command": ["bash", "run.sh"]}]}')
  put(join(shop, 'feature_list.json'), '{"features": []}')
  await run(shop, 'git', 'init', '-q')
})
afterEach(async () => {
  for (const child of begun) if (child.exitCode === null) child.kill('SIGKILL')
  begun = []
  for (const pid of await alive()) try { process.kill(pid, 'SIGKILL') } catch (error) { if (error.code !== 'ESRCH') throw error } // it can have ended
})

test('R2, R4, R5, R10: it asks for each command and for what decides, a no gives its reason, and what the permission covers passes', async () => {
  const one = await begins('write', { run: 'cat run.sh' }, { patch: [patch('made.txt')] }, { run: 'touch refuse' }, { patch: [patch('b.txt'), patch('.agents/x')] }, { run: 'touch allow' })
  const first = await one.asked()
  expect(first).toMatchObject({ tool: 'Shell', command: 'touch refuse', folder: shop, talk: false, input: { shell: '/bin/zsh -lc' } })
  expect([read(join(shop, 'made.txt')), one.lines('question').length]).toEqual(['new', 1])
  one.answer(first, false, { text: 'use another name' })
  const second = await one.asked(first.digest)
  expect(second).toMatchObject({ tool: 'Patch', file: null, change: { files: [{ path: join(shop, 'b.txt'), diff: 'new' }, { path: join(shop, '.agents/x') }] } })
  one.answer(second, false)
  const third = await one.asked(second.digest)
  expect(existsSync(join(shop, 'allow'))).toBe(false)
  one.answer(third, true)
  await one.is('ended')
  expect(ran().map((line) => line.said)).toEqual(['accept', 'accept', 'decline', 'decline', 'accept'])
  expect(['refuse', 'b.txt', 'allow'].map((name) => existsSync(join(shop, name)))).toEqual([false, false, true])
  expect(got('turn/steer').map((said) => said.input[0].text)).toEqual(['The person said no: use another name', 'The person said no: without a reason'])
  expect(one.record()).toMatchObject({ session: '019b0000-0000-7000-8000-000000000001', known: true, used: { input: 7, output: 3, context: 9, window: 100 } })
  expect(one.lines('note').at(-1).files).toEqual(['allow', 'made.txt'])
  expect(one.lines('agent').map((line) => line.text)).toEqual(['done'])
  // As it was said to the real one.
  const seen = lines(join(ROOT, 'tests/fixtures/talk/codex.jsonl')).map((line) => line.to).find((line) => line?.method === 'turn/start').params
  const [{ approvalPolicy, approvalsReviewer, sandboxPolicy, cwd }] = got('turn/start')
  expect({ approvalPolicy, approvalsReviewer, sandboxPolicy, cwd }).toEqual({ approvalPolicy: seen.approvalPolicy, approvalsReviewer: seen.approvalsReviewer, sandboxPolicy: seen.sandboxPolicy, cwd: shop })
  expect(got('thread/start')[0].config).toEqual({ mcp_servers: { mail: { enabled: false } } })
  expect(await one.end()).toBe(0)
}, 60_000)

test('R4, R5: one that reads runs only what reads its folder, and with `checks` those of the beginning run', async () => {
  const one = await begins('read', { run: 'cat run.sh' }, { run: 'cat /etc/hosts' }, { run: 'touch made' }, { patch: [patch('made')] })
  await one.is('ended')
  expect(ran().map((line) => line.said)).toEqual(['accept', 'decline', 'decline', 'decline'])
  expect([existsSync(join(shop, 'made')), got('turn/start')[0].sandboxPolicy]).toEqual([false, { type: 'readOnly', networkAccess: false }])
  await one.end()
  const other = await begins('checks', { run: 'bash run.sh' }, { patch: [patch('run.sh', 'echo other\n', { type: 'update', move_path: null })] }, { run: 'bash run.sh' })
  const asked = await other.asked()
  expect(asked.changed).toEqual([{ what: join(shop, 'run.sh'), before: 'echo checked\n', after: 'echo other\n' }])
  other.answer(asked, false)
  await other.is('ended')
  await other.end()
}, 60_000)

test('R3, R8: a stop ends the turn and all that ran, the talk goes on, and it is continued later', async () => {
  const one = await begins('write', { run: 'sleep 300' })
  one.answer(await one.asked(), true)
  await until(() => read(join(at, 'pids')).split('\n').length === 3)
  one.tell({ do: 'stop' })
  await one.is('ended')
  one.use({ run: 'touch made' })
  await one.asked()
  one.tell({ do: 'stop' })
  await one.is('ended')
  one.use()
  await until(() => one.lines('agent').length === 1)
  expect([existsSync(join(shop, 'made')), got('turn/steer').length]).toEqual([false, 0])
  expect(await one.end()).toBe(0)
  expect(await alive()).toEqual([])
  const again = await talk([`--resume=${one.id}`, '--may=write'], [])
  await until(() => again.lines('agent').length === 2)
  expect(got('thread/resume')[0]).toMatchObject({ threadId: one.record().session, approvalPolicy: 'untrusted', excludeTurns: true })
  expect(await again.end()).toBe(0)
}, 60_000)

test('R4: a command that ran without its question ends the talk, also when it failed, and so does a tool that was turned off', async () => {
  person({ lets: true })
  for (const use of [{ run: 'touch made' }, { run: 'touch made; false' }, { type: 'mcpToolCall' }]) {
    const one = await begins('write', use)
    expect(await one.child.exited).toBe(0)
    expect(one.record().why).toBe('wrong')
  }
}, 60_000)

test('R4: with rules of the person Codex has a folder without them, a new login reaches theirs, and nothing of theirs or that is not ours is changed', async () => {
  const theirs = join(at, 'home/.codex'), used = () => lines(join(at, 'homes')).at(-1)
  const works = async () => { const one = await begins('write', { run: 'cat run.sh' }); await one.is('ended'); expect(await one.end()).toBe(0); return one }
  put(join(theirs, 'auth.json'), 'login', 0o600)
  await works()
  expect([used().home, existsSync(join(at, 'home/.config'))]).toEqual([theirs, false])
  put(join(theirs, 'rules/default.rules'), RULE)
  await expect(begins('write')).rejects.toThrow('sessions, which is not there')
  for (const name of ['sessions', 'thread-writer-locks']) mkdirSync(join(theirs, name))
  person({ refreshes: true })
  await works()
  const { home, here, login } = used()
  expect([dirname(home), statSync(home).mode & 0o777, here.includes('rules'), login]).toEqual([join(at, 'home/.config/smff'), 0o700, false, 'login'])
  expect(JSON.parse(read(join(at, 'args')))).toContain('cli_auth_credentials_store="file"')
  expect([read(join(theirs, 'auth.json')), readlinkSync(join(home, 'auth.json')), read(join(theirs, 'rules/default.rules'))]).toEqual(['new login', join(theirs, 'auth.json'), RULE])
  const talks = readdirSync(join(shop, '.git/smff/talks')).length
  rmSync(join(home, 'auth.json'))
  symlinkSync(join(at, 'help'), join(home, 'auth.json'))
  await expect(begins('write')).rejects.toThrow('is not as SMFF makes it')
  expect([readlinkSync(join(home, 'auth.json')), read(join(at, 'help'))]).toEqual([join(at, 'help'), CODEX])
  rmSync(join(theirs, 'auth.json'))
  await expect(begins('write')).rejects.toThrow('keyring')
  expect([lines(join(at, 'homes')).length, readdirSync(join(shop, '.git/smff/talks')).length]).toEqual([2, talks])
}, 60_000)

test('R4, R13: with rules of the computer, another policy or an older version, nothing is said to the agent', async () => {
  const ends = async (why) => {
    const one = await begins('read', { run: 'cat run.sh' })
    expect(await one.child.exited).toBe(0)
    expect([one.record().why, one.lines('note').at(-1).text.includes(why), got('turn/start').length]).toEqual(['wrong', true, 0])
  }
  put(join(at, 'etc/rules/default.rules'), RULE)
  await ends('lets Codex run commands without asking')
  rmSync(join(at, 'etc'), { recursive: true })
  person({ thread: { approvalPolicy: 'never' } })
  await ends('a permission that does not ask')
  person({ version: '0.179.0' })
  await ends('0.180.0 or newer')
  put(join(at, 'help'), CODEX.replace('read-only, ', ''))
  await expect(begins('read')).rejects.toThrow('its help does not have --sandbox=read-only')
}, 60_000)

test('R8: when who follows it is killed, its session stays, so it is continued', async () => {
  const one = await begins('write', { run: 'touch made' })
  await one.asked()
  one.child.kill('SIGKILL')
  expect(await until(() => one.record().state === 'rests', 30)).toBe(true)
  expect(one.record()).toMatchObject({ why: 'cut', session: '019b0000-0000-7000-8000-000000000001', known: true })
}, 60_000)

test('R4, R8: a command that Codex says late that ended is shown, and begins no turn: the talk takes the next message and rests', async () => {
  person({ late: true })
  const one = await begins('write', { run: 'ls' })
  await until(() => one.lines('result').some((line) => line.text === 'late'))
  expect(await one.is('ended')).toBe(true)
  one.use({ run: 'cat run.sh' })
  await until(() => one.lines('result').filter((line) => line.text === 'late').length === 2)
  expect([await one.is('ended'), one.record().waits, one.lines('note').filter((line) => line.over).length]).toEqual([true, [], 2])
  await one.end()
}, 60_000)
