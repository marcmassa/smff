// FEAT-029, phase 3: who follows a talk. No agent CLI is started: PATH has only an invented one, which says what Claude Code was seen to say
// (tests/fixtures/talk) and does what `does` says. A test ends only what it started, by the numbers that the invented one writes.
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { built } from './built.js'
import { CLAUDE } from './cli-help.js'
import { ROOT, run } from './git.js'

const HELP = `${CLAUDE}  --input-format <format>           Input format (choices: "text", "stream-json")
  --settings <file-or-json>         Path to a settings JSON file or a JSON string to load additional settings from
  --verbose                         Override verbose mode setting from config
`
const HALF_HOUR = 1_800_000
const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-talk-')))
const probe = join(place, 'store', 'ab'.repeat(32)) // the name of the program in its store
const seen = (name, side = 'from') => readFileSync(join(ROOT, `tests/fixtures/talk/${name}.jsonl`), 'utf8').split('\n').filter(Boolean).map((line) => JSON.parse(line)).filter((line) => line[side]).map((line) => line[side])
let at, shop, ran, begun = [], count = 0

const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '')
const until = async (is, seconds = 15) => { for (const end = Date.now() + seconds * 1000; ; await Bun.sleep(20)) { const said = await is(); if (said || Date.now() > end) return said } }
const git = async (...words) => { const said = await run(shop, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err) }
const pids = () => read(join(ran, 'pids')).split('\n').filter(Boolean).map(Number)
const alive = async (...all) => (all.length ? (await run('/', 'ps', '-o', 'pid=,stat=', '-p', all.join())).out : '').split('\n').map((line) => line.trim().split(/\s+/)).filter(([pid, state]) => pid && !state.startsWith('Z')).map(([pid]) => Number(pid))
const mode = (path) => (statSync(path).mode & 0o777).toString(8)

/** What the invented CLI does with each line that it gets, in `$line`. It says how it was started, and what it gets. */
const does = (each, before = '') => put(join(at, 'bin/claude'), `#!/bin/bash
case "$*" in *--help*) cat '${at}/help'; exit;; esac
echo $$ >> '${ran}/pids'; echo "$*" >> '${ran}/words'
[[ "$*" =~ (--session-id|--resume)\\ ([0-9a-f-]+) ]] && session="\${BASH_REMATCH[2]}"
init() { echo '{"type": "system", "subtype": "init", "permissionMode": "'\${1:-default}'", "session_id": "'$session'"}'; }
says() { echo '{"type": "assistant", "message": {"content": [{"type": "text", "text": "'"$1"'"}]}, "parent_tool_use_id": null}'; }
over() { echo '{"type": "result", "subtype": "success", "is_error": false, "total_cost_usd": 0.5, "usage": {"input_tokens": 3, "output_tokens": 2}}'; }
${before}
while read -r line; do echo "$line" >> '${ran}/got'; ${each}; done
`, 0o755)

class Talk {
  constructor(words, rests = HALF_HOUR) {
    this.child = Bun.spawn([probe, `${rests}`, 'talk', ...words], { stdin: 'pipe', stdout: 'pipe', stderr: 'pipe', cwd: shop, env: { HOME: join(at, 'home'), TMPDIR: process.env.TMPDIR, GIT_CONFIG_NOSYSTEM: '1', PATH: `${at}/bin:/usr/bin:/bin` } })
    begun.push(this.child)
    this.out = ''
    this.heard = (async () => { for await (const part of this.child.stdout) this.out += Buffer.from(part) })()
    this.errors = this.child.stderr.text()
  }
  tell(said) { this.child.stdin.write(`${JSON.stringify(said)}\n`); this.child.stdin.flush() }
  say(text, more = {}) { this.tell({ do: 'say', text, ...more }) }
  get folder() { return join(shop, '.git/smff/talks', this.id) }
  record() { return JSON.parse(read(join(this.folder, 'talk.json'))) }
  lines(kind) { return read(join(this.folder, 'lines.jsonl')).split('\n').filter(Boolean).map((line) => JSON.parse(line)).filter((line) => !kind || line.kind === kind) }
  texts(kind) { return this.lines(kind).map((line) => line.text) }
  is(state) { return until(() => this.record().state === state) }
  async end() { this.child.stdin.end(); return this.child.exited }
}
/** One whose CLI works. */
async function talk(text, words = ['--cli=claude', '--may=read'], rests) {
  const one = new Talk(words, rests)
  one.say(text)
  await until(() => one.out.includes('\n') || one.child.exitCode !== null)
  if (!one.out) throw new Error(await one.errors)
  one.id = JSON.parse(one.out).id
  return one
}
const refused = async (words) => { const one = new Talk(words); one.say('Hello'); const code = await one.child.exited; return [code, await one.errors] }

beforeAll(() => {
  mkdirSync(join(place, 'store'))
  copyFileSync(built('examples/talk_probe', ['-p', 'talk', '--features', 'probe', '--example', 'talk_probe']), probe)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))
beforeEach(async () => {
  at = join(place, `${++count}`); shop = join(at, 'a shop ñ'); ran = join(at, 'ran')
  for (const folder of [shop, ran, join(at, 'home')]) mkdirSync(folder, { recursive: true })
  put(join(at, 'help'), HELP)
  put(join(shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "one", "status": "spec_ready", "sdd": true}]}')
  await git('init', '-q'); await git('add', '-A'); await git('commit', '-qm', 'one')
})
afterEach(async () => {
  for (const child of begun) if (child.exitCode === null) child.kill('SIGKILL')
  begun = []
  for (const pid of await alive(...pids())) try { process.kill(pid, 'SIGKILL') } catch (error) { if (error.code !== 'ESRCH') throw error } // it can have ended
})

test('R2, R9, R10: what the CLI says is seen, all that asks is refused, and only its owner can read it', async () => {
  const said = ['claude-refused', 'claude-question', 'claude-allowed'].flatMap((name) => seen(name)).filter((line) => line.subtype !== 'init').map((line) => JSON.stringify(line).replace('"is_error":false}]},"parent', '"is_error":true}]},"parent')).join('\n') // here nothing was allowed, so nothing ends well
  put(join(at, 'said'), `${said}\n`)
  does(`[[ "$line" == *control_response* ]] || { init; cat '${at}/said'; }`)
  const one = await talk('Make a file')
  await until(() => one.record().used?.output === 445)
  await one.is('ended')
  expect(new Set(one.lines().map((line) => line.kind))).toEqual(new Set(['person', 'tool', 'question', 'answer', 'result', 'agent', 'file', 'note']))
  expect(one.lines('note').filter((line) => line.said)).toEqual([]) // all of it is known
  expect(one.lines().filter((line) => line.by === 'id-12').map((line) => line.kind)).toEqual(['tool', 'result']) // of its sub-agent
  expect(one.lines('question').map((line) => line.what)).toEqual(['Bash', 'Bash', 'Bash', 'AskUserQuestion', 'Bash', 'Bash', 'Bash'])
  expect(one.lines('answer').every((line) => line.yes === false)).toBe(true)
  await until(() => read(join(ran, 'got')).split('"deny"').length === 7) // the question with options is of the person, and the turn ended before
  const got = read(join(ran, 'got')).trim().split('\n').map((line) => JSON.parse(line)), no = seen('claude-refused', 'to').find((line) => line.response)
  no.response.response.message = got[1].response.response.message
  expect(got.slice(0, 2)).toEqual([{ type: 'user', message: { role: 'user', content: 'Make a file' } }, no])
  expect(got.slice(1).every((line) => line.response.response.behavior === 'deny')).toBe(true)
  expect(one.lines('file')[0].path).toBe('/project/note.txt')
  expect(one.lines().some((line) => line.part)).toBe(false)
  expect(one.lines().map((line) => line.n)).toEqual(one.lines().map((line) => line.n).sort((a, b) => a - b))
  expect(one.record().used).toMatchObject({ cost: 0.00630341, output: 445 })
  expect([one.folder, join(one.folder, '..'), join(one.folder, 'talk.json'), join(one.folder, 'lines.jsonl')].map(mode)).toEqual(['700', '700', '600', '600'])
  expect((await run(at, 'grep', '-rl', 'Make a file', shop, join(at, 'home'))).out.trim().split('\n').sort()).toEqual(['lines.jsonl', 'talk.json'].map((name) => join(one.folder, name))) // in no file out of the folder of the talk
}, 60_000)

test('R3, R8: a message waits, is taken back or sent now; a stop leaves the talk open; and it is continued later', async () => {
  does(`case "$line" in
    *interrupt*) over;;
    *long*) init; says working;;
    *) init; says heard; over;;
  esac`)
  const one = await talk('A long one')
  await until(() => one.texts('agent').includes('working'))
  one.say('second'); one.say('third')
  await until(() => one.record().waits.length === 2)
  expect(one.record()).toMatchObject({ state: 'works', waits: [{ number: 1, text: 'second' }, { number: 2, text: 'third' }] })
  one.tell({ do: 'take-back', number: 1 })
  one.tell({ do: 'now', number: 2 })
  await one.is('ended')
  expect(one.texts('person')).toEqual(['A long one', 'third'])

  one.say('Another long one'); await one.is('works')
  one.say('waits'); await until(() => one.record().waits.length)
  one.tell({ do: 'stop' })
  await one.is('ended')
  await Bun.sleep(400)
  expect(one.record()).toMatchObject({ state: 'ended', waits: [{ text: 'waits' }] })
  one.say('/clear')
  expect(await until(() => one.texts('note').some((text) => text.includes('begins with')))).toBe(true)
  const stops = read(join(ran, 'got')).split('\n').filter((line) => line.includes('interrupt'))
  expect(JSON.parse(stops[0])).toEqual(seen('claude-allowed', 'to').find((line) => line.type === 'control_request'))
  one.tell({ do: 'rest' })
  expect(await one.child.exited).toBe(0)
  expect(one.record()).toMatchObject({ state: 'rests', result: 'over', why: 'rest' })
  expect(await alive(...pids())).toEqual([])

  const again = await talk('And now?', [`--resume=${one.id}`])
  expect(again.id).toBe(one.id)
  await until(() => again.record().state === 'ended' && !again.record().waits.length)
  expect(again.texts('person').slice(-2)).toEqual(['And now?', 'waits'])
  const words = read(join(ran, 'words')).trim().split('\n')
  expect(words[0]).toContain(`--session-id ${one.record().session}`)
  expect(words[1]).toContain(`--resume ${one.record().session}`)
  expect(await again.end()).toBe(0)
}, 60_000)

test('R3: a CLI that does not hear a stop ends in time, with all that it started', async () => {
  does(`[[ "$line" != *'"user"'* ]] || { init; says working; }`, `trap '' INT; sleep 300 & echo $! >> '${ran}/pids'`)
  const one = await talk('Go on')
  await until(() => one.texts('agent').length)
  const from = Date.now()
  one.tell({ do: 'stop' })
  expect(await one.child.exited).toBe(0)
  expect(Date.now() - from).toBeLessThan(15_000)
  expect(await alive(...pids())).toEqual([])
  expect(one.record()).toMatchObject({ state: 'rests', why: 'stopped' })
}, 60_000)

test('R2, R8: one that dies says how and can be continued; what nobody knows is a note, and a request like that is refused', async () => {
  does(`case "$line" in
    *die*) echo 'Your quota is over. Run claude to log in' >&2; exit 3;;
    *'"user"'*) init; echo 'not JSON'; echo '{"type": "a_new_thing", "more": [1]}'; echo '{"type": "control_request", "request_id": "r-1", "request": {"subtype": "open_the_door"}}';;
    *) over;;
  esac`)
  const one = await talk('Hello')
  await one.is('ended')
  expect(one.lines('note').filter((line) => line.said).map((line) => line.said)).toEqual(['not JSON', { type: 'a_new_thing', more: [1] }])
  expect(JSON.parse(read(join(ran, 'got')).trim().split('\n').at(-1))).toMatchObject({ response: { subtype: 'error', request_id: 'r-1' } })
  one.say('Now die')
  expect(await one.child.exited).toBe(0)
  expect(one.record()).toMatchObject({ state: 'rests', why: 'died' })
  expect(one.lines('note').at(-1)).toMatchObject({ error: true, text: 'the CLI ended by itself, with 3', said: 'Your quota is over. Run claude to log in' })
  const again = await talk('Hello again', [`--resume=${one.id}`])
  await again.is('ended')
  expect(await again.end()).toBe(0)
}, 60_000)

test('R4: a CLI that says that it works without asking is ended', async () => {
  does('init bypassPermissions; sleep 60')
  const one = await talk('Hello')
  expect(await one.child.exited).toBe(0)
  expect(one.record().why).toBe('wrong')
  expect(await alive(...pids())).toEqual([])
}, 60_000)

test('R6, R12: one that writes in each folder; what a turn changed is said, and an approval waits for the person', async () => {
  put(join(shop, 'specs/F-1-one/tasks.md'), '- [x] **T1** — One\n- [ ] **T2** — Two\n- [ ] **T3** — Three\n')
  does(`init; echo new > made.txt; sed -i.old '2s/ ]/x]/' specs/F-1-one/tasks.md; rm specs/F-1-one/tasks.md.old; echo '{"features": [{"id": "F-1", "name": "one", "status": "in_progress", "sdd": true, "spec_approval": {"by": "me"}}]}' > feature_list.json; over`)
  const one = await talk('Write', ['--cli=claude', '--may=write'])
  await one.is('ended')
  expect(one.lines('note').at(-1)).toMatchObject({ over: true, files: ['feature_list.json', 'made.txt', 'specs/F-1-one/tasks.md'], marked: [{ spec: 'F-1-one', task: 'T2' }], moved: [{ id: 'F-1', from: 'spec_ready', to: 'in_progress', approved: true }], unknown: [] })
  const [code, why] = await refused(['--cli=claude', '--may=write'])
  expect([code, why.includes(one.id)]).toEqual([2, true])
  expect((await run(shop, 'ls', '.git/smff/talks')).out.trim()).toBe(one.id)
  const reads = await talk('Read', ['--cli=claude', '--may=read'])
  await reads.is('ended')
  expect(await reads.end()).toBe(0)
  expect(await one.end()).toBe(0)
  expect(one.record().moved).toMatchObject([{ id: 'F-1', status: 'in_progress' }])
  expect(JSON.parse(read(join(shop, '.git/smff/orders/.approvals'))).left['F-1'].length).toBe(1)
  expect((await refused([`--resume=${one.id}`]))[1]).toContain('say --may too')
}, 60_000)

test('R8: with the panel ends all that works, also when who follows it was killed', async () => {
  const works = () => does(`init; says working`, `trap '' INT TERM; perl -e 'use POSIX; POSIX::setsid(); sleep 300' & echo $! >> '${ran}/pids'`)
  works()
  const one = await talk('Go on')
  await until(() => one.texts('agent').length)
  expect(await one.end()).toBe(0)
  expect(await alive(...pids())).toEqual([])
  expect(one.record()).toMatchObject({ state: 'rests', why: 'panel' })

  const other = await talk('Go on', ['--cli=claude', '--may=write'])
  await until(() => other.texts('agent').length)
  other.child.kill('SIGKILL')
  expect(await until(() => other.record().state === 'rests', 30)).toBe(true)
  expect(await alive(...pids())).toEqual([])
  expect(other.record().why).toBe('cut')
  does('init; over')
  const again = await talk('Hello', [`--resume=${other.id}`, '--may=write'])
  await again.is('ended')
  expect(await again.end()).toBe(0)
}, 120_000)

test('R3, R9: it rests when nobody writes; one that is open cannot be deleted, and one that rests can', async () => {
  does('init; over')
  const one = await talk('Hello', undefined, 1500)
  await one.is('ended')
  const [code, why] = await refused([`--delete=${one.id}`])
  expect([code, why]).toEqual([2, `${one.id} is open already\n`])
  expect(await one.child.exited).toBe(0)
  expect(one.record()).toMatchObject({ state: 'rests', why: 'idle' })
  expect((await refused([`--delete=${one.id}`]))[0]).toBe(0)
  expect(existsSync(one.folder)).toBe(false)
}, 60_000)
