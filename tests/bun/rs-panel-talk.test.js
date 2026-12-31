// FEAT-029, phase 5: the talks, as the page asks for them. No agent CLI is started: PATH has only an invented one, whose messages say what
// it does. A test ends only what it started: the invented one writes its number in `pids`.
import { afterAll, afterEach, beforeAll, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { SMFF, begin, end, git, open as opened, person, program, until } from './rs-panel.js'
import { CLAUDE } from './cli-help.js'

const stored = join(SMFF, 'rs/target/debug', 'cd'.repeat(32)) // the name of the program in its store: so who follows a talk is known
const put = (path, said, mode = 0o644) => { mkdirSync(join(path, '..'), { recursive: true }); writeFileSync(path, said); chmodSync(path, mode) }
const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '')
const alive = (pid) => { try { process.kill(pid, 0); return true } catch { return false } }
const people = []

const INVENTED = `
import { spawnSync } from 'node:child_process'
import { appendFileSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
const args = process.argv.slice(2), word = (name) => args[args.indexOf(name) + 1]
if (args.includes('--help')) { console.log(readFileSync(join(AT, 'help'), 'utf8')); process.exit() }
appendFileSync(join(AT, 'pids'), process.pid + '\\n')
const say = (said) => process.stdout.write(JSON.stringify(said) + '\\n'), over = () => say({ type: 'result', subtype: 'success', is_error: false, usage: {} })
const text = (text) => say({ type: 'assistant', message: { content: [{ type: 'text', text }] }, parent_tool_use_id: null })
say({ type: 'system', subtype: 'init', permissionMode: 'default', session_id: args.includes('--resume') ? word('--resume') : word('--session-id') })
let rest = ''
for await (const part of process.stdin) {
  rest += part; const lines = rest.split('\\n'); rest = lines.pop()
  for (const line of lines.filter(Boolean).map((line) => JSON.parse(line))) {
    appendFileSync(join(AT, 'got'), JSON.stringify(line) + '\\n')
    const said = line.message?.content ?? ''
    if (said.endsWith('go on')) { text('working'); continue }
    if (said.endsWith('ask')) { say({ type: 'control_request', request_id: 'r-1', request: { subtype: 'can_use_tool', tool_name: 'Bash', input: { command: 'touch made' }, tool_use_id: 'u-1' } }); continue }
    if (said.endsWith('edit')) {
      writeFileSync(join(process.cwd(), 'new.txt'), said)
      const hook = JSON.parse(word('--settings')).hooks.PostToolUse?.[0].hooks[0]
      const input = { hook_event_name: 'PostToolUse', cwd: process.cwd(), tool_name: 'Write', tool_input: { file_path: join(process.cwd(), 'new.txt'), content: said } }
      const ran = hook && spawnSync(hook.command, hook.args, { input: JSON.stringify(input), cwd: process.cwd() })
      appendFileSync(join(AT, 'hooks'), JSON.stringify(ran ? { code: ran.status, out: String(ran.stdout), err: String(ran.stderr) } : null) + '\\n')
    }
    over()
  }
}
`
/** A person whose project declares a check of each edit. */
async function ready(name) {
  const who = person(name), at = join(who.home, 'at')
  put(join(at, 'help'), `${CLAUDE}  --input-format <format>  Input format (choices: "text", "stream-json")\n  --settings <file-or-json>  Settings\n  --verbose  Override\n`)
  put(join(at, 'invented.js'), INVENTED.replaceAll('AT,', `${JSON.stringify(at)},`))
  put(join(who.home, 'bin/claude'), `#!/bin/bash\nexec '${process.execPath}' '${at}/invented.js' "$@"\n`, 0o755)
  put(join(who.shop, 'run.sh'), `echo ran >> '${at}/checked'\n`)
  put(join(who.shop, '.agents/agentic.json'), '{"version": 1, "quality_checks": [{"id": "own", "command": ["bash", "run.sh"], "when": ["edit"]}]}')
  put(join(who.shop, 'AGENTS.md'), 'Write in short lines. @~/key\n')
  // Its own SMFF, which can be of another version, runs them: here it only says that it was asked.
  put(join(who.shop, '.agents/bootstrap.sh'), `[ "$*" = 'on-edit --hook-input' ] && grep -q new.txt && bash '${who.shop}/run.sh'\n`)
  git(who, who.shop, 'add', '-A'); git(who, who.shop, 'commit', '-qm', 'one')
  const more = { ...who, at, env: { ...who.env, XDG_CONFIG_HOME: join(who.home, '.config'), PATH: `${who.home}/bin:/usr/bin:/bin` }, pids: () => read(join(at, 'pids')).split('\n').filter(Boolean).map(Number), hooks: () => read(join(at, 'hooks')).split('\n').filter(Boolean).map((line) => JSON.parse(line)) }
  people.push(more)
  return more
}
/** A panel with the talks: how one is begun, asked for and told things. */
async function open(who) {
  const panel = await opened(who, undefined, stored), root = encodeURIComponent(who.shop)
  const talk = (id, after = 0, mark = '', more) => panel.send(`/talk?project=${root}&id=${id}&after=${after}&mark=${mark}`, undefined, more)
  const act = (action, more) => panel.act(`talk-${action}`, who.shop, more)
  const talks = async () => (await panel.send('/talks')).said
  return {
    ...panel, talk, act, talks,
    waits: async () => (await panel.send('/data')).said.projects.find((one) => one.root === who.shop).waiting.filter((one) => one.kind === 'ask'),
    is: (id, state) => until(async () => { const one = (await talks()).talks.find((one) => one.id === id); return one?.state === state && one }),
    async begin(text, may = 'read', more = {}) {
      const asked = { cli: 'claude', may, folder: who.shop, text, ...more }, { said } = await act('begin', asked)
      const begun = await act('begin', { ...asked, shown: said.shown })
      if (begun.status !== 200) throw new Error(JSON.stringify(begun.said))
      return begun.said.id
    },
  }
}

beforeAll(() => { begin(); copyFileSync(program, stored) }, 600_000)
afterEach(() => { for (const one of people.splice(0)) for (const pid of one.pids()) if (alive(pid)) process.kill(pid, 'SIGKILL') })
afterAll(() => { end(); rmSync(stored, { force: true }) })

test('R1, R4, R7: what it begins with is seen before; what waits is said, and only who has the secret answers', async () => {
  const who = await ready('asks'), panel = await open(who)
  const asked = { cli: 'claude', may: 'write', folder: who.shop, from: 'F-1, its design', text: 'Please ask' }
  const first = (await panel.act('begin', asked)).said
  expect(first).toMatchObject({ given: 'This talk began from:\nF-1, its design\n\nThe instructions of this project (AGENTS.md):\nWrite in short lines. @ ~/key', folder: who.shop, may: 'write' })
  expect((await panel.talks())).toMatchObject({ talks: [], clis: { claude: { talk: [] }, codex: { talk: ['--config', '--sandbox=read-only', '--sandbox=workspace-write'] } }, stops: {} })
  put(join(who.shop, 'AGENTS.md'), 'Write in long lines.\n')
  const second = (await panel.act('begin', { ...asked, shown: first.shown })).said
  expect(second.given).toContain('long lines') // it changed since it was seen, so it is seen again
  expect((await panel.act('begin', { ...asked, folder: '/', shown: second.shown })).status).toBe(409)
  const { id } = (await panel.act('begin', { ...asked, shown: second.shown })).said
  await panel.is(id, 'asks')
  expect(JSON.parse(read(join(who.at, 'got')).split('\n')[0]).message.content).toBe(`${second.given}\n\nPlease ask`)
  expect(await panel.waits()).toMatchObject([{ branch: id, title: 'Please ask', feature: null }])
  const { said } = await panel.talk(id)
  expect(said).toMatchObject({ state: 'asks', person: true, question: { command: 'touch made', folder: who.shop } })
  expect(said.lines.map((line) => line.kind)).toEqual(['person', 'question'])

  const answer = { digest: said.question.digest, yes: true }
  for (const headers of [{ 'X-Panel-Secret': 'x' }, { Origin: 'http://evil.example' }]) {
    expect((await panel.send('/act', { action: 'talk-answer', project: who.shop, id, ...answer }, headers)).status).toBe(403)
    expect((await panel.talk(id, 0, '', headers)).status).toBe(403)
  }
  expect((await panel.send('/talks', undefined, { 'X-Panel-Secret': '' })).status).toBe(403)
  expect((await panel.act('answer', { id, digest: said.question.digest, yes: 'yes' })).status).toBe(409)
  expect((await panel.talk(id)).said.state).toBe('asks')
  expect((await panel.act('answer', { id, ...answer })).status).toBe(200)
  await until(() => read(join(who.at, 'got')).includes('"allow"'))
  const other = await panel.act('begin', { ...asked, shown: second.shown })
  expect([other.status, other.said.why.includes(id)]).toEqual([409, true]) // R12: one that writes in each folder
  expect(Bun.spawnSync([stored, 'talk', '--answer=x'], { cwd: who.shop, env: who.env }).exitCode).toBe(2)
}, 90_000)

test('R2, R7: a wait holds up nothing, is cut without harm, and two pages at once hear the same', async () => {
  const who = await ready('waits'), panel = await open(who), id = await panel.begin('go on')
  await until(async () => (await panel.talk(id)).said.lines.some((line) => line.text === 'working'))
  const { said } = await panel.talk(id), last = said.lines.at(-1).n
  const root = encodeURIComponent(who.shop), cut = Array.from({ length: 20 }, () => new AbortController())
  const gone = cut.map(({ signal }) => fetch(`${panel.address}/talk?project=${root}&id=${id}&after=${last}&mark=${said.mark}`, { headers: { 'X-Panel-Secret': panel.key }, signal }).catch(() => 'cut'))
  let heard = 0
  const pages = [0, 1].map(async () => { const one = await panel.talk(id, last, said.mark); heard++; return one.said })
  await Bun.sleep(700)
  const from = Date.now()
  await panel.send('/data')
  expect([heard, Date.now() - from < 3000]).toEqual([0, true])
  for (const one of cut) one.abort()
  expect(new Set(await Promise.all(gone))).toEqual(new Set(['cut']))
  await panel.act('say', { id, text: 'then this' })
  const [one, other] = await Promise.all(pages)
  expect(one.waits).toMatchObject([{ number: 1, text: 'then this' }])
  expect(other).toEqual(one)
  expect(Date.now() - from).toBeLessThan(10_000)
  const start = Date.now(), nothing = (await panel.talk(id, last, one.mark)).said
  expect([nothing.lines, nothing.mark, Date.now() - start > 15_000]).toEqual([[], one.mark, true])
  await panel.act('take-back', { id, number: 1 })
  // The action only tells it to who follows the talk: as the page, this waits for what is new.
  expect((await panel.talk(id, last, one.mark)).said.waits).toEqual([])
}, 90_000)

test('R3, R8, R9: with the panel ends each agent; the talk goes on in another panel, is closed and is deleted', async () => {
  const who = await ready('ends'), panel = await open(who), id = await panel.begin('go on')
  await until(async () => (await panel.talk(id)).said.lines.some((line) => line.text === 'working'))
  panel.panel.kill('SIGINT')
  expect(await panel.panel.exited).toBe(0)
  expect(who.pids().filter(alive)).toEqual([])
  const next = await open(who)
  expect((await next.talks()).talks).toMatchObject([{ id, project: who.shop, title: 'go on', state: 'rests', why: 'panel', person: false, known: true }])
  expect((await next.act('say', { id, text: '/clear' })).status).toBe(409)
  const more = (await next.act('say', { id, may: 'write', text: 'Hello' })).said
  expect([more.id, more.given.includes('AGENTS.md')]).toEqual([undefined, true]) // it could only read: what it gets now is seen first
  expect((await next.act('say', { id, text: 'Hello' })).said).toEqual({ id })
  await next.is(id, 'ended')
  expect((await next.waits()).map((one) => one.branch)).toEqual([id])
  expect((await next.act('delete', { id })).status).toBe(409)
  await next.act('stop', { id, close: true })
  await next.is(id, 'rests')
  expect(await next.waits()).toEqual([])
  expect((await next.talk(id)).said.lines.filter((line) => line.kind === 'person').map((line) => line.text)).toEqual(['go on', 'Hello'])
  await until(async () => (await next.act('delete', { id })).status === 200)
  expect([(await next.talks()).talks, (await next.talk(id)).status]).toEqual([[], 404])
}, 90_000)

test('R5: the checks of an edit run only with `checks`, and not once they changed', async () => {
  const who = await ready('edits'), panel = await open(who)
  const writes = await panel.begin('edit', 'write')
  await panel.is(writes, 'ended')
  expect([who.hooks(), read(join(who.at, 'checked'))]).toEqual([[null], ''])
  await panel.act('stop', { id: writes, close: true })
  await panel.is(writes, 'rests')
  const id = await until(() => panel.begin('edit', 'checks').catch(() => null)) // the folder is free a moment later
  await panel.is(id, 'ended')
  expect(who.hooks()[1]).toMatchObject({ code: 0, err: '' })
  expect([who.hooks()[1].code, read(join(who.at, 'checked'))]).toEqual([0, 'ran\n'])
  put(join(who.shop, 'run.sh'), `echo other >> '${who.at}/checked'\n`)
  await panel.act('say', { id, text: 'again edit' })
  await until(() => who.hooks().length === 3)
  expect(who.hooks()[2].out).toContain('changed since the talk began')
  expect(read(join(who.at, 'checked'))).toBe('ran\n')
}, 90_000)

test('R6: a setting that the person gives Git while a talk is open is said whole, with what to do', async () => {
  const who = await ready('sets'), panel = await open(who), id = await panel.begin('edit', 'write')
  await panel.is(id, 'ended')
  git(who, who.shop, 'config', 'alias.st', '!git status')
  await panel.act('stop', { id, close: true })
  await panel.is(id, 'rests')
  const note = join(who.home, '.cache/harness-verify/runs', id)
  const whole = `Git would run alias.st, set since an order or a talk began, so it is not asked. If that was you, delete ${note} once the order or talk is over`
  const why = await until(async () => { const asked = { cli: 'claude', may: 'write', folder: who.shop, text: 'edit' }, { said } = await panel.act('begin', asked); const { said: end } = await panel.act('begin', { ...asked, shown: said.shown }); return end.why?.includes('alias.st') && end.why })
  expect(why.replaceAll('/private/var/', '/var/')).toBe(whole.replaceAll('/private/var/', '/var/'))
  const problems = (await panel.send('/data')).said.projects.find((one) => one.root === who.shop).problems
  expect(problems.map((one) => one.why.replaceAll('/private/var/', '/var/'))).toEqual([whole.replaceAll('/private/var/', '/var/')])
  rmSync(note)
  await panel.begin('edit', 'write')
}, 90_000)
